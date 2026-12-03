"""Render the profile README card (light + dark SVG) from the GitHub GraphQL API.

Stdlib only. Usage:
  GITHUB_TOKEN=... python scripts/render.py <user> <out_dir>
  python scripts/render.py <user> <out_dir> user.json   # local preview from pre-fetched `data.user`
"""

import datetime as dt
import json
import math
import os
import sys
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
STACK = ["Go", "PostgreSQL", "Google Cloud", "Docker", "Terraform", "GitHub Actions"]
FOCUS_LANG = "Go"
EXCLUDED_LANGS = {"HTML", "CSS", "SCSS", "Jupyter Notebook"}  # markup, not code
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
EASE = ".22 1 .36 1"

# Transparent card: neutrals follow GitHub's own palette so it sits on the profile page itself.
THEMES = {
    "dark": dict(fg="#f0f6fc", fg2="#b7bdc8", muted="#7d8590", accent="#00ADD8"),
    "light": dict(fg="#1f2328", fg2="#424a53", muted="#6e7781", accent="#0E7490"),
}
W, H = 1000, 464
LEFT, RIGHT = 8, 992
CHART = (8, 264, 600, 160)  # x, y, w, h
LANG_X, LANG_W = 696, 296

QUERY = """query($l:String!){user(login:$l){
  repositories(ownerAffiliations:OWNER,isFork:false,first:100){nodes{
    languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}
  contributionsCollection{contributionCalendar{totalContributions
    weeks{contributionDays{date contributionCount}}}}}}"""


def fetch(user: str, token: str) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"l": user}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-render"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.load(res)
    if "errors" in body or not body.get("data", {}).get("user"):
        raise RuntimeError(f"GraphQL error: {body.get('errors')}")
    return body["data"]["user"]


def streaks(counts: list[int]) -> tuple[int, int]:
    """(current, longest) from daily counts, oldest first. Today=0 doesn't break the current streak."""
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    tail = counts[:-1] if counts and counts[-1] == 0 else counts
    current = 0
    for c in reversed(tail):
        if not c:
            break
        current += 1
    return current, longest


def weekly(cal: dict, today: str) -> list[tuple[str, int]]:
    """(week start date, contributions) per calendar week, ignoring future days."""
    weeks = []
    for w in cal["weeks"]:
        days = [d for d in w["contributionDays"] if d["date"] <= today]
        if days:
            weeks.append((days[0]["date"], sum(d["contributionCount"] for d in days)))
    return weeks


def languages(user: dict, top: int = 5) -> list[tuple[str, float]]:
    sizes: dict[str, int] = {}
    for repo in user["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            if name not in EXCLUDED_LANGS:
                sizes[name] = sizes.get(name, 0) + e["size"]
    ranked = sorted(sizes.items(), key=lambda kv: -kv[1])
    total = sum(sizes.values()) or 1
    head = [(n, s / total) for n, s in ranked[:top]]
    rest = 1 - sum(p for _, p in head)
    return head + ([("Other", rest)] if rest > 0.005 else [])


def nice_max(v: float) -> int:
    """Round up to the next half order of magnitude (410 -> 450) so the peak fills the chart."""
    if v <= 0:
        return 1
    step = max(10 ** math.floor(math.log10(v)) // 2, 1)
    return math.ceil(v / step) * step


def smooth_path(pts: list[tuple[float, float]]) -> str:
    """Monotone cubic (Fritsch-Carlson) through evenly spaced points: smooth, never overshoots."""
    n = len(pts)
    if n < 2:
        return f"M{pts[0][0]:.1f} {pts[0][1]:.1f}" if pts else ""
    h = pts[1][0] - pts[0][0]
    d = [(pts[i + 1][1] - pts[i][1]) / h for i in range(n - 1)]
    m = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0.0
            continue
        a, b = m[i] / d[i], m[i + 1] / d[i]
        if a * a + b * b > 9:
            tau = 3 / math.hypot(a, b)
            m[i], m[i + 1] = tau * a * d[i], tau * b * d[i]
    segs = [f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for i in range(n - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        segs.append(f"C{x0 + h / 3:.1f} {y0 + m[i] * h / 3:.1f} {x1 - h / 3:.1f} {y1 - m[i + 1] * h / 3:.1f} {x1:.1f} {y1:.1f}")
    return "".join(segs)


def text(x, y, s, size, fill, family=SANS, anchor="start", extra="") -> str:
    return f'<text x="{x:g}" y="{y:g}" font-family="{family}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" {extra}>{s}</text>'


def header(t: dict, stamp: str) -> str:
    sep = f'<tspan fill="{t["muted"]}">  ·  </tspan>'
    stack = sep.join(escape(s) for s in STACK)
    return "\n".join([
        text(LEFT, 64, "aranunara", 56, t["fg"], extra='font-weight="500" letter-spacing="-1.68"'),
        text(LEFT, 104, stack, 14, t["fg2"], MONO),
        text(RIGHT, 104, f"updated {stamp}", 13, t["muted"], MONO, "end"),
        f'<path d="M{LEFT} 136H{RIGHT}" stroke="{t["fg"]}" stroke-opacity=".1"/>',
    ])


def figures(t: dict, total: int, longest: int, current: int) -> str:
    days = lambda n: f'<tspan font-size="14" fill="{t["muted"]}"> {"day" if n == 1 else "days"}</tspan>'
    items = [(8, "Contributions in the last year", f"{total:,}", ""),
             (272, "Longest streak", str(longest), days(longest)),
             (440, "Current streak", str(current), days(current))]
    return "\n".join(
        text(x, 176, label, 14, t["fg2"]) + "\n" + text(x, 216, value + unit, 32, t["fg"], extra='font-weight="500"')
        for x, label, value, unit in items)


def chart(t: dict, weeks: list[tuple[str, int]]) -> str:
    x0, y0, w, h = CHART
    vmax = nice_max(max(v for _, v in weeks))
    step = w / max(len(weeks) - 1, 1)
    pts = [(x0 + i * step, y0 + h - v / vmax * h) for i, (_, v) in enumerate(weeks)]
    line = smooth_path(pts)
    out = []
    for frac in (0, .5, 1):
        y = y0 + h - frac * h
        out.append(f'<path d="M{x0} {y:g}H{x0 + w}" stroke="{t["fg"]}" stroke-opacity="{.16 if frac == 0 else .08}"/>')
        out.append(text(x0 + w + 8, y + 4, f"{round(vmax * frac):,}", 12, t["muted"], MONO))
    for i in range(1, len(weeks)):
        month = int(weeks[i][0][5:7])
        if month != int(weeks[i - 1][0][5:7]):
            out.append(text(pts[i][0], y0 + h + 24, MONTHS[month - 1], 12, t["muted"], MONO))
    reveal = f'calcMode="spline" keyTimes="0;.5;1" keySplines="{EASE};{EASE}" dur=".9s"'
    out += [
        f'<path d="{line}L{pts[-1][0]:.1f} {y0 + h}L{x0} {y0 + h}Z" fill="{t["accent"]}" fill-opacity=".08">'
        f'<animate attributeName="fill-opacity" values="0;0;.08" {reveal}/></path>',
        f'<path d="{line}" fill="none" stroke="{t["accent"]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" pathLength="1" stroke-dasharray="1">'
        f'<animate attributeName="stroke-dashoffset" from="1" to="0" dur=".9s" calcMode="spline" keyTimes="0;1" keySplines="{EASE}"/></path>',
        f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="4" fill="{t["accent"]}"><animate attributeName="opacity" values="0;0;1" {reveal}/></circle>',
    ]
    return "\n".join(out)


def lang_list(t: dict, langs: list[tuple[str, float]]) -> str:
    out = [text(LANG_X, 176, "Languages", 14, t["fg2"])]
    for i, (name, pct) in enumerate(langs):
        y = 216 + i * 40
        fill = t["accent"] if name == FOCUS_LANG else t["muted"]
        out += [
            text(LANG_X, y, escape(name), 14, t["fg"]),
            text(RIGHT, y, f"{pct * 100:.1f}%", 13, t["muted"], MONO, "end"),
            f'<rect x="{LANG_X}" y="{y + 10}" width="{LANG_W}" height="4" rx="2" fill="{t["fg"]}" fill-opacity=".08"/>',
            f'<rect x="{LANG_X}" y="{y + 10}" width="{max(LANG_W * pct, 4):.1f}" height="4" rx="2" fill="{fill}"/>',
        ]
    return "\n".join(out)


def card(t: dict, stamp: str, total: int, streak: tuple[int, int], weeks: list, langs: list) -> str:
    current, longest = streak
    body = "\n".join([header(t, stamp), figures(t, total, longest, current), chart(t, weeks), lang_list(t, langs)])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
            f'style="font-variant-numeric:tabular-nums">\n{body}\n</svg>\n')


def main() -> None:
    login, out = sys.argv[1], Path(sys.argv[2])
    if len(sys.argv) > 3:
        user = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN not set")
        user = fetch(login, token)
    cal = user["contributionsCollection"]["contributionCalendar"]
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    days = [d["contributionCount"] for w in cal["weeks"] for d in w["contributionDays"] if d["date"] <= today]
    args = (today, cal["totalContributions"], streaks(days), weekly(cal, today), languages(user))
    out.mkdir(parents=True, exist_ok=True)
    for name, t in THEMES.items():
        suffix = "-dark" if name == "dark" else ""
        (out / f"profile{suffix}.svg").write_text(card(t, *args), encoding="utf-8")


if __name__ == "__main__":
    main()
