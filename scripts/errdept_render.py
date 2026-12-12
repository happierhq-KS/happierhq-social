"""Error Department shop Reels in the light blue Happier HQ look (Dec 12, 2026).

Kristin wants Error Department merch as Reels (Reels reach new people, Stories don't), but only if they're
more interesting than a plain product photo. So each one is a tiny work moment first, then the product:

  1. time chip + opening line            "FRI · 4:58 PM" / "You're off by one cent."
  2. one beat (same blocks as story_render: msg, rows, table, say)
  3. "There's a mug for that." + the product photo  (ding here)
  4. end card: The Error Department by Happier HQ, shop link in bio

Usage: python3 errdept_render.py post.json out.mp4
post = {"product": {name, image, type}, "scene": {"time", "line", "beats": [[block, ...]], "reveal": "optional line"}}
The product image can be a web link (downloaded on GitHub) or a local file path.
"""
import base64, json, mimetypes, os, sys, tempfile, urllib.request
from render_tools import launch, stills_to_reel
from story_render import esc, page, block, block_words, words, hold, FIT, FACE

PILL = "The Error Department"
EXTRA_CSS = """
.prod{background:#fff;border-radius:28px;padding:30px;box-shadow:0 14px 40px rgba(22,35,61,.14);display:flex;justify-content:center}
.prod img{max-width:100%;max-height:calc(860px*var(--s));border-radius:16px;object-fit:contain}
.pname{font-family:Outfit;font-weight:700;font-size:calc(50px*var(--s));text-align:center}
"""
DEFAULT_REVEAL = {"mug": "There's a mug for that.", "hat": "There's a hat for that.", "sticker": "There are stickers for that.",
                  "blanket": "There's a blanket for that.", "ornament": "There's an ornament for that."}


def img_src(src):
    if src.startswith("http"):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
        data, mime = urllib.request.urlopen(req, timeout=30).read(), "image/jpeg"
    else:
        data, mime = open(src, "rb").read(), mimetypes.guess_type(src)[0] or "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def shop_page(inner, end=False):
    return page(inner, PILL, end).replace("</style>", EXTRA_CSS + "</style>").replace(
        "Sheet Snacks by Happier HQ · play free at happierhq.com", "The Error Department by Happier HQ")


END = (FACE.format(s=200) + '<div class="h1" style="font-size:78px">The Error<br>Department</div>'
       '<div class="h2" style="font-size:44px;opacity:.7">by Happier HQ</div>'
       '<div class="h2" style="font-size:52px;color:#1FA971">Shop · link in bio</div>'
       '<div style="font-size:34px;opacity:.7">Free shipping on everything</div>')


def frames(post):
    prod, sc = post["product"], post["scene"]
    out = [(shop_page(f'<div class="time">{esc(sc["time"])}</div><div class="h1">{esc(sc["line"])}</div>'),
            hold(words(sc["time"], sc["line"]), 1.8, 3.2, 5.5), False)]
    for bt in sc.get("beats") or []:
        out.append((shop_page("".join(block(b) for b in bt)), hold(sum(block_words(b) for b in bt), 1.8, 3.2, 7), False))
    rev = sc.get("reveal") or DEFAULT_REVEAL.get(prod.get("type"), "There's merch for that.")
    out.append((shop_page(f'<div class="h2" style="text-align:center">{esc(rev)}</div>'
                          f'<div class="prod"><img src="{img_src(prod["image"])}"></div>'
                          f'<div class="pname">{esc(prod["name"])}</div>'), 5.0, True))
    out.append((shop_page(END, end=True), 3.0, False))
    return out


def render(post, out, key=0):
    from playwright.sync_api import sync_playwright
    fr, tmp, shots, fits = frames(post), tempfile.mkdtemp(), [], True
    with sync_playwright() as p:
        b = launch(p)
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        for i, (doc, _, _) in enumerate(fr):
            pg.set_content(doc, wait_until="load")
            pg.evaluate("document.fonts.ready")
            fits = pg.evaluate(FIT) and fits
            shots.append(os.path.join(tmp, f"f{i:02d}.png"))
            pg.screenshot(path=shots[-1])
        b.close()
    reveal = sum(s for _, s, r in fr[: next(i for i, f in enumerate(fr) if f[2])])
    stills_to_reel([(shots[i], fr[i][1]) for i in range(len(fr))], out, reveal, key)
    return {"out": out, "shots": [shots[0], shots[-2]], "fits": bool(fits)}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(json.dumps(render(json.load(open(sys.argv[1])), sys.argv[2])))
