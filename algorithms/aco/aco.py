import ctypes as ct
import math
import random
import shutil
import subprocess
import tempfile
from functools import lru_cache
from itertools import product
from pathlib import Path
from time import perf_counter, thread_time_ns

from common.types import Config, SearchResult


class NativeResult(ct.Structure):
    _fields_ = [
        ("status", ct.c_int), ("length", ct.c_int), ("completed", ct.c_int),
        ("evaluations", ct.c_int), ("improved_at", ct.c_int),
        ("init_steps", ct.c_uint64), ("ant_steps", ct.c_uint64),
        ("initial", ct.c_double), ("best", ct.c_double),
    ]


_NATIVE_KERNEL = None


def _load_native_kernel():
    global _NATIVE_KERNEL
    if _NATIVE_KERNEL is not None:
        return _NATIVE_KERNEL
    compiler = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not compiler:
        raise RuntimeError("A C11 compiler is required for 2D ACO")
    source = Path(__file__).with_name("aco_kernel.c").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="aa-aco-") as tmp:
        c_file = Path(tmp) / "aco.c"
        library = Path(tmp) / "aco.so"
        c_file.write_text(source, encoding="utf-8")
        subprocess.run([compiler, "-std=c11", "-O3", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", str(c_file), "-lm", "-o", str(library)], check=True, capture_output=True, text=True)
        lib = ct.CDLL(str(library))
        lib.grid_new.argtypes = [ct.c_int, ct.c_int, ct.c_char_p]
        lib.grid_new.restype = ct.c_void_p
        lib.grid_free.argtypes = [ct.c_void_p]
        lib.grid_free.restype = None
        lib.solve.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_int, ct.c_int, ct.c_int, ct.c_int, ct.c_uint64, ct.c_int, ct.POINTER(NativeResult), ct.POINTER(ct.c_double), ct.POINTER(ct.c_double), ct.POINTER(ct.c_double)]
        lib.solve.restype = ct.c_int
        lib.copy_path.argtypes = [ct.c_void_p, ct.POINTER(ct.c_int), ct.c_int]
        lib.copy_path.restype = None
        _NATIVE_KERNEL = lib
    return _NATIVE_KERNEL


def _plan_2d(grid, start, goal, config):
    lib = _load_native_kernel()
    width, height = grid.width, grid.height
    cells = bytes(1 if grid.free(x, y) else 0 for y in range(height) for x in range(width))
    handle = lib.grid_new(width, height, cells)
    if not handle:
        raise MemoryError("Could not allocate the 2D ACO grid")
    try:
        result = NativeResult()
        status = lib.solve(handle, start[0], start[1], goal[0], goal[1], config.ants, config.rounds, config.seed, 0, ct.byref(result), None, None, None)
        if status < 0:
            raise ValueError("Invalid 2D ACO input")
        path = ()
        if status and result.length:
            xy = (ct.c_int * (2 * result.length))()
            lib.copy_path(handle, xy, result.length)
            path = tuple(zip(xy[::2], xy[1::2]))
        length = float(result.best) if result.status and math.isfinite(result.best) else math.inf
        if status == 0:
            return SearchResult("unreachable", (), math.inf, int(result.evaluations), int(result.evaluations), int(result.evaluations))
        return SearchResult("success", path, length, int(result.evaluations), int(result.evaluations), int(result.evaluations))
    finally:
        lib.grid_free(handle)


def _angles(move, previous):
    dx, dy, dz = move
    climb = math.degrees(math.atan2(abs(dz), math.hypot(dx, dy)))
    if previous is None:
        return climb, 0.0
    yaw = math.degrees(math.atan2(abs(previous[0]*dy-previous[1]*dx), previous[0]*dx+previous[1]*dy))
    return climb, yaw


def _plan_3d(grid, start, goal, config):
    begin = perf_counter()
    size = grid.size
    axis = max(range(3), key=lambda i: abs(goal[i]-start[i]))
    forward = 1 if goal[axis] > start[axis] else -1
    zlo = max(0, min(start[2], goal[2])-4)
    zhi = min(size[2]-1, max(start[2], goal[2])+4)
    moves = tuple(d for d in product((-1, 0, 1), repeat=3) if d != (0, 0, 0) and d[axis] == forward)
    allowed = {previous: frozenset(d for d in moves if _angles(d, previous)[1] <= 60.000001) for previous in (None, *moves)}

    def crossed(point, move):
        return product(*(sorted({point[i], point[i]+move[i]}) for i in range(3)))

    @lru_cache(maxsize=None)
    def options(point, previous):
        choices = []
        for move in moves:
            if move not in allowed[previous]:
                continue
            q = tuple(point[i]+move[i] for i in range(3))
            remaining = (goal[axis]-q[axis])*forward
            other_axes = [i for i in range(3) if i != axis]
            if remaining < max(abs(goal[i]-q[i]) for i in other_axes):
                continue
            if not (0 <= q[0] < size[0] and 0 <= q[1] < size[1] and zlo <= q[2] <= zhi):
                continue
            if _angles(move, previous)[0] > 45.000001:
                continue
            if any(not grid.free(*cell) for cell in crossed(point, move)):
                continue
            choices.append((q, move))
        return tuple(choices)

    exhausted = set()
    initial_path = [start]
    expanded = 0

    def initialize(point, previous):
        nonlocal expanded
        if point == goal:
            return True
        if (point, previous) in exhausted or expanded >= 20000:
            return False
        expanded += 1
        for q, move in sorted(options(point, previous), key=lambda edge: math.dist(edge[0], goal)):
            initial_path.append(q)
            if initialize(q, move):
                return True
            initial_path.pop()
        exhausted.add((point, previous))
        return False

    feasible = initialize(start, None)
    best_path = list(initial_path) if feasible else []
    if not feasible:
        return SearchResult("unreachable", (), math.inf, expanded, expanded, expanded)

    cost = sum(math.dist(a, b) for a, b in zip(best_path, best_path[1:]))
    trails = {}
    tau0 = 0.5/cost
    floor = 0.1*tau0
    rng = random.Random(config.seed)
    steps = expanded
    completed = 0

    def voxel_distance(point):
        distances = sorted(abs(point[i]-goal[i]) for i in range(3))
        a, b, c = distances
        return a*math.sqrt(3)+(b-a)*math.sqrt(2)+(c-b)

    for epoch in range(config.rounds):
        if perf_counter()-begin >= config.timeout:
            return SearchResult("timeout", (), math.inf, steps, steps, steps)
        background = max(floor, tau0*(0.8**epoch))
        for _ in range(config.ants):
            candidate = [start]
            previous = None
            while candidate[-1] != goal:
                choices = options(candidate[-1], previous)
                if not choices:
                    break
                if config.weight == 1:
                    weights = [trails.get((candidate[-1], q), background) for q, _ in choices]
                else:
                    weights = []
                    for q, _ in choices:
                        delta = (voxel_distance(candidate[-1])-voxel_distance(q))/math.dist(candidate[-1], q)
                        heuristic = (1.5+0.5*max(-1.0, min(1.0, delta)))**4
                        weights.append(trails.get((candidate[-1], q), background)*heuristic)
                q, previous = rng.choices(choices, weights=weights, k=1)[0]
                candidate.append(q)
                steps += 1
                if steps > 100000:
                    break
            if candidate[-1] == goal:
                completed += 1
                candidate_cost = sum(math.dist(a, b) for a, b in zip(candidate, candidate[1:]))
                if candidate_cost < cost:
                    best_path = list(candidate)
                    cost = candidate_cost

        elite = set(zip(best_path, best_path[1:]))
        deposit = 1/cost
        trails = {edge: min(math.inf, max(floor, 0.8*trails.get(edge, background)+(deposit if edge in elite else 0))) for edge in trails.keys() | elite}

    return SearchResult("success", tuple(best_path), cost, expanded, steps, steps)


def plan(grid, start, goal, config: Config = Config()) -> SearchResult:
    """ACO implementation with the repository-wide planner interface."""
    if not grid.free(*start) or not grid.free(*goal):
        raise ValueError("Invalid endpoint")
    if len(start) == 2:
        return _plan_2d(grid, start, goal, config)
    if len(start) == 3:
        return _plan_3d(grid, start, goal, config)
    raise TypeError("ACO supports 2D or 3D grids")
