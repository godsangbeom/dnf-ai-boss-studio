"""Pixel geometry shared conceptually with frontend/src/collision.ts."""
from math import cos, sin, hypot, radians

RADIUS = 10
CONTACT = RADIUS + 1e-8
SPEED = 0.24  # px/ms
START = (400, 360)


def distance_to_area(a):
    """Unsigned distance to a closed damage area. Zero inside."""
    if a.type == "tracking":
        raise ValueError("tracking needs a path-specific center")
    if a.type == "circle":
        return lambda x, y: max(0, hypot(x-a.x, y-a.y) - a.radius)
    if a.type == "donut":
        def donut(x, y):
            d = hypot(x-a.x, y-a.y)
            return max(0, a.innerRadius-d, d-a.radius)
        return donut

    theta = radians(a.direction)
    c, s = cos(theta), sin(theta)
    if a.type == "line":
        def line(x, y):
            dx, dy = x-a.x, y-a.y
            u = dx*c + dy*s
            return hypot(max(0, -u, u-a.length), max(0, abs(dy*c-dx*s)-a.width/2))
        return line

    half = radians(a.angle/2)
    threshold = cos(half)
    edges = [(cos(t), sin(t)) for t in (theta-half, theta+half)]

    def sector(x, y):
        dx, dy = x-a.x, y-a.y
        d = hypot(dx, dy)
        if dx*c + dy*s >= threshold*d:
            return max(0, d-a.radius)
        best = d
        for ex, ey in edges:
            u = min(a.radius, max(0, dx*ex + dy*ey))
            best = min(best, hypot(dx-u*ex, dy-u*ey))
        return best
    return sector


def first_hit(distance, start, velocity, travel, lo, hi):
    """First colliding integer tick in [lo, hi]. Prune by the 1-Lipschitz bound."""
    x, y = start
    vx, vy = velocity

    def search(left, right):
        mid = (left + right) // 2
        t = min(mid, travel)
        d = distance(x + vx*t, y + vy*t)
        if d > CONTACT + SPEED * (right-mid):
            return None
        if left == right or left >= travel:
            return left if d <= CONTACT else None
        return search(left, mid) or search(mid+1, right)

    return search(lo, hi)
