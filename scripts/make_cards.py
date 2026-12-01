#!/usr/bin/env python3
"""Draws the README's cards from GitHub's API, each in a day and a night
version like the header:

    assets/stats.svg                 neofetch-style numbers beside Mt. Baldy in ASCII (a
                                     terminal, so the same in both themes)
    assets/bighorn-{day,night}.svg   a bighorn grazing across the contribution graph
    assets/register-{day,night}.svg  recent commits, releases and merged PRs, as a summit
                                     register signed with each one's repo

    GITHUB_TOKEN=... python3 scripts/make_cards.py
    python3 scripts/make_cards.py --fetch   # redraw the ASCII mountain into scripts/baldy-ascii.json

Standard library only. The ASCII mountain is baked once from the header's
elevation tiles; the rest is fetched on every run. The token only needs to
read public data, so the workflow's own GITHUB_TOKEN does.
"""
import http.client
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import make_header as mh
from make_header import BAND_INK, BAND_MUTE, PALETTES, ROOT, SANS, SC, esc, symbol

USER = "Londopy"
SERIF = "Georgia, 'Times New Roman', serif"
MONO = "Consolas, 'DejaVu Sans Mono', Menlo, monospace"
W = 1000
ASCII = os.path.join(ROOT, "scripts", "baldy-ascii.json")
CHAR = 6.6  # a monospace character at 11px; text is placed and stretched by it
ART = 8.4  # the same at 14px, for the ASCII mountain
LEGEND_W = 398  # the language bar's width, which its legend must not run past

QUERY = """
query($login: String!, $prs: String!) {
  user(login: $login) {
    createdAt
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount contributionLevel } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        isPrivate
        stargazerCount
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } }
        releases(first: 1, orderBy: {field: CREATED_AT, direction: DESC}) { nodes { tagName publishedAt isDraft } }
      }
    }
    recent: repositories(first: 8, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false,
                         orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes {
        name
        isPrivate
        defaultBranchRef { target { ... on Commit {
          history(first: 6) { nodes { messageHeadline committedDate author { user { login } } } }
        } } }
      }
    }
  }
  search(query: $prs, type: ISSUE, first: 100) {
    issueCount
    nodes { ... on PullRequest { title number mergedAt repository { nameWithOwner isPrivate } } }
  }
}
"""

LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
GRASS = {
    "day": ["#EBECEE", "#CBD8A8", "#97B777", "#638F4C", "#3E6835"],
    "night": ["#1E1F21", "#2D4729", "#3E6A37", "#5A9348", "#8CC46E"],
}
# the paper under the black bands, like the header's map under its bands
CARD = {
    "day": dict(paper="#FFFFFF", ink="#141414", mute="#5A5A5A", rule="#DADADA", tile=None),
    "night": dict(paper="#0B0B0B", ink="#F2F2F2", mute="#A8A8A8", rule="#2E2E2E", tile="#5A5A5A"),
}
# The register's symbols, drawn like the header's: a stone on the cairn for
# a commit, a flag on the summit for a release, two trails joining for a
# pull request merged upstream.
MARKS = {
    "commit": ('<rect x="2.4" y="11.5" width="11.2" height="2.7" rx="1.3" fill="#fff"/>'
               '<rect x="3.8" y="8.3" width="8" height="2.6" rx="1.3" fill="#fff"/>'
               '<rect x="5.6" y="5.2" width="5.6" height="2.5" rx="1.2" fill="#fff"/>'
               '<rect x="6.2" y="2.2" width="3.4" height="2.4" rx="1.2" fill="#fff"/>'),
    "release": ('<path d="M1.8 14L7.2 6.4L12.6 14Z" fill="#fff"/>'
                '<path d="M7.2 6.4V1.8" stroke="#fff" stroke-width="1.2"/>'
                '<path d="M7.2 1.8L12.4 3.4L7.2 5Z" fill="#fff"/>'),
    "merge": ('<path d="M4.2 14.2V11.6C4.2 8.2 8 8.4 8 5V3.4M11.8 14.2V11.6C11.8 8.2 8 8.4 8 5" fill="none" '
              'stroke="#fff" stroke-width="1.7" stroke-linecap="round"/>'
              '<path d="M5.4 4.8L8 1.8L10.6 4.8Z" fill="#fff"/>'),
}
MARK_NAMES = [("commit", "Commit"), ("release", "Release"), ("merge", "Merged upstream")]
# the stats card is a terminal, black in either theme; the ASCII mountain's
# rock is grey and its snow white
TERM = dict(ink="#E6E6E6", dim="#8C8C8C", key="#6CB4F0", rock="#A39C92", snow="#FFFFFF")


def github():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN isn't set")
    body = json.dumps({"query": QUERY, "variables": {
        "login": USER, "prs": f"author:{USER} is:pr is:merged -user:{USER} sort:updated-desc"}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=body, headers={
        "Authorization": f"bearer {token}", "User-Agent": mh.UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.load(r)
    if out.get("errors"):
        raise RuntimeError("GraphQL: " + "; ".join(e.get("message", "?") for e in out["errors"]))
    return out["data"]


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def ago(dt, now):
    d = (now - dt).days
    if d <= 0:
        return "today"
    if d == 1:
        return "yesterday"
    if d < 30:
        return f"{d} days ago"
    if d < 60:
        return "last month"
    return f"{d // 30} months ago"


def clean(s):
    # control characters aren't allowed in XML at all
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)


def facts(d, now):
    """Everything the cards show, from one API response."""
    u = d["user"]
    if u["repositories"]["totalCount"] > len(u["repositories"]["nodes"]):
        print("::warning::more than 100 public repos; stars, languages and the latest release only count the newest 100")
    repos = [r for r in u["repositories"]["nodes"] if not r["isPrivate"]]
    sizes, colours = {}, {}
    for r in repos:
        for e in r["languages"]["edges"]:
            name = e["node"]["name"]
            sizes[name] = sizes.get(name, 0) + e["size"]
            colours[name] = e["node"]["color"] or "#8B8B8B"
    total = sum(sizes.values()) or 1
    langs = [(n, s / total, colours[n]) for n, s in sorted(sizes.items(), key=lambda kv: -kv[1])]
    # up to four by name, fewer if their names would run the legend past the bar
    for n in range(4, 0, -1):
        top = langs[:n]
        rest = 1 - sum(share for _, share, _ in top)
        if rest > 0.005:
            top.append(("other", rest, None))
        if sum(12 + len(f"{name} {share * 100:.0f}%") * CHAR + 14 for name, share, _ in top) - 14 <= LEGEND_W:
            break

    releases = [(when(rel["publishedAt"]), r["name"], rel["tagName"])
                for r in repos for rel in r["releases"]["nodes"] if not rel["isDraft"] and rel["publishedAt"]]
    releases.sort(reverse=True)

    prs = [p for p in d["search"]["nodes"] if p and not p["repository"]["isPrivate"] and p.get("mergedAt")]
    prs.sort(key=lambda p: p["mergedAt"], reverse=True)

    commits = []
    for r in u["recent"]["nodes"]:
        target = (r.get("defaultBranchRef") or {}).get("target") or {}
        if r["isPrivate"] or "history" not in target:
            continue
        # the profile repo's own commits are about this page, not the work
        if r["name"] == USER:
            continue
        mine = [c for c in target["history"]["nodes"] if ((c.get("author") or {}).get("user") or {}).get("login") == USER]
        # two a repo at most, so one busy afternoon doesn't fill the register
        commits += [(when(c["committedDate"]), r["name"], c["messageHeadline"]) for c in mine[:2]]
    commits.sort(reverse=True)

    cal = u["contributionsCollection"]["contributionCalendar"]
    return {
        "since": when(u["createdAt"]),
        "repos": u["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "prs": d["search"]["issueCount"],
        "pr_repos": len({p["repository"]["nameWithOwner"] for p in prs}),
        "commits": u["contributionsCollection"]["totalCommitContributions"],
        "contributions": cal["totalContributions"],
        "weeks": [w["contributionDays"] for w in cal["weeks"]],
        "langs": top,
        "release": releases[0] if releases else None,
        "register": entries(commits, releases, prs),
        "now": now,
    }


def entries(commits, releases, prs):
    """A few of each kind, so the register never fills with one, newest first."""
    # the same message pushed to several repos is one piece of news
    unique = {msg: (at, repo, msg) for at, repo, msg in reversed(commits)}
    newest = sorted(unique.values(), reverse=True)[:3]
    rows = [dict(at=at, kind="commit", repo=repo, remark=clean(msg)) for at, repo, msg in newest]
    rows += [dict(at=at, kind="release", repo=repo, remark=f"released {tag}") for at, repo, tag in releases[:2]]
    rows += [dict(at=when(p["mergedAt"]), kind="merge", repo=p["repository"]["nameWithOwner"],
                  number=p["number"], remark=clean(p["title"])) for p in prs[:2]]
    rows.sort(key=lambda e: e["at"], reverse=True)
    return rows


def svg(w, h, label, css, body, bg):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{esc(label)}">\n<style>\n{css}\n'
            f'@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important }} }}\n</style>\n'
            f'<rect width="{w}" height="{h}" fill="{bg}"/>\n{body}\n</svg>\n')


def clip(s, room):
    """Cuts s to about `room` average characters. Capitals count wider and
    East Asian characters double, so a title in either can't run off the card."""
    used = 0.0
    for i, ch in enumerate(s):
        used += 2.0 if ord(ch) >= 0x2E80 else 1.35 if ch.isupper() else 1.0
        if used > room:
            return s[:max(i - 1, 0)].rstrip() + "…"
    return s


def years_months(since, now):
    months = (now.year - since.year) * 12 + now.month - since.month - (now.day < since.day)
    y, m = divmod(months, 12)
    parts = [f"{y} year{'s' * (y != 1)}"] if y else []
    if m:
        parts.append(f"{m} month{'s' * (m != 1)}")
    return ", ".join(parts) or "under a month"


def ascii_art(x0, y0, line):
    """The baked mountain, each run of rock or snow placed by its column so
    the shape holds in any monospace font."""
    with open(ASCII, encoding="utf-8") as f:
        art = json.load(f)
    out = []
    for r, (row, snow) in enumerate(zip(art["rows"], art["snow"])):
        c = 0
        while c < len(row):
            if row[c] == " ":
                c += 1
                continue
            kind = snow[c]
            end = c
            while end < len(row) and row[end] != " " and snow[end] == kind:
                end += 1
            run = row[c:end]
            out.append(f'<text x="{x0 + c * ART:.1f}" y="{y0 + r * line}" textLength="{len(run) * ART:.1f}" '
                       f'lengthAdjust="spacingAndGlyphs" fill="{TERM["snow" if kind == "s" else "rock"]}">{esc(run)}</text>')
            c = end
    return f'<g font-family="{MONO}" font-size="14">{"".join(out)}</g>', len(art["rows"]) * line


def stats(f):
    # a terminal is black in either theme, so this card reads the night palette for its colours
    N = PALETTES["night"]
    host = "londopy@baldy"
    art, art_h = ascii_art(40, 84, 16)
    x, y = 486, 96
    rows = [
        ("uptime", f"{years_months(f['since'], f['now'])} on GitHub"),
        ("repos", f"{f['repos']} public"),
        ("stars", f"{f['stars']:,}"),
        ("prs", f"{f['prs']} merged upstream, into {f['pr_repos']} repos"),
        ("commits", f"{f['commits']:,} in the last year"),
    ]
    if f["release"]:
        at, repo, tag = f["release"]
        rows.append(("release", f"{repo} {tag}, {ago(at, f['now'])}"))
    body = [
        f'<text x="40" y="44" font-family="{MONO}" font-size="12" fill="{TERM["dim"]}">'
        f'<tspan fill="{TERM["key"]}">{host}</tspan>:~$ neofetch</text>',
        art,
        f'<text x="{x}" y="{y}" font-family="{MONO}" font-size="14" font-weight="bold" fill="{TERM["key"]}">{host}</text>',
        f'<text x="{x}" y="{y + 16}" font-family="{MONO}" font-size="12" fill="{TERM["dim"]}">{"-" * len(host)}</text>',
    ]
    for i, (k, v) in enumerate(rows):
        ty = y + 42 + i * 21
        body.append(f'<text x="{x}" y="{ty}" font-family="{MONO}" font-size="12" fill="{TERM["ink"]}">'
                    f'<tspan fill="{TERM["key"]}" font-weight="bold">{k}</tspan>'
                    f'<tspan x="{x + 76}">{esc(v)}</tspan></text>')
    ty = y + 42 + len(rows) * 21
    body.append(f'<text x="{x}" y="{ty}" font-family="{MONO}" font-size="12" font-weight="bold" fill="{TERM["key"]}">langs</text>')
    bx = x + 76
    acc = 0.0
    for name, share, colour in f["langs"]:
        seg = share * LEGEND_W
        body.append(f'<rect x="{bx + acc:.1f}" y="{ty - 10}" width="{max(seg - 1.5, 1):.1f}" height="11" '
                    f'fill="{colour or TERM["dim"]}"/>')
        acc += seg
    lx = bx
    for name, share, colour in f["langs"]:
        label = f"{name} {share * 100:.0f}%"
        body.append(f'<rect x="{lx}" y="{ty + 9}" width="8" height="8" fill="{colour or TERM["dim"]}"/>'
                    f'<text x="{lx + 12}" y="{ty + 17}" font-family="{MONO}" font-size="11" fill="{TERM["ink"]}" '
                    f'textLength="{len(label) * CHAR:.1f}" lengthAdjust="spacingAndGlyphs">{esc(label)}</text>')
        lx += 12 + len(label) * CHAR + 14
    # neofetch's colour row, here the header's five routes
    for i, dom in enumerate(("climbing", "medicine", "systems", "security", "devtools")):
        body.append(f'<rect x="{x + i * 30}" y="{ty + 36}" width="26" height="14" fill="{N[dom]}"/>')
    cy = max(84 + art_h, ty + 60) + 14
    body.append(f'<text x="40" y="{cy}" font-family="{MONO}" font-size="12" fill="{TERM["dim"]}">'
                f'<tspan fill="{TERM["key"]}">{host}</tspan>:~$</text>'
                f'<rect class="cur" x="{40 + (len(host) + 4) * 6.6 + 2:.1f}" y="{cy - 10}" width="7" height="13" fill="{TERM["ink"]}"/>')
    h = cy + 24
    css = "@keyframes blink { 50% { opacity: 0 } }\n.cur { animation: blink 1.1s steps(1) infinite }"
    label = (f"Neofetch-style card: Mt. Baldy in ASCII beside {f['repos']} public repos, {f['stars']} stars, "
             f"{f['prs']} pull requests merged upstream and {f['commits']:,} commits in the last year")
    return svg(W, h, label, css, "\n".join(body), "#000")


def band(title, right, height=44):
    """The black strip a card opens with, like the header's: its name on
    the left, and on the right whatever svg the card puts there."""
    return (f'<rect width="{W}" height="{height}" fill="#000"/>'
            f'<text x="40" y="{height / 2 + 7:g}" font-family="{SANS}" font-size="19" font-weight="700" '
            f'fill="{BAND_INK}">{esc(title)}</text>{right}')


def band_note(text, height=44):
    return (f'<text x="{W - 40}" y="{height / 2 + 5:g}" text-anchor="end" font-family="{SANS}" font-size="13" '
            f'fill="{BAND_MUTE}">{esc(text)}</text>')


# a Nelson's bighorn ram, facing right: H/h horn, b coat, d legs, w rump and
# belly, m muzzle, k eye, nose and hooves; drawn with a dark outline
SHEEP = [
    "............HHH.....",
    "..........hHHHHH....",
    ".........hHbbbHHb...",
    ".........hHbbbbbbb..",
    ".........hHbbbbkbbb.",
    "..........hHbbbbbbmm",
    "...........hbbbbb.mk",
    ".dbbbbbbbbbbbbbb....",
    ".wbbbbbbbbbbbbbbb...",
    "wwbbbbbbbbbbbbbbb...",
    "wwbbbbbbbbbbbbbbd...",
    ".wbbwwwwwwwwwwbbd...",
    "..dd.dd.....dd.dd...",
    "..dd.dd.....dd.dd...",
    "..kk.kk.....kk.kk...",
]
COAT = {"H": "#C8A878", "h": "#96784F", "b": "#8B6B4A", "d": "#5A4230", "w": "#EFE9DD",
        "m": "#D6C4A6", "k": "#1E1812"}
OUTLINE = {"day": "#3B2A1A", "night": "#050403"}
PX = 2  # screen pixels per sprite pixel


def sprite(mode):
    rows = ["." * (len(SHEEP[0]) + 2)] + ["." + r + "." for r in SHEEP] + ["." * (len(SHEEP[0]) + 2)]
    grid = [list(r) for r in rows]
    for y, r in enumerate(rows):
        for x, ch in enumerate(r):
            if ch == "." and any(0 <= y + dy < len(rows) and 0 <= x + dx < len(r) and rows[y + dy][x + dx] != "."
                                 for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0))):
                grid[y][x] = "o"
    colours = dict(COAT, o=OUTLINE[mode])
    rects = []
    for y, r in enumerate(grid):
        x = 0
        while x < len(r):
            ch = r[x]
            end = x
            while end < len(r) and r[end] == ch:
                end += 1
            if ch != ".":
                rects.append(f'<rect x="{x * PX}" y="{y * PX}" width="{(end - x) * PX}" height="{PX}" fill="{colours[ch]}"/>')
            x = end
    return "".join(rects), len(grid[0]) * PX, len(grid) * PX


def bighorn(mode, f):
    C, G = CARD[mode], GRASS[mode]
    pitch, cell, gx, gy = 16, 12, 96, 104
    weeks = f["weeks"]
    h = gy + 7 * pitch + 44
    body, cells = [band("Contributions", band_note(f"{f['contributions']:,} in the last year"))], []
    for c, days in enumerate(weeks):
        for d in days:
            cells.append(dict(c=c, r=d["weekday"], lvl=LEVELS.index(d["contributionLevel"]), date=d["date"]))
    # the bighorn's route: every day with something on it, down one week and up the next
    path = sorted((e for e in cells if e["lvl"]),
                  key=lambda e: (e["c"], e["r"] if e["c"] % 2 == 0 else -e["r"]))
    n = len(path)
    dt = min(0.4, max(0.12, 36 / max(n, 1)))
    hold = 1.6
    T = (n + 1) * dt + hold + 1.4
    centre = lambda e: (gx + e["c"] * pitch + cell / 2, gy + e["r"] * pitch + cell / 2)
    art, sw, sh = sprite(mode)

    def at(x, y):
        return f"translate({x - sw / 2 + 4:.1f}px, {y - sh + 7:.1f}px)"

    eaten = {}
    for i, e in enumerate(path):
        eaten[e["c"], e["r"]] = (i + 1) * dt
    for e in cells:
        x, y = gx + e["c"] * pitch, gy + e["r"] * pitch
        delay = eaten.get((e["c"], e["r"]))
        extra = f' class="g{e["lvl"]}" style="animation-delay:{delay:.2f}s"' if delay is not None else ""
        body.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{G[e["lvl"]]}"{extra}/>')

    # a month gets its name where it starts, if it has three weeks to fit it in
    names = [datetime.fromisoformat(days[0]["date"]).strftime("%b") for days in weeks]
    months = [f'<text x="{gx + c * pitch}" y="{gy - 10}">{m}</text>' for c, m in enumerate(names)
              if (c == 0 or names[c - 1] != m) and names[c:c + 3] == [m] * 3]
    days = "".join(f'<text x="{gx - 10}" y="{gy + r * pitch + 10}" text-anchor="end">{d}</text>'
                   for r, d in ((1, "Mon"), (3, "Wed"), (5, "Fri")))
    body.append(f'<g font-family="{SANS}" font-size="11" fill="{C["mute"]}">{"".join(months)}{days}</g>')

    fy = gy + 7 * pitch + 28
    lx = gx + 53 * pitch - 5 * 15 - 34
    legend = [f'<text x="{lx - 8}" y="{fy}" text-anchor="end">less</text>']
    legend += [f'<rect x="{lx + i * 15}" y="{fy - 10}" width="{cell}" height="{cell}" rx="2" fill="{G[i]}"/>' for i in range(5)]
    legend.append(f'<text x="{lx + 5 * 15 + 4}" y="{fy}">more</text>')
    body.append(f'<g font-family="{SANS}" font-size="11" fill="{C["mute"]}">{"".join(legend)}</g>')

    css = []
    for k in range(1, 5):
        css.append(f"@keyframes e{k} {{ 0%, 62% {{ fill: {G[0]} }} 72%, 100% {{ fill: {G[k]} }} }}")
        css.append(f".g{k} {{ animation: e{k} {T:.2f}s linear infinite }}")
    if path:
        start = centre(path[0])
        # it drops in onto the first day from above
        prev = (start[0], start[1] - 44)
        frames = [f"0% {{ transform: {at(*prev)} }}"]
        for i, e in enumerate(path):
            x, y = centre(e)
            t0 = i * dt
            lift, top, land = t0 + 0.3 * dt, t0 + 0.65 * dt, (i + 1) * dt
            rise = min(26, 7 + 0.25 * ((x - prev[0]) ** 2 + (y - prev[1]) ** 2) ** 0.5)
            frames.append(f"{lift / T * 100:.3f}% {{ transform: {at(*prev)}; animation-timing-function: ease-out }}")
            frames.append(f"{top / T * 100:.3f}% {{ transform: {at((prev[0] + x) / 2, min(prev[1], y) - rise)}; "
                          f"animation-timing-function: ease-in }}")
            frames.append(f"{land / T * 100:.3f}% {{ transform: {at(x, y)} }}")
            prev = (x, y)
        off = (gx + 53 * pitch + 40, prev[1])
        stay = (n * dt + hold) / T * 100
        frames.append(f"{stay:.3f}% {{ transform: {at(*prev)}; animation-timing-function: ease-in }}")
        frames.append(f"{(n * dt + hold + 1.0) / T * 100:.3f}%, 100% {{ transform: {at(*off)} }}")
        css.append("@keyframes walk { " + " ".join(frames) + " }")
        css.append(f".ram {{ animation: walk {T:.2f}s linear infinite }}")
        css.append(f"@keyframes show {{ 0% {{ opacity: 0 }} 1%, {stay + 2:.2f}% {{ opacity: 1 }} {(n * dt + hold + 1.0) / T * 100:.2f}%, 100% {{ opacity: 0 }} }}")
        css.append(f".ram > g {{ animation: show {T:.2f}s linear infinite }}")
        # standing still on the newest day it reached when nothing moves
        rest = at(*centre(max(path, key=lambda e: (e["c"], e["r"]))))
        body.append(f'<g class="ram" style="transform: {rest}"><g shape-rendering="crispEdges">{art}</g></g>')
    label = (f"{f['contributions']:,} contributions in the last year on a grid of days, "
             "with a pixel bighorn sheep hopping across the busy days and grazing them down")
    return svg(W, h, label, "\n".join(css), "\n".join(body), C["paper"])


def register(mode, f):
    C = CARD[mode]
    rows = f["register"]
    top, line = 82, 34
    h = top + max(len(rows), 1) * line - 4
    # the band carries the key to the symbols, as the header's does
    key, x = [], W - 40 - sum(23 + len(name) * SC + 22 for _, name in MARK_NAMES) + 22
    for kind, name in MARK_NAMES:
        key.append(symbol(MARKS[kind], x, 14, 16, "#5A5A5A") +
                   f'<text x="{x + 23}" y="26.5" font-family="{SANS}" font-size="12" fill="{BAND_MUTE}">{name}</text>')
        x += 23 + len(name) * SC + 22
    body = [band("Summit register", "".join(key))]
    day = None
    for i, e in enumerate(rows):
        y = top + i * line
        if i:
            body.append(f'<line x1="40" y1="{y - 22}" x2="{W - 40}" y2="{y - 22}" stroke="{C["rule"]}"/>')
        # the date once a day, the way a logbook has it
        if e["at"].date() != day:
            day = e["at"].date()
            body.append(f'<text x="40" y="{y}" font-family="{SANS}" font-size="12" font-weight="700" fill="{C["ink"]}">'
                        f'{e["at"]:%b} {e["at"].day}</text>')
        body.append(symbol(MARKS[e["kind"]], 100, y - 14, 18, C["tile"]))
        number = (f'<tspan dx="7" font-family="{SANS}" font-style="normal" font-size="11.5" fill="{C["mute"]}">'
                  f'#{e["number"]}</tspan>') if "number" in e else ""
        body.append(f'<text x="132" y="{y + 1}" font-family="{SERIF}" font-style="italic" font-size="18" '
                    f'fill="{C["ink"]}">{esc(clip(e["repo"], 30))}{number}</text>')
        body.append(f'<text x="450" y="{y}" font-family="{SANS}" font-size="13" fill="{C["mute"]}">'
                    f'{esc(clip(e["remark"], 74))}</text>')
    if not rows:
        body.append(f'<text x="40" y="{top}" font-family="{SANS}" font-size="12" fill="{C["mute"]}">no entries yet</text>')
    label = "Summit register of recent work: " + "; ".join(f'{e["repo"]}: {e["remark"]}' for e in rows[:5])
    return svg(W, h, label, "", "\n".join(body), C["paper"])


def bake_ascii():
    """The mountain seen level from the south, far off: each character cell
    filled if the range rises into it, shaded by how near the ground that
    fills it is, so the front ridges are dense and the far ones fade."""
    with open(mh.DATA, encoding="utf-8") as f:
        s = json.load(f)["summit"]
    top = (s["lat"], s["lon"])
    cols, rows, span, low, snowline = 48, 17, 420, 1900, 2650
    y0, y1 = 0, 420  # sheet rows, north edge to the front
    x0 = mh.ANCHOR[0] - span // 2 - 8
    elev = mh.terrain(top, y0, y1)
    ground = [[elev(x + 0.5, y + 0.5) for x in range(x0, x0 + span + 16)] for y in range(y0, y1)]
    sky = [max(ground[y][x] for y in range(y1 - y0)) for x in range(span + 16)]
    hi = max(sky) + 20
    dz = (hi - low) / rows
    sub = span / cols
    ramp = ".:-=+*#%"
    art, snow = [], []
    for r in range(rows):
        line, mask = "", ""
        zt = hi - r * dz
        zb = zt - dz
        for c in range(cols):
            xs = [int(8 + (c + (k + 0.5) / 4) * sub) for k in range(4)]
            cover = sum(min(1, max(0, (sky[x] - zb) / dz)) for x in xs) / 4
            x = xs[1]
            if cover < 0.3:
                line, mask = line + " ", mask + " "
                continue
            if cover < 0.9:
                slope = (sky[xs[-1]] - sky[xs[0]]) / dz
                line += "/" if slope > 0.5 else "\\" if slope < -0.5 else "_" if cover < 0.55 else "-"
                mask += "s" if sky[x] > snowline else "r"
                continue
            zm = (zt + zb) / 2
            hit = next(y for y in range(y1 - y0 - 1, -1, -1) if ground[y][x] >= zm)
            near = max(0.0, min(0.999, (hit - 150) / (y1 - y0 - 150)))
            line += ramp[int(near * len(ramp))]
            mask += "s" if ground[hit][x] > snowline else "r"
        art.append(line.rstrip())
        snow.append(mask[:len(line.rstrip())])
    data = {"about": "Mt. Baldy from the south in ASCII, for scripts/make_cards.py; regenerate with --fetch. "
                     "snow marks each character as rock (r) or snow (s).",
            "rows": art, "snow": snow}
    with open(ASCII + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(ASCII + ".tmp", ASCII)
    print("\n".join(art))


def main():
    if sys.argv[1:] == ["--fetch"]:
        bake_ascii()
        return
    jobs = {"stats": stats}
    for mode in PALETTES:
        jobs[f"bighorn-{mode}"] = lambda f, mode=mode: bighorn(mode, f)
        jobs[f"register-{mode}"] = lambda f, mode=mode: register(mode, f)
    outputs = {name: os.path.join(ROOT, "assets", f"{name}.svg") for name in jobs}
    # draw and parse all five before touching any, so a bad response or a
    # title that breaks the XML keeps the last good set rather than half of one
    try:
        f = facts(github(), datetime.now(timezone.utc))
        cards = {name: draw(f) for name, draw in jobs.items()}
        for card in cards.values():
            ET.fromstring(card)
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, RuntimeError, ET.ParseError) as e:
        if all(os.path.exists(p) for p in outputs.values()):
            print(f"::warning::couldn't draw the cards ({e}); leaving them as they are")
            return
        sys.exit(f"couldn't draw the cards and there are none yet: {e}")
    for key, path in outputs.items():
        with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as out:
            out.write(cards[key])
    for path in outputs.values():
        os.replace(path + ".tmp", path)
        print(f"  {os.path.relpath(path, ROOT)}  {os.path.getsize(path):,} bytes")


if __name__ == "__main__":
    main()
