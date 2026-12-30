"""shot: opens a finished page in a real browser, plays every step, and lays the frames out on sheets to look at.

    shot.py out/clamp.html out/shots [--only screw,steps] [--at .5,1] [--phone]

Exit code 1 when the page logs an error, a step stays blank, or the page is wider than the screen. LOOK at the sheets: a frame can be wrong without an error."""
import argparse, io, math, os, shutil, sys
from pathlib import Path


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('page'); a.add_argument('out'); a.add_argument('--only', default=''); a.add_argument('--at', default='.5'); a.add_argument('--phone', action='store_true'); o = a.parse_args()
    from PIL import Image, ImageDraw
    from playwright.sync_api import sync_playwright
    from pics import font
    exe = next((shutil.which(n) for n in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome') if shutil.which(n)), None)
    os.makedirs(o.out, exist_ok=True); bad = []; W, H = (390, 780) if o.phone else (1280, 760); times = [float(q) for q in o.at.split(',')]
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe, args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        g = b.new_page(viewport=dict(width=W, height=H), reduced_motion='reduce'); url = Path(o.page).resolve().as_uri()
        g.on('pageerror', lambda e: bad.append(str(e)[:300])); g.on('console', lambda m: bad.append(m.text[:300]) if m.type == 'error' else None)
        g.goto(url); g.wait_for_function('document.body.dataset.ready'); keys = g.evaluate('__walk()'); keys = [k for k in keys if not o.only or k in o.only.split(',')]
        for k in keys:
            g.goto('about:blank'); g.goto(f'{url}#{k}~1'); g.wait_for_function('document.body.dataset.ready', timeout=60000); F = []; i = 0
            while True:
                name = g.text_content('#t1'); n = g.text_content('#t2'); last = g.evaluate("document.querySelectorAll('#side li>button').length") - 1
                for t in times:
                    g.evaluate('t=>new Promise(r=>{__seek(t);requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(r)))})', t); im = Image.open(io.BytesIO(g.screenshot())).convert('RGB')
                    box = (0, 120, W, int(H * .5)) if o.phone else (0, 160, 900, 680); c = im.crop(box).resize((80, 40)).convert('L').getextrema()
                    if c[1] - c[0] < 25: bad.append(f'{k} step {i + 1} at {t} looks blank')
                    F.append((f'{i + 1} {name}  @{t:g}', im))
                if g.evaluate('document.documentElement.scrollWidth>innerWidth'): bad.append(f'{k} step {i + 1}: the page is wider than the screen')
                if 'undefined' in g.text_content('#side') or 'NaN' in g.text_content('#side'): bad.append(f'{k} step {i + 1}: a value is missing in the text')
                if i >= last: break
                i += 1; g.evaluate('document.body.dataset.ready=""'); g.click(f'#side button[data-i="{i}"]'); g.wait_for_function('document.body.dataset.ready')
            cols = 6 if o.phone else 3; w = 1800 // cols; h = round(w * H / W); rows = math.ceil(len(F) / cols); S = Image.new('RGB', (cols * w, rows * (h + 24)), 'white'); d = ImageDraw.Draw(S)
            for q, (name, im) in enumerate(F): x, y = q % cols * w, q // cols * (h + 24); d.text((x + 4, y + 3), name[:int(w / 9)], font=font(14, True), fill='black'); S.paste(im.resize((w - 6, h - 4)), (x, y + 22))
            f = f"{o.out}/{k}{'-phone' if o.phone else ''}.png"; S.save(f); print(f'{f}: {len(F)} frames')
        b.close()
    for e in dict.fromkeys(bad): print('PROBLEM', e)
    sys.exit(bool(bad))


if __name__ == '__main__': main()
