"""Shapes on the bed -> cutting order and G-code. Built for layouts with hundreds of parts.

The rules match tools/metalfab_gcode.py, which made the first good cuts; its writer and its
independent checker still produce and re-read every file. Everything is in bed mm, Y down.
"""
import heapq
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


def pierces(rows, layer):
    """Up to two steps, each [power %, ms, height mm, duty %, Hz, wait ms]."""
    if not isinstance(rows, (list, tuple)) or len(rows) > 2 or any(not isinstance(r, (list, tuple)) or len(r) != 6 for r in rows):
        raise g.JobError(f"piercing on layer {layer} takes up to two steps of six numbers")
    n = lambda v, what, lo, hi: number(v, f"pierce {what} on layer {layer}", lo, hi)
    return tuple(g.Pierce(n(a, "power", 1, 100), round(n(b, "time", 1, 5000)), n(c, "height", 0.1, 20), n(e, "duty", 1, 100), round(n(f, "frequency", 1, 50000)), round(n(h, "wait", 0, 5000)))
                 for a, b, c, e, f, h in rows)


def layer_settings(d):
    n = lambda k, lo, hi: number(d.get(k), f"{k} on layer {d.get('name', '?')}", lo, hi)
    s = g.Settings(speed=n("speed", 1, 400), power=n("power", 1, 100), height=n("height", 0.1, 20), pierces=pierces(d.get("pierces") or (), d.get("name", "?")))
    if d.get("soft_len"):
        s = replace(s, soft_len=n("soft_len", 0, 50), soft_speed=n("soft_speed", 1, 400), soft_height=n("soft_height", 0, 20))
        if 0 < s.soft_height < 0.1:
            raise g.JobError(f"slow start height on layer {d.get('name', '?')} must be 0.1 mm or more, or 0 for the same height")
    if d.get("corner_power"):
        s = replace(s, corner_duty=n("corner_power", 10, 100))
    side = d.get("side", "auto")
    if side not in SIDES:
        raise g.JobError("unknown kerf side")
    if d.get("lead_shape", "straight") not in ("straight", "curved"):
        raise g.JobError("unknown lead-in shape")
    return s, dict(curved=d.get("lead_shape") == "curved", lead_out=number(d.get("lead_out", 0), f"lead-out on layer {d.get('name', '?')}", 0, 20), kerf=n("kerf", 0, 2), lead=n("lead", 0, 20), tabs=int(n("tabs", 0, 50)), tab_size=n("tab_size", 0.05, 20),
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


class Room:
    """Is there room for a lead near one outline? near = (A, B) sides of every finished edge close by, its own included."""

    def __init__(self, own, near, others=()):
        self.P, (self.A, self.B), self.others = np.asarray(own), near, [np.asarray(o) for o in others]
        self.AB = self.B - self.A
        self.LL = np.maximum((self.AB * self.AB).sum(1), 1e-18)

    def clear(self, p, d):
        t = np.clip(((p - self.A) * self.AB).sum(1) / self.LL, 0, 1)
        v = p - self.A - self.AB * t[:, None]
        return (v * v).sum(1).min() >= d * d

    def free(self, p, q):
        r, w, AB = q - p, self.A - p, self.AB
        den = r[0] * AB[:, 1] - r[1] * AB[:, 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (w[:, 0] * AB[:, 1] - w[:, 1] * AB[:, 0]) / den
            u = (w[:, 0] * r[1] - w[:, 1] * r[0]) / den
        return not ((np.abs(den) > 1e-12) & (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1)).any()

    def scrap(self, p, hole):
        """On the bed, on the scrap side of its own outline, and not in a part that shares a side with it."""
        return (p >= 0).all() and (p <= g.BED).all() and within(self.P, p) == hole and not any(within(o, p) for o in self.others)


def within(P, p):
    a, b = P, np.roll(P, -1, 0)
    m = (a[:, 1] > p[1]) != (b[:, 1] > p[1])
    return np.count_nonzero(p[0] < (b[m, 0] - a[m, 0]) * (p[1] - a[m, 1]) / (b[m, 1] - a[m, 1]) + a[m, 0]) % 2 == 1


def lead(c, own, room, length, corner, curved=False, toward=None):
    """Points with a lead-in on the scrap side, its length, and how many points it has; None if there is no room.

    A corner start runs straight into the first side. Any other start turns 90 degrees onto the line, or with
    `curved` runs onto it along an eighth of a circle, so the head needn't slow for a turn.
    toward: start as near as possible to this place, unless the user chose one.
    """
    P = room.P
    n = len(P)
    sgn = 1 if clip.area(own) > 0 else -1
    e = np.roll(P, -1, 0) - P
    L = np.hypot(*e.T)
    order = np.argsort(-np.round(L, 3), kind="stable")
    clear, free, scrap = room.clear, room.free, room.scrap
    want = c.start or toward
    if corner and not c.hole:
        pick = order if not want else np.argsort(np.hypot(*(P - want).T), kind="stable")
        for i in pick[:60]:
            z, a, b = P[i - 1], P[i], P[(i + 1) % n]
            turn = math.atan2(b[1] - a[1], b[0] - a[0]) - math.atan2(a[1] - z[1], a[0] - z[0])
            turn = sgn * ((turn + math.pi) % (2 * math.pi) - math.pi)
            if not math.radians(45) <= turn <= math.radians(135):
                continue
            u = e[i] / L[i]
            s, by = a - u * length, a - u * 1e-3
            if scrap(s, False) and clear(s, min(length, 0.5) * 0.6) and free(by, s):
                k = int(i)
                return [tuple(s)] + own[k:] + own[:k] + [own[k]], length, 1
    if want:
        order = np.argsort(np.hypot(*(P + e / 2 - want).T), kind="stable")
        if not c.start:         # a long side hides the start best, so only move to one about as long
            order = order[L[order] >= 0.8 * L.max()]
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
            if ((arc >= 0).all() and (arc <= g.BED).all() and scrap(arc[0], c.hole)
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
            if scrap(s, c.hole) and clear(s, min(k, 0.5) * 0.9) and free(m + v * 1e-3, s):
                i = int(i)
                m = (float(m[0]), float(m[1]))
                return [tuple(s)] + g.clean([m] + own[i + 1:] + own[:i + 1] + [m]), k, 1
    return None


def lead_out(c, own, room, pts, length, on=None):
    """Where the cut goes after it closes: on without a turn, curving away into the scrap. Empty if there's no room."""
    end = np.asarray(pts[-1])
    u = next((end - q for q in np.asarray(pts[-2::-1]) if math.dist(end, q) > 1e-6), None)
    if u is None:
        return []
    u = u / np.hypot(*u)
    side = (1 if clip.area(own) > 0 else -1) * (-1 if c.hole else 1)
    if on is not None and math.dist(end, on[0]) < 1e-6:         # a round hole bends toward the scrap where it closes; go with it
        w = np.subtract(on[1], on[0]) / max(math.dist(*on), 1e-9)
        u = w if u @ w > 0.85 and (u[1] * w[0] - u[0] * w[1]) * side > 0 else u
    v = np.array([u[1], -u[0]]) * side
    for k in (length, length / 2, length / 3):
        if k < 0.5:
            break
        t, R = math.pi / 4 * np.arange(1, 9) / 8, k / (math.pi / 4)
        off = R * (1 - np.cos(t))
        arc = end + u * (R * np.sin(t))[:, None] + v * off[:, None]
        way = [end + v * 1e-3 + u * 1e-3, *arc]
        if (all(room.scrap(q, c.hole) and room.clear(q, min(o, 0.5) * 0.25) for q, o in zip(arc, off))
                and room.clear(arc[-1], min(off[-1], 0.5) * 0.6) and all(room.free(a, b) for a, b in zip(way, way[1:]))):
            return [(float(x), float(y)) for x, y in arc]
    return []


def plan(shapes, layers, pieces=False):
    """shapes: [{"paths", "layer", "side"?, "start"?}] in bed mm. layers: {id: settings dict}, in cutting order.

    Returns (list of g.Path_, info for the screen). pieces: also list what each outline cuts free, for the screen to show.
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
    kerfs = [0 if C[i].side == "line" or C[i].bare else rules[C[i].layer][1]["kerf"] for i in owner]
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
        kerfs = [0 if C[i].side == "line" or C[i].bare else rules[C[i].layer][1]["kerf"] for i in owner]
        x = clip.crossings(cut)
    sharing = shared(cut, owner, C)
    x = [h for h in x if not touching(h, sharing)]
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
    rooms = {}

    def soft(s, pts):
        """A slow start can't be longer than the cut it starts."""
        if not s.soft_len:
            return s
        whole = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
        return s if s.soft_len < whole * 0.9 else replace(s, soft_len=whole * 0.9)

    def build(k, toward=None):
        """The finished path of one outline."""
        p, c = cut[k], C[owner[k]]
        s, r = rules[c.layer]
        pts, used, n, corner = None, 0.0, 1, False        # n: points before the lead-in meets the outline
        reach = max(r["lead"], r["lead_out"])
        if reach and not c.bare and k not in rooms:
            m, b = reach + 1, box[k]
            nb = np.flatnonzero((box[:, 0] <= b[2] + m) & (box[:, 2] >= b[0] - m) & (box[:, 1] <= b[3] + m) & (box[:, 3] >= b[1] - m))
            A, B = np.concatenate([E[j][0] for j in nb]), np.concatenate([E[j][1] for j in nb])
            ok = ((np.minimum(A, B) <= b[2:] + m) & (np.maximum(A, B) >= b[:2] - m)).all(1)
            rooms[k] = Room(p, (A[ok], B[ok]), [cut[j] for j in sharing.get(k, ())])
        if r["lead"] and not c.bare:
            got = lead(c, p, rooms[k], r["lead"], r["corner"], r["curved"], toward)
            if got:
                pts, used, n = got
                corner = any(math.dist(pts[n], q) < 1e-9 for q in p)
            elif not c.hole and not (sharing.get(k) or toward):
                raise Problem(f"no room for a {r['lead']:g} mm lead-in near X{p[0][0]:.1f} Y{p[0][1]:.1f}; use a shorter one or move parts apart",
                              p[0], [c.shape])
        if pts is None:
            pts = p + [p[0]]
        t = ()
        if r["tabs"] and not c.hole:
            t = g.place_tabs(pts, used, r["tabs"], r["tab_size"], max(1.0, r["overcut"] + 0.5, s.soft_len + 0.5))
        if r["overcut"]:
            loop = pts[n:] if used else pts
            ext, d = g.along(loop, ())
            if r["overcut"] >= d[-1]:
                raise Problem("the overcut is longer than one of the outlines", p[0], [c.shape])
            ext, d = g.along(loop, (r["overcut"],))
            pts = pts + [q for q, v in zip(ext, d) if 1e-5 < v <= r["overcut"] + 1e-5]
        out = lead_out(c, p, rooms[k], pts, r["lead_out"], pts[n:n + 2] if used else pts[:2]) if r["lead_out"] and not c.bare else []
        q = g.Path_([(float(x), float(y)) for x, y in pts + out], t, soft(s, pts))
        q.ring, q.contour, q.key, q.loose = p, owner[k], k, not t       # loose: the metal inside comes free
        q.tail = sum(math.dist(a, b) for a, b in zip([pts[-1], *out], out)) if q.loose else 0.0
        q.about = dict(short=used if 0 < used < r["lead"] else 0, bare=bool(r["lead"]) and not used, nocorner=bool(used) and r["corner"] and not c.hole and not corner,
                       tight=bool(used) and r["curved"] and n == 1 and not corner, noout=bool(r["lead_out"]) and not out)
        # for the screen: start, where it meets the outline, and the outline's narrow width
        q.lead = [round(float(v), 3) for v in (*pts[0], *pts[n], min(box[k][2] - box[k][0], box[k][3] - box[k][1]))] if used else None
        return q

    ready, chain = [], {}
    for team in teams(sharing):
        if any(rules[C[owner[k]].layer][1]["tabs"] for k in team):
            raise Problem("parts that share a cut line can't have tabs. Set tabs to 0, or move the parts apart", cut[team[0]][0], {C[owner[k]].shape for k in team})
        for first in sorted(team, key=lambda k: (round(box[k][0]), box[k][1])):
            q = build(first)
            if q.lead or not rules[C[owner[first]].layer][1]["lead"]:
                break
        else:
            raise Problem("parts that share cut lines leave no room for a lead-in; use a shorter one", cut[team[0]][0], {C[owner[k]].shape for k in team})
        steps, done = [[q]], [first]
        while len(done) < len(team):
            k = min((k for k in team if k not in done and any(j in done for j in sharing[k])),
                    key=lambda k: math.dist(box[k][:2], box[done[-1]][:2]))
            arcs = []
            for pts in leftover(cut[k], [cut[j] for j in done]):
                at = (arcs or steps[-1])[-1].pts[-1]
                pts = pts[::-1] if math.dist(at, pts[-1]) < math.dist(at, pts[0]) else pts
                q = g.Path_(pts, (), soft(rules[C[owner[k]].layer][0], pts))
                q.ring, q.contour, q.key, q.loose, q.tail, q.about, q.lead = cut[k], owner[k], None, False, 0.0, {}, None
                arcs.append(q)
            if arcs:
                arcs[-1].loose = True
                steps.append(arcs)
            else:               # its neighbors have already cut all the way round it
                steps[-1][-1].also = steps[-1][-1].__dict__.get("also", []) + [cut[k]]
            done.append(k)
        chain[len(chain)] = ([owner[k] for k in team], steps)
        ready += [q for step in steps for q in step]
    ready += [build(k) for k in range(len(cut)) if k not in sharing]
    if sharing:
        notes.append(f"{len(sharing)} parts share cut lines with a neighbor")

    lines = []
    for p, k, layer in opened:
        q = g.Path_(p, (), soft(rules[layer][0], p))
        q.ring, q.contour, q.key, q.loose, q.tail, q.about, q.lead = None, None, None, False, 0.0, {}, None
        lines.append((q, layer))
    order = sequence(ready, C, lines, rules, chain)
    order, over = travel(order, build, C)

    count = lambda k: sum(bool(p.about.get(k)) for p in order)
    if n := count("nocorner"):
        notes.append(f"{n} outline(s) have no square corner to start from, so they start partway along")
    if n := count("tight"):
        notes.append(f"{n} outline(s) have no room for a curved lead-in, so theirs is straight")
    if n := count("short"):
        notes.append(f"lead-in shortened on {n} narrow cutout(s), to {min(p.about['short'] for p in order if p.about.get('short')):g} mm at the least")
    if n := count("bare"):
        notes.append(f"{n} tiny cutout(s) have no room for a lead-in and start right on the line")
    if n := count("noout"):
        notes.append(f"{n} outline(s) have no room for a lead-out")
    if opened:
        notes.append(f"{len(opened)} open line(s) are cut as drawn, with no kerf or lead-in")
    cautions = thin(cut, kerfs, box, sharing) + tippy(order)
    warnings = []
    if over:
        warnings.append(f"{len(over)} jog(s) have no way round pieces that are already cut loose. One that tips up could be hit")

    holes = sum(c.hole for c in C)
    info = dict(notes=notes, parts=len(C) - holes, holes=holes, opened=len(opened),
                inside=[c.shape for c in C if c.hole], starts=[p.pts[0] for p in order], leads=[p.lead for p in order if p.lead],
                around=sum(bool(p.via) for p in order), warnings=warnings, over=over, cautions=cautions)
    if pieces:
        info["pieces"] = cut_free(C, order)
    return order, info


def cut_free(C, order):
    """What each closed outline cuts free: [{"p": outline, "hole", "held": by tabs, "small": can drop or tip up, "in": the outline round it, or -1}]."""
    mine = defaultdict(list)
    for p in order:
        if p.contour is not None:
            mine[p.contour].append(p.loose)
    out = []
    for i, c in enumerate(C):
        w = np.ptp(np.asarray(c.pts), 0)[0]
        out.append(dict(p=[round(float(v), 3) for q in c.pts for v in q[:2]], hole=bool(c.hole), held=bool(mine[i]) and not any(mine[i]),
                        small=bool(w < SLATS), **{"in": max(c.around, key=lambda j: len(C[j].around)) if len(c.around) else -1}))
    return out


# ------------------------------------------------------------ parts that share a cut line

SHARE = 0.012       # mm; two cuts this close along a side are one cut


def shared(cut, owner, C):
    """{outline: {neighbor: [places where the shared sides start and end]}} for parts drawn one kerf apart."""
    out = defaultdict(dict)
    can = np.array([k for k, i in enumerate(owner) if not C[i].hole and not C[i].bare], int)
    if len(can) < 2:
        return {}
    lo, hi = np.array([np.min(cut[k], 0) for k in can]), np.array([np.max(cut[k], 0) for k in can])
    near = (np.maximum(lo[:, None], lo[None]) <= np.minimum(hi[:, None], hi[None]) + SHARE).all(2)
    for i, j in can[np.argwhere(np.triu(near, 1))].tolist():
        a, b = C[owner[i]], C[owner[j]]
        if a.layer != b.layer or a.around != b.around:
            continue
        got = [q for p, _, _ in covered(cut[i], [cut[j]]) for q in p]
        if got:
            out[i][j] = out[j][i] = got
    return dict(out)


def covered(ring, others):
    """[(ends, start, end)]: the stretches of a ring, by distance along it, that lie on the sides of others."""
    a = np.asarray(ring, float)
    s = np.r_[0, np.cumsum(np.hypot(*(np.roll(a, -1, 0) - a).T))]
    got = []
    for o in others:
        P, Q = np.asarray(o, float), np.roll(np.asarray(o, float), -1, 0)
        for i in range(len(a)):
            p, d = a[i], a[(i + 1) % len(a)] - a[i]
            L = math.hypot(*d)
            if L < 0.5:
                continue
            u = d / L
            off = lambda q: np.abs((q - p) @ np.array([-u[1], u[0]]))
            for k in np.flatnonzero((off(P) < SHARE) & (off(Q) < SHARE)):
                f, t = sorted((float((P[k] - p) @ u), float((Q[k] - p) @ u)))
                f, t = max(0.0, f), min(L, t)
                if t - f > 0.5:
                    got.append(((tuple(p + u * f), tuple(p + u * t)), s[i] + f, s[i] + t))
    return got


def leftover(ring, others):
    """What's left to cut of a ring whose neighbors are cut: open lines that start and end in the neighbors' slots."""
    a = [tuple(map(float, p)) for p in ring]
    s = [0.0]
    for p, q in zip(a, a[1:] + a[:1]):
        s.append(s[-1] + math.dist(p, q))
    whole = s[-1]
    took = sorted((f, t) for _, f, t in covered(ring, others))
    runs = []
    for f, t in took:
        if runs and f <= runs[-1][1] + SHARE:
            runs[-1][1] = max(t, runs[-1][1])
        else:
            runs.append([f, t])
    if len(runs) > 1 and runs[0][0] < SHARE and runs[-1][1] > whole - SHARE:
        runs[0][0] = runs.pop()[0] - whole
    out = []
    for (_, t), (f, _) in zip(runs, runs[1:] + [[runs[0][0] + whole, 0]]):
        if f - t < 0.02:
            continue

        def at(d):
            d %= whole
            i = min(int(np.searchsorted(s, d, "right")) - 1, len(a) - 1)
            p, q, k = a[i], a[(i + 1) % len(a)], (d - s[i]) / max(s[i + 1] - s[i], 1e-12)
            return (p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k)
        inner = sorted(v for d in s[:-1] for v in (d, d + whole) if t + 1e-6 < v < f - 1e-6)
        out.append([at(t), *(at(v) for v in inner), at(f)])
    return out


def touching(hit, sharing):
    """Is this crossing only two parts meeting along, or at the end of, a side they share?"""
    i, j, p = hit
    if j in sharing.get(i, ()):
        q = sharing[i][j]
        return min(g.seg_dist(p, a, b) for a, b in zip(q[::2], q[1::2])) < 0.03
    if i == j or i not in sharing or j not in sharing:
        return False
    return all(min(math.dist(p, q) for n in sharing[k].values() for q in n) < 0.03 for k in (i, j))       # corner to corner


def teams(sharing):
    left, out = set(sharing), []
    while left:
        team, todo = [], [min(left)]
        while todo:
            k = todo.pop()
            if k in left:
                left.remove(k)
                team.append(k)
                todo += sharing[k]
        out.append(sorted(team))
    return out


# ------------------------------------------------------------ things worth knowing before it's cut

def thin(cut, kerfs, box, sharing, least=1.0):
    """Metal left between two cuts that's thinner than `least` mm."""
    found = []
    reach = least + max(kerfs, default=0)
    order = np.argsort(box[:, 0]) if len(box) else []
    team = {k: n for n, t in enumerate(teams(sharing)) for k in t}
    for n, i in enumerate(order):
        b = box[i]
        for j in order[n + 1:]:
            q = box[j]
            if q[0] > b[2] + reach:
                break
            if q[1] > b[3] + reach or q[3] < b[1] - reach or i in team and team[i] == team.get(j):
                continue
            best = (math.inf, None)
            for r, o, ob in ((cut[i], cut[j], q), (cut[j], cut[i], b)):
                P = np.asarray(r)
                P = np.concatenate([P, (P + np.roll(P, -1, 0)) / 2])
                P = P[((P >= ob[:2] - reach) & (P <= ob[2:] + reach)).all(1)]
                A, B = np.asarray(o), np.roll(np.asarray(o), -1, 0)
                rb = box[i] if r is cut[i] else q
                ok = ((np.minimum(A, B) <= rb[2:] + reach) & (np.maximum(A, B) >= rb[:2] - reach)).all(1)
                A, d = A[ok], (B - A)[ok]
                L2 = np.maximum((d * d).sum(1), 1e-18)
                for at in range(0, len(P), 500):
                    if not len(A):
                        break
                    v = P[at:at + 500, None] - A[None]
                    t = np.clip((v * d).sum(2) / L2, 0, 1)
                    m = np.hypot(*(v - d * t[..., None]).transpose(2, 0, 1))
                    k = np.unravel_index(np.argmin(m), m.shape)
                    if m[k] < best[0]:
                        best = (float(m[k]), P[at + k[0]])
            web = best[0] - (kerfs[i] + kerfs[j]) / 2
            if web < least:
                found.append((max(web, 0.0), [round(float(v), 2) for v in best[1]]))
    if not found:
        return []
    found.sort(key=lambda f: f[0])
    x, y = found[0][1]
    return [dict(text=f"metal thinner than {least:g} mm between cuts in {len(found)} place(s); the thinnest is {found[0][0]:.2f} mm, near X{x:.0f} Y{y:.0f}", at=[f[1] for f in found[:200]])]


SLATS = 48          # mm between the bed's slats, read off the bed snapshot, so roughly


def tippy(order):
    """Loose pieces too narrow to rest on two slats, but big enough to stand up instead of dropping through."""
    n = 0
    for p in order:
        if p.loose:
            w, h = np.ptp(np.asarray(p.ring), 0)
            n += 8 <= min(w, h) and w < SLATS
    return [dict(text=f"{n} loose piece(s) are narrower than the gap between the bed's slats, about {SLATS} mm, so they can drop or tip up. Tabs hold parts in place", at=[])] if n else []


def slow(moves, each, rules):
    """Cuts so small or detailed that the head never gets near the set speed."""
    n, worst, run = 0, None, []
    for m, t in [*zip(moves, each), (("rapid", (0, 0), (1, 1), 0), 0)]:
        if m[0] == "rapid" and math.dist(m[1], m[2]) > 1e-6:
            d, s, v = sum(r[0] for r in run), sum(r[1] for r in run), max((r[2] for r in run), default=0)
            if d and s and d / s < 0.35 * v:
                n += 1
                worst = min(worst or math.inf, d / s)
            run = []
        elif m[0] != "rapid":
            run.append((math.dist(m[1], m[2]), t, m[3]))
    return [dict(text=f"{n} outline(s) are too small or detailed to get near the set speed; the slowest averages {worst:.0f} mm/s, so its edge can differ", at=[])] if n else []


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


def sequence(ready, C, opened, rules, chain):
    """Open lines first, then nearest next, but always the inside of a part before its outline; one layer at a time.

    Of the nearest few, one that can be reached without passing over a loose piece goes first. Parts that share
    cut lines go one after another, once everything inside all of them is cut.
    """
    todo = [(p, None, l) for p, l in opened] + [(p, p.contour, C[p.contour].layer) for p in ready]
    rank = {k: n for n, k in enumerate(rules)}
    team = {i: ("team", n) for n, (members, _) in chain.items() for i in members}
    of = lambda i: team.get(i, i)
    inner = defaultdict(int)            # contours still uncut inside each contour, or inside any of its team
    for p in ready:
        for j in {of(j) for j in C[p.contour].around}:
            inner[j] += 1
    lines = {k: {of(j) for j in around(p.pts, C)} for k, (p, _) in enumerate(opened)}
    for js in lines.values():
        for j in js:
            inner[j] += 1
    P = np.array([t[0].pts[0] for t in todo])
    stage = np.array([rank[t[2]] * 2 + (t[1] is not None) for t in todo])
    turn, steps = {}, {}
    where = {id(t[0]): k for k, t in enumerate(todo)}
    for n, (_, ss) in chain.items():
        steps[n] = [[where[id(q)] for q in step] for step in ss]
        for at, step in enumerate(steps[n]):
            for k in step:
                turn[k] = (n, at)
    now = {n: 0 for n in chain}
    waits = lambda k: todo[k][1] is not None and (inner[of(todo[k][1])] > 0 or k in turn and turn[k][1] > now[turn[k][0]])
    held = np.array([waits(k) for k in range(len(todo))])
    left = np.ones(len(todo), bool)
    kids = defaultdict(list)
    for k, t in enumerate(todo):
        if t[1] is not None:
            kids[of(t[1])].append(k)
    order, pos, loose, last = [], np.zeros(2), Loose(C), None
    while left.any():
        can = left & ~held              # something with nothing uncut inside it always exists
        can &= stage == stage[can].min()
        d = np.where(can, ((P - pos) ** 2).sum(1), np.inf)
        k = int(np.argmin(d))
        if last is not None and loose.across(pos, P[k], last.tail):
            near = np.argpartition(d, 8)[:8] if len(d) > 8 else np.arange(len(d))
            for j in near[np.argsort(d[near], kind="stable")]:
                if d[j] < (math.sqrt(d[k]) + 40) ** 2 and not loose.across(pos, P[j], last.tail):
                    k = int(j)
                    break
        left[k] = False
        last = todo[k][0]
        order.append(last)
        loose.take(last)
        pos = np.array(last.pts[-1])
        free = []
        if k in turn:
            n, at = turn[k]
            if not any(left[j] for j in steps[n][at]) and at + 1 < len(steps[n]):
                now[n] = at + 1
                free += steps[n][at + 1]
        for j in lines[k] if todo[k][1] is None else {of(j) for j in C[todo[k][1]].around}:
            inner[j] -= 1
            if not inner[j]:
                free += kids[j]
        for j in free:
            held[j] = waits(j)
    return order


# ------------------------------------------------------------ keeping the head off loose pieces

class Loose:
    """Pieces that are already cut free. One can tip up on a slat, so the head goes round them, not over."""

    def __init__(self, C):
        self.C, self.rings, self.who, self.newest = C, [], [], None
        self.box, self.on = np.zeros((64, 4)), np.zeros(64, bool)
        self.nodes, self.budget = {}, 6000        # places to go round each piece; how much looking a whole job gets

    def take(self, path):
        self.newest = None
        for ring in ([path.ring] if path.loose else []) + getattr(path, "also", []):
            p = np.asarray(ring, float)
            if np.ptp(p, 0).max() < 6:          # drops between the slats
                continue
            q = np.asarray(clip.shift(ring if clip.area(ring) > 0 else ring[::-1], -0.05, "plain"))   # running along its edge isn't going over it
            n = len(self.rings)
            if n == len(self.on):
                self.box, self.on = np.concatenate([self.box, np.zeros((n, 4))]), np.concatenate([self.on, np.zeros(n, bool)])
            b = [*p.min(0), *p.max(0)]
            for j in np.flatnonzero(self.on[:n] & (self.box[:n, 0] >= b[0]) & (self.box[:n, 1] >= b[1]) & (self.box[:n, 2] <= b[2]) & (self.box[:n, 3] <= b[3])):
                if path.contour in self.C[self.who[j]].around:
                    self.on[j] = False              # it's part of this bigger piece now
            self.rings.append((q, np.roll(q, -1, 0) - q, p))
            self.who.append(path.contour)
            self.box[n], self.on[n], self.newest = [*q.min(0), *q.max(0)], True, n

    def across(self, a, b, tail=0.0):
        """Which loose pieces a straight move passes over. The first `tail` mm, out of the piece just cut, don't count."""
        n = len(self.rings)
        if not n:
            return []
        a, b = np.asarray(a, float), np.asarray(b, float)
        lo, hi, B = np.minimum(a, b), np.maximum(a, b), self.box[:n]
        near = np.flatnonzero(self.on[:n] & (B[:, 0] <= hi[0]) & (B[:, 2] >= lo[0]) & (B[:, 1] <= hi[1]) & (B[:, 3] >= lo[1]))
        r = b - a
        L = math.hypot(*r)
        if not len(near) or L < 1e-6:
            return []
        # the line must also pass between the box's corners
        c = [(B[near, x] - a[0]) * r[1] - (B[near, y] - a[1]) * r[0] for x in (0, 2) for y in (1, 3)]
        near = near[(np.min(c, 0) <= 0) & (np.max(c, 0) >= 0)]
        out = []
        for j in near.tolist():
            P, d, _ = self.rings[j]
            w = P - a
            den = r[0] * d[:, 1] - r[1] * d[:, 0]
            with np.errstate(divide="ignore", invalid="ignore"):
                t = (w[:, 0] * d[:, 1] - w[:, 1] * d[:, 0]) / den
                u = (w[:, 0] * r[1] - w[:, 1] * r[0]) / den
            t = np.sort(t[(np.abs(den) > 1e-12) & (u >= 0) & (u < 1) & (t > 0) & (t < 1)])
            t = np.r_[min(1.0, tail * 1.3 / L) if j == self.newest else 0.0, t, 1.0]
            over = 0.0
            for f, e in zip(t, t[1:]):
                if e > f and within(P, a + r * (f + e) / 2):
                    over += (e - f) * L
            if over > 0.2:
                out.append(j)
        return out

    def corners(self, j, margin, ends):
        """Places to go round a piece, `margin` mm off it."""
        p = self.rings[j][2]
        h = hull(p)
        inside = any(within(np.asarray(h), e) for e in ends)
        key = (j, margin, inside)
        if key not in self.nodes:
            if len(h) <= 12:
                q = clip.shift(h, margin, "miter")
            else:                       # a round piece: the twelve-sided shape around it
                a = np.arange(12) * math.pi / 6
                N = np.stack([np.cos(a), np.sin(a)], 1)
                D = (np.asarray(h) @ N.T).max(0) + margin
                q = []
                for n, m, x, y in zip(N, np.roll(N, -1, 0), D, np.roll(D, -1)):
                    q.append(np.linalg.solve(np.array([n, m]), np.array([x, y])))
            if inside:                  # one end is in a bay of this piece, so follow its shape
                w = clip.tidy([tuple(v) for v in (p if clip.area(p) > 0 else p[::-1]).tolist()], min(0.5, margin / 3))
                q = [*q, *clip.shift(w, margin, "plain")[:300]]
            q = np.asarray(q, float)
            self.nodes[key] = q[((q >= 0) & (q <= g.BED)).all(1)]
        return self.nodes[key]

    def route(self, a, b, tail=0.0):
        """Waypoints round loose pieces, () if straight is fine, None if there's no way."""
        hit = self.across(a, b, tail)
        if not hit:
            return ()
        a, b = np.asarray(a, float), np.asarray(b, float)
        for margin, tries in ((3.0, 200), (1.2, 400), (0.4, 1500)):
            pts, known, done = [a, b], set(), {}
            heap = []

            def reach(u, vs):
                for v in vs:
                    if v not in done:
                        d = math.dist(pts[u], pts[v])
                        heapq.heappush(heap, (done[u][0] + d + math.dist(pts[v], b), done[u][0] + d, u, v))

            def learn(js):
                new = [j for j in js if j not in known]
                if new:
                    at = len(pts)
                    known.update(new)
                    for j in new:
                        pts.extend(self.corners(j, margin, (a, b)))
                    for u in list(done):
                        reach(u, range(at, len(pts)))
            done[0] = (0.0, None)
            learn(hit)
            for _ in range(tries):
                if not heap or self.budget <= 0:
                    break
                self.budget -= 1
                _, n, u, v = heapq.heappop(heap)
                if v in done:
                    continue
                if h := self.across(pts[u], pts[v], tail if u == 0 else 0.0):
                    learn(h)
                    continue
                done[v] = (n, u)
                if v == 1:
                    way = []
                    while (v := done[v][1]):
                        way.append(tuple(float(x) for x in pts[v]))
                    return tuple(way[::-1])
                reach(v, range(1, len(pts)))
        return None


def hull(p):
    """The convex outline around some points, counter-clockwise as clip.area sees it."""
    p = sorted(set(map(tuple, np.asarray(p).tolist())))
    turn = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    out = []
    for q in (p, p[::-1]):
        run = []
        for v in q:
            while len(run) > 1 and turn(run[-2], run[-1], v) <= 1e-9:
                run.pop()
            run.append(v)
        out += run[:-1]
    return out


def travel(order, build, C):
    """Work out the jogs. Where a cut's end faces the wrong way, start it on the other side instead.

    Returns the order, and [x, y, x, y] for each jog that still passes over a loose piece.
    """
    loose, over = Loose(C), []
    for i, p in enumerate(order):
        before = order[i - 1] if i else None
        if i + 1 < len(order) and p.key is not None and p.loose and not C[p.contour].start:
            to = order[i + 1].pts[0]

            def bad(q):
                r = before is not None and bool(loose.across(before.pts[-1], q.pts[0], before.tail))
                n, was, newest = len(loose.rings), loose.on.copy(), loose.newest
                loose.take(q)
                r += bool(loose.across(q.pts[-1], to, q.tail))
                del loose.rings[n:], loose.who[n:]
                loose.newest = newest
                loose.on[:] = False
                loose.on[:len(was)] = was
                return r
            if n := bad(p):
                q = build(p.key, tuple(to))
                if (q.lead or not p.lead) and bad(q) < n:
                    order[i] = p = q
        if before is not None:
            way = loose.route(before.pts[-1], p.pts[0], before.tail)
            if way is None:
                over.append([round(float(v), 2) for v in (*before.pts[-1], *p.pts[0])])
            p.via = way or ()
        loose.take(p)
    return order, over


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
    out[~cut & np.r_[cut[1:], True]] += settle         # once per start, however many turns the jog makes
    return out.tolist(), speed


def make(shapes, layers):
    order, info = plan(shapes, layers)
    data = g.write_gcode(order, order[0].s)
    moves, _ = g.check(data)
    each, speed = times(moves)
    notes = info["notes"] + [c["text"] for c in info["cautions"] + slow(moves, each, layers)]
    if info["around"]:
        notes.append(f"{info['around']} jog(s) go round pieces that are already cut loose")
    if any(p.s.soft_len for p in order):
        notes.append("slow start hasn't been tried on metal with this app yet")
    wait = sum(q.ms + q.delay for p in order for q in p.s.pierces) / 1000
    info.update(notes=notes, marks=[a for c in info.pop("cautions") for a in c["at"]], moves=lines(moves), cuts=len(order), seconds=round(sum(each) + wait, 1), average=round(speed), bytes=len(data),
                cut_mm=round(sum(math.dist(a, b) for k, a, b, _ in moves if k == "cut")))
    return data, info
