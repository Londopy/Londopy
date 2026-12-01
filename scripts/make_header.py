#!/usr/bin/env python3
"""Draws the README's header: Mt. Baldy (Mount San Antonio), the high point
of the San Gabriels, as a shaded relief seen from the south.

Real terrain, lit and tinted by height with winter snow on top and tilted
so the mountain stands up off the sheet, and five real routes to the summit,
one per domain, each drawn in its own line style with two of that domain's
projects as waypoints, each with a live number. Laid out like a park
brochure: a black title band, park-map symbols at the trailhead and the
chairlift, and a black key under the map. Writes:

    assets/header-day.svg     for GitHub's light theme
    assets/header-night.svg   for the dark theme (the README picks with <picture>)

    python3 scripts/make_header.py           # draw, from scripts/baldy.json
    python3 scripts/make_header.py --fetch   # refetch the mountain into scripts/baldy.json

Standard library only. The mountain is fetched once and baked into
scripts/baldy.json and the two relief pictures beside it
(scripts/baldy-relief-{day,night}.png), so the nightly run is offline apart from the live
numbers, and draws the same sheet every time unless a number changes.
GitHub shows README images through <img>, which rules out scripts, web fonts
and anything fetched from inside the SVG, so the motion is plain CSS
animation and the text uses system fonts.
"""
import base64
import json
import math
import os
import re
import struct
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "scripts", "baldy.json")
W, H = 1000, 460
UA = "Londopy-profile-header/1.0 (github.com/Londopy/Londopy)"

# the README's badge green
MOSS = "#4A7B3E"
# one colour per route, keyed by domain; the line style tells them apart too
PALETTES = {
    "day": dict(ink="#141414", halo="#FFFFFF", mute="#4A4A4A",
                climbing="#C2410C", medicine=MOSS, systems="#A8142F", security="#1F6FB2", devtools="#D0306F"),
    "night": dict(ink="#F2F2F2", halo="#0B0B0B", mute="#B8B8B8",
                  climbing="#F59E0B", medicine="#7FB06D", systems="#E8475E", security="#6CB4F0", devtools="#F27BA8"),
}
# the park-brochure parts, the black bands top and bottom, are the same in both themes
BAND_INK, BAND_MUTE = "#FFFFFF", "#BDBDBD"
SANS = "'Helvetica Neue', Helvetica, Arial, sans-serif"
SC = 6.3  # an average sans character at 12px, for fitting labels

# ---- the mountain and the sheet's layout --------------------------------------------
# The ground is laid out MPP metres to the pixel with the summit at ANCHOR,
# then seen from the south: tilted back TILT degrees from straight down,
# heights stretched VE times, and moved so the summit lands at SUMMIT_PX.
# It's a parallel view, so east-west distances stay true and the scale bar
# holds across the sheet. The relief and the routes' screen lines are baked
# for exactly this layout, so a change here needs a --fetch.
ANCHOR = (600, 205)
MPP = 18.0
TILT = 35.0
VE = 1.5
SUMMIT_PX = (ANCHOR[0], 160)
MAP = (0, 0, W, H - 70)  # the area the routes draw in, between the title band and the key
# The routes and the summit come from Londopy/baldy-closure-routes, pinned to
# a commit so a refetch draws the same lines: official Forest Service trail
# lines, and San Antonio Ridge traced over 3DEP lidar where there's no trail.
ROUTES_URL = ("https://raw.githubusercontent.com/Londopy/baldy-closure-routes/"
              "31c124e9f143a1a316c2234de247c36af9d6c7c1/maps/routes.json")
# each route here and the starts of the names of the lines in that file it
# follows, in order from the trailhead
ROUTE_NAMES = {
    "north-backbone": ["North Backbone:"],
    "san-antonio-ridge": ["San Antonio Ridge:"],
    "bear-canyon": ["Mt. Baldy Trail / Bear Canyon"],
    "ski-hut": ["Baldy Bowl / Ski Hut Trail"],
    "devils-backbone": ["Falls Rd / Notch service road", "Devils Backbone"],
}
# Routes that start on the map rather than off its edge, at a named point in
# that file. Both start at Manker Flat: the Bowl up the Falls Road's paved
# first stretch (not in the file, so a straight step) to the Ski Hut Trail,
# the Backbone up the Notch road to Baldy Notch.
TRAILHEADS = {"ski-hut": "Manker Flat", "devils-backbone": "Manker Flat"}
# Points in that file marked the way a park map marks them: the symbols
# beside the point, and where its name starts from the point (dx, dy; to
# the left of a negative dx), or None for no name. A place with no symbols
# is a peak. Telegraph Pk is left out: it sits under the waypoint labels.
PLACES = {
    "Manker Flat": dict(symbols=("trailhead", "parking"), name=(-9, 4)),
    "Baldy Notch": dict(symbols=("lift",), name=None),
    "West Baldy": dict(symbols=(), name=(-6, 17)),
    "Mt. Harwood": dict(symbols=(), name=(8, -5)),
    "Dawson Pk": dict(symbols=(), name=(9, 4)),
    "Pine Mtn": dict(symbols=(), name=(-9, 4)),
    "Iron Mtn": dict(symbols=(), name=(-9, 4)),
    "Thunder Mtn": dict(symbols=(), name=(9, 4)),
}
# The lidar high point reads 10,068 ft; the label shows the published height.
SUMMIT = dict(name="Mt. Baldy", point="Mt. Baldy", ele_ft=10064)
TERRAIN_TILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
TILE_ZOOM = 13  # about 16 m a pixel here, finer than the 18 m sheet

# The routes, in the order they draw: a domain, the real route it climbs, a
# line style, and two waypoints. A waypoint is (project, its number: a
# badges/ file for monthly downloads or None for stars, how far down the
# route's visible length from the summit, 0 to 1, and which label column it
# goes in: a key of COLUMNS).
ROUTES = [
    dict(id="climbing", route="north-backbone", name="North Backbone", style="solid",
         wps=[("whumpf", None, 0.35, 1), ("ropesim", "ropesim", 0.7, 1)]),
    dict(id="medicine", route="bear-canyon", name="Bear Canyon", style="dashed",
         wps=[("DiresQ", None, 0.4, -1), ("drugdose", "drugdose", 0.75, -1)]),
    dict(id="systems", route="devils-backbone", name="Devils Backbone", style="cased",
         wps=[("HideDesktopApps", "hide-desktop-apps", 0.25, 1), ("capture-bypass", None, 0.6, 1)]),
    dict(id="security", route="san-antonio-ridge", name="San Antonio Ridge", style="dotted",
         wps=[("nxtls", None, 0.6, -1), ("deadpoint", "deadpoint", 0.78, -1)]),
    dict(id="devtools", route="ski-hut", name="Baldy Bowl", style="dashdot",
         wps=[("nexium", None, 0.8, 1), ("patchnotes", "patchnotes", 0.9, 1)]),
]
# The label columns, keyed by side: a negative key's x is its labels' right
# edge, a positive key's their left edge, each clear of every route, with how
# high it may start: -1 left of the mountain (below the summit's name), 1
# right of it, clear of the Baldy Notch symbol. Labels stack down each column
# in order, 21 px apart.
COLUMNS = {-1: dict(x=530, top=178), 1: dict(x=824, top=24)}
CYCLE = 18  # seconds: the routes draw one after another, hold, then fade and redraw
BAND = 64  # the black title band above the map


# ---- live numbers -------------------------------------------------------------------

def get(url, data=None, accept="application/json"):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def get_json(url, data=None):
    return json.loads(get(url, data))


def numbers():
    """Every number the sheet shows. Raises if any source is unreachable."""
    # the site's API has every project's stars, DiresQ's under Skythe7
    # included, in one request; it rebuilds nightly with live counts
    stats = get_json("https://londo.me/api/v1/stats.json")["data"]
    projects = {p.get("name"): p for p in get_json("https://londo.me/api/v1/projects.json")["data"]}
    stars = {name: p.get("stars") for name, p in projects.items()}
    labels = {}
    for route in ROUTES:
        for name, badge, _, _ in route["wps"]:
            # each route is one of the site's domains; say so if a project moves
            cluster = (projects.get(name) or {}).get("cluster") or {}
            if cluster.get("id") != route["id"]:
                print(f"::warning::{name} is in {cluster.get('id')!r} on the site, but on the {route['id']} route here")
            if badge:
                # badges/ is refreshed from pypistats earlier in the same workflow run
                with open(os.path.join(ROOT, "badges", f"{badge}.json"), encoding="utf-8") as f:
                    labels[name] = json.load(f)["message"].replace("/month", "/mo")
            else:
                if type(stars.get(name)) is not int:  # not bool, which is an int too
                    raise ValueError(f"no star count for {name} in projects.json")
                labels[name] = f"{stars[name]} star" + "s" * (stars[name] != 1)
    data = {"labels": labels, "projects": stats["projects"], "stars": stats["stars"]["total"]}
    # a changed API shape should keep the old header, not print "None stars" on it
    for key in ("projects", "stars"):
        if type(data[key]) is not int:
            raise ValueError(f"stats.json {key} is {data[key]!r}, not a number")
    return data


# ---- projection ----------------------------------------------------------------------

def per_degree(lat):
    """Metres in a degree of latitude and of longitude at this latitude, on
    the WGS 84 ellipsoid (the usual series)."""
    r = math.radians(lat)
    return (111132.954 - 559.822 * math.cos(2 * r) + 1.175 * math.cos(4 * r),
            111412.84 * math.cos(r) - 93.5 * math.cos(3 * r))


def to_px(lat, lon, top):
    """Lat/lon to sheet pixels, flat around the summit (fine across 40 km)."""
    my, mx = per_degree(top[0])
    return (ANCHOR[0] + (lon - top[1]) * mx / MPP, ANCHOR[1] - (lat - top[0]) * my / MPP)


def to_ll(x, y, top):
    my, mx = per_degree(top[0])
    return (top[0] - (y - ANCHOR[1]) * MPP / my, top[1] + (x - ANCHOR[0]) * MPP / mx)


# ---- fetching the mountain (once, with --fetch) ---------------------------------------

def png_pixels(blob):
    """Decodes an 8-bit RGB or RGBA PNG, enough for the terrain tiles."""
    if blob[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, head = 8, b"", None
    while pos < len(blob):
        n, kind = struct.unpack(">I4s", blob[pos:pos + 8])
        body = blob[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body[:13])
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
    if head is None:
        raise ValueError("PNG without a header")
    w, h, depth, ctype, _, _, interlace = head
    if depth != 8 or ctype not in (2, 6) or interlace:
        raise ValueError(f"unexpected PNG format: depth {depth}, colour type {ctype}, interlace {interlace}")
    bpp = 3 if ctype == 2 else 4
    raw, stride = zlib.decompress(idat), w * bpp
    out, prev, i = bytearray(), bytearray(stride), 0
    for _ in range(h):
        f, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        if f > 4:
            raise ValueError(f"unknown PNG filter {f}")
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += line
        prev = line
    return w, h, bpp, out


def tile_xy(lat, lon, z):
    """Lat/lon to global pixel coordinates at zoom z (Web Mercator, 256 px tiles)."""
    n = 256 * 2 ** z
    r = math.radians(lat)
    return (lon + 180) / 360 * n, (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n


def terrain(top, y0, y1):
    """Elevation in metres at any ground point (x, y) between rows y0 and y1,
    bilinear between the Terrarium terrain tiles' pixels (USGS 3DEP in the
    US): elevation = R*256 + G + B/256 - 32768."""
    corners = [tile_xy(*to_ll(x, y, top), TILE_ZOOM) for x in (-20, W + 20) for y in (y0, y1)]
    tx0, tx1 = int(min(c[0] for c in corners) // 256), int(max(c[0] for c in corners) // 256)
    ty0, ty1 = int(min(c[1] for c in corners) // 256), int(max(c[1] for c in corners) // 256)
    tiles = {}
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            w, h, bpp, px = png_pixels(get(TERRAIN_TILES.format(z=TILE_ZOOM, x=tx, y=ty), accept="image/png"))
            tiles[tx, ty] = [px[k] * 256 + px[k + 1] + px[k + 2] / 256 - 32768 for k in range(0, len(px), bpp)]
            print(f"  tile {tx},{ty}")

    def at(gx, gy):
        t = tiles[int(gx // 256), int(gy // 256)]
        return t[int(gy % 256) * 256 + int(gx % 256)]

    def elev(x, y):
        gx, gy = tile_xy(*to_ll(x, y, top), TILE_ZOOM)
        gx, gy = gx - 0.5, gy - 0.5  # pixel centres
        x0, y0 = math.floor(gx), math.floor(gy)
        fx, fy = gx - x0, gy - y0
        a = at(x0, y0) + (at(x0 + 1, y0) - at(x0, y0)) * fx
        b = at(x0, y0 + 1) + (at(x0 + 1, y0 + 1) - at(x0, y0 + 1)) * fx
        return a + (b - a) * fy

    return elev


# ---- the relief (baked with --fetch) ----------------------------------------------------
# A shaded relief at the sheet's own pixels: light from several directions
# over the real slopes, tinted by height, with winter snow on the summit
# ridges, then tilted into the view with the far slopes fading into haze.
# Drawn once from the elevation tiles and kept as two PNGs, which the sheet
# embeds, since GitHub won't let an SVG in <img> load anything.

# height (m) and colour, chaparral at the foot to bare rock on top
HYPSO = {
    "day": [(600, (196, 184, 150)), (1000, (170, 162, 124)), (1400, (138, 142, 104)), (1800, (104, 124, 88)),
            (2200, (96, 114, 88)), (2550, (138, 132, 118)), (3100, (168, 160, 150))],
    "night": [(600, (58, 52, 42)), (1000, (50, 50, 38)), (1400, (40, 47, 36)), (1900, (32, 41, 34)),
              (2300, (40, 44, 40)), (2600, (58, 58, 58)), (3100, (72, 72, 74))],
}
SNOW = {"day": (232, 236, 242), "night": (138, 148, 166)}
# snow lies lower on the shaded north side than on the sunny south side
SNOWLINE_M = {"north": 2450, "south": 2850}
EXAGGERATION = 1.7
# (azimuth, altitude, weight): mostly the map maker's northwest light, a little from the sides
LIGHTS = [(315, 42, 0.6), (270, 50, 0.2), (360, 50, 0.2)]
HAZE = {"day": (214, 222, 230), "night": (24, 28, 36)}
LOWEST_M = 550  # below anything on the sheet, to size the ground that can show


def view_y(gy, z, base):
    """The screen y of ground row gy at height z (m); x doesn't change."""
    t = math.radians(TILT)
    return SUMMIT_PX[1] + (gy - ANCHOR[1]) * math.cos(t) - (z - base) * math.sin(t) * VE / MPP


def ground_rows(base):
    """The ground rows that can show on the map: the far edge is where low
    ground would rise to the top, the near edge where it drops off the foot."""
    t = math.radians(TILT)
    lift = (base - LOWEST_M) * math.sin(t) * VE / MPP
    return (math.floor(ANCHOR[1] - (SUMMIT_PX[1] + lift) / math.cos(t)) - 4,
            math.ceil(ANCHOR[1] + (MAP[3] + 2 - SUMMIT_PX[1]) / math.cos(t)) + 4)


def tilt(ground, g0, base, modes):
    """Paints each mode's relief into the view: every column swept from the
    front to the back, each ground row filling the pixels it rises above
    the ones in front. Returns the pictures' rows and, per pixel, which
    ground row it shows, for working out what the ridges hide."""
    h = MAP[3] + 2
    colours = {mode: relief(ground, mode) for mode in modes}
    pics = {mode: [bytearray(W * 3) for _ in range(h)] for mode in modes}
    depth = [[None] * W for _ in range(h)]
    n = len(ground)
    for x in range(W):
        top = h
        for r in range(n - 1, -1, -1):
            y = max(0, math.ceil(view_y(g0 + r + 0.5, ground[r][x], base)))
            if y >= top:
                continue
            far = (n - 1 - r) / (n - 1)  # 0 at the front, 1 at the back
            haze = min(0.35, far ** 1.6 * 0.45)
            for mode in modes:
                col = bytes(round(a + (b - a) * haze) for a, b in zip(colours[mode][r][x * 3:x * 3 + 3], HAZE[mode]))
                for yy in range(y, top):
                    pics[mode][yy][x * 3:x * 3 + 3] = col
            for yy in range(y, top):
                depth[yy][x] = g0 + r
            top = y
            if top == 0:
                break
    return {mode: [bytes(row) for row in rows] for mode, rows in pics.items()}, depth


def tint(stops, e):
    if e <= stops[0][0]:
        return stops[0][1]
    for (e0, c0), (e1, c1) in zip(stops, stops[1:]):
        if e <= e1:
            t = (e - e0) / (e1 - e0)
            return tuple(a + (b - a) * t for a, b in zip(c0, c1))
    return stops[-1][1]


def relief(dem, mode):
    """The relief as rows of RGB bytes, from a grid of elevations at pixel centres."""
    h, w = len(dem), len(dem[0])
    lights = []
    for az, alt, weight in LIGHTS:
        # light direction on the sheet: azimuth clockwise from north, y down
        a, b = math.radians(az), math.radians(alt)
        lights.append((math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b), weight))
    rows = []
    for y in range(h):
        up, mid, down = dem[max(y - 1, 0)], dem[y], dem[min(y + 1, h - 1)]
        row = bytearray()
        for x in range(w):
            l, r = mid[max(x - 1, 0)], mid[min(x + 1, w - 1)]
            dx = (r - l) / (2 * MPP) * EXAGGERATION
            dy = (down[x] - up[x]) / (2 * MPP) * EXAGGERATION
            n = math.sqrt(dx * dx + dy * dy + 1)
            shade = sum(wt * max(0.0, (-dx * lx - dy * ly + lz) / n) for lx, ly, lz, wt in lights)
            e = mid[x]
            c = tint(HYPSO[mode], e)
            # facing north (rising toward the bottom of the sheet) lowers the snowline
            north = max(-1.0, min(1.0, dy / (math.hypot(dx, dy) + 1e-9))) if dx or dy else 0.0
            line = SNOWLINE_M["south"] + (SNOWLINE_M["north"] - SNOWLINE_M["south"]) * (north + 1) / 2
            # cliffs past 35 degrees shed most of it
            slope = math.degrees(math.atan(math.hypot(dx, dy) / EXAGGERATION))
            hold = 1.0 if slope < 35 else max(0.3, 1 - (slope - 35) / 20)
            s = min(max((e - line) / 150, 0.0), 1.0) * hold
            c = tuple(a + (b - a) * s for a, b in zip(c, SNOW[mode]))
            k = 0.5 + 0.62 * shade
            row += bytes(min(255, max(0, round(v * k))) for v in c)
        rows.append(bytes(row))
    return rows


def median_cut(pixels, n):
    """A palette of n colours for the pixels: split the box with the widest
    channel at its median until there are n, then average each box."""
    boxes = [pixels]
    while len(boxes) < n:
        spans = [(max(p[c] for p in b) - min(p[c] for p in b), i, c) for i, b in enumerate(boxes) if len(b) > 1 for c in range(3)]
        if not spans:
            break
        _, i, c = max(spans)
        b = sorted(boxes.pop(i), key=lambda p: p[c])
        boxes += [b[:len(b) // 2], b[len(b) // 2:]]
    return [tuple(round(sum(p[c] for p in b) / len(b)) for c in range(3)) for b in boxes]


def png(rows, w, h):
    """Encodes RGB rows as a 256-colour PNG: a third the size of full colour,
    and the relief's texture hides the steps."""
    pixels = [tuple(r[x:x + 3]) for r in rows for x in range(0, len(r), 3)]
    palette = median_cut(pixels[::7], 256)
    nearest = {}

    def index(p):
        key = (p[0] >> 2, p[1] >> 2, p[2] >> 2)
        if key not in nearest:
            nearest[key] = min(range(len(palette)), key=lambda i: sum((a - b) ** 2 for a, b in zip(palette[i], p)))
        return nearest[key]

    raw = bytearray()
    for y in range(h):
        raw.append(0)  # no filter: they don't help a palette image
        raw += bytes(index(p) for p in pixels[y * w:(y + 1) * w])

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0))
            + chunk(b"PLTE", bytes(v for c in palette for v in c))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def km_between(a, b):
    my, mx = per_degree(a[0])
    return math.hypot((a[0] - b[0]) * my, (a[1] - b[1]) * mx) / 1000


def fetch_routes():
    """The summit and each route as a lat/lon line, from baldy-closure-routes."""
    src = get_json(ROUTES_URL)
    lon, lat = src["points"][SUMMIT["point"]]["lonlat"]
    top = (lat, lon)
    lines = {}
    for key, prefixes in ROUTE_NAMES.items():
        line = []
        if key in TRAILHEADS:
            lon, lat = src["points"][TRAILHEADS[key]]["lonlat"]
            line.append((lat, lon))
        parts = []
        for prefix in prefixes:
            matches = [r for r in src["routes"] if r["name"].startswith(prefix)]
            if len(matches) != 1:
                raise ValueError(f"{len(matches)} routes in routes.json start with {prefix!r}")
            parts += matches[0]["lines"]
        for part in parts:
            g = [(b, a) for a, b in part]
            # orient each piece to carry on from the line so far (the first
            # from its end farther from the summit); a gap becomes a straight
            # step from one piece's end to the next one's start
            if line and km_between(line[-1], g[-1]) < km_between(line[-1], g[0]):
                g.reverse()
            if not line and km_between(g[0], top) < km_between(g[-1], top):
                g.reverse()
            line += g
        if km_between(line[-1], top) > 0.01:
            line.append(top)
        # the traced lines have a point every metre or two; half a sheet
        # pixel apart is as fine as the sheet can show
        kept = [line[0]]
        for p in line[1:-1]:
            if km_between(kept[-1], p) * 1000 >= MPP / 2:
                kept.append(p)
        lines[key] = kept + [line[-1]]
    places = {}
    for name in PLACES:
        lon, lat = src["points"][name]["lonlat"]
        places[name] = dict(lat=lat, lon=lon, ft=src["points"][name]["ft"])
    return top, {k: [[round(a, 5), round(b, 5)] for a, b in v] for k, v in lines.items()}, places


def relief_path(mode):
    return os.path.join(ROOT, "scripts", f"baldy-relief-{mode}.png")


def layout():
    return {"size": [W, H], "map": list(MAP), "anchor": list(ANCHOR), "mpp": MPP, "tilt": TILT, "ve": VE,
            "summit_px": list(SUMMIT_PX)}


def on_screen(line, top, elev, depth, base, g0, g1):
    """A route's points in the view as [x, y, seen]: seen is 0 where a ridge
    in front hides the ground the point is on. Points on ground that can't
    show are left out; the routes enter the map from its edges anyway."""
    out = []
    for lat, lon in line:
        gx, gy = to_px(lat, lon, top)
        if not g0 <= gy < g1 - 1 or not 0 <= gx < W - 1:
            continue
        x, y = gx, view_y(gy, elev(gx, gy), base)
        row = depth[int(y)] if 0 <= y < len(depth) else None
        # the pixel shows this point's own ground, or ground just behind it;
        # ground more than 2 rows in front means a ridge hides it
        seen = row is None or row[int(x)] is None or row[int(x)] <= gy + 2
        out.append([round(x, 1), round(y, 1), int(seen)])
    return out


def fetch():
    top, lines, places = fetch_routes()
    print(f"  summit {top}, routes: " + ", ".join(f"{k} {len(v)} pts" for k, v in lines.items()))
    base = SUMMIT["ele_ft"] / 3.28084
    g0, g1 = ground_rows(base)
    elev = terrain(top, g0 - 5, g1 + 5)
    ground = [[elev(x + 0.5, y + 0.5) for x in range(W)] for y in range(g0, g1)]
    pics, depth = tilt(ground, g0, base, PALETTES)
    # the route points first, so a failure can't leave new pictures beside old routes
    view = {k: on_screen(v, top, elev, depth, base, g0, g1) for k, v in lines.items()}
    print("  hidden behind ridges: " + ", ".join(f"{k} {sum(1 for p in v if not p[2])}" for k, v in view.items()))
    marked = {}
    for name, p in places.items():
        seen = on_screen([(p["lat"], p["lon"])], top, elev, depth, base, g0, g1)
        if not seen or not seen[0][2] or not inside(seen[0][:2]):
            raise ValueError(f"{name} is off the map or behind a ridge; take it out of PLACES")
        marked[name] = {"x": seen[0][0], "y": seen[0][1], "ft": p["ft"]}
    for mode, rows in pics.items():
        path = relief_path(mode)
        with open(path + ".tmp", "wb") as f:
            f.write(png(rows, W, len(rows)))
        os.replace(path + ".tmp", path)
        print(f"  {os.path.relpath(path, ROOT)}  {os.path.getsize(path):,} bytes")
    data = {
        "about": "Mt. Baldy (Mount San Antonio) for scripts/make_header.py; regenerate with --fetch.",
        "sources": {
            "routes": "Londopy/baldy-closure-routes (maps/routes.json): USDA Forest Service trail lines, "
                      "public domain, and a ridge line traced over USGS 3DEP lidar",
            "elevation": "Terrarium terrain tiles (AWS Open Data, elevation-tiles-prod); in the US from "
                         "USGS 3DEP, public domain",
        },
        "layout": layout(),
        "summit": {"name": SUMMIT["name"], "lat": top[0], "lon": top[1], "ele_m": round(base, 2)},
        "places": marked,
    }
    with open(DATA + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        # one route per line keeps the file diffable; each is [x, y, seen] in the view
        body = json.dumps(data, ensure_ascii=False, indent=1)
        routes = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, separators=(',', ':'))}" for k, v in view.items())
        f.write(body[:-2] + ',\n "routes": {\n' + routes + "\n }\n}\n")
    os.replace(DATA + ".tmp", DATA)
    print(f"  {os.path.relpath(DATA, ROOT)}  {os.path.getsize(DATA):,} bytes")


def load():
    with open(DATA, encoding="utf-8") as f:
        data = json.load(f)
    if data["layout"] != layout() or set(data["places"]) != set(PLACES):
        sys.exit("the sheet's layout or PLACES changed since baldy.json was fetched; run with --fetch")
    data["relief"] = {}
    for mode in PALETTES:
        with open(relief_path(mode), "rb") as f:
            data["relief"][mode] = base64.b64encode(f.read()).decode("ascii")
    return data


def simplify(pts, eps=0.6):
    """Ramer-Douglas-Peucker: drops points that sit on the line anyway, with
    no visible change."""
    if len(pts) < 3:
        return pts
    (ax, ay), (bx, by) = pts[0], pts[-1]
    dx, dy = bx - ax, by - ay
    norm = math.hypot(dx, dy)
    far, at = 0.0, 0
    for i in range(1, len(pts) - 1):
        # a line that comes back to where it started has no chord to measure
        # against; use the distance from that point instead
        if norm < 1e-6:
            d = math.hypot(pts[i][0] - ax, pts[i][1] - ay)
        else:
            d = abs(dy * (pts[i][0] - ax) - dx * (pts[i][1] - ay)) / norm
        if d > far:
            far, at = d, i
    if far <= eps:
        return [pts[0], pts[-1]]
    return simplify(pts[:at + 1], eps)[:-1] + simplify(pts[at:], eps)


# ---- the sheet ------------------------------------------------------------------------

def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def style(route_css):
    # Every animation ends where the static picture is: the routes drawn and
    # the waypoints shown. So reduced motion, or a viewer that doesn't
    # animate, still gets the whole sheet.
    return f"""<style>
{route_css}
@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important }} }}
</style>"""


def halo(P, x, y, body, size=12, weight=400, anchor="start", fill=None):
    """Map lettering: set straight on the relief, with a halo in the ground
    colour so it reads over snow and shadow alike."""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{SANS}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{fill or P["ink"]}" stroke="{P["halo"]}" stroke-width="3.2" '
            f'stroke-linejoin="round" stroke-opacity=".9" paint-order="stroke">{body}</text>')


# Park-map pictographs, each drawn white in a 16-unit box on a black tile
GLYPHS = {
    # a hiker with a pack and a stick
    "trailhead": ('<circle cx="8.6" cy="2.9" r="1.7" fill="#fff"/>'
                  '<rect x="4.6" y="5.2" width="2.4" height="3.8" rx=".6" fill="#fff"/>'
                  '<path d="M8.2 5.4L7.3 9.6L5.6 14.2M7.3 9.6L9.6 11.8L9.9 14.4M8 6.6L10.6 8.8M11.4 5.2L12.4 14.6" '
                  'fill="none" stroke="#fff" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'),
    "parking": ('<path d="M5.6 14V2.6H9.4A3.3 3.3 0 0 1 9.4 9.2H5.6" fill="none" stroke="#fff" stroke-width="2.3" '
                'stroke-linejoin="round"/>'),
    # two chairs hung from the haul rope
    "lift": ('<path d="M1 6.6L15 2.2M3.4 5.9V9.2M10.2 3.8V7.1" stroke="#fff" stroke-width="1.1"/>'
             '<path d="M2.6 9.2H4.2V12.8H7.4V14.4H2.6Z" fill="#fff"/>'
             '<path d="M9.4 7.1H11V10.7H14.2V12.3H9.4Z" fill="#fff"/>'),
    "peak": '<path d="M8 3L14 13H2Z" fill="#fff"/>',
}
SYMBOL_NAMES = [("trailhead", "Trailhead"), ("parking", "Parking"), ("lift", "Chairlift"), ("peak", "Peak")]


def symbol(glyph, x, y, size=17, edge=None):
    s = size / 16
    border = f' stroke="{edge}" stroke-width="{1.2 / s:.2f}"' if edge else ""
    return (f'<g transform="translate({x:.1f} {y:.1f}) scale({s:.4f})">'
            f'<rect width="16" height="16" rx="2.4" fill="#000"{border}/>{glyph}</g>')


def title_band():
    """The black band across the top, the way a park brochure opens: the
    name, the map's symbols, and where this is."""
    out = [f'<rect width="{W}" height="{BAND}" fill="#000"/>',
           f'<text x="24" y="45" font-family="{SANS}" font-size="38" font-weight="700" letter-spacing="-0.5" '
           f'fill="{BAND_INK}">Londopy</text>',
           f'<text x="{W - 24}" y="29" text-anchor="end" font-family="{SANS}" font-size="15" font-weight="700" '
           f'fill="{BAND_INK}">Mt. Baldy</text>',
           f'<text x="{W - 24}" y="47" text-anchor="end" font-family="{SANS}" font-size="12" '
           f'fill="{BAND_MUTE}">San Gabriel Mountains, California</text>']
    x = 330
    for kind, name in SYMBOL_NAMES:
        out.append(symbol(GLYPHS[kind], x, 23, 18, "#5A5A5A") +
                   f'<text x="{x + 25}" y="36" font-family="{SANS}" font-size="12" fill="{BAND_MUTE}">{name}</text>')
        x += 25 + len(name) * SC + 26
    return "\n".join(out)


def stroke(P, route, d):
    """A route's line in its style. The key draws its samples with this
    too, so the key always matches the map."""
    c = P[route["id"]]
    base = f'd="{d}" fill="none" stroke-linejoin="round"'
    if route["style"] == "cased":
        # a double line, like a road on a quad sheet
        return (f'<path {base} stroke="{c}" stroke-width="5"/>'
                f'<path {base} stroke="{P["halo"]}" stroke-width="1.8"/>')
    dash = {"solid": "", "dashed": ' stroke-dasharray="8 5"', "dotted": ' stroke-dasharray="0.1 6"',
            "dashdot": ' stroke-dasharray="10 4 2 4"'}[route["style"]]
    width = 3.6 if route["style"] == "dotted" else 2.8
    # a casing underneath, so the line reads over snow and shadow alike
    return (f'<path {base} stroke="{P["halo"]}" stroke-width="{width + 2.6}" stroke-opacity=".6" stroke-linecap="round"/>'
            f'<path {base} stroke="{c}" stroke-width="{width}" stroke-linecap="round"{dash}/>')


def inside(p):
    return MAP[0] <= p[0] <= MAP[2] and MAP[1] <= p[1] <= MAP[3]


def visible(pts):
    """The part of a route from where it enters the map to the summit, as
    [x, y, seen] points. Every route ends inside, so walk back from the
    summit to the first point outside, and start on the map's edge between
    the two."""
    for i in range(len(pts) - 1, 0, -1):
        if not inside(pts[i - 1]):
            (ax, ay, _), (bx, by, seen) = pts[i - 1], pts[i]
            lo, hi = 0.0, 1.0  # bisect for the crossing; the segment is short
            for _ in range(30):
                mid = (lo + hi) / 2
                if inside((ax + (bx - ax) * mid, ay + (by - ay) * mid)):
                    hi = mid
                else:
                    lo = mid
            return [(ax + (bx - ax) * hi, ay + (by - ay) * hi, seen)] + pts[i:]
    return pts


def runs(pts):
    """The stretches of a route that aren't behind a ridge (both ends seen),
    each simplified."""
    out, cur = [], []
    for a, b in zip(pts, pts[1:]):
        if a[2] and b[2]:
            cur = cur or [a[:2]]
            cur.append(b[:2])
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [simplify(r, 0.8) for r in out]


def along(pts, frac):
    """The point `frac` of the way down the route from the summit."""
    left = frac * sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    for i in range(len(pts) - 1, 0, -1):
        step = math.dist(pts[i], pts[i - 1])
        if step >= left:
            t = left / step if step else 0
            return (pts[i][0] + (pts[i - 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i - 1][1] - pts[i][1]) * t)
        left -= step
    return pts[0]


def stack(items, blocked):
    """Places each waypoint's label in its column: in the order of the
    waypoints' heights, 21 px apart, as near level with its waypoint as the
    labels above allow, stepping down past any place's name in the way,
    and pushed up if the column runs past the key."""
    for side, col in COLUMNS.items():
        group = sorted((it for it in items if it["side"] == side), key=lambda it: it["y"])
        prev = col["top"] - 21
        for it in group:
            it["lx"] = col["x"] - it["w"] if side < 0 else col["x"]
            it["ly"] = max(it["y"] - 8, prev + 21)
            for _, x0, y0, x1, y1 in blocked:
                if x0 < it["lx"] + it["w"] and it["lx"] < x1 and y0 < it["ly"] + 15 and it["ly"] - 6 < y1:
                    # a pixel past what no_overlaps asks for, so rounding can't fail it
                    it["ly"] = y1 + 7
            prev = it["ly"]
        over = prev - (MAP[3] - 22)
        for it in group:
            it["ly"] -= max(over, 0)


def routes(P, mtn, labels, blocked):
    """The five routes, each drawn in its window of the cycle, with its
    waypoints appearing as it reaches them."""
    slot = 45 / len(ROUTES)  # all five draw in the first 45% of the cycle
    defs, lines, marks, css, items = [], [], [], [], []
    for k, route in enumerate(ROUTES):
        tail = visible([tuple(p) for p in mtn["routes"][route["route"]]])
        pts = simplify([(x, y) for x, y, _ in tail], 0.8)
        # behind a ridge, a route shows only as the faint line underneath
        d_seen = "".join("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in run) for run in runs(tail))
        c = P[route["id"]]
        d = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        s, e = k * slot, (k + 1) * slot
        # The styled line is revealed through a mask, because its own dashes
        # (dotted, dash-dot) can't also carry the draw-on dash. The mask
        # stroke runs 1 -> 0 on pathLength="1" at a steady speed; without
        # animation it's a plain solid stroke, so the whole route shows.
        defs.append(f'<mask id="m-{route["id"]}" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}">'
                    f'<path class="rv{k}" pathLength="1" d="{d}" fill="none" stroke="#fff" stroke-width="12" '
                    f'stroke-linecap="round" stroke-linejoin="round"/></mask>')
        dash = "stroke-dasharray: 1 1"
        css.append(f"@keyframes rv{k} {{ 0%,{s:g}% {{ {dash}; stroke-dashoffset: 1; animation-timing-function: linear }}"
                   f" {e:g}%,92% {{ {dash}; stroke-dashoffset: 0; opacity: 1 }} 100% {{ {dash}; stroke-dashoffset: 0; opacity: 0 }} }}"
                   f" .rv{k} {{ animation: rv{k} {CYCLE}s infinite }}")
        # faint underneath, so every route reads before it's drawn
        lines.append(f'<g opacity=".3">{stroke(P, route, d)}</g><g mask="url(#m-{route["id"]})">{stroke(P, route, d_seen)}</g>')
        for j, (name, _, frac, side) in enumerate(route["wps"]):
            x, y = along(pts, frac)
            # appear as the line reaches the point, frac of the way back from the top
            t = s + (1 - frac) * (e - s)
            cls = f"wp{k}{j}"
            css.append(f"@keyframes {cls} {{ 0%,{t:.1f}% {{ opacity: 0 }} {t + 2:.1f}%,92% {{ opacity: 1 }} 100% {{ opacity: 0 }} }}"
                       f" .{cls} {{ animation: {cls} {CYCLE}s infinite }}")
            w = (len(name) + 1 + len(labels[name])) * SC + 4
            items.append(dict(cls=cls, c=c, x=round(x, 1), y=round(y, 1), side=side, name=name, num=labels[name], w=w))
    stack(items, blocked)
    for it in items:
        # the leader stops just short of whichever end of the label faces its waypoint
        it["near"] = it["lx"] - 3 if it["x"] < it["lx"] else it["lx"] + it["w"] + 3
        body = f'<tspan font-weight="700">{esc(it["name"])}</tspan> <tspan fill="{P["mute"]}">{esc(it["num"])}</tspan>'
        right = it["side"] > 0
        marks.append(f'<g class="{it["cls"]}">'
                     f'<line x1="{it["x"]}" y1="{it["y"]}" x2="{it["near"]:.1f}" y2="{it["ly"] + 4.5:.1f}" stroke="{it["c"]}" stroke-width="1.2"/>'
                     f'<circle cx="{it["x"]}" cy="{it["y"]}" r="4.5" fill="{P["halo"]}" stroke="{it["c"]}" stroke-width="2"/>'
                     + halo(P, it["lx"] + (2 if right else it["w"] - 2), it["ly"] + 9, body, anchor="start" if right else "end")
                     + '</g>')
    boxes = [(it["name"], it["lx"], it["ly"] - 4, it["lx"] + it["w"], it["ly"] + 13,
              (it["x"], it["y"], it["near"], it["ly"] + 4.5)) for it in items]
    return "<defs>" + "".join(defs) + "</defs>\n" + "\n".join(lines) + "\n" + "\n".join(marks), "\n".join(css), boxes


def summit(P, mtn):
    """The peak every route ends on, named to its upper left, in the one
    stretch of the mountain no route comes up. Returns the mark and the
    box the labels must stay clear of."""
    x, y = SUMMIT_PX
    feet = round(mtn["summit"]["ele_m"] * 3.28084)
    svg = (f'<path d="M{x} {y - 10}L{x + 9} {y + 6}L{x - 9} {y + 6}Z" fill="{P["ink"]}" stroke="{P["halo"]}" stroke-width="1.5"/>'
           + halo(P, x - 16, y - 20, esc(mtn["summit"]["name"]), 15, 700, "end")
           + halo(P, x - 16, y - 5, f"{feet:,} ft", 12, 400, "end", P["mute"]))
    return svg, ("the summit's name", x - 16 - 80, y - 34, x - 10, y - 1)


def places(P, mtn):
    """The other named places, marked like a park map: a peak gets a small
    triangle, anything else its symbols beside a dot on the exact spot.
    Returns the marks and their boxes, which the labels must stay clear of."""
    svg, boxes = [], []
    for name, p in mtn["places"].items():
        x, y, at = p["x"], p["y"], PLACES[name]["name"]
        kinds = PLACES[name]["symbols"]
        text = f'<tspan font-weight="700">{esc(name)}</tspan> <tspan fill="{P["mute"]}">{p["ft"]:,} ft</tspan>'
        width = (len(name) + 1 + len(f"{p['ft']:,} ft")) * 5.8
        if kinds:
            svg.append(f'<circle cx="{x}" cy="{y}" r="3" fill="{P["halo"]}" stroke="{P["ink"]}" stroke-width="1.4"/>')
            for i, kind in enumerate(kinds):
                svg.append(symbol(GLYPHS[kind], x + 6 + i * 19, y + 3, 17, "#FFFFFF"))
            box = [x - 4, y - 4, x + 6 + len(kinds) * 19, y + 21]
        else:
            svg.append(f'<path d="M{x:.1f} {y - 5:.1f}L{x + 5:.1f} {y + 3:.1f}L{x - 5:.1f} {y + 3:.1f}Z" fill="{P["ink"]}" '
                       f'stroke="{P["halo"]}" stroke-width="1.2"/>')
            box = [x - 6, y - 6, x + 6, y + 4]
        boxes.append((name, *box))
        if at:
            tx, ty = x + at[0], y + at[1]
            left = at[0] < 0
            svg.append(halo(P, tx, ty, text, 11, 400, "end" if left else "start"))
            boxes.append((f"{name}'s name", tx - width - 2 if left else tx - 2, ty - 10, tx + 2 if left else tx + width + 2, ty + 3))
    return "\n".join(svg), boxes


def key(P, data, surveyed):
    """The black strip under the map: the routes (domain, then the real
    route), then the fine print, credits and a true scale bar."""
    top = MAP[3]
    band = dict(P, halo="#000")
    out = [f'<rect x="0" y="{top}" width="{W}" height="{H - top}" fill="#000"/>']
    for k, route in enumerate(ROUTES):
        x = 24 + k * 168
        out.append(stroke(band, route, f"M{x} {top + 20}H{x + 30}") +
                   f'<text x="{x + 38}" y="{top + 24}" font-family="{SANS}" font-size="12" font-weight="700" fill="{BAND_INK}">{route["id"]}</text>'
                   f'<text x="{x + 38}" y="{top + 38}" font-family="{SANS}" font-size="11" fill="{BAND_MUTE}">{esc(route["name"])}</text>')
    # says plainly what isn't to scale: the heights are stretched (VE)
    fine = (f"{data['projects']} projects, {data['stars']} stars. Seen from the south, heights stretched {VE:g}x. "
            f"Terrain USGS 3DEP, trails USDA Forest Service, {surveyed}.")
    y = top + 59
    # a true 2 km scale bar in four 500 m blocks; true across the sheet,
    # since the view keeps east-west distances
    block = 500 / MPP
    bar = "".join(f'<rect x="{830 + k * block:g}" y="{y - 5}" width="{block:g}" height="4" fill="{BAND_INK if k % 2 == 0 else "#000"}" '
                  f'stroke="{BAND_INK}" stroke-width=".6"/>' for k in range(4))
    out.append(f'<text x="24" y="{y}" font-family="{SANS}" font-size="10.5" fill="{BAND_MUTE}">{esc(fine)}</text>'
               f'{bar}<text x="{836 + 4 * block:g}" y="{y}" font-family="{SANS}" font-size="10" fill="{BAND_MUTE}">2 km</text>')
    return "\n".join(out)


def sheet(mode, mtn, data, surveyed):
    P = PALETTES[mode]
    peak, peak_box = summit(P, mtn)
    marks, place_boxes = places(P, mtn)
    paths, route_css, boxes = routes(P, mtn, data["labels"], place_boxes)
    no_overlaps(boxes, [peak_box] + place_boxes)
    picture = (f'<image x="0" y="0" width="{W}" height="{MAP[3] + 2}" preserveAspectRatio="none" '
               f'href="data:image/png;base64,{mtn["relief"][mode]}"/>')
    body = "\n".join([title_band(), f'<g transform="translate(0 {BAND})">', picture, paths, marks, peak,
                      key(P, data, surveyed), "</g>"])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H + BAND}" width="{W}" height="{H + BAND}" role="img" '
            f'aria-label="Londopy: Mt. Baldy (Mount San Antonio) in shaded relief, seen from the south, with five real routes '
            f'by domain up to the summit and park-map symbols at the trailhead and the chairlift">\n'
            f'{style(route_css)}\n{body}\n</svg>\n')


def no_overlaps(labels, marks):
    """Fails if a waypoint label would cover another label, the summit's
    name or a place's mark, or leave the map, or if two places' marks and
    names overlap each other. A longer number can push labels together, an
    edit to PLACES can push names together, and a failed check keeps the
    last good header."""
    for i, (name, x0, y0, x1, y1) in enumerate(marks):
        for other, a0, b0, a1, b1 in marks[i + 1:]:
            # a place's name may touch its own mark
            if other != f"{name}'s name" and x0 < a1 and a0 < x1 and y0 < b1 and b0 < y1:
                raise ValueError(f"{name!r} overlaps {other!r}")
    boxes = [b[:5] for b in labels] + marks
    for i, (name, x0, y0, x1, y1, leader) in enumerate(labels):
        if x0 < MAP[0] + 2 or x1 > MAP[2] - 2 or y0 < MAP[1] + 2 or y1 > MAP[3] - 2:
            raise ValueError(f"the {name!r} label runs off the map")
        for other, a0, b0, a1, b1 in boxes[i + 1:]:
            if x0 < a1 + 2 and a0 < x1 + 2 and y0 < b1 + 2 and b0 < y1 + 2:
                raise ValueError(f"the {name!r} label overlaps {other!r}")
        # the leader line too: one running behind another box would make that
        # box read as this waypoint's label
        for other, a0, b0, a1, b1 in boxes:
            if other != name and crosses(leader, (a0, b0, a1, b1)):
                raise ValueError(f"the leader line of {name!r} passes through {other!r}")


def crosses(seg, box):
    """Whether the segment (x0, y0, x1, y1) passes through the box (clipping
    the segment to the box's slabs, Liang-Barsky)."""
    x0, y0, x1, y1 = seg
    lo, hi = 0.0, 1.0
    for p, q in ((x0 - x1, x0 - box[0]), (x1 - x0, box[2] - x0), (y0 - y1, y0 - box[1]), (y1 - y0, box[3] - y0)):
        if p == 0:
            if q < 0:
                return False
        elif p < 0:
            lo = max(lo, q / p)
        else:
            hi = min(hi, q / p)
    return lo < hi


def check(text):
    """Fails on a sheet that parses wrong or has a path that draws nothing (a
    subpath whose points are all the same)."""
    root = ET.fromstring(text)
    for el in root.iter("{http://www.w3.org/2000/svg}path"):
        d = el.get("d")
        if not re.fullmatch(r"[ML0-9. -]+", d):
            continue  # only plain M/L point lists: the routes
        for sub in d.split("M")[1:]:
            nums = re.findall(r"-?\d+(?:\.\d+)?", sub)
            if len(set(zip(nums[::2], nums[1::2]))) < 2:
                raise ValueError(f"a subpath draws nothing: M{sub[:40]}")


def main():
    if sys.argv[1:] == ["--fetch"]:
        fetch()
        return
    mtn = load()
    outputs = {mode: os.path.join(ROOT, "assets", f"header-{mode}.svg") for mode in PALETTES}
    try:
        data = numbers()
    except Exception as e:
        # same rule as the badge step: a flaky source leaves the last good sheet
        # alone, with a warning in the Actions log so a lasting break is seen
        if all(os.path.exists(p) for p in outputs.values()):
            print(f"::warning::couldn't fetch the header's numbers ({e}); leaving the header as it is")
            return
        sys.exit(f"couldn't fetch the numbers and there's no header yet: {e}")
    # month, not day, so the file only changes when something real does
    surveyed = datetime.now(timezone.utc).strftime("%Y-%m")
    # draw and check both before touching either file, then swap each in
    # whole, so an error can't leave a half-written or empty header behind
    try:
        sheets = {mode: sheet(mode, mtn, data, surveyed) for mode in outputs}
        for text in sheets.values():
            check(text)
    except ValueError as e:
        # a label that no longer fits, say: keep the last good header, loudly
        print(f"::warning::the header didn't pass its checks ({e}); leaving it as it is")
        return
    os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
    for mode, path in outputs.items():
        with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            f.write(sheets[mode])
        os.replace(path + ".tmp", path)
        print(f"  {os.path.relpath(path, ROOT)}  {os.path.getsize(path):,} bytes")
    print(f"  {json.dumps(data)}")


if __name__ == "__main__":
    main()
