#!/usr/bin/env python3
"""Animated terminal-style SVG cards for a GitHub profile README.

Free and self-hosted: runs in GitHub Actions with the built-in token.
Text content lives in config.json; live numbers come from the GitHub API.

Usage
  python scripts/generate_cards.py                   # live data (needs GH_TOKEN)
  python scripts/generate_cards.py --dump snap.json  # live data + save raw snapshot
  python scripts/generate_cards.py --demo snap.json  # render from a saved snapshot
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
CONFIG = ROOT / "config.json"

# ---------- look and feel ----------
C = {
    "bg": "#0d1117", "panel": "#161b22", "bar": "#161b22", "border": "#30363d", "rule": "#21262d",
    "fg": "#c9d1d9", "title": "#f0f6fc", "muted": "#8b949e", "dim": "#484f58",
    "blue": "#58a6ff", "purple": "#bc8cff", "cyan": "#39c5cf", "green": "#3fb950",
    "orange": "#f0883e", "pink": "#ff7b72", "magenta": "#f778ba", "yellow": "#e3b341",
    "heat": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
}
ACCENT = {
    "blue": ("#58a6ff", "#bc8cff"),
    "green": ("#3fb950", "#39c5cf"),
    "orange": ("#f0883e", "#f778ba"),
    "purple": ("#bc8cff", "#58a6ff"),
}
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'DejaVu Sans Mono', 'Liberation Mono', monospace"
W = 900
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

BASE_CSS = """
text{font-family:%s}
.f{animation:f .55s ease-out both}
@keyframes f{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
.blink{animation:blink 1.1s steps(1) infinite}
@keyframes blink{50%%{opacity:0}}
@media (prefers-reduced-motion: reduce){*{animation:none!important}}
""" % MONO


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def wrap(text: str, n: int) -> list[str]:
    out, cur = [], ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > n:
            out.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}" if cur else word
    if cur:
        out.append(cur)
    return out


def d(sec: float) -> str:
    return f' style="animation-delay:{sec:.2f}s"'


# ---------- data ----------
PROFILE_Q = """
query($login: String!) {
  user(login: $login) {
    login name location createdAt
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC) { totalCount }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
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
    cal = u["contributionsCollection"]["contributionCalendar"]
    return {
        "login": u["login"], "name": u["name"], "location": u["location"], "created_at": u["createdAt"],
        "followers": u["followers"]["totalCount"], "repo_count": u["repositories"]["totalCount"],
        "calendar": {
            "total": cal["totalContributions"],
            "weeks": [[{"date": x["date"], "count": x["contributionCount"],
                        "level": LEVELS.get(x["contributionLevel"], 0)} for x in w["contributionDays"]]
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
    days = sorted((x for w in cal["weeks"] for x in w), key=lambda x: x["date"])
    best = run = 0
    for x in days:
        run = run + 1 if x["count"] > 0 else 0
        best = max(best, run)
    i = len(days) - 1
    if i >= 0 and days[i]["count"] == 0:  # today isn't over yet
        i -= 1
    streak = 0
    while i >= 0 and days[i]["count"] > 0:
        streak += 1
        i -= 1
    return {"total": cal["total"], "active_days": sum(1 for x in days if x["count"] > 0),
            "streak": streak, "best": best}


# ---------- shared svg pieces ----------
def svg_open(h: int, label: str, css: str = "") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" '
            f'role="img" aria-label="{esc(label)}"><title>{esc(label)}</title><style>{BASE_CSS}{css}</style>')


def frame(h: int, c1: str, c2: str, title: str) -> str:
    """Card background, rotating gradient border and terminal title bar."""
    return (
        f'<defs><linearGradient id="bd" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{c1}"/><stop offset=".5" stop-color="{C["border"]}"/>'
        f'<stop offset="1" stop-color="{c2}"/>'
        f'<animateTransform attributeName="gradientTransform" type="rotate" values="0 .5 .5;360 .5 .5" '
        f'dur="8s" repeatCount="indefinite"/></linearGradient>'
        f'<clipPath id="card"><rect width="{W}" height="{h}" rx="14"/></clipPath></defs>'
        f'<g clip-path="url(#card)"><rect width="{W}" height="{h}" fill="{C["bg"]}"/>'
        f'<rect width="{W}" height="36" fill="{C["bar"]}"/>'
        f'<line x1="0" y1="36" x2="{W}" y2="36" stroke="{C["rule"]}"/></g>'
        f'<rect x="1" y="1" width="{W - 2}" height="{h - 2}" rx="13" fill="none" stroke="url(#bd)" stroke-width="2"/>'
        + "".join(f'<circle cx="{22 + i * 20}" cy="18" r="6" fill="{col}"/>'
                  for i, col in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]))
        + f'<text x="{W / 2}" y="23" text-anchor="middle" font-size="12" fill="{C["muted"]}">{esc(title)}</text>'
    )


def prompt(x: float, y: float, cmd: str, delay: float = 0) -> str:
    return (f'<text x="{x}" y="{y}" font-size="14" font-weight="700" class="f"{d(delay)}>'
            f'<tspan fill="{C["green"]}">$ </tspan><tspan fill="{C["title"]}">{esc(cmd)}</tspan></text>')


def sheen(h: int, y0: int = 37) -> str:
    """A soft light sweep across the card body, on a loop."""
    return (f'<defs><linearGradient id="sh" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
            f'<stop offset=".5" stop-color="#fff" stop-opacity=".05"/><stop offset="1" stop-color="#fff" stop-opacity="0"/>'
            f'</linearGradient></defs><g clip-path="url(#card)"><rect x="-260" y="{y0}" width="260" height="{h - y0}" '
            f'fill="url(#sh)" transform="skewX(-12)"><animate attributeName="x" values="-300;{W + 300}" dur="7s" '
            f'repeatCount="indefinite"/></rect></g>')


def chips(x: float, y: float, labels: list, color: str, delay0: float = 0, size: int = 12, max_x: float = W - 32):
    out, cx, cy = [], x, y
    cw = size * 0.6
    for i, lab in enumerate(labels):
        w = len(lab) * cw + 20
        if cx + w > max_x:
            cx, cy = x, cy + 32
        out.append(
            f'<g class="f"{d(delay0 + i * 0.06)}><rect x="{cx:.1f}" y="{cy - 16}" width="{w:.1f}" height="24" rx="12" '
            f'fill="{color}" fill-opacity=".12" stroke="{color}" stroke-opacity=".45"/>'
            f'<text x="{cx + 10:.1f}" y="{cy}" font-size="{size}" fill="{color}">{esc(lab)}</text></g>')
        cx += w + 8
    return "".join(out), cy


# ---------- hero ----------
PIXELS = {
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
}


def kv(key: str, value: str, width: int, vcolor: str = C["fg"]) -> str:
    prefix = f". {key}: "
    value = str(value)
    room = width - len(prefix) - 2
    if len(value) > room:
        value = value[: room - 1] + "…"
    dots = width - len(prefix) - len(value) - 1
    return (f'<tspan fill="{C["dim"]}">. </tspan><tspan fill="{C["blue"]}">{esc(key)}: </tspan>'
            f'<tspan fill="{C["dim"]}">{"." * dots} </tspan><tspan fill="{vcolor}">{esc(value)}</tspan>')


def section(title: str, width: int) -> str:
    return (f'<tspan fill="{C["dim"]}">- </tspan><tspan fill="{C["purple"]}" font-weight="700">{esc(title)}</tspan>'
            f'<tspan fill="{C["dim"]}"> {"─" * (width - len(title) - 3)}</tspan>')


def hero_card(snap, cfg, st) -> str:
    user = snap["login"]
    Wc = 62
    rows = [
        f'<tspan fill="{C["blue"]}" font-weight="700">{esc(user)}@github</tspan>'
        f'<tspan fill="{C["dim"]}"> {"─" * (Wc - len(user) - 8)}</tspan>',
        kv("Name", cfg.get("name") or snap["name"] or user, Wc, C["title"]),
        kv("Role", cfg.get("role", ""), Wc),
        kv("Host", cfg.get("host", ""), Wc),
        kv("Location", cfg.get("location") or snap["location"] or "Earth", Wc),
        kv("Uptime", uptime(snap["created_at"], dt.datetime.now(dt.timezone.utc)), Wc),
        kv("Stack", cfg.get("stack_line", ""), Wc),
        "",
        section("Now", Wc),
        *[kv(k, v, Wc, C["green"] if k.lower() == "status" else C["fg"]) for k, v in cfg.get("now", [])],
        "",
        section("Activity", Wc),
        kv("Contributions", f"{st['total']:,} in the last 12 months", Wc),
        kv("Streak", f"{st['streak']}d now · best {st['best']}d · {st['active_days']} active days", Wc),
    ]
    lh, top, ix = 19, 104, 318
    h = top + len(rows) * lh + 46
    css = """
.px{animation:pop .45s cubic-bezier(.3,1.7,.5,1) both;transform-box:fill-box;transform-origin:center}
@keyframes pop{from{opacity:0;transform:scale(.1)}to{opacity:1;transform:none}}
.tg{opacity:0;animation:cyc 9s infinite}
@keyframes cyc{0%{opacity:0;transform:translateY(6px)}4%,30%{opacity:1;transform:none}34%,100%{opacity:0}}
@media (prefers-reduced-motion: reduce){.tg{opacity:0}.tg0{opacity:1}}
"""
    s = [svg_open(h, f"{user} neofetch", css), frame(h, C["blue"], C["purple"], f"{user}@github: ~")]
    # typed command
    cmd_x = 32 + len(f"{user}@github:~$ ") * 8.4
    s.append(f'<defs><clipPath id="type"><rect x="{cmd_x}" y="52" height="24" width="80">'
             f'<animate attributeName="width" values="0;8.4;16.8;25.2;33.6;42;50.4;58.8;67.2;80" '
             f'dur=".9s" calcMode="discrete" fill="freeze"/></rect></clipPath>'
             f'<linearGradient id="pg" gradientUnits="userSpaceOnUse" x1="40" y1="0" x2="300" y2="0">'
             f'<stop offset="0" stop-color="{C["blue"]}"/><stop offset=".5" stop-color="{C["purple"]}"/>'
             f'<stop offset="1" stop-color="{C["cyan"]}"/>'
             f'<animate attributeName="x1" values="40;-220;40" dur="6s" repeatCount="indefinite"/>'
             f'<animate attributeName="x2" values="300;520;300" dur="6s" repeatCount="indefinite"/>'
             f'</linearGradient></defs>')
    s.append(f'<text x="32" y="70" font-size="14"><tspan fill="{C["blue"]}" font-weight="700">{esc(user)}@github</tspan>'
             f'<tspan fill="{C["fg"]}">:~$ </tspan></text>'
             f'<text x="{cmd_x}" y="70" font-size="14" fill="{C["title"]}" clip-path="url(#type)">neofetch</text>')
    # pixel monogram
    px, gap, ox, oy = 17, 5, 44, 118
    n = 0
    for li, letter in enumerate("SK"):
        for r, line in enumerate(PIXELS[letter]):
            for c, ch in enumerate(line):
                if ch == "#":
                    x = ox + (li * 6 + c) * (px + gap)
                    y = oy + r * (px + gap)
                    s.append(f'<rect class="px" x="{x}" y="{y}" width="{px}" height="{px}" rx="4" '
                             f'fill="url(#pg)"{d(0.9 + (li * 6 + c + r) * 0.035)}/>')
                    n += 1
    # rotating tagline
    ty = oy + 7 * (px + gap) + 34
    s.append(f'<text x="{ox}" y="{ty}" font-size="11" letter-spacing="1.5" fill="{C["muted"]}" class="f"{d(1.4)}>'
             f'CURRENTLY BUILDING</text>')
    for i, t in enumerate(cfg.get("taglines", [])[:3]):
        s.append(f'<text x="{ox}" y="{ty + 24}" font-size="14" fill="{C["cyan"]}" class="tg tg{i}"'
                 f'{d(1.6 + i * 3)}>&gt; {esc(t)}</text>')
    # info rows
    for i, r in enumerate(rows):
        if r:
            s.append(f'<text x="{ix}" y="{top + i * lh}" font-size="14" xml:space="preserve" class="f"'
                     f'{d(1.0 + i * 0.07)}>{r}</text>')
    py = h - 20
    s.append(f'<text x="32" y="{py}" font-size="13"><tspan fill="{C["blue"]}" font-weight="700">{esc(user)}@github'
             f'</tspan><tspan fill="{C["fg"]}">:~$</tspan></text>')
    s.append(f'<rect x="{32 + (len(user) + 10) * 7.8:.1f}" y="{py - 11}" width="8" height="14" fill="{C["fg"]}" class="blink"/>')
    s.append("</svg>")
    return "".join(s)


# ---------- project cards ----------
def visual_bars(v, x0, y0, wd, c1, c2) -> str:
    s = [f'<text x="{x0 + 16}" y="{y0 + 26}" font-size="11" letter-spacing="1" fill="{C["muted"]}">{esc(v["title"].upper())}</text>']
    bars = v["bars"]
    top = max(b[1] for b in bars) or 1
    lab_w = max(len(b[0]) for b in bars) * 7.2 + 26
    bx, bw = x0 + 16 + lab_w, wd - lab_w - 96
    rh = 26 if len(bars) > 2 else 32
    for i, (lab, val, hl) in enumerate(bars):
        y = y0 + 54 + i * rh
        w = max(2, bw * val / top)
        fill = "url(#hl)" if hl else C["dim"]
        weight = ' font-weight="700"' if hl else ""
        glow = ' filter="url(#glow)"' if hl else ""
        s.append(f'<text x="{x0 + 16}" y="{y + 4}" font-size="12" fill="{C["title"] if hl else C["muted"]}"'
                 f'{weight}>{esc(lab)}</text>')
        s.append(f'<rect x="{bx}" y="{y - 8}" width="{bw}" height="14" rx="7" fill="{C["rule"]}"/>')
        s.append(f'<rect class="grow" x="{bx}" y="{y - 8}" width="{w:.1f}" height="14" rx="7" fill="{fill}"'
                 f'{glow}{d(i * 0.18)}/>')
        s.append(f'<text class="gv" x="{bx + bw + 12:.1f}" y="{y + 4}" font-size="12" font-weight="700" '
                 f'fill="{c1 if hl else C["muted"]}"{d(i * 0.18)}>{esc(v["format"].format(val))}</text>')
    s.append(stats_row(v.get("stats", []), x0, y0 + 54 + len(bars) * rh + 14, wd, c1))
    return "".join(s)


def stats_row(stats, x0, y, wd, color) -> str:
    if not stats:
        return ""
    col = (wd - 32) / len(stats)
    out = []
    for i, (val, lab) in enumerate(stats):
        x = x0 + 16 + i * col
        out.append(f'<text x="{x:.1f}" y="{y + 10}" font-size="20" font-weight="700" fill="{C["title"]}" class="pulse"'
                   f'{d(i * 0.4)}>{esc(val)}</text>'
                   f'<text x="{x:.1f}" y="{y + 28}" font-size="11" fill="{C["muted"]}">{esc(lab)}</text>')
    return "".join(out)


def visual_ecolens(v, x0, y0, wd, c1, c2) -> str:
    mine = c1
    s = [f'<text x="{x0 + 16}" y="{y0 + 26}" font-size="11" letter-spacing="1" fill="{C["muted"]}">ARCHITECTURE · MY SLICE HIGHLIGHTED</text>']
    # cloud groups
    ax, ay, aw, ah = x0 + 14, y0 + 40, 226, 136
    gx, gw = ax + aw + 14, wd - aw - 42
    s.append(f'<rect x="{ax}" y="{ay}" width="{aw}" height="{ah}" rx="10" fill="none" stroke="{C["orange"]}" '
             f'stroke-opacity=".35" stroke-dasharray="4 4"/><text x="{ax + 10}" y="{ay + 16}" font-size="10" '
             f'fill="{C["orange"]}" font-weight="700">AWS</text>')
    s.append(f'<rect x="{gx}" y="{ay}" width="{gw}" height="{ah}" rx="10" fill="none" stroke="{C["blue"]}" '
             f'stroke-opacity=".35" stroke-dasharray="4 4"/><text x="{gx + 10}" y="{ay + 16}" font-size="10" '
             f'fill="{C["blue"]}" font-weight="700">GCP</text>')
    nodes = {  # name: (x, y, owned)
        "Cognito": (ax + 10, ay + 26, True), "API Gateway": (ax + 116, ay + 26, True),
        "4 Lambdas": (ax + 10, ay + 62, False), "IAM roles": (ax + 116, ay + 62, True),
        "S3": (ax + 10, ay + 98, True), "DynamoDB": (ax + 116, ay + 98, True),
        "JWT service": (gx + 10, ay + 44, True), "Storage": (gx + 10, ay + 86, False),
    }
    nw, nh = 100, 26
    gw_node = gw - 20
    centers = {}
    node_svg = []
    for name, (x, y, own) in nodes.items():
        w = gw_node if x >= gx else nw
        centers[name] = (x + w / 2, y + nh / 2)
        node_svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{nh}" rx="6" fill="{C["panel"]}"/>')
        node_svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{nh}" rx="6" fill="{mine if own else C["dim"]}" '
                 f'fill-opacity="{.16 if own else .25}" stroke="{mine if own else C["dim"]}" stroke-opacity=".7"/>'
                 f'<text x="{x + w / 2}" y="{y + 17}" text-anchor="middle" font-size="11" '
                 f'fill="{C["title"] if own else C["muted"]}">{esc(name)}</text>')
    # data path: API Gateway -> Lambdas -> S3 -> DynamoDB -> Storage (thumbnails); auth path Cognito -> JWT
    def path(pts):
        return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    p1 = path([centers["API Gateway"], centers["4 Lambdas"], centers["S3"], centers["DynamoDB"], centers["Storage"]])
    p2 = path([centers["Cognito"], (centers["Cognito"][0], ay - 6), (centers["JWT service"][0], ay - 6),
               centers["JWT service"]])
    s.append(f'<path d="{p1}" fill="none" stroke="{C["muted"]}" stroke-opacity=".35" stroke-dasharray="3 4"/>')
    s.append(f'<path d="{p2}" fill="none" stroke="{c2}" stroke-opacity=".45" stroke-dasharray="3 4"/>')
    s.extend(node_svg)
    for k in range(3):
        s.append(f'<circle r="3.5" fill="{C["yellow"]}"><animateMotion dur="4.5s" begin="{-k * 1.5}s" '
                 f'repeatCount="indefinite" path="{p1}"/></circle>')
    for k in range(2):
        s.append(f'<circle r="3.5" fill="{c2}"><animateMotion dur="3s" begin="{-k * 1.5}s" repeatCount="indefinite" '
                 f'path="{p2}"/></circle>')
    ly = ay + ah + 22
    s.append(f'<rect x="{x0 + 16}" y="{ly - 9}" width="10" height="10" rx="2" fill="{mine}" fill-opacity=".5"/>'
             f'<text x="{x0 + 32}" y="{ly}" font-size="11" fill="{C["muted"]}">owned by me</text>'
             f'<circle cx="{x0 + 130}" cy="{ly - 4}" r="3.5" fill="{c2}"/>'
             f'<text x="{x0 + 140}" y="{ly}" font-size="11" fill="{C["muted"]}">cross-cloud JWT auth</text>'
             f'<circle cx="{x0 + 290}" cy="{ly - 4}" r="3.5" fill="{C["yellow"]}"/>'
             f'<text x="{x0 + 300}" y="{ly}" font-size="11" fill="{C["muted"]}">media</text>')
    return "".join(s)


def visual_pods(v, x0, y0, wd, c1, c2) -> str:
    s = [f'<text x="{x0 + 16}" y="{y0 + 26}" font-size="11" letter-spacing="1" fill="{C["muted"]}">HPA · 1 TO 8 REPLICAS AT 70% CPU</text>']
    sx, sw = x0 + 16, wd - 32
    s.append(f'<rect x="{sx}" y="{y0 + 40}" width="{sw}" height="24" rx="6" fill="{c1}" fill-opacity=".14" '
             f'stroke="{c1}" stroke-opacity=".5"/><text x="{sx + sw / 2}" y="{y0 + 56}" text-anchor="middle" '
             f'font-size="11" fill="{C["title"]}">K8s Service  ·  Redis cache  ·  kubeadm on 3 GCP VMs</text>')
    pw, ph, gap = (sw - 3 * 10) / 4, 30, 10
    stage = [1, 2, 3, 3, 4, 4, 4, 4]  # pod i appears at stage n (1, 2, 4, 8 pods)
    for i in range(8):
        x = sx + (i % 4) * (pw + gap)
        y = y0 + 76 + (i // 4) * (ph + 8)
        cx = x + pw / 2
        s.append(f'<rect x="{x:.1f}" y="{y}" width="{pw:.1f}" height="{ph}" rx="6" fill="none" stroke="{C["dim"]}" '
                 f'stroke-dasharray="3 3"/>')
        s.append(f'<g class="pod{stage[i]}"><rect x="{x:.1f}" y="{y}" width="{pw:.1f}" height="{ph}" rx="6" '
                 f'fill="url(#hl)" fill-opacity=".85"/><text x="{cx:.1f}" y="{y + 19}" text-anchor="middle" '
                 f'font-size="11" font-weight="700" fill="{C["bg"]}">pod {i + 1}</text></g>')
    s.append(stats_row(v.get("stats", []), x0, y0 + 160, wd, c1))
    return "".join(s)


VISUALS = {"bars": visual_bars, "ecolens": visual_ecolens, "pods": visual_pods}

PROJECT_CSS = """
.grow{animation:grow 8s cubic-bezier(.2,.8,.2,1) infinite both;transform-box:fill-box;transform-origin:left center}
@keyframes grow{0%{transform:scaleX(0)}14%,90%{transform:scaleX(1)}100%{transform:scaleX(0)}}
.gv{animation:gv 8s infinite both}
@keyframes gv{0%,10%{opacity:0}16%,90%{opacity:1}100%{opacity:0}}
.pulse{animation:pulse 3s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.72}}
.pod1{opacity:1}
.pod2{animation:p2 8s infinite both}.pod3{animation:p3 8s infinite both}.pod4{animation:p4 8s infinite both}
@keyframes p2{0%,18%{opacity:0}22%,92%{opacity:1}100%{opacity:0}}
@keyframes p3{0%,40%{opacity:0}44%,92%{opacity:1}100%{opacity:0}}
@keyframes p4{0%,62%{opacity:0}66%,92%{opacity:1}100%{opacity:0}}
"""


def project_card(p: dict, user: str) -> str:
    c1, c2 = ACCENT.get(p.get("accent", "blue"), ACCENT["blue"])
    h = 290
    s = [svg_open(h, f'{p["title"]}: {p["tagline"]}', PROJECT_CSS),
         frame(h, c1, c2, f'~/projects/{p["repo"]}')]
    s.append(f'<defs><linearGradient id="tt" x1="0" x2="1"><stop offset="0" stop-color="{c1}"/>'
             f'<stop offset="1" stop-color="{c2}"/></linearGradient>'
             f'<linearGradient id="hl" x1="0" x2="1"><stop offset="0" stop-color="{c1}"/>'
             f'<stop offset="1" stop-color="{c2}"/></linearGradient>'
             f'<filter id="glow" x="-20%" y="-80%" width="140%" height="260%"><feGaussianBlur stdDeviation="3" result="b"/>'
             f'<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>')
    s.append(sheen(h))
    s.append(f'<text x="32" y="80" font-size="26" font-weight="800" fill="url(#tt)" class="f">{esc(p["title"])}</text>')
    s.append(f'<text x="32" y="106" font-size="14" fill="{c1}" class="f"{d(.1)}>{esc(p["tagline"])}</text>')
    for i, ln in enumerate(wrap(p["description"], 54)[:6]):
        s.append(f'<text x="32" y="{138 + i * 20}" font-size="13" fill="{C["fg"]}" class="f"{d(.2 + i * .05)}>{esc(ln)}</text>')
    chip_svg, _ = chips(32, 266, p.get("tags", []), c1, .5, 12, 470)
    s.append(chip_svg)
    px, py, pw, ph = 498, 52, 370, 222
    s.append(f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="12" fill="{C["panel"]}" stroke="{C["rule"]}"/>')
    v = p.get("visual", {})
    if v.get("type") in VISUALS:
        s.append(VISUALS[v["type"]](v, px, py, pw, c1, c2))
    s.append(f'<text x="{W - 32}" y="23" text-anchor="end" font-size="11" fill="{C["dim"]}">github.com/{esc(user)}/{esc(p["repo"])}</text>')
    s.append("</svg>")
    return "".join(s)


# ---------- how I build ----------
def build_card(cfg: dict) -> str:
    b = cfg["how_i_build"]
    steps = b["steps"][:4]
    h = 250
    css = """
.node{animation:nd 8s infinite both}
@keyframes nd{0%,4%{fill-opacity:.12;stroke-opacity:.4}9%,22%{fill-opacity:.35;stroke-opacity:1}28%,100%{fill-opacity:.12;stroke-opacity:.4}}
"""
    s = [svg_open(h, "how I build", css), frame(h, C["green"], C["cyan"], "~/how-i-build.md"), sheen(h)]
    s.append(prompt(32, 70, "cat how-i-build.md"))
    n = len(steps)
    nw, nh, gapx, y = 178, 46, 36, 96
    x0 = (W - (n * nw + (n - 1) * gapx)) / 2
    cols = [C["blue"], C["purple"], C["cyan"], C["green"]]
    # time for the dot to reach each node, so the node lights up as it passes
    top_len = (n - 1) * (nw + gapx)
    loop_len = top_len * 2 + 64  # rough length of the full loop path
    pts = []
    for i, st in enumerate(steps):
        x = x0 + i * (nw + gapx)
        pts.append((x, x + nw))
        arrive = 8 * i * (nw + gapx) / loop_len
        s.append(f'<rect class="node" x="{x:.1f}" y="{y}" width="{nw}" height="{nh}" rx="10" fill="{cols[i % 4]}" '
                 f'stroke="{cols[i % 4]}"{d(arrive - 0.6)}/>'
                 f'<text x="{x + 14:.1f}" y="{y + 18}" font-size="10" fill="{cols[i % 4]}" font-weight="700">0{i + 1}</text>'
                 f'<text x="{x + nw / 2:.1f}" y="{y + 32}" text-anchor="middle" font-size="13" fill="{C["title"]}">{esc(st)}</text>')
        if i < n - 1:
            ax = x + nw + 6
            s.append(f'<path d="M{ax:.1f},{y + nh / 2} h{gapx - 14}" stroke="{C["dim"]}" stroke-width="1.5"/>'
                     f'<path d="M{ax + gapx - 14:.1f},{y + nh / 2 - 4} l6,4 l-6,4z" fill="{C["dim"]}"/>')
    # loop path for the travelling dot: across the tops of the nodes and back underneath
    left, right = pts[0][0] + nw / 2, pts[-1][0] + nw / 2
    mid = y + nh / 2
    loop = (f"M{left:.1f},{mid} L{right:.1f},{mid} C{right:.1f},{mid + 62} {right - 60:.1f},{mid + 62} "
            f"{right - 120:.1f},{mid + 62} L{left + 120:.1f},{mid + 62} C{left + 60:.1f},{mid + 62} {left:.1f},{mid + 62} {left:.1f},{mid}")
    s.append(f'<path d="M{right:.1f},{y + nh} C{right:.1f},{mid + 62} {right - 60:.1f},{mid + 62} {right - 120:.1f},{mid + 62} '
             f'L{left + 120:.1f},{mid + 62} C{left + 60:.1f},{mid + 62} {left:.1f},{mid + 62} {left:.1f},{y + nh}" '
             f'fill="none" stroke="{C["dim"]}" stroke-dasharray="4 5"/>')
    s.append(f'<circle r="5" fill="{C["green"]}"><animateMotion dur="8s" repeatCount="indefinite" path="{loop}"/></circle>')
    s.append(f'<text x="{W / 2}" y="{mid + 66}" text-anchor="middle" font-size="11" fill="{C["muted"]}" '
             f'paint-order="stroke" stroke="{C["bg"]}" stroke-width="6">repeat</text>')
    s.append(f'<text x="{W / 2}" y="{h - 42}" text-anchor="middle" font-size="12" fill="{C["muted"]}">{esc(b["detail"])}</text>')
    s.append(f'<text x="{W / 2}" y="{h - 20}" text-anchor="middle" font-size="14" font-weight="700" fill="{C["green"]}">'
             f'{esc(b["motto"])}</text>')
    s.append("</svg>")
    return "".join(s)


# ---------- stack ----------
def stack_card(cfg: dict) -> str:
    rows = cfg["stack"]
    cols = [C["blue"], C["purple"], C["magenta"], C["cyan"], C["orange"], C["green"], C["yellow"]]
    label_w = max(len(k) for k, _ in rows) * 8.4 + 30
    body, y = [], 106
    for i, (k, items) in enumerate(rows):
        col = cols[i % len(cols)]
        body.append(f'<text x="32" y="{y}" font-size="14" class="f"{d(.2 + i * .1)}><tspan fill="{col}">{esc(k)}</tspan>'
                    f'<tspan fill="{C["dim"]}">:</tspan></text>')
        c_svg, last_y = chips(32 + label_w, y, items, col, .25 + i * .1, 12)
        body.append(c_svg)
        y = last_y + 36
    h = int(y) + 4
    s = [svg_open(h, "tech stack"), frame(h, C["purple"], C["magenta"], "~/stack.yml"), sheen(h)]
    s.append(prompt(32, 70, "cat stack.yml"))
    s.extend(body)
    s.append("</svg>")
    return "".join(s)


# ---------- open source ----------
def oss_card(cfg: dict) -> str:
    items = cfg["open_source"]
    h = 104 + len(items) * 28 + 10
    s = [svg_open(h, "open source contributions"), frame(h, C["orange"], C["yellow"], "~/open-source"), sheen(h)]
    s.append(prompt(32, 70, "ls ~/open-source --contributions"))
    name_w = max(len(n) for n, _ in items) * 8.4 + 28
    for i, (name, what) in enumerate(items):
        y = 106 + i * 28
        live = "now" in what.lower()
        s.append(f'<g class="f"{d(.3 + i * .12)}><text x="32" y="{y}" font-size="14" fill="{C["green"]}">'
                 f'{"●" if live else "✓"}</text>'
                 f'<text x="56" y="{y}" font-size="14" font-weight="700" fill="{C["orange"]}">{esc(name)}</text>'
                 f'<text x="{56 + name_w:.1f}" y="{y}" font-size="13" fill="{C["fg"]}">{esc(what)}</text></g>')
        if live:
            s.append(f'<circle cx="37" cy="{y - 5}" r="9" fill="none" stroke="{C["green"]}" stroke-opacity=".6">'
                     f'<animate attributeName="r" values="5;11;5" dur="2s" repeatCount="indefinite"/>'
                     f'<animate attributeName="stroke-opacity" values=".7;0;.7" dur="2s" repeatCount="indefinite"/></circle>')
    s.append("</svg>")
    return "".join(s)


# ---------- activity ----------
def activity_card(snap, st, weeks_n: int) -> str:
    weeks = snap["calendar"]["weeks"][-weeks_n:]
    cell, gap = 14, 4
    gx, gy = 32, 96
    gw = weeks_n * (cell + gap)
    h = gy + 7 * (cell + gap) + 34
    css = """
.cell{animation:lit .5s ease-out both}
@keyframes lit{from{opacity:0;transform:scale(.3)}to{opacity:1;transform:none}}
.cell{transform-box:fill-box;transform-origin:center}
"""
    s = [svg_open(h, "contribution activity", css), frame(h, C["green"], C["cyan"], "~/activity"),
         prompt(32, 70, f"git log --since={weeks_n}.weeks --author=me")]
    s.append(f'<defs><linearGradient id="scan" x1="0" x2="1"><stop offset="0" stop-color="{C["green"]}" stop-opacity="0"/>'
             f'<stop offset="1" stop-color="{C["green"]}" stop-opacity=".22"/></linearGradient>'
             f'<clipPath id="grid"><rect x="{gx}" y="{gy}" width="{gw}" height="{7 * (cell + gap)}"/></clipPath></defs>')
    for wi, week in enumerate(weeks):
        for x in week:
            row = dt.date.fromisoformat(x["date"]).isoweekday() % 7
            s.append(f'<rect class="cell" x="{gx + wi * (cell + gap)}" y="{gy + row * (cell + gap)}" width="{cell}" '
                     f'height="{cell}" rx="3" fill="{C["heat"][x["level"]]}"{d(.2 + wi * .03 + row * .01)}/>')
    s.append(f'<g clip-path="url(#grid)"><rect x="{gx - 60}" y="{gy}" width="60" height="{7 * (cell + gap)}" fill="url(#scan)">'
             f'<animate attributeName="x" values="{gx - 60};{gx + gw}" dur="5s" begin="1.2s" repeatCount="indefinite"/></rect></g>')
    sx = gx + gw + 56
    stats = [("CURRENT STREAK", f"{st['streak']} day{'s' if st['streak'] != 1 else ''}"),
             ("LONGEST STREAK · 12 MO", f"{st['best']} days"),
             ("CONTRIBUTIONS · 12 MO", f"{st['total']:,}")]
    for i, (label, val) in enumerate(stats):
        y = gy + 10 + i * 46
        s.append(f'<g class="f"{d(.6 + i * .15)}><text x="{sx}" y="{y}" font-size="11" letter-spacing="1.5" '
                 f'fill="{C["muted"]}">{esc(label)}</text><text x="{sx}" y="{y + 24}" font-size="22" font-weight="700" '
                 f'fill="{C["title"]}">{esc(val)}</text></g>')
    s.append("</svg>")
    return "".join(s)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", help="render from a saved snapshot JSON instead of the API")
    ap.add_argument("--dump", help="save the fetched snapshot to this path")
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
    user = snap["login"]
    ASSETS.mkdir(exist_ok=True)
    out = {
        "hero.svg": hero_card(snap, cfg, st),
        "build.svg": build_card(cfg),
        "stack.svg": stack_card(cfg),
        "open-source.svg": oss_card(cfg),
        "activity.svg": activity_card(snap, st, cfg.get("heatmap_weeks", 26)),
    }
    for p in cfg.get("projects", []):
        out[f'project-{p["repo"]}.svg'] = project_card(p, user)
    for name, svg in out.items():
        (ASSETS / name).write_text(svg, encoding="utf-8")
    # remove cards from the previous layout so assets/ stays tidy
    for old in ["neofetch.svg", "projects.svg", "languages.svg"]:
        (ASSETS / old).unlink(missing_ok=True)
    print(f"{len(out)} cards written: {st['total']} contributions, streak {st['streak']}d")


if __name__ == "__main__":
    main()
