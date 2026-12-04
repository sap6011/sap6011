#!/usr/bin/env python3
"""Terminal-style SVG cards for a GitHub profile README.

Free, self-hosted: runs inside GitHub Actions with the built-in token.

Usage
  python scripts/generate_cards.py                 # live data (needs GH_TOKEN)
  python scripts/generate_cards.py --dump snap.json  # live data + save raw snapshot
  python scripts/generate_cards.py --demo snap.json  # render from a saved snapshot
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import io
import json
import os
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
CONFIG = ROOT / "config.json"
README = ROOT / "README.md"

# ---------- look and feel ----------
T = {
    "bg": "#0d1117",
    "bar": "#161b22",
    "border": "#30363d",
    "accent_border": "#2f81f7",
    "fg": "#c9d1d9",
    "title": "#e6edf3",
    "muted": "#8b949e",
    "dim": "#484f58",
    "rule": "#21262d",
    "blue": "#58a6ff",
    "green": "#3fb950",
    "heat": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
}
FONT = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'DejaVu Sans Mono', 'Liberation Mono', monospace"
FS = 14            # base font size
CW = FS * 0.6      # monospace char width
LH = 19            # line height
WIDTH = 900        # card width (README scales it to fit)
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
FALLBACK_ART = [
    "  ____  _  __",
    " / ___|| |/ /",
    " \\___ \\| ' / ",
    "  ___) | . \\ ",
    " |____/|_|\\_\\",
]


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def clip(s: str, n: int) -> str:
    s = s or ""
    return s if len(s) <= n else s[: max(0, n - 1)] + "…"


# ---------- data ----------
PROFILE_Q = """
query($login: String!) {
  user(login: $login) {
    login name location createdAt avatarUrl(size: 120)
    followers { totalCount }
    following { totalCount }
    pinnedItems(first: 6, types: REPOSITORY) { nodes { ... on Repository { name } } }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}"""

REPOS_Q = """
query($login: String!, $after: String) {
  user(login: $login) {
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, privacy: PUBLIC,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        name description url isFork stargazerCount
        primaryLanguage { name color }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } }
      }
    }
  }
}"""


def gql(query: str, variables: dict, token: str) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if payload.get("errors"):
        sys.exit("GraphQL error: " + json.dumps(payload["errors"], indent=2))
    return payload["data"]


def fetch_snapshot(login: str, token: str) -> dict:
    u = gql(PROFILE_Q, {"login": login}, token)["user"]
    repos, after, total = [], None, 0
    while True:
        page = gql(REPOS_Q, {"login": login, "after": after}, token)["user"]["repositories"]
        total = page["totalCount"]
        for n in page["nodes"]:
            repos.append({
                "name": n["name"], "description": n["description"] or "", "url": n["url"],
                "fork": n["isFork"], "stars": n["stargazerCount"],
                "language": n["primaryLanguage"],
                "languages": [{"name": e["node"]["name"], "color": e["node"]["color"], "size": e["size"]}
                              for e in n["languages"]["edges"]],
            })
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]
    cal = u["contributionsCollection"]["contributionCalendar"]
    return {
        "login": u["login"], "name": u["name"], "location": u["location"], "created_at": u["createdAt"],
        "avatar_url": u["avatarUrl"], "followers": u["followers"]["totalCount"],
        "following": u["following"]["totalCount"], "repo_count": total, "repos": repos,
        "pinned": [p["name"] for p in u["pinnedItems"]["nodes"] if p],
        "calendar": {
            "total": cal["totalContributions"],
            "weeks": [[{"date": d["date"], "count": d["contributionCount"],
                        "level": LEVELS.get(d["contributionLevel"], 0)} for d in w["contributionDays"]]
                      for w in cal["weeks"]],
        },
    }


# ---------- stats ----------
def uptime(created_iso: str, now: dt.datetime) -> str:
    c = dt.datetime.fromisoformat(created_iso.replace("Z", "+00:00"))
    months = (now.year - c.year) * 12 + now.month - c.month - (1 if now.day < c.day else 0)
    y, m = divmod(max(months, 0), 12)
    parts = []
    if y:
        parts.append(f"{y} year{'s' if y != 1 else ''}")
    if m or not y:
        parts.append(f"{m} month{'s' if m != 1 else ''}")
    return ", ".join(parts) + " on GitHub"


def contribution_stats(cal: dict) -> dict:
    days = sorted((d for w in cal["weeks"] for d in w), key=lambda d: d["date"])
    best = run = 0
    for d in days:
        run = run + 1 if d["count"] > 0 else 0
        best = max(best, run)
    i = len(days) - 1
    if i >= 0 and days[i]["count"] == 0:  # today isn't over yet
        i -= 1
    streak = 0
    while i >= 0 and days[i]["count"] > 0:
        streak += 1
        i -= 1
    year = days[-1]["date"][:4] if days else str(dt.date.today().year)
    return {
        "total": cal["total"],
        "active_days": sum(1 for d in days if d["count"] > 0),
        "streak": streak,
        "best": best,
        "year": year,
        "this_year": sum(d["count"] for d in days if d["date"].startswith(year)),
    }


def language_shares(repos: list, exclude: list) -> list:
    sizes, colors = Counter(), {}
    for r in repos:
        if r["fork"]:
            continue
        for l in r["languages"]:
            if l["name"] in exclude:
                continue
            sizes[l["name"]] += l["size"]
            colors[l["name"]] = l["color"] or T["muted"]
    total = sum(sizes.values()) or 1
    return [{"name": n, "color": colors[n], "pct": 100 * s / total} for n, s in sizes.most_common()]


def pick_projects(snap: dict, cfg: dict) -> list:
    by_name = {r["name"].lower(): r for r in snap["repos"]}
    wanted = cfg.get("projects") or snap.get("pinned") or []
    chosen = [by_name[n.lower()] for n in wanted if n.lower() in by_name]
    if not chosen:
        chosen = [r for r in snap["repos"] if not r["fork"] and r["name"].lower() != snap["login"].lower()]
    return chosen[: cfg.get("max_projects", 6)]


# ---------- svg helpers ----------
def svg_open(h: int, title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{h}" viewBox="0 0 {WIDTH} {h}" '
            f'font-family="{FONT}" font-size="{FS}" role="img" aria-label="{esc(title)}">'
            f'<title>{esc(title)}</title>')


def line(x: float, y: float, segs: list, size: int = FS) -> str:
    """segs: list of (text, color, bold?)"""
    bold = ' font-weight="700"'
    spans = "".join(
        f'<tspan fill="{s[1]}"{bold if len(s) > 2 and s[2] else ""}>{esc(s[0])}</tspan>' for s in segs
    )
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" xml:space="preserve">{spans}</text>'


def window(h: int, command: str, user: str) -> tuple[str, int]:
    """Terminal window chrome. Returns (svg, y of first content line)."""
    s = [
        '<defs><clipPath id="w"><rect width="100%" height="100%" rx="10"/></clipPath></defs>',
        '<g clip-path="url(#w)">',
        f'<rect width="{WIDTH}" height="{h}" fill="{T["bg"]}"/>',
        f'<rect width="{WIDTH}" height="34" fill="{T["bar"]}"/>',
        f'<line x1="0" y1="34" x2="{WIDTH}" y2="34" stroke="{T["border"]}"/>',
        '</g>',
        f'<rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{h - 1}" rx="10" fill="none" stroke="{T["border"]}"/>',
    ]
    for i, c in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        s.append(f'<circle cx="{20 + i * 20}" cy="17" r="6" fill="{c}"/>')
    s.append(f'<text x="{WIDTH / 2}" y="22" text-anchor="middle" font-size="12" fill="{T["muted"]}">{esc(user)}@github: ~</text>')
    s.append(line(28, 68, [("$ ", T["green"], True), (command, T["title"], True)]))
    return "".join(s), 68


# ---------- ascii art ----------
def avatar_art(url: str, cols: int, rows: int):
    """Turn the avatar into coloured ASCII. Returns list of rows of (char, color) or None."""
    try:
        from PIL import Image
        with urllib.request.urlopen(url, timeout=20) as r:
            img = Image.open(io.BytesIO(r.read())).convert("RGB")
    except Exception as e:  # no Pillow / no network: fall back to text art
        print(f"avatar art skipped: {e}", file=sys.stderr)
        return None
    return image_to_art(img, cols, rows)


def image_to_art(img, cols: int, rows: int):
    from PIL import Image
    side = min(img.size)
    img = img.crop(((img.width - side) // 2, (img.height - side) // 2,
                    (img.width + side) // 2, (img.height + side) // 2))
    edge = [img.getpixel((x, y)) for x in range(img.width) for y in (0, img.height - 1)]
    bg = Counter(edge).most_common(1)[0][0]
    small = img.resize((cols, rows), Image.BOX)
    dist = [[sum((a - b) ** 2 for a, b in zip(small.getpixel((x, y)), bg)) ** 0.5 for x in range(cols)]
            for y in range(rows)]
    top = max(max(r) for r in dist) or 1
    ramp = ".:-=+*#%@"
    art = []
    for y in range(rows):
        row = []
        for x in range(cols):
            d = dist[y][x] / top
            if d < 0.22:
                row.append((" ", None))
                continue
            r, g, b = small.getpixel((x, y))
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255
            if lum < 0.35:  # keep dark pixels visible on a dark card
                k = 0.35 / max(lum, 0.05)
                r, g, b = (min(255, int(v * k + 40)) for v in (r, g, b))
            row.append((ramp[min(len(ramp) - 1, int(d * len(ramp)))], f"#{r:02x}{g:02x}{b:02x}"))
        art.append(row)
    return art


def render_art(art, x: float, y: float) -> str:
    out = []
    for i, row in enumerate(art):
        segs, cur, buf = [], None, ""
        for ch, col in row:
            col = col or T["bg"]
            if col != cur and buf:
                segs.append((buf, cur))
                buf = ""
            cur = col
            buf += ch
        if buf:
            segs.append((buf, cur))
        out.append(line(x, y + i * LH, segs))
    return "".join(out)


# ---------- cards ----------
def kv(key: str, value: str, width: int) -> list:
    prefix = f". {key}: "
    value = str(value)
    room = width - len(prefix) - 1
    if len(value) > room - 1:
        value = clip(value, room - 1)
    dots = width - len(prefix) - len(value) - 1
    return [(". ", T["dim"]), (f"{key}: ", T["blue"]), ("." * dots + " ", T["dim"]), (value, T["fg"])]


def section(title: str, width: int) -> list:
    return [("- ", T["dim"]), (title, T["blue"], True), (" " + "─" * (width - len(title) - 3), T["dim"])]


def neofetch_card(snap, cfg, st, langs, art) -> str:
    W = 59
    half = (W - 3) // 2
    user = snap["login"]
    rows = [
        [(f"{user}@github", T["blue"], True), (" " + "─" * (W - len(user) - 8), T["dim"])],
        kv("Name", cfg.get("name") or snap["name"] or user, W),
        kv("Role", cfg.get("role", ""), W),
        kv("Host", cfg.get("host", ""), W),
        kv("Location", cfg.get("location") or snap["location"] or "Earth", W),
        kv("Uptime", uptime(snap["created_at"], dt.datetime.now(dt.timezone.utc)), W),
        kv("Languages", ", ".join(l["name"] for l in langs[:3]) or "-", W),
        [],
        section("Contact", W),
        *[kv(k, v, W) for k, v in cfg.get("contacts", [])],
        [],
        section("GitHub Stats", W),
        kv("Repos", snap["repo_count"], half) + [(" | ", T["dim"])] +
        kv("Stars", sum(r["stars"] for r in snap["repos"] if not r["fork"]), half),
        kv("Followers", snap["followers"], half) + [(" | ", T["dim"])] + kv("Following", snap["following"], half),
        kv("Contributions", st["total"], half) + [(" | ", T["dim"])] + kv("Active days", st["active_days"], half),
        kv("Streak", f"{st['streak']}d", half) + [(" | ", T["dim"])] + kv("Best streak", f"{st['best']}d", half),
    ]
    top, info_x = 48, 370
    first = top + 40
    h = first + len(rows) * LH + 52
    s = [svg_open(h, f"{user} neofetch"),
         f'<rect x="1" y="1" width="{WIDTH - 2}" height="{h - 2}" rx="12" fill="{T["bg"]}" '
         f'stroke="{T["accent_border"]}" stroke-opacity="0.55" stroke-width="1.5"/>',
         line(28, top, [(f"{user}@github", T["blue"], True), (":~$ ", T["fg"]), ("neofetch", T["title"])], 13)]
    # art, vertically centred against the info block
    art_h = len(art) * LH
    art_y = first + max(0, (len(rows) * LH - art_h) / 2)
    s.append(render_art(art, 28, art_y))
    for i, segs in enumerate(rows):
        if segs:
            s.append(line(info_x, first + i * LH, segs))
    py = h - 22
    s.append(line(28, py, [(f"{user}@github", T["blue"], True), (":~$", T["fg"])], 13))
    cx = 28 + (len(user) + 10) * 13 * 0.6
    s.append(f'<rect x="{cx:.1f}" y="{py - 11}" width="8" height="14" fill="{T["fg"]}">'
             '<animate attributeName="opacity" values="1;1;0;0" dur="1.1s" repeatCount="indefinite"/></rect>')
    s.append("</svg>")
    return "".join(s)


def projects_card(snap, projects) -> str:
    row_h, start = 40, 108
    h = start + len(projects) * row_h - 4
    chrome, _ = window(h, "ls ~/projects", snap["login"])
    s = [svg_open(h, "projects"), chrome]
    for i, r in enumerate(projects):
        y = start + i * row_h
        color = (r["language"] or {}).get("color") or T["muted"]
        s.append(f'<text x="28" y="{y}" font-size="12" fill="{T["green"]}" fill-opacity="0.75">drwx</text>')
        s.append(f'<circle cx="86" cy="{y - 4.5}" r="6" fill="{color}"/>')
        s.append(line(102, y, [(clip(r["name"], 30) + "/", T["blue"], True)]))
        if r["description"]:
            s.append(f'<text x="378" y="{y}" font-size="13" fill="{T["muted"]}">{esc(clip(r["description"].split(". ")[0], 50))}</text>')
        s.append(f'<text x="{WIDTH - 28}" y="{y}" text-anchor="end" font-size="13" fill="{T["green"]}">★ {r["stars"]}</text>')
        if i < len(projects) - 1:
            s.append(f'<line x1="28" y1="{y + 16}" x2="{WIDTH - 28}" y2="{y + 16}" stroke="{T["rule"]}"/>')
    s.append("</svg>")
    return "".join(s)


def languages_card(snap, langs, n: int) -> str:
    langs = langs[:n]
    row_h, start = 36, 110
    h = start + max(1, len(langs)) * row_h - 8
    chrome, _ = window(h, "cat languages.txt", snap["login"])
    s = [svg_open(h, "languages"), chrome]
    bx, bw = 250, WIDTH - 250 - 100
    for i, l in enumerate(langs):
        y = start + i * row_h
        pct = l["pct"]
        label = f"{pct:.0f}%" if pct >= 1 else "<1%"
        s.append(f'<circle cx="34" cy="{y - 5}" r="7" fill="{l["color"]}"/>')
        s.append(line(52, y, [(l["name"], T["title"], True)]))
        s.append(f'<rect x="{bx}" y="{y - 11}" width="{bw}" height="12" rx="6" fill="{T["rule"]}"/>')
        s.append(f'<rect x="{bx}" y="{y - 11}" width="{max(8, bw * pct / 100):.1f}" height="12" rx="6" fill="{l["color"]}"/>')
        s.append(f'<text x="{WIDTH - 28}" y="{y}" text-anchor="end" font-size="13" fill="{T["muted"]}">{esc(label)}</text>')
    if not langs:
        s.append(f'<text x="28" y="{start}" fill="{T["muted"]}">no language data yet</text>')
    s.append("</svg>")
    return "".join(s)


def activity_card(snap, st, weeks_n: int) -> str:
    weeks = snap["calendar"]["weeks"][-weeks_n:]
    cell, gap = 14, 4
    gx, gy = 28, 96
    h = gy + 7 * (cell + gap) + 52
    chrome, _ = window(h, f"git log --since={weeks_n}.weeks", snap["login"])
    s = [svg_open(h, "contribution activity"), chrome]
    for wi, week in enumerate(weeks):
        for d in week:
            row = dt.date.fromisoformat(d["date"]).isoweekday() % 7  # Sunday on top
            s.append(f'<rect x="{gx + wi * (cell + gap)}" y="{gy + row * (cell + gap)}" width="{cell}" '
                     f'height="{cell}" rx="3" fill="{T["heat"][d["level"]]}"/>')
    sx = gx + weeks_n * (cell + gap) + 60
    stats = [("CURRENT STREAK", f"{st['streak']} day{'s' if st['streak'] != 1 else ''}"),
             ("LONGEST STREAK · 12 MO", f"{st['best']} days"),
             (f"CONTRIBUTIONS IN {st['year']}", f"{st['this_year']:,}")]
    for i, (label, val) in enumerate(stats):
        y = gy + 10 + i * 54
        s.append(f'<text x="{sx}" y="{y}" font-size="11" letter-spacing="1.5" fill="{T["muted"]}">{esc(label)}</text>')
        s.append(f'<text x="{sx}" y="{y + 24}" font-size="22" font-weight="700" fill="{T["title"]}">{esc(val)}</text>')
    s.append("</svg>")
    return "".join(s)


# ---------- readme ----------
def update_readme(projects) -> None:
    if not README.exists():
        return
    text = README.read_text(encoding="utf-8")
    links = " · ".join(f'<a href="{esc(r["url"])}">{esc(r["name"])}</a>' for r in projects)
    new = re.sub(r"(<!-- PROJECT_LINKS:START -->).*?(<!-- PROJECT_LINKS:END -->)",
                 lambda m: f"{m.group(1)}\n{links}\n{m.group(2)}", text, flags=re.S)
    if new != text:
        README.write_text(new, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", help="render from a saved snapshot JSON instead of the API")
    ap.add_argument("--dump", help="save the fetched snapshot to this path")
    ap.add_argument("--avatar", help="local image to use for the ASCII art (testing)")
    args = ap.parse_args()

    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    if args.demo:
        snap = json.loads(Path(args.demo).read_text(encoding="utf-8"))
    else:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not token:
            sys.exit("Set GH_TOKEN (the workflow does this for you).")
        snap = fetch_snapshot(cfg["username"], token)
        if args.dump:
            Path(args.dump).write_text(json.dumps(snap, indent=2), encoding="utf-8")

    st = contribution_stats(snap["calendar"])
    langs = language_shares(snap["repos"], cfg.get("exclude_languages", []))
    projects = pick_projects(snap, cfg)

    cols, rows = 36, 16
    art = None
    if cfg.get("ascii_art", "avatar") == "avatar":
        if args.avatar:
            from PIL import Image
            art = image_to_art(Image.open(args.avatar).convert("RGB"), cols, rows)
        elif snap.get("avatar_url") and not args.demo:
            art = avatar_art(snap["avatar_url"], cols, rows)
    if art is None:
        text_rows = cfg.get("ascii_text") or FALLBACK_ART
        art = [[(ch, T["blue"]) for ch in r] for r in text_rows]

    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "neofetch.svg").write_text(neofetch_card(snap, cfg, st, langs, art), encoding="utf-8")
    (ASSETS / "projects.svg").write_text(projects_card(snap, projects), encoding="utf-8")
    (ASSETS / "languages.svg").write_text(languages_card(snap, langs, cfg.get("max_languages", 5)), encoding="utf-8")
    (ASSETS / "activity.svg").write_text(activity_card(snap, st, cfg.get("heatmap_weeks", 26)), encoding="utf-8")
    update_readme(projects)
    print(f"cards written: {st['total']} contributions, {len(projects)} projects, {len(langs)} languages")


if __name__ == "__main__":
    main()
