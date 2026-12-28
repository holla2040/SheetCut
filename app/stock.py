"""What metal is left, and where parts fit on it."""
import heapq
import math
from collections import defaultdict

import numpy as np

import clip

STEP = 0.5              # mm per square of the placing grid
N = 1220


def fill(paths, x0, y0, w, h, step=STEP):
    """Mask of grid squares whose middle is inside the outlines (even-odd)."""
    m = np.zeros((h, w + 1), np.int32)
    for p in paths:
        a = np.asarray(p, float)
        b = np.roll(a, -1, 0)
        lo, hi = np.minimum(a[:, 1], b[:, 1]), np.maximum(a[:, 1], b[:, 1])
        r0 = np.clip(np.ceil((lo - y0) / step - 0.5), 0, h).astype(int)
        r1 = np.clip(np.ceil((hi - y0) / step - 0.5), 0, h).astype(int)
        k = np.maximum(0, r1 - r0)
        e = np.repeat(np.arange(len(a)), k)
        if not len(e):
            continue
        r = np.repeat(r0, k) + np.arange(len(e)) - np.repeat(np.cumsum(k) - k, k)
        y = y0 + (r + 0.5) * step
        x = a[e, 0] + (y - a[e, 1]) / (b[e, 1] - a[e, 1]) * (b[e, 0] - a[e, 0])
        c = np.clip(np.ceil((x - x0) / step - 0.5), 0, w).astype(int)
        np.add.at(m, (r, c), 1)
    return np.cumsum(m, 1)[:, :-1] % 2 == 1


def edge(paths, x0, y0, w, h, step=STEP, closed=True):
    """Mask of the squares the outlines pass through."""
    m = np.zeros((h, w), bool)
    for p in paths:
        a = np.asarray(p, float)
        a, b = (a, np.roll(a, -1, 0)) if closed else (a[:-1], a[1:])
        k = np.maximum(1, np.ceil(np.hypot(*(b - a).T) / (step / 2))).astype(int)
        e = np.repeat(np.arange(len(a)), k)
        f = (np.arange(len(e)) - np.repeat(np.cumsum(k) - k, k)) / k[e]
        q = a[e] + (b - a)[e] * f[:, None]
        c, r = np.floor((q[:, 0] - x0) / step).astype(int), np.floor((q[:, 1] - y0) / step).astype(int)
        ok = (c >= 0) & (c < w) & (r >= 0) & (r < h)
        m[r[ok], c[ok]] = True
    return m


def fatten(m, r):
    """Grow a mask by r squares in every direction."""
    if r <= 0:
        return m
    n = int(math.ceil(r))
    h, w = m.shape
    out = np.zeros((h + 2 * n, w + 2 * n), np.int32)
    run = np.cumsum(np.pad(m, ((0, 0), (n + 1, 2 * n + 1))).astype(np.int32), 1)     # quick row sums
    for dy in range(-n, n + 1):
        k = int(math.sqrt(max(0, r * r - dy * dy)))
        c = np.arange(-n, w + n)
        a, b = np.clip(c - k + n, 0, run.shape[1] - 1), np.clip(c + k + n + 1, 0, run.shape[1] - 1)
        out[n + dy:n + dy + h] += run[:, b] - run[:, a]
    return out > 0


def chains(moves):
    """Each cut as one run of points. Tabs belong to the run: the metal inside is spoken for, even if it still hangs on."""
    out, pos, tab = [], None, False
    for kind, a, b, _ in moves:
        if kind == "rapid":
            if math.dist(a, b) > 1e-6 or not tab:       # after a tab the file has a move to where it already is
                pos = None
            continue
        tab = kind == "tab"
        if pos is None or math.dist(pos, a) > 1e-3:
            out.append([tuple(a)])
        out[-1].append(tuple(b))
        pos = b
    return out


def loop(p, close=1.5):
    """The closed outline inside one cut, without its lead-in, overcut or lead-out. None if it doesn't close."""
    if len(p) < 4:
        return None
    a = np.asarray(p, float)
    lo, hi = a.min(0), a.max(0)
    enough = max(1e-3, 1e-4 * float(np.prod(np.maximum(hi - lo, 1e-3))))
    near = defaultdict(list)
    for j, q in enumerate(np.floor(a / 0.01).astype(int).tolist()):
        near[tuple(q)].append(j)
    for i, (x, y) in enumerate(np.floor(a / 0.01).astype(int).tolist()):        # the first point it comes back to
        for j in sorted(j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in near.get((x + dx, y + dy), ()) if j > i + 2):
            if math.dist(p[i], p[j]) < 0.005 and abs(clip.area(p[i:j])) > enough:
                return [tuple(q) for q in p[i:j]]
    # the end may run past the start partway along a side
    s, e = a[2:-1], a[3:]
    d = e - s
    t = np.clip(((a[0] - s) * d).sum(1) / np.maximum((d * d).sum(1), 1e-18), 0, 1)
    for k in np.flatnonzero(np.hypot(*(s + d * t[:, None] - a[0]).T) < 0.01):
        if abs(clip.area(p[:k + 3])) > enough:
            return [tuple(q) for q in p[:k + 3]]
    return [tuple(q) for q in p] if math.dist(p[0], p[-1]) < close else None


def rings(cuts):
    """Outlines of the metal that cuts have taken out. A cut that starts and ends on earlier ones closes along them."""
    out, left = [], []
    for p in cuts:
        r = loop(p)
        if r:
            out.append(r)
        elif len(p) > 1:
            left.append(p)
    for p in left:                              # a side shared with a neighbor was cut with the neighbor
        r = along_others(p, out)
        if r:
            out.append(r)
    return out


def along_others(p, done, tol=0.05):
    """Close an open cut by the shortest way along finished outlines. None if its ends don't both lie on some."""
    ends, close = (p[0], p[-1]), []
    if not all(any(_off(q, r) < tol for r in done) for q in ends):
        return None
    x0, y0, x1, y1 = *map(min, zip(*p)), *map(max, zip(*p))
    for r in done:
        a = np.asarray(r)
        if (a.min(0) <= (x1 + 1, y1 + 1)).all() and (a.max(0) >= (x0 - 1, y0 - 1)).all():
            close.append(a)
    # points on each outline: its corners, the ends of this cut, and where outlines meet
    near = [np.array(ends)] + close
    links, name = defaultdict(list), lambda q: (round(q[0] / tol), round(q[1] / tol))
    for a in close:
        b = np.roll(a, -1, 0)
        d = b - a
        L2 = np.maximum((d * d).sum(1), 1e-18)
        stops = [(i, 0.0, a[i]) for i in range(len(a))]
        for o in near:
            if o is a or len(o) * len(a) > 4_000_000:
                continue
            for q in o:
                t = ((q - a) * d).sum(1) / L2
                on = np.flatnonzero((t > 0) & (t < 1) & (np.hypot(*(a + d * t[:, None] - q).T) < tol))
                stops += [(int(i), float(t[i]), q) for i in on]
        stops.sort(key=lambda s: s[:2])
        for (_, _, u), (_, _, v) in zip(stops, stops[1:] + stops[:1]):
            n = math.dist(u, v)
            links[name(u)].append((n, name(v), tuple(v)))
            links[name(v)].append((n, name(u), tuple(u)))

    def find(q):
        k = name(q)
        return next((c for dx in (0, -1, 1) for dy in (0, -1, 1) if (c := (k[0] + dx, k[1] + dy)) in links), None)
    s, e = find(ends[1]), find(ends[0])
    if s is None or e is None or s == e:
        return None
    best, came, heap = {s: 0.0}, {}, [(0.0, s)]
    while heap:
        n, k = heapq.heappop(heap)
        if k == e:
            way = []
            while k != s:
                k, q = came[k]
                way.append(q)
            r = [tuple(map(float, q)) for q in [*p, *way[::-1][:-1]]]
            return r if len(r) > 2 and abs(clip.area(r)) > 1e-2 else None
        if n > best[k]:
            continue
        for m, to, q in links[k]:
            if n + m < best.get(to, math.inf):
                best[to], came[to] = n + m, (k, q)
                heapq.heappush(heap, (n + m, to))
    return None


def _off(q, ring):
    """How far a point is from an outline."""
    a = np.asarray(ring)
    d = np.roll(a, -1, 0) - a
    t = np.clip(((q - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-18), 0, 1)
    return float(np.hypot(*(a + d * t[:, None] - q).T).min())


def used(cuts, solid=None):
    """Mask of the bed already cut away: the metal inside earlier cuts, plus the cuts themselves.

    cuts: for each job, a list of cuts as points. solid: the outlines from rings(), if already worked out.
    """
    m = np.zeros((N, N), bool)
    for ps in cuts:
        m |= edge(ps, 0, 0, N, N, closed=False)
    for r in [r for ps in cuts for r in rings(ps)] if solid is None else solid:
        m |= fill([r], 0, 0, N, N)
    return m


def free(stock, cuts, margin):
    """Mask of usable metal: inside the stock outlines, `margin` mm away from their edges and from earlier cuts.

    cuts: a mask from used(), or what used() takes.
    """
    m = fill(stock, 0, 0, N, N)
    bad = ~m | edge(stock, 0, 0, N, N) | (cuts if isinstance(cuts, np.ndarray) else used(cuts))
    n = int(math.ceil(margin / STEP))
    bad = fatten(bad, margin / STEP)[n:N + n, n:N + n] if n else bad
    return ~bad


def outer(paths):
    """Only the outlines that aren't inside another."""
    return [p for p, a in zip(paths, clip.nesting(paths)) if not a]


def spin(paths, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [[(x * c - y * s, x * s + y * c) for x, y in p] for p in paths]


def grid(part, ok, count, kerf, turns=(0,), corner="back-left"):
    """Copies of one part in straight rows, one kerf apart, so straight sides that touch are cut once.

    Returns what nest() does: one (turn, dx, dy) per copy, or None where it didn't fit.
    """
    part, best = outer(part), None
    sx, sy = "right" not in corner, "front" not in corner
    big = next(k for k in range(N, 4 * N) if _smooth(k))
    F = np.fft.rfft2((~ok).astype(np.float32), (big, big))
    for t in turns:
        q = spin(part, t)
        pts = np.concatenate([np.asarray(p) for p in q])
        lo, size = pts.min(0), np.ptp(pts, 0)
        w, h = (int(v) + 1 for v in np.ceil(size / STEP + 1e-6))
        if w >= N or h >= N:
            continue
        mid = lo + size / 2                     # a hair smaller, so a side right on a grid line doesn't claim the square outside it
        q = [[tuple(mid + (np.asarray(v) - mid) * (1 - 2e-3 / np.maximum(size, 1))) for v in p] for p in q]
        m = np.pad(fill(q, *lo, w, h) | edge(q, *lo, w, h), ((0, 1), (0, 1)))
        m = m | np.roll(m, 1, 0)                # rows don't fall on whole squares: cover the next one too
        m = m | np.roll(m, 1, 1)
        c = np.fft.irfft2(F * np.conj(np.fft.rfft2(m.astype(np.float32), (big, big))), (big, big))
        free = np.rint(c[:N - h, :N - w]) == 0
        ys, xs = np.nonzero(free)
        if not len(ys):
            continue
        px, py = size + kerf
        at = lambda first, last, pitch: np.arange(first * STEP, (last + 1) * STEP - 1e-5, pitch)
        for oy in np.arange(ys.min(), min(ys.max(), ys.min() + py / STEP) + 1, max(1, int(py / STEP / 100))):
            Y = at(oy, ys.max(), py)
            R = free[(Y / STEP + 1e-6).astype(int)]
            for ox in np.arange(xs.min(), min(xs.max(), xs.min() + px / STEP) + 1, max(1, int(px / STEP / 100))):
                X = at(ox, xs.max(), px)
                j, i = np.nonzero(R[:, (X / STEP + 1e-6).astype(int)])
                got = min(len(j), count)
                if not got or (best and got < best[0]):
                    continue
                cost = np.sort((Y[j] if sy else -Y[j]) + 0.35 * (X[i] if sx else -X[i]))[:got].sum()
                if best is None or got > best[0] or cost < best[1]:
                    best = got, cost, t, lo, Y[j], X[i]
    if best is None:
        return [None] * count
    got, _, t, lo, Y, X = best
    near = np.argsort((Y if sy else -Y) + 0.35 * (X if sx else -X), kind="stable")[:got]
    return [(t, float(X[k] - lo[0]), float(Y[k] - lo[1])) for k in near] + [None] * (count - got)


def nest(parts, ok, gap=2.0, turns=(0, 90, 180, 270), corner="back-left", progress=None):
    """Pack parts onto the usable metal, biggest first.

    parts: list of outline lists (flat points). ok: mask from free().
    Returns one (turn, dx, dy) per part, or None where it didn't fit. Turn about 0,0 first, then move.
    """
    parts = [outer(p) for p in parts]
    low = lambda ps: np.min(np.concatenate([np.asarray(p) for p in ps]), 0)
    kinds, which, known = [], [], {}
    for ps in parts:                        # copies share all the heavy work
        flat = np.concatenate([np.asarray(p) for p in ps])
        key = np.round(flat - flat.min(0), 2).tobytes()
        if key not in known:
            known[key] = len(kinds)
            kinds.append((ps, sum(abs(clip.area(p)) for p in ps)))
        which.append(known[key])
    step = STEP if len(kinds) <= 6 else 2 * STEP        # many different parts: a coarser grid is plenty
    if step > STEP:
        ok = ok[:N // 2 * 2, :N // 2 * 2].reshape(N // 2, 2, N // 2, 2).all((1, 3))
    n = len(ok)
    masks = []
    for ps, _ in kinds:
        ms = []
        for t in turns:
            q = spin(ps, t)
            lo = low(q)
            hi = np.max(np.concatenate([np.asarray(p) for p in q]), 0)
            w, h = (int(v) + 1 for v in np.ceil((hi - lo) / step + 1e-6))
            m = fill(q, *lo, w, h, step) | edge(q, *lo, w, h, step)
            if h <= n and w <= n and not any(m.shape == o[0].shape and (m == o[0]).all() for o in ms):
                r = gap / step + 1
                ms.append((m, fatten(m, r), int(math.ceil(r)), t))
        masks.append(ms)
    big = next(k for k in range(n, 4 * n) if _smooth(k))
    sx, sy = "right" not in corner, "front" not in corner
    F, blocked, first, pair = None, {}, {}, {}

    def clash(m):
        """For each position of the mask's corner: how many of its squares are blocked."""
        nonlocal F
        if F is None:
            F = np.fft.rfft2((~ok).astype(np.float32), (big, big))
        c = np.fft.irfft2(F * np.conj(np.fft.rfft2(m.astype(np.float32), (big, big))), (big, big))
        return np.rint(c[:n - m.shape[0] + 1, :n - m.shape[1] + 1]).astype(np.int32)

    def overlap(small, large):
        """How many squares collide at each relative position of two masks."""
        H, W = small.shape[0] + large.shape[0] - 1, small.shape[1] + large.shape[1] - 1
        a = np.fft.rfft2(large.astype(np.float32), (H, W)) * np.fft.rfft2(small[::-1, ::-1].astype(np.float32), (H, W))
        return np.rint(np.fft.irfft2(a, (H, W))).astype(np.int32)

    def spot(key, shape, limit):
        """Cheapest free position: near the chosen corner, judged by the part's far edge."""
        c, best = blocked[key], None
        v = c if sy else c[::-1]
        v = v if sx else v[:, ::-1]
        x = (np.arange(v.shape[1]) + shape[1]) * 0.35
        r, start = first.get(key, 0), None
        while r < len(v) and r + shape[0] + x[0] < limit:
            free = v[r:r + 32] == 0
            if free.any():
                start = r if start is None else start
                cost = np.where(free, (np.arange(r, r + len(free)) + shape[0])[:, None] + x, np.inf)
                i, j = np.unravel_index(int(np.argmin(cost)), cost.shape)
                if cost[i, j] < limit:
                    limit, best = cost[i, j], (r + int(i), int(j))
            elif start is None:
                first[key] = r + 32         # used-up rows never free up again
            r += 32
        if best:
            best = best[0] if sy else len(v) - 1 - best[0], best[1] if sx else v.shape[1] - 1 - best[1]
        return limit, best

    out, full = [None] * len(parts), set()
    waiting = np.bincount(which, minlength=len(kinds)).tolist() if which else []
    for done, i in enumerate(sorted(range(len(parts)), key=lambda i: (-kinds[which[i]][1], which[i]))):
        k = which[i]
        waiting[k] -= 1
        if k in full:
            continue
        limit, best = np.inf, None
        for v, (m, *_) in enumerate(masks[k]):
            if (k, v) not in blocked:
                blocked[k, v] = clash(m)
            limit, got = spot((k, v), m.shape, limit)
            best = (v, *got) if got else best
        if best is None:
            full.add(k)
            continue
        v, r, q = best
        m, fat, pad, t = masks[k][v]
        lo = low(spin(parts[i], t))
        out[i] = (t, float(q * step - lo[0]), float(r * step - lo[1]))
        H, W = fat.shape
        a, b, e, f = max(0, r - pad), max(0, q - pad), min(n, r - pad + H), min(n, q - pad + W)
        ok[a:e, b:f] &= ~fat[a - r + pad:e - r + pad, b - q + pad:f - q + pad]
        F = None
        for key in [key for key in blocked if not waiting[key[0]] or key[0] in full]:
            del blocked[key]
        for (kk, vv), c in blocked.items():             # tell everything still waiting about the new part
            other = masks[kk][vv][0]
            if (k, v, kk, vv) not in pair:
                pair[k, v, kk, vv] = overlap(other, fat)
            o = pair[k, v, kk, vv]
            r0, q0 = r - pad - (other.shape[0] - 1), q - pad - (other.shape[1] - 1)
            a, b = max(0, r0), max(0, q0)
            e, f = min(c.shape[0], r0 + o.shape[0]), min(c.shape[1], q0 + o.shape[1])
            if e > a and f > b:
                c[a:e, b:f] += o[a - r0:e - r0, b - q0:f - q0]
        if progress:
            progress(done + 1, len(parts))
    return out


def _smooth(k):
    for p in (2, 3, 5):
        while k % p == 0:
            k //= p
    return k == 1
