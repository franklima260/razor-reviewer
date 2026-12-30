"""geo: solids for looking at and checking. Units mm.

  load(x)              STEP / STL / cadquery object -> watertight Manifold. STEP files are cached.
  load_parts(step)     assembly STEP -> {name: Manifold}
  box cyl rev ext      quick shapes for sketches, no CAD needed
  section(m,'y',0)     cut face as a shapely polygon
  clash gap            overlap volume, clearance
  sweep                move a part along a path and report the worst overlap
  walls                thin places
  deviation compare    one surface against another

Command line:
  geo.py info FILE...            size, volume, number of pieces
  geo.py clash FILE...           every overlapping pair (one assembly STEP, or several part files)
  geo.py walls FILE --min 0.5    places thinner than --min
  geo.py compare NEW OLD         how far NEW's surface is from OLD's
"""
import argparse, hashlib, math, os, pickle, re, sys
import numpy as np
import manifold3d as mf

M = mf.Manifold
CACHE = os.path.expanduser('~/.cache/design-tools')
AXES = {'x': 0, 'y': 1, 'z': 2}


# ---------------------------------------------------------------- loading
def from_arrays(V, T, digits=5):
    """triangles -> Manifold, welding points that round to the same place"""
    k, inv = np.unique(np.round(np.asarray(V, float), digits), axis=0, return_inverse=True)
    T = inv.reshape(-1)[np.asarray(T)]
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
    mesh = mf.Mesh(np.ascontiguousarray(k, np.float32), np.ascontiguousarray(T, np.uint32))
    m = M(mesh)
    if m.status() != mf.Error.NoError:
        mesh.merge()
        m = M(mesh)
    return m


def arrays(m):
    g = m.to_mesh()
    return np.array(g.vert_properties)[:, :3], np.array(g.tri_verts)


def _solid(s, tol, ang):
    """one CAD solid. Finer and finer until it is watertight and holds the CAD volume."""
    for k in range(5):
        v, t = s.tessellate(tol * .75**k, ang * .85**k)
        m = from_arrays([[p.x, p.y, p.z] for p in v], t)
        if m.status() == mf.Error.NoError and abs(m.volume() - s.Volume()) < .02 * s.Volume():
            return m
    raise ValueError(f'could not mesh a solid of {s.Volume():.3f} mm3 into a watertight shape')


def _cached(path, tag, make):
    h = hashlib.sha256(open(path, 'rb').read() + tag.encode()).hexdigest()[:24]
    f = f'{CACHE}/{h}.pkl'
    if os.path.exists(f):
        return pickle.load(open(f, 'rb'))
    r = make()
    os.makedirs(CACHE, exist_ok=True)
    pickle.dump(r, open(f + f'.{os.getpid()}', 'wb'))
    os.replace(f + f'.{os.getpid()}', f)
    return r


def load(x, tol=.01, ang=.12):
    """tol = how far the mesh may sit from the true surface, ang = largest angle between facets (radians)"""
    if isinstance(x, M):
        return x
    if isinstance(x, str) and re.search(r'\.(step|stp)$', x, re.I):
        def make():
            import cadquery as cq
            return arrays(_join([_solid(s, tol, ang) for s in cq.importers.importStep(x).solids().vals()], x))
        return from_arrays(*_cached(x, f'one{tol}{ang}', make), digits=6)
    if isinstance(x, str):
        import trimesh
        t = trimesh.load(x, force='mesh')
        m = from_arrays(t.vertices, t.faces)
        if m.status() != mf.Error.NoError:
            raise ValueError(f'{x} is not watertight ({m.status()})')
        return m
    s = x.solids().vals() if hasattr(x, 'solids') else x.Solids()          # cadquery Workplane or Shape
    return _join([_solid(q, tol, ang) for q in s], 'shape')


def _join(ms, name):
    if not ms:
        raise ValueError(f'{name} holds no solids')
    return ms[0] if len(ms) == 1 else M.batch_boolean(ms, mf.OpType.Add)


def load_parts(path, tol=.01, ang=.12):
    """assembly STEP -> {name: Manifold} in assembled position. Repeated names get _2, _3."""
    def make():
        import cadquery as cq
        out = {}
        def put(n, m):
            n = n or 'part'; k = n; i = 2
            while k in out: k = f'{n}_{i}'; i += 1
            out[k] = arrays(m)
        try:
            for shape, name, loc, _ in cq.Assembly.importStep(path):
                s = shape.moved(loc).Solids()
                if s: put(name.split('/')[-1], _join([_solid(q, tol, ang) for q in s], name))
        except ValueError:                                                 # a STEP file without an assembly in it
            pass
        if not out:
            for i, s in enumerate(cq.importers.importStep(path).solids().vals()): put(f'part {i+1}', _solid(s, tol, ang))
        return out
    return {k: from_arrays(*q, digits=6) for k, q in _cached(path, f'parts{tol}{ang}', make).items()}


# ---------------------------------------------------------------- quick shapes
def box(x0, x1, y0, y1, z0, z1):
    return M.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def _along(m, axis):
    """a shape built along z, turned to run along axis"""
    return {'z': m, 'x': m.rotate([0, 90, 0]), 'y': m.rotate([-90, 0, 0])}[axis]


def cyl(d, a, b, axis='x', at=(0, 0), n=96):
    """cylinder of diameter d from a to b along axis. at = the other two coordinates, in x,y,z order"""
    m = _along(M.cylinder(b - a, d / 2, d / 2, n), axis)
    t = list(at); t.insert(AXES[axis], a)
    return m.translate(t)


def _cs(P):
    P = [tuple(map(float, p)) for p in P]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(P, P[1:] + P[:1]))
    return mf.CrossSection([P if area > 0 else P[::-1]])                   # the library only fills counterclockwise outlines


def rev(profile, axis='x', n=96):
    """turn a profile [(position along axis, radius), ...] about axis"""
    m = M.revolve(_cs([(max(r, 0), x) for x, r in profile]), n)            # about z
    return _along(m, axis)


def ext(profile, a, b, axis='y'):
    """push a closed 2D outline from a to b along axis. Outline coordinates as in section(): y -> (x,z), x -> (y,z), z -> (x,y)"""
    if axis == 'y':
        return M.extrude(_cs([(x, -z) for x, z in profile]), b - a).transform([[1, 0, 0, 0], [0, 0, 1, a], [0, -1, 0, 0]])
    m = M.extrude(_cs(profile), b - a)
    return m.translate([0, 0, a]) if axis == 'z' else m.transform([[0, 0, 1, a], [1, 0, 0, 0], [0, 1, 0, 0]])


# ---------------------------------------------------------------- measuring
def section(m, axis='y', at=0.):
    """cut face on the plane axis=at, as shapely geometry. Coordinates: y -> (x,z), x -> (y,z), z -> (x,y)"""
    from shapely.geometry import Polygon
    T = {'z': [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]],
         'x': [[0, 1, 0, 0], [0, 0, 1, 0], [1, 0, 0, 0]],
         'y': [[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0]]}[axis]
    g = Polygon()
    for r in m.transform(T).slice(at).to_polygons():
        if len(r) > 2: g = g.symmetric_difference(Polygon([(p[0], -p[1]) if axis == 'y' else (p[0], p[1]) for p in r]).buffer(0))
    return g


def size(m):
    b = m.bounding_box()
    return [round(b[i + 3] - b[i], 3) for i in range(3)]


def clash(a, b):
    """overlap in mm3"""
    return (a ^ b).volume()


def gap(a, b, look=5.):
    """smallest clearance, up to look mm. 0 when touching or overlapping"""
    return a.min_gap(b, look)


def clashes(parts, least=1e-3, ignore=()):
    """[(name, name, mm3, where)] for every overlapping pair. ignore = pairs that are meant to overlap (threads drawn plain)"""
    skip = {frozenset(p) for p in ignore}; K = list(parts); out = []
    B = {k: np.array(parts[k].bounding_box()) for k in K}
    for i, a in enumerate(K):
        for b in K[i + 1:]:
            if frozenset((a, b)) in skip or (B[a][:3] > B[b][3:]).any() or (B[b][:3] > B[a][3:]).any(): continue
            w = parts[a] ^ parts[b]
            if w.volume() > least:
                q = w.bounding_box(); out.append((a, b, w.volume(), [round((q[j] + q[j + 3]) / 2, 2) for j in range(3)]))
    return sorted(out, key=lambda r: -r[2])


def pose(m, move=(0, 0, 0), turn=0., axis='x', about=(0, 0, 0)):
    """turn (degrees, about a line along axis through about), then move"""
    r = [0, 0, 0]; r[AXES[axis]] = turn; a = np.array(about, float)
    return m.translate((-a).tolist()).rotate(r).translate((a + np.array(move, float)).tolist())


def sweep(moving, fixed, path, n=40, **k):
    """path(u) for u from 0 to 1 returns the keywords of pose(). fixed = {name: solid}.
    Returns [(name, worst mm3, u at the worst)], worst first. Checks n+1 stops, so anything thinner than one step can slip through."""
    out = {f: (0., 0.) for f in fixed}
    for u in np.linspace(0, 1, n + 1):
        q = pose(moving, **path(float(u)))
        for f, s in fixed.items():
            v = clash(q, s)
            if v > out[f][0]: out[f] = (v, float(u))
    return sorted(((f, v, u) for f, (v, u) in out.items()), key=lambda r: -r[1])


# ---------------------------------------------------------------- packing for the web page
def b64(a):
    import base64
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()


def pack(V, T, **k):
    """whole-number points and triangles as text the page can read"""
    w = 16 if len(V) < 65536 else 32
    return dict(v=b64(V), i=b64(T.astype(np.uint16 if w == 16 else np.uint32)), w=w, n=len(T), **k)


def quantize(m, O, Q, eps=.002):
    """points as whole steps of 1/Q mm from O, merged where they meet"""
    V, T = arrays(m.simplify(eps)); k, inv = np.unique(np.round((V - O) * Q), axis=0, return_inverse=True); T = inv.reshape(-1)[T]
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]; return np.clip(k, -32767, 32767).astype(np.int16), T


def _tm(m):
    import trimesh
    return trimesh.Trimesh(*arrays(m), process=False)


def walls(m, least=.5, n=20000, spread=1.5):
    """thin places: straight in from n points on the surface to the other side, where the two faces are within 45 degrees of parallel.
    Returns (thinnest anywhere, [(mm, (x,y,z), points)] for each separate spot under least)"""
    import trimesh
    t = _tm(m); p, f = trimesh.sample.sample_surface(t, n, seed=1); N = t.face_normals[f]
    loc, ri, ti = t.ray.intersects_location(p - N * 1e-4, -N, multiple_hits=False)
    d = np.linalg.norm(loc - p[ri], axis=1); par = np.einsum('ij,ij->i', N[ri], t.face_normals[ti])
    k = (par < -.7) & (d > 2e-3); d, q = d[k], p[ri][k]
    low = float(d.min()) if len(d) else math.inf; i = d < least; d, q = d[i], q[i]; spots = []
    while len(d):
        j = d.argmin(); c = np.linalg.norm(q - q[j], axis=1) < spread
        spots.append((float(d[j]), tuple(np.round(q[j], 2).tolist()), int(c.sum()))); d, q = d[~c], q[~c]
    return low, spots


def deviation(new, old, n=9000):
    """signed distance from n points on new to old's surface: + = metal left on, - = cut too deep. Returns points, distances"""
    import trimesh
    a, b = _tm(new), _tm(old); p, _ = trimesh.sample.sample_surface(a, n, seed=1); p = np.asarray(p); D = []
    for i in range(0, len(p), 1500):
        c, d, f = trimesh.proximity.closest_point(b, p[i:i + 1500])
        D.append(d * np.where(((p[i:i + 1500] - c) * b.face_normals[f]).sum(1) < 0, -1, 1))
    return p, np.concatenate(D)


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('what', choices=['info', 'clash', 'walls', 'compare']); a.add_argument('files', nargs='+')
    a.add_argument('--min', type=float, default=.5); a.add_argument('--ignore', nargs='*', default=[], help='pairs as "a,b"')
    o = a.parse_args(); bad = 0
    P = {}
    for f in o.files:
        q = load_parts(f) if re.search(r'\.(step|stp)$', f, re.I) else {'part': load(f)}
        stem = os.path.splitext(os.path.basename(f))[0]
        for k, m in q.items(): P[k if len(o.files) == 1 and len(q) > 1 else stem if len(q) == 1 else f'{stem}/{k}'] = m
    if o.what == 'info':
        for k, m in P.items(): print(f'{k:28s} {" x ".join(f"{s:.2f}" for s in size(m)):28s} {m.volume():10.2f} mm3  {len(m.decompose())} piece(s)')
    if o.what == 'clash':
        r = clashes(P, ignore=[tuple(i.split(',')) for i in o.ignore]); bad = bool(r)
        for x, y, v, c in r: print(f'{x} / {y}: {v:.3f} mm3 at {c}')
        print(f'{len(P)} parts, {len(r)} overlapping pairs')
    if o.what == 'walls':
        for k, m in P.items():
            low, s = walls(m, o.min); bad |= bool(s); print(f'{k}: thinnest {low:.3f}, {len(s)} places under {o.min}')
            for d, c, c2 in s[:12]: print(f'   {d:.3f} at {c}')
    if o.what == 'compare':
        A, B = [_join(list(load_parts(f).values()), f) if f.lower().endswith(('step', 'stp')) else load(f) for f in o.files[:2]]
        p, d = deviation(A, B); print(f'{(abs(d) <= .025).mean():.2%} within 0.025, most extra {max(d.max(), 0):.3f}, most missing {max(-d.min(), 0):.3f}'); i = abs(d).argmax(); print('worst at', np.round(p[i], 2).tolist())
    sys.exit(bad)
