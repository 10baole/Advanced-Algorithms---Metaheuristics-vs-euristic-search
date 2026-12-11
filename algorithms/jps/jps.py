import heapq
import math
from time import perf_counter

from common.types import Config, SearchResult

DIRS = ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1))


def octile(a, b):
    dx, dy = abs(a[0]-b[0]), abs(a[1]-b[1])
    return max(dx, dy) + (math.sqrt(2)-1)*min(dx, dy)


def can_step(grid, x, y, dx, dy):
    if not grid.free(x+dx, y+dy):
        return False
    return not (dx and dy) or (grid.free(x+dx, y) and grid.free(x, y+dy))


def forced_dirs(grid, x, y, dx, dy):
    out = []
    for s in (1, -1):
        if dy == 0:
            if not grid.free(x-dx, y+s) and grid.free(x, y+s):
                out.append((0,s))
                if grid.free(x+dx, y+s) and grid.free(x+dx, y):
                    out.append((dx,s))
        else:
            if not grid.free(x+s, y-dy) and grid.free(x+s, y):
                out.append((s,0))
                if grid.free(x+s, y+dy) and grid.free(x, y+dy):
                    out.append((s,dy))
    return out


def has_forced(grid, x, y, dx, dy):
    for s in (1,-1):
        if dy == 0:
            if not grid.free(x-dx, y+s) and grid.free(x,y+s):
                return True
        elif not grid.free(x+s, y-dy) and grid.free(x+s, y):
            return True
    return False


def jump_straight(grid, x, y, dx, dy, goal, counters):
    while True:
        if not grid.free(x+dx, y+dy):
            return None
        x, y = x+dx, y+dy
        counters[0] += 1
        if (x,y)==goal or has_forced(grid,x,y,dx,dy):
            return x,y


def jump_diagonal(grid, x, y, dx, dy, goal, counters):
    while True:
        if not can_step(grid,x,y,dx,dy):
            return None
        x, y = x+dx, y+dy
        counters[0] += 1
        if (x,y)==goal:
            return x,y
        if jump_straight(grid,x,y,dx,0,goal,counters) is not None or jump_straight(grid,x,y,0,dy,goal,counters) is not None:
            return x,y


def successor_dirs(grid, x, y, parent_dir):
    if parent_dir is None:
        return DIRS
    dx, dy = parent_dir
    if dx and dy:
        return ((dx,0),(0,dy),(dx,dy))
    return ((dx,dy), *forced_dirs(grid,x,y,dx,dy))


def interpolate(points):
    path=[points[0]]
    for a,b in zip(points,points[1:]):
        sx=(b[0]>a[0])-(b[0]<a[0])
        sy=(b[1]>a[1])-(b[1]<a[1])
        x,y=a
        while (x,y)!=b:
            x,y=x+sx,y+sy
            path.append((x,y))
    return tuple(path)


def plan(grid, start, goal, config: Config = Config()) -> SearchResult:
    """Uniform 2D Jump Point Search interface."""
    if len(start)!=2:
        raise TypeError("JPS supports 2D grids only")
    if not grid.free(*start) or not grid.free(*goal):
        raise ValueError("Invalid endpoint")
    deadline=perf_counter()+config.timeout
    counters=[0]
    costs={start:0.0}; parents={}; parent_dir={start:None}; queue=[]
    h=octile(start,goal)
    heapq.heappush(queue,(config.weight*h,h,start))
    closed=set(); generated=1
    while queue:
        if perf_counter()>=deadline:
            return SearchResult("timeout",(),math.inf,len(closed),generated,counters[0])
        _,_,current=heapq.heappop(queue)
        if current in closed:
            continue
        if current==goal:
            points=[goal]
            while points[-1]!=start:
                points.append(parents[points[-1]])
            return SearchResult("success",interpolate(points[::-1]),costs[goal],len(closed),generated,counters[0])
        closed.add(current)
        x,y=current
        for dx,dy in successor_dirs(grid,x,y,parent_dir[current]):
            jump=jump_diagonal if dx and dy else jump_straight
            point=jump(grid,x,y,dx,dy,goal,counters)
            if point is None or point in closed:
                continue
            cost=costs[current]+octile(current,point)
            if cost<costs.get(point,math.inf)-1e-12:
                costs[point]=cost; parents[point]=current; parent_dir[point]=(dx,dy)
                h=octile(point,goal)
                heapq.heappush(queue,(cost+config.weight*h,h,point)); generated+=1
    return SearchResult("unreachable",(),math.inf,len(closed),generated,counters[0])
