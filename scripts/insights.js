// Weekly results pull. Reads what's been posted (queue/posted.json) and asks Instagram
// (and Facebook, if it's set up) how each post did. Writes queue/insights.json, which the
// Sunday batch reads to log results and pick more of what works.
// Usage: node scripts/insights.js [--days 21]
// The publisher also calls collect() once each Sunday and saves the result in
// queue/posted.json under "_insights" (that file is already committed every run).

const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const QUEUE = path.join(ROOT, "queue", "queue.json");
const POSTED = path.join(ROOT, "queue", "posted.json");
const OUT = path.join(ROOT, "queue", "insights.json");

const env = (k, d) => process.env[k] || d;
const IG_BASE = env("IG_API_BASE", "https://graph.instagram.com");
const IG_VERSION = env("IG_API_VERSION", "v24.0");
const FB_BASE = env("FB_API_BASE", "https://graph.facebook.com");
const FB_VERSION = env("FB_API_VERSION", "v24.0");
const args = process.argv.slice(2);
const DAYS = Number(args[args.indexOf("--days") + 1]) || 21;
const NOW = env("NOW_OVERRIDE") ? new Date(env("NOW_OVERRIDE")) : new Date();
const readJson = (f, d) => (fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, "utf8")) : d);

async function get(base, ver, p, params, token) {
  const u = new URL(`${base}/${ver}/${p}`);
  for (const [k, v] of Object.entries(params)) u.searchParams.set(k, v);
  u.searchParams.set("access_token", token);
  const r = await fetch(u);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error?.message || `HTTP ${r.status}`);
  return j;
}

// Ask for each metric on its own: Instagram rejects the whole request if one metric
// doesn't apply to that media type, so one bad metric shouldn't blank the rest.
async function igMetrics(mediaId, type) {
  const token = process.env.IG_ACCESS_TOKEN;
  const names = ["views", "reach", "likes", "comments", "saved", "shares", "total_interactions"];
  if (type === "reel") names.push("ig_reels_avg_watch_time");
  const out = {};
  for (const m of names) {
    try {
      const j = await get(IG_BASE, IG_VERSION, `${mediaId}/insights`, { metric: m }, token);
      const v = j.data?.[0]?.values?.[0]?.value ?? j.data?.[0]?.total_value?.value;
      if (v !== undefined) out[m === "saved" ? "saves" : m] = v;
    } catch { /* metric not available for this post */ }
  }
  if (out.ig_reels_avg_watch_time !== undefined) {
    out.avg_watch_seconds = Math.round(out.ig_reels_avg_watch_time / 100) / 10;
    delete out.ig_reels_avg_watch_time;
  }
  return out;
}

async function fbMetrics(postId, type) {
  const token = process.env.FB_PAGE_TOKEN;
  const out = {};
  try {
    const j = await get(FB_BASE, FB_VERSION, postId, { fields: "shares,reactions.summary(true),comments.summary(true)" }, token);
    out.reactions = j.reactions?.summary?.total_count ?? 0;
    out.comments = j.comments?.summary?.total_count ?? 0;
    out.shares = j.shares?.count ?? 0;
  } catch { /* post may be a reel id; handled below */ }
  const metric = type === "reel" ? "blue_reels_play_count" : "post_impressions_unique";
  try {
    const j = await get(FB_BASE, FB_VERSION, `${postId}/${type === "reel" ? "video_insights" : "insights"}`, { metric }, token);
    const v = j.data?.[0]?.values?.[0]?.value;
    if (v !== undefined) out[type === "reel" ? "plays" : "reach"] = v;
  } catch { /* not available */ }
  return out;
}

async function collect(prevPosts = []) {
  if (!process.env.IG_ACCESS_TOKEN || !process.env.IG_USER_ID) throw new Error("IG_ACCESS_TOKEN / IG_USER_ID aren't set");
  const queue = readJson(QUEUE, []);
  const posted = readJson(POSTED, {});
  const byId = Object.fromEntries(queue.map((p) => [p.id, p]));
  const prevById = Object.fromEntries(prevPosts.map((p) => [p.id, p]));
  const cutoff = NOW - DAYS * 864e5;

  const account = await get(IG_BASE, IG_VERSION, process.env.IG_USER_ID, { fields: "followers_count,media_count" }, process.env.IG_ACCESS_TOKEN)
    .catch((e) => ({ error: e.message }));

  const posts = [];
  for (const [id, rec] of Object.entries(posted)) {
    if (id.startsWith("_") || id.endsWith("-fb") || rec.status !== "posted" || !rec.platform_id) continue;
    if (new Date(rec.at) < cutoff) continue;
    const q = byId[id] || prevById[id] || {};
    if (q.platform && q.platform !== "instagram") continue;
    const type = q.type || (/-reel$/.test(id) ? "reel" : "carousel");
    const entry = {
      id,
      card_id: q.card_id || "",
      type,
      posted_at: rec.at,
      hook: (q.caption || q.hook || "").split("\n")[0].slice(0, 120),
      instagram: await igMetrics(rec.platform_id, type),
    };
    const fb = posted[`${id}-fb`];
    if (fb?.status === "posted" && fb.platform_id && process.env.FB_PAGE_TOKEN) entry.facebook = await fbMetrics(fb.platform_id, type);
    posts.push(entry);
    console.log(`${id}: ${JSON.stringify(entry.instagram)}${entry.facebook ? "  fb " + JSON.stringify(entry.facebook) : ""}`);
  }
  posts.sort((a, b) => a.posted_at.localeCompare(b.posted_at));
  const result = {
    generated_at: NOW.toISOString(),
    days: DAYS,
    instagram_followers: account.followers_count ?? null,
    instagram_media_count: account.media_count ?? null,
    facebook_enabled: Boolean(process.env.FB_PAGE_TOKEN && process.env.FB_PAGE_ID),
    posts,
  };
  if (account.error) result.account_error = account.error;
  return result;
}

async function main() {
  const prev = readJson(OUT, { posts: [] });
  const result = await collect(prev.posts || []);
  fs.writeFileSync(OUT, JSON.stringify(result, null, 2) + "\n");
  console.log(`Saved results for ${result.posts.length} post(s). Followers: ${result.instagram_followers}`);
}

module.exports = { collect };
if (require.main === module) main().catch((e) => { console.error(e.message); process.exit(1); });
