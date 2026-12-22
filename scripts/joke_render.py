"""Happier HQ joke renderer.

Usage:
    python3 joke_render.py joke.json out.jpg    feed image, 1080x1350
    python3 joke_render.py joke.json out.mp4    Reel, 1080x1920: setup, then a fast punchline with a ding

joke.json: {"setup": "Them: How do you handle stress?", "punchline": "Me: Ctrl+Z.", "variant": 0}
variant (0 to 6) is the background: 0 soft gray, 1 sage, 2 warm cream, 3 cool blue-gray,
4 navy, 5 green, 6 gold.
Prints a JSON line with "fits": false when the joke is too long for the card.
"""
import html, json, os, sys
from render_tools import face, launch, stills_to_reel

HANDLE = "@happier_hq"
NAVY, GREEN = "#14445D", "#048F62"
W = 1080
FEED, REEL = (1350, 215), (1920, 440)  # (page height, card top); the Reel card sits clear of Instagram's buttons
MIN_PX = 56

# base, four soft glows, three-stop top-to-bottom gradient
BACKGROUNDS = [
    ("#dcdcdc", "#f4f4f4", "#c4c4c4", "#cfcfcf", "#f6f6f5", "#d6d6d6", "#e6e6e6", "#efefee"),  # 0 gray
    ("#dbe3dc", "#f2f6f1", "#bfd0c3", "#cbd9ce", "#f4f7f2", "#d3ddd5", "#e3eae3", "#edf2ec"),  # 1 sage
    ("#e6dfd2", "#f8f4ec", "#d6c9b0", "#ded3bf", "#faf6ef", "#e0d7c6", "#ece5d8", "#f3eee5"),  # 2 cream
    ("#d9dee5", "#f2f4f7", "#bdc6d2", "#c9d1dc", "#f4f6f9", "#d2d8e0", "#e2e6ec", "#eceff3"),  # 3 blue-gray
    # bold brand colors
    ("#16233D", "#22365c", "#101a2e", "#131f36", "#1f3155", "#16233D", "#182743", "#16233D"),  # 4 navy
    ("#1FA971", "#35c088", "#17935f", "#1a9c67", "#31bb83", "#1FA971", "#21ad74", "#1FA971"),  # 5 green
    ("#E3A93B", "#f0bd5a", "#d2972a", "#d99f32", "#eeb950", "#E3A93B", "#e5ad42", "#E3A93B"),  # 6 gold
]
DARK = {4, 5}  # white handle and logo on these


def logo(dark):
    s = LOGO_SVG
    return s.replace(NAVY, "#fff").replace(GREEN, "#fff") if dark else s


LOGO_SVG = f"""
<svg width="210" height="112" viewBox="0 0 210 112" xmlns="http://www.w3.org/2000/svg">
  <path d="M58 6 H40 V66 H58" fill="none" stroke="{NAVY}" stroke-width="12" stroke-linejoin="miter"/>
  <path d="M152 6 H170 V66 H152" fill="none" stroke="{NAVY}" stroke-width="12" stroke-linejoin="miter"/>
  <path d="M93 3 C92 17 93 30 94 42" fill="none" stroke="{GREEN}" stroke-width="3" stroke-linecap="round"/>
  <path d="M110 4 C111 18 112 30 114 43" fill="none" stroke="{GREEN}" stroke-width="3" stroke-linecap="round"/>
  <path d="M74 45 L80 40 C90 58 120 64 138 42 L144 48" fill="none" stroke="{GREEN}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="105" y="104" text-anchor="middle" font-family="JSlab" font-weight="700" font-size="34" fill="{GREEN}" letter-spacing="1">happier hq</text>
</svg>"""


def page_html(setup, punchline, px, variant=0, size=FEED, stage="all"):
    """stage: "setup" (punchline hidden) or "all"."""
    H, top = size
    v = int(variant) % len(BACKGROUNDS)
    bg, dark = BACKGROUNDS[v], v in DARK
    ink = "#fff" if dark else NAVY if v == 6 else "#7d7d7d"
    esc = lambda s: html.escape(s.strip())
    body = f'<p class="j">{esc(setup)}</p>'
    if punchline.strip():
        hide = "" if stage == "all" else " hide"
        body += f'<div class="gap"><p class="j{hide}">{esc(punchline)}</p></div>'
    # Follow and play line from the first frame; it replaced the end card nobody reached (Kristin, Dec 21, 2026)
    nudge = "" if size == FEED else ('<div class="nudge"><b>Follow for a daily accounting joke</b>'
                                     '<span>Free Excel game, link in bio</span></div>')
    return f"""<!DOCTYPE html><html><head><style>
{face("Osw", "Oswald.ttf", "200 700")}{face("JSlab", "JosefinSlab.ttf", "100 700")}{face("Inter", "Inter.ttf")}
html,body {{ margin:0; width:{W}px; height:{H}px; overflow:hidden; }}
body {{ position:relative; background:{bg[0]}; }}
.bg {{ position:absolute; inset:-80px; filter: blur(60px);
  background:
    radial-gradient(ellipse 520px 260px at 260px 120px, {bg[1]} 0%, transparent 70%),
    radial-gradient(ellipse 600px 300px at 900px 260px, {bg[2]} 0%, transparent 70%),
    radial-gradient(ellipse 560px 320px at 200px {H-450}px, {bg[3]} 0%, transparent 70%),
    radial-gradient(ellipse 600px 360px at 880px {H-100}px, {bg[4]} 0%, transparent 70%),
    linear-gradient(180deg, {bg[5]} 0%, {bg[6]} 55%, {bg[7]} 100%); }}
.card {{ position:absolute; left:90px; top:{top}px; width:900px; height:900px;
  background:#fff; border-radius:44px; box-shadow: 0 18px 40px rgba(0,0,0,.18), 0 2px 6px rgba(0,0,0,.08);
  box-sizing:border-box; padding:70px 78px; display:flex; flex-direction:column; justify-content:center; }}
.j {{ margin:0; font-family:Osw; font-weight:700; text-transform:uppercase; color:#111;
  font-size:{px}px; line-height:1.14; letter-spacing:0.5px; }}
.gap {{ margin-top:{int(px*0.95)}px; position:relative; }}
.hide {{ visibility:hidden; }}
.nudge {{ position:absolute; left:90px; width:900px; top:{top-176}px; text-align:center; font-family:Inter, sans-serif; }}
.nudge b {{ display:inline-block; background:#16233D; color:#fff; font-weight:700; font-size:42px; padding:16px 34px; border-radius:16px; }}
.nudge span {{ display:block; margin-top:14px; font-weight:600; font-size:34px; color:{"#fff" if dark else "#16233D"}; }}
.handle {{ position:absolute; top:{top+948}px; width:100%; text-align:center;
  font-family:Inter, sans-serif; font-weight:500; font-size:30px; color:{ink}; }}
.logo {{ position:absolute; {"right:38px; bottom:34px;" if size == FEED else f"left:435px; top:{top+1010}px;"} }}
</style></head><body>
<div class="bg"></div>
{nudge}
<div class="card" id="card"><div id="txt">{body}</div></div>
<div class="handle">{HANDLE}</div>
<div class="logo">{logo(dark) if v != 6 else LOGO_SVG.replace(GREEN, NAVY)}</div>
</body></html>"""


FITS = """() => { const c = document.getElementById('card'), t = document.getElementById('txt'), cs = getComputedStyle(c);
  const h = c.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  const w = c.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  return t.scrollHeight <= h && t.scrollWidth <= w; }"""


def render(joke, out, key=0):
    from playwright.sync_api import sync_playwright
    setup, punch, variant = joke["setup"], joke.get("punchline") or "", joke.get("variant", 0)
    reel = out.endswith(".mp4")
    size = REEL if reel else FEED
    stages = ["setup", "all"] if reel and punch.strip() else ["all"]
    base, shots = out.rsplit(".", 1)[0], []
    with sync_playwright() as p:
        b = launch(p)
        pg = b.new_page(viewport={"width": W, "height": size[0]})
        def show(px, stage):
            pg.set_content(page_html(setup, punch, px, variant, size, stage))
            pg.evaluate("document.fonts.ready")
        px = 104
        show(px, "all")
        while not (fits := pg.evaluate(FITS)) and px > MIN_PX:
            px -= 4
            show(px, "all")
        for s in stages:
            show(px, s)
            shots.append(f"{base}_{s}.png")
            pg.screenshot(path=shots[-1])
        b.close()
    if reel:
        # People leave at about 1.7 seconds, so the punchline lands fast (Kristin, Dec 21, 2026). The setup
        # stays on screen with it, and the whole joke stays up long enough to read at 0.35 seconds a word.
        n = lambda s: len(s.split())
        t1 = round(min(2.4, max(1.4, 0.4 + 0.2 * n(setup))), 1)
        t2 = round(max(3.6, 1.8 + 0.35 * (n(setup) + n(punch)) - t1), 1)
        if len(shots) == 2:
            stills_to_reel([(shots[0], t1), (shots[1], t2)], out, t1, key)
        else:
            stills_to_reel([(shots[0], t1 + t2)], out, 0.2, key)
    else:
        from PIL import Image
        Image.open(shots[0]).convert("RGB").save(out, quality=92)
    return {"out": out, "shots": shots, "font_px": px, "fits": bool(fits)}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1]) as f:
        print(json.dumps(render(json.load(f), sys.argv[2])))
