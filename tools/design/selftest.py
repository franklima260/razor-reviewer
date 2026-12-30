"""selftest: every tool against an answer worked out by hand, and against mistakes it has to catch. About 20 seconds. Exit code 1 on any miss."""
import math, sys
import cadquery as cq
from cut import *
from geo import clash, gap, rev, section, sweep, walls
from page import Page
from pics import Panel
from stress import near, solve

bad = 0


def same(what, got, want, tol):
    global bad
    ok = abs(got - want) <= tol; bad += not ok; print(f"{'ok  ' if ok else 'MISS'} {what}: {got:.4g}, should be {want:.4g}")


def true(what, ok):
    global bad
    bad += not ok; print(f"{'ok  ' if ok else 'MISS'} {what}")


def refuses(what, f):
    try: f()
    except ValueError as e: return true(f'refuses {what} ({str(e)[:60]}...)', True)
    true(f'refuses {what}', False)


# solids
same('cone volume', rev([(0, 0), (0, 5), (15.6, 0)], n=360).volume(), math.pi * 25 * 15.6 / 3, .5)
same('cut face of a cube', section(box(0, 4, 0, 4, 0, 4), 'y', 2).area, 16, 1e-3)
same('overlap', clash(box(0, 2, 0, 2, 0, 2), box(1, 3, 0, 2, 0, 2)), 4, 1e-3)
same('gap', gap(box(0, 1, 0, 1, 0, 1), box(3, 4, 0, 1, 0, 1)), 2, 1e-3)
tube = cyl(10, 0, 20) - cyl(9.2, -1, 21); same('thinnest wall', walls(tube, .5)[0], .4, .01)
plate = lambda d: {'plate': box(9, 10, -9, 9, -9, 9) - cyl(d, 8, 11)}; pin = cyl(4, 0, 5); path = lambda u: dict(move=(12 * u, 0, 0))
same('pin through a clear hole', sweep(pin, plate(4.2), path)[0][1], 0, 1e-6); true('pin catches in a tight hole', sweep(pin, plate(3.8), path)[0][1] > .5)
# stress
b = cq.Workplane('XY').box(100, 10, 8, centered=(False, True, True)); r = solve(b, 70000, .3, [([0, 0, -50], near(x=100))], [near(x=0)], size=4, quiet=True); I = 10 * 8**3 / 12
same('cantilever tip', r.move, 50 * 100**3 / 3 / 70000 / I, .006); same('cantilever stress half way', r.most(x=(49.9, 50.1))[0] if len(r.X[abs(r.X[:, 0] - 50) < .1]) else r.most(x=(48, 52))[0], 50 * 50 * 4 / I, 1.2)
p = cq.Workplane('XY').box(120, 40, 3).faces('>Z').hole(8); pull = [([1200, 0, 0], near(x=60)), ([-1200, 0, 0], near(x=-60))]; r = solve(p, 70000, .3, pull, size=6, refine=[(-8, 8, -8, 8, -3, 3, .8)], quiet=True)
same('pulled plate with a hole, Heywood', float(r.p1.max()), (2 + .8**3) * 10 / .8, 1.6)
refuses('loads that do not balance', lambda: solve(p, 70000, .3, pull[:1], size=6)); same('leftover of two loads in a picture', Panel({'a': pin}).push((0, 0, 0), (0, 0, 5)).push((5, 0, 0), (0, 0, -4)).balance()[0][2], 1, 1e-9)
# cutting
fin = cyl(10, 0, 20, n=192) - cyl(4, 8, 21, n=192)


def job(**k):
    j = Job('Pin', fin, cyl(12, -30, 21, n=192)); j.quiet = True; j.hold('Collet', 'collet', face=k.get('face', -6), r=k.get('grip', 6)); j.turn('Turn', turning(.2), (-.1, 21), keep=rect(-60, 0, -.1, 9)); j.drill('Drill', k.get('d', 4), 8, 180, flute=k.get('flute', 20)); j.part_off('Part off', -2, 2); return j


def verdict(j):
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()): ok = j.check()
    assert ok == (j.stat['verdict'] == 'PASS'); return ok


true('a sound plan passes', verdict(job())); true('catches a drill that is too big', not verdict(job(d=4.4))); true('catches a drill that is too short', not verdict(job(flute=9)))
true('catches a collet that does not grip', not verdict(job(grip=8))); true('catches a tool in the collet', not verdict(job(face=0)))
j = Job('Block', box(0, 20, -5, 5, 0, 10), box(0, 20, -5, 5, 0, 11)); j.quiet = True; j.hold('Vise', 'vise', solids=[box(30, 50, 5, 20, -5, 5), box(30, 50, -20, -5, -5, 5)]); j.mill('Face', [(-8, 0, 10), (28, 0, 10)], 16, stick=30, holder_d=30); true('catches vise jaws that miss the part', not verdict(j))


def drilled(*holes):
    slab = box(0, 100, -50, 50, 0, 10); j = Job('Slab', slab - cyl(10, -1, 11, 'z', (50, 0)) - cyl(1, -1, 11, 'z', (20, 20)), slab); j.quiet = True
    j.hold('Vise', 'vise', solids=[box(0, 100, 50, 60, -5, 5), box(0, 100, -60, -50, -5, 5)])
    for d, x, y in holes: j.drill_from(f'Drill {d}', d, (x, y, 10), (0, 0, 1), 12, point=180)
    return j


true('passes a slab with both holes drilled', verdict(drilled((10, 50, 0), (1, 20, 20)))); true('catches a big hole never drilled', not verdict(drilled((1, 20, 20)))); true('catches a 1 mm hole never drilled', not verdict(drilled((10, 50, 0))))
# a difference from the CAD is a question for a person, never a FAIL by itself
j = drilled((1, 20, 20)); verdict(j); ask = j.stat['asks']; true('a difference asks a person, it does not fail', j.stat['verdict'] == 'REVIEW' and not j.stat['fails'])


def answered(j, ok):
    for a in ask: j.ruling(a['code'], ok, 'intrinsic', 'selftest.py', 'Selftest', 'example')
    verdict(j); return j.stat['verdict']


true('passes once the person accepts', answered(drilled((1, 20, 20)), True) == 'PASS'); true('fails once the person rejects', answered(drilled((1, 20, 20)), False) == 'FAIL')
true('an old answer does not cover a new difference', answered(drilled(), True) == 'REVIEW'); true('accepting a difference does not excuse a short drill', answered(job(flute=9), True) == 'FAIL')
refuses('a ruling without a name', lambda: job().ruling('left-000000', True, 'arbitrary', 'spec', '', 'x')); refuses('a ruling that skips where the value comes from', lambda: job().ruling('left-000000', True, '', 'spec', 'Ana', 'x')); refuses('a ruling that does not show how it knows', lambda: job().ruling('left-000000', True, 'arbitrary', '', 'Ana', 'x'))
step = cyl(20, 0, 20, n=192) + cyl(10, 20, 40, n=192); j = Job('Step', step, cyl(20.5, -30, 41, n=192)); j.quiet = True; j.hold('Collet', 'collet', face=-6, r=10.25)
j.turn('Turn', turning(.4), (-.1, 41.5), keep=rect(-60, 0, -.1, 10)); j.part_off('Part off', -2, 2); true('allows what an R0.4 insert leaves in a sharp corner', verdict(j))
# assembly moves
g = Page('t').assembly({'plate': plate(3.8)['plate'], 'pin': pin.translate([7, 0, 0])}); g.step('Push', {'pin': [(0, dict(move=(-8, 0, 0))), (1, {})]}); true('catches an assembly move that collides', len(g.collisions()) == 1)
print('all good' if not bad else f'{bad} missed'); sys.exit(bool(bad))
