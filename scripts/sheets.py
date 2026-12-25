"""Draw the profile's SVG sheets in the ismoillooff.uz "waybill" design.

Every sheet is a carbon-paper document: indigo ground, paper-white print and one
violet stamp ink. The ground is neither black nor white on purpose, so one file
works on GitHub's light and dark themes. Each sheet has a wide drawing and a
compact one for narrow screens; the README picks between them with <picture>.

SVGs shown through <img> cannot load anything external, so fonts and screenshots
are embedded. Standard library only: glyph widths come from brand/fonts.json.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import math
from pathlib import Path
from xml.sax.saxutils import escape

BRAND = Path(__file__).resolve().parent / "brand"
FONTS = json.loads((BRAND / "fonts.json").read_text(encoding="utf-8"))
FACES = {"display": ("Sofia Sans Extra Condensed", 800), "sans": ("Sofia Sans", 400),
         "bold": ("Sofia Sans", 600), "mono": ("Martian Mono", 400)}

DESK, SHEET, SHEET_ALT = "#0b0b30", "#10103a", "#171846"
RULE, PAPER, COPY, CAPTION = "#5c639c", "#f4f0e7", "#c2cae2", "#9ca6c8"
INK, THERMAL, THERMAL_INK, THERMAL_FAINT = "#819bff", "#eeede7", "#212635", "#646878"


# --------------------------------------------------------------------------- helpers

def esc(value) -> str:
    return escape(str(value), {'"': "&quot;"})


def width(text: str, size: float, face: str) -> float:
    advance = FONTS[face]["advance"]
    return sum(advance.get(ch, 0.6) for ch in text) * size


def wrap(text: str, size: float, face: str, limit: float) -> list[str]:
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if current and width(trial, size, face) > limit:
            lines.append(current)
            current = word
        else:
            current = trial
    return lines + [current] if current else lines


def wrap_items(items: list[str], size: float, face: str, limit: float) -> list[str]:
    """Join items with middle dots, never leaving a dot at the end of a line."""
    lines: list[str] = []
    for item in items:
        if lines and width(f"{lines[-1]} · {item}", size, face) <= limit:
            lines[-1] += f" · {item}"
        else:
            lines.append(item)
    return lines


def fit(value: str, size: float, face: str, limit: float) -> float:
    """Largest font size up to ``size`` at which ``value`` fits ``limit``."""
    return round(min(size, limit / width(value, 1, face)), 1)


def text(x: float, y: float, value, size: float, face: str = "sans", fill: str = COPY, anchor: str = "", extra: str = "") -> str:
    align = f' text-anchor="{anchor}"' if anchor else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{face}" font-size="{size}" fill="{fill}"{align}{extra}>{esc(value)}</text>'


def block(x: float, y: float, lines: list[str], size: float, leading: float, face: str = "sans", fill: str = COPY) -> str:
    return "".join(text(x, y + i * leading, line, size, face, fill) for i, line in enumerate(lines))


def rule(x1: float, y: float, x2: float, opacity: float = 0.6) -> str:
    return f'<path d="M{x1:.1f} {y:.1f}H{x2:.1f}" stroke="{RULE}" stroke-opacity="{opacity}"/>'


def picture(name: str, x: float, y: float, w: float, h: float) -> str:
    data = base64.b64encode((BRAND / "shots" / f"{name}.webp").read_bytes()).decode()
    return (f'<image x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" preserveAspectRatio="xMidYMin slice" '
            f'href="data:image/webp;base64,{data}"/>')


def document(w: int, h: int, title: str, desc: str, body: str, css: str = "", ground: str = SHEET) -> str:
    """Wrap ``body`` in a sheet: ruled form paper with a perforated top edge."""
    faces = [face for face in FACES if f'class="{face}"' in body]
    fonts = "".join(f"@font-face{{font-family:'{FACES[f][0]}';font-weight:{FACES[f][1]};"
                    f"src:url(data:font/woff2;base64,{FONTS[f]['woff2']}) format('woff2')}}" for f in faces)
    fallback = {"display": "'Arial Narrow',sans-serif", "mono": "ui-monospace,Consolas,monospace"}
    classes = "".join(f".{f}{{font-family:'{FACES[f][0]}',{fallback.get(f, 'system-ui,sans-serif')};"
                      f"font-weight:{FACES[f][1]}}}" for f in faces)
    motion = f"@media (prefers-reduced-motion:no-preference){{{css}}}" if css else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
        f'aria-labelledby="t d"><title id="t">{esc(title)}</title><desc id="d">{esc(desc)}</desc>'
        f'<style>{fonts}{classes}{motion}</style>'
        f'<defs><pattern id="ruling" width="32" height="32" patternUnits="userSpaceOnUse">'
        f'<path d="M0 31.5H32" stroke="#7d88d8" stroke-opacity=".09"/></pattern>'
        f'<pattern id="tear" width="14" height="14" patternUnits="userSpaceOnUse"><circle cx="7" cy="7" r="1.9" fill="{DESK}"/></pattern>'
        f'<clipPath id="page"><rect width="{w}" height="{h}" rx="3"/></clipPath></defs>'
        f'<g clip-path="url(#page)"><rect width="{w}" height="{h}" fill="{ground}"/>'
        f'<rect width="{w}" height="{h}" fill="url(#ruling)"/><rect y="4" width="{w}" height="14" fill="url(#tear)"/>'
        f'{body}</g></svg>\n')


def stamp(cx: float, cy: float, size: float, ring: str, center: str, foot: str) -> str:
    """The round office stamp from ismoillooff.uz, pressed in one ink."""
    length = 2 * math.pi * 78 - 6
    return (
        '<defs><filter id="inked" x="-5%" y="-5%" width="110%" height="110%">'
        '<feTurbulence type="fractalNoise" baseFrequency=".09" numOctaves="3" seed="3" result="b"/>'
        '<feColorMatrix in="b" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -2 2.2" result="m"/>'
        '<feComposite in="SourceGraphic" in2="m" operator="in"/></filter>'
        '<path id="ring" d="M100 100m-78 0a78 78 0 1 1 156 0a78 78 0 1 1-156 0"/></defs>'
        f'<g transform="translate({cx:.1f} {cy:.1f}) rotate(-10) scale({size / 200:.3f}) translate(-100 -100)">'
        f'<g class="press"><g filter="url(#inked)" fill="{INK}" stroke="{INK}">'
        '<circle cx="100" cy="100" r="95" fill="none" stroke-width="5"/><circle cx="100" cy="100" r="64" fill="none" stroke-width="2.2"/>'
        f'<text class="display" font-size="15.5" stroke="none" textLength="{length:.1f}" lengthAdjust="spacingAndGlyphs">'
        f'<textPath href="#ring">{esc(ring)}</textPath></text>'
        '<path d="M44 82H156M44 120H156" stroke-width="1.6"/>'
        f'<text x="100" y="109" text-anchor="middle" class="display" font-size="24" stroke="none">{esc(center)}</text>'
        f'<text x="100" y="72" text-anchor="middle" class="display" font-size="19" stroke="none">HI</text>'
        f'<text x="100" y="142" text-anchor="middle" class="display" font-size="18" stroke="none">{esc(foot)}</text>'
        '</g></g></g>')


def receipt(x: float, y: float, angle: float, item: dict, order: int, scale: float = 1) -> str:
    """A thermal slip with a saw-tooth edge. Contents are labelled as a sample."""
    w, h, tooth = 176, 128, 8
    teeth = int(w / tooth)
    top = "".join(f"l{tooth / 2} -4l{tooth / 2} 4" for _ in range(teeth))
    bottom = "".join(f"l-{tooth / 2} 4l-{tooth / 2} -4" for _ in range(teeth))
    dash = f'stroke="{THERMAL_FAINT}" stroke-dasharray="3 3"'
    return (
        f'<g transform="translate({x} {y}) rotate({angle}) scale({scale})"><g class="slip" style="animation-delay:{0.15 + order * 0.14:.2f}s">'
        f'<path d="M3 9{top}v{h}{bottom}z" fill="#05051a" fill-opacity=".45"/>'
        f'<path d="M0 4{top}v{h}{bottom}z" fill="{THERMAL}"/>'
        + text(13, 27, item["source"], 12, "sans", THERMAL_FAINT) + text(w - 13, 27, "sample", 10, "mono", THERMAL_FAINT, "end")
        + f'<path d="M13 37H{w - 13}M13 105H{w - 13}" {dash}/>'
        + text(13, 57, item["title"], 15, "bold", THERMAL_INK)
        + block(13, 76, [f"— {line}" for line in item["lines"]], 13.5, 18, "sans", THERMAL_INK)
        + text(13, 122, f"No. {order + 1:04d}", 10, "mono", THERMAL_FAINT) + "</g></g>")


# --------------------------------------------------------------------------- fixed sheets

HERO_MOTION = (
    ".slip{animation:drop .7s cubic-bezier(.16,1,.3,1) both}"
    ".press{transform-origin:100px 100px;animation:press .42s cubic-bezier(.16,1,.3,1) .95s both}"
    "@keyframes drop{from{opacity:0;transform:translateY(-46px) rotate(-5deg)}}"
    "@keyframes press{from{opacity:0;transform:scale(1.55)}}")


def hero(cfg: dict, compact: bool) -> str:
    h = cfg["hero"]
    if compact:
        W, H, x, right = 400, 560, 26, 374
        body = text(x - 2, 104, cfg["name"], fit(cfg["name"], 70, "display", right - x), "display", PAPER)
        lines = wrap(h["headline"], 32, "display", right - x)
        y = 146
        body += block(x, y, lines, 32, 34, "display", COPY)
        y += (len(lines) - 1) * 34 + 30
        body += rule(x, y, right) + text(x, y + 24, h["place"], 16, "sans", CAPTION)
        for i, (px, py, angle) in enumerate(((24, 340, -5), (84, 402, 3))):
            body += receipt(px, py, angle, h["receipts"][i], i)
        body += stamp(316, 398, 126, h["stamp"]["ring"], h["stamp"]["center"], h["stamp"]["foot"])
    else:
        W, H, x, right = 880, 420, 48, 520
        body = "".join(f'<circle cx="21" cy="{cy}" r="6" fill="{DESK}"/>' for cy in (130, 300))
        body += text(x - 3, 122, cfg["name"], fit(cfg["name"], 92, "display", right - x - 16), "display", PAPER)
        lines = wrap(h["headline"], 37, "display", right - x - 20)
        body += block(x, 170, lines, 37, 39, "display", COPY)
        y = 326
        half = (right - x - 28) / 2
        for i, (value, caption) in enumerate(h["fields"]):
            fx = x + i * (half + 28)
            values = wrap(value, 16, "bold", half)
            body += block(fx, y - 8 + (0 if len(values) > 1 else 20), values, 16, 20, "bold", PAPER)
            body += rule(fx, y + 24, fx + half) + text(fx, y + 42, caption, 13, "sans", CAPTION)
        slots = ((548, 72, -6), (656, 178, 4), (560, 254, -3))
        for i, (px, py, angle) in enumerate(slots):
            body += receipt(px, py, angle, h["receipts"][i], i)
        body += stamp(782, 104, 142, h["stamp"]["ring"], h["stamp"]["center"], h["stamp"]["foot"])
    return document(W, H, f'{cfg["name"]} — {h["role"]}', h["headline"], body, HERO_MOTION)


def project(item: dict, compact: bool, alt: bool) -> str:
    ground = SHEET_ALT if alt else SHEET
    shots = item["shots"]
    if compact:
        W, x = 400, 26
        shot_h = 236
        body = _shots(shots, 0, 22, W, shot_h)
        y = 22 + shot_h + 50
        body += text(x - 1, y, item["title"], 44, "display", PAPER) + text(x, y + 25, item["kind"], 16, "sans", CAPTION)
        lines = wrap(item["what"], 18, "sans", W - 2 * x)
        body += block(x, y + 58, lines, 18, 26)
        y += 58 + (len(lines) - 1) * 26 + 34
        tech = wrap_items(item["stack"], 11.5, "mono", W - 2 * x)
        body += block(x, y, tech, 11.5, 20, "mono", CAPTION)
        H = int(y + (len(tech) - 1) * 20 + 30)
    else:
        W, H, x, col = 880, 336, 36, 308
        body = _shots(shots, 376, 40, W - 376, H - 40)
        body += text(x - 1, 82, item["title"], 46, "display", PAPER) + text(x, 107, item["kind"], 15, "sans", CAPTION)
        lines = wrap(item["what"], 16, "sans", col)
        body += block(x, 142, lines, 16, 23)
        tech = wrap_items(item["stack"], 10, "mono", col)
        ty = H - 26 - (len(tech) - 1) * 17
        body += rule(x, ty - 22, x + col) + block(x, ty, tech, 10, 17, "mono", CAPTION)
    return document(W, H, item["title"], item["what"], body, ground=ground)


def _shots(names: list[str], x: float, y: float, w: float, h: float) -> str:
    """One screenshot fills the slot; several are laid as overlapping prints."""
    edge = f'fill="none" stroke="{RULE}" stroke-opacity=".7"'
    if len(names) == 1:
        return picture(names[0], x, y, w, h) + f'<rect x="{x - .5}" y="{y - .5}" width="{w + 1}" height="{h + 1}" {edge}/>'
    pw = w * 0.66
    ph = pw / 1.6
    out = []
    for i, name in enumerate(names):
        px = x + (w - pw) * i / (len(names) - 1) * 0.97
        py = y + (h - ph) * i / (len(names) - 1) * 0.94
        out.append(f'<rect x="{px + 4:.1f}" y="{py + 6:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="#05051a" fill-opacity=".5"/>'
                   + picture(name, px, py, pw, ph) + f'<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" {edge}/>')
    return "".join(out)


def contact(items: list[dict], compact: bool) -> str:
    """Contact sheet of further live sites."""
    W, pad, gap, cols = (400, 20, 16, 2) if compact else (880, 32, 20, 3)
    w = (W - 2 * pad - (cols - 1) * gap) / cols
    h = w / 1.6
    name, note, step = (24, 14, h + 66) if compact else (25, 14, h + 64)
    body = ""
    for i, item in enumerate(items):
        x, y = pad + i % cols * (w + gap), 34 + i // cols * step
        body += (picture(item["shot"], x, y, w, h)
                 + f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="none" stroke="{RULE}" stroke-opacity=".7"/>'
                 + text(x, y + h + 26, item["title"], name, "display", PAPER) + text(x, y + h + 44, item["what"], note, "sans", CAPTION))
    H = int(34 + math.ceil(len(items) / cols) * step + 2)
    return document(W, H, "More live sites", ", ".join(i["title"] for i in items), body)


def button(label: str, primary: bool) -> str:
    """A printed button. Links are added around it in the README."""
    w, h = round(width(label, 17, "bold") + 44), 44
    fill, ink, line = (PAPER, "#070624", PAPER) if primary else (SHEET, PAPER, RULE)
    faces = FACES["bold"]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(label)}">'
            f"<style>@font-face{{font-family:'{faces[0]}';font-weight:600;src:url(data:font/woff2;base64,{FONTS['bold']['woff2']}) format('woff2')}}"
            f".bold{{font-family:'{faces[0]}',system-ui,sans-serif;font-weight:600}}</style>"
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="3" fill="{fill}" stroke="{line}"/>'
            + text(w / 2, 28, label, 17, "bold", ink, "middle") + "</svg>\n")


# --------------------------------------------------------------------------- live sheets

def fmt_day(day: dt.date) -> str:
    return f"{day:%b} {day.day}"


def activity(a: dict, compact: bool) -> str:
    """Daily contributions, the account's totals and its languages."""
    window = a["window"][-45:] if compact else a["window"]
    peak = max(max(count for _, count in window), 1)
    step = 10 if peak <= 50 else 25 if peak <= 125 else 50
    top_value = math.ceil(peak / step) * step
    totals = [(f"{a['contributions']:,}", "contributions in 12 months"), (f"{a['repos']}", f"repositories, {a['public']} public"),
              (f"{a['commits']:,}", "default-branch commits"),
              (f"{a['longest']} {'day' if a['longest'] == 1 else 'days'}", "longest streak")]
    if compact:
        W, x, right, title, sub = 400, 26, 374, 40, 16
    else:
        W, x, right, title, sub = 880, 36, 844, 42, 15
    total = sum(count for _, count in window)
    body = text(x - 1, 72, "Contribution activity", title, "display", PAPER)
    body += text(x, 98, f"{total:,} in the last {len(window)} days", sub, "sans", CAPTION)

    left, top, bottom = x + 34, 136, 286
    for k in range(0, top_value + 1, step):
        y = bottom - (bottom - top) * k / top_value
        body += rule(left, y, right, 0.8 if k == 0 else 0.3) + text(left - 10, y + 4, k, 11, "mono", CAPTION, "end")
    slot = (right - left) / max(len(window), 1)
    bar = max(2.0, slot - 2)
    best = max(window, key=lambda item: item[1])
    for i, (day, count) in enumerate(window):
        bx = left + i * slot + 1
        if count:
            height = max(2.0, (bottom - top) * count / top_value)
            r = min(bar / 2, 3, height)
            fill = INK if day == best[0] else COPY
            body += (f'<path d="M{bx:.1f} {bottom}v{-(height - r):.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}h{bar - 2 * r:.1f}'
                     f'q{r:.1f} 0 {r:.1f} {r:.1f}v{height - r:.1f}z" fill="{fill}"/>')
        if day.weekday() == 0 and (day.isocalendar().week % 2 == 0) and i < len(window) - 2:
            body += text(bx + bar / 2, bottom + 22, fmt_day(day), 11, "mono", CAPTION, "middle")
        if count and day == best[0]:
            label = f"{count} on {fmt_day(day)}"
            flip = bx + width(label, 12, "mono") > right
            body += text(bx + bar if flip else bx, bottom - height - 8, label, 12, "mono", PAPER, "end" if flip else "")

    y = bottom + 74
    cols = 2 if compact else 4
    cell = (right - x) / cols
    for i, (value, caption) in enumerate(totals):
        cx, cy = x + i % cols * cell, y + i // cols * 74
        body += text(cx, cy, value, 34, "display", PAPER) + rule(cx, cy + 10, cx + cell - 20) + text(cx, cy + 28, caption, 13.5, "sans", CAPTION)
    y += (len(totals) - 1) // cols * 74 + 72

    langs = [l for l in a["languages"] if l["name"] != "Other"][:6 if not compact else 5]
    body += text(x, y, "Languages, share of code", 22, "display", PAPER)
    largest = max((l["pct"] for l in langs), default=1)
    lcols = 1 if compact else 2
    lw = (right - x - (lcols - 1) * 36) / lcols
    rows = math.ceil(len(langs) / lcols) or 1
    for i, lang in enumerate(langs):
        lx, ly = x + i // rows * (lw + 36), y + 32 + i % rows * 28
        track = lw - 96 - 62
        body += (text(lx, ly, lang["name"], 15, "sans", COPY)
                 + f'<rect x="{lx + 96:.1f}" y="{ly - 10:.1f}" width="{max(track * lang["pct"] / largest, 2):.1f}" height="9" rx="2" fill="{COPY}"/>'
                 + text(lx + lw, ly, f'{lang["pct"]:.1f}%', 11, "mono", CAPTION, "end"))
    H = int(y + 32 + (rows - 1) * 28 + 30)
    return document(W, H, "Contribution activity",
                    f"{total} contributions in the last {len(window)} days; " + ", ".join(f"{v} {c}" for v, c in totals), body, ground=SHEET_ALT)


def domains(a: dict, compact: bool) -> str:
    """Every public domain with the answer it gave to the last check."""
    sites = a["site_checks"]
    W, x, cols, row = (400, 26, 2, 32) if compact else (880, 36, 4, 32)
    up = a["live"]
    body = text(x - 1, 72, f"{up} of {len(sites)} domains answering", 40 if compact else 42, "display", PAPER)
    body += text(x, 98, f"Checked {a['updated_label']}", 16 if compact else 15, "sans", CAPTION)
    cell = (W - 2 * x + 12) / cols
    rows = math.ceil(len(sites) / cols) or 1
    size = 10.5 if compact else 11
    for i, site in enumerate(sites):
        cx, cy = x + i // rows * cell, 140 + i % rows * row
        host = site["url"].split("//", 1)[1].strip("/")
        ok = site["state"] == "responding"
        mark = (f'<path d="M{cx:.1f} {cy - 4}l3.5 3.5l6.5 -8" fill="none" stroke="{INK}" stroke-width="2"/>' if ok else
                f'<path d="M{cx:.1f} {cy - 8}l8 8m0 -8l-8 8" fill="none" stroke="{PAPER}" stroke-width="2"/>')
        body += mark + text(cx + 19, cy, host, size, "mono", PAPER if ok else CAPTION, extra="" if ok else ' text-decoration="line-through"')
        body += rule(cx, cy + 11, cx + cell - 12, 0.3)
    H = 140 + (rows - 1) * row + 36
    return document(W, H, "Live domains", f"{up} of {len(sites)} public domains answered the check on {a['updated_label']}", body)
