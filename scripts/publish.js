// Happier HQ social publisher.
// Reads queue/queue.json, posts anything that's due, records results in queue/posted.json.
// Usage: node scripts/publish.js            (posts for real)
//        node scripts/publish.js --dry-run  (shows what would post, touches nothing)
//        node scripts/publish.js --check    (validates the queue file and exits)

const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const ROOT = path.resolve(__dirname, "..");
const QUEUE = path.join(ROOT, "queue", "queue.json");
const POSTED = path.join(ROOT, "queue", "posted.json");

const args = new Set(process.argv.slice(2));
const DRY = args.has("--dry-run");
const CHECK = args.has("--check");
const TEST_REEL = args.has("--test-reel"); // builds a Reel container from media/reels/test.mp4 but never publishes it

const env = (k, d) => process.env[k] || d;
const IG_BASE = env("IG_API_BASE", "https://graph.instagram.com");
const IG_VERSION = env("IG_API_VERSION", "v24.0");
const LI_BASE = env("LINKEDIN_API_BASE", "https://api.linkedin.com");
const LI_VERSION = env("LINKEDIN_VERSION", "202609");
const MEDIA_BASE_URL = (env("MEDIA_BASE_URL", "") || "").replace(/\/$/, "");
const LATE_HOURS = Number(env("LATE_LIMIT_HOURS", "12"));
const MAX_TRIES = 3;
const NOW = env("NOW_OVERRIDE") ? new Date(env("NOW_OVERRIDE")) : new Date();

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const readJson = (f, d) => (fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, "utf8")) : d);
const log = (...a) => console.log(...a);
const isUrl = (m) => /^https?:\/\//i.test(m || "");

// ---------- weekly build ----------
// The Sunday batch saves one small text file (queue/weeks/<Monday>.json). scripts/week.py turns it into
// finished Reels and images in media/, adds them to queue.json, and pushes them for GitHub Pages.
// Skips itself when nothing is new. Never blocks posting.
function buildWeek() {
  if (DRY || CHECK || TEST_REEL) return;
  const run = (cmd, a) => spawnSync(cmd, a, { cwd: ROOT, encoding: "utf8", maxBuffer: 1 << 26 });
  if (!(run("python3", ["scripts/week.py", "needs-build"]).stdout || "").startsWith("yes")) return;
  const pip = "playwright pillow numpy imageio-ffmpeg";
  const r = run("bash", ["-c",
    `python3 -c 'import playwright, PIL, numpy' 2>/dev/null || python3 -m pip install --quiet --user --break-system-packages ${pip} || python3 -m pip install --quiet --user ${pip}; python3 scripts/week.py build`]);
  if (r.stdout && r.stdout.trim()) log(r.stdout.trim());
  if (r.status !== 0) console.error(`WEEK BUILD  problem: ${(r.stderr || "").trim().slice(-600)}`);
  const paths = ["media/reels", "media/feed", "queue/queue.json", "queue/built.json"].filter((p) => fs.existsSync(path.join(ROOT, p)));
  if (!(run("git", ["status", "--porcelain", ...paths]).stdout || "").trim()) return;
  for (const a of [
    ["config", "user.name", "happierhq-bot"],
    ["config", "user.email", "happierhq-bot@users.noreply.github.com"],
    ["add", ...paths],
    ["commit", "-m", "Build this week's posts"],
    ["pull", "--rebase"],
    ["push"],
  ]) {
    const g = run("git", a);
    if (g.status !== 0) return console.error(`WEEK BUILD  git ${a[0]} failed: ${(g.stderr || "").trim().slice(-300)}`);
  }
  log("WEEK BUILD  done");
}

// ---------- story framing ----------
// Etsy photos are square-ish and Instagram crops them to fill a 9:16 Story. scripts/frame_stories.py
// puts the whole photo on a 1080x1920 card in media/stories/ and points the queue entry at it.
// The new files are pushed so GitHub Pages can serve them. Never blocks posting.
function frameStories() {
  if (DRY || CHECK || TEST_REEL) return;
  const run = (cmd, a) => spawnSync(cmd, a, { cwd: ROOT, encoding: "utf8" });
  const py = run("bash", ["-c",
    "python3 -c 'import PIL' 2>/dev/null || python3 -m pip install --quiet --user pillow 2>/dev/null || python3 -m pip install --quiet --break-system-packages pillow; python3 scripts/frame_stories.py"]);
  if (py.stdout && py.stdout.trim()) log(py.stdout.trim());
  if (py.status !== 0) return console.error(`STORY FRAMING  skipped: ${(py.stderr || "").trim().slice(-300)}`);
  const st = run("git", ["status", "--porcelain", "media/stories", "queue/queue.json"]);
  if (!st.stdout || !st.stdout.trim()) return;
  const steps = [
    ["config", "user.name", "happierhq-bot"],
    ["config", "user.email", "happierhq-bot@users.noreply.github.com"],
    ["add", "media/stories", "queue/queue.json"],
    ["commit", "-m", "Frame Story images"],
    ["pull", "--rebase"],
    ["push"],
  ];
  for (const a of steps) {
    const r = run("git", a);
    if (r.status !== 0) return console.error(`STORY FRAMING  git ${a[0]} failed: ${(r.stderr || "").trim().slice(-300)}`);
  }
  log("STORY FRAMING  framed images pushed for GitHub Pages");
}

// ---------- validation ----------
function validate(queue) {
  const errs = [];
  const ids = new Set();
  if (!Array.isArray(queue)) return ["queue.json must be a list of posts"];
  for (const p of queue) {
    const tag = p.id || "(no id)";
    if (!p.id) errs.push(`${tag}: missing id`);
    else if (ids.has(p.id)) errs.push(`${tag}: duplicate id`);
    ids.add(p.id);
    if (!["instagram", "linkedin"].includes(p.platform)) errs.push(`${tag}: platform must be instagram or linkedin`);
    if (!p.publish_at || isNaN(Date.parse(p.publish_at))) errs.push(`${tag}: publish_at must be a date like 2026-11-09T07:00:00-05:00`);
    if (!/[zZ]|[+-]\d\d:\d\d$/.test(p.publish_at || "")) errs.push(`${tag}: publish_at needs a time zone offset`);
    // Stories have no caption on Instagram, so it's optional there.
    if (p.type !== "story" && (typeof p.caption !== "string" || !p.caption.trim())) errs.push(`${tag}: caption is empty`);
    const media = Array.isArray(p.media) ? p.media : [];
    if (!media.length) errs.push(`${tag}: no media files`);
    for (const m of media) if (!isUrl(m) && !fs.existsSync(path.join(ROOT, m))) errs.push(`${tag}: file not found: ${m}`);
    const files = media.filter((m) => !isUrl(m)); // web links (like Drive images) skip the file-type checks
    const ok = {
      instagram: ["image", "carousel", "reel", "story"],
      linkedin: ["image", "document"],
    }[p.platform] || [];
    if (!ok.includes(p.type)) errs.push(`${tag}: type for ${p.platform} must be one of ${ok.join(", ")}`);
    if (p.platform === "instagram") {
      if (p.type === "story" && files.some((m) => !/\.jpe?g$/i.test(m))) errs.push(`${tag}: story image must be .jpg`);
      if ((p.caption || "").length > 2200) errs.push(`${tag}: Instagram caption over 2200 characters`);
      if (p.type === "carousel" && (media.length < 2 || media.length > 10)) errs.push(`${tag}: carousel needs 2 to 10 files`);
      if (p.type !== "carousel" && media.length !== 1) errs.push(`${tag}: ${p.type} takes exactly 1 file`);
      if (p.type === "reel" && files.length && !/\.mp4$/i.test(files[0])) errs.push(`${tag}: reel must be an .mp4`);
      if (p.type !== "reel" && files.some((m) => !/\.jpe?g$/i.test(m))) errs.push(`${tag}: Instagram images must be .jpg (Instagram doesn't accept PNG)`);
    }
    if (p.platform === "linkedin") {
      if ((p.caption || "").length > 3000) errs.push(`${tag}: LinkedIn post over 3000 characters`);
      if (media.length !== 1) errs.push(`${tag}: LinkedIn post takes exactly 1 file`);
      if (p.type === "document" && files.length && !/\.pdf$/i.test(files[0])) errs.push(`${tag}: LinkedIn document must be a .pdf`);
      if (p.type === "image" && files.some((m) => !/\.(jpe?g|png)$/i.test(m))) errs.push(`${tag}: LinkedIn image must be .png or .jpg`);
    }
  }
  return errs;
}

// ---------- http ----------
async function http(method, url, { headers = {}, body, raw } = {}) {
  const opts = { method, headers: { ...headers } };
  if (raw !== undefined) opts.body = raw;
  else if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const text = await res.text();
  let json = null;
  try { json = text ? JSON.parse(text) : null; } catch { /* not json */ }
  if (!res.ok) {
    const msg = (json && (json.error?.message || json.message)) || text.slice(0, 300);
    throw new Error(`${method} ${url.split("?")[0]} -> ${res.status}: ${msg}`);
  }
  return { json, headers: res.headers };
}

// ---------- instagram ----------
function igUrl(p, params = {}) {
  const u = new URL(`${IG_BASE}/${IG_VERSION}/${p}`);
  for (const [k, v] of Object.entries(params)) u.searchParams.set(k, v);
  u.searchParams.set("access_token", process.env.IG_ACCESS_TOKEN);
  return u.toString();
}
const publicUrl = (file) => (isUrl(file) ? file : `${MEDIA_BASE_URL}/${file.split("/").map(encodeURIComponent).join("/")}`);

async function igWaitReady(containerId, maxWaitMs) {
  const start = Date.now();
  while (Date.now() - start < maxWaitMs) {
    const { json } = await http("GET", igUrl(containerId, { fields: "status_code,status" }));
    if (json.status_code === "FINISHED") return;
    if (json.status_code === "ERROR" || json.status_code === "EXPIRED")
      throw new Error(`Instagram couldn't process the media (${json.status || json.status_code})`);
    await sleep(Number(env("IG_POLL_MS", "5000")));
  }
  throw new Error("Instagram took too long to process the media");
}

// Reels: Drive links aren't a clean video link for Instagram, so mirror-reels.js copies the
// video into media/reels/<id>.mp4 and GitHub Pages serves it. Wait until Pages has it live.
// Framed Story images (media/stories/) wait the same way, checking for an image instead.
async function waitForUrl(url, maxWaitMs, typeRe = /video|mp4/i) {
  const start = Date.now();
  while (true) {
    try {
      const r = await fetch(url, { method: "HEAD" });
      if (r.ok && typeRe.test(r.headers.get("content-type") || "")) return;
    } catch { /* not up yet */ }
    if (Date.now() - start > maxWaitMs) throw new Error(`file isn't live at ${url} yet (GitHub Pages may still be updating)`);
    await sleep(15_000);
  }
}

async function reelVideoUrl(p) {
  const mirrored = `media/reels/${p.id}.mp4`;
  let url;
  if (fs.existsSync(path.join(ROOT, mirrored))) url = publicUrl(mirrored);
  else if (/drive\.(google|usercontent\.google)\.com/i.test(p.media[0])) throw new Error("reel video hasn't been copied from Drive yet (mirror step)");
  else url = publicUrl(p.media[0]);
  await waitForUrl(url, Number(env("PAGES_WAIT_MS", "480000")));
  return url;
}

async function storyImageUrl(p) {
  const url = publicUrl(p.media[0]);
  if (!isUrl(p.media[0])) await waitForUrl(url, Number(env("PAGES_WAIT_MS", "480000")), /image|jpe?g/i);
  return url;
}

async function postInstagram(p) {
  const uid = process.env.IG_USER_ID;
  let containerId;
  if (p.type === "image") {
    ({ json: { id: containerId } } = await http("POST", igUrl(`${uid}/media`, { image_url: publicUrl(p.media[0]), caption: p.caption })));
  } else if (p.type === "story") {
    // Image Stories only. The API can't add link stickers; add those by hand in the app if needed.
    const imageUrl = await storyImageUrl(p);
    ({ json: { id: containerId } } = await http("POST", igUrl(`${uid}/media`, { image_url: imageUrl, media_type: "STORIES" })));
  } else if (p.type === "reel") {
    const videoUrl = await reelVideoUrl(p);
    ({ json: { id: containerId } } = await http("POST", igUrl(`${uid}/media`, {
      media_type: "REELS", video_url: videoUrl, caption: p.caption, share_to_feed: "true",
    })));
  } else {
    const kids = [];
    for (const m of p.media) {
      const { json } = await http("POST", igUrl(`${uid}/media`, { image_url: publicUrl(m), is_carousel_item: "true" }));
      await igWaitReady(json.id, 60_000);
      kids.push(json.id);
    }
    ({ json: { id: containerId } } = await http("POST", igUrl(`${uid}/media`, {
      media_type: "CAROUSEL", children: kids.join(","), caption: p.caption,
    })));
  }
  await igWaitReady(containerId, p.type === "reel" ? 300_000 : 90_000);
  const { json } = await http("POST", igUrl(`${uid}/media_publish`, { creation_id: containerId }));
  return json.id;
}

// ---------- linkedin ----------
// Posts as the Happier HQ company page when LINKEDIN_ORG_ID is set (LINKEDIN_AUTHOR_URN still wins if present).
const liAuthor = () =>
  process.env.LINKEDIN_AUTHOR_URN || (process.env.LINKEDIN_ORG_ID ? `urn:li:organization:${process.env.LINKEDIN_ORG_ID}` : "");
const liHeaders = () => ({
  Authorization: `Bearer ${process.env.LINKEDIN_ACCESS_TOKEN}`,
  "LinkedIn-Version": LI_VERSION,
  "X-Restli-Protocol-Version": "2.0.0",
});

// LinkedIn treats some characters as markup. Escape them, and turn #tags into real hashtags.
function liText(s) {
  const tags = [];
  let t = s.replace(/(^|\s)#([A-Za-z0-9_]+)/g, (_, pre, tag) => {
    tags.push(tag);
    return `${pre}\u0000${tags.length - 1}\u0000`;
  });
  t = t.replace(/[\\|{}@\[\]()<>#*_~]/g, (c) => "\\" + c);
  return t.replace(/\u0000(\d+)\u0000/g, (_, i) => `{hashtag|\\#|${tags[Number(i)].replace(/_/g, "\\_")}}`);
}

async function liUpload(kind, file) {
  const owner = liAuthor();
  const { json } = await http("POST", `${LI_BASE}/rest/${kind}?action=initializeUpload`, {
    headers: liHeaders(), body: { initializeUploadRequest: { owner } },
  });
  const { uploadUrl } = json.value;
  const urn = json.value.image || json.value.document;
  await http("PUT", uploadUrl, {
    headers: { Authorization: `Bearer ${process.env.LINKEDIN_ACCESS_TOKEN}` },
    raw: isUrl(file) ? Buffer.from(await (await fetch(file)).arrayBuffer()) : fs.readFileSync(path.join(ROOT, file)),
  });
  return urn;
}

async function postLinkedIn(p) {
  const author = liAuthor();
  const file = p.media[0];
  const mediaUrn = await liUpload(p.type === "document" ? "documents" : "images", file);
  const media = { id: mediaUrn };
  if (p.type === "document") media.title = p.document_title || (isUrl(file) ? "Sheet Snacks recap" : path.basename(file, ".pdf"));
  const { headers } = await http("POST", `${LI_BASE}/rest/posts`, {
    headers: liHeaders(),
    body: {
      author,
      commentary: liText(p.caption),
      visibility: "PUBLIC",
      distribution: { feedDistribution: "MAIN_FEED", targetEntities: [], thirdPartyDistributionChannels: [] },
      content: { media },
      lifecycleState: "PUBLISHED",
      isReshareDisabledByAuthor: false,
    },
  });
  const postUrn = headers.get("x-restli-id");
  let note = "";
  if (p.first_comment && postUrn) {
    try {
      await sleep(Number(env("LI_COMMENT_DELAY_MS", "8000")));
      await http("POST", `${LI_BASE}/rest/socialActions/${encodeURIComponent(postUrn)}/comments`, {
        headers: liHeaders(),
        body: { actor: author, object: postUrn, message: { text: p.first_comment } },
      });
    } catch (e) {
      note = `post is up but the first comment failed: ${e.message}`;
    }
  }
  return { id: postUrn, note };
}

// ---------- facebook (cross-post of Instagram posts) ----------
// Turned on only when FB_PAGE_ID and FB_PAGE_TOKEN secrets exist. Never blocks Instagram.
const FB_BASE = env("FB_API_BASE", "https://graph.facebook.com");
const FB_VERSION = env("FB_API_VERSION", "v24.0");
const FB_ON = Boolean(process.env.FB_PAGE_ID && process.env.FB_PAGE_TOKEN);
function fbUrl(p, params = {}) {
  const u = new URL(`${FB_BASE}/${FB_VERSION}/${p}`);
  for (const [k, v] of Object.entries(params)) u.searchParams.set(k, v);
  u.searchParams.set("access_token", process.env.FB_PAGE_TOKEN);
  return u.toString();
}

// Facebook has no "link in bio" and no swiping, so reword those bits.
const FB_LINK = env("FB_SITE_LINK", "https://happierhq.com/sheet-snacks");
function fbCaption(text = "", oneImage = true) {
  let t = text.replace(/,?\s*link in bio\.?/gi, `: ${FB_LINK}`);
  if (oneImage) {
    t = t
      .replace(/\s+before you swipe\b[^.\n]*\./gi, ", then see if you got it at the link below.")
      .replace(/,?\s*then swipe\b[^.\n]*\./gi, ", then see if you got it at the link below.");
  } else {
    t = t.replace(/\bswipe through\b/gi, (m) => (m[0] === "S" ? "Click through" : "click through"))
      .replace(/\blast slide\b/gi, "last image");
  }
  return t;
}

// Which images go to Facebook. It shows them all at once, so a 2-image post (question +
// answer) only gets the question. Bigger sets keep everything: the last one ends up
// behind Facebook's "+N" tile, so the answer key stays hidden.
const fbMedia = (p) => (p.media.length <= 2 ? p.media.slice(0, 1) : p.media);

async function postFacebook(p) {
  const page = process.env.FB_PAGE_ID;
  const media = fbMedia(p);
  const caption = fbCaption(p.caption, p.type === "reel" || media.length === 1);
  if (p.type === "story") {
    const { json: photo } = await http("POST", fbUrl(`${page}/photos`, { url: publicUrl(p.media[0]), published: "false" }));
    const { json } = await http("POST", fbUrl(`${page}/photo_stories`, { photo_id: photo.id }));
    return json.post_id || json.id || photo.id;
  }
  if (p.type === "reel") {
    const videoUrl = await reelVideoUrl(p);
    const { json: start } = await http("POST", fbUrl(`${page}/video_reels`, { upload_phase: "start" }));
    await http("POST", `${env("FB_UPLOAD_BASE", "https://rupload.facebook.com")}/video-upload/${FB_VERSION}/${start.video_id}`, {
      headers: { Authorization: `OAuth ${process.env.FB_PAGE_TOKEN}`, file_url: videoUrl },
    });
    await http("POST", fbUrl(`${page}/video_reels`, {
      upload_phase: "finish", video_id: start.video_id, video_state: "PUBLISHED", description: caption,
    }));
    return start.video_id;
  }
  const ids = [];
  for (const m of media) {
    const { json } = await http("POST", fbUrl(`${page}/photos`, { url: publicUrl(m), published: "false" }));
    ids.push(json.id);
  }
  const params = { message: caption };
  ids.forEach((id, i) => { params[`attached_media[${i}]`] = JSON.stringify({ media_fbid: id }); });
  const { json } = await http("POST", fbUrl(`${page}/feed`, params));
  return json.id;
}

// ---------- linkedin page (cross-post of Instagram posts) ----------
// Turned on once LINKEDIN_ACCESS_TOKEN and LINKEDIN_ORG_ID exist. Same caption fixes as Facebook.
// Reels and Stories are skipped. Posts before LI_CROSSPOST_FROM are skipped because those weeks
// were scheduled by hand in LinkedIn.
const LI_ON = Boolean(process.env.LINKEDIN_ACCESS_TOKEN && liAuthor());
const LI_FROM = new Date(env("LI_CROSSPOST_FROM", "2026-12-07T00:00:00-05:00"));

async function crossPostLinkedIn(p) {
  const author = liAuthor();
  const media = fbMedia(p);
  const ids = [];
  for (const m of media) ids.push(await liUpload("images", m));
  const content = ids.length === 1 ? { media: { id: ids[0] } } : { multiImage: { images: ids.map((id) => ({ id })) } };
  const { headers } = await http("POST", `${LI_BASE}/rest/posts`, {
    headers: liHeaders(),
    body: {
      author,
      commentary: liText(fbCaption(p.caption, media.length === 1)),
      visibility: "PUBLIC",
      distribution: { feedDistribution: "MAIN_FEED", targetEntities: [], thirdPartyDistributionChannels: [] },
      content,
      lifecycleState: "PUBLISHED",
      isReshareDisabledByAuthor: false,
    },
  });
  return headers.get("x-restli-id");
}

async function testReel() {
  const url = publicUrl("media/reels/test.mp4");
  log(`Checking ${url} ...`);
  await waitForUrl(url, Number(env("PAGES_WAIT_MS", "480000")));
  log("Video is live on GitHub Pages.");
  const { json } = await http("POST", igUrl(`${process.env.IG_USER_ID}/media`, {
    media_type: "REELS", video_url: url, caption: "test (not published)",
  }));
  await igWaitReady(json.id, 300_000);
  log("TEST PASSED: Instagram accepted and processed the Reel. Nothing was published.");
}

// ---------- main ----------
async function main() {
  buildWeek();
  frameStories();
  const queue = readJson(QUEUE, []);
  const errs = validate(queue);
  if (errs.length) {
    console.error("Queue has problems:\n- " + errs.join("\n- "));
    process.exit(1);
  }
  if (CHECK) return log(`Queue looks good: ${queue.length} post(s).`);
  if (TEST_REEL) return testReel();

  const posted = readJson(POSTED, {});
  const save = () => !DRY && fs.writeFileSync(POSTED, JSON.stringify(posted, null, 2) + "\n");

  const due = queue
    .filter((p) => !["posted", "failed", "skipped_late"].includes(posted[p.id]?.status))
    .filter((p) => new Date(p.publish_at) <= NOW)
    .sort((a, b) => Date.parse(a.publish_at) - Date.parse(b.publish_at));

  if (!due.length) log("Nothing due right now.");
  if (!DRY && due.some((p) => p.platform === "instagram")) {
    if (!MEDIA_BASE_URL && due.some((p) => p.media.some((m) => !isUrl(m)))) throw new Error("MEDIA_BASE_URL isn't set, so Instagram can't fetch the images");
    for (const k of ["IG_USER_ID", "IG_ACCESS_TOKEN"]) if (!process.env[k]) throw new Error(`${k} isn't set`);
  }
  if (!DRY && due.some((p) => p.platform === "linkedin")) {
    if (!process.env.LINKEDIN_ACCESS_TOKEN) throw new Error("LINKEDIN_ACCESS_TOKEN isn't set");
    if (!liAuthor()) throw new Error("LINKEDIN_ORG_ID isn't set");
  }

  let failures = 0;
  for (const p of due) {
    const hoursLate = (NOW - new Date(p.publish_at)) / 36e5;
    if (hoursLate > LATE_HOURS) {
      log(`SKIP  ${p.id}: ${hoursLate.toFixed(1)} hours late, not posting a stale challenge`);
      posted[p.id] = { status: "skipped_late", at: NOW.toISOString() };
      save();
      continue;
    }
    if (DRY) { log(`WOULD POST  ${p.id}  (${p.platform} ${p.type}, ${p.media.length} file(s))`); continue; }
    const prev = posted[p.id] || { tries: 0 };
    try {
      const r = p.platform === "instagram" ? { id: await postInstagram(p), note: "" } : await postLinkedIn(p);
      posted[p.id] = { status: "posted", at: new Date().toISOString(), platform_id: r.id, ...(r.note ? { note: r.note } : {}) };
      log(`POSTED  ${p.id}  -> ${r.id}${r.note ? "  (" + r.note + ")" : ""}`);
    } catch (e) {
      const tries = (prev.tries || 0) + 1;
      posted[p.id] = { status: tries >= MAX_TRIES ? "failed" : "retrying", tries, last_error: e.message, at: new Date().toISOString() };
      console.error(`ERROR  ${p.id} (try ${tries} of ${MAX_TRIES}): ${e.message}`);
      failures++;
    }
    save();
  }
  // Facebook copies of Instagram posts that just went out (or are retrying).
  if (FB_ON && !DRY) {
    for (const p of queue) {
      if (p.platform !== "instagram" || p.facebook === false) continue;
      const ig = posted[p.id];
      if (ig?.status !== "posted") continue;
      const key = `${p.id}-fb`;
      const prev = posted[key] || { tries: 0 };
      if (["posted", "failed"].includes(prev.status)) continue;
      if ((NOW - new Date(ig.at)) / 36e5 > LATE_HOURS) continue; // older posts aren't copied over
      try {
        const id = await postFacebook(p);
        posted[key] = { status: "posted", at: new Date().toISOString(), platform_id: id };
        log(`POSTED  ${key}  -> ${id}`);
      } catch (e) {
        const tries = (prev.tries || 0) + 1;
        posted[key] = { status: tries >= MAX_TRIES ? "failed" : "retrying", tries, last_error: e.message, at: new Date().toISOString() };
        console.error(`ERROR  ${key} (try ${tries} of ${MAX_TRIES}): ${e.message}`);
        failures++;
      }
      save();
    }
  }
  // LinkedIn page copies of Instagram posts.
  if (LI_ON && !DRY) {
    for (const p of queue) {
      if (p.platform !== "instagram" || ["reel", "story"].includes(p.type) || p.linkedin === false) continue;
      if (new Date(p.publish_at) < LI_FROM) continue;
      const ig = posted[p.id];
      if (ig?.status !== "posted") continue;
      const key = `${p.id}-li`;
      const prev = posted[key] || { tries: 0 };
      if (["posted", "failed"].includes(prev.status)) continue;
      if ((NOW - new Date(ig.at)) / 36e5 > LATE_HOURS) continue;
      try {
        const id = await crossPostLinkedIn(p);
        posted[key] = { status: "posted", at: new Date().toISOString(), platform_id: id };
        log(`POSTED  ${key}  -> ${id}`);
      } catch (e) {
        const tries = (prev.tries || 0) + 1;
        posted[key] = { status: tries >= MAX_TRIES ? "failed" : "retrying", tries, last_error: e.message, at: new Date().toISOString() };
        console.error(`ERROR  ${key} (try ${tries} of ${MAX_TRIES}): ${e.message}`);
        failures++;
      }
      save();
    }
  }
  // Weekly results: once each Sunday (New York time), ask Instagram how recent posts did and
  // keep it in posted.json under "_insights" for the Sunday batch. Never blocks posting.
  if (!DRY && process.env.IG_ACCESS_TOKEN) {
    const ny = new Date(NOW.toLocaleString("en-US", { timeZone: "America/New_York" }));
    const last = posted._insights?.generated_at ? new Date(posted._insights.generated_at) : 0;
    if (ny.getDay() === 0 && NOW - last > 20 * 36e5) {
      try {
        posted._insights = await require("./insights").collect(posted._insights?.posts || []);
        log(`RESULTS  saved for ${posted._insights.posts.length} post(s), ${posted._insights.instagram_followers} followers`);
        save();
      } catch (e) {
        console.error(`RESULTS  couldn't pull this week: ${e.message}`);
      }
    }
  }
  if (failures) process.exit(1); // a red run makes GitHub email you
}

module.exports = { liText, validate, fbCaption, fbMedia };
if (require.main === module) main().catch((e) => { console.error(e.message); process.exit(1); });
