"""Shapes on the bed -> cutting order and G-code. Built for layouts with hundreds of parts.

The rules match tools/metalfab_gcode.py, which made the first good cuts; its writer and its
independent checker still produce and re-read every file. Everything is in bed mm, Y down.
"""
import math
from collections import defaultdict
from dataclasses import replace

import numpy as np

import clip
import drawio

g = drawio.g
SIDES = ("auto", "inside", "outside", "line")


class Problem(g.JobError):
    """A JobError that knows where on the bed, and which shapes, so the screen can point at them."""

    def __init__(self, text, at=None, shapes=()):
        super().__init__(text)
        self.at, self.shapes = at, [s for s in shapes if s is not None]


def number(v, name, lo, hi):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise g.JobError(f"{name} must be a number from {lo:g} to {hi:g}")
    return float(v)


def layer_settings(d):
    n = lambda k, lo, hi: number(d.get(k), f"{k} on layer {d.get('name', '?')}", lo, hi)
    s = g.Settings(speed=n("speed", 1, 400), power=n("power", 1, 100), height=n("height", 0.1, 20))
    side = d.get("side", "auto")
    if side not in SIDES:
        raise g.JobError("unknown kerf side")
    if d.get("lead_shape", "straight") not in ("straight", "curved"):
        raise g.JobError("unknown lead-in shape")
    return s, dict(curved=d.get("lead_shape") == "curved", kerf=n("kerf", 0, 2), lead=n("lead", 0, 20), tabs=int(n("tabs", 0, 50)), tab_size=n("tab_size", 0.05, 20),
                   overcut=n("overcut", 0, 20), corner=d.get("start") == "corner", side=side)


class Contour:
    __slots__ = ("pts", "shape", "layer", "side", "hole", "start", "around", "bare")


def outlines(shapes, layers):
    """Closed contours and open lines from the shapes, with loose ends on the same layer joined."""
    closed, loose, notes = [], defaultdict(list), []
    for k, s in enumerate(shapes):
        if s["layer"] not in layers:
            raise g.JobError("a shape is on a layer that doesn't exist")
        for p in s["paths"]:
            pts = g.clean(drawio.flatten(p))
            if not all(math.isfinite(v) for q in pts for v in q):
                raise g.JobError("a shape has a bad position")
            if len(pts) > 2 and (p["closed"] or math.dist(pts[0], pts[-1]) < g.JOIN):
                closed.append((pts[:-1] if math.dist(pts[0], pts[-1]) < g.JOIN else pts, k))
            elif len(pts) > 1:
                loose[s["layer"]].append((pts, k))
    opened = []
    for layer, ps in loose.items():
        where = {(round(x, 6), round(y, 6)): k for p, k in ps for x, y in p}
        if len(ps) > 1500:
            raise g.JobError("there are over 1500 loose lines; join them into outlines first")
        c, o = g.join_paths([p for p, _ in ps])
        find = lambda p: next((where[q] for q in ((round(x, 6), round(y, 6)) for x, y in p) if q in where), None)
        closed += [(p, find(p)) for p in c]
        opened += [(p, find(p), layer) for p in o]
        if c:
            notes.append(f"joined loose lines into {len(c)} closed outline(s)")
    out, trimmed, twice, seen = [], 0, 0, defaultdict(list)
    for p, k in closed:
        t = g.trim_seam(p)
        trimmed += t is not p
        t = clip.tidy([tuple(q) for q in t], 1e-4) if len(t) > 60 else t
        a = clip.area(t) if len(t) > 2 else 0
        if abs(a) < 1e-4 and (len(t) < 4 or not clip.crossings([t])):
            continue                            # nothing there; a figure eight is kept so it can be reported
        x0, y0 = np.min(t, 0)
        key = (round(x0 * 20), round(y0 * 20))
        same = any(abs(abs(a) - abs(b)) < 0.01 and all(min(math.dist(q, v) for v in u) < 0.01 for q in t[:4])
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1) for b, u in seen.get((key[0] + dx, key[1] + dy), ()))
        if same:
            twice += 1
            continue
        seen[key].append((a, t))
        c = Contour()
        c.pts, c.shape, c.layer, c.start, c.bare = t, k, shapes[k]["layer"], shapes[k].get("start"), False
        c.side = shapes[k].get("side") or "auto"
        out.append(c)
    if trimmed:
        notes.append(f"trimmed a tiny overlap (under 0.1 mm) where {trimmed} outline(s) close")
    if twice:
        notes.append(f"{twice} outline(s) were drawn twice; each is cut once")
    return out, opened, notes


def kerf_line(c, kerf):
    """The contour moved half a kerf to the scrap side. Returns a list; fine details may split or vanish."""
    d = kerf / 2 * (-1 if c.hole else 1)
    p = c.pts if clip.area(c.pts) > 0 else c.pts[::-1]
    q = clip.shift(p, d, "plain")
    if len(q) == len(p):        # a plain shift is right if no side turned round and nothing crosses
        a, b = np.asarray(p), np.asarray(q)
        if (((np.roll(a, -1, 0) - a) * (np.roll(b, -1, 0) - b)).sum(1) > 0).all():
            return [q], False
    return clip.offset([p], d, "miter"), True


def lead(c, own, near, length, corner, curved=False):
    """Points with a lead-in on the scrap side, its length, and how many points it has; None if there is no room.

    A corner start runs straight into the first side. Any other start turns 90 degrees onto the line, or with
    `curved` runs onto it along an eighth of a circle, so the head needn't slow for a turn.

    near = (A, B) sides of every finished edge close by, this contour's own included.
    """
    P = np.asarray(own)
    n = len(P)
    sgn = 1 if clip.area(own) > 0 else -1
    e = np.roll(P, -1, 0) - P
    L = np.hypot(*e.T)
    order = np.argsort(-np.round(L, 3), kind="stable")
    A, B = near
    AB = B - A
    LL = np.maximum((AB * AB).sum(1), 1e-18)

    def clear(p, d):
        t = np.clip(((p - A) * AB).sum(1) / LL, 0, 1)
        v = p - A - AB * t[:, None]
        return (v * v).sum(1).min() >= d * d

    def free(p, q):
        r, w = q - p, A - p
        den = r[0] * AB[:, 1] - r[1] * AB[:, 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (w[:, 0] * AB[:, 1] - w[:, 1] * AB[:, 0]) / den
            u = (w[:, 0] * r[1] - w[:, 1] * r[0]) / den
        return not ((np.abs(den) > 1e-12) & (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1)).any()

    def within(p):
        a, b = P, np.roll(P, -1, 0)
        m = (a[:, 1] > p[1]) != (b[:, 1] > p[1])
        return np.count_nonzero(p[0] < (b[m, 0] - a[m, 0]) * (p[1] - a[m, 1]) / (b[m, 1] - a[m, 1]) + a[m, 0]) % 2 == 1

    if corner and not c.hole:
        pick = order if not c.start else np.argsort(np.hypot(*(P - c.start).T), kind="stable")
        for i in pick[:60]:
            z, a, b = P[i - 1], P[i], P[(i + 1) % n]
            turn = math.atan2(b[1] - a[1], b[0] - a[0]) - math.atan2(a[1] - z[1], a[0] - z[0])
            turn = sgn * ((turn + math.pi) % (2 * math.pi) - math.pi)
            if not math.radians(45) <= turn <= math.radians(135):
                continue
            u = e[i] / L[i]
            s, by = a - u * length, a - u * 1e-3
            if (s >= 0).all() and (s <= g.BED).all() and not within(s) and clear(s, min(length, 0.5) * 0.6) and free(by, s):
                k = int(i)
                return [tuple(s)] + own[k:] + own[:k] + [own[k]], length, 1
    if c.start:
        order = np.argsort(np.hypot(*(P + e / 2 - c.start).T), kind="stable")
    for k in (length, length / 2, length / 3) if curved else ():
        if k < 0.7:             # a shorter curve would start almost on the finished edge; straight is better
            break
        for i in order[:60]:
            if L[i] < 1e-6:
                continue
            m = P[i] + e[i] / 2
            v = np.array([e[i][1], -e[i][0]]) / L[i] * sgn * (-1 if c.hole else 1)
            t = math.pi / 4 * np.arange(8, -1, -1) / 8          # angle still to go, down to 0 where it joins
            R = k / (math.pi / 4)
            off = R * (1 - np.cos(t))
            arc = m + v * off[:, None] - e[i] / L[i] * (R * np.sin(t))[:, None]
            arc[-1] = m + v * 1e-3
            if ((arc >= 0).all() and (arc <= g.BED).all() and within(arc[0]) == c.hole
                    # a round hole curves toward the arc, so close to the join the gap is less than on a straight side
                    and clear(arc[0], min(off[0], 0.5) * 0.6) and all(clear(q, min(o, 0.5) * 0.25) for q, o in zip(arc[1:-1], off[1:]))
                    and all(free(a, b) for a, b in zip(arc, arc[1:]))):
                i, m = int(i), (float(m[0]), float(m[1]))
                return [(float(x), float(y)) for x, y in arc[:-1]] + g.clean([m] + own[i + 1:] + own[:i + 1] + [m]), k, 8
    for k in (length, length / 2, length / 4):
        if k < 0.25:
            break
        for i in order[:60]:
            if L[i] < 1e-6:
                continue
            m = P[i] + e[i] / 2
            v = np.array([e[i][1], -e[i][0]]) / L[i] * sgn * (-1 if c.hole else 1)
            s = m + v * k
            if within(s) != c.hole or not ((s >= 0).all() and (s <= g.BED).all()):
                continue
            if clear(s, min(k, 0.5) * 0.9) and free(m + v * 1e-3, s):
                i = int(i)
                m = (float(m[0]), float(m[1]))
                return [tuple(s)] + g.clean([m] + own[i + 1:] + own[:i + 1] + [m]), k, 1
    return None


def plan(shapes, layers):
    """shapes: [{"paths", "layer", "side"?, "start"?}] in bed mm. layers: {id: settings dict}, in cutting order.

    Returns (list of g.Path_, info for the screen).
    """
    rules = {k: layer_settings(v) for k, v in layers.items()}
    C, opened, notes = outlines(shapes, rules)
    if not C and not opened:
        raise g.JobError("there is nothing to cut")
    allp = np.concatenate([np.asarray(c.pts) for c in C] + [np.asarray(p) for p, _, _ in opened])
    if allp.min() < 0 or allp.max() > g.BED:
        bad = [c.shape for c in C if np.min(c.pts) < 0 or np.max(c.pts) > g.BED] + [k for p, k, _ in opened if np.min(p) < 0 or np.max(p) > g.BED]
        raise Problem("a shape is off the bed", None, set(bad))
    x = clip.crossings([c.pts for c in C])
    if x:
        i, j, at = x[0]
        many = {C[k].shape for a, b, _ in x for k in (a, b)}
        what = "an outline crosses itself" if i == j else "two outlines touch or cross"
        raise Problem(f"{what} near X{at[0]:.1f} Y{at[1]:.1f}. Move them apart, or use Weld to join them", at, many)

    for c, a in zip(C, clip.nesting([c.pts for c in C])):
        c.around = a
    for c in C:
        side = c.side if c.side != "auto" else rules[c.layer][1]["side"]
        c.hole = len(c.around) % 2 == 1 if side in ("auto", "line") else side == "inside"
        c.side = side

    cut, owner, gone, split = [], [], [], 0
    for i, c in enumerate(C):
        kerf = 0 if c.side == "line" else rules[c.layer][1]["kerf"]
        got, rebuilt = kerf_line(c, kerf) if kerf else ([c.pts], False)
        got = [p for p in got if len(p) > 2 and (not rebuilt or abs(clip.area(p)) > kerf * kerf)] if kerf else got
        if not got:             # a slit no wider than the cut itself: run the laser along the drawn line
            gone.append(c)
            c.bare, got = True, [c.pts]
        split += len(got) > 1
        cut += got
        owner += [i] * len(got)
    x = clip.crossings(cut)
    again = {k for a, b, _ in x if a == b for k in (a,)}
    if again:                   # a plain shift that crossed itself: rebuild those properly
        new, own = [], []
        for k, (p, i) in enumerate(zip(cut, owner)):
            if k in again and not C[i].bare:
                kerf = rules[C[i].layer][1]["kerf"]
                q = C[i].pts if clip.area(C[i].pts) > 0 else C[i].pts[::-1]
                got = [r for r in clip.offset([q], kerf / 2 * (-1 if C[i].hole else 1), "miter") if abs(clip.area(r)) > kerf * kerf]
                split += len(got) > 1
                if not got:
                    gone.append(C[i])
                    C[i].bare, got = True, [C[i].pts]
            else:
                got = [p]
            new += got
            own += [i] * len(got)
        cut, owner = new, own
        x = clip.crossings(cut)
    if x:
        i, j, at = x[0]
        raise Problem(f"two cuts run into each other near X{at[0]:.1f} Y{at[1]:.1f}; the metal between them is thinner than the kerf",
                      at, {C[owner[k]].shape for k in (i, j)})
    if split:
        notes.append(f"{split} outline(s) pinch to less than the kerf and are cut as separate pieces")
    if gone:
        notes.append(f"{len(gone)} slit(s) narrower than the kerf are cut along the drawn line")

    box = np.array([[*np.min(p, 0), *np.max(p, 0)] for p in cut]).reshape(-1, 4)
    E = [(np.asarray(p), np.roll(np.asarray(p), -1, 0)) for p in cut]
    ready, short, bare, nocorner, tight, leads = [], [], [], 0, 0, {}
    for k, (p, i) in enumerate(zip(cut, owner)):
        c = C[i]
        s, r = rules[c.layer]
        pts, used, n = None, 0.0, 1        # n: points before the lead-in meets the outline
        if r["lead"] and not c.bare:
            m, b = r["lead"] + 1, box[k]
            nb = np.flatnonzero((box[:, 0] <= b[2] + m) & (box[:, 2] >= b[0] - m) & (box[:, 1] <= b[3] + m) & (box[:, 3] >= b[1] - m))
            A, B = np.concatenate([E[j][0] for j in nb]), np.concatenate([E[j][1] for j in nb])
            ok = ((np.minimum(A, B) <= b[2:] + m) & (np.maximum(A, B) >= b[:2] - m)).all(1)
            got = lead(c, p, (A[ok], B[ok]), r["lead"], r["corner"], r["curved"])
            if got:
                pts, used, n = got
                cornered = any(math.dist(pts[n], q) < 1e-9 for q in p)
                nocorner += r["corner"] and not c.hole and not cornered
                tight += r["curved"] and n == 1 and not cornered
            elif not c.hole:
                raise Problem(f"no room for a {r['lead']:g} mm lead-in near X{p[0][0]:.1f} Y{p[0][1]:.1f}; use a shorter one or move parts apart",
                              p[0], [c.shape])
        if pts is None:
            pts = p + [p[0]]
            if r["lead"]:
                bare.append(p[0])
        elif used < r["lead"]:
            short.append(used)
        t = ()
        if r["tabs"] and not c.hole:
            t = g.place_tabs(pts, used, r["tabs"], r["tab_size"], max(1.0, r["overcut"] + 0.5))
        if r["overcut"]:
            loop = pts[n:] if used else pts
            ext, d = g.along(loop, ())
            if r["overcut"] >= d[-1]:
                raise Problem("the overcut is longer than one of the outlines", p[0], [c.shape])
            ext, d = g.along(loop, (r["overcut"],))
            pts = pts + [q for q, v in zip(ext, d) if 1e-5 < v <= r["overcut"] + 1e-5]
        ready.append(g.Path_([(float(x), float(y)) for x, y in pts], t, s))
        if used:                # for the screen: start, where it meets the outline, and the outline's narrow width
            leads[id(ready[-1])] = [round(float(v), 3) for v in (*pts[0], *pts[n], min(box[k][2] - box[k][0], box[k][3] - box[k][1]))]
    if nocorner:
        notes.append(f"{nocorner} outline(s) have no square corner to start from, so they start partway along")
    if tight:
        notes.append(f"{tight} outline(s) have no room for a curved lead-in, so theirs is straight")
    if short:
        notes.append(f"lead-in shortened on {len(short)} narrow cutout(s), to {min(short):g} mm at the least")
    if bare:
        notes.append(f"{len(bare)} tiny cutout(s) have no room for a lead-in and start right on the line")
    if opened:
        notes.append(f"{len(opened)} open line(s) are cut as drawn, with no kerf or lead-in")

    order = sequence(ready, owner, C, opened, rules)
    holes = sum(c.hole for c in C)
    info = dict(notes=notes, parts=len(C) - holes, holes=holes, opened=len(opened),
                inside=[c.shape for c in C if c.hole], starts=[p.pts[0] for p, _, _ in order],
                leads=[leads[id(p)] for p, _, _ in order if id(p) in leads])
    return order, info


def around(p, C):
    """The contours an open line lies in, even partly."""
    q = np.asarray(p, float)
    q = np.concatenate([q, (q[1:] + q[:-1]) / 2])
    out = []
    for j, c in enumerate(C):
        a = np.asarray(c.pts, float)
        r = q[((q >= a.min(0)) & (q <= a.max(0))).all(1)]
        if not len(r):
            continue
        b = np.roll(a, -1, 0)
        d = np.where(b[:, 1] == a[:, 1], 1.0, b[:, 1] - a[:, 1])
        x, y = r[:, :1], r[:, 1:]
        hit = ((a[:, 1] > y) != (b[:, 1] > y)) & (x < (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / d + a[:, 0])
        if (hit.sum(1) % 2).any():
            out.append(j)
    return out


def sequence(ready, owner, C, opened, rules):
    """Open lines first, then nearest next, but always the inside of a part before its outline; one layer at a time."""
    todo = [(g.Path_(p, (), rules[l][0]), None, l) for p, _, l in opened] + [(r, i, C[i].layer) for r, i in zip(ready, owner)]
    rank = {k: n for n, k in enumerate(rules)}
    inner = defaultdict(int)            # contours still uncut inside each contour
    for i in owner:
        for j in C[i].around:
            inner[j] += 1
    lines = {k: around(p, C) for k, (p, _, _) in enumerate(opened)}
    for js in lines.values():
        for j in js:
            inner[j] += 1
    P = np.array([t[0].pts[0] for t in todo])
    stage = np.array([rank[t[2]] * 2 + (t[1] is not None) for t in todo])
    held = np.array([t[1] is not None and inner[t[1]] > 0 for t in todo])
    left = np.ones(len(todo), bool)
    kids = defaultdict(list)
    for k, t in enumerate(todo):
        if t[1] is not None:
            kids[t[1]].append(k)
    order, pos = [], np.zeros(2)
    while left.any():
        can = left & ~held              # something with nothing uncut inside it always exists
        can &= stage == stage[can].min()
        k = int(np.argmin(np.where(can, ((P - pos) ** 2).sum(1), np.inf)))
        left[k] = False
        order.append(todo[k])
        pos = np.array(todo[k][0].pts[-1])
        for j in lines[k] if todo[k][1] is None else C[todo[k][1]].around:
            inner[j] -= 1
            if not inner[j]:
                held[kids[j]] = False
    return order


# ------------------------------------------------------------ finished job

def lines(moves):
    """Moves joined up for drawing: [kind, seconds, x, y, x, y, ...]."""
    out, last = [], None
    for (kind, a, b, _), t in zip(moves, times(moves)[0]):
        p = (round(a[0], 3), round(a[1], 3))
        if not out or out[-1][0] != kind or last != p:
            out.append([kind, 0.0, *p])
        last = (round(b[0], 3), round(b[1], 3))
        out[-1][1] += t
        out[-1] += last
    for m in out:
        m[1] = round(m[1], 4)
    return out


def times(moves, accel=1000.0, corner=5.0, settle=0.35):
    """Rough seconds for each move, and the average cutting speed.

    Uses the motion limits from Studio's time estimate. `settle` is a guess at the pause at each start.
    """
    if not moves:
        return [], 0.0
    P, Q = np.array([m[1] for m in moves]), np.array([m[2] for m in moves])
    V, cut = np.array([m[3] for m in moves]), np.array([m[0] != "rapid" for m in moves])
    d = np.hypot(*(Q - P).T)
    ok = np.flatnonzero(d > 1e-6)
    out = np.zeros(len(moves))
    if not len(ok):
        return out.tolist(), 0.0
    u, L, v, k = (Q - P)[ok] / d[ok][:, None], d[ok], V[ok], cut[ok]
    c = -(u[:-1] * u[1:]).sum(1)
    s, t = np.sqrt(np.clip((1 - c) / 2, 0, 1)), np.sqrt(np.clip((1 + c) / 2, 0, 1))
    R = corner ** 2 * (math.sqrt(2) - 1) / accel
    with np.errstate(divide="ignore", invalid="ignore"):
        j = np.minimum(np.where(s < 0.9999999, np.sqrt(accel * R * s / (1 - s)), 1e9),
                       np.where((s < 0.9999999) & (t > 1e-9), np.sqrt(0.5 * np.minimum(L[:-1], L[1:]) * s / t * accel), 1e9))
    j = np.where(k[:-1] == k[1:], np.minimum(np.minimum(j, v[1:]), v[:-1]), 0)
    j = [0.0, *j.tolist(), 0.0]
    n = len(L)
    for i in range(n):
        j[i + 1] = min(j[i + 1], math.sqrt(j[i] ** 2 + 2 * accel * L[i]))
    for i in range(n - 1, -1, -1):
        j[i] = min(j[i], math.sqrt(j[i + 1] ** 2 + 2 * accel * L[i]))
    a, b = np.array(j[:-1]), np.array(j[1:])
    top = np.minimum(v, np.sqrt((a * a + b * b) / 2 + accel * L))
    out[ok] = (2 * top - a - b) / accel + np.maximum(0, L - (2 * top ** 2 - a * a - b * b) / (2 * accel)) / top
    speed = float(d[cut].sum() / max(out[cut].sum(), 1e-9)) if cut.any() else 0.0
    out[~cut] += settle
    return out.tolist(), speed


def make(shapes, layers):
    order, info = plan(shapes, layers)
    data = g.write_gcode([o[0] for o in order], next(o[0].s for o in order))
    moves, _ = g.check(data)
    each, speed = times(moves)
    info.update(moves=lines(moves), cuts=len(order), seconds=round(sum(each), 1), average=round(speed), bytes=len(data),
                cut_mm=round(sum(math.dist(a, b) for k, a, b, _ in moves if k == "cut")))
    return data, info
