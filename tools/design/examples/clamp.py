"""A small bench clamp, from shapes to pictures, checks, cutting plans, stress and the animated page.
Run from anywhere: python clamp.py [pictures|checks|cut|stress|page]. Writes to ./out/ . Tool and load figures are made up for the example."""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from geo import *


def frame(arm=14., web=14., tapped=True):
    """C-shaped frame. Screw axis at x = 28. The tapped hole is drawn at tap drill size"""
    f = box(0, 40, -8, 8, 0, 26 + arm) - M.batch_hull([box(40, 41, -9, 9, 12, 26)] + [cyl(4, -9, 9, 'y', (web + 2, z)) for z in (14, 24)])      # R2 inside corners
    return f - cyl(6.8, 20, 26 + arm + 1, 'z', (28, 0))


def screw(length=34.):
    """thumb screw along x: head 0 to 10, M8 shank after it. The thread is drawn plain"""
    c = .8; k = [(10 + .5 * (1 - math.sin(q)), 4 + .5 * (1 - math.cos(q))) for q in np.linspace(0, math.pi / 2, 8)][::-1]      # R0.5 under the head: an R0.4 insert can cut it
    return rev([(0, 0), (0, 9 - c), (c, 9), (10 - c, 9), (10, 9 - c), *k, (10 + length - 1, 4), (10 + length, 3), (10 + length, 0)], n=192)


def assembly(open_=0.):
    """the screw stands head up in the top arm, its end open_ mm above the lower jaw"""
    s = screw().rotate([0, 90, 0]).translate([28, 0, 12 + open_ + 44])
    return {'frame': (frame(), 'alu'), 'screw': (s, 'steel')}


def pictures():
    from pics import Panel, board
    P = []
    for name, a, w in (('Light', 9, 9), ('Even', 14, 14), ('Heavy web', 11, 18)):
        P.append(Panel({'frame': frame(a, w)}, name, cut='y').dim((0, 0, 0), (w, 0, 0), 'web', 'down').dim((40, 0, 26), (40, 0, 26 + a), 'arm', 'right'))
    board('out/options.png', P, 'How thick should the frame be?')
    a = assembly(6.); F = 400.
    p = Panel({'frame': (frame(), 'alu')}, 'What the frame feels', cut='y')
    p.push((28, 0, 26), (0, 0, F), 'from the screw thread').push((28, 0, 12), (0, 0, -F), 'from the work').dim((14, 0, 26), (28, 0, 26), 'lever', 'up')
    board('out/loads.png', p, 'Clamping loads')
    board('out/motion.png', [Panel(assembly(o), t, cut='y').dim((40, 0, 12), (40, 0, 12 + o), 'open', 'right') if o else Panel(assembly(o), t, cut='y') for o, t in ((13, "Open"), (6, 'Half way'), (0, 'Closed'))], 'Turning the screw')


def checks():
    P = {k: v[0] for k, v in assembly(6.).items()}
    print('overlaps:', clashes(P), '(the thread is meant to overlap: M8 in its tap drill hole)')
    print('thinnest wall of the frame, places under 1 mm:', walls(P['frame'], 1.))
    s = assembly(13.)['screw'][0]; pad = {'lower jaw': P['frame'].trim_by_plane([0, 0, -1], -12.)}
    print('screw down 13 mm against the lower jaw:', sweep(s, pad, lambda u: dict(move=(0, 0, -13 * u), turn=-13 * u / 1.25 * 360, axis='z', about=(28, 0, 0))))


def cut_screw():
    from cut import Job, rect, turning, groove_od, thread_od
    # drawn with the shank toward +X, the free end. 18 mm steel bar
    j = Job('Screw', screw(), cyl(18.5, -40, 45.5)); V = turning(.4)
    j.hold('Bar 53 out of the collet', 'collet', face=-7, r=9.25)
    j.turn('Turn the shank and face the end', V, (9.9, 46), rough=[8, 7, 6, 5], rs=(-.4, 20), text='35° insert, R0.4', keep=rect(-60, 0, 9.99, 9))
    j.turn('Turn the head', V, (-3.2, 12), text='35° insert, R0.4', keep=rect(-60, 0, .8, 9))
    j.thread('Cut the M8 x 1.25 thread', 3.23, 4.0, 1.25, (45.5, 13), tool=thread_od(side=.9))
    j.knurl('Knurl the head', 9, 1.2, 8.8, 40, .3)
    j.turn('Groove behind the head', groove_od(3, 12), (-3, -3), rs=(6, 20), keep=rect(-60, 0, 0, 6), text='3 mm blade')
    j.turn('Break the back edge from the groove', turning(.4, neutral=True), (-1.2, 1), rs=(7, 20), keep=rect(-60, 0, 0, 7), text='35° insert, neutral holder')
    j.part_off('Part off', -3, 3)
    return j


def cut_frame():
    from cut import Job
    jaw = lambda z, x0=-2, x1=42: [box(x0, x1, 8, 30, z - 26, z), box(x0, x1, -30, -8, z - 26, z)]
    j = Job('Frame', frame(), box(-1, 41, -8, 8, -1, 41))
    j.hold('Vise on the 16 mm sides, top up', 'vise', solids=jaw(36))
    face = [(x, y, 40.) for x, y in ((-8, 0), (48, 0))]
    j.mill('Face the top', face, 20, stick=35, holder_d=32)
    j.drill_from('Drill for the thread', 6.8, (28, 0, 40), (0, 0, 1), 18, flute=40)
    j.drill_from('Tap M8 x 1.25', 8, (28, 0, 40), (0, 0, 1), 13.9, tap=1.25, flute=22)
    j.hold('On end in the vise, open side up', 'vise', solids=jaw(10, -42, 2), turn=(0, -90, 0))
    # now old +x points up (z) and old +z points to -x
    j.mill('Face the open side', [(-48, 0, 40), (8, 0, 40)], 20, stick=35, holder_d=32)
    deep = [z for z in (34, 28, 22, 16, 14)]; pts = []
    for z in deep: pts += [(-21, -14, z), (-21, 14, z), (-17, 14, z), (-17, -14, z), (-21, -14, z)]
    j.mill('Mill the slot, five steps down', pts, 10, corner=2, stick=32, holder_d=25, flute=30, text='10 mm end mill, R2 corners')
    j.hold('Upside down', 'vise', solids=jaw(-4, -42, 2), turn=(0, -90, 0))
    j.mill('Face the bottom', [(-48, 0, 0), (8, 0, 0)], 20, stick=35, holder_d=32)
    j.hold('Back face up', 'vise', solids=jaw(-4, -2, 42), turn=(0, -90, 0))
    j.mill('Face the back', [(-8, 0, 0), (48, 0, 0)], 20, stick=35, holder_d=32)
    return j


def stress():
    from stress import near, converged
    import cadquery as cq
    f = cq.Workplane('XZ').polyline([(0, 0), (40, 0), (40, 12), (14, 12), (14, 26), (40, 26), (40, 40), (0, 40)]).close().extrude(8, both=True)
    f = f.edges('|Y').edges(cq.selectors.BoxSelector((13, -9, 11), (15, 9, 27))).fillet(2).faces('>Z').workplane(origin=(28, 0, 40)).hole(6.8, 14)
    F = 400.; r, ok = converged(f, 69000, .33, [((0, 0, F), near(z=(26, 40), x=(24, 32), y=(-4, 4))), ((0, 0, -F), near(z=12, x=(24, 32), y=(-4, 4)))], size=3., refine=[(12, 18, -8, 8, 11, 27, 1.)])
    r.picture('out/stress.png', 'Frame clamping 400 N'); print(f'6061-T6 yields at 276 MPa: {276 / r.peak:.1f} times the peak')
    return ok


def page():
    from page import Page
    for f, j in (('out/screw.json', cut_screw), ('out/frame.json', cut_frame)):
        if not os.path.exists(f): j = j(); j.check(); j.save(f)
    p = Page('How the bench clamp is made', 'Example, not a real product')
    p.part('out/screw.json', 'steel', '18 mm steel bar').part('out/frame.json', 'alu', '16 mm aluminum plate, sawn to 42 × 42')
    p.assembly(assembly(0.), cut='y')
    turns = 28 / 1.25 * 360; p.step('Screw it in', {'screw': [(0, dict(move=(0, 0, 40))), (.3, dict(move=(0, 0, 28))), (1, dict(turn=-turns, axis='z', about=(28, 0, 0)))]}, 'Fingers', 'About 22 turns.', allow=[('screw', 'frame')])
    if os.path.exists('out/options.png'): p.finding('The even frame was picked', 'out/options.png', 'An example of a finding: a picture and one line.')
    p.to_test('Clamp on a scale and read the force.'); return p.save('out/clamp.html')


if __name__ == '__main__':
    os.makedirs('out', exist_ok=True); what = sys.argv[1:] or ['pictures', 'checks', 'cut', 'stress', 'page']
    if 'pictures' in what: pictures()
    if 'checks' in what: checks()
    if 'cut' in what:
        for j in (cut_screw(), cut_frame()): j.check(); j.save(f'out/{j.key}.json')
    if 'stress' in what: stress()
    if 'page' in what: page()
