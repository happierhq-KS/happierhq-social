"""Frames Instagram Story images so nothing gets cropped.

Etsy listing photos are square-ish, and Instagram fills a 9:16 Story by zooming in,
which cuts off the design. This puts the whole photo on a 1080x1920 Happier HQ
frame instead, saves it to media/stories/<post id>.jpg and points the queue entry at it.

Runs in the publish workflow before anything posts. Only touches Instagram Stories
that haven't posted yet and still point at a web image. Keeps the original link in
"source_image". If a photo can't be downloaded, the entry is left as it was.

Usage: python3 scripts/frame_stories.py
       python3 scripts/frame_stories.py --test in.jpg out.jpg
"""
import io, json, os, sys, urllib.request
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
QUEUE = os.path.join(ROOT, "queue", "queue.json")
POSTED = os.path.join(ROOT, "queue", "posted.json")
OUTDIR = os.path.join(ROOT, "media", "stories")
FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/oswald/Oswald%5Bwght%5D.ttf"

W, H = 1080, 1920
BG = (247, 244, 239)
NAVY = (22, 35, 61)
GREEN = (31, 169, 113)
# Instagram covers about the top 250px and bottom 250px with its own buttons.
SAFE_TOP, SAFE_BOTTOM = 270, H - 270


def font(size):
    p = os.path.join(HERE, "Oswald.ttf")
    if not os.path.exists(p) or os.path.getsize(p) < 10000:
        urllib.request.urlretrieve(FONT_URL, p)
    f = ImageFont.truetype(p, size)
    try:
        f.set_variation_by_axes([700])
    except Exception:
        pass
    return f


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (happierhq-social story framer)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return Image.open(io.BytesIO(r.read())).convert("RGB")


def rounded(img, radius):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1], radius, fill=255)
    return mask


def centered(draw, y, text, f, fill):
    w = draw.textbbox((0, 0), text, font=f)[2]
    draw.text(((W - w) / 2, y), text, font=f, fill=fill)


def frame(photo):
    canvas = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(canvas)

    title_f = font(64)
    centered(draw, SAFE_TOP, "THE ERROR DEPARTMENT", title_f, NAVY)
    top = SAFE_TOP + 64 + 60

    pill_h = 104
    pill_top = SAFE_BOTTOM - pill_h
    bottom = pill_top - 60

    # Whole photo, never cropped: as wide as 960px allows, shorter if it's tall.
    max_w, max_h = 960, bottom - top
    scale = min(max_w / photo.width, max_h / photo.height)
    pw, ph = int(photo.width * scale), int(photo.height * scale)
    photo = photo.resize((pw, ph), Image.LANCZOS)
    x, y = (W - pw) // 2, top + (max_h - ph) // 2

    shadow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shadow).rounded_rectangle([x, y + 18, x + pw, y + ph + 18], 36, fill=70)
    canvas.paste((0, 0, 0), (0, 0), shadow.filter(ImageFilter.GaussianBlur(28)))
    canvas.paste(photo, (x, y), rounded(photo, 36))

    pill_f = font(46)
    label = "SHOP  ·  LINK IN BIO"
    lw = draw.textbbox((0, 0), label, font=pill_f)[2]
    pw2 = lw + 120
    px = (W - pw2) // 2
    draw.rounded_rectangle([px, pill_top, px + pw2, pill_top + pill_h], pill_h // 2, fill=GREEN)
    bbox = draw.textbbox((0, 0), label, font=pill_f)
    draw.text(((W - lw) / 2, pill_top + (pill_h - (bbox[3] + bbox[1])) / 2), label, font=pill_f, fill="white")
    return canvas


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--test":
        frame(Image.open(sys.argv[2]).convert("RGB")).save(sys.argv[3], quality=92)
        return print("FRAMED test")
    queue = json.load(open(QUEUE))
    posted = json.load(open(POSTED)) if os.path.exists(POSTED) else {}
    changed = 0
    for p in queue:
        if p.get("platform") != "instagram" or p.get("type") != "story":
            continue
        if posted.get(p["id"], {}).get("status") == "posted":
            continue
        src = (p.get("media") or [""])[0]
        if not src.startswith("http"):
            continue
        rel = f"media/stories/{p['id']}.jpg"
        try:
            os.makedirs(OUTDIR, exist_ok=True)
            frame(fetch(src)).save(os.path.join(ROOT, rel), quality=92)
        except Exception as e:
            print(f"FRAME ERROR  {p['id']}: {e}")
            continue
        p["source_image"] = src
        p["media"] = [rel]
        changed += 1
        print(f"FRAMED  {p['id']} -> {rel}")
    if changed:
        with open(QUEUE, "w") as f:
            f.write(json.dumps(queue, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
