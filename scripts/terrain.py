"""Render the GitHub contribution calendar as a topographic contour map (SVG).

Usage:  GITHUB_TOKEN=... python scripts/terrain.py <login> <out.svg>
        python scripts/terrain.py --demo <out.svg>      (random data, no API)
"""
import datetime as dt
import json
import os
import sys
import urllib.request

import contourpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, P = 1200, 340, 48
MAP_X, MAP_Y, MAP_W, MAP_H = P, 104, W - 2 * P, 170


def fetch(login):
    q = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
           totalContributions weeks{contributionDays{date contributionCount weekday}}}}}}"""
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": q, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    cal = json.load(urllib.request.urlopen(req))["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    grid = np.zeros((7, len(weeks)))
    dates = []
    for x, wk in enumerate(weeks):
        for d in wk["contributionDays"]:
            grid[d["weekday"], x] = d["contributionCount"]
            dates.append((d["date"], d["contributionCount"]))
    return grid, cal["totalContributions"], dates


def demo():
    rng = np.random.default_rng(3)
    grid = (rng.random((7, 53)) < 0.12) * rng.integers(1, 9, (7, 53))
    grid[:, 40:46] += rng.integers(0, 6, (7, 6))
    end = dt.date.today()
    dates = [((end - dt.timedelta(days=371 - i)).isoformat(), int(grid[i % 7, i // 7])) for i in range(371)]
    return grid.astype(float), int(grid.sum()), dates


def blur(a, sigma):
    r = int(sigma * 3)
    k = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * sigma ** 2)); k /= k.sum()
    a = np.pad(a, r, mode="edge")
    a = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 0, a)
    a = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 1, a)
    return a[r:-r, r:-r]


def render(grid, total, dates, out):
    s = 10  # upsample factor
    padded = np.pad(np.log1p(grid), 1)
    z = np.kron(padded, np.ones((s, s)))
    z = blur(z, 7.0)
    zmax = z.max() if z.max() > 0 else 1
    z = z / zmax
    gh, gw = z.shape
    # padded grid spans one extra cell on every side of the map area
    cw, ch = MAP_W / grid.shape[1], MAP_H / 7
    ox, oy = MAP_X - cw, MAP_Y - ch
    sx, sy = (MAP_W + 2 * cw) / gw, (MAP_H + 2 * ch) / gh
    gen = contourpy.contour_generator(z=z)

    parts = []
    # faint day grid: one dot per calendar day
    dots = []
    for x in range(grid.shape[1]):
        for y in range(7):
            dots.append(f"M{MAP_X + (x + .5) * cw:.1f} {MAP_Y + (y + .5) * ch:.1f}h.01")
    parts.append(f'<path d="{"".join(dots)}" stroke="#2a2a2a" stroke-width="2.2" stroke-linecap="round"/>')

    levels = np.linspace(0.06, 0.96, 12)
    for i, lv in enumerate(levels):
        d = []
        for line in gen.lines(lv):
            if len(line) < 3:
                continue
            pts = line[::2] if len(line) > 10 else line
            d.append("M" + " ".join(f"{ox + (px + .5) * sx:.1f} {oy + (py + .5) * sy:.1f}" for px, py in pts))
        if not d:
            continue
        shade = int(58 + 170 * (i / (len(levels) - 1)) ** 1.3)
        col = f"#{shade:02x}{shade:02x}{shade:02x}"
        parts.append(f'<path class="c" style="animation-delay:{i * 0.09:.2f}s" d="{" ".join(d)}" fill="none" '
                     f'stroke="{col}" stroke-width="{1 + (i == len(levels) - 1) * 0.6}" pathLength="1"/>')

    # peak marker
    best = max(dates, key=lambda t: t[1]) if dates else None
    if best and best[1] > 0:
        py, px = np.unravel_index(np.argmax(z), z.shape)
        mx, my = ox + (px + .5) * sx, oy + (py + .5) * sy
        parts.append(f'<path d="M{mx:.1f} {my - 7:.1f}l6 10h-12z" fill="#f2f2f2"/>')
        peak_txt = f"PEAK {best[1]} ON {dt.date.fromisoformat(best[0]).strftime('%d %b').upper()}"
    else:
        peak_txt = "PEAK  —"

    # month ticks along the bottom
    ticks = []
    if dates:
        first = dt.date.fromisoformat(dates[0][0])
        for i, (d, _) in enumerate(dates):
            day = dt.date.fromisoformat(d)
            if day.day == 1:
                x = MAP_X + (i // 7 + .5) * cw
                ticks.append(f'<text x="{x:.1f}" y="{MAP_Y + MAP_H + 34}" class="m" fill="#5c5c5c">{day.strftime("%b").upper()}</text>')
                ticks.append(f'<line x1="{x:.1f}" y1="{MAP_Y + MAP_H + 12}" x2="{x:.1f}" y2="{MAP_Y + MAP_H + 18}" stroke="#3a3a3a"/>')

    font = open(os.path.join(HERE, "mono.woff2.b64")).read().strip()
    label = "CONTRIBUTION TERRAIN"
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<style>@font-face{{font-family:DMono;src:url(data:font/woff2;base64,{font}) format('woff2');}}
.m{{font-family:DMono,monospace;font-size:12px;letter-spacing:3px}}
.c{{stroke-dasharray:1;stroke-dashoffset:1;animation:draw 2.4s ease-out forwards}}
@keyframes draw{{to{{stroke-dashoffset:0}}}}</style>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" fill="#000" stroke="#262626"/>
<text x="{P}" y="60" class="m" style="font-size:13px;letter-spacing:4px" fill="#8f8f8f">{label}</text>
<line x1="{P + 300}" y1="55" x2="{W - P - 420}" y2="55" stroke="#262626"/>
<text x="{W - P}" y="60" class="m" text-anchor="end"><tspan fill="#f2f2f2">{total} IN 12 MO</tspan><tspan fill="#5c5c5c">  ·  {peak_txt}</tspan></text>
<clipPath id="k"><rect x="{P - 20}" y="80" width="{W - 2 * P + 40}" height="{MAP_H + 44}"/></clipPath>
<g clip-path="url(#k)">{"".join(parts)}</g>
{"".join(ticks)}
</svg>'''
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    open(out, "w").write(svg)


if __name__ == "__main__":
    if sys.argv[1] == "--demo":
        render(*demo(), sys.argv[2])
    else:
        render(*fetch(sys.argv[1]), sys.argv[2])
