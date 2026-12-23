"""Sheet Snacks social image renderer (Happier HQ).

Styled to match the Sheet Snacks daily challenge card on happierhq.com.

Usage:
  python3 ss_render.py feed   card.json  OUTDIR   -> <date>_challenge.png, <date>_answer.png        (1080x1350, IG feed / LinkedIn)
  python3 ss_render.py story  card.json  OUTDIR   -> <date>_story_quiz.png, <date>_story_answer.png (1080x1920, IG Story)
  python3 ss_render.py reel   card.json  OUTDIR   -> <date>_reel.mp4                                (1080x1920, ~9s, IG Reel)
  python3 ss_render.py recap  week.json  OUTDIR   -> recap_NN.png slides (1080x1350) + recap.pdf    (IG carousel / LinkedIn document)

card.json keys: game_type, prompt, option_a, option_b, option_c, answer, explanation, date (YYYY-MM-DD)
week.json keys: week_label (e.g. "Oct 27 to 31"), cards: [card, ...] (2 to 8 cards)
Prints a JSON summary with file paths and whether everything fit.
"""
import html, json, os, sys, shutil, tempfile
from render_tools import face, launch, stills_to_reel

PILLS = {
    "Fill the Vibe": ("#e7f3ea", "#2f6e45"),
    "Fix the Formula": ("#f9e6df", "#7b2e14"),
    "Spot the Pattern": ("#ebe9fb", "#3a2b8f"),
    "Tap the Missing Piece": ("#e5eef8", "#1f3f6e"),
    "Formula Match": ("#fdf1d8", "#7a5512"),
    "Which Formula Wins?": ("#e3f4f4", "#145e60"),
    "True or False": ("#fbe7ef", "#85224a"),
    "Excel Detective": ("#eceff3", "#2c3a4d"),
    "Term Bank": ("#f3e9fb", "#5d2b85"),
}


def mono_font_css():
    return face("SSMono", "CourierPrime.ttf", "400") + face("Inter", "Inter.ttf")


def esc(s):
    return html.escape(str(s or ""))


def blankify(s):
    s = str(s or "")
    if "[ ? ]" in s or "[?]" in s:
        return s.replace("[?]", "[ ? ]")
    if s.rstrip().endswith("?"):
        return s.rstrip()[:-1].rstrip() + " [ ? ]"
    return s


def card_body(card, reveal, show_options=True):
    gt = card.get("game_type", "")
    prompt = card.get("prompt", "")
    opts = [card.get(k, "") for k in ("option_a", "option_b", "option_c")]
    opts = [o for o in opts if str(o).strip()]
    ans = str(card.get("answer", "")).strip()
    heading, code, align, mono = "", "", "center", False
    if gt == "Fix the Formula":
        heading, code = "What's wrong with this formula?", prompt
    elif gt == "Spot the Pattern":
        code = blankify(prompt)
    elif gt == "Fill the Vibe":
        heading, align = prompt, "left"
    elif gt == "Which Formula Wins?":
        heading, align, mono = prompt, "left", True
    elif gt == "Excel Detective":
        heading, code = "Something's off. What's the cause?", prompt
    elif gt == "Formula Match":
        heading, code = "Which function fits?", prompt
    elif gt == "True or False":
        heading, code = "True or false?", prompt
    else:
        heading = prompt
    bg, fg = PILLS.get(gt, ("#e7f3ea", "#2f6e45"))
    b = '<div class="pill" style="background:%s;color:%s">%s</div>' % (bg, fg, esc(gt.upper()))
    if gt == "Looks Fine?" and (" | " in prompt or " / " in prompt):
        b += looks_fine_table(prompt)
        heading = ""
    if heading:
        b += '<div class="h">%s</div>' % esc(heading)
    if code:
        cls = "code" if gt in ("Fix the Formula", "Spot the Pattern") else "code sans"
        b += '<div class="%s">%s</div>' % (cls, esc(code))
    if gt == "Term Bank":
        word = ans.upper()
        tiles = "".join('<span class="tile%s">%s</span>' % (" on" if reveal else "", esc(c) if reveal else "") for c in word)
        b += '<div class="tiles">%s</div><div class="hint">%d letters</div>' % (tiles, len(word))
    elif show_options:
        for o in opts:
            st = (" right" if str(o).strip() == ans else " dim") if reveal else ""
            b += '<div class="opt%s%s" style="text-align:%s">%s</div>' % (st, " mono" if mono else "", align, esc(o))
    return b


def _num(c):
    import re
    return bool(re.fullmatch(r"[$+\-]*[\d,.]+%?", c.replace(" ", "")))


def split_table(prompt):
    """"Intro: A | B / C | D. What's wrong?" -> (intro, rows, question). Used by the carousels, Stories and Reels."""
    import re
    p = prompt.strip()
    q = ""
    for tail in ("What's wrong?", "What is wrong?"):
        if p.endswith(tail):
            q, p = tail, p[: -len(tail)].rstrip().rstrip(".")
    intro, body = (p.split(": ", 1) + [""])[:2] if ": " in p else ("", p)
    if m := re.search(r"(?<=\d) (\([a-z ]+\))$", body):  # a note about the whole table, like "(ages)", goes with the intro
        body, intro = body[: m.start()], (intro + " " + m.group(1)).strip()
    return intro, [[c.strip() for c in r.split(" | ")] for r in body.split(" / ")], q


def is_table(card):
    p = card.get("prompt") or ""
    return card.get("game_type") == "Looks Fine?" and " | " in p and " / " in p


def looks_fine_table(prompt):
    intro, rows, q = split_table(prompt)
    n = max(len(r) for r in rows)
    trs = ""
    for i, r in enumerate(rows):
        if len(r) < n and len(r) == 1:
            trs += '<tr><td class="cap" colspan="%d">%s</td></tr>' % (n, esc(r[0]))
            continue
        r = r + [""] * (n - len(r))
        first = all(len(x) == 1 for x in rows[:i])
        tag = "th" if first and not any(_num(c) for c in r) else "td"
        cls = ' class="tot"' if r[0].lower().startswith("total") else ""
        trs += "<tr%s>%s</tr>" % (cls, "".join("<%s>%s</%s>" % (tag, esc(c), tag) for c in r))
    out = ""
    if intro:
        out += '<div class="h" style="font-size:calc(21px*var(--s))">%s</div>' % esc(intro)
    out += '<table class="lf">%s</table>' % trs
    if q:
        out += '<div class="h" style="margin-top:calc(4px*var(--s))">%s</div>' % esc(q)
    return out


def feedback(card):
    ans = str(card.get("answer", "")).strip()
    expl = (card.get("explanation") or "").strip()
    out = '<div class="fb">&#10003; Answer: %s</div>' % esc(ans)
    if expl:
        out += '<div class="ex">%s</div>' % esc(expl)
    return out


CSS = """
%(mono)s
:root{--s:1}
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:540px;height:%(H)dpx;background:#273140;font-family:'Inter',system-ui,sans-serif;overflow:hidden}
*{font-feature-settings:'calt' 0,'liga' 0,'dlig' 0;font-variant-ligatures:none}
.wrap{position:absolute;inset:0;padding:%(PT)dpx 30px %(PB)dpx;display:flex;flex-direction:column}
.brand{font-size:25px;font-weight:600;letter-spacing:-.3px;color:#e4e7ef;margin-bottom:22px}
.brand span{color:#c3c7dd}
.panel{background:#fff;border-radius:26px;padding:22px 24px 24px;flex:1;display:flex;flex-direction:column;min-height:0}
.row{display:flex;justify-content:space-between;align-items:center;margin-bottom:16px}
.daily{background:#5b9a6e;color:#fff;font-weight:700;font-size:15px;padding:8px 16px;border-radius:999px;border:2px solid #4f8a62}
.tr{font-weight:600;font-size:14px;color:#6b7385;border:2px solid #e6e8ee;border-radius:999px;padding:7px 14px}
.card{border:2px solid #e6e8ee;border-radius:22px;padding:calc(20px*var(--s)) 22px calc(22px*var(--s));flex:1;display:flex;flex-direction:column;justify-content:center;min-height:0}
.card.fixed{flex:0 0 auto}
.pill{align-self:center;font-weight:800;font-size:calc(13.5px*var(--s));letter-spacing:1.6px;padding:7px 18px;border-radius:999px;margin-bottom:calc(16px*var(--s))}
.h{font-weight:700;color:#475163;font-size:calc(25px*var(--s));line-height:1.28;text-align:center;letter-spacing:-.3px;margin-bottom:calc(16px*var(--s))}
.code{background:#f5f6f8;border-radius:14px;padding:calc(18px*var(--s)) 20px;font-family:'SSMono','Courier New',monospace;color:#3f4757;font-size:calc(19px*var(--s));line-height:1.6;margin-bottom:calc(14px*var(--s));word-break:break-word;letter-spacing:.5px}
.code.sans{font-family:'Inter',sans-serif;font-weight:600;letter-spacing:0;text-align:center;line-height:1.4}
.opt{border:2px solid #e3e6ee;border-radius:13px;padding:calc(13px*var(--s)) 20px;font-weight:600;color:#475163;font-size:calc(18px*var(--s));line-height:1.3;margin-top:calc(10px*var(--s));background:#fff}
.opt.mono{font-family:'SSMono','Courier New',monospace;font-weight:400;letter-spacing:.3px}
.opt.right{background:#eaf4ee;border-color:#5b9a6e;color:#2f6e45}
.opt.dim{opacity:.45}
.tiles{display:flex;flex-wrap:wrap;justify-content:center;gap:7px;margin-top:6px}
.tile{width:40px;height:48px;border:2px solid #e3e6ee;border-radius:10px;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:22px;color:#2f6e45}
.tile.on{background:#eaf4ee;border-color:#5b9a6e}
.hint{text-align:center;color:#8a91a2;font-weight:600;font-size:14px;margin-top:10px}
.lf{width:100%%;border-collapse:collapse;background:#f5f6f8;border-radius:14px;overflow:hidden;margin-bottom:calc(14px*var(--s));font-size:calc(18px*var(--s));color:#3f4757}
.lf th,.lf td{padding:calc(9px*var(--s)) 14px;text-align:right;border-bottom:1.5px solid #e3e6ee;font-weight:600}
.lf th{color:#6b7385;font-weight:700;font-size:calc(15px*var(--s));letter-spacing:.3px}
.lf th:first-child,.lf td:first-child{text-align:left}
.lf tr:last-child td{border-bottom:none}
.lf tr.tot td{font-weight:800;border-top:2px solid #c9ced9}
.lf td.cap{text-align:left;color:#475163;font-weight:700}
.fb{text-align:center;color:#2f6e45;font-weight:800;font-size:calc(21px*var(--s));margin-top:calc(16px*var(--s))}
.ex{text-align:center;color:#6b7385;font-weight:500;font-size:calc(16px*var(--s));line-height:1.45;margin-top:calc(8px*var(--s));padding:0 6px}
.sticker{flex:1;border:2px dashed #d5d9e2;border-radius:22px;margin-top:16px;display:flex;align-items:center;justify-content:center;color:#9aa1b1;font-weight:700;font-size:18px;text-align:center;padding:20px}
.big{flex:1;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center}
.big .k{font-weight:800;letter-spacing:1.6px;font-size:14px;color:#2f6e45;background:#e7f3ea;padding:7px 18px;border-radius:999px;margin-bottom:22px}
.big .t{font-weight:800;color:#3c4556;font-size:40px;line-height:1.15;letter-spacing:-.6px}
.big .d{font-weight:600;color:#6b7385;font-size:18px;line-height:1.45;margin-top:16px;max-width:400px}
.alist{flex:1;display:flex;flex-direction:column;justify-content:center;gap:10px}
.arow{border:2px solid #e3e6ee;border-radius:13px;padding:11px 16px;display:flex;gap:12px;align-items:baseline}
.arow b{color:#5b9a6e;font-size:16px;min-width:26px}
.arow span{color:#475163;font-weight:600;font-size:calc(16px*var(--s));line-height:1.3}
.arow i{font-style:normal;color:#8a91a2;font-weight:600;font-size:13px;display:block}
.foot{text-align:center;color:#c3c7dd;font-weight:600;font-size:14px;margin-top:16px}
.foot u{color:#d6b24e;text-decoration-thickness:1.5px}
"""

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>%(css)s</style></head><body><div class="wrap">
<div class="brand">[happier] hq <span>/ Sheet Snacks</span></div>
<div class="panel">
<div class="row"><div class="daily">%(left)s</div><div class="tr">%(right)s</div></div>
%(inner)s
</div>
<div class="foot">%(foot)s</div>
</div>
<script>
(function(){var s=1;var r=document.documentElement;
function over(){var w=document.querySelector('.wrap');var p=document.querySelector('.panel');
var c=document.querySelector('.card');var co=c?(c.scrollHeight>c.clientHeight+1||c.firstElementChild.getBoundingClientRect().top<c.getBoundingClientRect().top+14):false;
return w.scrollHeight>w.clientHeight+1||p.scrollHeight>p.clientHeight+1||co;}
while(over()&&s>0.5){s-=0.03;r.style.setProperty('--s',s);}
document.body.dataset.fit=over()?'no':'yes';})();
</script></body></html>"""

FOOT = 'Sheet Snacks by <u>Happier HQ</u> &middot; play free at happierhq.com'


def page(H, inner, left="Daily challenge", right="Today's snack", story=False, foot=FOOT):
    # Stories keep the top 250px and bottom 340px (of 1920) clear of the app's buttons
    PT, PB = (130, 150) if story else (34, 22)
    css = CSS % {"mono": mono_font_css(), "H": H, "PT": PT, "PB": PB}
    return PAGE % {"css": css, "left": esc(left), "right": esc(right), "inner": inner, "foot": foot}


def feed_pages(card):
    ch = page(675, '<div class="card">%s</div>' % card_body(card, False))
    an = page(675, '<div class="card">%s</div>%s' % (card_body(card, True), feedback(card)), right="Answer")
    return [("challenge", ch), ("answer", an)]


def story_pages(card):
    q = page(960, '<div class="card fixed">%s</div><div class="sticker">Quiz sticker goes here</div>'
             % card_body(card, False, show_options=False), right="Take a guess", story=True)
    a = page(960, '<div class="card">%s</div>%s' % (card_body(card, True), feedback(card)),
             right="The answer", story=True)
    return [("story_quiz", q), ("story_answer", a)]


def weekend_story_page(card, answer=False):
    """Weekend Sheet Snacks Story: the question in the morning, the answer at night (Dec 15, 2026)."""
    if answer:
        return ("wk_answer", page(960, '<div class="card">%s</div>%s' % (card_body(card, True), feedback(card)),
                                   left="Today's snack", right="The answer", story=True))
    return ("wk_question", page(960, '<div class="card">%s</div><div style="margin-top:22px;background:#1FA971;color:#fff;border-radius:22px;padding:22px;text-align:center;font-weight:700;font-size:22px;line-height:1.35">Answer drops at 6 PM.<br>Play more free at happierhq.com</div>'
                                % card_body(card, False), left="Weekend snack", right="Take a guess", story=True))


def reel_pages(card):
    q = page(960, '<div class="card">%s</div>' % card_body(card, False), right="You have 7 seconds", story=True)
    a = page(960, '<div class="card">%s</div>%s' % (card_body(card, True), feedback(card)), right="Answer", story=True)
    return [("reel_q", q), ("reel_a", a)]


def recap_pages(week):
    cards = week.get("cards", [])
    label = week.get("week_label", "This week")
    out = [("recap_01", page(675, '<div class="big"><div class="k">WEEKLY RECAP</div>'
                                  '<div class="t">%d spreadsheet snacks you might have missed</div>'
                                  '<div class="d">%s. Swipe, guess each one, and check yourself on the last slide.</div></div>'
                         % (len(cards), esc(label)), left="Week in snacks", right="Swipe"))]
    for i, c in enumerate(cards, 1):
        out.append(("recap_%02d" % (i + 1), page(675, '<div class="card">%s</div>' % card_body(c, False),
                                                 left="Snack %d of %d" % (i, len(cards)), right=label)))
    rows = "".join('<div class="arow"><b>%d</b><div><span>%s</span><i>%s</i></div></div>'
                   % (i, esc(c.get("answer", "")), esc(c.get("game_type", ""))) for i, c in enumerate(cards, 1))
    out.append(("recap_%02d" % (len(cards) + 2), page(675, '<div class="alist">%s</div>' % rows,
                                                      left="Answer key", right="How'd you do?")))
    return out


def shoot(pages, outdir, prefix, H):
    from playwright.sync_api import sync_playwright
    res = []
    with sync_playwright() as p:
        b = launch(p)
        pg = b.new_page(viewport={"width": 540, "height": H}, device_scale_factor=2)
        for name, doc in pages:
            pg.set_content(doc, wait_until="load")
            pg.wait_for_timeout(250)
            fit = pg.evaluate("document.body.dataset.fit") == "yes"
            path = os.path.join(outdir, "%s%s.png" % (prefix, name))
            pg.screenshot(path=path)
            res.append({"path": path, "fits": fit})
        b.close()
    return res


def make_reel(q_png, a_png, out_mp4, key=0):
    # 7 seconds to read and think, then the answer with a ding.
    return stills_to_reel([(q_png, 7), (a_png, 4.5)], out_mp4, 7, key)


def main():
    mode, src, out = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out, exist_ok=True)
    data = json.load(open(src))
    result = {"mode": mode, "files": []}
    if mode == "feed":
        result["files"] = shoot(feed_pages(data), out, data.get("date", "today") + "_", 675)
    elif mode == "story":
        result["files"] = shoot(story_pages(data), out, data.get("date", "today") + "_", 960)
    elif mode == "reel":
        tmp = tempfile.mkdtemp()
        frames = shoot(reel_pages(data), tmp, "", 960)
        mp4 = os.path.join(out, data.get("date", "today") + "_reel.mp4")
        make_reel(frames[0]["path"], frames[1]["path"], mp4)
        result["files"] = [{"path": mp4, "fits": all(f["fits"] for f in frames)}]
        for f in frames:
            shutil.copy(f["path"], out)
    elif mode == "recap":
        files = shoot(recap_pages(data), out, "", 675)
        from PIL import Image
        imgs = [Image.open(f["path"]).convert("RGB") for f in files]
        pdf = os.path.join(out, "recap.pdf")
        imgs[0].save(pdf, save_all=True, append_images=imgs[1:], resolution=144)
        result["files"] = files + [{"path": pdf, "fits": all(f["fits"] for f in files)}]
    else:
        sys.exit("mode must be feed, story, reel or recap")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
