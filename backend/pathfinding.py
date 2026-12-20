"""Time-expanded directed graph. One layer per decision, collision at 1 ms."""
from math import ceil, hypot
from time import perf_counter

from geometry import CONTACT, START, SPEED, RADIUS, first_hit


class BudgetExceeded(Exception):
    pass


def grid(config, total):
    h = config.grid_px
    xs = range(START[0] - (START[0]-RADIUS)//h*h, 801-RADIUS, h)
    ys = range(START[1] - (START[1]-RADIUS)//h*h, 481-RADIUS, h)
    if len(xs)*len(ys)*(1+ceil(total/config.step_ms)) > config.max_states:
        raise BudgetExceeded
    return [(x, y) for y in ys for x in xs]


def neighbors(points, config):
    index = {p: i for i, p in enumerate(points)}
    graph = [[] for _ in points]
    h = config.grid_px
    for dx, dy in ((h, 0), (-h, 0), (0, h), (0, -h), (h, h), (h, -h), (-h, h), (-h, -h)):
        travel = hypot(dx, dy)/SPEED
        if travel > config.step_ms:
            continue
        velocity = (dx/travel, dy/travel)
        for i, (x, y) in enumerate(points):
            j = index.get((x+dx, y+dy))
            if j is not None:
                graph[i].append((j, velocity, travel))
    return graph


def restore(layers, end, points, dt):
    route = []
    i = end
    for k in reversed(range(len(layers))):
        x, y = points[i]
        route.append(dict(timeMs=k*dt, x=x, y=y))
        i = layers[k][i]
    return route[::-1]


def replay(route, hazards):
    """Replay integer key holds. Diagonal rounding must never yield a false PASS."""
    x, y = START
    path = [dict(**route[0], holdMs=0)]
    for p, q in zip(route, route[1:]):
        dx, dy = q["x"]-p["x"], q["y"]-p["y"]
        length = hypot(dx, dy)
        hold = round(length/SPEED)
        vx, vy = SPEED*dx/(length or 1), SPEED*dy/(length or 1)
        active = [a for a in hazards if a.fire <= q["timeMs"] and a.end > p["timeMs"]+1]
        for t in range(p["timeMs"]+1, q["timeMs"]+1):
            if t-p["timeMs"] <= hold:
                x = max(RADIUS, min(800-RADIUS, x+vx))
                y = max(RADIUS, min(480-RADIUS, y+vy))
            if any(a.fire <= t < a.end and a.distance(x, y) <= CONTACT for a in active):
                return None
        path.append(dict(timeMs=q["timeMs"], x=x, y=y, holdMs=hold))
    return path


def solve(points, hazards, total, config, deadline, samples):
    dt = config.step_ms
    graph = neighbors(points, config)
    start = points.index(START)
    layers = [{start: start}]
    count = len(points)
    samples.append(dict(timeMs=0, safeRatio=1, reachableRatio=1/count))
    for t in range(0, total, dt):
        if perf_counter() > deadline:
            raise BudgetExceeded
        stop = min(t+dt, total)
        active = [a for a in hazards if a.fire <= stop and a.end > t+1]
        blocked = set().union(*(a.cells for a in active))
        at_stop = set().union(*(a.cells for a in active if a.end > stop))
        prev = layers[-1]
        # Waiting is safe only if no attack touches the node throughout the interval.
        nxt = {i: i for i in prev if i not in blocked}
        last_hit = 0
        causes = set()
        for n, i in enumerate(prev):
            if n % 32 == 0 and perf_counter() > deadline:
                raise BudgetExceeded
            if i in blocked:
                hit = min(max(t+1, a.fire) for a in active if i in a.cells)
                last_hit = max(last_hit, hit)
                causes.update(a.id for a in active if i in a.cells and a.fire <= hit < a.end)
            for j, velocity, travel in graph[i]:
                if j in nxt or travel > stop-t:
                    continue
                collision = None
                for a in active:
                    lo, hi = max(1, a.fire-t), min(stop-t, a.end-1)
                    hit = first_hit(a.distance, points[i], velocity, travel, lo, hi)
                    if hit is not None:
                        collision = min(collision or hit, hit)
                        causes.add(a.id)
                if collision is None:
                    nxt[j] = i
                else:
                    last_hit = max(last_hit, t+collision)
        if not nxt:
            unsafe = set().union(*(a.cells for a in active if a.fire <= last_hit < a.end))
            samples.append(dict(timeMs=last_hit, safeRatio=1-len(unsafe)/count, reachableRatio=0))
            return None, last_hit, sorted(causes)
        samples.append(dict(timeMs=stop, safeRatio=1-len(at_stop)/count, reachableRatio=len(nxt)/count))
        layers.append(nxt)
    end = min(layers[-1], key=lambda i: hypot(points[i][0]-START[0], points[i][1]-START[1]))
    route = restore(layers, end, points, dt)
    route[-1]["timeMs"] = total
    path = replay(route, hazards)
    if perf_counter() > deadline:
        raise BudgetExceeded
    return path, None, []
