#!/usr/bin/env python3
"""Build assets/live-counters.svg from live GitHub data (stdlib only).

Usage:
  python scripts/generate_counters.py              # real data (needs GH_TOKEN)
  python scripts/generate_counters.py --placeholder  # dashes, no network
  python scripts/generate_counters.py --demo         # fake numbers, for previewing the design
"""
import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from html import escape

LOGIN = os.environ.get("PROFILE_USER", "zerefnochills")
OUT = os.environ.get("OUT_PATH", "assets/live-counters.svg")

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC,
                 first: 100, after: $cursor) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { stargazerCount }
    }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def gql(token, cursor=None):
    body = json.dumps({"query": QUERY, "variables": {"login": LOGIN, "cursor": cursor}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "live-counters-script"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors") or not data.get("data", {}).get("user"):
        raise RuntimeError(f"GitHub API error: {data.get('errors') or 'user not found'}")
    return data["data"]["user"]


def streaks(calendar):
    days = sorted(
        (d for w in calendar["weeks"] for d in w["contributionDays"]),
        key=lambda d: d["date"],
    )
    counts = {d["date"]: d["contributionCount"] for d in days}

    longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] > 0 else 0
        longest = max(longest, run)

    # current streak: a zero today doesn't break it yet, the day isn't over
    cur = datetime.now(timezone.utc).date()
    if counts.get(cur.isoformat(), 0) == 0:
        cur -= timedelta(days=1)
    current = 0
    while counts.get(cur.isoformat(), 0) > 0:
        current += 1
        cur -= timedelta(days=1)
    return current, longest


def fetch_values():
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("Set GH_TOKEN (or GITHUB_TOKEN) to fetch live data.")
    user = gql(token)
    repos = user["repositories"]
    stars = sum(n["stargazerCount"] for n in repos["nodes"])
    while repos["pageInfo"]["hasNextPage"]:
        user_page = gql(token, repos["pageInfo"]["endCursor"])
        repos = user_page["repositories"]
        stars += sum(n["stargazerCount"] for n in repos["nodes"])
    cc = user["contributionsCollection"]
    current, longest = streaks(cc["contributionCalendar"])
    return [
        user["followers"]["totalCount"],
        user["repositories"]["totalCount"] if not repos["pageInfo"]["hasNextPage"] else repos["totalCount"],
        stars,
        cc["totalCommitContributions"],
        current,
        longest,
    ]


# label, sub-label, emoji, accent colour
CARDS = [
    ("CREW MATES", "followers", "👥", "#e0533d"),
    ("SHIPS BUILT", "public repositories", "🚢", "#1fb6ff"),
    ("TREASURE", "stars earned", "⭐", "#f5c542"),
    ("VOYAGES", "commits, past year", "⚔️", "#2ecc71"),
    ("CURRENT STREAK", "days in a row", "🔥", "#ff9a3c"),
    ("LONGEST STREAK", "days, past year", "🏆", "#a56be0"),
]


def fmt(v):
    return f"{v:,}" if isinstance(v, int) else str(v)


def build_svg(values):
    W, CW, CH, GAP, M = 1280, 400, 120, 20, 20
    H = M // 2 + CH * 2 + GAP + 52
    parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Live GitHub counters for {escape(LOGIN)}">
<style>
  .lbl{{font:700 14px "Segoe UI",Arial,sans-serif;letter-spacing:2px}}
  .num{{font:700 42px Georgia,"Times New Roman",serif;fill:#fff}}
  .sub{{font:400 14px "Segoe UI",Arial,sans-serif;fill:#9fb0c8}}
  .emo{{font:28px "Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",sans-serif}}
  .foot{{font:400 13px "Fira Code",Consolas,monospace;fill:#7f93b2}}
  .dot{{animation:pulse 1.8s ease-in-out infinite}}
  @keyframes pulse{{0%,100%{{opacity:1}}50%{{opacity:.25}}}}
</style>
<defs>
  <linearGradient id="card" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#13284c"/><stop offset="1" stop-color="#0a172b"/>
  </linearGradient>
</defs>''']
    for i, ((label, sub, emoji, color), value) in enumerate(zip(CARDS, values)):
        x = M + (i % 3) * (CW + GAP)
        y = M // 2 + (i // 3) * (CH + GAP)
        parts.append(f'''<g transform="translate({x},{y})">
  <rect x="1" y="1" width="{CW-2}" height="{CH-2}" rx="22" fill="url(#card)" stroke="{color}" stroke-opacity=".55" stroke-width="2"/>
  <path d="M26 2.5 H{CW-26}" stroke="{color}" stroke-width="5" stroke-linecap="round"/>
  <circle cx="58" cy="{CH//2+2}" r="31" fill="{color}" fill-opacity=".14" stroke="{color}" stroke-opacity=".6" stroke-width="2"/>
  <text class="emo" x="58" y="{CH//2+13}" text-anchor="middle">{emoji}</text>
  <text class="lbl" x="108" y="36" fill="{color}">{escape(label)}</text>
  <text class="num" x="108" y="80">{escape(fmt(value))}</text>
  <text class="sub" x="108" y="104">{escape(sub)}</text>
</g>''')
    fy = H - 18
    parts.append(f'''<circle class="dot" cx="{W//2-168}" cy="{fy-4}" r="5" fill="#2ecc71"/>
<text class="foot" x="{W//2-154}" y="{fy}">live from GitHub · refreshes every 6 hours</text>
</svg>
''')
    return "\n".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--placeholder", action="store_true")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    if a.placeholder:
        values = ["—"] * 6
    elif a.demo:
        values = [128, 24, 342, 1893, 12, 47]
    else:
        values = fetch_values()
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(build_svg(values))
    print(f"wrote {OUT}: {values}")


if __name__ == "__main__":
    main()
