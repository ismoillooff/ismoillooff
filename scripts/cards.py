"""Draw the profile's SVG cards: a developer terminal in GitHub's own surfaces.

Every card has a wide and a compact drawing, each in a dark and a light file. The README
picks one with <picture>. GitHub rewrites the media query of every source that contains
the exact text "prefers-color-scheme: dark", dropping any width condition, so the compact
sources are written without the space and are left alone.

SVGs shown through <img> cannot load anything external, so screenshots are embedded.
Standard library only.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import math
from pathlib import Path
import urllib.parse
from xml.sax.saxutils import escape

SCRIPTS = Path(__file__).resolve().parent
CONFIG = json.loads((SCRIPTS / "profile.config.json").read_text(encoding="utf-8"))

SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"

THEMES = {
    "dark": {
        "card": "#0d1117", "panel": "#151b23", "chip": "#161b22", "border": "#30363d",
        "grid": "#21262d", "dot": "#262c36", "text": "#f0f6fc", "muted": "#9198a1",
        "faint": "#6e7681", "accent": "#2dd4bf", "amber": "#f5b544", "green": "#3fb950",
        "glow": 0.16,
    },
    "light": {
        "card": "#ffffff", "panel": "#f6f8fa", "chip": "#f6f8fa", "border": "#d1d9e0",
        "grid": "#eaeef2", "dot": "#dde3ea", "text": "#1f2328", "muted": "#59636e",
        "faint": "#818b98", "accent": "#0f766e", "amber": "#b45309", "green": "#1a7f37",
        "glow": 0.09,
    },
}

ICON_REPO = ("M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8"
             "a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 "
             "4.5 9h8ZM5 12.25a.25.25 0 0 1 .25-.25h3.5a.25.25 0 0 1 .25.25v3.25a.25.25 0 0 1-.4.2l-1.45-1.087a.249.249 0 0 0-.3 0"
             "L5.4 15.7a.25.25 0 0 1-.4-.2Z")
ICON_LOCK = ("M4 4a4 4 0 0 1 8 0v2h.25c.966 0 1.75.784 1.75 1.75v5.5A1.75 1.75 0 0 1 12.25 15h-8.5A1.75 1.75 0 0 1 2 13.25v-5.5"
             "C2 6.784 2.784 6 3.75 6H4Zm8.25 3.5h-8.5a.25.25 0 0 0-.25.25v5.5c0 .138.112.25.25.25h8.5a.25.25 0 0 0 .25-.25v-5.5"
             "a.25.25 0 0 0-.25-.25ZM10.5 6V4a2.5 2.5 0 1 0-5 0v2Z")

VARIANTS = {f"{prefix}{name}": {**t, "compact": bool(prefix)} for prefix in ("", "compact-") for name, t in THEMES.items()}


def fmt_date(day: dt.date, year: bool = True) -> str:
    return f"{day:%b} {day.day}, {day.year}" if year else f"{day:%b} {day.day}"


def plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def esc(value) -> str:
    return escape(str(value), {'"': "&quot;"})


def text_width(text: str, size: float, mono: bool = False, bold: bool = False) -> float:
    if mono:
        return len(text) * size * 0.6
    width = 0.0
    for ch in text:
        if ch in "il.,:;'|!·":
            width += 0.27
        elif ch in "fjrt()[]/ -":
            width += 0.34
        elif ch in "mwMW@":
            width += 0.86
        elif ch.isupper():
            width += 0.66
        elif ch.isdigit():
            width += 0.56
        else:
            width += 0.54
    return width * size * (1.07 if bold else 1.0)


def wrap(text: str, size: float, max_width: float, max_lines: int) -> list[str]:
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if text_width(trial, size) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while text_width(last + "…", size) > max_width and " " in last:
            last = last.rsplit(" ", 1)[0]
        lines[-1] = last.rstrip(",;:—- ") + "…"
    return lines


def css(extra: str = "") -> str:
    return (
        ".sans{font-family:" + SANS + "}.mono{font-family:" + MONO + "}"
        ".fade{animation:fadeUp .8s cubic-bezier(.2,.7,.2,1) both}"
        ".grow{transform-box:fill-box;transform-origin:left center;animation:grow 1.2s cubic-bezier(.2,.7,.2,1) both}"
        ".rise{transform-box:fill-box;transform-origin:center bottom;animation:rise .9s cubic-bezier(.2,.7,.2,1) both}"
        ".blink{animation:blink 1.1s steps(1) infinite}"
        ".pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2.4s ease-out infinite}"
        "@keyframes fadeUp{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}"
        "@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}"
        "@keyframes rise{from{transform:scaleY(0)}to{transform:scaleY(1)}}"
        "@keyframes blink{50%{opacity:0}}"
        "@keyframes pulse{0%{opacity:.6;transform:scale(1)}75%,100%{opacity:0;transform:scale(2.8)}}"
        + extra +
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    )


def document(width: int, height: int, title: str, desc: str, body: str, extra_css: str = "") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-labelledby="title desc">\n'
        f'<title id="title">{esc(title)}</title>\n<desc id="desc">{esc(desc)}</desc>\n'
        f'<style>{css(extra_css)}</style>\n{body}\n</svg>\n'
    )


def frame(t: dict, width: int, height: int, radius: int = 14) -> str:
    return (f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="{radius}" '
            f'fill="{t["card"]}" stroke="{t["border"]}"/>')


def eyebrow(t: dict, x: float, y: float, label: str, sub: str | None = None,
            right: str | None = None, width: int | None = None) -> str:
    out = (f'<text x="{x}" y="{y}" class="mono" font-size="12" font-weight="600" letter-spacing="2.2" '
           f'fill="{t["accent"]}">{esc(label)}</text>')
    if sub:
        out += f'<text x="{x}" y="{y + 23}" class="sans" font-size="13.5" fill="{t["muted"]}">{esc(sub)}</text>'
    if right and width:
        out += (f'<text x="{width - x}" y="{y}" text-anchor="end" class="mono" font-size="11.5" '
                f'fill="{t["faint"]}">{esc(right)}</text>')
    return out


def chips(t: dict, x: float, y: float, items: list[str], max_width: float, size: float = 11.5) -> str:
    out, cx = [], x
    for item in items:
        w = text_width(item, size, mono=True) + 20
        if cx + w > x + max_width:
            break
        out.append(f'<rect x="{cx:.1f}" y="{y}" width="{w:.1f}" height="22" rx="11" fill="{t["chip"]}" '
                   f'stroke="{t["border"]}"/><text x="{cx + w / 2:.1f}" y="{y + 15}" text-anchor="middle" '
                   f'class="mono" font-size="{size}" fill="{t["muted"]}">{esc(item)}</text>')
        cx += w + 8
    return "".join(out)


def delay(seconds: float) -> str:
    return f' style="animation-delay:{seconds:.2f}s"'


# --------------------------------------------------------------------------- cards
# Canvas sizes match how GitHub displays them: wide cards ~830 px, half cards ~410 px,
# so the SVGs render close to 1:1 and the text stays readable.

def hero(t: dict, a: dict) -> str:
    compact = t["compact"]
    phrases = CONFIG["phrases"]
    if compact:
        W, H, left, col_w, role_w = 400, 640, 24, 352, 352
        x0, ty, type_size, name_y, name_size = 42, 158, 14, 98, 38
        tag_size, lead, role_size, tx, ty0, tw = 16, 24, 13, 24, 362, 352
        eyebrow_text, spacing = CONFIG["eyebrow"].split("  ·  ")[0], 1.4
    else:
        W, H, left, col_w, role_w = 880, 330, 40, 476, 506  # role chips stop short of the terminal window
        x0, ty, type_size, name_y, name_size = 62, 186, 18, 126, 46
        tag_size, lead, role_size, tx, ty0, tw = 14.5, 21, 11, 556, 40, 292
        eyebrow_text, spacing = CONFIG["eyebrow"], 2
    th = 250
    cw = type_size * 0.6
    slot = 5.0
    period = slot * len(phrases)

    clips, texts, cursor_events = [], [], []
    for i, phrase in enumerate(phrases):
        n, start = len(phrase), i * slot
        events = [(0.0, 0.0)] if i else []
        events += [(start + k * 0.055, k * cw) for k in range(n + 1)]
        hold_end = start + slot - 0.9
        events += [(hold_end + k * 0.022, (n - k) * cw) for k in range(1, n + 1)]
        cursor_events += events[1:] if i else events
        values = ";".join(f"{max(w, .1):.1f}" for _, w in events)  # WebKit shows everything through an empty clip
        key_times = ";".join(f"{tm / period:.4f}" for tm, _ in events)
        initial = n * cw if i == 0 else 0.1
        clips.append(
            f'<clipPath id="ph{i}"><rect x="{x0}" y="{ty - 19}" height="26" width="{initial:.1f}">'
            f'<animate attributeName="width" dur="{period:g}s" repeatCount="indefinite" calcMode="discrete" '
            f'values="{values}" keyTimes="{key_times}"/></rect></clipPath>')
        texts.append(
            f'<text x="{x0}" y="{ty}" class="mono" font-size="{type_size}" fill="{t["text"]}" clip-path="url(#ph{i})" '
            f'textLength="{n * cw:.1f}" lengthAdjust="spacing">{esc(phrase)}</text>')
    cursor_events.sort()
    cursor_values = ";".join(f"{x0 + w + 3:.1f}" for _, w in cursor_events)
    cursor_times = ";".join(f"{tm / period:.4f}" for tm, _ in cursor_events)
    first_width = len(phrases[0]) * cw

    tagline = wrap(CONFIG["tagline"], tag_size, col_w, 3)
    tag_svg = "".join(
        f'<text x="{left}" y="{ty + 40 + k * lead}" class="sans" font-size="{tag_size}" fill="{t["muted"]}">{esc(line)}</text>'
        for k, line in enumerate(tagline))
    chip_y = ty + 40 + (len(tagline) - 1) * lead + 22
    role_svg, cx = [], float(left)
    for role in CONFIG["roles"]:
        w = text_width(role, role_size) + 20
        if cx + w > left + role_w:
            cx, chip_y = float(left), chip_y + 32
        role_svg.append(
            f'<rect x="{cx:.1f}" y="{chip_y}" width="{w:.1f}" height="24" rx="12" fill="{t["chip"]}" stroke="{t["border"]}"/>'
            f'<text x="{cx + w / 2:.1f}" y="{chip_y + 16}" text-anchor="middle" class="sans" font-size="{role_size}" '
            f'fill="{t["muted"]}">{esc(role)}</text>')
        cx += w + 6

    lines = [
        ("cmd", "whoami"),
        ("out", "hayotbek · full-stack engineer"),
        ("cmd", "gh repo list --summary"),
        ("out", f"{a['repos']} repos · {a['commits']:,} commits"),
        ("out", f"{a['products']} groups · {a['live']} sites up"),
        ("cmd", "cat stack.txt"),
        ("out", CONFIG["terminal_stack"]),
        ("cmd", ""),
    ]
    term = []
    for i, (kind, value) in enumerate(lines):
        y = ty0 + 60 + i * 25
        if kind == "cmd":
            content = f'<tspan fill="{t["accent"]}">$</tspan><tspan fill="{t["text"]}" dx="7">{esc(value)}</tspan>'
        else:
            content = f'<tspan fill="{t["muted"]}">{esc(value)}</tspan>'
        term.append(f'<g class="fade"{delay(0.7 + i * 0.3)}><text x="{tx + 18}" y="{y}" class="mono" '
                    f'font-size="{14 if compact else 12.5}">{content}</text></g>')
    last_y = ty0 + 60 + (len(lines) - 1) * 25
    term.append(f'<g class="fade"{delay(0.7 + (len(lines) - 1) * 0.3)}><rect class="blink" x="{tx + 34}" '
                f'y="{last_y - 12}" width="8" height="15" fill="{t["accent"]}"/></g>')

    body = f'''<defs>
<pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="{t["dot"]}"/></pattern>
<linearGradient id="dotfade" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity=".08"/><stop offset=".6" stop-color="#fff" stop-opacity=".8"/><stop offset="1" stop-color="#fff"/></linearGradient>
<mask id="dotmask"><rect width="{W}" height="{H}" fill="url(#dotfade)"/></mask>
<radialGradient id="glow"><stop offset="0" stop-color="{t["accent"]}" stop-opacity="{t["glow"]}"/><stop offset="1" stop-color="{t["accent"]}" stop-opacity="0"/></radialGradient>
<linearGradient id="beam" x1="0" x2="1"><stop offset="0" stop-color="{t["accent"]}" stop-opacity="0"/><stop offset=".5" stop-color="{t["accent"]}"/><stop offset="1" stop-color="{t["accent"]}" stop-opacity="0"/></linearGradient>
<clipPath id="frame"><rect width="{W}" height="{H}" rx="16"/></clipPath>
{"".join(clips)}
</defs>
<g clip-path="url(#frame)">
<rect width="{W}" height="{H}" fill="{t["card"]}"/>
<rect width="{W}" height="{H}" fill="url(#dots)" mask="url(#dotmask)"/>
<circle cx="{tx + tw / 2}" cy="{ty0 + th / 2}" r="280" fill="url(#glow)"/>
<rect class="beam" x="-260" y="0" width="260" height="2" fill="url(#beam)"/>
</g>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="16" fill="none" stroke="{t["border"]}"/>
<g class="fade"><text x="{left}" y="{name_y - 56}" class="mono" font-size="11.5" font-weight="600" letter-spacing="{spacing}" fill="{t["accent"]}">{esc(eyebrow_text)}</text></g>
<g class="fade"{delay(0.12)}><text x="{left - 2}" y="{name_y}" class="sans" font-size="{name_size}" font-weight="700" letter-spacing="-.8" fill="{t["text"]}">{esc(CONFIG["name"])}</text></g>
<rect class="grow" x="{left + 1}" y="{name_y + 17}" width="56" height="3" rx="1.5" fill="{t["accent"]}" style="animation-delay:.5s"/>
<g class="fade"{delay(0.3)}>
<text x="{left}" y="{ty}" class="mono" font-size="{type_size}" fill="{t["amber"]}">&gt;</text>
{"".join(texts)}
<rect class="blink" x="{x0 + first_width + 3:.1f}" y="{ty - 15}" width="9.5" height="18" fill="{t["accent"]}" opacity=".9"><animate attributeName="x" dur="{period:g}s" repeatCount="indefinite" calcMode="discrete" values="{cursor_values}" keyTimes="{cursor_times}"/></rect>
</g>
<g class="fade"{delay(0.45)}>{tag_svg}</g>
<g class="fade"{delay(0.6)}>{"".join(role_svg)}</g>
<g class="fade"{delay(0.4)}>
<rect x="{tx}" y="{ty0}" width="{tw}" height="{th}" rx="11" fill="{t["panel"]}" stroke="{t["border"]}"/>
<path d="M{tx} {ty0 + 32}H{tx + tw}" stroke="{t["border"]}"/>
<circle cx="{tx + 18}" cy="{ty0 + 16}" r="5" fill="#ff5f57"/><circle cx="{tx + 34}" cy="{ty0 + 16}" r="5" fill="#febc2e"/><circle cx="{tx + 50}" cy="{ty0 + 16}" r="5" fill="#28c840"/>
<text x="{tx + tw / 2 + 20}" y="{ty0 + 20}" text-anchor="middle" class="mono" font-size="11" fill="{t["faint"]}">{esc(a["login"])}@github: ~</text>
</g>
{"".join(term)}'''
    extra = ".beam{animation:sweep 7s linear infinite}@keyframes sweep{from{transform:translateX(0)}to{transform:translateX(1140px)}}"
    return document(W, H, f'{CONFIG["name"]} — Full-Stack Software Engineer',
                    "Animated profile banner: " + "; ".join(phrases), body, extra)


def stats_card(t: dict, a: dict) -> str:
    compact = t["compact"]
    W, H, cols, left = (400, 510, 2, 20) if compact else (880, 290, 4, 28)
    tiles = [
        ("REPOSITORIES", f"{a['repos']}", f"{a['public']} public · {a['private']} private", "accent"),
        ("REPO COMMITS", f"{a['commits']:,}", "default branches" if compact else "default branches · all authors", "accent"),
        ("CONTRIBUTIONS", f"{a['contributions']:,}", "last 12 months" if compact else "in the last 12 months", "accent"),
        ("PROJECT GROUPS", f"{a['products']}", "grouped by rules" if compact else "non-forks · grouped by rules", "accent"),
        ("SITES RESPONDING", f"{a['live']}/{len(a['site_checks'])}", "HTTP 2xx/3xx" if compact else "HTTP 2xx/3xx · bots excluded", "green" if a['live'] else "amber"),
        ("LANGUAGES", f"{a['language_count']}", f"top: {a['languages'][0]['name']}" if a['languages'] else "no code detected", "accent"),
        ("ACTIVE DAYS", f"{a['active_days']}", f"since {fmt_date(a['first_active'])}", "accent"),
        ("LONGEST STREAK", plural(a["longest"], "day"), f"current: {plural(a['current'], 'day')}", "amber"),
    ]
    gap, th = 12, 94
    label_size, spacing, sub_size = (11, 0.6, 13.5) if compact else (10.5, 1.4, 12)
    tw = (W - 2 * left - (cols - 1) * gap) / cols
    out = [frame(t, W, H),
           eyebrow(t, left, 38, "GITHUB AT A GLANCE", a["updated_label"]) if compact else
           eyebrow(t, left, 42, "GITHUB AT A GLANCE", right=f"public + private · {a['updated_label']}", width=W)]
    top = 82 if compact else 64
    for i, (label, value, sub, tone) in enumerate(tiles):
        x = left + (i % cols) * (tw + gap)
        y = top + (i // cols) * (th + gap)
        color = t[tone]
        dot = f'<circle cx="{x + 20:.1f}" cy="{y + 22}" r="3.5" fill="{color}"/>'
        if tone == "green":
            dot += f'<circle class="pulse" cx="{x + 20:.1f}" cy="{y + 22}" r="3.5" fill="{color}"/>'
        out.append(
            f'<g class="fade"{delay(0.08 * i)}>'
            f'<rect x="{x:.1f}" y="{y}" width="{tw:.1f}" height="{th}" rx="11" fill="{t["panel"]}" stroke="{t["border"]}"/>'
            f'{dot}<text x="{x + 31:.1f}" y="{y + 26}" class="mono" font-size="{label_size}" letter-spacing="{spacing}" fill="{t["faint"]}">{esc(label)}</text>'
            f'<text x="{x + 19:.1f}" y="{y + 62}" class="sans" font-size="28" font-weight="700" fill="{t["text"]}">{esc(value)}</text>'
            f'<text x="{x + 20:.1f}" y="{y + 82}" class="sans" font-size="{sub_size}" fill="{t["muted"]}">{esc(sub)}</text>'
            f'</g>')
    return document(W, H, "GitHub at a glance",
                    f"{a['repos']} repositories, {a['commits']} commits, {a['contributions']} contributions, "
                    f"{a['products']} project groups, {a['live']} websites responding", "".join(out))


def languages_card(t: dict, a: dict) -> str:
    W, H = 340 if t["compact"] else 440, 296
    langs = a["languages"]
    out = [frame(t, W, H), eyebrow(t, 24, 40, "LANGUAGES",
                                   f"share of code across {a['products']} groups" + ("" if t["compact"] else " · public + private"))]
    bar_x, bar_w = 24, W - 48
    segs, cx = [], float(bar_x)
    for lang in langs:
        w = bar_w * lang["pct"] / 100
        segs.append(f'<rect x="{cx:.2f}" y="80" width="{max(w, 0.5):.2f}" height="10" fill="{lang["color"]}"/>')
        cx += w
    out.append(f'<defs><clipPath id="bar"><rect x="{bar_x}" y="80" width="{bar_w}" height="10" rx="5"/></clipPath></defs>'
               f'<g clip-path="url(#bar)"><g class="grow">{"".join(segs)}</g></g>')
    col_w = (W - 48 - 24) / 2
    top = max((l["pct"] for l in langs), default=1)
    for i, lang in enumerate(langs):
        col, row = i // 5, i % 5
        x = 24 + col * (col_w + 24)
        y = 124 + row * 35
        fill_w = max(col_w * lang["pct"] / top, 2)
        out.append(
            f'<g class="fade"{delay(0.25 + 0.06 * i)}>'
            f'<circle cx="{x + 5}" cy="{y - 4.5}" r="4.5" fill="{lang["color"]}"/>'
            f'<text x="{x + 16}" y="{y}" class="sans" font-size="13" fill="{t["text"]}">{esc(lang["name"])}</text>'
            f'<text x="{x + col_w:.1f}" y="{y}" text-anchor="end" class="mono" font-size="11.5" fill="{t["muted"]}">{lang["pct"]:.1f}%</text>'
            f'<rect x="{x}" y="{y + 8}" width="{col_w:.1f}" height="4" rx="2" fill="{t["grid"]}"/>'
            f'</g><rect class="grow" x="{x}" y="{y + 8}" width="{fill_w:.1f}" height="4" rx="2" fill="{lang["color"]}"'
            f'{delay(0.35 + 0.06 * i)}/>')
    return document(W, H, "Languages",
                    ", ".join(f"{l['name']} {l['pct']:.1f}%" for l in langs), "".join(out))


def focus_card(t: dict, a: dict) -> str:
    W, H = 340 if t["compact"] else 440, 296
    focus = a["focus"]
    out = [frame(t, W, H), eyebrow(t, 24, 40, "FOCUS AREAS",
                                   f"what the {a['products']} groups are about" + ("" if t["compact"] else " · topic analysis"))]
    top = max(f["count"] for f in focus) or 1
    track_x, track_w = 204, W - 264
    for i, area in enumerate(focus):
        y = 100 + i * 25
        w = max(track_w * area["count"] / top, 3)
        opacity = 1 - 0.07 * i
        out.append(
            f'<g class="fade"{delay(0.1 + 0.06 * i)}>'
            f'<text x="24" y="{y}" class="sans" font-size="12.5" fill="{t["text"]}">{esc(area["label"])}</text>'
            f'<rect x="{track_x}" y="{y - 8}" width="{track_w}" height="7" rx="3.5" fill="{t["grid"]}"/>'
            f'<text x="{W - 24}" y="{y}" text-anchor="end" class="mono" font-size="12" fill="{t["muted"]}">{area["count"]}</text>'
            f'</g><rect class="grow" x="{track_x}" y="{y - 8}" width="{w:.1f}" height="7" rx="3.5" fill="{t["accent"]}" '
            f'fill-opacity="{opacity:.2f}"{delay(0.2 + 0.06 * i)}/>')
    return document(W, H, "Focus areas", ", ".join(f"{f['label']}: {f['count']}" for f in focus), "".join(out))


def activity_card(t: dict, a: dict) -> str:
    compact = t["compact"]
    W, H = (400, 290) if compact else (880, 268)
    window = a["window"][-45:] if compact else a["window"]
    n = len(window)
    left, right, top, bottom = (52, W - 20, 104, 242) if compact else (56, W - 28, 94, 226)
    total = sum(count for _, count in window)
    peak_day, best = max(window, key=lambda item: item[1])
    peak = max(best, 1)
    step = 10 if peak <= 40 else 25 if peak <= 150 else 50
    y_max = math.ceil(peak / step) * step
    out = [frame(t, W, H), eyebrow(
        t, 20 if compact else 28, 42, "CONTRIBUTION ACTIVITY",
        f"{total:,} in the last {n} days · peak {best} on {fmt_date(peak_day, False)}" if compact else
        f"{total:,} contributions in the last {n} days · peak {best} on {fmt_date(peak_day, False)}",
        right=None if compact else f"active {a['active_days']} days · longest streak {a['longest']} · current {a['current']}", width=W)]
    every = 2 if compact else 1  # weeks between date labels
    for k in range(0, y_max + 1, step):
        y = bottom - (bottom - top) * k / y_max
        dash = "" if k == 0 else ' stroke-dasharray="3 4"'
        out.append(f'<path d="M{left} {y:.1f}H{right}" stroke="{t["grid"]}"{dash}/>'
                   f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" class="mono" font-size="10.5" fill="{t["faint"]}">{k}</text>')
    slot = (right - left) / n
    bar_w = max(2.0, slot * 0.62)
    for i, (day, count) in enumerate(window):
        x = left + i * slot + (slot - bar_w) / 2
        if count:
            h = max(3.0, (bottom - top) * count / y_max)
            alpha = 0.45 + 0.55 * math.sqrt(count / peak)
            out.append(f'<rect class="rise" x="{x:.1f}" y="{bottom - h:.1f}" width="{bar_w:.1f}" height="{h:.1f}" rx="2" '
                       f'fill="{t["accent"]}" fill-opacity="{alpha:.2f}"{delay(0.2 + i * 0.012)}/>')
        else:
            out.append(f'<rect x="{x:.1f}" y="{bottom - 2}" width="{bar_w:.1f}" height="2" rx="1" fill="{t["grid"]}"/>')
        if (day.weekday() == 0 and day.isocalendar().week % every == 0) or (i == 0 and not compact):
            out.append(f'<text x="{x + bar_w / 2:.1f}" y="{bottom + 21}" text-anchor="middle" class="mono" font-size="10.5" '
                       f'fill="{t["faint"]}">{esc(fmt_date(day, False))}</text>')
        if day == peak_day:
            h = (bottom - top) * count / y_max
            cx = x + bar_w / 2
            out.append(f'<g class="fade"{delay(1.2)}><circle cx="{cx:.1f}" cy="{bottom - h - 9:.1f}" r="3.2" fill="{t["amber"]}"/>'
                       f'<text x="{cx + 7:.1f}" y="{bottom - h - 5:.1f}" class="mono" font-size="11" font-weight="600" '
                       f'fill="{t["amber"]}">{count}</text></g>')
    return document(W, H, "Contribution activity",
                    f"{total} contributions in the last {n} days, peak {best}", "".join(out))


def project_card(t: dict, item: dict, private: bool) -> str:
    W = 340 if t["compact"] else 440
    blurb = wrap(item["blurb"], 12.5, W - 40, 5 if t["compact"] else 3)
    low = 116 + max(len(blurb) - 3, 0) * 19  # everything below the blurb moves with it
    H = low + 76
    out = [frame(t, W, H, radius=12)]
    icon = ICON_LOCK if private else ICON_REPO
    out.append(f'<path transform="translate(20 22)" d="{icon}" fill="{t["muted"]}"/>')
    out.append(f'<text x="44" y="35.5" class="sans" font-size="16" font-weight="700" fill="{t["accent"]}">{esc(item["title"])}</text>')

    if item.get("live"):
        label, tone = "WEBSITE", "accent"
    elif private:
        label, tone = "PRIVATE", "amber"
    else:
        label, tone = item.get("badge", "OPEN SOURCE"), "muted"
    pill_w = len(label) * (10 * 0.6 + 1.2) + (32 if tone == "green" else 20)
    px = W - 20 - pill_w
    pill = f'<rect x="{px:.1f}" y="18" width="{pill_w:.1f}" height="22" rx="11" fill="{t["chip"]}" stroke="{t["border"]}"/>'
    text_x = px + 10
    if tone == "green":
        pill += (f'<circle cx="{px + 13:.1f}" cy="29" r="3.2" fill="{t["green"]}"/>'
                 f'<circle class="pulse" cx="{px + 13:.1f}" cy="29" r="3.2" fill="{t["green"]}"/>')
        text_x = px + 22
    pill += (f'<text x="{text_x:.1f}" y="32.5" class="mono" font-size="10" font-weight="600" letter-spacing="1.2" '
             f'fill="{t[tone]}">{esc(label)}</text>')
    out.append(pill)

    for k, line in enumerate(blurb):
        out.append(f'<text x="20" y="{66 + k * 19}" class="sans" font-size="12.5" fill="{t["muted"]}">{esc(line)}</text>')
    out.append(chips(t, 20, low, item["tags"], W - 40, size=10.5))
    out.append(f'<path d="M20 {low + 36}H{W - 20}" stroke="{t["grid"]}"/>')

    tail = f'{item["repos"]} repos' if private and item["repos"] > 1 else fmt_date(item["pushed"], False)
    out.append(f'<circle cx="25" cy="{low + 54}" r="5" fill="{item["color"]}"/>'
               f'<text x="36" y="{low + 58.5}" class="sans" font-size="12" fill="{t["muted"]}">{esc(item["language"])}'
               f'<tspan fill="{t["faint"]}" dx="8">·</tspan><tspan dx="8">{item["commits"]:,} '
               f'{"commit" if item["commits"] == 1 else "commits"}</tspan>'
               + ("" if t["compact"] else f'<tspan fill="{t["faint"]}" dx="8">·</tspan><tspan dx="8">{esc(tail)}</tspan>') + "</text>")
    if item.get("live"):
        cta, tone = f'↗ {item["live"]}', "accent"
    elif item.get("link"):
        cta, tone = "↓ download", "accent"
    elif private:
        cta, tone = "source on request", "faint"
    else:
        cta, tone = "view source →", "accent"
    out.append(f'<text x="{W - 20}" y="{low + 58.5}" text-anchor="end" class="mono" font-size="11.5" fill="{t[tone]}">{esc(cta)}</text>')
    return document(W, H, item["title"], item["blurb"], f'<g class="fade">{"".join(out)}</g>')


def status_badge(site: dict, checked: str) -> str:
    """Status pill for the README's live table, from this runner's own HTTP check.

    Third-party badge services often cannot reach .uz hosts, which left the table
    with broken images. One theme-neutral pill per site reads on light and dark.
    """
    if site["state"] == "responding":
        label, color = "online", "#1a7f37"
    elif site["state"] == "http_error":
        label, color = f"HTTP {site['status']}", "#9a6700"
    else:
        label, color = "offline", "#cf222e"
    W, H = round(text_width(label, 11, mono=True) + 30), 20
    dot = '<circle cx="11" cy="10" r="3.2" fill="#ffffff"/>'
    if site["state"] == "responding":
        dot += '<circle class="pulse" cx="11" cy="10" r="3.2" fill="#ffffff"/>'
    body = (f'<rect width="{W}" height="{H}" rx="10" fill="{color}"/>{dot}'
            f'<text x="{(W + 10) / 2:.1f}" y="14" text-anchor="middle" class="mono" font-size="11" '
            f'font-weight="600" fill="#ffffff">{esc(label)}</text>')
    detail = f"HTTP {site['status']}" if site.get("status") else "no response"
    host = urllib.parse.urlsplit(site["url"]).hostname
    return document(W, H, f"{site['name']}: {label}",
                    f"{host} answered {detail} to the check from GitHub Actions at {checked}", body)


def footer(t: dict, a: dict) -> str:
    compact = t["compact"]
    W, H = (400, 128) if compact else (880, 108)

    thanks = (["Thanks for stopping by —", "let’s build something that works."] if compact else
              ["Thanks for stopping by — let’s build something that works."])

    def wave(amplitude: float, length: float, y: float) -> str:
        parts, x = [f"M{-length} {y}"], -length
        while x < W + length:
            parts.append(f"q{length / 4} {-amplitude} {length / 2} 0t{length / 2} 0")
            x += length
        return "".join(parts)

    body = (f'<g class="wave1"><path d="{wave(6, 220, H - 20)}" fill="none" stroke="{t["accent"]}" stroke-opacity=".55" stroke-width="1.5"/></g>'
            f'<g class="wave2"><path d="{wave(4, 160, H - 14)}" fill="none" stroke="{t["amber"]}" stroke-opacity=".35" stroke-width="1.2"/></g>'
            + "".join(f'<text x="{W / 2}" y="{(34 if compact else 36) + k * 24}" text-anchor="middle" class="sans" '
                      f'font-size="{17 if compact else 15.5}" fill="{t["text"]}">{esc(line)}</text>' for k, line in enumerate(thanks))
            + f'<text x="{W / 2}" y="{84 if compact else 58}" text-anchor="middle" class="mono" font-size="{12 if compact else 11}" '
              f'fill="{t["faint"]}">{"" if compact else "GitHub API · refresh scheduled every 15 min · "}{esc(a["updated_label"])}</text>')
    extra = (".wave1{animation:w1 7s linear infinite}.wave2{animation:w2 5s linear infinite}"
             "@keyframes w1{to{transform:translateX(220px)}}@keyframes w2{to{transform:translateX(160px)}}")
    return document(W, H, "Thanks for visiting", "Animated footer", body, extra)


# --------------------------------------------------------------------------- screenshots of live sites

def window(t: dict, shot: str, host: str, x: float, y: float, w: float, h: float, bar: int = 26) -> str:
    """A live site in the same window the hero's terminal uses."""
    data = base64.b64encode((SCRIPTS / "shots" / f"{shot}.webp").read_bytes()).decode()
    clip = f"w-{shot}"
    dots = "".join(f'<circle cx="{x + 14 + k * 13:.1f}" cy="{y + bar / 2:.1f}" r="4" fill="{color}"/>'
                   for k, color in enumerate(("#ff5f57", "#febc2e", "#28c840")))
    return (f'<clipPath id="{clip}"><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="10"/></clipPath>'
            f'<g clip-path="url(#{clip})"><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{t["panel"]}"/>'
            f'<image x="{x:.1f}" y="{y + bar:.1f}" width="{w:.1f}" height="{h - bar:.1f}" preserveAspectRatio="xMidYMin slice" '
            f'href="data:image/webp;base64,{data}"/><path d="M{x:.1f} {y + bar}h{w:.1f}" stroke="{t["border"]}"/>{dots}'
            f'<text x="{x + w / 2 + 18:.1f}" y="{y + bar / 2 + 4:.1f}" text-anchor="middle" class="mono" font-size="11" '
            f'fill="{t["muted"]}">{esc(host)}</text></g>'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="10" fill="none" stroke="{t["border"]}"/>')


def windows(t: dict, sites: list[list[str]], x: float, y: float, w: float, h: float) -> str:
    """One site fills the slot; several cascade across it."""
    if len(sites) == 1:
        return window(t, *sites[0], x, y, w, h)
    ww, wh, last = w * 0.7, h * 0.7, len(sites) - 1
    return "".join(window(t, *site, x + (w - ww) * i / last, y + (h - wh) * i / last, ww, wh) for i, site in enumerate(sites))


def chip_rows(t: dict, x: float, y: float, items: list[str], max_width: float, size: float) -> tuple[str, int]:
    """Chips on as many rows as they need; returns the drawing and the row count."""
    rows: list[list[str]] = [[]]
    used = 0.0
    for item in items:
        w = text_width(item, size, mono=True) + 28
        if rows[-1] and used + w - 8 > max_width:
            rows.append([])
            used = 0.0
        rows[-1].append(item)
        used += w
    return "".join(chips(t, x, y + i * 29, row, max_width + 1, size) for i, row in enumerate(rows)), len(rows)


def showcase(t: dict, item: dict) -> str:
    """Large project card with the live site on it."""
    compact = t["compact"]
    if compact:
        W, x, col, title_size, kind_size, size, lead, chip = 400, 20, 360, 24, 15, 16, 24, 12
        shots = windows(t, item["sites"], 16, 16, W - 32, 250)
        y = 306
    else:
        W, x, col, title_size, kind_size, size, lead, chip = 880, 28, 306, 22, 13.5, 14, 21, 11
        shots = windows(t, item["sites"], 366, 24, W - 390, 312)
        y = 56
    icon = ICON_LOCK if item.get("private") else ICON_REPO
    body = (shots + f'<path transform="translate({x} {y - 15}) scale(1.1)" d="{icon}" fill="{t["muted"]}"/>'
            f'<text x="{x + 27}" y="{y}" class="sans" font-size="{title_size}" font-weight="700" fill="{t["accent"]}">{esc(item["title"])}</text>')
    y += 28
    for line in wrap(item["kind"], kind_size, col, 2):
        body += f'<text x="{x}" y="{y}" class="sans" font-size="{kind_size}" font-weight="600" fill="{t["text"]}">{esc(line)}</text>'
        y += 20
    y += 10
    for line in wrap(item["what"], size, col, 9):
        body += f'<text x="{x}" y="{y}" class="sans" font-size="{size}" fill="{t["muted"]}">{esc(line)}</text>'
        y += lead
    drawing, rows = chip_rows(t, x, 0, item["stack"], col, chip)
    height = rows * 29 - 7
    foot = y + 4 + height + 38 if compact else 336  # wide cards pin chips and link to the bottom edge
    chip_y = foot - 38 - height
    body += f'<g transform="translate(0 {chip_y})">{drawing}</g>'
    note = item.get("note") or ("private code" if item.get("private") else "open source")
    link = item["sites"][0][1] if len(item["sites"]) == 1 else f'{len(item["sites"])} live sites'
    body += (f'<text x="{x}" y="{foot}" class="mono" font-size="{13.5 if compact else 12}" fill="{t["accent"]}">↗ {esc(link)}</text>'
             f'<text x="{x + col}" y="{foot}" text-anchor="end" class="mono" font-size="{12.5 if compact else 11}" fill="{t["faint"]}">{note}</text>')
    H = int(foot + 24)
    return document(W, H, item["title"], item["what"], frame(t, W, H) + body)


def contact_sheet(t: dict, items: list[dict]) -> str:
    """Smaller windows for further live sites."""
    W, pad, gap, cols = (400, 16, 14, 2) if t["compact"] else (880, 28, 20, 3)
    w = (W - 2 * pad - (cols - 1) * gap) / cols
    h = w / 1.6 + 22
    step = h + 62
    body = eyebrow(t, pad, 38, "MORE LIVE SITES")
    for i, item in enumerate(items):
        x, y = pad + i % cols * (w + gap), 58 + i // cols * step
        body += (window(t, item["shot"], item["host"], x, y, w, h, 22)
                 + f'<text x="{x:.1f}" y="{y + h + 22:.1f}" class="sans" font-size="15" font-weight="700" fill="{t["text"]}">{esc(item["title"])}</text>'
                 + f'<text x="{x:.1f}" y="{y + h + 40:.1f}" class="sans" font-size="13" fill="{t["muted"]}">{esc(item["what"])}</text>')
    H = int(58 + math.ceil(len(items) / cols) * step)
    return document(W, H, "More live sites", ", ".join(i["title"] for i in items), frame(t, W, H) + body)
