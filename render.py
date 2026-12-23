"""Draw the reel: an animated 3D print growing layer by layer, with captions."""
import colorsys
import math
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Anton-Regular.ttf")
LAYERS, SIDES = 96, 84
TILT = math.radians(24)
CX, BASE_Y, SIZE, TALL = 540, 1215, 215, 560
TH = np.linspace(0, 2 * math.pi, SIDES + 1)
WHITE = (255, 255, 255)


def shape(seed):
    r = np.random.default_rng(seed)
    lobes, twist = int(r.integers(3, 9)), float(r.uniform(-2.2, 2.2))
    depth, waist = float(r.uniform(.06, .2)), float(r.uniform(.12, .3))
    phase, ripple = float(r.uniform(0, 6)), int(r.integers(2, 5))
    z = np.linspace(0, 1, LAYERS)[:, None]
    rad = .72 + waist * np.sin(z * math.pi * 1.6 + phase) + .03 * np.sin(z * math.pi * 2 * ripple)
    return rad * (1 + depth * np.cos(lobes * (TH[None] + twist * z)))


def palette(seed):
    h = np.random.default_rng(seed + 1).random()
    rgb = lambda h, s, v: tuple(int(c * 255) for c in colorsys.hsv_to_rgb(h % 1, s, v))
    return dict(main=rgb(h, .72, 1), glow=rgb(h + .08, .45, 1), hot=rgb(h + .5, .55, 1),
                top=rgb(h + .55, .55, .20), bottom=rgb(h + .62, .6, .06))


def background(p):
    a, b = np.array(p["top"], float), np.array(p["bottom"], float)
    k = np.linspace(0, 1, H)[:, None, None]
    img = np.repeat(a * (1 - k) + b * k, W, axis=1)
    yy, xx = np.mgrid[0:H, 0:W]
    halo = np.exp(-(((xx - CX) / 420) ** 2 + ((yy - 930) / 430) ** 2))[..., None]
    return Image.fromarray(np.clip(img + halo * np.array(p["main"]) * .20, 0, 255).astype(np.uint8))


def spot(x, y, z):
    return CX + x * SIZE, BASE_Y + y * SIZE * math.sin(TILT) - z * TALL * math.cos(TILT)


def draw_print(d, rad, p, rot, done, nozzle, t):
    # Bed
    c, s = math.cos(rot), math.sin(rot)
    turn = lambda x, y: spot(x * c - y * s, x * s + y * c, 0)
    d.polygon([turn(*q) for q in [(-1.5, -1.5), (1.5, -1.5), (1.5, 1.5), (-1.5, 1.5)]], fill=(24, 26, 34), outline=(90, 95, 115))
    for g in np.arange(-1.2, 1.3, .3):
        d.line([turn(g, -1.5), turn(g, 1.5)], fill=(44, 48, 62), width=2)
        d.line([turn(-1.5, g), turn(1.5, g)], fill=(44, 48, 62), width=2)
    n = max(1, int(done * LAYERS))
    a = TH + rot
    main = np.array(p["main"], float)
    for i in range(n):
        x, y = rad[i] * np.cos(a), rad[i] * np.sin(a)
        px, py = spot(x, y, i / LAYERS)
        pts = list(zip(px.tolist(), py.tolist()))
        if i == n - 1:
            d.polygon(pts, fill=tuple((main * .30).astype(int)))
        nx, ny = np.diff(y), -np.diff(x)
        size = np.hypot(nx, ny) + 1e-9
        light = np.clip((nx * -.55 + ny * .83) / size, 0, 1)
        ridge = .90 if i % 2 else 1.0
        for j in range(SIDES):
            if ny[j] > -.004 or i == n - 1:
                k = (.26 + .74 * light[j]) * ridge
                shine = 60 * light[j] ** 10
                d.line([pts[j], pts[j + 1]], fill=tuple(int(min(255, v * k + shine)) for v in main), width=8)
    if nozzle:
        j = int((t * 1.7 % 1) * SIDES)
        x, y = spot(rad[n - 1][j] * math.cos(a[j]), rad[n - 1][j] * math.sin(a[j]), n / LAYERS)
        d.rectangle([x - 46, y - 150, x + 46, y - 62], fill=(70, 74, 88))
        for q in range(4):
            d.line([x - 46, y - 138 + q * 20, x + 46, y - 138 + q * 20], fill=(110, 115, 132), width=5)
        d.polygon([(x - 28, y - 62), (x + 28, y - 62), (x + 7, y - 6), (x - 7, y - 6)], fill=(222, 170, 80))
        d.ellipse([x - 10, y - 10, x + 10, y + 8], fill=p["glow"])


def fit(d, text, size, width):
    while size > 40:
        f = ImageFont.truetype(FONT, size)
        lines, cur = [], ""
        for w in text.split():
            new = (cur + " " + w).strip()
            if cur and d.textlength(new, font=f) > width:
                lines.append(cur)
                cur = w
            else:
                cur = new
        lines.append(cur)
        if len(lines) <= 2 and all(d.textlength(l, font=f) <= width for l in lines):
            return f, lines, size
        size -= 6
    return f, lines, size


def chunks(say, t0, t1):
    """Split a line into short caption groups timed by word length."""
    words = say.split()
    weight = [len(w) + 2 + (3 if w[-1] in ".,?!" else 0) for w in words]
    ends = t0 + (t1 - t0) * np.cumsum(weight) / sum(weight)
    starts = np.concatenate([[t0], ends[:-1]])
    groups, cur = [], []
    for w, a, b in zip(words, starts, ends):
        cur.append((w, a, b))
        if len(cur) == 4 or w[-1] in ".,?!":
            groups.append(cur)
            cur = []
    return groups + ([cur] if cur else [])


def progress(t, total):
    """Finished object first, quick rewind, then the print."""
    if t < 1.3:
        return 1.0, False
    if t < 2.0:
        return 1 - .97 * (t - 1.3) / .7, False
    k = min(1, (t - 2.0) / max(total - 4.0, 1))
    return .03 + .97 * k, k < 1


def frame(i, job, rad, p, bg):
    t, total = i / FPS, job["seconds"]
    img = bg.copy()
    d = ImageDraw.Draw(img)
    done, nozzle = progress(t, total)
    draw_print(d, rad, p, t * .55, done, nozzle, t)
    n = max(k for k, (a, _) in enumerate(job["times"]) if a <= t or k == 0)
    beat, (t0, t1) = job["beats"][n], job["times"][n]
    tag = ImageFont.truetype(FONT, 40)
    wide = d.textlength(job["kind"], font=tag)
    d.rounded_rectangle([540 - wide / 2 - 26, 215, 540 + wide / 2 + 26, 281], 14, fill=p["main"])
    d.text((540, 248), job["kind"], font=tag, fill=(12, 12, 18), anchor="mm")
    grow = 1 if n == 0 else min(1, .82 + (t - t0) * 1.4)
    f, lines, size = fit(d, beat["show"].upper(), 112, 860)
    f = ImageFont.truetype(FONT, max(20, int(size * grow)))
    for k, l in enumerate(lines):
        d.text((540, 365 + k * size * 1.16), l, font=f, fill=WHITE, anchor="mm", stroke_width=5, stroke_fill=(8, 8, 14))
    groups = chunks(beat["say"], t0, t1)
    g = next((g for g in groups if t < g[-1][2]), groups[-1])
    size = 78
    while True:
        f = ImageFont.truetype(FONT, size)
        sp = d.textlength(" ", font=f) * 1.25
        lens = [d.textlength(w.upper(), font=f) for w, _, _ in g]
        full = sum(lens) + sp * (len(g) - 1)
        if full <= 830 or size <= 36:
            break
        size -= 4
    x = 540 - full / 2
    for (w, a, b), wide in zip(g, lens):
        d.text((x, 1405), w.upper(), font=f, fill=p["hot"] if a <= t < b else WHITE, anchor="lm", stroke_width=6, stroke_fill=(8, 8, 14))
        x += wide + sp
    small = ImageFont.truetype(FONT, 30)
    d.text((540, 1505), f"{job['page']}  |  SOURCE: {job['source'].upper()[:40]}", font=small, fill=(190, 195, 210), anchor="mm")
    d.rectangle([0, H - 10, int(W * t / total), H], fill=p["main"])
    return img


def segment(args):
    job, a, b, path = args
    rad, p = shape(job["seed"]), palette(job["seed"])
    bg = background(p)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-threads", "1", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                           "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)
    for i in range(a, b):
        ff.stdin.write(frame(i, job, rad, p, bg).tobytes())
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg failed while drawing")
    return path


def render(job, audio, out):
    total = math.ceil(job["seconds"] * FPS)
    n = os.cpu_count() or 2
    cuts = np.linspace(0, total, n + 1).astype(int)
    jobs = [(job, int(cuts[k]), int(cuts[k + 1]), f"{out}.{k}.mp4") for k in range(n)]
    with ProcessPoolExecutor(n) as ex:
        parts = list(ex.map(segment, jobs))
    with open(out + ".txt", "w") as fh:
        fh.writelines(f"file '{os.path.abspath(q)}'\n" for q in parts)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", out + ".txt", "-i", audio,
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5", "-c:a", "aac", "-b:a", "128k",
                    "-ar", "48000", "-shortest", "-movflags", "+faststart", out], check=True)
    for q in parts + [out + ".txt"]:
        os.remove(q)
