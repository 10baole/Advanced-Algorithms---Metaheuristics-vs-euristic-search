"""C++17 solver bindings. The library is loaded lazily, once per process."""

import ctypes as ct
import math
import os
import shutil
import subprocess
import tempfile
from functools import cache
from pathlib import Path
from time import perf_counter

from common.types import SearchResult


class NativeResult(ct.Structure):
    _fields_ = [
        ("status", ct.c_int),
        ("length", ct.c_int),
        ("completed", ct.c_int),
        ("evaluations", ct.c_int),
        ("improved_at", ct.c_int),
        ("init_steps", ct.c_uint64),
        ("ant_steps", ct.c_uint64),
        ("generated", ct.c_uint64),
        ("initial", ct.c_double),
        ("best", ct.c_double),
    ]


@cache
def load_kernel():
    names = [os.environ["CXX"]] if os.environ.get("CXX") else ["c++", "g++", "clang++"]
    compiler = next((shutil.which(n) for n in names if shutil.which(n)), None)
    if not compiler:
        raise RuntimeError(
            "2D ACO needs a C++17 compiler. Install Clang++ or G++ and set CXX."
        )
    source = Path(__file__).with_name("aco_kernel.cpp")
    with tempfile.TemporaryDirectory(prefix="aa-aco-") as tmp:
        library = Path(tmp) / "aco.so"
        build = subprocess.run(
            [
                compiler,
                "-std=c++17",
                "-O3",
                "-ffp-contract=off",
                "-Wall",
                "-Wextra",
                "-shared",
                "-fPIC",
                str(source),
                "-o",
                str(library),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if build.returncode:
            raise RuntimeError(f"ACO C++17 compilation failed: {build.stderr}")
        lib = ct.CDLL(str(library))
        lib.grid_new.argtypes = [ct.c_int, ct.c_int, ct.c_char_p, ct.c_double]
        lib.grid_new.restype = ct.c_void_p
        lib.grid_free.argtypes = [ct.c_void_p]
        lib.grid_free.restype = None
        lib.solve.argtypes = [
            ct.c_void_p,
            ct.c_int,
            ct.c_int,
            ct.c_int,
            ct.c_int,
            ct.c_int,
            ct.c_int,
            ct.c_uint64,
            ct.c_int,
            ct.POINTER(NativeResult),
            ct.POINTER(ct.c_double),
            ct.POINTER(ct.c_double),
            ct.POINTER(ct.c_double),
        ]
        lib.solve.restype = ct.c_int
        lib.copy_path.argtypes = [ct.c_void_p, ct.POINTER(ct.c_int), ct.c_int]
        lib.copy_path.restype = None

        lib.grid_heap_bytes.argtypes = [ct.c_void_p]
        lib.grid_heap_bytes.restype = ct.c_size_t
    return lib


def solve(grid, start, goal, config, trace, begin, deadline):
    lib = load_kernel()
    cells = bytearray()
    for y in range(grid.height):
        if perf_counter() >= deadline:
            raise TimeoutError
        cells.extend(grid.free(x, y) for x in range(grid.width))
    handle = lib.grid_new(
        grid.width, grid.height, bytes(cells), deadline - perf_counter()
    )
    if not handle:
        if perf_counter() >= deadline:
            raise TimeoutError
        raise MemoryError("Could not allocate ACO grid")
    try:
        trace.native_bytes = lib.grid_heap_bytes(handle)
        result = NativeResult()
        array = ct.c_double * (config.rounds + 1)
        costs, times = array(), array()
        mode = ("aco", "mmas", "mmas_heuristic").index(config.aco_variant)
        offset = perf_counter() - begin
        code = lib.solve(
            handle,
            *start,
            *goal,
            config.ants,
            config.rounds,
            config.seed,
            mode,
            ct.byref(result),
            costs,
            times,
            (ct.c_double * 2)(),
        )
        trace.init_steps = result.init_steps
        trace.ant_steps = result.ant_steps
        trace.attempted = result.evaluations
        trace.completed = result.completed
        trace.generated = result.generated + result.ant_steps + result.evaluations
        trace.expanded = (
            result.init_steps + result.ant_steps + result.evaluations - result.completed
        )
        if math.isfinite(result.initial):
            trace.checks = 1 + result.completed
            trace.history = [(offset + t, c) for t, c in zip(times, costs) if c]
        if code == -3:
            raise TimeoutError
        if code < 0:
            raise RuntimeError(f"ACO solver failed with status {code}")
        if not code:
            return trace.failure("unreachable")
        xy = (ct.c_int * (2 * result.length))()
        lib.copy_path(handle, xy, result.length)
        return SearchResult(
            "success",
            tuple(zip(xy[::2], xy[1::2])),
            result.best,
            trace.expanded,
            trace.generated,
            trace.checks,
        )
    finally:
        lib.grid_free(handle)
