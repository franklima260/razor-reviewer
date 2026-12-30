"""pics: labeled pictures of solids. Every panel on a board shares one camera and one scale, and every dimension is measured from
the geometry when it is drawn, so a picture can't disagree with the shape it shows.

    from geo import *; from pics import Panel, board
    a = Panel({'arm': arm, 'pin': pin}, 'Low arm')
    a.dim((0,0,6), (32,0,6), 'reach')          # prints "reach 32.0"
    a.note('bends here', (4,0,3))
    a.push((32,0,6), (0,0,-50), 'thumb')       # prints "50 N thumb"
    b = Panel({'arm': arm2, 'pin': pin}, 'High arm', sub='stiffer')
    board('options.png', [a, b], 'Which arm?')

Panel(parts, title, sub, view, cut, look, tone)
  parts  {name: solid} or {name: (solid, look)}; look = a name in LOOKS, '#rrggbb', or 'ghost'
  view   front back left right top bottom iso, or a direction from the part to the eye
  cut    'y' or ('y', 2.5): slice there and take the near half away. Cut faces are flat colored, one color per part
  look   (x0,x1,y0,y1,z0,z1) to zoom in on a detail
  tone   'bad' (red) or 'good' (green) heading, for before and after
board(file, panels, title, checked=None, cols=None, width=1600, number=None)
  checked = what was checked, in a few words. Without it the picture is stamped as a sketch.
  number  = number the panels, so people can answer "2, with the end of 3". On by default from three panels up.
  Returns a list of layout problems and prints them. Fix them, then look at the picture.

Command line: pics.py FILE... -o out.png [--view iso] [--cut y] [--title T]      one panel per file, same camera and scale
"""
import argparse, math, os, re, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import geo
from geo import M, arrays

#          color              metal rough
LOOKS = {'black': ((.030, .031, .034), .35, .42), 'steel': ((.42, .42, .43), 1., .32), 'alu': ((.50, .52, .55), .8, .45),
         'brass': ((.70, .50, .20), 1., .32), 'white': ((.85, .84, .80), 0., .60), 'rubber': ((.05, .05, .05), 0., .75),
         'plastic': ((.35, .45, .58), 0., .45), 'hot': ((.80, .16, .05), 0., .50), 'grey': ((.45, .47, .50), 0., .55)}
CYCLE = ['alu', 'plastic', 'brass', 'white', 'steel', 'grey']
CUTS = ['#8fa9c4', '#e0a77d', '#9dbd8c', '#c9a7cf', '#e3cc79', '#86bdb8', '#d99a9a', '#b7b19c']
VIEWS = {'front': (0, -1, 0), 'back': (0, 1, 0), 'left': (-1, 0, 0), 'right': (1, 0, 0), 'top': (0, 0, 1), 'bottom': (0, 0, -1), 'iso': (-.55, -1, .62)}
INK, SOFT, RED, GREEN, BLUE, BG = '#17181a', '#5b5d60', '#b3231e', '#1a6e3a', '#1f5fa8', (222, 225, 229)


def font(px, bold=False):
    for d in ('/usr/share/fonts/truetype/dejavu/', '/System/Library/Fonts/Supplemental/', 'C:/Windows/Fonts/'):
        for n in (('DejaVuSans-Bold.ttf', 'Arial Bold.ttf', 'arialbd.ttf') if bold else ('DejaVuSans.ttf', 'Arial.ttf', 'arial.ttf')):
            if os.path.exists(d + n): return ImageFont.truetype(d + n, round(px))
    return ImageFont.load_default(round(px))


def _rgb(h): return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


# ---------------------------------------------------------------- rendering
def _environment():
    """a plain studio, so metal looks like metal"""
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk
    H = 256; yy, xx = np.mgrid[0:H, 0:2 * H]; el = (yy / (H - 1) - .5) * np.pi; az = xx / (2 * H) * 2 * np.pi
    e = .42 + .35 * np.clip(np.sin(el), 0, 1)
    for a0, e0, wa, we, g in [(a, .95, .85, .16, 2.4) for a in np.linspace(0, 2 * np.pi, 5)[:-1]] + [(4.7, .25, .5, .25, 1.4)]:
        d = (az - a0 + np.pi) % (2 * np.pi) - np.pi
        e = e + g / (1 + np.exp((abs(d) - wa) * 18)) / (1 + np.exp((abs(el - e0) - we) * 18))
    im = vtk.vtkImageData(); im.SetDimensions(2 * H, H, 1)
    im.GetPointData().SetScalars(numpy_to_vtk(np.dstack([e, e, e * 1.02]).astype(np.float32).reshape(-1, 3), deep=1))
    t = vtk.vtkTexture(); t.SetInputData(im); t.SetColorModeToDirectScalars(); t.MipmapOn(); t.InterpolateOn()
    return t


def _poly(V, T):
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    p = vtk.vtkPolyData(); q = vtk.vtkPoints(); q.SetData(numpy_to_vtk(np.asarray(V, float), deep=1)); p.SetPoints(q)
    c = vtk.vtkCellArray(); c.SetCells(len(T), numpy_to_vtkIdTypeArray(np.c_[np.full(len(T), 3), T].astype(np.int64).ravel(), deep=1)); p.SetPolys(c)
    return p


def _axes(view):
    d = np.array(VIEWS.get(view, view) if isinstance(view, str) else view, float); d /= np.linalg.norm(d)
    up = np.array([0, 1., 0]) if abs(d[2]) > .98 else np.array([0, 0, 1.])
    if d[2] < -.98: up = -up
    r = np.cross(up, d); r /= np.linalg.norm(r)
    return d, r, np.cross(d, r)


def render(items, view, centre, mm_high, size):
    """items: [(V, T, (color, metal, rough) or None for a flat cut face, opacity, flat color)]"""
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, vtk_to_numpy
    vtk.vtkObject.GlobalWarningDisplayOff()
    d, r, u = _axes(view)
    R = vtk.vtkRenderer(); R.SetBackground(*[c / 255 for c in BG]); R.UseImageBasedLightingOn(); R.SetEnvironmentTexture(_environment(), False)
    R.SetEnvironmentUp(*u); R.SetEnvironmentRight(*r)
    for V, T, mat, alpha, flat in items:
        if not len(T): continue
        N = vtk.vtkPolyDataNormals(); N.SetInputData(_poly(V, T)); N.SetFeatureAngle(24); N.SplittingOn(); N.ConsistencyOff()
        m = vtk.vtkPolyDataMapper(); m.SetInputConnection(N.GetOutputPort()); m.ScalarVisibilityOff()
        A = vtk.vtkActor(); A.SetMapper(m); P = A.GetProperty(); P.SetOpacity(alpha)
        if isinstance(mat, str):
            a = numpy_to_vtk(flat, deep=1); D = _poly(V, T); D.GetPointData().SetScalars(a); m.SetInputDataObject(D); m.ScalarVisibilityOn(); m.SetColorModeToDirectScalars(); P.SetAmbient(.75); P.SetDiffuse(.3); P.SetSpecular(0)
        elif mat is None:
            P.SetColor(*flat); P.LightingOff()
        else:
            P.SetInterpolationToPBR(); P.SetColor(*mat[0]); P.SetMetallic(mat[1]); P.SetRoughness(mat[2])
        R.AddActor(A)
        E = vtk.vtkFeatureEdges(); E.SetInputData(_poly(V, T)); E.SetFeatureAngle(30)
        E.ManifoldEdgesOff(); E.NonManifoldEdgesOff(); E.ColoringOff(); E.SetBoundaryEdges(mat is None); E.SetFeatureEdges(mat is not None)
        n = vtk.vtkPolyDataMapper(); n.SetInputConnection(E.GetOutputPort()); n.ScalarVisibilityOff(); n.SetResolveCoincidentTopologyToPolygonOffset()
        B = vtk.vtkActor(); B.SetMapper(n); q = B.GetProperty(); q.SetColor(.05, .05, .06); q.SetLineWidth(1.6 if alpha == 1 else 1); q.SetOpacity(alpha if alpha == 1 else .45); q.LightingOff(); R.AddActor(B)
    L = vtk.vtkLight(); L.SetLightTypeToSceneLight(); L.SetPosition(*(d * 60 + u * 90 - r * 25)); L.SetFocalPoint(0, 0, 0); L.SetIntensity(.35); R.AddLight(L)
    w = vtk.vtkRenderWindow(); w.SetOffScreenRendering(1); w.SetMultiSamples(8); w.SetSize(*size); w.AddRenderer(R)
    c = R.GetActiveCamera(); c.ParallelProjectionOn(); c.SetFocalPoint(*centre); c.SetPosition(*(np.array(centre) + d * 1000)); c.SetViewUp(*u)
    c.SetParallelScale(mm_high / 2); R.ResetCameraClippingRange(); w.Render()
    f = vtk.vtkWindowToImageFilter(); f.SetInput(w); f.ReadFrontBufferOff(); f.Update(); o = f.GetOutput(); x, y, _ = o.GetDimensions()
    im = vtk_to_numpy(o.GetPointData().GetScalars()).reshape(y, x, -1)[::-1, :, :3].copy(); w.Finalize()
    return Image.fromarray(im)


# ---------------------------------------------------------------- panels
class Field:
    """a surface colored by a number at each point, such as stress. Goes into Panel in place of a solid"""
    STOPS = [(0, (38, 70, 140)), (.3, (70, 160, 190)), (.55, (150, 200, 120)), (.78, (240, 200, 70)), (1, (200, 35, 25))]

    def __init__(s, V, T, values, low, high, unit=''): s.V, s.T, s.values, s.low, s.high, s.unit = np.asarray(V, float), np.asarray(T), np.asarray(values, float), low, high, unit

    def color(s, v):
        f = np.clip((np.asarray(v, float) - s.low) / ((s.high - s.low) or 1), 0, 1); return np.stack([np.interp(f, [a for a, _ in s.STOPS], [c[i] for _, c in s.STOPS]) for i in range(3)], -1)


class Panel:
    def __init__(s, parts, title='', sub='', view='front', cut=None, look=None, tone=None):
        s.parts = parts if isinstance(parts, dict) else {'part': parts}
        s.title, s.sub, s.view, s.look, s.tone = title, sub, view, look, tone
        s.cut = (cut, 0.) if isinstance(cut, str) else cut
        s.marks = []

    def dim(s, a, b, label='', side='up', digits=1):
        """distance between two points. up/down measure across the picture, left/right measure up the picture, 'line' measures straight from a to b.
        The number is always worked out here. label goes in front of it."""
        s.marks.append(('dim', np.array(a, float), np.array(b, float), label, side, digits)); return s

    def note(s, text, at, tone=None):
        s.marks.append(('note', np.array(at, float), text, {'bad': RED, 'good': GREEN}.get(tone, INK))); return s

    def push(s, at, force, label='', held=False):
        """a load arrow whose head touches the point. force is a vector in newtons, and its size is printed.
        held=True draws it blue, for what holds the part. board() complains when all the loads on a panel don't balance."""
        F = np.array(force, float); n = np.linalg.norm(F); t = f'{n:.0f} N' if n >= 10 else f'{n:.2g} N'
        s.marks.append(('push', np.array(at, float), F, f'{t} {label}'.strip(), BLUE if held else RED)); return s

    def balance(s):
        """leftover force and moment of the push() loads: (N, N mm), with the largest load and largest moment for scale"""
        q = [(k[1], k[2]) for k in s.marks if k[0] == 'push']; o = q[0][0]
        return sum(f for _, f in q), sum(np.cross(a - o, f) for a, f in q), max(np.linalg.norm(f) for _, f in q), max([np.linalg.norm(np.cross(a - o, f)) for a, f in q] + [1e-9])

    def items(s):
        d, r, u = _axes(s.view); out = []
        for i, (k, v) in enumerate(s.parts.items()):
            if isinstance(v, Field): out.append((v.V, v.T, 'field', 1., v.color(v.values).astype(np.uint8))); continue
            m, lk = v if isinstance(v, tuple) else (v, CYCLE[i % len(CYCLE)])
            m = geo.load(m); alpha = .22 if lk == 'ghost' else 1.
            mat = LOOKS['grey'] if lk == 'ghost' else LOOKS[lk] if lk in LOOKS else (_rgb(lk), 0., .5)
            if s.cut and alpha == 1.:
                ax, at = s.cut; n = np.zeros(3); n[geo.AXES[ax]] = -1. if d[geo.AXES[ax]] >= 0 else 1.
                o = at * n[geo.AXES[ax]]; m = m.trim_by_plane(n.tolist(), float(o))
                if m.is_empty(): continue
                V, T = arrays(m); face = (abs(V[T][:, :, geo.AXES[ax]] - at) < 1e-4).all(1)
                out += [(V, T[~face], mat, 1., None), (V, T[face], None, 1., _rgb(CUTS[i % len(CUTS)]))]
            else:
                out.append((*arrays(m), mat, alpha, None))
        if not out: raise ValueError(f'panel "{s.title}" is empty after the cut')
        return out

    def extent(s, items):
        d, r, u = _axes(s.view)
        if s.look:
            b = s.look; P = np.array([(x, y, z) for x in b[:2] for y in b[2:4] for z in b[4:]], float)
        else:
            P = np.vstack([V[np.unique(T)] for V, T, *_ in items if len(T)])
        return (P @ r).min(), (P @ r).max(), (P @ u).min(), (P @ u).max()


def _wrap(dr, text, f, w):
    out = []
    for para in text.split('\n'):
        line = ''
        for word in para.split():
            t = f'{line} {word}'.strip()
            if line and dr.textlength(t, font=f) > w: out.append(line); line = word
            else: line = t
        out.append(line)
    return out


def _arrow(dr, a, b, c, w=3, head=15, both=False):
    a, b = np.array(a, float), np.array(b, float); L = np.linalg.norm(b - a)
    if L < 1: return
    t = (b - a) / L; n = np.array([-t[1], t[0]]); h = min(head, L * .45)
    dr.line([tuple(a + t * h * both * .8), tuple(b - t * h * .8)], fill=c, width=w)
    for p, k in ((b, 1), (a, -1))[:2 if both else 1]: dr.polygon([tuple(p), tuple(p - k * t * h + n * h * .36), tuple(p - k * t * h - n * h * .36)], fill=c)


class _Room:
    """keeps labels off the part and off each other"""
    def __init__(s, im):
        a = np.asarray(im).astype(int); s.g = 4; m = (abs(a - np.array(BG)).sum(2) > 14)
        H, W = m.shape[0] // 4 * 4, m.shape[1] // 4 * 4
        s.part = m[:H, :W].reshape(H // 4, 4, W // 4, 4).any((1, 3)); s.used = np.zeros_like(s.part)

    def box(s, x0, y0, x1, y1): return slice(max(0, int(y0 // 4)), max(0, int(-(-y1 // 4)))), slice(max(0, int(x0 // 4)), max(0, int(-(-x1 // 4))))

    def take(s, *b): s.used[s.box(*b)] = True

    def line(s, a, b):
        n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) // 3) + 2
        x = np.clip((np.linspace(a[0], b[0], n) // 4).astype(int), 0, s.used.shape[1] - 1); y = np.clip((np.linspace(a[1], b[1], n) // 4).astype(int), 0, s.used.shape[0] - 1)
        return y, x

    def find(s, at, w, h, pad=10):
        """nearest free place for a w x h box, with a clear leader back to the point"""
        H, W = s.part.shape; busy = s.part | s.used
        I = np.zeros((H + 1, W + 1), int); I[1:, 1:] = busy.cumsum(0).cumsum(1); bw, bh = int(-(-(w + 2 * pad) // 4)), int(-(-(h + 2 * pad) // 4))
        if bw >= W or bh >= H: return None
        free = (I[bh:, bw:] - I[:-bh, bw:] - I[bh:, :-bw] + I[:-bh, :-bw]) == 0
        ys, xs = np.nonzero(free)
        if not len(xs): return None
        cx, cy = xs * 4 + (w + 2 * pad) / 2, ys * 4 + (h + 2 * pad) / 2
        cost = np.hypot(np.maximum(abs(cx - at[0]) - w / 2, 0) * 1.15, np.maximum(abs(cy - at[1]) - h / 2, 0)) + .12 * abs(cx - at[0])
        for i in np.argsort(cost)[:4000:7]:
            x, y = xs[i] * 4 + pad, ys[i] * 4 + pad; e = (min(max(at[0], x), x + w), min(max(at[1], y), y + h))
            if np.hypot(e[0] - at[0], e[1] - at[1]) < 26: continue
            if s.used[s.line(at, e)].any(): continue
            return x, y, e
        return None


def _draw(p, items, box, scale, size, fs, problems, tag):
    """one panel: rendering plus marks. Returns None when a label has no room"""
    W, H = size; d, r, u = _axes(p.view); cr, cu = (box[0] + box[1]) / 2, (box[2] + box[3]) / 2; c = r * cr + u * cu
    im = render(items, p.view, c, H / scale, size); dr = ImageDraw.Draw(im); room = _Room(im); f = font(fs, True); lh = fs * 1.25
    X = lambda q: np.array([W / 2 + (q @ r - cr) * scale, H / 2 - (q @ u - cu) * scale])
    def text(x, y, lines, col, centre=False):
        w = max(dr.textlength(t, font=f) for t in lines)
        for i, t in enumerate(lines): dr.text((x + ((w - dr.textlength(t, font=f)) / 2 if centre else 0), y + i * lh), t, font=f, fill=col, stroke_width=4, stroke_fill=BG)
    ok = True
    for k in p.marks:
        if k[0] == 'dim':
            _, a, b, label, side, digits = k; A, B = X(a), X(b)
            v = abs((b - a) @ r) if side in ('up', 'down') else abs((b - a) @ u) if side in ('left', 'right') else np.linalg.norm(b - a)
            t = f'{label} {v:.{digits}f}'.strip(); tw = dr.textlength(t, font=f)
            if side == 'line':
                if abs(np.dot(b - a, d)) > .02 * v: problems.append(f'{tag}: "{t}" runs toward the eye, so its line looks shorter than it is')
                _arrow(dr, A, B, INK, both=True); mid = (A + B) / 2; q = room.find(mid, tw, lh)
                if q is None: ok = False; continue
                text(q[0], q[1], [t], INK); room.take(q[0], q[1], q[0] + tw, q[1] + lh); continue
            ax = 0 if side in ('up', 'down') else 1; lo, hi = sorted((A[ax], B[ax])); sg = -1 if side in ('up', 'left') else 1
            wide = tw if ax == 0 else lh; m0, m1 = min(lo, (lo + hi - wide) / 2), max(hi, (lo + hi + wide) / 2); need = (lh + 14) if ax == 0 else tw + 24
            lim = H if ax == 0 else W; start = (min if sg < 0 else max)(A[1 - ax], B[1 - ax]); at = None
            for q in np.arange(start + sg * 18, 0 if sg < 0 else lim, sg * 4):                       # first clear lane outside the part
                e = q + sg * need; l0, l1 = sorted((q - sg * 8, e))
                if l0 < 0 or l1 > lim: break
                bx = (m0, l0, m1, l1) if ax == 0 else (l0, m0, l1, m1)
                if m0 >= 0 and m1 <= (W if ax == 0 else H) and not (room.part | room.used)[room.box(*bx)].any(): at = q; break
            if at is None: ok = False; continue
            for P in (A, B):
                e = P.copy(); e[1 - ax] = at + sg * 6; s0 = P.copy(); s0[1 - ax] += sg * 4; dr.line([tuple(s0), tuple(e)], fill=INK, width=1); room.used[room.line(s0, e)] = True
            P, Q = A.copy(), B.copy(); P[1 - ax] = Q[1 - ax] = at; _arrow(dr, P, Q, INK, both=True, head=13)
            if ax == 0: x, y = (lo + hi - tw) / 2, at + (-lh - 4 if sg < 0 else 6)
            else: x, y = (at - tw - 10 if sg < 0 else at + 10), (lo + hi - lh) / 2
            text(x, y, [t], INK); room.take(*bx)
        if k[0] == 'push':
            _, at, v, t, col = k; A = X(at); s2 = np.array([v @ r, -(v @ u)]); n = np.linalg.norm(s2)
            if n < .2 * np.linalg.norm(v): problems.append(f'{tag}: load "{t}" points at the eye, show it in another view'); continue
            s2 = s2 / n; tail = A - s2 * 78; _arrow(dr, tail, A, col, w=5, head=20); ls = _wrap(dr, t, f, W * .3); w = max(dr.textlength(q, font=f) for q in ls); h = lh * len(ls)
            room.take(min(tail[0], A[0]) - 4, min(tail[1], A[1]) - 4, max(tail[0], A[0]) + 4, max(tail[1], A[1]) + 4); keep = room.used.copy(); room.used[room.line(tail, A)] = True
            q = None
            for ang in (0, .5, -.5, 1.1, -1.1, 1.57, -1.57):
                co, si = math.cos(ang), math.sin(ang); dd = -np.array([s2[0] * co - s2[1] * si, s2[0] * si + s2[1] * co]); cc = tail + dd * (10 + abs(dd[0]) * w / 2 + abs(dd[1]) * h / 2)
                b = (cc[0] - w / 2, cc[1] - h / 2, cc[0] + w / 2, cc[1] + h / 2)
                if b[0] >= 4 and b[1] >= 0 and b[2] <= W - 4 and b[3] <= H and not (room.part | room.used)[room.box(*b)].any(): q = b; break
            if q is None or not (-1 < tail[0] < W and -1 < tail[1] < H): ok = False; continue
            text(q[0], q[1], ls, col, True); room.take(*q)
    for k in p.marks:                                                      # notes last, they can go anywhere
        if k[0] != 'note': continue
        _, at, t, col = k; A = X(at); ls = _wrap(dr, t, f, min(W * .42, fs * 17)); w = max(dr.textlength(q, font=f) for q in ls); h = lh * len(ls)
        if not (0 <= A[0] <= W and 0 <= A[1] <= H): problems.append(f'{tag}: "{t}" points outside the panel'); continue
        q = room.find(A, w, h)
        if q is None: ok = False; continue
        x, y, e = q; dr.line([tuple(A), e], fill=col, width=3); dr.ellipse([A[0] - 6, A[1] - 6, A[0] + 6, A[1] + 6], fill=col, outline='white')
        text(x, y, ls, col); room.take(x - 4, y - 4, x + w + 4, y + h + 4); room.used[room.line(A, e)] = True
    return im if ok else None


def board(file, panels, title='', checked=None, cols=None, width=1600, number=None, scale=None):
    panels = panels if isinstance(panels, list) else [panels]; n = len(panels); number = n > 2 if number is None else number; problems = []
    fs = max(24, width * .0165); hs = fs * 1.3; pad = 14
    its = [p.items() for p in panels]; ext = [p.extent(i) for p, i in zip(panels, its)]
    box = {}                                                               # panels with the same view and zoom share one frame
    key = lambda p: (str(p.view), str(p.look))
    for p, e in zip(panels, ext): b = box.get(key(p), e); box[key(p)] = (min(b[0], e[0]), max(b[1], e[1]), min(b[2], e[2]), max(b[3], e[3]))
    zoomed = len({key(p)[1] for p in panels}) > 1
    ow, oh = max(b[1] - b[0] for b in box.values()), max(b[3] - b[2] for b in box.values())
    head = hs * 1.5 + (fs * 1.35 if any(p.sub for p in panels) else 0)
    marked = any(p.marks for p in panels); f0 = font(fs, True)
    side = max([2 * (f0.getlength(f'{k[3]} 000.0') + 50) for p in panels for k in p.marks if k[0] == 'dim' and k[4] in ('left', 'right')] + [fs * 1.6])
    def plan(c, extra):
        pw = (width - pad * (c + 1)) / c; sc = max(pw - side * (1 + extra / 1600), pw * .25) / ow; ph = oh * sc + extra
        if ph > width * .8: sc *= (width * .8 - extra) / (oh * sc); ph = width * .8
        return pw, sc, ph
    low = max([sum(1 for k in p.marks) for p in panels] + [0]); extra0 = fs * (1.2 + (1.6 * min(low, 5) if marked else 0))
    if cols is None:                                                       # biggest parts that keep the board from getting much taller than wide
        rank = []
        for c in range(1, min(n, 4) + 1):
            pw, sc, ph = plan(c, extra0); tall = math.ceil(n / c) * (ph + head) / width; rank.append((sc / max(1, tall / 1.2)**2 * (n / (c * math.ceil(n / c)))**.7, c))
        cols = max(rank)[1]
    for k in range(9):                                                     # grow the panels until every label fits
        pw, sc, ph = plan(cols, extra0 + k * fs * 2.2); shots = []; pr = []
        for i, (p, it) in enumerate(zip(panels, its)):
            b = box[key(p)]; s = min((pw - side) / (b[1] - b[0]), (ph - extra0 - k * fs * 2.2) / (b[3] - b[2])) if zoomed else sc
            q = _draw(p, it, b, s, (int(pw), int(ph)), fs, pr, p.title or f'panel {i+1}'); shots.append((q, s))
            if q is None: break
        if all(q for q, _ in shots) and len(shots) == n: break
    else:
        pr.append(f'"{panels[len(shots)-1].title}" has more labels than room: drop some, or use fewer columns'); raise ValueError(pr[-1])
    for p in panels:
        if any(k[0] == 'push' for k in p.marks):
            F, Mo, f1, m1 = p.balance()
            if np.linalg.norm(F) > .02 * f1 or np.linalg.norm(Mo) > .03 * m1: pr.append(f'"{p.title}": the loads don\'t balance, leftover {np.round(F, 1).tolist()} N and {np.round(Mo).tolist()} N mm')
    used = [np.nonzero((abs(np.asarray(q).astype(int) - np.array(BG)).sum(2) > 14).any(1))[0] for q, _ in shots]   # trim height no panel uses
    y0, y1 = max(0, min(u[0] for u in used) - int(fs * .8)), min(int(ph), max(u[-1] for u in used) + int(fs * .8)); ph = y1 - y0
    shots = [(q.crop((0, y0, q.width, y1)), v) for q, v in shots]
    problems += pr; rows = math.ceil(n / cols); top = int(hs * 2.1) if title else pad; foot = int(fs * 1.9)
    im = Image.new('RGB', (width, int(top + rows * (head + ph + pad) + foot)), 'white'); dr = ImageDraw.Draw(im)
    if title:
        f = font(hs * 1.25, True); dr.text((pad, hs * .4), title, font=f, fill=INK)
        if dr.textlength(title, font=f) > width - 2 * pad: problems.append('the title runs off the picture')
    for i, (p, (q, s)) in enumerate(zip(panels, shots)):
        x, y = int(pad + (i % cols) * (pw + pad)), int(top + (i // cols) * (head + ph + pad)); t = (f'{i+1}  ' if number else '') + p.title; f = font(hs, True)
        dr.text((x, y + hs * .1), t, font=f, fill={'bad': RED, 'good': GREEN}.get(p.tone, INK))
        if dr.textlength(t, font=f) > pw: problems.append(f'"{t}" is wider than its panel')
        if p.sub:
            dr.text((x, y + hs * 1.45), p.sub, font=font(fs), fill=SOFT)
            if dr.textlength(p.sub, font=font(fs)) > pw: problems.append(f'"{p.sub}" is wider than its panel')
        im.paste(q, (x, int(y + head)))
    y = im.height - foot * .8; f = font(fs * .85)
    if not zoomed:
        L = next(v for v in (100, 50, 20, 10, 5, 2, 1, .5, .2, .1) if v * sc < width * .25 or v == .1); x1 = width - pad; x0 = x1 - L * sc
        dr.line([(x0, y + 8), (x1, y + 8)], fill=INK, width=4); t = f'{L:g} mm'; dr.text((x0 - 12 - dr.textlength(t, font=f), y - 6), t, font=f, fill=INK)
    fl = next((v for p in panels for v in p.parts.values() if isinstance(v, Field)), None)
    if fl:                                                                 # color key
        w = int(width * .22); x = int(width * .42); bar = np.repeat(fl.color(np.linspace(fl.low, fl.high, w))[None], 16, 0).astype(np.uint8); im.paste(Image.fromarray(bar), (x, int(y)))
        a, b = f'{fl.low:g}', f'{fl.high:.0f} {fl.unit}'; dr.text((x - 10 - dr.textlength(a, font=f), y - 6), a, font=f, fill=INK); dr.text((x + w + 10, y - 6), b, font=f, fill=INK)
    t, c = (f'Checked: {checked}', GREEN) if checked else ('Sketch. Sizes not checked.', '#9a5b00')
    dr.text((pad, y - 6), t, font=font(fs * .85, True), fill=c)
    im.save(file)
    for q in problems: print('CHECK', q)
    print(f'{file}: {im.width} x {im.height}, {n} panels, {sc:.1f} px per mm'); return problems


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('files', nargs='+'); a.add_argument('-o', default='board.png'); a.add_argument('--view', default='iso'); a.add_argument('--cut'); a.add_argument('--title', default='')
    a.add_argument('--checked'); o = a.parse_args()
    ps = [Panel(geo.load_parts(f) if re.search(r'\.(step|stp)$', f, re.I) else {'part': geo.load(f)}, os.path.splitext(os.path.basename(f))[0], view=o.view, cut=o.cut) for f in o.files]
    sys.exit(bool(board(o.o, ps, o.title, o.checked)))
