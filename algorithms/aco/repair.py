"""Greedy initialization and pheromone-guided repairs on the same grid graph."""

import heapq
import math
import random
from itertools import accumulate, pairwise
from time import perf_counter

from common.types import SearchResult


def moves(p, target):
    """All next steps on obstacle-free shortest grid paths, in 2D or 3D.

    For sorted coordinate gaps a >= b >= c we need a-b axial steps,
    b-c two-axis steps and c body diagonals. Any remaining type can go first.
    """
    gaps = sorted(
        ((abs(v - u), i) for i, (u, v) in enumerate(zip(p, target, strict=True))),
        reverse=True,
    )
    q = list(p)
    for k, (gap, i) in enumerate(gaps):
        if not gap:
            break
        q[i] += 1 if target[i] > p[i] else -1
        if k + 1 == len(gaps) or gap > gaps[k + 1][0]:
            yield tuple(q)


def distance(p, q):
    gaps = sorted(abs(i - j) for i, j in zip(p, q, strict=True))
    b, c = gaps[-2:]
    a = gaps[0] if len(gaps) == 3 else 0
    return a * math.sqrt(3) + (b - a) * math.sqrt(2) + c - b


def solve(grid, start, goal, config, trace, begin, deadline):
    rng = random.Random(config.seed)

    def check():
        if perf_counter() >= deadline:
            raise TimeoutError

    # Greedy best-first keeps alternative branches available across dead ends.
    parents = {start: None}
    queue = [(distance(start, goal), start)]
    trace.generated = 1
    while queue:
        check()
        _, p = heapq.heappop(queue)
        if p == goal:
            break
        trace.expanded += 1
        trace.init_steps += 1
        for q in grid.neighbors(p):
            if q not in parents:
                parents[q] = p
                heapq.heappush(queue, (distance(q, goal), q))
                trace.generated += 1
    else:
        return trace.failure("unreachable")
    path = []
    p = goal
    while p is not None:
        path.append(p)
        p = parents[p]
    path.reverse()
    del parents, queue
    cost = math.fsum(math.dist(p, q) for p, q in pairwise(path))
    trace.checks = 1
    trace.history.append((perf_counter() - begin, cost))
    tau0 = 0.5 / cost
    floor = 0.1 * tau0
    trails = {}
    neighbors = {}
    lower = distance(start, goal)

    def anchors():
        return (
            {p: k for k, p in enumerate(path)},
            list(accumulate((math.dist(a, b) for a, b in pairwise(path)), initial=0.0)),
        )

    index, prefix = anchors()
    for epoch in range(config.rounds):
        check()
        if cost <= lower + 1e-9:
            break
        background = max(floor, tau0 * 0.8**epoch)
        for _ in range(config.ants):
            check()
            trace.attempted += 1
            # Choose anchors, favoring short repairs while allowing long detours.
            span = min(len(path) - 1, rng.choice((4, 8, 16, 32, 64)))
            i = rng.randrange(len(path) - span)
            j = i + span
            p, target = path[i], path[j]
            if distance(p, target) >= prefix[j] - prefix[i] - 1e-9:
                continue
            segment = [p]
            trace.generated += 1
            while p != target:
                check()
                trace.expanded += 1
                if p not in neighbors:
                    neighbors[p] = set(grid.neighbors(p))
                choices = [
                    q
                    for q in moves(p, target)
                    if q in neighbors[p] and i < index.get(q, j) <= j
                ]
                if not choices:
                    break
                # A square root dampens early concentration on the incumbent.
                weights = [math.sqrt(trails.get((p, q), background)) for q in choices]
                p = rng.choices(choices, weights=weights, k=1)[0]
                segment.append(p)
                trace.ant_steps += 1
                trace.generated += 1
            if p == target:
                trace.completed += 1
                trace.checks += 1
                path[i : j + 1] = segment
                cost = math.fsum(math.dist(a, b) for a, b in pairwise(path))
                index, prefix = anchors()
                if cost <= lower + 1e-9:
                    break
        elite = set(pairwise(path))
        for edge in trails.keys() | elite:
            check()
            value = 0.8 * trails.get(edge, background) + (
                1 / cost if edge in elite else 0.0
            )
            if value <= floor and background <= floor:
                trails.pop(edge, None)
            else:
                trails[edge] = value
        trace.history.append((perf_counter() - begin, cost))
    return SearchResult(
        "success", tuple(path), cost, trace.expanded, trace.generated, trace.checks
    )
