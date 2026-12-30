# Design tools

Small Python scripts for designing physical parts with an agent: labeled pictures, geometry checks, a cutting simulator, a stress solver, and an animated page of how the thing is made. Nothing in them knows any particular product; sizes, tools and holds are inputs. Units are mm, N and MPa.

```bash
bash tools/design/setup.sh                    # once per machine: Python packages, three.js, and system libraries on Debian/Ubuntu
source tools/design/venv/bin/activate
export PYTHONPATH=$PWD/tools/design           # so your own scripts can import them from any folder
python tools/design/selftest.py               # known answers, and mistakes the tools must catch
python tools/design/examples/clamp.py         # everything below on a bench clamp, into ./out/
```

| File | Use it for | Start with |
|---|---|---|
| `pics.py` | Options side by side, cutaways, before and after, load arrows, motion | `board('a.png', [Panel(...), ...])` |
| `geo.py` | Loading STEP/STL, overlaps, clearances, moves that collide, thin walls, comparing two versions | `python geo.py info part.step` |
| `cut.py` | Turning, drilling, threading and milling a part from stock with the cutter's real shape, checked against the CAD | `Job(...).hold().turn().check()` |
| `stress.py` | Stress in one part, with a finer second run to see if the answer has settled | `converged(...)` |
| `page.py` | One HTML file: every cut, assembly, take-apart, findings | `Page(...).part(...).save('x.html')` |
| `shot.py` | Playing every step of that page in Chrome and laying the frames on a sheet | `python shot.py x.html shots/` |

Each file opens with how to use it. `examples/clamp.py` is the longest example.

## What they don't tell you

- `cut.py` ends in PASS, FAIL or REVIEW. REVIEW means the result differs from the CAD and a person decides. The agent asks whether the CAD value there is intrinsic to the design or arbitrary. If it is arbitrary, the easy fix is to change the CAD. The answer goes in with `ruling()`, and an agent never answers for the person.
- `cut.py` doesn't model force, chatter, bending, burrs, tool breakage or coating. A pass means the shape is reachable, not that the cut is easy.
- Tool sizes are typical ones. Look up the real tool before trusting a clearance.
- Threads and knurls are cut, but left out of the comparison when the CAD draws them plain. The report says how much of the surface that is.
- `stress.py` is linear: no contact, no yielding, one part at a time. It is only as good as the loads you give it.
- `sweep` and the page's collision check look at a number of stops along a move. Something thinner than one stop can slip through.
- Bent sheet, casting, molding and printing aren't simulated. Show those on the page with `Page.shown()` and your own pictures.
