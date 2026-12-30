"""page: one HTML file that shows how a product is made, put together and taken apart. Opens offline, nothing to host.

    from page import Page
    p = Page('How the clamp is made', 'Bench clamp, two parts')
    p.part('out/screw.json', look='steel', note='18 mm steel bar')             # from cut.Job.save(). One line per part
    p.shown('Bracket', [('Laser cut the blank', 'fiber laser', 'on the slat bed', 'bracket-1.png')])   # a process cut.py can't simulate: pictures
    p.assembly({'frame': (frame, 'alu'), 'screw': (screw, 'steel')}, cut='y')  # parts where they sit when assembled
    p.step('Screw it in', {'screw': [(0, dict(move=(0,0,40))), (1, {})]}, tool='Fingers', allow=[('frame','screw')])
    p.finding('The corner needed a radius', 'before-after.png', 'R0.5, so an R0.4 insert can cut it')
    p.to_test('Clamp 400 N on a scale'); p.source('Insert sizes', 'https://...')
    ok = p.save('out/clamp.html')                                              # also runs every assembly move and prints what collides

A move is a list of (time 0 to 1, keywords of geo.pose). The last one is normally {} = home. Taking apart plays the same steps backwards;
give take_apart=[...step numbers...] or use p.step(..., apart=True) for its own steps."""
import base64, gzip, html, json, os
import numpy as np
from geo import AXES, arrays, clash, load, pack, pose, quantize

HERE = os.path.dirname(os.path.abspath(__file__))
LOOKS = ('black', 'steel', 'alu', 'brass', 'white', 'rubber', 'plastic', 'hot', 'grey')


def at(keys, u):
    """the pose keywords at time u"""
    full = lambda k: dict(move=k.get('move', (0, 0, 0)), turn=k.get('turn', 0.), axis=k.get('axis'), about=k.get('about'))
    ax = next((k['axis'] for _, k in keys if 'axis' in k), 'x'); ab = next((k['about'] for _, k in keys if 'about' in k), (0, 0, 0)); K = [(t, full(k)) for t, k in keys]
    for (a, p), (b, q) in zip(K[:-1], K[1:]):
        if u <= b: f = min(max((u - a) / ((b - a) or 1), 0), 1); break
    else: p = q = K[-1][1]; f = 1.
    return dict(move=tuple(m + (n - m) * f for m, n in zip(p['move'], q['move'])), turn=p['turn'] + (q['turn'] - p['turn']) * f, axis=ax, about=ab)


class Page:
    def __init__(s, title, sub=''): s.d = dict(title=title, sub=sub, parts=[], steps=[], apart=[], find=[], tests=[], src=[], limits='Forces, chatter, burrs, bending and coating.'); s.blobs = {}; s.asm = {}

    def _pic(s, f):
        kind = {'png': 'png', 'jpg': 'jpeg', 'jpeg': 'jpeg', 'webp': 'webp'}[f.rsplit('.', 1)[-1].lower()]; return f'data:image/{kind};base64,' + base64.b64encode(open(f, 'rb').read()).decode()

    def _look(s, k):
        if k not in LOOKS: raise ValueError(f'look is one of {LOOKS}')
        return k

    def part(s, file, look='alu', note=''):
        j = json.load(open(file)); s.d['parts'].append(dict(key=j['key'], name=j['name'], look=s._look(look), note=note)); s.blobs[j['key']] = j
        if j['stat']['fails']: print(f"WARNING {j['name']} did not pass its check: {j['stat']['fails']}")
        for a in j['stat'].get('asks', []):
            if a['ok'] is None: print(f"WARNING {j['name']} waits for a person to decide {a['code']}: {a['text']}")
        return s

    def shown(s, name, steps, note=''):
        """steps = [(title, tool, held by, picture file[, note])]"""
        s.d['parts'].append(dict(key='p-' + name.lower().replace(' ', '-'), name=name, note=note, pics=[dict(name=q[0], tool=q[1], hold=q[2], img=s._pic(q[3]), note=q[4] if len(q) > 4 else '') for q in steps])); return s

    def assembly(s, parts, cut=None, cut_at=0., note=''):
        """parts = {name: solid or (solid, look)}. cut = 'x', 'y' or 'z' to look inside, sliced at cut_at"""
        s.asm = {k: (load(v[0]), s._look(v[1])) if isinstance(v, tuple) else (load(v), 'alu') for k, v in parts.items()}; s.d['cut'] = [AXES[cut], cut_at] if cut else None; s.d['asmnote'] = note; return s

    def step(s, name, moves, tool='', note='', show=None, allow=(), apart=False, cut=True, seconds=6):
        """show = the other parts in view. Left out: everything that moved in an earlier step, plus the first part. allow = pairs meant to overlap"""
        L = s.d['apart' if apart else 'steps']
        for k in moves:
            if k not in s.asm: raise ValueError(f'no part called {k}')
        if show is None: seen = [k for q in L for k in q['moves']]; show = list(dict.fromkeys([q for q in ([next(k for k in s.asm if k not in moves)] if len(s.asm) > len(moves) else []) + seen if q not in moves]))
        L.append(dict(name=name, tool=tool, note=note, show=list(show), cut=cut, dur=seconds, allow=[list(q) for q in allow],
                      moves={k: [[t, dict(move=list(map(float, q.get('move', (0, 0, 0)))), turn=float(q.get('turn', 0)), **{a: q[a] if a == 'axis' else list(map(float, q[a])) for a in ('axis', 'about') if a in q})] for t, q in v] for k, v in moves.items()})); return s

    def finding(s, title, picture, note=''): s.d['find'].append(dict(t=title, img=s._pic(picture), note=note)); return s
    def to_test(s, text): s.d['tests'].append(text); return s
    def source(s, title, url): s.d['src'].append([title, url]); return s
    def not_simulated(s, text): s.d['limits'] = text; return s

    def collisions(s, n=30, least=.02):
        """plays every step and lists [(step, moving part, other part, worst mm3, time)]"""
        bad = []
        for q in s.d['steps'] + s.d['apart']:
            ok = {frozenset(a) for a in q['allow']}; worst = {}
            for u in np.linspace(0, 1, n + 1):
                P = {k: pose(s.asm[k][0], **at([(t, m) for t, m in v], u)) for k, v in q['moves'].items()}; names = list(P); P.update({k: s.asm[k][0] for k in q['show']})
                for i, a in enumerate(names):
                    for b in names[i + 1:] + q['show']:
                        if frozenset((a, b)) in ok: continue
                        v = clash(P[a], P[b])
                        if v > worst.get((a, b), (least,))[0]: worst[a, b] = (v, round(float(u), 2))
            bad += [(q['name'], a, b, round(v, 3), u) for (a, b), (v, u) in worst.items()]
        return bad

    def save(s, file):
        three = [HERE + '/venv/three/' + f for f in ('build/three.min.js', 'examples/js/controls/OrbitControls.js')]
        if not all(map(os.path.exists, three)): raise SystemExit('three.js is missing: run setup.sh')
        if s.asm:
            s.blobs['asm'] = {}
            for k, (m, look) in s.asm.items(): V, _ = arrays(m); O = (V.min(0) + V.max(0)) / 2; Q = min(600., 32000 / float(abs(V - O).max() + .01)); s.blobs['asm'][k] = dict(pack(*quantize(m, O, Q)), Q=Q, o=O.tolist(), look=look)
        bad = s.collisions(); 
        for b in bad: print(f'COLLISION in "{b[0]}": {b[1]} runs {b[3]} mm3 into {b[2]} at time {b[4]}')
        js = lambda o: json.dumps(o, separators=(',', ':')).replace('</', '<\\/'); zipped = lambda o: base64.b64encode(gzip.compress(json.dumps(o, separators=(',', ':')).encode(), 9, mtime=0)).decode()
        out = open(HERE + '/walk/index.html').read().replace('{{TITLE}}', html.escape(s.d['title']))
        put = {'{{LIBS}}': '\n'.join('<script>' + open(f).read().replace('</script', '<\\/script') + '</script>' for f in three), '{{DATA}}': f'<script type="application/json" id="data">{js(s.d)}</script>\n' + '\n'.join(f'<script type="text/plain" id="d-{html.escape(k)}">{zipped(v)}</script>' for k, v in s.blobs.items()), '{{APP}}': '<script>' + open(HERE + '/walk/app.js').read() + '</script>'}
        for k, v in put.items(): out = out.replace(k, v)
        os.makedirs(os.path.dirname(file) or '.', exist_ok=True); open(file, 'w').write(out); print(f"{file}: {len(out) / 1e6:.2f} MB, {len(s.d['parts'])} parts, {len(s.d['steps'])} assembly steps, {len(bad)} collisions"); return not bad
