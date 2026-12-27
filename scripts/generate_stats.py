"""Generate a self-hosted, animated dark-theme GitHub stats SVG via GitHub GraphQL API.

Uses Python standard library only (zero pip installs needed in GitHub Actions).
Reads GITHUB_TOKEN from the environment (automatically provided by Actions) and
writes ``assets/stats.svg`` using real, live account statistics.
"""

from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path

USERNAME = os.environ.get("GH_USERNAME", "AbhishekPatel9305")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT_PATH = Path(__file__).resolve().parents[1] / "assets" / "stats.svg"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(first: 100, privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
          }
        }
      }
    }
  }
}
"""

DEFAULT_LANG_COLORS = {
    "Python": "#3B82F6",
    "JavaScript": "#FACC15",
    "TypeScript": "#3178C6",
    "HTML": "#F97316",
    "CSS": "#818CF8",
    "PHP": "#A78BFA",
    "Jupyter Notebook": "#F59E0B",
    "Shell": "#4ADE80",
}


def fetch_stats() -> dict:
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN environment variable is required.")

    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-stats-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if "errors" in data:
        raise RuntimeError(f"GraphQL errors: {data['errors']}")

    user = data["data"]["user"]
    repos = user["repositories"]["nodes"]
    total_repos = int(user["repositories"]["totalCount"])
    total_stars = sum(int(r.get("stargazerCount", 0)) for r in repos)
    followers = int(user["followers"]["totalCount"])

    calendar = user["contributionsCollection"]["contributionCalendar"]
    total_contribs = int(calendar["totalContributions"])
    weekly_totals = [
        sum(int(d["contributionCount"]) for d in w["contributionDays"])
        for w in calendar["weeks"][-16:]
    ]

    lang_bytes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    for repo in repos:
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            color = edge["node"].get("color") or DEFAULT_LANG_COLORS.get(name, "#94A3B8")
            # Ignore Jupyter Notebook auto-generated blobs if Python exists alongside
            lang_bytes[name] = lang_bytes.get(name, 0) + int(edge["size"])
            lang_colors[name] = color

    sorted_langs = sorted(lang_bytes.items(), key=lambda kv: kv[1], reverse=True)[:5]
    top_total = sum(sz for _, sz in sorted_langs) or 1
    top_langs = [
        {
            "name": name,
            "pct": (sz / top_total) * 100.0,
            "color": lang_colors.get(name, "#60A5FA"),
        }
        for name, sz in sorted_langs
    ]

    return {
        "total_repos": total_repos,
        "total_stars": total_stars,
        "followers": followers,
        "total_contribs": total_contribs,
        "weekly_totals": weekly_totals,
        "top_langs": top_langs,
        "updated_utc": datetime.now(timezone.utc).strftime("%d %b %Y"),
    }


def render_svg(stats: dict) -> str:
    # Build 16-week mini contribution sparkline bars (left-bottom area)
    weeks = stats["weekly_totals"] or [0]
    max_w = max(max(weeks), 1)
    bar_area_x = 466
    bar_base_y = 160
    max_bar_h = 54
    bar_w = 18
    bar_gap = 7

    week_bars_svg = []
    for i, val in enumerate(weeks):
        h = max(4, round((val / max_w) * max_bar_h)) if val > 0 else 4
        x = bar_area_x + i * (bar_w + bar_gap)
        y = bar_base_y - h
        opacity = 0.25 if val == 0 else min(1.0, 0.48 + (val / max_w) * 0.52)
        fill = "#1E293B" if val == 0 else ("#2DD4BF" if val >= max_w * 0.65 else "#3B82F6")
        delay = round(i * 0.04, 2)
        week_bars_svg.append(
            f'<rect x="{x}" y="{bar_base_y}" width="{bar_w}" height="0" rx="3.5" fill="{fill}" fill-opacity="{opacity:.2f}">'
            f'<animate attributeName="y" to="{y}" begin="{delay}s" dur="0.55s" fill="freeze" calcMode="spline" keySplines="0.16 1 0.3 1"/>'
            f'<animate attributeName="height" to="{h}" begin="{delay}s" dur="0.55s" fill="freeze" calcMode="spline" keySplines="0.16 1 0.3 1"/>'
            f"</rect>"
        )

    # Build proportional top-languages bar + compact legend (left-bottom area)
    lang_bar_x = 26
    lang_bar_w = 398
    lang_bar_y = 119
    lang_segs = []
    lang_legend = []
    cur_x = lang_bar_x
    for i, lang in enumerate(stats["top_langs"]):
        seg_w = max(8.0, (lang["pct"] / 100.0) * lang_bar_w)
        if i == len(stats["top_langs"]) - 1:
            seg_w = max(4.0, (lang_bar_x + lang_bar_w) - cur_x)
        color = escape(lang["color"])
        name = escape(lang["name"])
        lang_segs.append(
            f'<rect x="{cur_x:.1f}" y="{lang_bar_y}" width="{seg_w:.1f}" height="8" fill="{color}"/>'
        )
        cur_x += seg_w

        # Two rows max so labels never collide
        row = i // 3
        col = i % 3
        lx = 26 + col * 136
        ly = 148 + row * 19
        lang_legend.append(
            f'<circle cx="{lx + 4}" cy="{ly - 4}" r="3.5" fill="{color}"/>'
            f'<text x="{lx + 13}" y="{ly}" fill="#CBD5E1" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Inter, Arial, sans-serif" font-size="11" font-weight="600">{name}</text>'
            f'<text x="{lx + 124}" y="{ly}" text-anchor="end" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.2">{lang["pct"]:.1f}%</text>'
        )

    updated_label = escape(stats["updated_utc"])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="190" viewBox="0 0 900 190" role="img" aria-label="Live GitHub activity statistics">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#05080F"/>
      <stop offset="55%" stop-color="#0B1222"/>
      <stop offset="100%" stop-color="#0F172A"/>
    </linearGradient>
    <linearGradient id="sheen" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>
      <stop offset="50%" stop-color="#3B82F6" stop-opacity="0.11"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="clip">
      <rect width="900" height="190" rx="14"/>
    </clipPath>
    <clipPath id="langClip">
      <rect x="{lang_bar_x}" y="{lang_bar_y}" width="{lang_bar_w}" height="8" rx="4"/>
    </clipPath>
  </defs>

  <g clip-path="url(#clip)">
    <rect x="0.75" y="0.75" width="898.5" height="188.5" rx="13.25" fill="url(#bg)" stroke="#1E293B" stroke-width="1.5"/>

    <!-- Continuous soft sheen sweep -->
    <rect x="-260" y="0" width="240" height="190" fill="url(#sheen)">
      <animate attributeName="x" values="-260;940" dur="6.5s" repeatCount="indefinite"/>
    </rect>

    <!-- Header bar -->
    <circle cx="30" cy="24" r="3.4" fill="#4ADE80">
      <animate attributeName="opacity" values="1;0.3;1" dur="1.8s" repeatCount="indefinite"/>
    </circle>
    <text x="41" y="28" fill="#94A3B8" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="0.7">LIVE GITHUB ACTIVITY  ·  AUTO-SYNCED DAILY</text>
    <text x="874" y="28" text-anchor="end" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10">updated {updated_label}</text>

    <line x1="26" y1="40" x2="874" y2="40" stroke="#1E293B" stroke-width="1"/>

    <!-- 4 KPI Columns -->
    <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Arial, sans-serif">
      <text x="26" y="72" fill="#F8FAFC" font-size="24" font-weight="800">{stats['total_contribs']:,}</text>
      <text x="26" y="89" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10">CONTRIBUTIONS (1Y)</text>

      <line x1="226" y1="51" x2="226" y2="91" stroke="#1E293B" stroke-width="1"/>

      <text x="250" y="72" fill="#2DD4BF" font-size="24" font-weight="800">{stats['total_repos']}</text>
      <text x="250" y="89" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10">PUBLIC REPOS</text>

      <line x1="440" y1="51" x2="440" y2="91" stroke="#1E293B" stroke-width="1"/>

      <text x="466" y="72" fill="#FACC15" font-size="24" font-weight="800">{stats['total_stars']}</text>
      <text x="466" y="89" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10">TOTAL STARS</text>

      <line x1="656" y1="51" x2="656" y2="91" stroke="#1E293B" stroke-width="1"/>

      <text x="682" y="72" fill="#60A5FA" font-size="24" font-weight="800">{stats['followers']}</text>
      <text x="682" y="89" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10">{'FOLLOWER' if stats['followers'] == 1 else 'FOLLOWERS'}</text>
    </g>

    <line x1="26" y1="101" x2="874" y2="101" stroke="#1E293B" stroke-width="1"/>

    <!-- Top Languages Section -->
    <rect x="{lang_bar_x}" y="{lang_bar_y}" width="{lang_bar_w}" height="8" rx="4" fill="#1E293B"/>
    <g clip-path="url(#langClip)">
      {''.join(lang_segs)}
    </g>
    {''.join(lang_legend)}

    <!-- 16-Week Activity Sparkline -->
    <line x1="444" y1="112" x2="444" y2="172" stroke="#1E293B" stroke-width="1"/>
    <text x="874" y="176" text-anchor="end" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5">LAST 16 WEEKS</text>
    {''.join(week_bars_svg)}
  </g>
</svg>
"""


def main() -> None:
    stats = fetch_stats()
    svg = render_svg(stats)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(svg, encoding="utf-8")
    print(f"Generated {OUT_PATH} ({len(svg)} bytes)")
    print(
        f"Stats -> contribs={stats['total_contribs']}, repos={stats['total_repos']}, "
        f"stars={stats['total_stars']}, followers={stats['followers']}"
    )


if __name__ == "__main__":
    main()
