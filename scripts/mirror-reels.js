// Copies queued Reel videos from Google Drive into this repo (media/reels/<post id>.mp4)
// so GitHub Pages can serve them to Instagram as a proper video link.
// Runs before every publish. Only touches reels; carousels are unaffected.
// Usage: node scripts/mirror-reels.js
//        node scripts/mirror-reels.js --test <driveFileId>   (copies to media/reels/test.mp4)

const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const QUEUE = path.join(ROOT, "queue", "queue.json");
const POSTED = path.join(ROOT, "queue", "posted.json");
const DIR = path.join(ROOT, "media", "reels");
const readJson = (f, d) => (fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, "utf8")) : d);

function driveId(url) {
  const m = /[?&]id=([\w-]{20,})/.exec(url || "") || /\/d\/([\w-]{20,})/.exec(url || "");
  return m ? m[1] : null;
}

async function download(id, dest) {
  const url = `https://drive.usercontent.google.com/download?id=${id}&export=download&confirm=t`;
  const res = await fetch(url, { redirect: "follow" });
  if (!res.ok) throw new Error(`Drive download failed (${res.status}) for ${id}`);
  const buf = Buffer.from(await res.arrayBuffer());
  // A real MP4 has "ftyp" at byte 4. Anything else is a Drive error page (usually: file not shared).
  if (buf.length < 1000 || buf.subarray(4, 8).toString() !== "ftyp")
    throw new Error(`Drive didn't return a video for ${id}. Is it shared "anyone with the link"?`);
  fs.mkdirSync(DIR, { recursive: true });
  fs.writeFileSync(dest, buf);
  return buf.length;
}

async function main() {
  const args = process.argv.slice(2);
  if (args[0] === "--test") {
    const n = await download(args[1], path.join(DIR, "test.mp4"));
    return console.log(`MIRRORED  test.mp4 (${(n / 1e6).toFixed(1)} MB)`);
  }
  const queue = readJson(QUEUE, []);
  const posted = readJson(POSTED, {});
  let problems = 0;
  for (const p of queue) {
    if (p.platform !== "instagram" || p.type !== "reel") continue;
    if (posted[p.id]?.status === "posted") continue;
    const dest = path.join(DIR, `${p.id}.mp4`);
    if (fs.existsSync(dest)) continue;
    const id = driveId(p.media[0]);
    if (!id) continue; // already a repo file or a direct link
    try {
      const n = await download(id, dest);
      console.log(`MIRRORED  ${p.id}.mp4 (${(n / 1e6).toFixed(1)} MB)`);
    } catch (e) {
      console.error(`MIRROR ERROR  ${p.id}: ${e.message}`);
      problems++;
    }
  }
  if (problems) process.exitCode = 1;
}

module.exports = { driveId };
if (require.main === module) main().catch((e) => { console.error(e.message); process.exit(1); });
