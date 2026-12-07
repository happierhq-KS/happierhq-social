"""Happier HQ joke post renderer.

Makes one Instagram feed image (1080x1350 JPEG) in the Happier HQ joke template:
soft gray background, white rounded card, bold all-caps text, @happierhq under the
card and the bracket-face logo bottom right.

Usage:
    python3 joke_render.py joke.json out.jpg

joke.json:
    {"setup": "Them: How do you handle stress?", "punchline": "Me: Ctrl+Z.", "variant": 0}
    (punchline can be "" for one-liners)
    variant (optional, 0 to 3) picks the background tint so the feed doesn't look
    like the same post over and over: 0 soft gray (original), 1 sage, 2 warm cream,
    3 cool blue-gray. Same layout, card, fonts and logo in every variant.

Needs: playwright with chromium (pip install playwright --break-system-packages;
python3 -m playwright install chromium) and Pillow. Fonts (Oswald, Josefin Slab) are
downloaded from the google/fonts GitHub repo on first run and cached next to this file.

Prints a JSON line: {"out": ..., "font_px": ..., "fits": true/false}.
fits is false when the text would only fit below 56px; shorten the joke if so.
"""
import asyncio, base64, html, json, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = {
    "Oswald.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/oswald/Oswald%5Bwght%5D.ttf",
    "JosefinSlab.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/josefinslab/JosefinSlab%5Bwght%5D.ttf",
}
NAVY, GREEN = "#14445D", "#048F62"
W, H = 1080, 1350
CARD = dict(left=90, top=215, width=900, height=900)
MIN_PX = 56

# base, four soft glows, three-stop top-to-bottom gradient
BACKGROUNDS = [
    ("#dcdcdc", "#f4f4f4", "#c4c4c4", "#cfcfcf", "#f6f6f5", "#d6d6d6", "#e6e6e6", "#efefee"),  # 0 gray
    ("#dbe3dc", "#f2f6f1", "#bfd0c3", "#cbd9ce", "#f4f7f2", "#d3ddd5", "#e3eae3", "#edf2ec"),  # 1 sage
    ("#e6dfd2", "#f8f4ec", "#d6c9b0", "#ded3bf", "#faf6ef", "#e0d7c6", "#ece5d8", "#f3eee5"),  # 2 cream
    ("#d9dee5", "#f2f4f7", "#bdc6d2", "#c9d1dc", "#f4f6f9", "#d2d8e0", "#e2e6ec", "#eceff3"),  # 3 blue-gray
]


def font_b64(name):
    p = os.path.join(HERE, name)
    if not os.path.exists(p) or os.path.getsize(p) < 10000:
        urllib.request.urlretrieve(FONTS[name], p)
    with open(p, "rb") as f:
        return base64.b64encode(f.read()).decode()


LOGO_SVG = f"""
<svg width="210" height="112" viewBox="0 0 210 112" xmlns="http://www.w3.org/2000/svg">
  <path d="M58 6 H40 V66 H58" fill="none" stroke="{NAVY}" stroke-width="12" stroke-linejoin="miter"/>
  <path d="M152 6 H170 V66 H152" fill="none" stroke="{NAVY}" stroke-width="12" stroke-linejoin="miter"/>
  <path d="M93 3 C92 17 93 30 94 42" fill="none" stroke="{GREEN}" stroke-width="3" stroke-linecap="round"/>
  <path d="M110 4 C111 18 112 30 114 43" fill="none" stroke="{GREEN}" stroke-width="3" stroke-linecap="round"/>
  <path d="M74 45 L80 40 C90 58 120 64 138 42 L144 48" fill="none" stroke="{GREEN}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="105" y="104" text-anchor="middle" font-family="JSlab" font-weight="700" font-size="34" fill="{GREEN}" letter-spacing="1">happier hq</text>
</svg>"""


def page_html(setup, punchline, px, variant=0):
    bg = BACKGROUNDS[int(variant) % len(BACKGROUNDS)]
    esc = lambda s: html.escape(s.strip())
    body = f'<p class="j">{esc(setup)}</p>'
    if punchline.strip():
        body += f'<p class="j gap">{esc(punchline)}</p>'
    c = CARD
    return f"""<!DOCTYPE html><html><head><style>
@font-face {{ font-family: Osw; src: url(data:font/ttf;base64,{font_b64('Oswald.ttf')}); font-weight: 200 700; }}
@font-face {{ font-family: JSlab; src: url(data:font/ttf;base64,{font_b64('JosefinSlab.ttf')}); font-weight: 100 700; }}
html,body {{ margin:0; width:{W}px; height:{H}px; overflow:hidden; }}
body {{ position:relative; background:{bg[0]}; }}
.bg {{ position:absolute; inset:-80px; filter: blur(60px);
  background:
    radial-gradient(ellipse 520px 260px at 260px 120px, {bg[1]} 0%, transparent 70%),
    radial-gradient(ellipse 600px 300px at 900px 260px, {bg[2]} 0%, transparent 70%),
    radial-gradient(ellipse 560px 320px at 200px 900px, {bg[3]} 0%, transparent 70%),
    radial-gradient(ellipse 600px 360px at 880px 1250px, {bg[4]} 0%, transparent 70%),
    linear-gradient(180deg, {bg[5]} 0%, {bg[6]} 55%, {bg[7]} 100%); }}
.card {{ position:absolute; left:{c['left']}px; top:{c['top']}px; width:{c['width']}px; height:{c['height']}px;
  background:#fff; border-radius:44px; box-shadow: 0 18px 40px rgba(0,0,0,.18), 0 2px 6px rgba(0,0,0,.08);
  box-sizing:border-box; padding:70px 78px; display:flex; flex-direction:column; justify-content:center; }}
.j {{ margin:0; font-family:Osw; font-weight:700; text-transform:uppercase; color:#111;
  font-size:{px}px; line-height:1.14; letter-spacing:0.5px; }}
.gap {{ margin-top:{int(px*0.95)}px; }}
.handle {{ position:absolute; top:{c['top']+c['height']+48}px; width:100%; text-align:center;
  font-family:Arial, sans-serif; font-size:30px; color:#979797; }}
.logo {{ position:absolute; right:38px; bottom:34px; }}
</style></head><body>
<div class="bg"></div>
<div class="card" id="card"><div id="txt">{body}</div></div>
<div class="handle">@happierhq</div>
<div class="logo">{LOGO_SVG}</div>
</body></html>"""


async def render(joke, out):
    from playwright.async_api import async_playwright
    setup, punch = joke.get("setup", ""), joke.get("punchline", "")
    variant = joke.get("variant", 0)
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": W, "height": H})
        px, fits = 104, True
        while True:
            await pg.set_content(page_html(setup, punch, px, variant))
            await pg.evaluate("document.fonts.ready")
            ok = await pg.evaluate("""() => { const c = document.getElementById('card');
                const t = document.getElementById('txt'); const cs = getComputedStyle(c);
                const inner = c.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
                const innerW = c.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
                return t.scrollHeight <= inner && t.scrollWidth <= innerW; }""")
            if ok:
                break
            if px <= MIN_PX:
                fits = False
                break
            px -= 4
        png = out.rsplit(".", 1)[0] + ".png"
        await pg.screenshot(path=png)
        await b.close()
    from PIL import Image
    Image.open(png).convert("RGB").save(out, quality=92)
    print(json.dumps({"out": out, "png": png, "font_px": px, "fits": fits, "variant": int(variant) % len(BACKGROUNDS)}))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1]) as f:
        asyncio.run(render(json.load(f), sys.argv[2]))
