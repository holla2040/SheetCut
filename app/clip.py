"""Shape arithmetic on closed outlines: crossings, combining, offsetting. Needs only numpy.

Outlines are lists of (x, y) in mm without a repeated last point.
"""
import math
from collections import defaultdict

import numpy as np

SNAP = 1e-4             # mm; ten times finer than anything the cutter can do


# ------------------------------------------------------------ finding neighbours and crossings

def pairs(A, B):
    """Index pairs i < j of segments A[i]-B[i] that share a grid square. Everything that touches is in there."""
    n = len(A)
    if n < 2:
        return np.zeros((0, 2), int)
    lo = np.minimum(A, B).min(0)
    size = float(max(np.maximum(A, B).max(0) - lo)) or 1.0
    length = np.hypot(*(B - A).T)
    cell = max(size / 2000, float(np.median(length)) * 1.5, float(length.sum()) / (4 * n), 1e-3)
    k = np.maximum(1, np.ceil(length / cell)).astype(int)           # long segments are looked at in pieces
    own = np.repeat(np.arange(n), k)
    f = (np.arange(len(own)) - np.repeat(np.cumsum(k) - k, k))
    a = A[own] + (B - A)[own] * (f / k[own])[:, None]
    b = A[own] + (B - A)[own] * ((f + 1) / k[own])[:, None]
    pad = 2e-3
    p = np.floor((np.minimum(a, b) - lo - pad) / cell).astype(np.int64) + 1
    q = np.floor((np.maximum(a, b) - lo + pad) / cell).astype(np.int64) + 1
    w = int(size / cell) + 5
    keys, who = [], []
    for dx in range(int((q - p)[:, 0].max()) + 1):
        for dy in range(int((q - p)[:, 1].max()) + 1):
            ok = (p[:, 0] + dx <= q[:, 0]) & (p[:, 1] + dy <= q[:, 1])
            keys.append((p[ok, 0] + dx) * w + p[ok, 1] + dy)
            who.append(own[ok])
    keys, who = np.concatenate(keys), np.concatenate(who)
    u = np.unique(keys * n + who)
    keys, who = u // n, u % n
    start = np.flatnonzero(np.r_[True, keys[1:] != keys[:-1]])
    count = np.diff(np.r_[start, len(keys)])
    after = np.repeat(start + count, count) - np.arange(len(keys)) - 1      # later members of the same square
    i = np.repeat(np.arange(len(keys)), after)
    if not len(i):
        return np.zeros((0, 2), int)
    j = i + 1 + np.arange(len(i)) - np.repeat(np.cumsum(after) - after, after)
    x, y = who[i], who[j]
    u = np.unique(np.minimum(x, y) * n + np.maximum(x, y))
    x, y = u // n, u % n
    l1, h1 = np.minimum(A, B) - pad, np.maximum(A, B) + pad
    ok = (l1[x] <= h1[y]).all(1) & (l1[y] <= h1[x]).all(1)
    return np.stack([x[ok], y[ok]], 1)


def edges(paths):
    """(starts, ends, which path) of all sides of closed outlines."""
    P = [np.asarray(p, float) for p in paths]
    if not P:
        return np.zeros((0, 2)), np.zeros((0, 2)), np.zeros(0, int)
    return np.concatenate(P), np.concatenate([np.roll(p, -1, 0) for p in P]), np.repeat(np.arange(len(P)), [len(p) for p in P])


def crossings(paths):
    """[(path i, path j, (x, y))]: places where outlines touch or cross each other or themselves."""
    A, B, who = edges(paths)
    ij = pairs(A, B)
    if not len(ij):
        return []
    i, j = ij.T
    # neighbours along the same outline always share a corner
    n = np.array([len(p) for p in paths])[who[i]]
    near = (who[i] == who[j]) & ((j - i == 1) | (j - i == n - 1))
    i, j = i[~near], j[~near]
    r, s, w = B[i] - A[i], B[j] - A[j], A[j] - A[i]
    den = r[:, 0] * s[:, 1] - r[:, 1] * s[:, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (w[:, 0] * s[:, 1] - w[:, 1] * s[:, 0]) / den
        u = (w[:, 0] * r[:, 1] - w[:, 1] * r[:, 0]) / den
    hit = (np.abs(den) > 1e-12) & (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1)
    at = A[i[hit]] + r[hit] * t[hit][:, None]
    return [(int(a), int(b), (float(p[0]), float(p[1]))) for a, b, p in zip(who[i[hit]], who[j[hit]], at)]


# ------------------------------------------------------------ inside or outside

def windings(pts, A, B, group, groups):
    """How many times each group's outlines go round each point: array (points, groups)."""
    out = np.zeros((len(pts), groups), np.int32)
    if not len(pts) or not len(A):
        return out
    y0, y1 = np.minimum(A[:, 1], B[:, 1]), np.maximum(A[:, 1], B[:, 1])
    lo, hi = y0.min(), y1.max()
    rows = int(min(2000, max(1, len(A) // 8)))
    h = (hi - lo) / rows or 1.0
    row = np.clip(((pts[:, 1] - lo) / h).astype(int), 0, rows - 1)
    a, b = np.clip(((y0 - lo) / h).astype(int) - 1, 0, rows - 1), np.clip(((y1 - lo) / h).astype(int) + 1, 0, rows - 1)
    k = b - a + 1
    seg = np.repeat(np.arange(len(A)), k)
    srow = np.repeat(a, k) + np.arange(len(seg)) - np.repeat(np.cumsum(k) - k, k)
    o = np.argsort(srow, kind="stable")
    seg, srow = seg[o], srow[o]
    qo = np.argsort(row, kind="stable")
    for r in np.unique(row):
        q = qo[np.searchsorted(row, r, "left", qo):np.searchsorted(row, r, "right", qo)]
        s = seg[np.searchsorted(srow, r, "left"):np.searchsorted(srow, r, "right")]
        for at in range(0, len(q), 400):
            qq = q[at:at + 400]
            x, y = pts[qq, 0][:, None], pts[qq, 1][:, None]
            up, down = (A[s, 1] <= y) & (B[s, 1] > y), (B[s, 1] <= y) & (A[s, 1] > y)
            i, j = np.nonzero(up | down)
            t = s[j]
            px, py = pts[qq[i], 0], pts[qq[i], 1]
            left = A[t, 0] + (py - A[t, 1]) / (B[t, 1] - A[t, 1]) * (B[t, 0] - A[t, 0]) > px
            np.add.at(out, (qq[i[left]], group[t[left]]), np.where(up[i[left], j[left]], 1, -1))
    return out


def nesting(paths):
    """For each outline, the indexes of the outlines around it."""
    box = np.array([[*np.min(p, 0), *np.max(p, 0)] for p in paths]).reshape(-1, 4)
    out = []
    P = [np.asarray(p, float) for p in paths]
    for i, p in enumerate(P):
        b = box[i]
        near = np.flatnonzero((box[:, 0] <= b[0]) & (box[:, 1] <= b[1]) & (box[:, 2] >= b[2]) & (box[:, 3] >= b[3]))
        x, y = p[0]
        mine = []
        for j in near:
            if j == i:
                continue
            a, c = P[j], np.roll(P[j], -1, 0)
            m = (a[:, 1] > y) != (c[:, 1] > y)
            if np.count_nonzero(x < (c[m, 0] - a[m, 0]) * (y - a[m, 1]) / (c[m, 1] - a[m, 1]) + a[m, 0]) % 2:
                mine.append(int(j))
        out.append(mine)
    return out


def area(p):
    a = np.asarray(p, float)
    a = a - a[0]
    x, y = a.T
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


# ------------------------------------------------------------ combining

def region(paths, group, keep):
    """Outline of the area where keep(windings) is true; windings has one column per group.

    Outer outlines come back counter-clockwise and holes clockwise (seen with Y up).
    """
    paths, group = zip(*[(p, g) for p, g in zip(paths, group) if len(p) > 2]) if paths else ((), ())
    if not paths:
        return []
    groups = max(group) + 1
    for attempt in range(4):
        moved = paths
        if attempt:         # exactly overlapping sides can defeat it; nudge the later groups by a hair
            moved = [[(x + g * 3.1e-4 * attempt, y + g * 1.7e-4 * attempt) for x, y in p] for p, g in zip(paths, group)]
        got = _region(moved, np.array(group), groups, keep)
        if got is not None:
            return got
    raise ValueError("these shapes couldn't be combined; try moving one very slightly")


def _region(paths, group, groups, keep):
    A, B, who = edges(paths)
    A, B, g = np.round(A / SNAP), np.round(B / SNAP), group[who]
    for _ in range(6):                          # split where they cross, until nothing new turns up
        ok = (A != B).any(1)
        A, B, g = A[ok], B[ok], g[ok]
        cut, at = _splits(A, B)
        if not len(cut):
            break
        A, B, g = _split(A, B, g, cut, at)
    ok = (A != B).any(1)
    A, B, g = A[ok], B[ok], g[ok]
    if not len(A):
        return []
    flip = (A[:, 0] > B[:, 0]) | ((A[:, 0] == B[:, 0]) & (A[:, 1] > B[:, 1]))
    lo, hi = np.where(flip[:, None], B, A), np.where(flip[:, None], A, B)
    _, one = np.unique(np.concatenate([lo, hi], 1), axis=0, return_index=True)
    lo, hi = lo[one], hi[one]
    d = hi - lo
    n = np.stack([-d[:, 1], d[:, 0]], 1) / np.hypot(*d.T)[:, None] * 0.1
    mid = (lo + hi) / 2
    w = windings(np.concatenate([mid + n, mid - n]), A, B, g, groups)
    left, right = np.asarray(keep(w[:len(lo)]), bool), np.asarray(keep(w[len(lo):]), bool)
    go, back = left & ~right, right & ~left
    S, E = np.concatenate([lo[go], hi[back]]), np.concatenate([hi[go], lo[back]])
    return _stitch(S, E)


def _splits(A, B):
    ij = pairs(A * SNAP, B * SNAP)
    if not len(ij):
        return np.zeros(0, int), np.zeros((0, 2))
    i, j = ij.T
    r, s, w = B[i] - A[i], B[j] - A[j], A[j] - A[i]
    den = r[:, 0] * s[:, 1] - r[:, 1] * s[:, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (w[:, 0] * s[:, 1] - w[:, 1] * s[:, 0]) / den
        u = (w[:, 0] * r[:, 1] - w[:, 1] * r[:, 0]) / den
    hit = (np.abs(den) > 1e-9) & (t > 0) & (t < 1) & (u > 0) & (u < 1)
    p = np.round(A[i[hit]] + r[hit] * t[hit][:, None])
    cut, at = [i[hit], j[hit]], [p, p]
    # corners that lie on another side, which also covers sides that overlap
    for a, b in ((i, j), (j, i)):
        d = B[a] - A[a]
        L2 = (d * d).sum(1)
        for q in (A[b], B[b]):
            v = q - A[a]
            f = (v * d).sum(1) / L2
            off = np.abs(v[:, 0] * d[:, 1] - v[:, 1] * d[:, 0]) / np.sqrt(L2)
            on = (off < 0.75) & (f > 0) & (f < 1)
            cut.append(a[on])
            at.append(q[on])
    cut, at = np.concatenate(cut), np.concatenate(at)
    new = (at != A[cut]).any(1) & (at != B[cut]).any(1)
    return cut[new], at[new]


def _split(A, B, g, cut, at):
    d = B[cut] - A[cut]
    f = ((at - A[cut]) * d).sum(1)
    o = np.lexsort((f, cut))
    cut, at = cut[o], at[o]
    keep = np.ones(len(A), bool)
    keep[cut] = False
    first, last = np.r_[True, cut[1:] != cut[:-1]], np.r_[cut[1:] != cut[:-1], True]
    s = np.concatenate([A[keep], np.where(first[:, None], A[cut], np.roll(at, 1, 0)), at[last]])
    e = np.concatenate([B[keep], at, B[cut[last]]])
    return s, e, np.concatenate([g[keep], g[cut], g[cut[last]]])


def _stitch(S, E):
    """Join directed sides into outlines, turning as sharply left as possible where several meet."""
    nxt = defaultdict(list)
    S, E = [tuple(p) for p in S.tolist()], [tuple(p) for p in E.tolist()]
    for i, p in enumerate(S):
        nxt[p].append(i)
    used, out = [False] * len(S), []
    for k in range(len(S)):
        if used[k]:
            continue
        run, i = [], k
        while True:
            used[i] = True
            run.append(S[i])
            here = E[i]
            if here == S[k]:
                break
            free = [j for j in nxt[here] if not used[j]]
            if not free:
                return None
            if len(free) > 1:
                a = math.atan2(here[1] - S[i][1], here[0] - S[i][0])
                turn = lambda j: (math.atan2(E[j][1] - here[1], E[j][0] - here[0]) - a + math.pi) % (2 * math.pi)
                i = max(free, key=turn)
            else:
                i = free[0]
        run = tidy(run)
        if len(run) > 2:
            out.append([(x * SNAP, y * SNAP) for x, y in run])
    return out


def tidy(p, off=0.8):
    """Drop points that sit on a straight side (within `off`, in the outline's own units)."""
    n = len(p)
    if n < 4:
        return p
    out = [p[0]]
    skipped = []
    for i in range(1, n + 1):
        a, b, c = out[-1], p[i % n], p[(i + 1) % n]
        dx, dy = c[0] - a[0], c[1] - a[1]
        L = math.hypot(dx, dy)
        if i < n and L > 0 and all(abs((q[0] - a[0]) * dy - (q[1] - a[1]) * dx) <= off * L and
                                   0 <= (q[0] - a[0]) * dx + (q[1] - a[1]) * dy <= L * L for q in skipped + [b]) and len(skipped) < 50:
            skipped.append(b)
        elif i < n:
            out.append(b)
            skipped = []
    return out


KEEP = {"union": lambda w: (w % 2 != 0).any(1), "intersect": lambda w: (w % 2 != 0).all(1),
        "subtract": lambda w: (w[:, 0] % 2 != 0) & ~(w[:, 1:] % 2 != 0).any(1),
        "exclude": lambda w: (w % 2 != 0).sum(1) % 2 != 0}


def combine(shapes, op):
    """shapes: a list of outline lists, each filled even-odd. op: union, subtract, intersect or exclude."""
    return region([p for s in shapes for p in s], [i for i, s in enumerate(shapes) for _ in s], KEEP[op])


# ------------------------------------------------------------ offsetting

def shift(p, d, join="miter", tol=0.005):
    """The raw offset outline, loops and all. d > 0 grows a counter-clockwise outline."""
    a = np.asarray(p, float)
    e = np.roll(a, -1, 0) - a
    L = np.hypot(*e.T)
    a, e, L = a[L > 1e-7], e[L > 1e-7], L[L > 1e-7]
    n2 = np.stack([e[:, 1], -e[:, 0]], 1) / L[:, None]
    n1 = np.roll(n2, 1, 0)
    dot, cross = (n1 * n2).sum(1), n1[:, 0] * n2[:, 1] - n1[:, 1] * n2[:, 0]
    out = []
    for q, u, v, c, s in zip(a.tolist(), n1.tolist(), n2.tolist(), dot.tolist(), cross.tolist()):
        if c > 0.9999 or (join == "plain" and 1 + c > 0.3):       # plain: leaves any loops for the caller to find
            k = d / (1 + c)
            out.append((q[0] + (u[0] + v[0]) * k, q[1] + (u[1] + v[1]) * k))
        elif s * d < 0:                         # inner corner: go through the corner itself, the loop is removed later
            out += [(q[0] + u[0] * d, q[1] + u[1] * d), (q[0], q[1]), (q[0] + v[0] * d, q[1] + v[1] * d)]
        elif join == "round":
            t = math.atan2(s, c)
            m = max(1, math.ceil(abs(t) / (2 * math.acos(max(0.0, 1 - min(tol / abs(d), 0.5))))))
            x = math.atan2(u[1], u[0])
            out += [(q[0] + math.cos(x + t * i / m) * d, q[1] + math.sin(x + t * i / m) * d) for i in range(m + 1)]
        elif join == "miter" and 1 + c > 0.3:
            k = d / (1 + c)
            out.append((q[0] + (u[0] + v[0]) * k, q[1] + (u[1] + v[1]) * k))
        else:
            out += [(q[0] + u[0] * d, q[1] + u[1] * d), (q[0] + v[0] * d, q[1] + v[1] * d)]
    return out


def oriented(paths):
    """Outer outlines counter-clockwise, holes clockwise, by how deeply they are nested."""
    around = nesting(paths)
    return [list(p) if (area(p) > 0) == (len(a) % 2 == 0) else list(p)[::-1] for p, a in zip(paths, around)]


def offset(paths, d, join="round", tol=0.005):
    """Grow (d > 0) or shrink a filled shape, holes included. Outlines must not cross each other."""
    if abs(d) < 1e-9:
        return [list(p) for p in paths]
    raw = [shift(p, d, join, tol) for p in oriented(paths) if len(p) > 2]
    return region(raw, [0] * len(raw), lambda w: w[:, 0] > 0)
