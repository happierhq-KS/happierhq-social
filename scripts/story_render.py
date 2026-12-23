"""Sheet Snacks Reels in the light blue Happier HQ look (Dec 10, 2026).

Two shapes, same renderer:
  plain  question with a "Comment A, B or C" countdown, the answer, then the end card
  scene  the question first, one short work moment, then the question with options and a countdown (Kristin, Dec 21, 2026)

Usage: python3 story_render.py post.json out.mp4      post = {"card": {...}, "scene": {...} or absent}

scene = {
  "time": "MON · 8:52 AM",                         gold chip
  "line": "The software renewal just hit your inbox.",  big opening line
  "beats": [ [block, ...], [block, ...] ],          only the LAST beat is shown, so put what people need there
  "ask": "optional shorter question text",           replaces the card prompt on screen
  "why": "optional explanation"                      replaces the card explanation on screen
}
blocks:
  {"msg": "Can you approve this before my 9:00?", "who": "Your boss", "at": "8:52 AM", "initials": "JP"}
  {"rows": [["Seat plan", "25 users"], ["Due this month", "$3,600"]], "title": "Invoice", "flag": 1, "total": true}
      (two columns; flag = row index shown in red; total = last row bold)
  {"table": [["Code", "Product"], ["1E5", "Wall sconce"]], "flag": 1}   (first row is the header)
  {"say": "It's on the statement. It's not in your books."}
"""
import html, json, os, sys, tempfile
from ss_render import _num, is_table, split_table
from render_tools import FONTS, GF, face, launch, stills_to_reel

FONTS.setdefault("Outfit.ttf", GF + "outfit/Outfit%5Bwght%5D.ttf")
NAVY, GREEN, GOLD = "#16233D", "#1FA971", "#E3A93B"
esc = lambda s: html.escape(str(s or ""))

FACE = """<svg viewBox="0 0 100 100" width="{s}" height="{s}"><rect width="100" height="100" rx="22" fill="#16233D"/>
<path d="M30 24 H20 V76 H30" fill="none" stroke="#fff" stroke-width="7" stroke-linejoin="miter"/>
<path d="M70 24 H80 V76 H70" fill="none" stroke="#fff" stroke-width="7" stroke-linejoin="miter"/>
<rect x="38" y="36" width="6" height="14" fill="#1FA971"/><rect x="56" y="36" width="6" height="14" fill="#1FA971"/>
<path d="M36 60 Q50 74 64 60" fill="none" stroke="#1FA971" stroke-width="6" stroke-linecap="round"/></svg>"""

HEADS = {"Fix the Formula": "What's wrong with this formula?", "Excel Detective": "Something's off. What's the cause?",
         "Formula Match": "Which function fits?", "True or False": "True or false?", "Spot the Pattern": "What comes next?"}
WRONG = "What's wrong?"
MONO = {"Fix the Formula", "Spot the Pattern", "Which Formula Wins?"}


def css():
    return face("Outfit", "Outfit.ttf") + face("Inter", "Inter.ttf") + face("SSMono", "CourierPrime.ttf", "400") + f"""
:root{{--s:1}}
*{{margin:0;padding:0;box-sizing:border-box;font-variant-ligatures:none}}
body{{width:1080px;height:1920px;overflow:hidden;background:linear-gradient(180deg,#EEF5FC 0%,#DCE9F7 100%);font-family:Inter;color:{NAVY};position:relative}}
.head{{position:absolute;top:230px;left:90px;right:90px;display:flex;align-items:center;gap:22px}}
.word{{font-family:Outfit;font-weight:700;font-size:46px;letter-spacing:-.5px}}
.word b{{font-weight:800;color:{GREEN}}}
.pill{{margin-left:auto;background:{GREEN};color:#fff;font-weight:600;font-size:30px;padding:12px 26px;border-radius:12px}}
.body{{position:absolute;top:390px;left:90px;right:90px;bottom:440px;display:flex;flex-direction:column;justify-content:center;gap:calc(38px*var(--s))}}
.foot{{position:absolute;bottom:400px;left:0;right:0;text-align:center;font-size:30px;font-weight:500;opacity:.6}}
.time{{align-self:flex-start;background:{GOLD};font-family:Outfit;font-weight:800;font-size:44px;padding:14px 30px;border-radius:12px;letter-spacing:1px}}
.h1{{font-family:Outfit;font-weight:800;font-size:calc(90px*var(--s));line-height:1.06;letter-spacing:-1.5px}}
.h2{{font-family:Outfit;font-weight:700;font-size:calc(66px*var(--s));line-height:1.12;letter-spacing:-1px}}
.say{{font-family:Outfit;font-weight:700;font-size:calc(56px*var(--s));line-height:1.15}}
.card{{background:#fff;border-radius:22px;padding:calc(36px*var(--s)) 44px;box-shadow:0 10px 30px rgba(22,35,61,.10)}}
.who{{font-weight:700;font-size:32px;margin-bottom:12px;display:flex;align-items:center;gap:14px}}
.dot{{width:52px;height:52px;border-radius:12px;background:{NAVY};color:#fff;font-family:Outfit;font-weight:700;font-size:24px;display:flex;align-items:center;justify-content:center}}
.msg{{font-size:calc(44px*var(--s));line-height:1.3}}
.row{{display:flex;justify-content:space-between;gap:20px;font-size:calc(38px*var(--s));padding:14px 0;border-bottom:2px solid #E6EDF5}}
.row:last-child{{border-bottom:none}}
.row.tot{{font-family:Outfit;font-weight:800;font-size:calc(50px*var(--s));padding-top:24px}}
.bad{{background:#FDE7E4!important;color:#B23A2A;font-weight:700}}
.row.bad{{margin:0 -20px;padding-left:20px;padding-right:20px;border-radius:10px}}
.grid{{display:grid;border:3px solid #CFDCEB;border-radius:14px;overflow:hidden;font-size:calc(40px*var(--s))}}
.grid div{{padding:16px 24px;border-bottom:2px solid #E6EDF5;background:#fff}}
.grid .th{{background:#E9F0F8;font-weight:700}}
.tbl{{width:100%;border-collapse:separate;border-spacing:0;border:3px solid #CFDCEB;border-radius:18px;overflow:hidden;background:#fff;font-size:calc(46px*var(--s))}}
.tbl td,.tbl th{{padding:calc(20px*var(--s)) 32px;text-align:right;border-bottom:2px solid #E6EDF5;font-weight:600}}
.tbl.wide{{font-size:calc(36px*var(--s))}} .tbl.wide td,.tbl.wide th{{padding-left:16px;padding-right:16px}}
.tbl th{{background:#E9F0F8;font-weight:700}}
.tbl td:first-child,.tbl th:first-child{{text-align:left}}
.tbl tr:last-child td{{border-bottom:none}}
.tbl tr.tot td{{font-weight:800;border-top:3px solid #CFDCEB}}
.lbl{{align-self:flex-start;background:rgba(31,169,113,.15);color:#127a51;font-weight:700;font-size:30px;letter-spacing:2px;padding:10px 22px;border-radius:10px}}
.code{{background:#fff;border:3px solid #CFDCEB;border-radius:18px;padding:calc(30px*var(--s)) 34px;font-size:calc(46px*var(--s));font-weight:600;line-height:1.35;word-break:break-word}}
.mono{{font-family:SSMono,monospace;font-weight:400}}
.opts{{display:flex;flex-direction:column;gap:calc(22px*var(--s))}}
.opt{{background:#fff;border:3px solid #CFDCEB;border-radius:18px;padding:calc(28px*var(--s)) 34px;font-size:calc(44px*var(--s));font-weight:600;line-height:1.2;display:flex;align-items:center;gap:28px}}
.opt .k{{flex:none;width:70px;height:70px;border-radius:14px;background:{NAVY};color:#fff;font-family:Outfit;font-weight:800;font-size:40px;display:flex;align-items:center;justify-content:center}}
.opt.dim{{opacity:.35}}
.opt.win{{background:{GREEN};border-color:{GREEN};color:#fff}}
.opt.win .k{{background:#fff;color:{GREEN}}}
.cta{{display:flex;align-items:center;justify-content:space-between;font-family:Outfit;font-weight:700;font-size:52px}}
.count{{width:120px;height:120px;border-radius:24px;background:{GOLD};font-family:Outfit;font-weight:800;font-size:76px;display:flex;align-items:center;justify-content:center}}
.why{{font-size:calc(42px*var(--s));line-height:1.35}}
.why b{{font-weight:700}}
.end{{align-items:center;text-align:center}}
"""


FIT = """(() => {let s=1;const r=document.documentElement,b=document.querySelector('.body');
const over=()=>b.scrollHeight>b.clientHeight+1;
while(over()&&s>0.55){s-=0.03;r.style.setProperty('--s',s);} return !over();})()"""


def page(inner, pill, end=False):
    head = "" if end else f'<div class="head">{FACE.format(s=84)}<div class="word">ha<b>pp</b>ier hq</div><div class="pill">{esc(pill)}</div></div>'
    foot = "" if end else '<div class="foot">Sheet Snacks by Happier HQ · play free at happierhq.com</div>'
    return f"<!doctype html><html><head><meta charset='utf-8'><style>{css()}</style></head><body>{head}<div class='body{' end' if end else ''}'>{inner}</div>{foot}</body></html>"


def block(b):
    if "msg" in b:
        who = esc(b.get("who", "")) + (" · " + esc(b["at"]) if b.get("at") else "")
        ini = esc(b.get("initials") or "".join(w[0] for w in str(b.get("who", "?")).split()[:2]).upper())
        return f'<div class="card"><div class="who"><div class="dot">{ini}</div>{who}</div><div class="msg">{esc(b["msg"])}</div></div>'
    if "rows" in b:
        rows, flag, out = b["rows"], b.get("flag"), ""
        for i, r in enumerate(rows):
            cls = "row" + (" tot" if b.get("total") and i == len(rows) - 1 else "") + (" bad" if i == flag else "")
            out += f'<div class="{cls}"><span>{esc(r[0])}</span><span>{esc(r[1] if len(r) > 1 else "")}</span></div>'
        title = f'<div class="who">{esc(b["title"])}</div>' if b.get("title") else ""
        return f'<div class="card">{title}{out}</div>'
    if "table" in b:
        t, flag = b["table"], b.get("flag")
        n = max(len(r) for r in t)
        cells = ""
        for i, r in enumerate(t):
            for c in list(r) + [""] * (n - len(r)):
                cls = "th" if i == 0 else ("bad" if i == flag else "")
                cells += f'<div class="{cls}">{esc(c)}</div>'
        return f'<div class="grid" style="grid-template-columns:repeat({n},1fr)">{cells}</div>'
    if "say" in b:
        return f'<div class="say">{esc(b["say"])}</div>'
    raise ValueError(f"unknown scene block {b}")


def table_question(prompt):
    """AI-output cards: the numbers go in a real table, not a run-on line (Kristin, Dec 23, 2026)."""
    intro, rows, q = split_table(prompt)
    n, out = max(len(r) for r in rows), ""
    for i, r in enumerate(rows):
        if len(r) == 1 and n > 1:
            out += f'<tr><td colspan="{n}">{esc(r[0])}</td></tr>'
            continue
        tag = "th" if i == 0 and not any(_num(c) for c in r) else "td"
        cls = ' class="tot"' if "total" in r[0].lower() and i == len(rows) - 1 else ""
        out += f"<tr{cls}>" + "".join(f"<{tag}>{esc(c)}</{tag}>" for c in r + [""] * (n - len(r))) + "</tr>"
    top = f'<div class="say">{esc(intro)}</div>' if intro else ""
    return top + f'<table class="tbl{" wide" if n > 3 else ""}">{out}</table><div class="h2">{esc(q or WRONG)}</div>'


def question(card, scene, n=None, reveal=False):
    gt = card.get("game_type", "")
    opts = [card.get(k) for k in ("option_a", "option_b", "option_c") if str(card.get(k) or "").strip()]
    ans = str(card.get("answer", "")).strip()
    win = next(i for i, o in enumerate(opts) if str(o).strip() == ans)
    lbl = f'<div class="lbl">{esc(gt.upper())}</div>'
    if is_table(card) and not scene.get("ask"):
        lbl = ""  # the game name is already in the top corner, and the table needs the room
    ask = scene.get("ask")
    if ask:
        q = f'<div class="h2">{esc(ask)}</div>'
    elif is_table(card):
        q = table_question(card["prompt"])
    elif gt in HEADS:
        q = f'<div class="h2">{HEADS[gt]}</div><div class="code{" mono" if gt in MONO else ""}">{esc(card.get("prompt"))}</div>'
    else:
        q = f'<div class="h2">{esc(card.get("prompt"))}</div>'
    mono = " mono" if gt == "Which Formula Wins?" else ""
    o = ""
    for i, t in enumerate(opts):
        st = "" if not reveal else (" win" if i == win else " dim")
        o += f'<div class="opt{st}{mono}"><div class="k">{"ABC"[i]}</div>{esc(t)}{" ✓" if reveal and i == win else ""}</div>'
    if reveal:
        why = scene.get("why") or card.get("explanation") or ""
        return lbl + f'<div class="opts">{o}</div><div class="card why"><b>{esc(ans)}{"" if ans[-1:] in ".?!" else "."}</b> {esc(why)}</div>'
    return lbl + q + f'<div class="opts">{o}</div><div class="cta"><span>Comment {" or ".join("ABC"[:len(opts)]) if len(opts) < 3 else "A, B or C"}</span><div class="count">{n}</div></div>'


END = (FACE.format(s=220) + '<div class="h1" style="font-size:80px">Play today\'s<br>Sheet Snack</div>'
       f'<div class="h2" style="font-size:48px;color:{GREEN}">Free · link in bio</div><div style="font-size:36px;opacity:.7">happierhq.com</div>')


WPS = 0.33  # seconds per word on screen; Kristin couldn't read the first version (Dec 10, 2026)


def words(*texts):
    return sum(len(str(t).split()) for t in texts if t)


def hold(n_words, base, lo, hi):
    return round(min(hi, max(lo, base + n_words * WPS)), 2)


def block_words(b):
    if "msg" in b:
        return words(b["msg"], b.get("who"))
    if "rows" in b:
        return words(b.get("title"), *[c for r in b["rows"] for c in r])
    if "table" in b:
        return words(*[c for r in b["table"] for c in r])
    return words(b.get("say"))


def frames(post):
    """[(html, seconds, is_reveal)]. Each screen stays up long enough to read."""
    card, scene = post["card"], post.get("scene") or {}
    pill, out = card.get("game_type", "Sheet Snacks"), []
    if scene:
        # Open on the question. It used to show up 15 to 23 seconds in, long after people had left.
        ask = scene.get("ask") or HEADS.get(card.get("game_type")) or card.get("prompt")
        out.append((page(f'<div class="h1">{esc(ask)}</div><div class="time">{esc(scene["time"])}</div><div class="say">{esc(scene["line"])}</div>', pill),
                    hold(words(ask, scene["line"]), 0.6, 2.5, 4.5), False))
        for bt in (scene.get("beats") or [])[-1:]:
            out.append((page("".join(block(b) for b in bt), pill), hold(sum(block_words(b) for b in bt), 1.0, 3, 6), False))
    opts = [card.get(k) for k in ("option_a", "option_b", "option_c")]
    q_words = words(scene.get("ask") or card.get("prompt"), *opts) + (0 if scene.get("ask") else 4)
    if scene.get("ask"):
        q_words = words(*opts)  # they've already read the question
    total = hold(q_words, 2.0, 5, 10)  # time to read the question and options, shown as a 5-step countdown
    for n in (5, 4, 3, 2, 1):
        out.append((page(question(card, scene, n), pill), round(total / 5, 2), False))
    why = scene.get("why") or card.get("explanation")
    out.append((page(question(card, scene, reveal=True), pill), hold(words(card.get("answer"), why), 2.5, 5, 9), True))
    out.append((page(END, pill, end=True), 2.5, False))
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
    first_q = len(fr) - 7
    keep = ([shots[0]] if post.get("scene") else []) + [shots[first_q], shots[-2]]
    return {"out": out, "shots": keep, "fits": bool(fits)}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(json.dumps(render(json.load(open(sys.argv[1])), sys.argv[2])))
