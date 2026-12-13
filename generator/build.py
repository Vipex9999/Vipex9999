"""Baut die animierten SVGs für das GitHub-Profil von Vipex9999 (Stil: Discord-Banner „Vpex“).

Nur Python-Standardbibliothek -> läuft lokal und in GitHub Actions.
  python generator/build.py            # holt Live-Daten (GITHUB_TOKEN oder `gh auth token`)
  python generator/build.py --offline  # nutzt generator/data/sample.json (zum Gestalten ohne Netz)

Inhalte: profile.json (Projekte, Texte, Stack). Vorlage fürs README: generator/README.template.md
Ausgabe: assets/header.svg, assets/card-<repo>.svg, assets/stack.svg, assets/activity.svg, assets/support.svg, assets/footer.svg, README.md
"""
import datetime as dt
import hashlib, json, math, os, random, subprocess, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(HERE, "data")
OUT = os.path.join(ROOT, "assets")
LOGIN = "Vipex9999"

# ------------------------------------------------------------------ Inhalte: kommen aus profile.json
with open(os.path.join(ROOT, "profile.json"), encoding="utf-8") as _fh:
    CFG = json.load(_fh)
LOGIN = CFG.get("login", LOGIN)
NAME = CFG.get("name", LOGIN)
STACK = list(CFG.get("stack", {}).items())


def marked(text, base="w"):
    """'so waste it *sparingly.*' -> [(text, farbe)]; *...* wird gold."""
    out = []
    for k, piece in enumerate(text.split("*")):
        if piece:
            out.append((piece, "g" if k % 2 else base))
    return out


def public_line(names, limit=34):
    """Namen der öffentlichen Projekte, gekürzt mit '+N', damit die Zeile nie ins ASCII-Objekt läuft."""
    if not names:
        return "none yet"
    shown = []
    for n in names:
        rest = len(names) - len(shown) - 1
        cand = " · ".join(shown + [n]) + (f" +{rest}" if rest else "")
        if shown and len(cand) > limit:
            break
        shown.append(n)
    rest = len(names) - len(shown)
    return " · ".join(shown) + (f" +{rest}" if rest else "")


# Terminal-Seiten im Header: (Befehl, [Zeilen]); Zeile = [(Text, Farbe)]
#   Farben: "w" weiß, "g" gold, "d" grau, "R" Schwärzungsbalken
def header_pages(public_names):
    motto = [[("    ", "w")] + marked(line) for line in CFG.get("motto", [])]
    width = max((sum(len(t) for t, _ in l) for l in motto), default=20)
    motto.append([(" " * max(4, width - len(NAME) - 2) + "— " + NAME, "d")])
    return [
        ("whoami", [[("[*] ", "d")] + marked(line) for line in CFG.get("whoami", [])][:3]),
        ("git log --private", [
            [("[*] ", "d"), ("public: ", "w"), (public_line(public_names), "w")],
            [("[*] ", "d"), ("private: ", "w"), ("████████", "R")],
            [("[!] ", "g"), ("status: CLASSIFIED", "w")],
        ]),
        ("cat motto.txt", motto[:3]),
    ]


def select_projects(repos):
    """Karten-Auswahl.

    order "stars": die Repos mit den meisten Sternen; bei Gleichstand eigene Projekte vor Forks, dann das
    zuletzt bearbeitete. 'texts' liefert dabei nur die Texte der Karten, keine Reihenfolge.
    order "pinned" (Standard): erst 'pinned' in fester Reihenfolge, dann automatisch alle übrigen eigenen Repos.
    """
    pc = CFG.get("projects", {})
    hide = {h.lower() for h in pc.get("hide", [])}
    texts = {t["repo"].lower(): t for t in pc.get("texts", []) + pc.get("pinned", [])}

    def card(r):
        t = texts.get(r["name"].lower(), {})
        return dict(r, tagline=t.get("tagline") or r["description"] or "no description yet.",
                    meta=t.get("meta"), badge=t.get("badge"))

    if pc.get("order", "pinned") == "stars":
        pool = [r for r in repos.values()          # schon nach letztem Push sortiert
                if r["name"].lower() not in hide and (not r["fork"] or pc.get("include_forks", False))]
        # sorted() ist stabil: bei gleichen Sternen und gleicher Art bleibt "zuletzt bearbeitet zuerst".
        pool = sorted(pool, key=lambda r: (-(r.get("stars") or 0), bool(r["fork"])))
        return [card(r) for r in pool[: pc.get("max", 6)]]

    chosen, seen = [], set()
    for p in pc.get("pinned", []):
        r = repos.get(p["repo"])
        if not r:
            print(f"übersprungen (nicht öffentlich/gefunden): {p['repo']}")
            continue
        chosen.append(card(r))
        seen.add(r["name"].lower())
    if pc.get("auto", True):
        for r in repos.values():          # schon nach letztem Push sortiert
            if r["name"].lower() in seen or r["name"].lower() in hide:
                continue
            if r["fork"] and not pc.get("include_forks", False):
                continue
            chosen.append(card(r))
            seen.add(r["name"].lower())
    return chosen[: pc.get("max", 6)]


# ------------------------------------------------------------------ Stil
BG = "#050505"
WHITE = "#f2f2f2"
GREY = "#bdbdbd"
DIM = "#6e6e6e"
GOLD = "#ffc85a"
CWE = 0.5859          # Zeichenbreite Cascadia Mono in em

COLOR = {"w": WHITE, "g": GOLD, "d": GREY, "R": WHITE}


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def fnum(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def read(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as fh:
        return fh.read()


FONT_REG = read("font_regular.b64")
FONT_BOLD = read("font_bold.b64")


def font_css(bold=True, regular=True):
    css = ""
    if regular:
        css += f"@font-face{{font-family:'VM';src:url(data:font/woff;base64,{FONT_REG}) format('woff');font-weight:400}}"
    if bold:
        css += f"@font-face{{font-family:'VMB';src:url(data:font/woff;base64,{FONT_BOLD}) format('woff');font-weight:700}}"
    return css


def svg_open(w, h, title, css):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{esc(title)}"><title>{esc(title)}</title>'
            f"<style>{css}"
            "text{font-family:'VM',Consolas,monospace;white-space:pre}"
            ".b{font-family:'VMB','VM',Consolas,monospace;font-weight:700}"
            "</style>")


GLOW_DEFS = (
    '<filter id="glow" x="-20%" y="-50%" width="140%" height="200%">'
    '<feGaussianBlur stdDeviation="2.2" result="b"/>'
    '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
    '<filter id="glowU" filterUnits="userSpaceOnUse" x="-50" y="-50" width="2000" height="1000">'
    '<feGaussianBlur stdDeviation="2.2" result="b"/>'
    '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
    '<filter id="glowS" x="-20%" y="-50%" width="140%" height="200%">'
    '<feGaussianBlur stdDeviation="1.1" result="b"/>'
    '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
)


def scanlines(w, h, rx):
    return (f'<pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse">'
            f'<rect width="4" height="1" fill="#fff" opacity="0.025"/></pattern>'
            f'<radialGradient id="vig" cx="50%" cy="50%" r="75%">'
            f'<stop offset="0.6" stop-color="#000" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="#000" stop-opacity="0.45"/></radialGradient>'), (
        f'<rect width="{w}" height="{h}" rx="{rx}" fill="url(#scan)"/>'
        f'<rect width="{w}" height="{h}" rx="{rx}" fill="url(#vig)"/>')


# ------------------------------------------------------------------ Dornenrahmen (wie Avatar-Rahmen)
def thorn_frame(x0, y0, x1, y1, seed, corner=46, density=0.32):
    rnd = random.Random(seed)
    pts = []
    step = 7

    def edge(ax, ay, bx, by):
        n = max(2, int(math.hypot(bx - ax, by - ay) / step))
        for i in range(n):
            t = i / n
            pts.append((ax + (bx - ax) * t, ay + (by - ay) * t, (by - ay), -(bx - ax)))

    edge(x0, y0, x1, y0); edge(x1, y0, x1, y1); edge(x1, y1, x0, y1); edge(x0, y1, x0, y0)
    # weiches Zittern quer zur Kante
    j, stem = 0.0, []
    for (x, y, nx, ny) in pts:
        l = math.hypot(nx, ny) or 1
        nx, ny = nx / l, ny / l
        j = j * 0.7 + rnd.uniform(-1.0, 1.0)
        stem.append((x + nx * j, y + ny * j, nx, ny))
    d_stem = "M" + " L".join(f"{fnum(x)} {fnum(y)}" for x, y, _, _ in stem) + " Z"

    def near_corner(x, y):
        return min(math.hypot(x - cx, y - cy) for cx, cy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))) < corner

    thorns = []
    # zweiter, verschlungener Strang mit Lücken
    seg = []
    for i, (x, y, nx, ny) in enumerate(stem):
        if rnd.random() < 0.12 and seg:
            if len(seg) > 2:
                thorns.append("M" + " L".join(seg))
            seg = []
        off = math.sin(i * 0.9 + seed) * 2.6
        seg.append(f"{fnum(x + nx * off)} {fnum(y + ny * off)}")
    if len(seg) > 2:
        thorns.append("M" + " L".join(seg))

    for (x, y, nx, ny) in stem:
        c = near_corner(x, y)
        if rnd.random() > (density * (2.6 if c else 1.0)):
            continue
        tx, ty = -ny, nx
        side = rnd.choice((-1, 1))
        ln = rnd.uniform(6, 20) if c else rnd.uniform(3, 9)
        lean = rnd.uniform(-0.9, 0.9)
        ex = x + side * nx * ln + tx * ln * lean
        ey = y + side * ny * ln + ty * ln * lean
        cx = x + side * nx * ln * 0.3 + tx * ln * (lean + rnd.uniform(-0.8, 0.8))
        cy = y + side * ny * ln * 0.3 + ty * ln * (lean + rnd.uniform(-0.8, 0.8))
        p = f"M{fnum(x)} {fnum(y)} Q{fnum(cx)} {fnum(cy)} {fnum(ex)} {fnum(ey)}"
        if c and rnd.random() < 0.45:      # Ranke einrollen
            r = ln * 0.35
            p += f" q{fnum(tx * r)} {fnum(ty * r)} {fnum(-side * nx * r)} {fnum(-side * ny * r)}"
        thorns.append(p)
    return d_stem, " ".join(thorns)


def spark_on(path_d, length, dur, delay=0.0, width=1.6, cls="sp"):
    """Goldener Lichtpunkt, der eine Linie entlangläuft (stroke-dashoffset)."""
    return (f'<path d="{path_d}" fill="none" stroke="{GOLD}" stroke-width="{width}" stroke-linecap="round" '
            f'pathLength="1000" stroke-dasharray="{length} {1000 - length}" filter="url(#glowU)" '
            f'style="animation:{cls} {dur}s linear {-delay}s infinite"/>')


SPARK_CSS = "@keyframes sp{from{stroke-dashoffset:1000}to{stroke-dashoffset:0}}"


# ------------------------------------------------------------------ SMIL-Helfer
def discrete(attr, pairs, T):
    """pairs: [(sekunde, wert)] -> <animate calcMode=discrete> über den ganzen Zyklus T."""
    pairs = sorted(pairs)
    if pairs[0][0] > 0:
        pairs.insert(0, (0.0, pairs[0][1]))
    kt = ";".join(fnum(min(t / T, 1)) if i else "0" for i, (t, _) in enumerate(pairs))
    vals = ";".join(str(v) for _, v in pairs)
    return (f'<animate attributeName="{attr}" calcMode="discrete" dur="{T}s" repeatCount="indefinite" '
            f'keyTimes="{kt}" values="{vals}"/>')


# ------------------------------------------------------------------ Header
def build_header(d):
    W, H = 900, 320
    rnd = random.Random(7)
    T = 30.0                       # Zyklus der Terminal-Seiten
    parts, defs, css = [], [GLOW_DEFS], [SPARK_CSS]

    # --- Hex-Regen
    fs, lh = 10, 11
    cw = fs * CWE
    rows = 30
    tile = rows * lh                # 330
    periods = (110, 165, 330)
    for p in periods:
        defs.append(f'<linearGradient id="rg{p}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="{p}" spreadMethod="repeat">'
                    f'<stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                    f'<stop offset="0.7" stop-color="#fff" stop-opacity="0.16"/>'
                    f'<stop offset="0.96" stop-color="#fff" stop-opacity="0.55"/>'
                    f'<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    defs.append('<radialGradient id="rmk" cx="0.3" cy="0.45" r="0.55">'
                '<stop offset="0" stop-color="#000"/><stop offset="0.75" stop-color="#555"/>'
                '<stop offset="1" stop-color="#fff"/></radialGradient>'
                '<radialGradient id="rmo" cx="0.5" cy="0.5" r="0.5">'
                '<stop offset="0" stop-color="#000" stop-opacity="0.92"/><stop offset="0.7" stop-color="#000" stop-opacity="0.6"/>'
                '<stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>'
                f'<mask id="rainmask"><rect width="{W}" height="{H}" fill="url(#rmk)"/>'
                f'<ellipse cx="740" cy="165" rx="190" ry="170" fill="url(#rmo)"/></mask>')
    css.append(f"@keyframes rain{{from{{transform:translateY(-{tile}px)}}to{{transform:translateY(0)}}}}")
    rain = []
    cols = int(W / cw)
    HEX = "0123456789ABCDEF"
    for c in range(cols):
        if rnd.random() > 0.42:
            continue
        xs, ys, chs = [], [], []
        col_chars = [rnd.choice(HEX) if rnd.random() < 0.72 else " " for _ in range(rows)]
        for rep in range(2):
            for r, ch in enumerate(col_chars):
                if ch == " ":
                    continue
                xs.append(fnum(c * cw)); ys.append(fnum((rep * rows + r) * lh)); chs.append(ch)
        dur = rnd.choice((10, 13, 16, 20))
        rain.append(f'<g style="animation:rain {dur}s linear {-rnd.uniform(0, dur):.2f}s infinite">'
                    f'<text x="{" ".join(xs)}" y="{" ".join(ys)}" font-size="{fs}" fill="url(#rg{rnd.choice(periods)})" '
                    f'opacity="{rnd.uniform(0.45, 0.95):.2f}">{"".join(chs)}</text></g>')
    parts.append(f'<g mask="url(#rainmask)">{"".join(rain)}</g>')

    # --- Gitterboden
    hy = 236
    vpx = 450
    grid = []
    defs.append(f'<linearGradient id="gf" x1="0" y1="{hy}" x2="0" y2="{H}" gradientUnits="userSpaceOnUse">'
                '<stop offset="0" stop-color="#000"/><stop offset="1" stop-color="#fff"/></linearGradient>'
                f'<mask id="gridmask"><rect y="{hy}" width="{W}" height="{H - hy}" fill="url(#gf)"/></mask>')
    for i in range(-14, 15):
        grid.append(f'<line x1="{vpx + i * 16}" y1="{hy}" x2="{vpx + i * 150}" y2="{H + 40}"/>')
    K, zmin, zmax, n = 60.0, 0.6, 9.0, 9
    gdur = 6.0
    ys = [hy + K / (zmax - s / 24 * (zmax - zmin)) for s in range(25)]
    yvals = ";".join(fnum(y) for y in ys)
    for k in range(n):
        delay = -gdur * k / n
        grid.append(f'<line x1="0" x2="{W}" y1="{hy}" y2="{hy}">'
                    f'<animate attributeName="y1" values="{yvals}" dur="{gdur}s" begin="{fnum(delay)}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="y2" values="{yvals}" dur="{gdur}s" begin="{fnum(delay)}s" repeatCount="indefinite"/></line>')
    parts.append(f'<g mask="url(#gridmask)" stroke="#fff" stroke-opacity="0.22" stroke-width="1">{"".join(grid)}</g>')

    # --- ASCII-Objekt (rechts)
    obj = json.loads(read("ascii_object.json"))
    ofs = 10.5
    ocw, olh = ofs * CWE, ofs * obj["ch"]
    ox, oy = 598, 30
    nfr = len(obj["frames"])
    odur = 12.0
    css.append(f"@keyframes fr{{0%{{visibility:visible}}{100 / nfr:.4f}%,100%{{visibility:hidden}}}}"
               f".fr{{visibility:hidden;animation:fr {odur}s step-end infinite}}")
    layers = {"dim": [], "bright": [], "gold": []}
    for k, fr in enumerate(obj["frames"]):
        delay = k * odur / nfr - odur
        for key in layers:
            lines = "".join(
                f'<tspan x="{ox}" y="{fnum(oy + (r + 1) * olh)}">{esc(line)}</tspan>'
                for r, line in enumerate(fr[key]) if line.strip())
            layers[key].append(f'<text class="fr" style="animation-delay:{delay:.3f}s">{lines}</text>')
    parts.append(f'<g font-size="{ofs}" fill="#777">{"".join(layers["dim"])}</g>')
    parts.append(f'<g font-size="{ofs}" fill="{WHITE}">{"".join(layers["bright"])}</g>')
    parts.append(f'<g font-size="{ofs}" fill="{GOLD}" filter="url(#glowS)">{"".join(layers["gold"])}</g>')

    # --- Terminal
    tfs, tlh = 17, 27
    tcw = tfs * CWE
    tx, ty = 36, 74
    prompt = [("┌──(", GREY), ("vpex", GOLD), ("@", GREY), ("void", WHITE), (")-[~/dev]", GREY)]

    def spans(segs, x, y, size, bold=True, redact_h=None):
        out, cx = [], x
        cls = ' class="b"' if bold else ""
        for text, col in segs:
            if col == "R":
                out.append(f'<rect x="{fnum(cx)}" y="{fnum(y - size * 0.82)}" width="{fnum(len(text) * size * CWE)}" '
                           f'height="{fnum(size * 1.02)}" fill="{WHITE}" filter="url(#glowS)"/>')
            else:
                c = COLOR.get(col, col)
                gl = ' filter="url(#glowS)"' if c == GOLD else ""
                out.append(f'<text{cls} x="{fnum(cx)}" y="{fnum(y)}" font-size="{size}" fill="{c}"{gl}>{esc(text)}</text>')
            cx += len(text) * size * CWE
        return "".join(out)

    term = [spans(prompt, tx, ty, tfs)]
    term.append(spans([("└─$ ", GREY)], tx, ty + tlh, tfs))
    pages = header_pages(d["public_names"])
    page_len = T / len(pages)
    cmd_x = tx + 4 * tcw
    cursor_x = []      # (t, x)
    for pi, (cmd, out_lines) in enumerate(pages):
        t0 = pi * page_len
        t_end = t0 + page_len - 0.35
        # Befehl tippen
        type_start = t0 + 0.6
        cps = 0.085
        cid = f"c{pi}"
        widths = [(0.0, 0)]
        for i in range(len(cmd) + 1):
            widths.append((type_start + i * cps, fnum(i * tcw)))
        widths.append((t_end, 0))
        defs.append(f'<clipPath id="{cid}"><rect x="{fnum(cmd_x)}" y="{ty + tlh - 22}" height="30" width="0">'
                    f'{discrete("width", widths, T)}</rect></clipPath>')
        term.append(f'<g clip-path="url(#{cid})">{spans([(cmd, WHITE)], cmd_x, ty + tlh, tfs)}</g>')
        typed_end = type_start + len(cmd) * cps
        for i in range(len(cmd) + 1):
            cursor_x.append((type_start + i * cps, fnum(cmd_x + i * tcw)))
        cursor_x.append((t_end, fnum(cmd_x)))
        # Ausgabe Zeile für Zeile
        oy0 = ty + tlh * 2 + 10
        for li, segs in enumerate(out_lines):
            n_chars = sum(len(s) for s, _ in segs)
            ls = typed_end + 0.45 + li * 0.5
            lid = f"o{pi}_{li}"
            ow = [(0.0, 0)]
            steps = 12
            for s in range(steps + 1):
                ow.append((ls + s * 0.02 * n_chars / steps, fnum(n_chars * tcw * s / steps + 4)))
            ow.append((t_end, 0))
            y = oy0 + li * tlh
            defs.append(f'<clipPath id="{lid}"><rect x="{tx - 2}" y="{y - 22}" height="30" width="0">'
                        f'{discrete("width", ow, T)}</rect></clipPath>')
            term.append(f'<g clip-path="url(#{lid})">{spans(segs, tx, y, tfs)}</g>')
    # Cursor
    css.append("@keyframes blink{0%,49%{opacity:1}50%,100%{opacity:0}}")
    term.append(f'<g style="animation:blink 1.06s step-end infinite"><rect y="{ty + tlh - 15}" width="{fnum(tcw)}" height="19" '
                f'fill="{GOLD}" filter="url(#glowS)" x="{fnum(cmd_x)}">{discrete("x", cursor_x, T)}</rect></g>')
    # Fußzeile Terminal
    term.append(spans([("> repos: private by design. some escaped.", DIM)], tx, ty + tlh * 6 + 8, 12, bold=False))
    parts.append("".join(term))

    # --- Kopfzeile rechts, 開発
    build = d["build"]
    parts.append(f'<text x="{W - 34}" y="40" font-size="11.5" fill="#9a9a9a" text-anchor="end">v0.x-dev  //  build {build}</text>')
    kai = json.loads(read("kaihatsu.json"))
    ks = 27
    parts.append(f'<g filter="url(#glowS)"><path d="{kai["d"]}" fill="{WHITE}" '
                 f'transform="translate({fnum(W - 36 - kai["advance"] * ks)} {H - 58}) scale({ks})"/></g>')

    # --- Dornenrahmen + Funke
    stem, thorns = thorn_frame(10, 10, W - 10, H - 10, seed=11)
    parts.append(f'<g fill="none" stroke="#fff" stroke-linecap="round" filter="url(#glowS)">'
                 f'<path d="{stem}" stroke-width="1.15" stroke-opacity="0.9"/>'
                 f'<path d="{thorns}" stroke-width="0.85" stroke-opacity="0.75"/></g>')
    parts.append(spark_on(stem, 26, 16))
    parts.append(spark_on(stem, 14, 16, delay=8))

    sdefs, soverlay = scanlines(W, H, 14)
    defs.append(sdefs)
    defs.append(f'<clipPath id="round"><rect width="{W}" height="{H}" rx="14"/></clipPath>')
    svg = (svg_open(W, H, "VpexZ — dev / tinkerer / night shift", font_css() + "".join(css))
           + f'<defs>{"".join(defs)}</defs><g clip-path="url(#round)"><rect width="{W}" height="{H}" fill="{BG}"/>'
           + "".join(parts) + soverlay + "</g></svg>")
    return svg


# ------------------------------------------------------------------ Projektkarte
def wrap(text, n):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) > n:
            lines.append(cur); cur = w
        else:
            cur = f"{cur} {w}" if cur else w
    if cur:
        lines.append(cur)
    return lines


def ago(iso):
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    days = (dt.datetime.now(dt.timezone.utc) - t).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 31:
        return f"{days}d ago"
    if days < 365:
        return f"{days // 30}mo ago"
    return f"{days // 365}y ago"


def build_card(p, idx):
    W, H = 440, 176
    css = [SPARK_CSS]
    parts = []
    name = p["name"]
    parts.append(f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="{BG}" stroke="#262626"/>')
    # Gold-Ecken
    b = 14
    ec = []
    for (x, y, sx, sy) in ((8, 8, 1, 1), (W - 8, 8, -1, 1), (W - 8, H - 8, -1, -1), (8, H - 8, 1, -1)):
        ec.append(f"M{x} {y + sy * b} L{x} {y} L{x + sx * b} {y}")
    parts.append(f'<path d="{" ".join(ec)}" fill="none" stroke="{GOLD}" stroke-width="1.4" stroke-opacity="0.85"/>')
    # Kopf
    parts.append(f'<text x="24" y="40" font-size="12" fill="{DIM}">~/</text>')
    nfs = min(18.0, 250 / max(1, len(name)) / CWE)       # lange Namen kleiner setzen
    parts.append(f'<text class="b" x="{fnum(24 + 2 * 12 * CWE)}" y="40" font-size="{fnum(nfs)}" fill="{GOLD}">{esc(name)}</text>')
    # Badge ehrlich halten: eigene Angabe > Fork-Hinweis > eigenes Projekt
    tag = p.get("badge") or ("fork" if p.get("fork") else "own project")
    tw = len(tag) * 10.5 * CWE + 14
    parts.append(f'<rect x="{fnum(W - 24 - tw)}" y="25" width="{fnum(tw)}" height="20" rx="10" fill="none" stroke="#3a3a3a"/>'
                 f'<text x="{fnum(W - 24 - tw / 2)}" y="39" font-size="10.5" fill="{GREY}" text-anchor="middle">{esc(tag)}</text>')
    # Beschreibung
    lines = wrap(p["tagline"], 56)
    if len(lines) > 3:
        lines = lines[:3]
        lines[2] = lines[2][:53].rstrip() + "…"
    for i, line in enumerate(lines):
        parts.append(f'<text x="24" y="{72 + i * 19}" font-size="12.5" fill="{WHITE}" fill-opacity="0.92">{esc(line)}</text>')
    # Fußzeile
    y = H - 26
    x = 24
    lang, lcol = p.get("lang") or "—", p.get("lang_color") or GREY
    parts.append(f'<circle cx="{x + 5}" cy="{y - 4}" r="5" fill="{lcol}"/>')
    x += 16
    foot = [(lang, GREY)]
    if p.get("stars"):
        foot.append((f"★ {p['stars']}", GOLD))
    if p.get("meta"):
        foot.append((p["meta"], DIM))
    foot.append((f"updated {ago(p['pushed'])}", DIM))
    # Fußzeile darf nicht über den Rand laufen: zuerst die Meta-Angabe opfern
    def foot_len(items):
        return sum(len(t) for t, _ in items) + 3 * (len(items) - 1)
    while foot_len(foot) > 56 and len(foot) > 2:
        foot.pop(-2)
    for i, (t, c) in enumerate(foot):
        if i:
            parts.append(f'<text x="{fnum(x)}" y="{y}" font-size="11" fill="#444">·</text>')
            x += 2 * 11 * CWE
        parts.append(f'<text x="{fnum(x)}" y="{y}" font-size="11" fill="{c}">{esc(t)}</text>')
        x += (len(t) + 1) * 11 * CWE
    # Funke am Rand
    border = f"M12.5 0.5 H{W - 12.5} A12 12 0 0 1 {W - 0.5} 12.5 V{H - 12.5} A12 12 0 0 1 {W - 12.5} {H - 0.5} H12.5 A12 12 0 0 1 0.5 {H - 12.5} V12.5 A12 12 0 0 1 12.5 0.5 Z"
    parts.append(spark_on(border, 60, 11 + idx * 2.5, delay=idx * 4, width=1.5))
    return (svg_open(W, H, f"{name} — {p['tagline']}", font_css() + "".join(css))
            + f"<defs>{GLOW_DEFS}</defs>" + "".join(parts) + "</svg>")


# ------------------------------------------------------------------ Stack
def build_stack():
    W = 900
    lh = 30
    fs = 14
    cw = fs * CWE
    x_start, x_max = 28 + 15 * cw, W - 28
    rows = []                         # (label oder None, [Wörter]) – lange Zeilen umbrechen
    for label, words in STACK:
        cur, x = [], x_start
        for w in words:
            if cur and x + len(w) * cw > x_max:
                rows.append((label, cur)); label, cur, x = None, [], x_start
            cur.append(w); x += (len(w) + 3) * cw
        rows.append((label, cur))
    H = 78 + len(rows) * lh + 26
    css = [SPARK_CSS]
    parts = [f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="{BG}" stroke="#262626"/>']
    parts.append(f'<text class="b" x="28" y="40" font-size="{fs}" fill="{GREY}">└─$ <tspan fill="{WHITE}">tree ~/stack -L 2</tspan></text>')
    items = []
    last_label = max((k for k, (lb, _) in enumerate(rows) if lb), default=0)
    for r, (label, words) in enumerate(rows):
        y = 80 + r * lh
        if label:
            branch = "└── " if r == last_label else "├── "
        else:
            branch = "    " if r > last_label else "│   "
        parts.append(f'<text x="28" y="{y}" font-size="{fs}" fill="#4a4a4a">{branch}</text>')
        if label:
            parts.append(f'<text class="b" x="{fnum(28 + 4 * cw)}" y="{y}" font-size="{fs}" fill="{GOLD}">{esc(label)}</text>')
        x = 28 + 15 * cw
        for w in words:
            items.append((x, y, w))
            x += (len(w) + 3) * cw
    rnd = random.Random(3)
    order = list(range(len(items)))
    rnd.shuffle(order)
    step = 1.6
    period = step * len(items)
    pct = 100 * step / period
    css.append(f"@keyframes hl{{0%{{fill:{GOLD};filter:url(#glowS)}}{pct * 1.4:.3f}%,100%{{fill:{WHITE};filter:none}}}}"
               f"@keyframes in{{from{{opacity:0}}to{{opacity:1}}}}")
    for k, i in enumerate(order):
        x, y, w = items[i]
        parts.append(f'<g style="opacity:0;animation:in .4s ease-out {0.15 + i * 0.05:.2f}s forwards">'
                     f'<text x="{fnum(x)}" y="{y}" font-size="{fs}" fill="{WHITE}" '
                     f'style="animation:hl {period:.1f}s linear {k * step - period:.1f}s infinite">{esc(w)}</text></g>')
    # Trennlinie mit Funke
    ly = H - 22
    line = f"M28 {ly} H{W - 28}"
    parts.append(f'<path d="{line}" stroke="#222" stroke-width="1"/>')
    parts.append(spark_on(line, 90, 9, width=1.2))
    return (svg_open(W, H, "Stack: " + ", ".join(w for _, ws in STACK for w in ws), font_css() + "".join(css))
            + f"<defs>{GLOW_DEFS}</defs>" + "".join(parts) + "</svg>")


# ------------------------------------------------------------------ Aktivität
def streaks(days):
    longest = cur = 0
    for c in days:
        cur = cur + 1 if c["count"] > 0 else 0
        longest = max(longest, cur)
    # aktueller Streak: heute darf noch 0 sein
    cur = 0
    seq = list(reversed(days))
    if seq and seq[0]["count"] == 0:
        seq = seq[1:]
    for c in seq:
        if c["count"] > 0:
            cur += 1
        else:
            break
    return cur, longest


LEVEL = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


def build_activity(d):
    W, H = 900, 250
    css = [SPARK_CSS]
    parts = [f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="{BG}" stroke="#262626"/>']
    parts.append(f'<text class="b" x="28" y="40" font-size="14" fill="{GREY}">└─$ <tspan fill="{WHITE}">vpex --activity --last 365d</tspan></text>')
    weeks = d["weeks"]
    x0, y0, sx, sy = 30, 92, 10.6, 16
    fs = 11
    cols = {0: "#262626", 1: "#5c5c5c", 2: "#9a9a9a", 3: "#ececec", 4: GOLD}
    cells = {k: [] for k in cols}
    month_seen = set()
    for wi, wk in enumerate(weeks):
        for day in wk:
            lv = LEVEL.get(day["level"], 0)
            ch = "·" if lv == 0 else "0123456789ABCDEF"[min(day["count"], 15)]
            cells[lv].append((fnum(x0 + wi * sx), fnum(y0 + day["weekday"] * sy), ch))
            dte = dt.date.fromisoformat(day["date"])
            if dte.day <= 7 and day["weekday"] == 0 and (dte.year, dte.month) not in month_seen:
                month_seen.add((dte.year, dte.month))
                parts.append(f'<text x="{fnum(x0 + wi * sx)}" y="{y0 - 18}" font-size="10" fill="{DIM}">{dte.strftime("%b").lower()}</text>')
    for lv, lst in cells.items():
        if not lst:
            continue
        xs = " ".join(c[0] for c in lst); ys = " ".join(c[1] for c in lst); chs = "".join(c[2] for c in lst)
        gl = ' filter="url(#glowS)"' if lv == 4 else ""
        parts.append(f'<text x="{xs}" y="{ys}" font-size="{fs}" fill="{cols[lv]}"{gl}>{chs}</text>')
    gw = len(weeks) * sx
    # Scan-Strahl
    css.append(f"@keyframes beam{{from{{transform:translateX(-60px)}}to{{transform:translateX({fnum(gw + 20)}px)}}}}")
    parts.append(f'<defs><linearGradient id="bm" x1="0" x2="1"><stop offset="0" stop-color="{GOLD}" stop-opacity="0"/>'
                 f'<stop offset="0.8" stop-color="{GOLD}" stop-opacity="0.16"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0.5"/></linearGradient></defs>'
                 f'<g style="animation:beam 9s cubic-bezier(.45,0,.55,1) infinite"><rect x="{x0 - 10}" y="{y0 - 14}" width="48" height="{7 * sy + 4}" fill="url(#bm)"/></g>')
    # heute markieren
    if weeks:
        last = weeks[-1][-1]
        tx_, ty_ = x0 + (len(weeks) - 1) * sx, y0 + last["weekday"] * sy
        css.append("@keyframes pulse{0%,100%{opacity:.25}50%{opacity:1}}")
        parts.append(f'<rect x="{fnum(tx_ - 2.5)}" y="{fnum(ty_ - 10.5)}" width="11.5" height="14" rx="2" fill="none" stroke="{GOLD}" '
                     f'style="animation:pulse 2.4s ease-in-out infinite"/>')
    # Legende
    ly = y0 + 7 * sy + 12
    parts.append(f'<text x="{x0}" y="{ly}" font-size="10" fill="{DIM}">less</text>')
    lx = x0 + 5 * 10 * CWE
    for lv in range(5):
        parts.append(f'<text x="{fnum(lx + lv * 12)}" y="{ly}" font-size="11" fill="{cols[lv]}">{"·" if lv == 0 else "37BF"[lv - 1]}</text>')
    parts.append(f'<text x="{fnum(lx + 5 * 12 + 4)}" y="{ly}" font-size="10" fill="{DIM}">more</text>')

    # Kennzahlen rechts
    sx0 = 655
    flat = [dd for wk in weeks for dd in wk]
    cur, longest = streaks(flat)
    best = max(flat, key=lambda z: z["count"]) if flat else {"count": 0, "date": dt.date.today().isoformat()}
    week_sum = sum(z["count"] for z in flat[-7:])
    bd = dt.date.fromisoformat(best["date"])
    stats = [
        ("contributions", f"{d['total']:,}".replace(",", "."), True),
        ("last 7 days", str(week_sum), False),
        ("current streak", f"{cur} day{'s' if cur != 1 else ''}", False),
        ("longest streak", f"{longest} days", False),
        ("best day", f"{best['count']} · {bd.strftime('%b %d').lower()}", False),
        ("online since", d["since"], False),
    ]
    parts.append(f'<line x1="{sx0 - 22}" y1="66" x2="{sx0 - 22}" y2="{H - 46}" stroke="#222"/>')
    for i, (k, v, hi) in enumerate(stats):
        y = 78 + i * 23
        parts.append(f'<text x="{sx0}" y="{y}" font-size="12" fill="{DIM}">{esc(k)}</text>')
        col = GOLD if hi else WHITE
        gl = ' filter="url(#glowS)"' if hi else ""
        parts.append(f'<text class="b" x="{W - 30}" y="{y}" font-size="{14 if hi else 12.5}" fill="{col}" text-anchor="end"{gl}>{esc(v)}</text>')
    parts.append(f'<text x="28" y="{H - 18}" font-size="10" fill="#4f4f4f">last sync {d["synced"]} utc · auto-refreshed daily · private work shown as anonymous contributions</text>')
    return (svg_open(W, H, f"Activity: {d['total']} contributions in the last year", font_css() + "".join(css))
            + f"<defs>{GLOW_DEFS}</defs>" + "".join(parts) + "</svg>")


# ------------------------------------------------------------------ Footer
def build_footer():
    W, H = 900, 64
    css = [SPARK_CSS]
    y = 32
    gap = 118
    rnd = random.Random(9)
    stems, thorns = [], []
    for (a, b) in ((30, W / 2 - gap), (W / 2 + gap, W - 30)):
        pts, j, x = [], 0.0, a
        while x <= b:
            j = j * 0.7 + rnd.uniform(-0.8, 0.8)
            pts.append((x, y + j))
            x += 6
        stems.append("M" + " L".join(f"{fnum(px)} {fnum(py)}" for px, py in pts))
        for px, py in pts:
            edge = min(px - a, b - px)
            if rnd.random() < (0.55 if edge < 60 else 0.22):
                side = rnd.choice((-1, 1)); ln = rnd.uniform(3, 7) * (1.8 if edge < 60 else 1); lean = rnd.uniform(-1, 1)
                thorns.append(f"M{fnum(px)} {fnum(py)} Q{fnum(px + lean * ln * 0.5)} {fnum(py + side * ln * 0.5)} "
                              f"{fnum(px + lean * ln)} {fnum(py + side * ln)}")
    parts = [
        f'<g fill="none" stroke="#fff" stroke-linecap="round" filter="url(#glowU)">'
        f'<path d="{" ".join(stems)}" stroke-opacity="0.85" stroke-width="1"/>'
        f'<path d="{" ".join(thorns)}" stroke-opacity="0.6" stroke-width="0.8"/></g>',
        f'<text class="b" x="{W / 2}" y="{y + 5}" font-size="13" fill="{GREY}" text-anchor="middle">[ <tspan fill="{GOLD}">vpex</tspan> // void ]  EOF</text>',
        spark_on(f"M{W / 2 - gap} {y} H30", 110, 7, width=1.3),
        spark_on(f"M{W / 2 + gap} {y} H{W - 30}", 110, 7, width=1.3),
    ]
    return (svg_open(W, H, "end of transmission", font_css() + "".join(css))
            + f"<defs>{GLOW_DEFS}</defs>" + "".join(parts) + "</svg>")


# ------------------------------------------------------------------ Support-Knopf (profile.json -> support)
def build_support(sc):
    W, H = 560, 72
    cmd = sc.get("command", "buy-me-a-coffee")
    arg = sc.get("arg", "")
    note = sc.get("note", "")
    css = [SPARK_CSS,
           "@keyframes st{0%{opacity:0;transform:translateY(3px)}40%{opacity:.9}100%{opacity:0;transform:translateY(-7px)}}"
           "@keyframes ar{0%,100%{transform:translateX(0)}50%{transform:translateX(4px)}}"
           "@keyframes cur{0%,49%{opacity:1}50%,100%{opacity:0}}"]
    parts = [f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="{BG}" stroke="#2e2a20"/>']
    b = 12
    ec = []
    for (x, y, sx, sy) in ((7, 7, 1, 1), (W - 7, 7, -1, 1), (W - 7, H - 7, -1, -1), (7, H - 7, 1, -1)):
        ec.append(f"M{x} {y + sy * b} L{x} {y} L{x + sx * b} {y}")
    parts.append(f'<path d="{" ".join(ec)}" fill="none" stroke="{GOLD}" stroke-width="1.4" stroke-opacity="0.85"/>')
    # Tasse mit Dampf
    cx, cy = 34, 44
    parts.append(f'<g fill="none" stroke="{GOLD}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" filter="url(#glowS)">'
                 f'<path d="M{cx - 11} {cy - 10} H{cx + 9} V{cy + 2} A8 8 0 0 1 {cx + 1} {cy + 10} H{cx - 3} A8 8 0 0 1 {cx - 11} {cy + 2} Z"/>'
                 f'<path d="M{cx + 9} {cy - 6} H{cx + 12} A4 4 0 0 1 {cx + 12} {cy + 2} H{cx + 9}"/>'
                 f'<path d="M{cx - 14} {cy + 14} H{cx + 12}" stroke-opacity="0.6"/></g>')
    for k, dx in enumerate((-6, -1, 4)):
        parts.append(f'<path d="M{cx + dx} {cy - 15} q-2 -3 0 -6 q2 -3 0 -6" fill="none" stroke="{WHITE}" stroke-width="1.2" '
                     f'stroke-linecap="round" style="opacity:0;animation:st 2.4s ease-out {k * 0.8:.1f}s infinite"/>')
    # Befehl
    x = 66
    fs = 15
    parts.append(f'<text class="b" x="{x}" y="33" font-size="{fs}">'
                 f'<tspan fill="{GREY}">└─$ </tspan><tspan fill="{GOLD}">{esc(cmd)}</tspan>'
                 + (f'<tspan fill="{WHITE}"> {esc(arg)}</tspan>' if arg else "") + '</text>')
    cur_x = x + (4 + len(cmd) + (len(arg) + 1 if arg else 0)) * fs * CWE + 3
    parts.append(f'<rect x="{fnum(cur_x)}" y="21" width="{fnum(fs * CWE)}" height="15" fill="{GOLD}" '
                 f'style="animation:cur 1.1s steps(1) infinite"/>')
    if note:
        parts.append(f'<text x="{x}" y="55" font-size="11.5" fill="{DIM}">{esc(note)}</text>')
    # Pfeil rechts
    parts.append(f'<g style="animation:ar 1.6s ease-in-out infinite"><text class="b" x="{W - 30}" y="46" font-size="28" '
                 f'fill="{GOLD}" text-anchor="end">→</text></g>')
    border = f"M12.5 0.5 H{W - 12.5} A12 12 0 0 1 {W - 0.5} 12.5 V{H - 12.5} A12 12 0 0 1 {W - 12.5} {H - 0.5} H12.5 A12 12 0 0 1 0.5 {H - 12.5} V12.5 A12 12 0 0 1 12.5 0.5 Z"
    parts.append(spark_on(border, 70, 8, width=1.5))
    title = f"{cmd} {arg}".strip() + (f" — {note}" if note else "")
    return (svg_open(W, H, title, font_css() + "".join(css))
            + f"<defs>{GLOW_DEFS}</defs>" + "".join(parts) + "</svg>")


# ------------------------------------------------------------------ Daten
QUERY = """
query($login:String!){ user(login:$login){ createdAt
  contributionsCollection{ contributionCalendar{ totalContributions
    weeks{ contributionDays{ date contributionCount contributionLevel weekday } } } }
  repositories(first:50, privacy:PUBLIC, ownerAffiliations:OWNER, orderBy:{field:PUSHED_AT,direction:DESC}){
    nodes{ name description stargazerCount pushedAt isFork parent{ nameWithOwner }
      primaryLanguage{ name color }
      languages(first:1, orderBy:{field:SIZE,direction:DESC}){ nodes{ name color } }
      latestRelease{ tagName } } } } }
"""


def token():
    t = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if t:
        return t
    return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()


def fetch():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {token()}", "Content-Type": "application/json",
                 "User-Agent": "profile-readme-builder"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)
    if "errors" in res:
        raise SystemExit(f"GraphQL-Fehler: {res['errors']}")
    return res["data"]["user"]


def normalize(u):
    cal = u["contributionsCollection"]["contributionCalendar"]
    weeks = [[{"date": x["date"], "count": x["contributionCount"], "level": x["contributionLevel"], "weekday": x["weekday"]}
              for x in w["contributionDays"]] for w in cal["weeks"]]
    repos = {}
    for r in u["repositories"]["nodes"]:
        lang = r["primaryLanguage"] or (r["languages"]["nodes"][0] if r["languages"]["nodes"] else None)
        repos[r["name"]] = {"name": r["name"], "description": r["description"] or "", "stars": r["stargazerCount"],
                            "pushed": r["pushedAt"], "lang": lang["name"] if lang else None,
                            "lang_color": lang["color"] if lang else None,
                            "release": (r["latestRelease"] or {}).get("tagName"),
                            "fork": r["isFork"], "parent": (r["parent"] or {}).get("nameWithOwner")}
    now = dt.datetime.now(dt.timezone.utc)
    return {
        "total": cal["totalContributions"], "weeks": weeks, "repos": repos,
        "public_names": list(repos.keys()), "since": u["createdAt"][:4],
        "synced": now.strftime("%Y-%m-%d %H:%M"),
        "build": (os.environ.get("GITHUB_SHA") or hashlib.sha1(now.strftime("%Y%m%d").encode()).hexdigest())[:7],
    }


def main():
    offline = "--offline" in sys.argv
    sample = os.path.join(DATA, "sample.json")
    if offline:
        with open(sample, encoding="utf-8") as fh:
            d = json.load(fh)
    else:
        d = normalize(fetch())
        if "--save-sample" in sys.argv:
            with open(sample, "w", encoding="utf-8") as fh:
                json.dump(d, fh)
    os.makedirs(OUT, exist_ok=True)
    cards = select_projects(d["repos"])
    keep = set()
    for i, card in enumerate(cards):
        fn = f"card-{card['name']}.svg"
        keep.add(fn)
        write(fn, build_card(card, i))
    for fn in os.listdir(OUT):            # Karten von Projekten, die nicht mehr gezeigt werden
        if fn.startswith("card-") and fn not in keep:
            os.remove(os.path.join(OUT, fn))
            print(f"entfernt: {fn}")
    # Header nennt zuerst die Projekte mit Karte, dann weitere öffentliche (ohne versteckte)
    hide = {h.lower() for h in CFG.get("projects", {}).get("hide", [])}
    names = [c["name"] for c in cards]
    names += [n for n in d["public_names"] if n not in names and n.lower() not in hide]
    d["public_names"] = names
    write("header.svg", build_header(d))
    write("stack.svg", build_stack())
    write("activity.svg", build_activity(d))
    write("footer.svg", build_footer())
    support = CFG.get("support") or {}
    if support.get("url"):
        write("support.svg", build_support(support))
    elif os.path.exists(os.path.join(OUT, "support.svg")):
        os.remove(os.path.join(OUT, "support.svg"))
        print("entfernt: support.svg")
    write_readme(cards, support)


def write_readme(cards, support=None):
    def img(c):
        alt = esc(f"{c['name']} — {c['tagline']}")
        return (f'<a href="https://github.com/{LOGIN}/{c["name"]}"><img src="./assets/card-{c["name"]}.svg" '
                f'width="49%" alt="{alt}"/></a>')
    rows = [cards[k:k + 2] for k in range(0, len(cards), 2)]
    block = "\n".join("\n".join(img(c) for c in row) for row in rows)
    with open(os.path.join(HERE, "README.template.md"), encoding="utf-8") as fh:
        tpl = fh.read()
    sup = ""
    if support and support.get("url"):
        alt = esc((f"{support.get('command', '')} {support.get('arg', '')}".strip() + " — " + support.get("note", "")).strip(" —"))
        sup = f'<a href="{esc(support["url"])}"><img src="./assets/support.svg" width="62%" alt="{alt}"/></a>'
    out = (tpl.replace("{{cards}}", block)
              .replace("{{support}}", sup)
              .replace("{{name}}", esc(NAME))
              .replace("{{stack_alt}}", esc(" · ".join(", ".join(ws) for _, ws in STACK)))
              .replace("{{motto}}", esc(" ".join(CFG.get("motto", [])).replace("*", ""))))
    with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(out)
    print("README.md: neu geschrieben")


def write(name, svg):
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(svg)
    print(f"{name}: {len(svg.encode()) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
