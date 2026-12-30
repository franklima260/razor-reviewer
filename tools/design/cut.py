"""cut: cutting simulator. Each operation removes only what the cutter's own shape sweeps along a path that keeps the cutter, its
holder and its neck out of the finished part and out of whatever holds it. Then the result is measured against the CAD.

Frame: mm, spindle along X, free end toward +X, Z up. A part in a vise uses the same frame, with the mill coming down along -Z.

    from cut import *
    j = Job('Bushing', finished, cyl(20, -30, 21))                          # finished solid, bar stock
    j.hold('Collet, bar 40 out', 'collet', face=-20, r=10)               # collet face at x = -20 on a bar of radius 10
    j.turn('Face and turn', turning(R=.4), (0, 21), rough=[8, 6])
    j.drill('Drill 5', 5, 3)                                             # full diameter ends at x = 3, the point goes on
    j.hold('Other end, soft collet', 'soft', face=2, r=6, flip=True)     # turned end for end: x becomes -x
    j.mill('Flat', [(5,-9,4),(5,9,4)], d=6, stick=16, holder_d=20)       # tool tip positions, straight moves between them
    ok = j.check()                                                       # prints every gate. True only for PASS
    j.save('out/bushing.json')                                              # for the page in walk/

FAIL: a cutter, neck or holder touches the part or the hold, a hold doesn't touch the part, a tool is too short, or an operation removes nothing.
REVIEW: the result differs from the CAD by more than we let through unseen: under 99% of the surface within 0.025, anything over 0.05 too deep,
or a CAD surface over 0.2 from the result (a forgotten hole, or a large corner radius). No number fails a part by itself: a person decides.
Each question has a code. Before asking, the agent finds out for itself where the CAD value there comes from. Look at the parts it touches,
the loads, the CAD script and its comments, the spec, the git history:
    intrinsic   the design needs it (a fit, a load, a mating part). Fix the plan and run again, no need to ask. Ask only if no plan can reach it
    arbitrary   something shows that nothing depends on it. Ask to change the CAD to what the cutter leaves, and show what you found
    unknown     finding no reason is not proof that it is arbitrary. Say where you looked and ask which it is
Only a person accepts a difference. Write down their answer before check(), with source = what showed where the value comes from:
    j.ruling('left-3fa91c', ok=True, value='intrinsic', source='bracket.py: the pin sits here', who='Ana', why='the pin has a chamfer')      # ok=False makes it FAIL
An agent never answers for the person. The code changes when the difference changes, so an old answer doesn't cover a new one.
Tool sizes and holds are inputs: look them up, don't guess. NOT simulated: force, chatter, bending, burrs, wall movement, tool breakage, coating."""
import hashlib, json, math, os, time
import numpy as np
import manifold3d as mf
from shapely import affinity
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box as rect
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from geo import M, arrays, b64, box, cyl, deviation, ext, load, pack, quantize

FAR = 1e4
ADD = mf.OpType.Add
union = lambda ms: M.batch_boolean(list(ms), ADD) if ms else M()


# ---------------------------------------------------------------- flat geometry in (x, r)
def polys(g):
    return [] if g.is_empty else [p for p in (g.geoms if hasattr(g, 'geoms') else [g]) if p.geom_type == 'Polygon' and p.area > 1e-7]


def revolve(g, n=96):
    """a region in (x, r) spun about X"""
    out = []
    for p in polys(g):
        for q in polys(p.simplify(.0012).intersection(rect(-FAR, 0, FAR, FAR))):
            q = orient(q, -1.); rings = [list(q.exterior.coords)[:-1]] + [list(i.coords)[:-1] for i in q.interiors]
            out.append(M.revolve(mf.CrossSection([[(r, x) for x, r in c] for c in rings]), n).transform([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0]]))
    return union(out)


def silhouette(m, angles=72):
    """what a spinning part looks like to a turning tool: its half sections at many angles, laid over each other"""
    g = []
    for i in range(angles):
        q = None
        for c in m.rotate([360 * i / angles, 0, 0]).slice(0.).to_polygons():
            if len(c) >= 3:
                a = Polygon(c).buffer(0); q = a if q is None else q.symmetric_difference(a)
        if q is not None: g.append(q.intersection(rect(-FAR, 0, FAR, FAR)))
    return unary_union(g).buffer(.0004).buffer(-.0004)


def hull(*a):
    pts = []
    for g in a: pts += list(g.exterior.coords) if hasattr(g, 'exterior') else [g]
    return MultiPoint(pts).convex_hull


def disc(x, y, r, n=12): return Point(x, y).buffer(r, quad_segs=n)


def _blocked(g, T):
    """every tool position where the convex shape T touches g"""
    t = np.array(T.exterior.coords)[:-1]; out = []
    for p in polys(g):
        out.append(affinity.translate(p, -t[0][0], -t[0][1]))
        for ring in [p.exterior, *p.interiors]:
            c = np.array(ring.coords)
            out += [MultiPoint(np.vstack([a - t, b - t])).convex_hull for a, b in zip(c[:-1], c[1:])]
    return unary_union(out)


def _swept(g, T): return _blocked(g, affinity.scale(T, -1, -1, origin=(0, 0)))


# ---------------------------------------------------------------- turning tools
# (cutting outline, [holder outlines]) with the tracked point at the origin. Outside tools cut downward, inside tools cut upward.
def turning(R=.2, neutral=False):
    """35 degree V insert, 11 mm edge. Normal: 93 degree holder. neutral: 72.5 degrees each side, for copying both ways"""
    a, b = (math.radians(q) for q in ((17.5, 17.5) if neutral else (3, 38))); la = -math.radians(17.5) if neutral else math.radians(3)
    e = [(l * math.sin(la) - R * math.cos(la), R + l * math.cos(la) + R * math.sin(la)) for l in (0, 8.)]
    f = [(l * math.sin(b) + R * math.cos(b), R + l * math.cos(b) - R * math.sin(b)) for l in (0, 8.)]
    return hull(disc(0, R, R, 16), *e, *f), [rect(-6, 8.2, 6, 40) if neutral else rect(e[1][0] + .2, 8., 14, 40)]


# round boring bars with an 80 degree insert: shank -> (centre to insert tip, smallest bore). Typical SCLCR sizes; confirm with the maker
BARS = {4: (2.5, 5), 5: (3., 6), 6: (3.5, 7), 7: (3.99, 8), 8: (5., 10), 10: (7., 13), 12: (9., 16), 16: (11., 20)}


def boring(d, depth, R=.2):
    """d = shank, depth = how far it sticks out of its holder"""
    f, bore = BARS[d]; pj = f - d / 2 * .93; t = math.tan(math.radians(5)); n = 3.2 if d < 8 else 6.4
    ins = hull(disc(R, -R, R), (pj * t, -pj), (R + n, -n * t), (R + n, -max(pj, n * t + .01)))
    return ins, [rect(.05 + pj * t, -pj - d, depth, -pj + .001)], dict(bore=bore)


def groove_od(w, depth, R=.1):
    """outside grooving or parting blade, w wide, tip running from x = 0 to w"""
    return hull(disc(R, R, R), disc(w - R, R, R), (0, depth), (w, depth)), [rect(0, depth, w + 12, depth + 25)]


def groove_id(w, proj, neck, depth, R=.05):
    """inside grooving bar: insert stands proj proud of a neck of that diameter"""
    return hull(disc(R, -R, R), disc(w - R, -R, R), (0, -proj), (w, -proj)), [rect(0, -proj - neck, depth, -proj + .001)], dict(bore=proj + neck)


def thread_od(nose=.05, side=.8):
    """60 degree outside threading insert. side = edge of the insert left of the tip, which is how close it gets to a shoulder"""
    h = side / math.tan(math.radians(30)) - nose
    return hull(disc(0, nose, nose, 10), (-side, h), (side, h)), [rect(-side, h, 11 - side, h + 25)]


def thread_id(d=6, depth=20, proj=.9, nose=.05):
    """60 degree inside threading bar"""
    w = proj * math.tan(math.radians(30))
    return hull(disc(0, -nose, nose, 10), (-w, -proj), (w, -proj)), [rect(-w - .6, -proj - d, depth, -proj + .001)], dict(bore=proj + d)


# ---------------------------------------------------------------- milling shapes
def rod(p, q, r, n=48):
    p, q = np.array(p, float), np.array(q, float); d = q - p; L = np.linalg.norm(d); d /= L
    u = np.cross(d, [1, 0, 0] if abs(d[0]) < .9 else [0, 1, 0]); u /= np.linalg.norm(u)
    return M.cylinder(L, r, r, n).transform(np.column_stack([u, np.cross(d, u), d, p]).tolist())


def endmill(tip, axis, d, L=30., corner=0., n=48):
    """tip = centre of the end, axis = from the tip up the shank. corner = d/2 is a ball"""
    t, a, r = np.array(tip, float), np.array(axis, float), d / 2; a /= np.linalg.norm(a)
    if corner <= 0: return rod(t, t + a * L, r, n)
    return M.batch_hull([rod(t + a * corner * (1 - math.cos(q)), t + a * L, max(r - corner + corner * math.sin(q), 1e-3), n) for q in np.radians([0, 15, 30, 45, 60, 75, 90])])


def helix(profile, x0, x1, lead, phi0=0., n=72, right=True):
    """a small outline [(dx, r)] carried along a helix from x0 to x1. phi0 = its angle at x0, degrees from +y toward +z"""
    k = int(abs(x1 - x0) / abs(lead) * n) + 2; P = np.array(profile, float); m = len(P); V = []
    for i in range(k + 1):
        x = x0 + (x1 - x0) * i / k; a = math.radians(phi0) + (x - x0) / lead * 2 * math.pi * (1 if right else -1)
        V += [(x + dx, r * math.cos(a), r * math.sin(a)) for dx, r in P]
    F = []
    for i in range(k):
        for q in range(m):
            a, b = i * m + q, i * m + (q + 1) % m; F += [(a, b, b + m), (a, b + m, a + m)]
    for q in range(1, m - 1): F += [(0, q + 1, q), (k * m, k * m + q, k * m + q + 1)]
    F = np.array(F, np.uint32); V = np.array(V, np.float32); g = M(mf.Mesh(V, F))
    if g.status() != mf.Error.NoError or g.volume() < 0: g = M(mf.Mesh(V, F[:, ::-1].copy()))
    if g.status() != mf.Error.NoError: raise ValueError(f'the thread outline does not sweep cleanly ({g.status()})')
    return g


# ---------------------------------------------------------------- the job
class Job:
    def __init__(s, name, finished, stock, key=None):
        s.name, s.key = name, key or name.lower().replace(' ', '-')
        s.fin, s.st = load(finished), load(stock); s.ops, s.holds, s.plain, s.rulings = [], [], [], {}; s.R = np.eye(3); s.quiet = False

    def _spin(s, r):
        s.st, s.fin = s.st.rotate(r), s.fin.rotate(r); a = np.radians(r)
        X = np.array([[1, 0, 0], [0, math.cos(a[0]), -math.sin(a[0])], [0, math.sin(a[0]), math.cos(a[0])]])
        Y = np.array([[math.cos(a[1]), 0, math.sin(a[1])], [0, 1, 0], [-math.sin(a[1]), 0, math.cos(a[1])]])
        Z = np.array([[math.cos(a[2]), -math.sin(a[2]), 0], [math.sin(a[2]), math.cos(a[2]), 0], [0, 0, 1]])
        s.R = np.round(Z @ Y @ X @ s.R, 12)

    def hold(s, title, kind='collet', face=None, r=None, solids=(), regions=(), flip=False, turn=None, note=''):
        """kind: collet, soft, arbor, vise, fixture. A collet or arbor is given by its face x and the radius r it grips (or fills).
        solids = jaws and clamps as shapes, regions = extra (x,r) outlines. flip = end for end about Z, turn = (rx,ry,rz) degrees"""
        if flip: s._spin([0, 0, 180.])
        if turn is not None: s._spin([float(q) for q in turn])
        s.regions = list(regions); s.solids = list(solids)
        if kind in ('collet', 'soft'): s.regions.append(rect(face - 60, r + .02, face, r + 25))
        if kind == 'arbor': s.regions.append(rect(face - 60, 0, face, r + 4))
        if not s.regions and not s.solids: raise ValueError(f'"{title}": say what holds the part, or its collisions can\'t be checked')
        s.holds.append(dict(title=title, kind=kind, face=face, r=r, note=note, R=s.R.copy(), solid=union(s.solids) if s.solids else None))
        s.cur = len(s.holds) - 1; s.sec = silhouette(s.fin)
        s._fix = union([revolve(b, 48) for b in s.regions] + s.solids); s.holds[-1]['loose'] = s._grip(kind, face, r)

    def _grip(s, kind, face, r):
        """what is wrong with the hold itself, or None: it has to touch the part, and the part has to fit in it"""
        for n, q in enumerate(s.solids):
            b = q.bounding_box(); best = 0.
            for i in range(3):                                             # nudge it 0.05 each way: how much of its face meets metal
                for d in (-.05, .05):
                    v = [0., 0., 0.]; v[i] = d; face = math.prod(b[k + 3] - b[k] for k in range(3) if k != i); best = max(best, (q.translate(v) ^ s.st).volume() / .05 / face)
            if best < .03: return f'jaw or clamp {n + 1} of {len(s.solids)} touches the part with {best:.1%} of its face'
        if kind in ('collet', 'soft', 'arbor'):
            a, b = (r - .15, r + .02) if kind != 'arbor' else (r - .02, r + .15); ring = cyl(2 * b, face - 4, face - .05) - cyl(2 * a, face - 5, face)
            if (s.st ^ ring).volume() < .05 * ring.volume(): return f'no metal at radius {r:g} just inside x {face:g} to grip'
        v = (s.st ^ s._fix).volume()
        if v > .5: return f'the part does not fit in the hold, {v:.1f} mm3 overlap'

    def _add(s, o):
        s.ops.append(o)
        if not s.quiet: print(f"  {o['name'][:52]:52s} cut {o['vol']:10.3f} mm3", flush=True)
        return o

    def cut(s, sweep, name, **k):
        """remove one swept shape. Every other operation ends up here or in pieces()"""
        V = s.st ^ sweep; d = [q for q in V.decompose() if q.volume() > 2e-5]; V = union(d) if d else V
        o = dict(name=name, hold=s.cur, V=V, A=s.st - sweep, vol=V.volume(), gouge=(V ^ s.fin).volume(), fix=(sweep ^ s._fix).volume(), mode='planar')
        o.update(k); s.st = o['A']; return s._add(o)

    def pieces(s, name, sweeps, path, **k):
        """a cut as a chain of pieces: piece i goes as the tool arrives at path[i+1]. path = (x,y,z, ax,ay,az) tip and axis"""
        st, V = s.st, []
        for i, w in enumerate(sweeps):
            v = st ^ w
            if v.volume() > 1e-6: V.append((i, v)); st = st - w
        T = union([v for _, v in V]); fix = max((w ^ s._fix).volume() for w in sweeps); s.st = st
        return s._add(dict(name=name, hold=s.cur, V=T, VC=V, A=st, vol=T.volume(), gouge=(T ^ s.fin).volume(), fix=fix, mode='mill', path=path, n=len(sweeps), **k))

    # ---- lathe
    def turn(s, name, tool, xs, side='od', keep=None, target=None, rough=(), rs=None, text='', **k):
        """tool from turning(), boring(), groove_od()... xs = the x range its tracked point may use, rs = the r range.
        keep = extra (x,r) region this cut must leave. target replaces the finished outline altogether. rough = radii of the roughing passes"""
        if xs[1] - xs[0] < .01: xs = (xs[0] - .005, xs[1] + .005)            # a straight plunge
        C, H = tool[:2]; spec = tool[2] if len(tool) > 2 else {}; b = s.st.bounding_box(); R = max(b[4], b[5], -b[1], -b[2]) + 8.
        tg = target if target is not None else s.sec if keep is None else unary_union([s.sec, keep])
        solid = unary_union([_blocked(g, q) for g in [tg.buffer(-.001)] + s.regions for q in [C] + H])
        r0, r1 = rs or (-1., R); area = rect(xs[0], r0, xs[1], r1).difference(solid)
        if side == 'od': good = [p for p in polys(area) if p.bounds[3] > r1 - .01]
        else:
            good = [p for p in polys(area) if p.bounds[2] > xs[1] - .01]; good = [p for p in good if p.bounds[1] <= min(q.bounds[1] for q in good) + .01]
        area = unary_union(good); path = []; hit = 0.
        if area.is_empty: raise ValueError(f'"{name}": the tool can\'t get anywhere in x {xs}. Check the range, or use a slimmer tool')
        sweep = unary_union([_swept(p, C) for p in polys(area)]); before = silhouette(s.st, 24); left = before.difference(sweep)
        for x in np.arange(xs[0], xs[1] + 1e-6, max(.05, (xs[1] - xs[0]) / 1500)):
            l = LineString([(x, -1), (x, R)]).intersection(area)
            if not l.is_empty: path.append([round(float(x), 3), round(float(l.bounds[1 if side == 'od' else 3]), 4)])
        for x, r in path[::max(1, len(path) // 40)]:
            for h in H: hit = max(hit, affinity.translate(h, x, r).intersection(left).area)
        tight = None
        if side == 'id' and 'bore' in spec:                                # a round bar also needs room on the far side of the hole
            for x in np.linspace(path[0][0], b[3] - .01, 30):
                l = LineString([(x, 0), (x, R)]).intersection(before)
                if not l.is_empty and 2 * l.bounds[1] < spec['bore'] - .01: tight = (round(2 * l.bounds[1], 2), spec['bore']); break
        pts = lambda g: [[round(a, 3), round(c, 3)] for a, c in g.exterior.coords]
        return s.cut(revolve(sweep), name, mode='turn', side=side, path=path, rough=list(rough), hit=hit, tight=tight, shape=dict(cut=pts(C), hold=[pts(h) for h in H]), text=text, **k)

    def drill(s, name, d, x_end, point=118, at=(0, 0), flute=None, text='', **k):
        """along the spindle. The full diameter ends at x_end and the point goes further. point = 180 for a flat bottom.
        flute = usable length of the drill. at = (y,z) for an off-centre live drill"""
        far = s.st.bounding_box()[3]; ln = 0. if point >= 180 else d / 2 / math.tan(math.radians(point / 2))
        g = Polygon([(x_end - ln, 0), (x_end, d / 2), (far + 30, d / 2), (far + 30, 0)]); used = far - x_end + ln
        return s.cut(revolve(g).translate([0, *at]), name, mode='drill', d=d, point=point, x_end=x_end, at=list(at), used=used, reach=flute, text=text or f'{d:g} mm drill, {point:g}° point', **k)

    def thread(s, name, root, crest, pitch, xs, starts=1, inside=False, tool=None, plain=True, phase=0., right=True, text='', **k):
        """single-point thread. The tip runs from xs[0] to xs[1]. root = radius the tip reaches, crest = radius where the groove opens.
        plain = the CAD shows a plain cylinder there, so the thread zone is left out of the comparison"""
        lead = pitch * starts; tool = tool or (thread_id() if inside else thread_od()); C = tool[0]; sg = -1 if inside else 1
        t = math.tan(math.radians(30)); w = .0625 * pitch; h = (crest - root) * sg + .3
        prof = [(-w, root), (w, root), (w + h * t, root + sg * h), (-w - h * t, root + sg * h)]
        sw = [helix(prof, xs[0], xs[1], lead, phase + 360 * i / starts, right=right) for i in range(starts)]; x0, x1 = sorted(xs)
        away = s.sec.intersection(unary_union([rect(-FAR, 0, x0 - w - h * t, FAR), rect(x1 + w + h * t, 0, FAR, FAR)]))
        rub = max(affinity.translate(q, x, root).intersection(away).area for x in np.linspace(x0, x1, 40) for q in [C] + tool[1])
        if plain: s._plain(x0 - pitch, x1 + pitch, min(root, crest) - .1, max(root, crest) + .1)
        st, V = s.st, []
        for i, q in enumerate(sw): V.append((i, st ^ q)); st = st - q
        T = union([v for _, v in V]); s.st = st; pts = lambda g: [[round(a, 3), round(c, 3)] for a, c in g.exterior.coords]
        return s._add(dict(name=name, hold=s.cur, V=T, VC=V, A=st, vol=T.volume(), gouge=0. if plain else (T ^ s.fin).volume(), fix=max((q ^ s._fix).volume() for q in sw), hit=rub, mode='thread', starts=starts,
                           lead=lead, xs=list(xs), root=root, right=right, phase=phase, side='id' if inside else 'od', shape=dict(cut=pts(C), hold=[pts(q) for q in tool[1]]), text=text or f'60° threading insert, pitch {pitch:g}', **k))

    def tap(s, name, d, pitch, x_end, chamfer=3, text='', **k):
        """tap along the spindle, full thread down to about chamfer pitches above x_end. The CAD is taken to show the tap drill size"""
        far = s.st.bounding_box()[3]; r = d / 2; root = r - .54 * pitch; w = .0625 * pitch; t = math.tan(math.radians(30)); h = r - root + .2
        g = helix([(-w, r), (w, r), (w + h * t, r - h), (-w - h * t, r - h)], x_end, far + pitch, pitch)
        env = Polygon([(x_end, 0), (x_end, root), (x_end + chamfer * pitch, r), (far + 2 * pitch, r), (far + 2 * pitch, 0)])
        s._plain(x_end - pitch, far + pitch, root - .1, r + .1)
        return s.cut(g ^ revolve(env), name, mode='tap', d=d, lead=pitch, x_end=x_end, plain=True, text=text or f'M{d:g} x {pitch:g} tap', gouge=0., **k)

    def knurl(s, name, r, x0, x1, count, depth, angle=30., plain=True, text='', **k):
        """crossed grooves cut or rolled into radius r, between x0 and x1. Rolling also pushes metal up, which this doesn't show.
        plain = the CAD shows a plain cylinder there, so the zone is left out of the comparison"""
        if plain: s._plain(min(x0, x1) - .3, max(x0, x1) + .3, r - depth - .05, r + .1); k.setdefault('gouge', 0.)
        L = 2 * math.pi * r / math.tan(math.radians(angle)); q = depth + .2; out = []; a, b = min(x0, x1), max(x0, x1)
        for rh in (True, False):
            g = helix([(-2 * q, r - depth + q), (0, r - depth), (2 * q, r - depth + q)], a - 2 * q, b + 2 * q, L, n=64, right=rh)
            out += [g.rotate([360 * i / count, 0, 0]) for i in range(count)]
        return s.cut(union(out) ^ cyl(4 * r, a, b), name, mode='knurl', xs=[x1, x0], r=r, text=text or 'Knurling wheels', **k)

    def part_off(s, name, x0, w=2., text='', **k):
        """blade from x0 to x0+w. The piece on the free side is kept"""
        o = s.cut(revolve(rect(x0, 0, x0 + w, FAR)), name, mode='part', x0=x0, w=w, text=text or f'{w:g} mm parting blade', **k)
        both = o['A'].decompose(); s.st = max(both, key=lambda q: q.bounding_box()[3]); o['A'] = s.st; o['rest'] = union([q for q in both if q.bounding_box()[3] <= x0 + 1e-4]); return o

    # ---- mill
    def mill(s, name, pts, d, axis=(0, 0, 1), corner=0., stick=None, holder_d=None, neck=None, flute=None, text='', **k):
        """end mill moving straight between tip positions. A point may carry its own axis: (x,y,z,(ax,ay,az)).
        corner = d/2 for a ball. stick = tool length out of the holder, holder_d = holder diameter there, neck = (diameter, starts this far above the tip)"""
        P = [(np.array(q[:3], float), np.array(q[3] if len(q) > 3 else axis, float)) for q in pts]; P = [(p, a / np.linalg.norm(a)) for p, a in P]
        if len(P) == 1: P = P * 2
        L = stick or 30.; edge = flute if flute else L; body = lambda p, a: endmill(p, a, d, neck[1] if neck else L, corner)
        sw = [M.batch_hull([body(p, a), body(q, b)]) for (p, a), (q, b) in zip(P[:-1], P[1:])]
        o = s.pieces(name, sw, [[*map(float, p), *map(float, a)] for p, a in P], d=d, corner=corner, stick=stick, holder_d=holder_d, neck=list(neck) if neck else None, text=text or f'{d:g} mm ' + ('ball end mill' if abs(corner - d / 2) < 1e-6 else 'end mill'), **k)
        hit = 0.; W = s.st + s.fin + s._fix
        for (p, a), (q, b) in zip(P[:-1], P[1:]):
            if stick and holder_d: hit = max(hit, (M.batch_hull([rod(c + e * stick, c + e * (stick + 40), holder_d / 2) for c, e in ((p, a), (q, b))]) ^ W).volume())
            if neck: hit = max(hit, (M.batch_hull([rod(c + e * neck[1], c + e * L, neck[0] / 2) for c, e in ((p, a), (q, b))]) ^ W).volume())
        o['hit'] = hit; o['unchecked'] = None if stick and holder_d else 'holder not given, so it was not checked'
        if flute:                                                          # metal standing above the cutting edge
            top = max((v.bounding_box()[5] if abs(P[i][1][2]) > .99 else -1e9) - P[i][0][2] for i, v in o['VC']) if o['VC'] else 0
            o['used'], o['reach'] = max(top, 0), edge
        return o

    def drill_from(s, name, d, top, axis, depth, point=118, flute=None, tap=None, text='', **k):
        """drill into a side. top = where the hole meets the surface, axis = from the hole toward the drill, depth = of full diameter.
        tap = pitch, to tap the hole just drilled instead: d is then the thread size, and the thread zone is left out of the comparison"""
        t, a = np.array(top, float), np.array(axis, float); a /= np.linalg.norm(a); ln = d / 2 / math.tan(math.radians(point / 2)) if not tap and point < 180 else 0.
        shape = lambda z: M.batch_hull([rod(t - a * z, t + a * 30, d / 2), rod(t - a * (z + ln), t - a * (z + ln - .001), 1e-3, 8)]) if ln else rod(t - a * z, t + a * 30, d / 2)
        n = 14; Z = np.linspace(0, depth, n + 1)[1:]; o = s.pieces(name, [shape(z) for z in Z], [[*(t - a * (z + ln)), *a] for z in (-1., *Z)], d=d, drill=point, tap=tap, used=depth + ln, reach=flute, text=text or (f'M{d:g} x {tap:g} tap' if tap else f'{d:g} mm drill, {point:g}° point'), **k)
        if tap: o['gouge'] = 0.; s.plain.append(('rod', s.R.T @ (t - a * (depth + tap)), s.R.T @ (t + a * tap), d / 2 + .1))
        return o

    # ---- judging
    def _plain(s, x0, x1, r0, r1): s.plain.append(('ring', s.R.copy(), x0, x1, r0, r1))

    def _skip(s, P):
        """points in zones the CAD shows plain on purpose, such as threads. P in the first hold's frame"""
        k = np.zeros(len(P), bool)
        for z in s.plain:
            if z[0] == 'ring':
                q = P @ z[1].T; r = np.hypot(q[:, 1], q[:, 2]); k |= (q[:, 0] > z[2]) & (q[:, 0] < z[3]) & (r > z[4]) & (r < z[5])
            else:
                a, b, r = z[1:]; d = (b - a) / np.linalg.norm(b - a); h = (P - a) @ d; k |= (h > 0) & (h < np.linalg.norm(b - a)) & (np.linalg.norm(P - a - np.outer(h, d), axis=1) < r)
        return k

    def home(s, m, hold=-1):
        """a solid seen in one hold, put back in the first hold's frame"""
        return m.transform(np.column_stack([s.holds[0]['R'] @ s.holds[hold]['R'].T, np.zeros(3)]).tolist())

    def ruling(s, code, ok, value, source, who, why):
        """a person's answer to a question check() asked. Only write down what they said"""
        if value not in ('intrinsic', 'arbitrary'): raise ValueError('find out first, then ask if you can\'t: is the CAD value there intrinsic to the design, or arbitrary?')
        if not all(str(q).strip() for q in (source, who, why)): raise ValueError('a ruling needs who decided, why, and the source that shows where the CAD value comes from')
        s.rulings[code] = dict(ok=bool(ok), value=value, source=source, who=who, why=why); return s

    def _ask(s, kind, text, size, P):
        """a question for a person. P = every point it is about; the code covers the size and all the places, so a new place asks again"""
        P = np.round(np.asarray(P)).astype(int); spots = []; rest = np.unique(P, axis=0)
        code = f"{kind}-{hashlib.sha256(json.dumps([s.key, kind, round(float(size), 2), rest.tolist()]).encode()).hexdigest()[:6]}"
        while len(rest): spots.append(rest[0].tolist()); rest = rest[np.linalg.norm(rest - rest[0], axis=1) > 10]
        text += f" near {', '.join(map(str, spots[:6]))}" + (f' and {len(spots) - 6} more places' if len(spots) > 6 else ''); return dict(code=code, text=text, **s.rulings.get(code, dict(ok=None)))

    def check(s, ignore=None, n=9000):
        """prints the verdict and every operation. ignore(x,y,z) -> True for points to leave out, in the finished part's own frame"""
        t = time.time(); P, D = deviation(s.st, s.fin, n); Q = P @ s.R; k = ~s._skip(Q)
        if ignore is not None: k &= ~np.asarray(ignore(*Q.T), bool)
        B, G = deviation(s.fin, s.st, n); B = B @ s.R; g = ~s._skip(B)                    # and back from the CAD: a feature never cut leaves few points on the result
        if ignore is not None: g &= ~np.asarray(ignore(*B.T), bool)
        B, G = B[g], abs(G[g]); E = D[k]; Q = Q[k]; F = []; within = (abs(E) <= .025).mean(); left, deep = max(E.max(), 0) + 0., max(-E.min(), 0) + 0.
        A = []                                                             # questions for a person
        if within < .99: A.append(s._ask('surface', f'only {within:.1%} of the surface is within 0.025, off', within * 100, Q[abs(E) > .025]))
        if deep > .05: A.append(s._ask('deep', f'cut up to {deep:.2f} too deep', deep, Q[E < -.05]))
        if len(G) and G.max() > .2: A.append(s._ask('left', f'CAD surface up to {G.max():.2f} away from the result', G.max(), B[G > .2]))
        F += [f"{a['who']} said no to {a['code']} ({a['value']} value, {a['why']}): {a['text']}" for a in A if a['ok'] is False]; wait = [a for a in A if a['ok'] is None]
        F += [f"{h['loose']}: {h['title']}" for h in s.holds if h['loose']]
        for o in s.ops:
            w = o['name']
            if o['vol'] < 1e-4: F.append(f'removes nothing: {w}')
            if o['fix'] > .01: F.append(f"cutter runs into the hold ({o['fix']:.2f} mm3): {w}")
            if o.get('hit', 0) > .001: F.append(f"holder, neck or insert side touches something ({o['hit']:.3f}): {w}")
            if o.get('tight'): F.append(f"bar needs a {o['tight'][1]} bore and has {o['tight'][0]}: {w}")
            if o.get('reach') and o['used'] > o['reach'] + 1e-6: F.append(f"needs {o['used']:.1f} mm of reach and has {o['reach']:g}: {w}")
        s.stat = dict(within=float(within), left=float(left), deep=float(deep), skipped=float(1 - k.mean()), fails=F, asks=A, verdict='FAIL' if F else 'REVIEW' if wait else 'PASS')
        print(f"== {s.name}: {s.stat['verdict']}. {within:.2%} within 0.025, most left on {left:.3f}, most too deep {deep:.3f}, {1 - k.mean():.0%} of the surface left out, {len(s.holds)} holds, {time.time() - t:.0f} s")
        for f in F: print('   FAIL', f)
        for a in wait: print(f"   REVIEW {a['code']}: {a['text']}")
        if wait: print('   NEXT: find out whether the CAD value there is intrinsic to the design or arbitrary (mating parts, loads, CAD script, spec, git history).\n         Intrinsic: fix the plan. Arbitrary: ask a person to approve changing the CAD, with what you found. Can\'t tell: say where you looked and ask. Only a person accepts a difference, see the top of cut.py')
        for a in A:
            if a['ok']: print(f"   ACCEPTED {a['code']} by {a['who']} ({a['value']} value, from {a['source']}; {a['why']}): {a['text']}")
        for c in s.rulings.keys() - {a['code'] for a in A}: print(f'   ruling {c} matches nothing now: the result changed, or it is no longer needed')
        bad = {}
        for p, e in zip(Q, E):
            if abs(e) > .03: bad.setdefault(tuple(np.round(p).astype(int).tolist()), []).append(float(e))
        for p, e in sorted(bad.items(), key=lambda q: -max(map(abs, q[1])))[:8]: print(f'   off at {p}: {max(e, key=abs):+.3f}')
        for i, o in enumerate(s.ops):
            q = [o.get('text', '')]
            if o.get('used'): q.append(f"depth {o['used']:.1f} = {o['used'] / o['d']:.1f} x d" + ('' if o.get('reach') else ', reach not given'))
            if o.get('unchecked'): q.append(o['unchecked'])
            print(f"   {i + 1:2d} [{o['hold'] + 1}] {o['name'][:46]:46s} {'; '.join(z for z in q if z)}")
        return s.stat['verdict'] == 'PASS'

    # ---- for the page
    def _look(s, h):
        """the side to watch a vise or fixture from: the one where the jaws hide least of the metal being cut"""
        if h['solid'] is None: return None
        V = [o['V'] for o in s.ops if s.holds[o['hold']] is h and o['vol'] > 0]; best = None
        for d in ((0, -1), (1, 0), (-1, 0), (0, 1)):
            a = sum((M.batch_hull([v, v.translate([200. * d[0], 200. * d[1], 130.])]) ^ h['solid']).volume() for v in V)
            if best is None or a < best[0] - 1: best = (a, d)
        return list(best[1])

    def save(s, file):
        """everything the page needs, straight from the simulation"""
        if not hasattr(s, 'stat'): raise ValueError('run check() first: the page shows its result')
        first = s.home(s.st); V, _ = arrays(first); A = [arrays(s.home(o['V'], o['hold']))[0] for o in s.ops if o['vol'] > 0]; A = np.vstack([V] + A)
        O = (A.min(0) + A.max(0)) / 2; Q = min(600., 32000 / float(abs(A - O).max() * 1.6 + 60))
        enc = lambda m: quantize(m, O, Q)
        def many(ms):
            VV, TT, S, c = [], [], [], 0
            for i, m in ms: v, t = enc(m); VV.append(v); TT.append(t + c); S.append(np.full(len(v), i, np.uint16)); c += len(v)
            return pack(np.vstack(VV), np.vstack(TT), s=b64(np.concatenate(S)))
        hs = []
        for h in s.holds:
            q = {a: h[a] for a in ('title', 'kind', 'face', 'r', 'note')}; q['look'] = s._look(h); q['R'] = (h['R'] @ s.holds[0]['R'].T).round(9).tolist()
            if h['solid'] is not None: V, T = arrays(h['solid']); q['solid'] = dict(p=V.round(3).ravel().tolist(), t=T.ravel().tolist())
            hs.append(q)
        out = dict(key=s.key, name=s.name, Q=Q, o=O.tolist(), holds=hs, final=pack(*enc(first)), ops=[], stat=s.stat)
        for o in s.ops:
            e = {a: b for a, b in o.items() if a not in ('V', 'VC', 'A', 'rest')}
            if o['mode'] in ('mill', 'thread') and o['VC']: e['m'] = many([(i, s.home(v, o['hold'])) for i, v in o['VC']])
            elif o['vol'] > 0: e['m'] = pack(*enc(s.home(o['V'], o['hold'])))
            if o['mode'] == 'turn': e['path'] = [[round(a, 3), round(c, 3)] for a, c in LineString(o['path']).simplify(.004).coords] if len(o['path']) > 1 else o['path']
            if 'rest' in o:
                face = s.holds[o['hold']]['face']; r = o['rest']
                if face is not None: r = r.trim_by_plane([1, 0, 0], face - 24)
                if not r.is_empty(): e['rest'] = pack(*enc(s.home(r, o['hold'])))
            out['ops'].append(e)
        fine = s.home(s.st.simplify(.003).refine_to_length(max(.5, float(abs(A - O).max()) / 45))); V, T = arrays(fine); fin = s.home(s.fin); import trimesh
        tb = trimesh.Trimesh(*arrays(fin), process=False); D = []
        for i in range(0, len(V), 2000):
            c, d, f = trimesh.proximity.closest_point(tb, V[i:i + 2000]); D.append(d * np.where(((V[i:i + 2000] - c) * tb.face_normals[f]).sum(1) < 0, -1, 1))
        out['dev'] = pack(np.round((V - O) * Q).astype(np.int16), T, d=b64(np.clip(np.round(np.concatenate(D) * 200), -100, 100).astype(np.int8)), c=b64(s._skip(V @ s.holds[0]['R']).astype(np.uint8)))
        os.makedirs(os.path.dirname(file) or '.', exist_ok=True)
        json.dump(out, open(file, 'w'), separators=(',', ':'), default=lambda q: float(q) if isinstance(q, (np.floating, np.integer)) else q.tolist())
        print(f'{file}: {os.path.getsize(file) / 1e6:.2f} MB')


def run(jobs):
    """run several plans at once. jobs = {name: function returning a Job}. Exit code 1 unless all pass: a part waiting for a person hasn't passed. At most 4 at a time: they are hungry"""
    import multiprocessing as mp, sys
    with mp.get_context('fork').Pool(min(4, len(jobs), os.cpu_count() or 1)) as P: r = P.map(_run1, list(jobs.items()), 1)
    for text, _ in r: print(text)
    sys.exit(not all(ok for _, ok in r))


def _run1(a):
    import contextlib, io
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        try: j = a[1](); ok = j.check(); os.makedirs('out', exist_ok=True); j.save(f'out/{j.key}.json')
        except Exception as e: print(f'== {a[0]}: FAIL. {type(e).__name__}: {e}'); ok = False
    return b.getvalue(), ok
