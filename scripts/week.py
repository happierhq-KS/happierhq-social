"""Happier HQ weekly social builder. One small file per week goes in, everything else is automatic.

  python3 scripts/week.py prep CARDS.json 2026-12-14              picks cards and products, starts the week file, prints a short brief
  python3 scripts/week.py check   queue/weeks/2026-12-14.json     checks captions and answers
  python3 scripts/week.py preview queue/weeks/2026-12-14.json OUT renders everything plus one contact sheet (OUT/preview.jpg)
  python3 scripts/week.py build                                   run by the publisher: renders new posts into media/ and queues them

CARDS.json is the raw Google Sheets read result for Cards!A1:W.

Week file: {"posts": [...], "stories": ["product key", ...]}
Each post: {"date", "kind", "caption"} plus
  joke      joke_id, setup, punchline                    Reel, 5:30 PM
  reel      card (short, easy; no date in the Card Bank) {card_id, game_type, prompt, option_a, option_b, option_c, answer, explanation}   Reel, 12:00 PM
            Tue, Thu and Sat reels also get a "scene" (a short work moment before the question; format in scripts/story_render.py)
  puzzle    card (short Spot the Pattern)                Reel, 7:30 AM Thu and 9:00 AM Sat; never gets a scene
  carousel  card                                         2 slides, 7:30 AM (9:00 AM weekends); not in the weekly plan since Jan 2, 2027
  recap     cards [card or "date of a post above", ...], week_label   7:30 AM
  shop      product (key in queue/products.json), scene {time, line, beats, reveal?}   Error Department Reel, 8:00 PM
            prep fills these from queue/shop_scenes.json (scene + caption per product), so they need no writing
Any post can also set "music" ("song-key@n" from media/music/tracks.json, or an old synth style); otherwise songs rotate.
"pull": true on a post takes it out of the queue. Changing a post in the file re-renders it if it hasn't gone out.
Stories go out 7:00 PM Monday onward, one per product key (queue/products.json).
"""
import datetime as dt, glob, hashlib, json, os, re, shutil, sys, tempfile
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
NY = ZoneInfo("America/New_York")
RENDER_VERSION = 6  # bump to re-render everything still waiting
SCENE_DAYS = (1, 3, 5)  # story Reels replace the plain snack Reel Tue, Thu, Sat (Kristin, Dec 10, 2026)
# 16 posts a week (Kristin, Dec 10, 2026): a snack Reel and a joke Reel every day, number-puzzle Reels Thu and Sat
# (Kristin, Jan 2, 2027: they replace the carousels, which only reached 1 to 3 people).
PUZZLE_DAYS = (3, 5)
PLAN = [("reel", 0), ("joke", 0), ("reel", 1), ("joke", 1), ("reel", 2), ("joke", 2), ("puzzle", 3), ("reel", 3), ("joke", 3),
        ("reel", 4), ("joke", 4), ("puzzle", 5), ("reel", 5), ("joke", 5), ("reel", 6), ("joke", 6),
        # Weekend Sheet Snacks Stories (Kristin, Dec 15, 2026): the day's snack at 10 AM, the answer at 6 PM, Sat and Sun.
        ("snackq", 5), ("snacka", 5), ("snackq", 6), ("snacka", 6)]
STORY_KINDS = {"snackq", "snacka"}
# Error Department shop Reels (Kristin, Dec 12, 2026: Reels reach new people, Stories don't). Mon, Wed and Fri, 8:00 PM.
SHOP_DAYS = (0, 2, 4)
REEL_WARN = 28  # warn when fewer than 4 weeks of Reel-ready cards are left
CARD_KEYS = ["card_id", "game_type", "prompt", "option_a", "option_b", "option_c", "answer", "explanation"]
p_ = lambda *a: os.path.join(ROOT, *a)


def load(path, default=None):
    if default is not None and not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_week(path):
    """Recap cards can be written as a date ("2026-12-15"), meaning that day's card from the same file."""
    week = load(path)
    by_date = {p["date"]: p["card"] for p in week["posts"] if p.get("card")}
    for p in week["posts"]:
        if p["kind"] == "recap":
            p["cards"] = [by_date[c] if isinstance(c, str) else c for c in p["cards"]]
    return week


def day(s):
    return dt.date.fromisoformat(s)


def when(date, kind):
    weekend = day(date).weekday() >= 5
    h, m = {"joke": (17, 30), "reel": (12, 0), "story": (19, 0), "shop": (20, 0), "snackq": (10, 0), "snacka": (18, 0)}.get(kind, (9, 0) if weekend else (7, 30))
    return dt.datetime.combine(day(date), dt.time(h, m), NY).isoformat()


def post_id(p):
    return p["date"] + {"joke": "-joke", "reel": "-reel", "shop": "-shop", "puzzle": "-puzzle", "snackq": "-snack-story-q",
                        "snacka": "-snack-story-a"}.get(p["kind"], "-ig")


# Recorded songs matched to the post (Kristin, Dec 15, 2026): playful for jokes, smooth for snack
# questions, retro funk for Error Department. Never the same song twice in a row, and the clip changes too.
MOODS = {
    "joke": ["alexguz-funk-food", "berrydeep-funky-jazzy-retro-upbeat", "hitslab-upbeat-happy-jazz", "damhall-five-fingers", "alexguz-jazz-upbeat"],
    "reel": ["studiokolomna-soul-music", "the_mountain-groove-soul", "poradovskyi-soul-soulful-music", "berrydeep-funk-jazz-groove", "alexguz-jazz-upbeat"],
    "shop": ["damhall-five-fingers", "alexguz-funk-food", "the_mountain-groove-soul", "berrydeep-funky-jazzy-retro-upbeat", "berrydeep-funk-jazz-groove"],
}
SLOTS = ["reel", "joke", "shop"]  # the order Reels go out each day: noon, 5:30 PM, 8:00 PM


def _base(o, kind):
    pool = MOODS[kind]
    return pool[(o * 2 + SLOTS.index(kind)) % len(pool)]


def music(p):
    if p["kind"] == "puzzle":  # goes out between last night's Reels and the noon one, so skip all their songs
        d = day(p["date"])
        near = [(d, "reel"), (d, "joke"), (d - dt.timedelta(days=1), "joke"), (d - dt.timedelta(days=1), "shop")]
        avoid = {music({"date": x.isoformat(), "kind": k}).split("@")[0] for x, k in near}
        pool = MOODS["reel"] + MOODS["joke"]
        return f"{next((m for m in pool if m not in avoid), pool[0])}@{d.toordinal() % 6}"
    kind = p["kind"] if p["kind"] in MOODS else "reel"
    o = day(p["date"]).toordinal()
    i = SLOTS.index(kind)
    avoid = {_base(o, k) for k in SLOTS[:i]} | {_base(o - 1, k) for k in SLOTS[i:]} | {_base(o - 1, kind)}
    pool = MOODS[kind]
    start = pool.index(_base(o, kind))
    pick = next((pool[(start + j) % len(pool)] for j in range(len(pool)) if pool[(start + j) % len(pool)] not in avoid), pool[start])
    return f"{pick}@{o % 6}"


def variant(date):
    return 3  # blue-gray for every joke Reel (Kristin, Dec 10, 2026)


# ---------- render ----------
def render(p, out):
    """Renders one post into folder `out`. Returns (media files in order, preview stills, fits)."""
    import joke_render, ss_render, render_tools
    from PIL import Image
    render_tools.STYLE = p.get("music") or music(p)
    pid, key = post_id(p), day(p["date"]).toordinal() % 5 - 2
    tmp = tempfile.mkdtemp()
    if p["kind"] == "joke":
        mp4 = os.path.join(out, pid + ".mp4")
        r = joke_render.render({**p, "variant": p.get("variant", variant(p["date"]))}, os.path.join(tmp, "j.mp4"), key)
        shutil.move(r["out"], mp4)
        return [mp4], [r["shots"][0], r["shots"][-1]], r["fits"]
    if p["kind"] == "shop":
        import errdept_render
        prod = {x["key"]: x for x in load(p_("queue", "products.json"))}[p["product"]]
        mp4 = os.path.join(out, pid + ".mp4")
        r = errdept_render.render({"product": prod, "scene": p["scene"]}, os.path.join(tmp, "s.mp4"), key)
        shutil.move(r["out"], mp4)
        return [mp4], r["shots"], r["fits"]
    if p["kind"] in ("reel", "puzzle"):
        import story_render  # light blue look with comment countdown (Dec 10, 2026)
        mp4 = os.path.join(out, pid + ".mp4")
        r = story_render.render({"card": p["card"], "scene": p.get("scene") or {}}, os.path.join(tmp, "r.mp4"), key)
        shutil.move(r["out"], mp4)
        return [mp4], r["shots"], r["fits"]
    if p["kind"] in STORY_KINDS:
        jpg = os.path.join(out, pid + ".jpg")
        pg = ss_render.weekend_story_page(p["card"], answer=p["kind"] == "snacka")
        fr = ss_render.shoot([pg], tmp, "", 960)
        Image.open(fr[0]["path"]).convert("RGB").save(jpg, quality=90)
        return [jpg], [fr[0]["path"]], fr[0]["fits"]
    pages = ss_render.recap_pages(p) if p["kind"] == "recap" else ss_render.feed_pages(p["card"])
    fr, files = ss_render.shoot(pages, tmp, "", 675), []
    for i, f in enumerate(fr, 1):
        files.append(os.path.join(out, f"{pid}_{i}.jpg"))
        Image.open(f["path"]).convert("RGB").save(files[-1], quality=90)
    return files, [f["path"] for f in fr], all(f["fits"] for f in fr)


# ---------- checks ----------
BANNED = r"—|–|dive in|unlock|elevate|level up|game.?changer|here's the thing|not only|tag a friend|https?://|www\."
MOOD = r"(mon|tues|wednes|thurs|fri|satur|sun)day\b|happy |hello|good morning|slow |halfway|midweek"


def check(week):
    errs, seen = [], set()
    for p in week["posts"]:
        if p.get("pull"):
            continue
        t, c = post_id(p), p.get("caption", "")
        if p["kind"] in STORY_KINDS:
            continue  # Stories have no caption
        if t in seen:
            errs.append(f"{t}: two posts with this id")
        seen.add(t)
        tags, first = re.findall(r"#\w+", c), c.split("\n")[0]
        if len(tags) != 5:
            errs.append(f"{t}: {len(tags)} hashtags, needs exactly 5")
        if m := re.search(BANNED, c, re.I):
            errs.append(f"{t}: caption has '{m.group(0)}'")
        if len(c) > 2200 or not c.strip():
            errs.append(f"{t}: caption empty or too long")
        if p["kind"] == "joke":
            if not (p.get("setup") and p.get("punchline")):
                errs.append(f"{t}: joke Reels need a setup and a punchline")
            if "link in bio" in c.lower():
                errs.append(f"{t}: jokes don't sell, drop 'link in bio'")
            continue
        if p["kind"] in ("reel", "puzzle") and re.search(r"\b(\d+|five|seven)[ -]seconds?\b", c, re.I):
            errs.append(f"{t}: don't promise a number of seconds in the caption")
        if p["kind"] == "shop":
            keys = {x["key"] for x in load(p_("queue", "products.json"))}
            sc = p.get("scene") or {}
            if p.get("product") not in keys:
                errs.append(f"{t}: unknown product '{p.get('product')}'")
            if not (sc.get("time") and sc.get("line") and sc.get("beats")):
                errs.append(f"{t}: shop Reel needs a scene with time, line and beats")
        if p["kind"] == "reel" and "scene" in p:
            sc = p["scene"] or {}
            if not (sc.get("time") and sc.get("line") and sc.get("beats")):
                errs.append(f"{t}: story Reel needs a scene with time, line and beats")
        if any(x.lower() in ("#sheetsnacks", "#happierhq") for x in tags):
            errs.append(f"{t}: brand hashtags waste a slot, use 5 niche ones")
        if re.match(MOOD, first, re.I):
            errs.append(f"{t}: line 1 opens with a day or mood, start with the search words")
        if len(first) > 70:
            errs.append(f"{t}: line 1 is {len(first)} characters, keep it under 70")
        if "link in bio" not in c.lower():
            errs.append(f"{t}: no 'link in bio' next step")
        for k in p.get("cards") or [p.get("card") or {}]:
            if k.get("answer") not in [k.get(o) for o in ("option_a", "option_b", "option_c")]:
                errs.append(f"{t}: answer doesn't match an option ({k.get('card_id')})")
    keys = {x["key"] for x in load(p_("queue", "products.json"))}
    errs += [f"stories: unknown product '{k}'" for k in week.get("stories", []) if k not in keys]
    return errs


def preview(path, out):
    from PIL import Image, ImageDraw, ImageFont
    import render_tools
    week, rows, bad = load_week(path), [], []
    os.makedirs(out, exist_ok=True)
    for p in sorted((x for x in week["posts"] if not x.get("pull")), key=lambda x: when(x["date"], x["kind"])):
        _, stills, fits = render(p, out)
        rows.append((p, stills))
        if not fits:
            bad.append(post_id(p))
    render_tools.font_b64("Inter.ttf")
    f = ImageFont.truetype(os.path.join(render_tools.CACHE, "Inter.ttf"), 22)
    tw, gap, cells = 300, 16, [(p, s, i, len(st)) for p, st in rows for i, s in enumerate(st, 1)]
    per, th = 5, 534
    sheet = Image.new("RGB", (per * (tw + gap) + gap, -(-len(cells) // per) * (th + 44) + gap), "white")
    d = ImageDraw.Draw(sheet)
    for n, (p, s, i, total) in enumerate(cells):
        x, y = gap + n % per * (tw + gap), gap + n // per * (th + 44)
        im = Image.open(s).convert("RGB")
        im.thumbnail((tw, th))
        d.text((x, y), f"{day(p['date']):%a} {p['kind']} {i}/{total}", fill="#16233D", font=f)
        sheet.paste(im, (x, y + 30))
    sheet.save(os.path.join(out, "preview.jpg"), quality=85)
    print(json.dumps({"preview": os.path.join(out, "preview.jpg"), "doesnt_fit": bad, "problems": check(week)}, ensure_ascii=False))


# ---------- build (runs on GitHub) ----------
def entries(week, products, queue, start):
    for p in week["posts"]:
        e = {"id": post_id(p), "platform": "instagram",
             "type": {"joke": "reel", "reel": "reel", "puzzle": "reel", "shop": "reel", "snackq": "story", "snacka": "story"}.get(p["kind"], "carousel"),
             "publish_at": when(p["date"], p["kind"]), "caption": p.get("caption", "")}
        if p["kind"] == "joke":
            e["joke_id"] = p.get("joke_id", "")
        elif p["kind"] == "shop":
            e["product"] = p["product"]
        else:
            e["card_id"] = "RECAP" if p["kind"] == "recap" else p["card"].get("card_id", "")
        yield e, p
    for i, k in enumerate(week.get("stories", [])):
        x, d = products[k], (start + dt.timedelta(days=i)).isoformat()
        yield {"id": d + "-errdept-story", "product": x["name"], "listing_url": x["listing_url"], "platform": "instagram",
               "type": "story", "publish_at": when(d, "story"), "media": [x["image"]]}, None


def build():
    qpath = p_("queue", "queue.json")
    queue, posted = load(qpath, []), load(p_("queue", "posted.json"), {})
    products = {x["key"]: x for x in load(p_("queue", "products.json"))}
    now = dt.datetime.now(NY)
    before = json.dumps(queue)
    for path in sorted(glob.glob(p_("queue", "weeks", "*.json"))):
        start = day(os.path.basename(path)[:10])
        if start + dt.timedelta(days=8) < now.date():
            continue
        try:
            week = load_week(path)
            todo = list(entries(week, products, queue, start))
        except Exception as e:
            print(f"WEEK ERROR  {os.path.basename(path)}: {e!r}")
            continue
        for e, p in todo:
            by_id = {q["id"]: i for i, q in enumerate(queue)}
            old = queue[by_id[e["id"]]] if e["id"] in by_id else None
            if posted.get(e["id"], {}).get("status") in ("posted", "failed", "skipped_late"):
                continue
            if p and p.get("pull"):
                if old:
                    queue.remove(old)
                    print(f"PULLED  {e['id']}")
                continue
            if dt.datetime.fromisoformat(e["publish_at"]) + dt.timedelta(hours=12) < now:
                continue
            if p is None:
                if not old or old.get("product") != e["product"]:
                    queue = [q for q in queue if q["id"] != e["id"]] + [e]
                    print(f"QUEUED  {e['id']}")
                continue
            look = hashlib.sha1(json.dumps([RENDER_VERSION, {k: v for k, v in p.items() if k != "caption"}], sort_keys=True).encode()).hexdigest()[:10]
            if old and old.get("look") == look and all(os.path.exists(p_(m)) for m in old["media"]):
                media = old["media"]
            else:
                try:
                    folder = p_("media", {"reel": "reels", "story": "stories"}.get(e["type"], "feed"))
                    os.makedirs(folder, exist_ok=True)
                    files, _, fits = render(p, folder)
                    media = [os.path.relpath(x, ROOT) for x in files]
                    print(f"RENDERED  {e['id']}" + ("" if fits else "  (text is tight)"))
                except Exception as err:
                    print(f"RENDER ERROR  {e['id']}: {err!r}")
                    continue  # tries again next run; whatever was queued before stays
            e.update(media=media, look=look)
            if old:
                queue[by_id[e["id"]]] = e
            else:
                queue.append(e)
    # Error Department is Reels only (Kristin, Dec 15, 2026): drop product Stories that haven't gone out.
    queue = [q for q in queue if not (q["id"].endswith("-errdept-story") and q["publish_at"][:10] >= "2026-12-16"
                                      and posted.get(q["id"], {}).get("status") != "posted")]
    cut = now - dt.timedelta(days=30)
    queue = [q for q in queue if q["id"].startswith("audit-room") or dt.datetime.fromisoformat(q["publish_at"]) > cut]
    if json.dumps(queue) != before:
        with open(qpath, "w", encoding="utf-8") as f:
            f.write(json.dumps(queue, indent=2, ensure_ascii=False) + "\n")


def needs_build():
    """Quick check with no extra installs, so most publisher runs skip the setup."""
    now = dt.datetime.now(NY)
    for path in glob.glob(p_("queue", "weeks", "*.json")):
        if day(os.path.basename(path)[:10]) + dt.timedelta(days=8) < now.date():
            continue
        sig = hashlib.sha1(open(path, "rb").read() + str(RENDER_VERSION).encode()).hexdigest()
        mark = load(p_("queue", "built.json"), {})
        if mark.get(os.path.basename(path)) != sig:
            return True
    return False


def mark_built():
    """Remember finished week files. A file with a post still missing isn't marked, so it retries."""
    queue, posted = {q["id"] for q in load(p_("queue", "queue.json"), [])}, load(p_("queue", "posted.json"), {})
    now, mark = dt.datetime.now(NY), {}
    for path in glob.glob(p_("queue", "weeks", "*.json")):
        try:
            week = load(path)
            late = lambda p: dt.datetime.fromisoformat(when(p["date"], p["kind"])) + dt.timedelta(hours=12) < now
            if all(p.get("pull") or post_id(p) in queue or post_id(p) in posted or late(p) for p in week["posts"]):
                mark[os.path.basename(path)] = hashlib.sha1(open(path, "rb").read() + str(RENDER_VERSION).encode()).hexdigest()
        except Exception as e:
            print(f"WEEK ERROR  {os.path.basename(path)}: {e!r}")
    with open(p_("queue", "built.json"), "w") as f:
        json.dump(mark, f, indent=2)


# ---------- prep ----------
def rows(path):
    v = load(path)["values"]
    return [{**dict(zip(v[0], r + [""] * (len(v[0]) - len(r)))), "_row": i} for i, r in enumerate(v[1:], 2)]


def results(monday):
    ins = load(p_("queue", "posted.json"), {}).get("_insights") or {}
    posts = [x for x in ins.get("posts", []) if "-story" not in x["id"]]
    if not posts:
        return {"note": "No fresh results"}
    kind = lambda x: "joke" if "-joke" in x["id"] else x["type"]
    g = lambda x, k: (x.get("instagram") or {}).get(k) or 0
    fmt = {}
    for x in posts:
        fmt.setdefault(kind(x), []).append(x)
    lo = (monday - dt.timedelta(days=7)).isoformat()
    last = [x for x in posts if lo <= x["id"][:10] < monday.isoformat()]
    best = max(last, key=lambda x: (g(x, "views"), g(x, "shares")), default=None)
    views = sum(g(x, "views") for x in last)
    return {"pulled": ins.get("generated_at"), "followers": ins.get("instagram_followers"),
            "avg_reach_by_format": {k: [round(sum(g(x, "reach") for x in v) / len(v), 1), f"{len(v)} posts"] for k, v in fmt.items()},
            "best": best and [best["id"], best.get("hook", ""), g(best, "views"), g(best, "shares")],
            "weekly_row": [lo, ins.get("instagram_followers"), len(last), views, round(views / max(1, len(last)), 1),
                           sum(g(x, "saves") + g(x, "shares") for x in last), best["id"] if best else ""],
            "results_rows": [[x["id"], x["id"][:10], x.get("card_id") or "", "", kind(x), x.get("hook", "")] +
                             [g(x, k) for k in ("views", "reach", "likes", "comments", "saves", "shares")] +
                             [g(x, "avg_watch_seconds") or "", dt.date.today().isoformat()] for x in last]}


def prep(cards_file, monday):
    monday = day(monday)
    queue, posted = load(p_("queue", "queue.json"), []), load(p_("queue", "posted.json"), {})
    iso = lambda i: (monday + dt.timedelta(days=i)).isoformat()
    cards = rows(cards_file)
    taken = {c["posted_on"].lstrip("'"): c for c in cards if c["posted_on"]}
    pool = [c for c in cards if c["status"] == "live" and not c["social_status"] and c["game_type"] not in ("Term Bank", "Fill the Vibe")
            and c["explanation"] and c["answer"] and c["answer"] in (c["option_a"], c["option_b"], c["option_c"])]
    rank = lambda c: hashlib.sha1((monday.isoformat() + c["card_id"]).encode()).hexdigest()
    pool.sort(key=rank)
    short = lambda c: len(c["prompt"]) <= 95 and max(len(c[o]) for o in ("option_a", "option_b", "option_c")) <= 34
    # Daily cards: one per date, shown on the website as that day's challenge. Website only; Thu and Sat are hard.
    want = {0: ("12", None), 1: ("12", "Reviewer"), 2: ("12", None), 3: ("3", None), 4: ("12", None), 5: ("3", "Reviewer"), 6: ("1", None)}
    picks, spare, last = {}, {}, ""
    for i in range(7):
        if iso(i) in taken:
            picks[i] = taken[iso(i)]
        else:
            lv, deck = want[i]
            types = {c["game_type"] for c in picks.values()}
            ok = [c for c in pool if c["difficulty"] in lv and c["game_type"] != last and (not deck or c["deck"] == deck)
                  and c not in picks.values()]
            ok.sort(key=lambda c: c["game_type"] in types)
            picks[i] = ok[0]
            spare[i] = ok[1]
        last = picks[i]["game_type"]
    # Reel cards: a separate short, easy card every day (no date, so they never replace the website's daily card).
    reels, rspare, last = {}, {}, ""
    used = list(picks.values())
    reel_pool = [c for c in pool if c["difficulty"] in "12" and short(c) and c not in used]
    for i in range(7):
        types = {c["game_type"] for c in reels.values()}
        deck = "Reviewer" if i in (2, 5) else None
        ok = [c for c in reel_pool if c["game_type"] != last and c not in reels.values() and (not deck or c["deck"] == deck)]
        ok = ok or [c for c in reel_pool if c["game_type"] != last and c not in reels.values()]
        if i in PUZZLE_DAYS:  # the morning Reel is already a number puzzle
            ok = [c for c in ok if c["game_type"] != "Spot the Pattern"] or ok
        ok.sort(key=lambda c: c["game_type"] in types)
        reels[i], rspare[i] = ok[0], ok[1]
        last = reels[i]["game_type"]
    reel_left = len(reel_pool) - 7
    # Number-puzzle Reels: short Spot the Pattern cards, easiest first, no date in the Card Bank.
    taken_ids = {c["card_id"] for c in [*picks.values(), *reels.values(), *rspare.values()]}
    puz = [c for c in pool if c["game_type"] == "Spot the Pattern" and short(c) and c["card_id"] not in taken_ids
           and len(re.findall(r"\d+", c["prompt"])) >= 4 and len(c["prompt"]) <= 45]
    puz.sort(key=lambda c: c["difficulty"] not in "12")
    puzzles = {i: puz[n] for n, i in enumerate(PUZZLE_DAYS)}
    pspare = {i: puz[n + len(PUZZLE_DAYS)] for n, i in enumerate(PUZZLE_DAYS)}
    slim = lambda c: {k: c[k] for k in CARD_KEYS}
    recent = {q.get("product") for q in queue if q["type"] == "story" and q["publish_at"][:10] >= (monday - dt.timedelta(days=14)).isoformat()}
    md = monday.strftime("%m%d")
    season = "holiday" if "1101" <= md <= "1207" else "busy" if md > "1207" or md <= "0410" else "any"
    prods = [x for x in load(p_("queue", "products.json")) if x["season"] in (season, "any")]
    prods.sort(key=lambda x: (x["name"] in recent, x["season"] != season, hashlib.sha1((monday.isoformat() + x["key"]).encode()).hexdigest()))
    stories = []  # Error Department is Reels only now, no product Stories (Kristin, Dec 15, 2026)
    label = f"{monday:%b} {monday.day} to {monday + dt.timedelta(days=3):%b} {(monday + dt.timedelta(days=3)).day}"
    posts = []
    for kind, i in PLAN:
        x = {"date": iso(i), "kind": kind}
        if kind == "recap":
            x.update(week_label=label, cards=[slim(picks[0]), iso(1), iso(2), iso(3)])
        elif kind == "joke":
            x.update(joke_id="PICK", setup="", punchline="")
        elif kind in STORY_KINDS:
            x["card"] = slim(picks[i])
            posts.append(x)
            continue
        elif kind == "reel":
            x["card"] = slim(reels[i])
            if i in SCENE_DAYS:
                x["scene"] = {}
        elif kind == "puzzle":
            x["card"] = slim(puzzles[i])
        else:
            x["card"] = slim(picks[i])
        posts.append({**x, "caption": ""})
    # Shop Reels: products not in this week's Stories, least recently used as a shop Reel first (21 days), picked from the ready-made scenes.
    scenes = load(p_("queue", "shop_scenes.json"), {})
    recent_shop = {q.get("product") for q in queue if q["id"].endswith("-shop") and q["publish_at"][:10] >= (monday - dt.timedelta(days=21)).isoformat()}
    shop_pool = [x["key"] for x in prods if x["key"] in scenes and x["key"] not in stories]
    shop_pool.sort(key=lambda k: k in recent_shop)
    for n, i in enumerate(SHOP_DAYS):
        if n < len(shop_pool):
            k = shop_pool[n]
            posts.append({"date": iso(i), "kind": "shop", "product": k, "scene": scenes[k]["scene"], "caption": scenes[k]["caption"]})
    out = p_("queue", "weeks", monday.isoformat() + ".json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write('{"posts": [\n' + ",\n".join(json.dumps(x, ensure_ascii=False) for x in posts) + '\n],\n"stories": ' + json.dumps(stories) + "}\n")
    used = [q["caption"].split("\n\n")[0] for q in sorted(queue, key=lambda q: q["publish_at"]) if q.get("caption")][-15:]
    line = lambda c: " | ".join([c["card_id"], c["game_type"], "L" + c["difficulty"], c["prompt"], "/".join(filter(None, (c["option_a"], c["option_b"], c["option_c"]))), "ANS " + c["answer"], c["explanation"]])
    print("WEEK FILE", out)
    print("PLAN CHANGE (Kristin, Jan 2, 2027): no more carousels. Thu 7:30 AM and Sat 9:00 AM are now number-puzzle Reels (kind \"puzzle\", already in the week file). "
          "Anywhere the batch steps say carousel, use these instead: solve them too, swap in the spare if one is wrong or can't be solved in about 10 seconds, and give them no scene. "
          "Captions follow the snack Reel rules (comment A, B or C, a share line, no cookie emoji, never give the answer). Queue tab format = Puzzle Reel. "
          "Still 16 captions. In the reply say 16 Reels (7 snacks, 2 number puzzles, 7 jokes) and no carousels.")
    print("DAILY CARDS (website only)"); [print(f" {iso(i)} {line(picks[i])}") for i in range(7)]
    print("DAILY SPARES"); [print(f" {iso(i)} {line(c)}") for i, c in spare.items()]
    print("REEL CARDS"); [print(f" {iso(i)} {line(reels[i])}") for i in range(7)]
    print("REEL SPARES"); [print(f" {iso(i)} {line(c)}") for i, c in rspare.items()]
    print("PUZZLE REEL CARDS"); [print(f" {iso(i)} {line(c)}") for i, c in puzzles.items()]
    print("PUZZLE SPARES"); [print(f" {iso(i)} {line(c)}") for i, c in pspare.items()]
    cells = [[f"Cards!V{c['_row']}:W{c['_row']}", ["queued", "'" + iso(i)]] for i, c in picks.items() if iso(i) not in taken]
    cells += [[f"Cards!V{c['_row']}:W{c['_row']}", ["queued", ""]] for c in [*reels.values(), *puzzles.values()]]
    print("CARD CELLS", json.dumps(cells))
    print("REEL CARDS LEFT", reel_left, "(LOW: tell Kristin)" if reel_left < REEL_WARN else "")
    print("PUZZLE CARDS LEFT", len(puz) - 2, "(LOW: tell Kristin)" if len(puz) - 2 < 8 else "")
    n = 2 + (monday - dt.date(2026, 12, 14)).days // 7 * 30 % 150  # a different 30 jokes each week
    print(f"JOKES read Jokes!A{n}:D{n + 29} and pick 7 with a blank Status (if fewer than 7, read Jokes!A{n + 30 if n < 122 else 2}:D{n + 59 if n < 122 else 31} too)")
    print("STORIES", stories)
    print("SHOP REELS (Error Department, pre-filled from queue/shop_scenes.json; leave as is unless Kristin changes them)", [(p["date"], p["product"]) for p in posts if p["kind"] == "shop"])
    print("RECENT CAPTIONS (don't reuse)"); [print(" -", u.replace("\n", " / ")) for u in used]
    print("RESULTS", json.dumps(results(monday), ensure_ascii=False))
    print("PROBLEMS", json.dumps({k: v.get("last_error") for k, v in posted.items() if k[0] != "_" and v.get("status") in ("failed", "retrying") and k[:10] >= (monday - dt.timedelta(days=8)).isoformat()}))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["prep"] and len(a) == 3:
        prep(*a[1:])
    elif a[:1] == ["check"] and len(a) == 2:
        print("\n".join(check(load_week(a[1]))) or "All captions pass")
    elif a[:1] == ["preview"] and len(a) == 3:
        preview(*a[1:])
    elif a == ["needs-build"]:
        print("yes" if needs_build() else "no")
    elif a == ["build"]:
        build()
        mark_built()
    else:
        sys.exit(__doc__)
