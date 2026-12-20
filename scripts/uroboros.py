#!/usr/bin/env python3
"""Builds the FIELD ACTIVITY // PROJECT UROBOROS panel and the SERVICE RECORD panel.

Usage:
  GITHUB_TOKEN=... python3 scripts/uroboros.py --user Samra761 --out dist
  python3 scripts/uroboros.py --mock --out dist        # offline preview with sample data
"""
import argparse, base64, datetime as dt, json, os, random, urllib.request
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = "font-family=\"'Segoe UI','Helvetica Neue',Arial,sans-serif\""
MONO = "font-family=\"'JetBrains Mono','SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace\""
AMBER, AMBER_D, CRIMSON, CRIMSON_D = "#F59E0B", "#D97706", "#DC2626", "#B91C1C"
EMPTY = "#161B22"
LEVEL = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
SHADES = [EMPTY, "#3B0D0D", "#5E1414", "#8B1E1E", "#DC2626"]


# ------------------------------------------------------------------ data
def gql(token, query, variables=None):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]


def rest_count(token, path):
    req = urllib.request.Request(f"https://api.github.com{path}", headers={
        "Authorization": f"bearer {token}", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r).get("total_count")
    except Exception:
        return None


CAL = "contributionCalendar { totalContributions weeks { contributionDays { date contributionCount contributionLevel weekday } } }"


def fetch(user, token):
    d = gql(token, """query($u:String!){ user(login:$u){
        contributionsCollection { contributionYears totalCommitContributions restrictedContributionsCount %s }
        pullRequests { totalCount } issues { totalCount }
        repositoriesContributedTo(first:1, contributionTypes:[COMMIT,ISSUE,PULL_REQUEST,REPOSITORY]) { totalCount }
        repositories(first:100, ownerAffiliations:OWNER, isFork:false) { nodes { stargazerCount } } } }""" % CAL,
        {"u": user})["user"]
    weeks = d["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = {}
    commit_sum = 0
    for y in d["contributionsCollection"]["contributionYears"]:
        c = gql(token, """query($u:String!,$f:DateTime!,$t:DateTime!){ user(login:$u){
            contributionsCollection(from:$f, to:$t){ totalCommitContributions restrictedContributionsCount %s } } }""" % CAL,
            {"u": user, "f": f"{y}-01-01T00:00:00Z", "t": f"{y}-12-31T23:59:59Z"})["user"]["contributionsCollection"]
        commit_sum += c["totalCommitContributions"] + c["restrictedContributionsCount"]
        for w in c["contributionCalendar"]["weeks"]:
            for day in w["contributionDays"]:
                days[day["date"]] = day["contributionCount"]
    commits = rest_count(token, f"/search/commits?q=author:{user}") or commit_sum
    return {
        "weeks": weeks, "days": days,
        "stars": sum(n["stargazerCount"] for n in d["repositories"]["nodes"]),
        "commits": commits,
        "prs": d["pullRequests"]["totalCount"],
        "issues": d["issues"]["totalCount"],
        "contributed": d["repositoriesContributedTo"]["totalCount"],
    }


def mock():
    random.seed(7)
    today = dt.date(2026, 12, 20)
    start = today - dt.timedelta(days=364 + (today.weekday() + 1) % 7)
    weeks, days, day = [], {}, start
    while day <= today:
        week = []
        for _ in range(7):
            if day > today:
                break
            n = random.choice([0] * 9 + [1, 2, 3, 5, 9])
            days[day.isoformat()] = n
            lvl = 0 if n == 0 else (1 if n < 2 else 2 if n < 4 else 3 if n < 7 else 4)
            week.append({"date": day.isoformat(), "contributionCount": n,
                         "contributionLevel": list(LEVEL)[lvl], "weekday": (day.weekday() + 1) % 7})
            day += dt.timedelta(days=1)
        weeks.append({"contributionDays": week})
    for i in range(6):
        days[(today - dt.timedelta(days=i)).isoformat()] = 2
    return {"weeks": weeks, "days": days, "stars": 1, "commits": 173, "prs": 4, "issues": 0, "contributed": 1}


def streaks(days, today):
    dates = sorted(days)
    first = next((d for d in dates if days[d] > 0), None)
    total = sum(days.values())
    longest, run, run_start, best = 0, 0, None, (0, None, None)
    for d in dates:
        if days[d] > 0:
            run_start = d if run == 0 else run_start
            run += 1
            if run > best[0]:
                best = (run, run_start, d)
        else:
            run = 0
    # current streak counts back from today; an empty today doesn't break it yet
    cur, end = 0, today
    if days.get(today.isoformat(), 0) == 0:
        end = today - dt.timedelta(days=1)
    d = end
    while days.get(d.isoformat(), 0) > 0:
        cur += 1
        d -= dt.timedelta(days=1)
    cur_range = (d + dt.timedelta(days=1), end) if cur else (None, None)
    return total, first, (cur, *cur_range), best


def fmt(d):
    if d is None:
        return "—"
    d = d if isinstance(d, dt.date) else dt.date.fromisoformat(d)
    return f"{d:%b} {d.day} '{d:%y}"


def b64(name):
    with open(os.path.join(ROOT, name), "rb") as f:
        return base64.b64encode(f.read()).decode()


# ------------------------------------------------------------------ shared drawing
def biohazard(x, y, s=1.0, color=AMBER):
    r, o, w = 4.3 * s, 4.1 * s, 1.6 * s
    parts = [f'<circle cx="{x}" cy="{y}" r="{1.8*s}" fill="{color}"/>',
             f'<circle cx="{x}" cy="{y}" r="{7.2*s}" fill="none" stroke="{color}" stroke-width="{0.9*s}" stroke-dasharray="{3*s} {2.2*s}" opacity="0.7"/>']
    for ang in (-90, 30, 150):
        import math
        cx, cy = x + o * math.cos(math.radians(ang)), y + o * math.sin(math.radians(ang))
        parts.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r}" fill="none" stroke="{color}" stroke-width="{w}"/>')
    return "".join(parts)


def frame_defs(pid):
    return f'''
    <linearGradient id="{pid}-acc" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{CRIMSON_D}"/><stop offset="1" stop-color="{AMBER_D}"/></linearGradient>
    <linearGradient id="{pid}-bar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#161A20"/><stop offset="1" stop-color="#11141A"/></linearGradient>
    <filter id="{pid}-glow" x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation="2.2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>'''


def frame(pid, w, h, title_svg):
    L = 18
    br = "".join(f'<path d="{d}" fill="none" stroke="url(#{pid}-acc)" stroke-width="2"/>' for d in (
        f"M2 {L}V2H{L}", f"M{w-L} 2H{w-2}V{L}", f"M2 {h-L}V{h-2}H{L}", f"M{w-L} {h-2}H{w-2}V{h-L}"))
    return f'''
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="6" fill="#0D1117" stroke="#262B33"/>
  <rect x="1" y="1" width="{w-2}" height="44" rx="5" fill="url(#{pid}-bar)"/>
  <path d="M1 45.5H{w-1}" stroke="#000" stroke-opacity="0.8"/><path d="M1 46.5H{w-1}" stroke="#FFF" stroke-opacity="0.04"/>
  <path d="M8 1.5H{w-8}" stroke="#FFF" stroke-opacity="0.08"/>
  {title_svg}{br}'''


# ------------------------------------------------------------------ field activity
def field_activity(data, today):
    W, H = 744, 520
    P, CELL = 13, 10
    cols = len(data["weeks"])
    gx = (W - cols * P) // 2 + 1
    gy = 84                                   # lane above the grid sits at gy - P
    def xy(c, r):
        return gx + c * P + CELL / 2, gy + r * P + CELL / 2

    # serpentine path through every cell, then back along the top lane: a closed loop
    path, order = [], {}
    for c in range(cols):
        rows = range(7) if c % 2 == 0 else range(6, -1, -1)
        for r in rows:
            order[(c, r)] = len(path)
            path.append(xy(c, r))
    last_c, last_r = cols - 1, (6 if (cols - 1) % 2 == 0 else 0)
    for r in range(last_r - 1, -2, -1):
        path.append(xy(last_c, r))
    for c in range(last_c - 1, -1, -1):
        path.append(xy(c, -1))
    N = len(path)
    STEP = 0.07
    D = N * STEP
    d_attr = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in path) + " Z"

    cells = []
    for c, week in enumerate(data["weeks"]):
        for day in week["contributionDays"]:
            r = day["weekday"]
            x, y = gx + c * P, gy + r * P
            lvl = LEVEL.get(day["contributionLevel"], 0)
            if lvl == 0:
                cells.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{EMPTY}"/>')
            else:
                t = max(order[(c, r)] / N, 0.0005)
                cells.append(
                    f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{SHADES[lvl]}">'
                    f'<animate attributeName="fill" values="{SHADES[lvl]};{EMPTY}" keyTimes="0;{t:.4f}" '
                    f'calcMode="discrete" dur="{D:.2f}s" repeatCount="indefinite"/></rect>')

    BODY = 7
    body = []
    for k in range(BODY, 0, -1):              # tail first so the head paints on top
        size = CELL - 1 - (k * 0.45)
        op = 1 - k * 0.07
        begin = -(N - k) * STEP
        body.append(
            f'<rect x="{-size/2:.2f}" y="{-size/2:.2f}" width="{size:.2f}" height="{size:.2f}" rx="2.5" '
            f'fill="#FF2A2A" opacity="{op:.2f}" filter="url(#f-glow)">'
            f'<animateMotion dur="{D:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite" path="{d_attr}"/></rect>')
    head = (f'<g filter="url(#f-headglow)"><image x="-11" y="-11" width="22" height="22" '
            f'href="data:image/png;base64,{b64("umbrella-head.png")}" xlink:href="data:image/png;base64,{b64("umbrella-head.png")}"/>'
            f'<animateMotion dur="{D:.2f}s" begin="0s" repeatCount="indefinite" path="{d_attr}"/></g>')

    year_total = sum(d["contributionCount"] for w in data["weeks"] for d in w["contributionDays"])
    months, seen = [], set()
    for c, week in enumerate(data["weeks"]):
        if not week["contributionDays"]:
            continue
        dd = dt.date.fromisoformat(week["contributionDays"][0]["date"])
        key = (dd.year, dd.month)
        if dd.day <= 7 and key not in seen and c > 0:
            seen.add(key)
            months.append(f'<text x="{gx + c*P}" y="{gy + 7*P + 14}" {FONT} font-size="9.5" fill="#6B7280">{dd:%b}</text>')

    # wesker encounter card
    cy = 252
    px, ps = 24, 236
    cx, cw, ch = 276, 444, 236
    wesker = b64("wesker-face.jpg")
    title = f'{biohazard(30, 23, 1.15)}<text x="46" y="28" {FONT} font-size="13.5" font-weight="600" letter-spacing="1.2" fill="{AMBER}">// FIELD ACTIVITY // PROJECT UROBOROS</text>' \
            f'<text x="{W-22}" y="28" {MONO} font-size="10.5" fill="#6B7280" text-anchor="end">{today:%Y.%m.%d}</text>'
    brk = "".join(f'<path d="{d}" fill="none" stroke="{AMBER}" stroke-width="1.6"/>' for d in (
        f"M{cx+6} {cy+18}V{cy+6}H{cx+18}", f"M{cx+cw-18} {cy+6}H{cx+cw-6}V{cy+18}",
        f"M{cx+6} {cy+ch-18}V{cy+ch-6}H{cx+18}", f"M{cx+cw-18} {cy+ch-6}H{cx+cw-6}V{cy+ch-18}"))
    tx = cx + 24
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Field activity: contribution grid with a red snake led by the Umbrella emblem. Uroboros active. Tactical encounter: A. Wesker.">
  <title>FIELD ACTIVITY // PROJECT UROBOROS</title>
  <defs>{frame_defs("f")}
    <filter id="f-headglow" x="-60%" y="-60%" width="220%" height="220%">
      <feDropShadow dx="0" dy="0" stdDeviation="2.4" flood-color="#FF2A2A" flood-opacity="0.85"/>
    </filter>
    <clipPath id="f-portrait"><rect x="{px+3}" y="{cy+3}" width="{ps-6}" height="{ps-6}"/></clipPath>
  </defs>
  {frame("f", W, H, title)}
  <rect x="{gx-6}" y="{gy-P-6}" width="{cols*P+9}" height="{8*P+9+16}" rx="4" fill="#0D1117" stroke="#1F242C"/>
  {"".join(cells)}
  {"".join(months)}
  {"".join(body)}
  {head}

  <g transform="translate(24 {gy + 8*P + 30})">
    <rect width="176" height="26" rx="13" fill="#140B0B" stroke="{CRIMSON_D}" stroke-opacity="0.7"/>
    <circle cx="16" cy="13" r="4" fill="{CRIMSON}"><animate attributeName="opacity" values="1;0.25;1" dur="1.4s" repeatCount="indefinite"/></circle>
    <circle cx="16" cy="13" r="4" fill="none" stroke="{CRIMSON}"><animate attributeName="r" values="4;9" dur="1.4s" repeatCount="indefinite"/><animate attributeName="opacity" values="0.8;0" dur="1.4s" repeatCount="indefinite"/></circle>
    <text x="30" y="17.5" {FONT} font-size="11.5" font-weight="700" letter-spacing="1.6" fill="{AMBER}">UROBOROS ACTIVE</text>
    <text x="194" y="17.5" {FONT} font-size="11.5" fill="#8F98A0">{year_total} contributions in the last year</text>
  </g>

  <rect x="{px}" y="{cy}" width="{ps}" height="{ps}" fill="#0A0A0A" stroke="{AMBER_D}" stroke-width="2"/>
  <image x="{px+3}" y="{cy+3}" width="{ps-6}" height="{ps-6}" preserveAspectRatio="xMidYMid slice" clip-path="url(#f-portrait)" href="data:image/jpeg;base64,{wesker}" xlink:href="data:image/jpeg;base64,{wesker}"/>
  <rect x="{px+3.5}" y="{cy+3.5}" width="{ps-7}" height="{ps-7}" fill="none" stroke="#000" stroke-opacity="0.6"/>

  <rect x="{cx}" y="{cy}" width="{cw}" height="{ch}" rx="3" fill="#111318" stroke="{CRIMSON_D}" stroke-opacity="0.45"/>
  {brk}
  {biohazard(tx + 7, cy + 33, 0.9)}
  <text x="{tx + 20}" y="{cy + 37}" {FONT} font-size="11.5" font-weight="600" letter-spacing="1.4" fill="{AMBER}">TACTICAL ENCOUNTER // TARGET ACQUIRED</text>
  <text x="{tx}" y="{cy + 76}" {FONT} font-size="19" font-weight="700" letter-spacing="0.6" fill="{AMBER}">A. WESKER // CHAIRMAN &amp; DIRECTOR</text>
  <text x="{tx}" y="{cy + 100}" {FONT} font-size="11" font-weight="600" letter-spacing="1.3" fill="{CRIMSON}">THREAT LEVEL: MAXIMUM // HOSTILE ENGAGEMENT</text>
  <path d="M{tx} {cy + 118}H{cx + cw - 24}" stroke="#262B33"/>
  <text {FONT} font-size="15.5" font-style="italic" fill="#D4D4D8">
    <tspan x="{tx}" y="{cy + 150}">"Seven minutes. Seven minutes is all I can</tspan>
    <tspan x="{tx}" y="{cy + 172}">spare to play with you."</tspan>
  </text>
  <text x="{tx}" y="{cy + 214}" {MONO} font-size="13" font-weight="700" fill="{AMBER}">07<tspan>:<animate attributeName="opacity" values="1;0.2;1" dur="1s" repeatCount="indefinite"/></tspan>00.00 <tspan {FONT} font-size="11.5" letter-spacing="1.3" fill="{CRIMSON}">// COUNTDOWN ACTIVE</tspan></text>
</svg>
'''


# ------------------------------------------------------------------ service record
def service_record(data, today):
    W, H = 432, 520
    total, first, (cur, cs, ce), (lng, ls, le) = streaks(data["days"], today)
    title = f'<rect x="22" y="17" width="8" height="12" fill="{CRIMSON_D}"/><text x="40" y="28" {FONT} font-size="13.5" font-weight="600" letter-spacing="1.6" fill="#E6E6E6">SERVICE RECORD</text>' \
            f'<text x="{W-22}" y="28" {MONO} font-size="10.5" fill="#6B7280" text-anchor="end">R.P.D. // S761</text>'
    icons = {
        "star": "M0-7 2.1-2.3 7.2-2.2 3.3 1.1 4.6 6.1 0 3.3-4.6 6.1-3.3 1.1-7.2-2.2-2.1-2.3Z",
        "commit": "M-7 0H-3.5M3.5 0H7M0 -3.5A3.5 3.5 0 1 1 0 3.5A3.5 3.5 0 1 1 0 -3.5",
        "pr": "M-4-6V6M4 6V-1Q4-4 1-4H-1M-4-6A1.6 1.6 0 1 0-4-5.9M4 6A1.6 1.6 0 1 0 4 6.1",
        "issue": "M0-6.5A6.5 6.5 0 1 1 0 6.5A6.5 6.5 0 1 1 0-6.5M0-3V1M0 3.2V3.6",
        "repo": "M-5.5-7H5.5V5H-5.5ZM-5.5 2.5H5.5M-2 5V8L-0.5 7 1 8V5",
    }
    rows = [("star", "Total Stars Earned", data["stars"]), ("commit", "Total Commits", data["commits"]),
            ("pr", "Total PRs", data["prs"]), ("issue", "Total Issues", data["issues"]),
            ("repo", "Contributed to (last year)", data["contributed"])]
    lines = []
    for i, (ic, label, val) in enumerate(rows):
        y = 82 + i * 31
        lines.append(f'<path transform="translate(34 {y-4})" d="{icons[ic]}" fill="none" stroke="{CRIMSON}" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>'
                     f'<text x="54" y="{y}" {FONT} font-size="13" fill="#B0B0B0">{label}</text>'
                     f'<text x="{W-28}" y="{y}" {FONT} font-size="14" font-weight="700" fill="#F5F5F5" text-anchor="end">{val}</text>')
        if i < len(rows) - 1:
            lines.append(f'<path d="M28 {y+12.5}H{W-28}" stroke="#1C2129"/>')

    ring_c, r = (W / 2, 330), 44
    circ = 2 * 3.14159 * r
    def col(x, big, label, dates):
        return (f'<text x="{x}" y="342" {FONT} font-size="26" font-weight="700" fill="#F5F5F5" text-anchor="middle">{big}</text>'
                f'<text x="{x}" y="406" {FONT} font-size="12" font-weight="600" fill="{AMBER}" text-anchor="middle">{label}</text>'
                f'<text x="{x}" y="426" {FONT} font-size="10.5" fill="#8F98A0" text-anchor="middle">{dates}</text>')
    cur_dates = f"{fmt(cs)} – {fmt(ce)}" if cur else "no active streak"
    lng_dates = f"{fmt(ls)} – {fmt(le)}" if lng else "—"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Service record: {data['stars']} stars, {data['commits']} commits, {data['prs']} pull requests, {data['issues']} issues, contributed to {data['contributed']}. {total} total contributions, current streak {cur}, longest streak {lng}.">
  <title>SERVICE RECORD</title>
  <defs>{frame_defs("s")}
    <linearGradient id="s-ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{CRIMSON}"/><stop offset="1" stop-color="{AMBER}"/></linearGradient>
  </defs>
  {frame("s", W, H, title)}
  {"".join(lines)}
  <path d="M28 246.5H{W-28}" stroke="#262B33"/>

  <circle cx="{ring_c[0]}" cy="{ring_c[1]}" r="{r}" fill="none" stroke="#1C2129" stroke-width="6"/>
  <circle cx="{ring_c[0]}" cy="{ring_c[1]}" r="{r}" fill="none" stroke="url(#s-ring)" stroke-width="6" stroke-linecap="round"
          stroke-dasharray="{circ:.1f}" stroke-dashoffset="{circ:.1f}" transform="rotate(-90 {ring_c[0]} {ring_c[1]})">
    <animate attributeName="stroke-dashoffset" from="{circ:.1f}" to="{circ*0.08:.1f}" dur="1.6s" fill="freeze"/>
  </circle>
  <path d="M{ring_c[0]} {ring_c[1]-r-9}l4 7h-8z" fill="{AMBER}"/>
  {col(ring_c[0], total, "Total Contributions", f"since {fmt(first)}")}
  {col(70, cur, "Current Streak", cur_dates)}
  {col(W-70, lng, "Longest Streak", lng_dates)}
  <text x="{W/2}" y="{H-22}" {FONT} font-size="10" fill="#4B5563" text-anchor="middle">updated {fmt(today)}</text>
</svg>
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="Samra761")
    ap.add_argument("--out", default="dist")
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5))).date()
    data = mock() if a.mock else fetch(a.user, os.environ["GITHUB_TOKEN"])
    if a.mock:
        today = dt.date(2026, 12, 20)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "field-activity.svg"), "w") as f:
        f.write(field_activity(data, today))
    with open(os.path.join(a.out, "service-record.svg"), "w") as f:
        f.write(service_record(data, today))
    print("wrote", a.out)


if __name__ == "__main__":
    main()
