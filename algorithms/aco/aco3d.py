"""Sparse directed trails on the team's 26-connected voxel graph."""

import itertools
import math
import random
from time import perf_counter

from common.types import SearchResult


def distance(p, q):
    a, b, c = sorted(abs(i - j) for i, j in zip(p, q))
    return a * math.sqrt(3) + (b - a) * math.sqrt(2) + c - b


def solve(grid, start, goal, config, trace, begin, deadline):
    rng = random.Random(config.seed)
    neighbors = {}

    def options(p):
        if perf_counter() >= deadline:
            raise TimeoutError
        trace.expanded += 1
        if p not in neighbors:
            neighbors[p] = tuple(
                sorted(grid.neighbors(p), key=lambda q: distance(q, goal))
            )
        return neighbors[p]

    # A visited set across backtracking makes the initial reachability search exhaustive.
    best = [start]
    seen = {start}
    trace.generated = 1
    while best[-1] != goal:
        trace.init_steps += 1
        for q in options(best[-1]):
            if q not in seen:
                best.append(q)
                seen.add(q)
                trace.generated += 1
                break
        else:
            best.pop()
            if not best:
                return trace.failure("unreachable")
    cost = math.fsum(map(math.dist, best, best[1:]))
    trace.history.append((perf_counter() - begin, cost))
    trace.checks = 1
    floor = 0.05 / cost
    cap = math.inf if config.aco_variant == "aco" else 5 / cost
    tau0 = 0.5 / cost if math.isinf(cap) else cap
    trails = {}
    for epoch in range(config.rounds):
        background = max(floor, tau0 * 0.8**epoch)
        for _ in range(config.ants):
            trace.attempted += 1
            trace.generated += 1
            path = [start]
            seen = {start}
            length = 0.0
            while path[-1] != goal:
                p = path[-1]
                choices = [q for q in options(p) if q not in seen]
                if not choices:
                    break
                weights = [trails.get((p, q), background) for q in choices]
                if config.aco_variant == "mmas_heuristic":
                    h = distance(p, goal)
                    for i, q in enumerate(choices):
                        progress = (h - distance(q, goal)) / math.dist(p, q)
                        weights[i] *= (1.5 + 0.5 * max(-1, min(1, progress))) ** 4
                q = rng.choices(choices, weights=weights, k=1)[0]
                path.append(q)
                seen.add(q)
                trace.ant_steps += 1
                trace.generated += 1
                length += math.dist(p, q)
                # Even an obstacle-free continuation must pay the voxel lower bound.
                if length + distance(q, goal) >= cost:
                    break
            if path[-1] == goal:
                trace.completed += 1
                trace.checks += 1
                trial = math.fsum(map(math.dist, path, path[1:]))
                if trial < cost:
                    best, cost = path, trial
        elite = set(itertools.pairwise(best))
        for edge in trails.keys() | elite:
            if perf_counter() >= deadline:
                raise TimeoutError
            value = 0.8 * trails.get(edge, background) + (
                1 / cost if edge in elite else 0.0
            )
            trails[edge] = min(cap, max(floor, value))
        trace.history.append((perf_counter() - begin, cost))
    return SearchResult(
        "success", tuple(best), cost, trace.expanded, trace.generated, trace.checks
    )
