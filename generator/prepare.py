"""Einmalige Vorbereitung der statischen Bausteine (nur lokal nötig, braucht fontTools + numpy).

Erzeugt in generator/data/:
  font_regular.b64 / font_bold.b64  - Cascadia Mono (OFL) als WOFF-Teilmenge, Base64
  ascii_object.json                 - Frames des rotierenden ASCII-Objekts (Würfelgerüst <-> Gyroid-Kugel)
  kaihatsu.json                     - "開発" als SVG-Pfad (aus Yu Gothic Bold)

build.py braucht danach nur noch die Python-Standardbibliothek (läuft so auch in GitHub Actions).
"""
import base64, io, json, math, os

import numpy as np
from fontTools.ttLib import TTFont
from fontTools.subset import Subsetter, Options
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
FONTS = "C:/Windows/Fonts/"
os.makedirs(DATA, exist_ok=True)

# ------------------------------------------------------------------ Schrift
CHARS = "".join(chr(c) for c in range(32, 127)) + "┌└─│├┐┘╭╮╰╯█▓▒░⌁·•▸▹●○★⑂→←↑↓…—–äöüÄÖÜß×✓✗◆◇"


def make_font(weight, name):
    f = TTFont(FONTS + "CascadiaMono.ttf")
    f = instantiateVariableFont(f, {"wght": weight})
    opts = Options()
    opts.flavor = "woff"
    opts.layout_features = []
    opts.name_IDs = ["*"]
    opts.notdef_outline = True
    sub = Subsetter(opts)
    sub.populate(text=CHARS)
    sub.subset(f)
    buf = io.BytesIO()
    f.flavor = "woff"
    f.save(buf)
    raw = buf.getvalue()
    with open(os.path.join(DATA, name), "w", encoding="utf-8") as fh:
        fh.write(base64.b64encode(raw).decode("ascii"))
    print(f"{name}: {len(raw) / 1024:.1f} KB")


make_font(400, "font_regular.b64")
make_font(700, "font_bold.b64")

# ------------------------------------------------------------------ 開発 als Pfad
jp = TTFont(FONTS + "YuGothB.ttc", fontNumber=0)
gs = jp.getGlyphSet()
cmap = jp.getBestCmap()
upm = jp["head"].unitsPerEm
paths, x = [], 0
for ch in "開発":
    g = cmap[ord(ch)]
    pen = SVGPathPen(gs)
    # Y-Achse spiegeln, auf 1 em = 1.0 normieren
    tp = TransformPen(pen, (1 / upm, 0, 0, -1 / upm, x, 0.88))
    gs[g].draw(tp)
    paths.append(pen.getCommands())
    x += gs[g].width / upm
with open(os.path.join(DATA, "kaihatsu.json"), "w", encoding="utf-8") as fh:
    json.dump({"d": " ".join(paths), "advance": x}, fh)
print("kaihatsu.json ok")

# ------------------------------------------------------------------ ASCII-Objekt (wie banner.py)
COLS, ROWS = 46, 23
CW, CH = 0.5859, 1.10          # Zeichenbreite/-höhe in em (Schriftgröße kürzt sich raus)
FRAMES = 96
RAMP = " .,:;-=+*#%@"


def rot(p, ax, ay):
    x, y, z = p
    c, s = math.cos(ay), math.sin(ay)
    x, z = c * x + s * z, -s * x + c * z
    c, s = math.cos(ax), math.sin(ax)
    y, z = c * y - s * z, s * y + c * z
    return x, y, z


def sd_boxframe(x, y, z, b=0.80, e=0.13):
    px, py, pz = np.abs(x) - b, np.abs(y) - b, np.abs(z) - b
    qx, qy, qz = np.abs(px + e) - e, np.abs(py + e) - e, np.abs(pz + e) - e

    def L(a, b_, c):
        return np.sqrt(np.maximum(a, 0) ** 2 + np.maximum(b_, 0) ** 2 + np.maximum(c, 0) ** 2) + \
            np.minimum(np.maximum(a, np.maximum(b_, c)), 0)
    return np.minimum(np.minimum(L(px, qy, qz), L(qx, py, qz)), L(qx, qy, pz))


def sd_gyrosphere(x, y, z):
    s = np.sqrt(x * x + y * y + z * z) - 1.0
    k = 4.2
    g = np.sin(k * x) * np.cos(k * y) + np.sin(k * y) * np.cos(k * z) + np.sin(k * z) * np.cos(k * x)
    return np.maximum(s, np.abs(g) / k - 0.11)


def scene(x, y, z, t):
    m = 0.5 - 0.5 * math.cos(2 * math.pi * t)
    m = m * m * (3 - 2 * m)
    tw = 0.55 * math.sin(2 * math.pi * t)
    a = tw * y
    ca, sa = np.cos(a), np.sin(a)
    x, z = ca * x - sa * z, sa * x + ca * z
    return (1 - m) * sd_boxframe(x, y, z) + m * sd_gyrosphere(x, y, z)


OW, OH = COLS * CW, ROWS * CH
ii, jj = np.meshgrid(np.arange(COLS), np.arange(ROWS))
u = ((ii + 0.5) * CW - OW / 2) / (OH / 2)
v = -((jj + 0.5) * CH - OH / 2) / (OH / 2)
ro = np.array([0, 0, -2.75])
rd = np.stack([u, v, np.full_like(u, 1.55)], -1)
rd /= np.linalg.norm(rd, axis=-1, keepdims=True)
Lg = np.array([-0.55, 0.65, -0.55]); Lg /= np.linalg.norm(Lg)


def render(t):
    ax = 0.45 + 0.25 * math.sin(2 * math.pi * t)
    ay = 2 * math.pi * t * 2          # zwei Umdrehungen pro Morph-Zyklus

    def to_obj(px, py, pz):
        x, y, z = px, py, pz
        c, s = math.cos(-ax), math.sin(-ax)
        y, z = c * y - s * z, s * y + c * z
        c, s = math.cos(-ay), math.sin(-ay)
        x, z = c * x + s * z, -s * x + c * z
        return x, y, z

    dist = np.zeros(u.shape); hit = np.zeros(u.shape, bool)
    for _ in range(110):
        p = ro + rd * dist[..., None]
        x, y, z = to_obj(p[..., 0], p[..., 1], p[..., 2])
        d = scene(x, y, z, t)
        hit |= (d < 0.004) & (dist < 6)
        dist = np.where(hit, dist, dist + d * 0.6)
    p = ro + rd * dist[..., None]
    x, y, z = to_obj(p[..., 0], p[..., 1], p[..., 2])
    e = 0.002
    nx = scene(x + e, y, z, t) - scene(x - e, y, z, t)
    ny = scene(x, y + e, z, t) - scene(x, y - e, z, t)
    nz = scene(x, y, z + e, t) - scene(x, y, z - e, t)
    n = np.stack([nx, ny, nz], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
    nxw, nyw, nzw = rot((n[..., 0], n[..., 1], n[..., 2]), ax, ay)
    nw = np.stack([nxw, nyw, nzw], -1)
    diff = np.clip((nw * Lg).sum(-1), 0, 1)
    fres = (1 - np.abs((nw * rd).sum(-1))) ** 2
    lum = np.clip(0.12 + 0.8 * diff + 0.45 * fres, 0, 1)
    return np.where(hit, lum, -1)


frames = []
for k in range(FRAMES):
    lum = render(k / FRAMES)
    dim, bright, gold = [], [], []
    for r in range(ROWS):
        a, b, c = [], [], []
        for col in range(COLS):
            l = lum[r, col]
            ch = " " if l < 0 else RAMP[min(len(RAMP) - 1, max(1, int(l * (len(RAMP) - 1) + 0.5)))]
            # Gold nur auf den hellsten Spitzlichtern (wie im Banner)
            if l >= 0.93 and ((r * 131 + col * 71 + k * 17) % 100) < 18:
                a.append(" "); b.append(" "); c.append(ch)
            elif l >= 0.55:
                a.append(" "); b.append(ch); c.append(" ")
            else:
                a.append(ch); b.append(" "); c.append(" ")
        dim.append("".join(a).rstrip()); bright.append("".join(b).rstrip()); gold.append("".join(c).rstrip())
    frames.append({"dim": dim, "bright": bright, "gold": gold})
    print(f"\rframe {k + 1}/{FRAMES}", end="")
print()
with open(os.path.join(DATA, "ascii_object.json"), "w", encoding="utf-8") as fh:
    json.dump({"cols": COLS, "rows": ROWS, "cw": CW, "ch": CH, "frames": frames}, fh, ensure_ascii=False)
print("ascii_object.json ok")
