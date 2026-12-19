"""Threat level meter: a fake DEFCON board driven by real GitHub activity.

Usage:  GITHUB_TOKEN=... python scripts/threat.py <login> <out.svg>
        python scripts/threat.py --demo <level 1-5> <out.svg>
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
TZ = ZoneInfo("America/Sao_Paulo")
W, H, P = 1200, 310, 48

LEVELS = {
    5: ("ASLEEP", "No pushes in 7 days. Presumed offline, touching grass."),
    4: ("WARMING UP", "Keyboard activity detected. Coffee levels rising."),
    3: ("CAFFEINATED", "Sustained activity. Approach with caution."),
    2: ("SHIPPING", "Code is leaving the building. Brace for merges."),
    1: ("3AM COMMITS DETECTED", "Pushes after midnight. Sleep schedule compromised."),
}


def api(url, data=None):
    req = urllib.request.Request(url, data=data, headers={
        "Authorization": f"bearer {os.environ['GITHUB_TOKEN']}",
        "Content-Type": "application/json", "Accept": "application/vnd.github+json"})
    return json.load(urllib.request.urlopen(req))


def collect(login):
    now = dt.datetime.now(dt.timezone.utc)
    q = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
           weeks{contributionDays{date contributionCount}}}}}}"""
    cal = api("https://api.github.com/graphql",
              json.dumps({"query": q, "variables": {"login": login}}).encode())
    days = [d for w in cal["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
            for d in w["contributionDays"]]
    cutoff = (now.astimezone(TZ) - dt.timedelta(days=7)).date().isoformat()
    week = sum(d["contributionCount"] for d in days if d["date"] > cutoff)
    active_days = [d["date"] for d in days if d["contributionCount"] > 0]

    events = api(f"https://api.github.com/users/{login}/events/public?per_page=100")
    pushes = [dt.datetime.fromisoformat(e["created_at"].replace("Z", "+00:00"))
              for e in events if e["type"] in ("PushEvent", "CreateEvent", "PullRequestEvent")]
    recent = [t for t in pushes if now - t < dt.timedelta(days=7)]
    late = sum(1 for t in recent if t.astimezone(TZ).hour < 5)
    last = max(pushes) if pushes else None
    if last is None and active_days:
        last = dt.datetime.fromisoformat(active_days[-1] + "T12:00:00+00:00")
    return {"week": week, "late": late, "last": last, "now": now}


def level_for(s):
    if s["late"] > 0 and s["week"] > 0:
        return 1
    if s["week"] >= 10:
        return 2
    if s["week"] >= 3:
        return 3
    if s["week"] >= 1:
        return 4
    return 5


def ago(last, now):
    if last is None:
        return "NEVER"
    m = int((now - last).total_seconds() // 60)
    if m < 60:
        return f"{m}M AGO"
    if m < 60 * 48:
        return f"{m // 60}H AGO"
    return f"{m // 1440}D AGO"


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render(s, out, level=None):
    lv = level or level_for(s)
    name, flavor = LEVELS[lv]
    font = {k: open(os.path.join(HERE, f"{k}.woff2.b64")).read().strip() for k in ("head", "serifi", "mono")}
    size = int(min(58, 640 / (0.78 * len(name))))

    # DEFCON board: five segments, 5 (calm) on the left to 1 (chaos) on the right
    seg_w, seg_h, gap = 72, 100, 8
    bx = W - P - 5 * seg_w - 4 * gap
    by = 76
    segs = []
    for i, n in enumerate([5, 4, 3, 2, 1]):
        x = bx + i * (seg_w + gap)
        active = n == lv
        segs.append(
            f'<rect x="{x + .5}" y="{by + .5}" width="{seg_w - 1}" height="{seg_h - 1}" '
            f'fill="{"#f2f2f2" if active else "#000"}" stroke="{"#f2f2f2" if active else "#333"}"'
            f'{" class=\"on\"" if active else ""}/>'
            f'<text x="{x + seg_w / 2}" y="{by + 64}" class="h" font-size="38" text-anchor="middle" '
            f'fill="{"#000" if active else "#3a3a3a"}">{n}</text>'
            f'<text x="{x + seg_w / 2}" y="{by + seg_h + 26}" class="m" font-size="14" text-anchor="middle" '
            f'fill="{"#f2f2f2" if active else "#4a4a4a"}">{"DEFCON" if active else ""}</text>')

    stats = (f'7 DAYS: {s["week"]}  ·  LAST PUSH: {ago(s["last"], s["now"])}  ·  '
             f'3AM PUSHES: {s["late"]}')
    stamp = s["now"].astimezone(TZ).strftime("UPDATED %H:%M BRT").upper()

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<style>
@font-face{{font-family:DHead;src:url(data:font/woff2;base64,{font["head"]}) format('woff2');}}
@font-face{{font-family:DSerifI;src:url(data:font/woff2;base64,{font["serifi"]}) format('woff2');}}
@font-face{{font-family:DMono;src:url(data:font/woff2;base64,{font["mono"]}) format('woff2');}}
.h{{font-family:DHead,sans-serif}} .m{{font-family:DMono,monospace;letter-spacing:3px}} .s{{font-family:DSerifI,serif}}
.on{{animation:pulse 1.6s ease-in-out infinite}} @keyframes pulse{{50%{{opacity:.55}}}}
.dot{{animation:blink 1s steps(1) infinite}} @keyframes blink{{50%{{opacity:0}}}}
</style>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" fill="#000" stroke="#262626"/>
<circle class="dot" cx="{P + 5}" cy="55" r="6" fill="#f2f2f2"/>
<text x="{P + 24}" y="61" class="m" font-size="17" fill="#8f8f8f">THREAT LEVEL  ·  DELTACODEC</text>
<text x="{P - 2}" y="{148 - (58 - size) * 0.4:.0f}" class="h" font-size="{size}" fill="#f2f2f2" letter-spacing="-1">{esc(name)}</text>
<text x="{P}" y="200" class="s" font-size="28" fill="#9a9a9a">{esc(flavor)}</text>
{"".join(segs)}
<line x1="{P}" y1="236" x2="{W - P}" y2="236" stroke="#262626"/>
<text x="{P}" y="276" class="m" font-size="16" fill="#bdbdbd">{stats}</text>
<text x="{W - P}" y="276" class="m" font-size="16" fill="#5c5c5c" text-anchor="end">{stamp}</text>
</svg>'''
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    open(out, "w").write(svg)


if __name__ == "__main__":
    if sys.argv[1] == "--demo":
        lv = int(sys.argv[2])
        now = dt.datetime.now(dt.timezone.utc)
        demo = {5: (0, 0, 9 * 1440), 4: (2, 0, 300), 3: (6, 0, 140), 2: (14, 0, 25), 1: (8, 2, 40)}[lv]
        render({"week": demo[0], "late": demo[1], "last": now - dt.timedelta(minutes=demo[2]), "now": now},
               sys.argv[3], lv)
    else:
        render(collect(sys.argv[1]), sys.argv[2])
