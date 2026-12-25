#!/usr/bin/env python3
"""Generate the SVG cards used by the profile README.

``--static`` draws the project cards that carry screenshots into ``assets/``. It needs
no token; run it after editing the config and commit the result. Without arguments the
script reads every repository the token owner owns (public and private), checks the
public websites and writes the live cards, status pills and ``stats.json`` into
``live/``. Private repositories only ever appear as aggregate numbers, or through the
curated entries in ``profile.config.json``.

Usage:
    python scripts/generate.py --static
    METRICS_TOKEN=<token> python scripts/generate.py

The token needs read access to the owner's repositories (classic PAT with
``repo`` scope, or a fine-grained token with Metadata + Contents read on all
repositories). Standard library only.

Set PROFILE_CACHE=/some/path.json to cache the API response while iterating on
the design. Keep that file outside the repository: it contains private data.
"""

from __future__ import annotations

import datetime as dt
import concurrent.futures
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cards  # noqa: E402
from cards import CONFIG, plural  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
LIVE = ROOT / "live"  # refreshed by the workflow, published to the profile-metrics branch, not committed on main



# --------------------------------------------------------------------------- GitHub API

REPOS_QUERY = """
query($cursor: String) {
  viewer {
    login
    createdAt
    public: repositories(privacy: PUBLIC, ownerAffiliations: OWNER) { totalCount }
    private: repositories(privacy: PRIVATE, ownerAffiliations: OWNER) { totalCount }
    repositories(first: 50, after: $cursor, ownerAffiliations: OWNER,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        name isPrivate isFork description pushedAt createdAt stargazerCount homepageUrl
        primaryLanguage { name color }
        languages(first: 25, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } }
        repositoryTopics(first: 40) { nodes { topic { name } } }
        defaultBranchRef { target { ... on Commit { history { totalCount } } } }
      }
    }
  }
}"""

CONTRIB_QUERY = """
query($from: DateTime!, $to: DateTime!) {
  viewer {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
  }
}"""


# Expiry of the token used for this run, from GitHub's response header (fine-grained PATs send it).
TOKEN_EXPIRES: str | None = None


def graphql(token: str, query: str, variables: dict | None = None) -> dict:
    global TOKEN_EXPIRES
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-readme-generator"},
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                payload = json.load(response)
                TOKEN_EXPIRES = response.headers.get("github-authentication-token-expiration") or TOKEN_EXPIRES
            break
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError(f"GitHub API HTTP {error.code}; check METRICS_TOKEN permissions and expiry.") from None
            time.sleep(2 ** attempt)
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise RuntimeError("GitHub API did not respond; keeping the last successful snapshot.") from None
            time.sleep(2 ** attempt)
    if payload.get("errors"):
        raise RuntimeError("GitHub GraphQL returned errors; check the token's repository access.")
    return payload["data"]


def token_expiry_warning(header: str | None, now: dt.datetime, days: int = 14) -> str | None:
    """Return a GitHub Actions warning when the token expires within ``days``.

    An expired token makes every refresh fail and freezes the cards, so warn while
    there is still time to renew it. GitHub formats the header as
    ``2027-01-01 00:00:00 UTC`` (some responses use a numeric offset instead).
    """
    match = re.match(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})\s*(UTC|Z|[+-]\d{2}:?\d{2})?$", (header or "").strip())
    if not match:
        return None
    zone = match.group(3)
    if zone and zone not in ("UTC", "Z"):
        sign = 1 if zone[0] == "+" else -1
        tz = dt.timezone(sign * dt.timedelta(hours=int(zone[1:3]), minutes=int(zone[-2:])))
    else:
        tz = dt.timezone.utc
    expires = dt.datetime.fromisoformat(f"{match.group(1)}T{match.group(2)}").replace(tzinfo=tz)
    left = expires - now
    if left > dt.timedelta(days=days):
        return None
    when = f"{expires:%b} {expires.day}, {expires.year}"
    status = "has expired" if left.total_seconds() <= 0 else f"expires on {when} ({plural(left.days, 'day')} left)"
    # Annotation properties are comma-separated, so the title itself must not contain a comma.
    return (f"::warning title=Renew METRICS_TOKEN::METRICS_TOKEN {status}. "
            "Create a new fine-grained token and update the METRICS_TOKEN secret (see docs/analytics.md).")


def validate_inventory(data: dict) -> None:
    """Fail before publishing a partial snapshot or using another account's token."""
    if data["login"].casefold() != CONFIG["user"].casefold():
        raise RuntimeError("METRICS_TOKEN must belong to the configured GitHub user.")
    repos = data["repos"]
    if len({r["name"].casefold() for r in repos}) != len(repos):
        raise RuntimeError("Repository inventory changed during pagination; retry the refresh.")
    expected = data["inventory"]
    public = sum(not r["isPrivate"] for r in repos)
    if (len(repos) != expected["total"] or public != expected["public"]
            or len(repos) - public != expected["private"]):
        raise RuntimeError("Incomplete repository inventory; keeping the last successful snapshot.")


def fetch() -> dict:
    cache = os.environ.get("PROFILE_CACHE")
    if cache and Path(cache).exists():
        data = json.loads(Path(cache).read_text(encoding="utf-8"))
        validate_inventory(data)
        return data
    token = (os.environ.get("METRICS_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
    if not token:
        sys.exit("Set METRICS_TOKEN to an owner token with read access to ALL repositories, including future ones. See docs/analytics.md.")
    if any(ord(ch) < 33 or ord(ch) > 126 for ch in token):
        raise RuntimeError("METRICS_TOKEN contains internal whitespace or invalid characters; paste only the token.")
    repos, cursor, viewer = [], None, None
    seen_cursors = set()
    inventory = None
    while True:
        viewer = graphql(token, REPOS_QUERY, {"cursor": cursor})["viewer"]
        page = viewer["repositories"]
        counts = {"total": page["totalCount"], "public": viewer["public"]["totalCount"],
                  "private": viewer["private"]["totalCount"]}
        if inventory is not None and inventory != counts:
            raise RuntimeError("Repository inventory changed during refresh; retry.")
        inventory = counts
        repos.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
        if not cursor or cursor in seen_cursors:
            raise RuntimeError("GitHub returned an invalid pagination cursor.")
        seen_cursors.add(cursor)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    # GitHub contribution dates follow UTC. Use an explicit trailing-year window.
    since = now.replace(year=now.year - 1, day=min(now.day, 28)) if now.month == 2 and now.day == 29 else now.replace(year=now.year - 1)
    calendar = graphql(token, CONTRIB_QUERY, {"from": since.isoformat(), "to": now.isoformat()})["viewer"]["contributionsCollection"]["contributionCalendar"]
    data = {"login": viewer["login"], "createdAt": viewer["createdAt"], "repos": repos,
            "calendar": calendar, "inventory": inventory, "fetched_at": now.isoformat()}
    validate_inventory(data)
    if cache:
        Path(cache).write_text(json.dumps(data), encoding="utf-8")
    return data


def probe_site(item: dict) -> dict | None:
    """Check websites only: a Telegram landing page does not prove bot health."""
    parsed = urllib.parse.urlsplit(item["url"])
    if parsed.scheme != "https" or parsed.hostname in ("t.me", "telegram.me"):
        return None
    request = urllib.request.Request(item["url"], headers={"User-Agent": "profile-site-check/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            status = response.status
            response.read(1)
        return {"name": item["name"], "url": item["url"], "status": status,
                "state": "responding" if 200 <= status < 400 else "http_error"}
    except urllib.error.HTTPError as error:
        return {"name": item["name"], "url": item["url"], "status": error.code, "state": "http_error"}
    except (urllib.error.URLError, TimeoutError, OSError):
        return {"name": item["name"], "url": item["url"], "status": None, "state": "unreachable"}


def check_sites() -> list[dict]:
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        return [result for result in pool.map(probe_site, CONFIG["live"]) if result is not None]


# --------------------------------------------------------------------------- badges
# GitHub serves README images from other hosts through its camo proxy, which
# intermittently answers 504 for img.shields.io and skillicons.dev and then shows a
# broken image. Badges are therefore committed to assets/badges/. Only those marked
# "live" in the config are downloaded again on each refresh.

MAX_BADGE_BYTES = 200_000


def fetch_badge(url: str) -> bytes | None:
    """Download one badge; None unless the answer is a well-formed SVG of sane size."""
    request = urllib.request.Request(url, headers={"User-Agent": "profile-readme-generator",
                                                   "Accept": "image/svg+xml"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = response.read(MAX_BADGE_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    if len(body) > MAX_BADGE_BYTES or not body.lstrip().startswith(b"<svg"):
        return None
    try:
        ET.fromstring(body)
    except ET.ParseError:
        return None
    return body


def refresh_badges(target: Path) -> list[str]:
    """Write the badges that change (``live``) to ``target``; return the ids served from the committed copy."""
    failed = []
    for item in CONFIG["badges"]:
        if not item.get("live"):
            continue
        body = fetch_badge(item["url"])
        if body is None:
            failed.append(item["id"])
            body = (ASSETS / "badges" / f"{item['id']}.svg").read_bytes()
        target.mkdir(parents=True, exist_ok=True)
        (target / f"{item['id']}.svg").write_bytes(body)
    return failed


# --------------------------------------------------------------------------- analysis

def topics(repo: dict) -> list[str]:
    return [n["topic"]["name"] for n in (repo.get("repositoryTopics") or {}).get("nodes", [])]


def commits(repo: dict) -> int:
    ref = repo.get("defaultBranchRef") or {}
    return ((ref.get("target") or {}).get("history") or {}).get("totalCount", 0)


def code_bytes(repo: dict) -> int:
    return sum(e["size"] for e in repo["languages"]["edges"])


def parse_date(value: str) -> dt.date:
    return dt.date.fromisoformat(value[:10])


def primary_language(repos: list[dict]) -> tuple[str, str]:
    totals: dict[str, list] = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            entry = totals.setdefault(edge["node"]["name"], [0, edge["node"]["color"]])
            entry[0] += edge["size"]
    if not totals:
        return "Markdown", "#083fa1"
    name, (_, color) = max(totals.items(), key=lambda kv: kv[1][0])
    return name, color or "#8b949e"


def analyse(data: dict) -> dict:
    validate_inventory(data)
    owned = data["repos"]
    rules = CONFIG["exclude"]
    desc_rx = re.compile(rules["description_regex"])

    def excluded(repo: dict) -> bool:
        return (repo["name"] in rules["names"]
                or any(t in rules["topics"] for t in topics(repo))
                or bool(repo["description"] and desc_rx.search(repo["description"])))

    kept = [r for r in owned if not r["isFork"] and not excluded(r)]

    families: dict[str, list[dict]] = {}
    for repo in kept:
        key = next((p for p in CONFIG["families"] if re.search(p, repo["name"])), repo["name"])
        families.setdefault(key, []).append(repo)
    products = list(families.values())

    # Languages: one representative repository per product so mirrors do not double count.
    lang_bytes: dict[str, int] = {}
    lang_color: dict[str, str] = {}
    for family in products:
        rep = max(family, key=code_bytes)
        for edge in rep["languages"]["edges"]:
            name = edge["node"]["name"]
            lang_bytes[name] = lang_bytes.get(name, 0) + edge["size"]
            lang_color[name] = edge["node"]["color"] or "#8b949e"
    total_bytes = sum(lang_bytes.values()) or 1
    ranked = sorted(lang_bytes.items(), key=lambda kv: -kv[1])
    languages = [{"name": n, "pct": 100 * b / total_bytes, "color": lang_color[n]} for n, b in ranked[:9]]
    rest = sum(b for _, b in ranked[9:])
    if rest:
        languages.append({"name": "Other", "pct": 100 * rest / total_bytes, "color": "#8b949e"})

    # Focus areas: topics of each product (union over its repositories).
    product_topics = [set(t for repo in family for t in topics(repo)) for family in products]
    focus = []
    for area in CONFIG["focus"]:
        wanted = set(area["topics"])
        focus.append({"label": area["label"], "count": sum(1 for ts in product_topics if ts & wanted)})
    focus.sort(key=lambda f: -f["count"])

    # Contribution calendar.
    days = [(parse_date(d["date"]), d["contributionCount"])
            for w in data["calendar"]["weeks"] for d in w["contributionDays"]]
    if not days:
        raise RuntimeError("GitHub returned an empty contribution calendar.")
    days.sort()
    updated = dt.datetime.fromisoformat(data["fetched_at"]).astimezone(dt.timezone.utc)
    today = updated.date()
    counts = {d: c for d, c in days if d <= today}
    if not counts:
        raise RuntimeError("GitHub returned no contribution days before the refresh date.")
    start = min(counts)
    days = [(start + dt.timedelta(days=i), counts.get(start + dt.timedelta(days=i), 0))
            for i in range((today - start).days + 1)]
    active = [d for d, c in days if c > 0]
    longest = run = 0
    for _, c in days:
        run = run + 1 if c > 0 else 0
        longest = max(longest, run)
    current, cursor = 0, today if counts.get(today, 0) > 0 else today - dt.timedelta(days=1)
    while counts.get(cursor, 0) > 0:
        current += 1
        cursor -= dt.timedelta(days=1)
    joined = parse_date(data["createdAt"])
    window_start = max(today - dt.timedelta(days=89), joined)
    window = [(d, c) for d, c in days if d >= window_start]
    peak_day, peak = max(window, key=lambda dc: dc[1])

    def card_meta(repos: list[dict], override: str | None = None) -> dict:
        lang, color = primary_language(repos)
        if override:  # e.g. a repo whose build output makes HTML look like the main language
            color = next((e["node"]["color"] for r in repos for e in r["languages"]["edges"]
                          if e["node"]["name"] == override), color)
            lang = override
        return {"commits": sum(commits(r) for r in repos), "repos": len(repos), "language": lang, "color": color,
                "pushed": max(parse_date(r["pushedAt"] or r["createdAt"]) for r in repos)}

    by_name = {r["name"]: r for r in owned}
    featured = []
    for item in CONFIG["featured"]:
        repo = by_name.get(item["repo"])
        if repo and not repo["isPrivate"]:
            featured.append({**item, **card_meta([repo], item.get("language")), "url": f"https://github.com/{data['login']}/{repo['name']}"})

    private = []
    for item in CONFIG["private"]:
        matched = [r for r in kept if r["isPrivate"] and re.search(item["match"], r["name"])]
        if matched:
            private.append({**item, **card_meta(matched)})

    public = sum(1 for r in owned if not r["isPrivate"])
    return {
        "login": data["login"],
        "today": today,
        "updated_at": updated.isoformat(),
        "updated_label": f"{updated:%b} {updated.day}, {updated:%H:%M} UTC",
        "repos": len(owned),
        "public": public,
        "private": len(owned) - public,
        "commits": sum(commits(r) for r in owned if not r["isFork"]),
        "products": len(products),
        "language_count": len(lang_bytes),
        "languages": languages,
        "focus": focus,
        "contributions": data["calendar"]["totalContributions"],
        "active_days": len(active),
        "first_active": active[0] if active else today,
        "longest": longest,
        "current": current,
        "window": window,
        "window_total": sum(c for _, c in window),
        "peak": peak,
        "peak_day": peak_day,
        "featured": featured,
        "private_cards": private,
    }


# --------------------------------------------------------------------------- main

def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def render_static() -> None:
    """Cards with screenshots: they change only with the config."""
    for name, t in cards.VARIANTS.items():
        for item in CONFIG["projects"]:
            write(ASSETS / "projects" / f"{item['id']}-{name}.svg", cards.showcase(t, item))
        write(ASSETS / f"more-sites-{name}.svg", cards.contact_sheet(t, CONFIG["contact_sheet"]))


def main() -> None:
    if "--static" in sys.argv[1:]:
        return render_static()
    a = analyse(fetch())
    warning = token_expiry_warning(TOKEN_EXPIRES, dt.datetime.now(dt.timezone.utc))
    if warning:
        print(warning)
    a["site_checks"] = check_sites()
    a["live"] = sum(site["state"] == "responding" for site in a["site_checks"])
    for site in a["site_checks"]:
        write(LIVE / "status" / f"{slugify(site['name'])}.svg", cards.status_badge(site, a["updated_label"]))
    failed = refresh_badges(LIVE / "badges")
    if failed:
        print(f"::warning title=Badges kept from last copy::Could not download {', '.join(failed)}; "
              "the committed copies are shown instead.")
    for name, t in cards.VARIANTS.items():
        for card in ("hero", "stats", "languages", "focus", "activity", "footer"):
            draw = getattr(cards, card if card in ("hero", "footer") else f"{card}_card")
            write(LIVE / f"{card}-{name}.svg", draw(t, a))
        for item in a["featured"]:
            write(LIVE / "cards" / f"{slugify(item['repo'])}-{name}.svg", cards.project_card(t, item, private=False))
        for item in a["private_cards"]:
            write(LIVE / "cards" / f"private-{slugify(item['title'])}-{name}.svg", cards.project_card(t, item, private=True))

    summary = {key: a[key] for key in ("repos", "public", "private", "commits", "products", "live", "language_count",
                                       "contributions", "active_days", "longest", "current", "window_total", "peak")}
    summary.update(updated=a["today"].isoformat(), updated_at=a["updated_at"],
                   source="GitHub GraphQL API", scope="token-accessible owned repositories, including forks",
                   commit_scope="sum of non-fork default-branch histories, all authors; mirrors may overlap",
                   product_scope="non-fork repositories after configured exclusions and family grouping",
                   streak_scope="GitHub contribution calendar, trailing 12 months, UTC dates",
                   site_checks=a["site_checks"], languages=a["languages"], focus=a["focus"])
    write(LIVE / "stats.json", json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

