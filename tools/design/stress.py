"""stress: linear stress in one solid part. Second-order tetrahedra, N, mm, MPa.

    from stress import solve, near, converged
    r = solve(part, E=70000, nu=.33, size=2.,                      # part = STEP file or cadquery object
              loads=[([0, 0, -400], near(z=12, x=(24, 32)))],      # force spread over the faces picked
              fixed=[near(z=0)])                                   # or no fixed=, when the loads balance by themselves
    print(r.peak, r.at, r.move)
    r.picture('out/stress.png', 'Clamping', limit=275)
    converged(...)                                                 # same arguments: solves twice and says if the peak has settled

Pickers: near(x=.., y=.., z=.., n=(..), tol=.05) picks surface where the coordinates are at a value or inside a (low, high) range, and
the outward normal points along n. Any function (centres, normals) -> weights works too.
Limits: small bending, one material, no contact, no plasticity. A peak in a sharp inside corner grows forever as the mesh gets finer:
model the real radius, or read the stress a little away from the corner."""
import math, os, tempfile
import numpy as np
import scipy.sparse as sp


def near(x=None, y=None, z=None, n=None, tol=.05):
    def pick(C, N):
        k = np.ones(len(C), bool)
        for i, v in enumerate((x, y, z)):
            if v is not None: lo, hi = v if isinstance(v, tuple) else (v - tol, v + tol); k &= (C[:, i] >= lo - 1e-9) & (C[:, i] <= hi + 1e-9)
        if n is not None: k &= N @ (np.array(n, float) / np.linalg.norm(n)) > .7
        return k.astype(float)
    return pick


def _mesh(part, size, refine):
    import cadquery as cq, gmsh
    d = tempfile.mkdtemp()
    if isinstance(part, str): f = part
    else: f = d + '/p.step'; cq.exporters.export(part if hasattr(part, 'solids') else cq.Workplane(obj=part), f)
    gmsh.initialize(['stress', '-v', '0'])
    try:
        g = gmsh.option.setNumber; g('General.Terminal', 0); gmsh.model.occ.importShapes(f); gmsh.model.occ.synchronize()
        if len(gmsh.model.getEntities(3)) != 1: raise ValueError(f'give one solid at a time, this holds {len(gmsh.model.getEntities(3))}')
        F = gmsh.model.mesh.field; L = []
        for x0, x1, y0, y1, z0, z1, h in refine:
            a = F.add('Box'); L.append(a)
            for k, v in dict(VIn=h, VOut=size, XMin=x0, XMax=x1, YMin=y0, YMax=y1, ZMin=z0, ZMax=z1, Thickness=2 * size).items(): F.setNumber(a, k, v)
        if L: m = F.add('Min'); F.setNumbers(m, 'FieldsList', L); F.setAsBackgroundMesh(m); g('Mesh.MeshSizeExtendFromBoundary', 0); g('Mesh.MeshSizeFromPoints', 0)
        g('Mesh.MeshSizeMax', size); g('Mesh.MeshSizeFromCurvature', 16); g('Mesh.Algorithm3D', 10); g('Mesh.SecondOrderLinear', 1)
        gmsh.model.mesh.generate(3); gmsh.model.mesh.setOrder(2)
        t, c, _ = gmsh.model.mesh.getNodes(); X = np.array(c).reshape(-1, 3); to = np.zeros(int(max(t)) + 1, int); to[t.astype(int)] = np.arange(len(t))
        def elements(dim, kind, n):
            et, _, en = gmsh.model.mesh.getElements(dim); return to[np.array(en[list(et).index(kind)]).astype(int).reshape(-1, n)]
        T = elements(3, 11, 10)[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]]; Q = elements(2, 9, 6)
    finally: gmsh.finalize()
    u = np.unique(T); r = -np.ones(len(X), int); r[u] = np.arange(len(u)); return X[u], r[T], r[Q]


def _dn(L):
    D = np.zeros((10, 4))
    for i in range(4): D[i, i] = 4 * L[i] - 1
    for k, (i, j) in enumerate(((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))): D[4 + k, i] = 4 * L[j]; D[4 + k, j] = 4 * L[i]
    return D[:, 1:] - D[:, :1]


class Result:
    """X nodes, vm von Mises, p1 largest principal stress, U movement, Q surface facets, peak, at, move (largest movement), reaction"""

    def most(s, x=None, y=None, z=None):
        """largest von Mises inside the ranges, and where. Use it to read stress away from a load patch or a sharp corner"""
        k = near(x, y, z)(s.X, None) > 0
        if not k.any(): raise ValueError('no mesh points in that range')
        i = np.nonzero(k)[0]; j = i[s.vm[i].argmax()]; return float(s.vm[j]), s.X[j].round(2).tolist()

    def _side(s):
        """a corner view that can see the peak"""
        import trimesh
        t = trimesh.Trimesh(s.X, s.Q[:, :3], process=False); p = np.array(s.at); best = (-9, 'iso')
        for v in ((-.55, -1, .62), (.55, -1, .62), (-1, -.55, .62), (1, -.55, .62), (-.55, 1, .62), (.55, 1, .62), (-1, .55, .62), (1, .55, .62), (-.55, -1, -.62), (.55, -1, -.62), (-.55, 1, -.62), (.55, 1, -.62)):
            d = np.array(v) / np.linalg.norm(v); hit = t.ray.intersects_location([p + d * .02 * np.ptp(s.X, axis=0).max()], [d])[0]; n = -len(hit)
            if n > best[0]: best = (n, v)
        return best[1]

    def picture(s, file, title='', view=None, limit=None, grow=0.):
        """view = None picks one that can see the peak. limit = the stress to call red, such as the strength; None = the peak. grow = times the real movement to draw"""
        from pics import Field, Panel, board
        f = Field(s.X + grow * s.U, s.Q[:, [0, 3, 5, 3, 1, 4, 5, 4, 2, 3, 4, 5]].reshape(-1, 3), s.vm, 0, limit or s.peak, 'MPa')
        p = Panel({'part': f}, title, f'peak {s.peak:.0f} MPa, moves {s.move:.3g} mm' + (f', drawn {grow:g} times larger' if grow else ''), view or s._side()); p.note(f'{s.peak:.0f} MPa', np.array(s.at) + (grow * s.U[s.vm.argmax()]))
        return board(file, p, checked='linear stress, loads as given')


def solve(part, E, nu, loads, fixed=(), size=2., refine=(), quiet=False):
    """loads = [(force vector, picker)] spread evenly along the force, or [(force vector, picker, 'pressure')] pushing square to the surface,
    scaled so its total along the force matches. refine = [(x0,x1,y0,y1,z0,z1,size)]"""
    X, T, Q = _mesh(part, size, refine); n = len(X)
    C = np.zeros((6, 6)); C[:3, :3] = nu; C[range(3), range(3)] = 1 - nu; C[range(3, 6), range(3, 6)] = (1 - 2 * nu) / 2; C *= E / (1 + nu) / (1 - 2 * nu)
    def strain(L):
        dn = _dn(L); J = np.einsum('eni,nj->eij', X[T], dn); G = np.einsum('nj,eji->eni', dn, np.linalg.inv(J)); b = np.zeros((len(T), 6, 30)); x, y, z = G[..., 0], G[..., 1], G[..., 2]
        b[:, 0, 0::3] = x; b[:, 1, 1::3] = y; b[:, 2, 2::3] = z; b[:, 3, 0::3] = y; b[:, 3, 1::3] = x; b[:, 4, 1::3] = z; b[:, 4, 2::3] = y; b[:, 5, 0::3] = z; b[:, 5, 2::3] = x
        return b, np.abs(np.linalg.det(J))
    p, q, K = .5854101966, .1381966011, 0
    for i in range(4):
        b, d = strain([p if j == i else q for j in range(4)]); w = b * (d / 24)[:, None, None]; K = K + np.matmul(np.matmul(w.transpose(0, 2, 1), C), b)
    dof = (T[:, :, None] * 3 + np.arange(3)).reshape(len(T), 30)
    K = sp.csr_matrix((K.ravel(), (np.repeat(dof, 30, 1).ravel(), np.tile(dof, (1, 30)).ravel())), shape=(3 * n, 3 * n))
    a, b, c = X[Q[:, 0]], X[Q[:, 1]], X[Q[:, 2]]; N = np.cross(b - a, c - a); A = np.linalg.norm(N, axis=1) / 2; N /= 2 * A[:, None]; ce = (a + b + c) / 3
    key = lambda t: t[:, 0] * n * n + t[:, 1] * n + t[:, 2]; faces = key(np.sort(T[:, [[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]]].reshape(-1, 3), 1).astype(np.int64))
    o = np.argsort(faces); own = o[np.searchsorted(faces[o], key(np.sort(Q[:, :3], 1).astype(np.int64)))] // 4        # the tetrahedron behind each facet says which way is out
    N *= np.sign(np.einsum('ij,ij->i', N, ce - X[T[own][:, :4]].mean(1)))[:, None]
    f = np.zeros((n, 3)); press = []
    for l in loads:
        F, pick = np.array(l[0], float), l[1]; w = np.maximum(np.asarray(pick(ce, N), float), 0) * A; m = np.linalg.norm(F)
        if w.sum() <= 0: raise ValueError(f'the load {l[0]} picks no surface')
        t = -N * w[:, None] if len(l) > 2 and l[2] == 'pressure' else np.outer(w, F / m); along = (t @ F).sum() / m
        if along <= 1e-9 * abs(t).sum(): raise ValueError(f'the surface picked for {l[0]} faces the wrong way for a push')
        t *= m / along; press.append(float((np.linalg.norm(t, axis=1) / A).max()))
        for j in (3, 4, 5): np.add.at(f, Q[:, j], t / 3)
    hold = np.zeros(n, bool)
    for pick in fixed:
        k = np.asarray(pick(ce, N)) > 0
        if not k.any(): raise ValueError('a fixed picker picks no surface')
        hold[Q[k].ravel()] = True
    net, turn = f.sum(0), np.cross(X, f).sum(0); scale = max(np.linalg.norm(l[0]) for l in loads); far = np.ptp(X, axis=0).max()
    if not hold.any() and (np.linalg.norm(net) > 1e-3 * scale or np.linalg.norm(turn - np.cross(X.mean(0), net)) > .02 * scale * far):
        raise ValueError(f'nothing is fixed and the loads don\'t balance: leftover {net.round(3).tolist()} N, {turn.round(1).tolist()} N mm')
    free = np.repeat(~hold, 3); K2 = K + sp.diags(np.full(3 * n, 1e-9 * K.diagonal().mean())) if not hold.any() else K
    K2 = K2.tocsr()[free][:, free]; U = np.zeros(3 * n)
    try: from pypardiso import spsolve
    except ImportError: from scipy.sparse.linalg import spsolve
    U[free] = spsolve(K2.tocsr(), f.ravel()[free])
    if not hold.any():                                                     # nothing holds it, so take the drift and spin out of the movement
        D = X - X.mean(0); W = U.reshape(-1, 3); W = W - W.mean(0); W = W - np.cross(np.linalg.solve((D**2).sum() * np.eye(3) - D.T @ D, np.cross(D, W).sum(0)), D); U = W.ravel()
    S = np.zeros((n, 6)); cnt = np.zeros(n)
    for i in range(4): b, _ = strain(np.eye(4)[i]); v = np.einsum('kl,elj,ej->ek', C, b, U[dof], optimize=True); np.add.at(S, T[:, i], v); np.add.at(cnt, T[:, i], 1)
    for i, j, k in ((4, 0, 1), (5, 1, 2), (6, 2, 0), (7, 0, 3), (8, 1, 3), (9, 2, 3)): np.add.at(S, T[:, i], (S[T[:, j]] / cnt[T[:, j]][:, None] + S[T[:, k]] / cnt[T[:, k]][:, None]) / 2); np.add.at(cnt, T[:, i], 1)
    S /= cnt[:, None]; m = np.array([[S[:, 0], S[:, 3], S[:, 5]], [S[:, 3], S[:, 1], S[:, 4]], [S[:, 5], S[:, 4], S[:, 2]]]).transpose(2, 0, 1); ev = np.linalg.eigvalsh(m)
    r = Result(); r.X, r.Q, r.S, r.U = X, Q, S, U.reshape(-1, 3); r.vm = np.sqrt(.5 * ((ev[:, 0] - ev[:, 1])**2 + (ev[:, 1] - ev[:, 2])**2 + (ev[:, 2] - ev[:, 0])**2)); r.p1 = ev[:, 2]
    r.peak, r.at = float(r.vm.max()), X[r.vm.argmax()].round(2).tolist(); r.move = float(np.linalg.norm(r.U, axis=1).max()); r.reaction = (K @ U - f.ravel()).reshape(-1, 3)[hold].sum(0); r.press = press
    if not quiet: print(f'{n} nodes. Peak {r.peak:.1f} MPa at {r.at}, moves {r.move:.4g} mm. Loads add to {net.round(2).tolist()} N' + (f', held by {r.reaction.round(2).tolist()}' if hold.any() else '') + f'. Mean pressure on the load patches {[round(q, 2) for q in press]} MPa')
    return r


def converged(part, E, nu, loads, fixed=(), size=2., refine=(), within=.05):
    """solve, then again with 0.6 times the element size. Returns (finer result, True when the peak changed by less than within)"""
    a = solve(part, E, nu, loads, fixed, size, refine); b = solve(part, E, nu, loads, fixed, size * .6, [(*q[:6], q[6] * .6) for q in refine]); c = b.peak / a.peak - 1; ok = abs(c) <= within
    print(f'peak changed {c:+.1%} on the finer mesh: ' + ('settled' if ok else 'NOT settled. Refine there, model the real corner radius, or read the stress away from the corner')); return b, ok


def life_margin(high, low, endurance, ultimate):
    """how many times the repeating stress could grow before the Goodman line. high, low = signed stresses at one spot over the cycle"""
    amp, mean = (high - low) / 2, max((high + low) / 2, 0); return 1 / (amp / endurance + mean / ultimate) if amp or mean else math.inf
