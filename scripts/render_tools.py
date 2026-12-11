"""Small helpers shared by the Happier HQ renderers: fonts, browser, ffmpeg, music."""
import base64, os, shutil, subprocess, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, ".fonts")
GF = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FONTS = {
    "Oswald.ttf": GF + "oswald/Oswald%5Bwght%5D.ttf",
    "JosefinSlab.ttf": GF + "josefinslab/JosefinSlab%5Bwght%5D.ttf",
    "Inter.ttf": GF + "inter/Inter%5Bopsz,wght%5D.ttf",
    "CourierPrime.ttf": GF + "courierprime/CourierPrime-Regular.ttf",
}
_b64 = {}
STYLE = None  # music style for the next Reel; week.py sets it per post so songs rotate


def font_b64(name):
    if name not in _b64:
        p = os.path.join(CACHE, name)
        if not os.path.exists(p) or os.path.getsize(p) < 10000:
            os.makedirs(CACHE, exist_ok=True)
            urllib.request.urlretrieve(FONTS[name], p)
        with open(p, "rb") as f:
            _b64[name] = base64.b64encode(f.read()).decode()
    return _b64[name]


def face(family, name, weight="100 900"):
    return "@font-face{font-family:'%s';src:url(data:font/ttf;base64,%s);font-weight:%s;}" % (family, font_b64(name), weight)


def launch(p):
    """Playwright's own Chromium if it's there, otherwise the Chrome that GitHub runners ship with."""
    try:
        return p.chromium.launch()
    except Exception:
        return p.chromium.launch(channel="chrome")


def ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def stills_to_reel(stills, out, reveal, key=0):
    """stills = [(png, seconds), ...]. Hard cuts, original music, ding at `reveal` seconds."""
    total = sum(s for _, s in stills)
    wav = out + ".wav"
    subprocess.run([sys.executable, os.path.join(HERE, "make_track.py"), wav, str(total), str(reveal), str(key), STYLE or "auto"], check=True)
    cmd = [ffmpeg(), "-y", "-loglevel", "error"]
    for png, sec in stills:
        cmd += ["-loop", "1", "-framerate", "30", "-t", str(sec), "-i", png]
    n = len(stills)
    cmd += ["-i", wav, "-filter_complex",
            "".join("[%d:v]" % i for i in range(n)) + "concat=n=%d:v=1:a=0,format=yuv420p[v]" % n,
            "-map", "[v]", "-map", "%d:a" % n, "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-t", str(total), "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    os.remove(wav)
    return out
