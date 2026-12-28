"""Generate self-hosted, animated, individually clickable dark-theme GitHub stats SVGs.

GitHub strips links inside ``<img>``-embedded SVGs, so the top KPI strip is split
into four independent SVG tiles wrapped in real ``<a>`` tags in README.md:
- assets/stat-contribs.svg   -> profile contribution graph
- assets/stat-repos.svg      -> ?tab=repositories
- assets/stat-stars.svg      -> ?tab=stars
- assets/stat-followers.svg  -> ?tab=followers
Plus:
- assets/stats-lower.svg     -> Top languages bar + 16-week activity sparkline

Uses Python standard library only (zero pip installs needed in GitHub Actions).
"""

from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

USERNAME = os.environ.get("GH_USERNAME", "AbhishekPatel9305")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets"
IST = timezone(timedelta(hours=5, minutes=30))

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    allPublicRepos: repositories(privacy: PUBLIC, ownerAffiliations: OWNER) {
      totalCount
    }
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
    original_repos = int(user["repositories"]["totalCount"])
    total_repos = int(user["allPublicRepos"]["totalCount"])
    fork_repos = max(0, total_repos - original_repos)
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
        "original_repos": original_repos,
        "fork_repos": fork_repos,
        "total_stars": total_stars,
        "followers": followers,
        "total_contribs": total_contribs,
        "weekly_totals": weekly_totals,
        "top_langs": top_langs,
        "updated_ist": datetime.now(IST).strftime("%d %b %Y · %H:%M IST"),
    }


def render_kpi_tile(*, value: str, label: str, accent: str, hint: str, delay: float) -> str:
    v = escape(value)
    lbl = escape(label)
    h = escape(hint)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="212" height="82" viewBox="0 0 212 82" role="img" aria-label="{v} {lbl}">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#090F1D"/>
      <stop offset="100%" stop-color="#0F172A"/>
    </linearGradient>
  </defs>
  <rect x="0.75" y="0.75" width="210.5" height="80.5" rx="11" fill="url(#bg)" stroke="#1E293B" stroke-width="1.5"/>
  <rect x="16" y="0.75" width="54" height="2.6" rx="1.3" fill="{accent}">
    <animate attributeName="opacity" values="0.5;1;0.5" dur="2.6s" begin="{delay}s" repeatCount="indefinite"/>
  </rect>
  <text x="16" y="37" fill="{accent}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Arial, sans-serif" font-size="25" font-weight="800">{v}</text>
  <text x="16" y="55" fill="#94A3B8" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10" font-weight="600" letter-spacing="0.4">{lbl}</text>
  <text x="16" y="70" fill="#475569" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="9.2">{h} ↗</text>
</svg>
"""


def render_lower_svg(stats: dict) -> str:
    weeks = stats["weekly_totals"] or [0]
    max_w = max(max(weeks), 1)
    bar_area_x = 466
    bar_base_y = 84
    max_bar_h = 48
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

    lang_bar_x = 24
    lang_bar_w = 400
    lang_bar_y = 38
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

        row = i // 3
        col = i % 3
        lx = 24 + col * 136
        ly = 68 + row * 19
        lang_legend.append(
            f'<circle cx="{lx + 4}" cy="{ly - 4}" r="3.5" fill="{color}"/>'
            f'<text x="{lx + 13}" y="{ly}" fill="#CBD5E1" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Inter, Arial, sans-serif" font-size="11" font-weight="600">{name}</text>'
            f'<text x="{lx + 124}" y="{ly}" text-anchor="end" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10">{lang["pct"]:.1f}%</text>'
        )

    updated_label = escape(stats["updated_ist"])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="114" viewBox="0 0 900 114" role="img" aria-label="Top programming languages and 16-week activity">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#05080F"/>
      <stop offset="50%" stop-color="#0B1222"/>
      <stop offset="100%" stop-color="#05080F"/>
    </linearGradient>
    <linearGradient id="sheen" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>
      <stop offset="50%" stop-color="#3B82F6" stop-opacity="0.10"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="clip">
      <rect width="900" height="114" rx="12"/>
    </clipPath>
    <clipPath id="langClip">
      <rect x="{lang_bar_x}" y="{lang_bar_y}" width="{lang_bar_w}" height="8" rx="4"/>
    </clipPath>
  </defs>

  <g clip-path="url(#clip)">
    <rect x="0.75" y="0.75" width="898.5" height="112.5" rx="11.25" fill="url(#bg)" stroke="#1E293B" stroke-width="1.5"/>
    <rect x="-260" y="0" width="240" height="114" fill="url(#sheen)">
      <animate attributeName="x" values="-260;940" dur="6.5s" repeatCount="indefinite"/>
    </rect>

    <!-- Header label -->
    <circle cx="28" cy="21" r="3.2" fill="#4ADE80">
      <animate attributeName="opacity" values="1;0.3;1" dur="1.8s" repeatCount="indefinite"/>
    </circle>
    <text x="38" y="25" fill="#94A3B8" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10" font-weight="600" letter-spacing="0.6">TOP LANGUAGES &amp; 16-WEEK ACTIVITY</text>
    <text x="876" y="25" text-anchor="end" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="9.6">live · synced {updated_label}</text>

    <!-- Top Languages bar & legend -->
    <rect x="{lang_bar_x}" y="{lang_bar_y}" width="{lang_bar_w}" height="8" rx="4" fill="#1E293B"/>
    <g clip-path="url(#langClip)">
      {''.join(lang_segs)}
    </g>
    {''.join(lang_legend)}

    <!-- Divider + 16-Week Sparkline -->
    <line x1="444" y1="34" x2="444" y2="96" stroke="#1E293B" stroke-width="1"/>
    <text x="876" y="100" text-anchor="end" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="9.2">LAST 16 WEEKS</text>
    {''.join(week_bars_svg)}
  </g>
</svg>
"""


def main() -> None:
    stats = fetch_stats()
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    forks = stats["fork_repos"]
    if forks == 1:
        repos_hint = f"{stats['original_repos']} own · 1 fork"
    elif forks > 1:
        repos_hint = f"{stats['original_repos']} own · {forks} forks"
    else:
        repos_hint = "Browse repos"

    tiles = {
        "stat-contribs.svg": render_kpi_tile(
            value=f"{stats['total_contribs']:,}",
            label="CONTRIBUTIONS (1Y)",
            accent="#F8FAFC",
            hint="View activity",
            delay=0.0,
        ),
        "stat-repos.svg": render_kpi_tile(
            value=str(stats["total_repos"]),
            label="PUBLIC REPOS",
            accent="#2DD4BF",
            hint=repos_hint,
            delay=0.5,
        ),
        "stat-stars.svg": render_kpi_tile(
            value=str(stats["total_stars"]),
            label="TOTAL STARS",
            accent="#FACC15",
            hint="View starred",
            delay=1.0,
        ),
        "stat-followers.svg": render_kpi_tile(
            value=str(stats["followers"]),
            label="FOLLOWER" if stats["followers"] == 1 else "FOLLOWERS",
            accent="#60A5FA",
            hint="See followers",
            delay=1.5,
        ),
        "stats-lower.svg": render_lower_svg(stats),
    }

    for fname, content in tiles.items():
        (ASSETS_DIR / fname).write_text(content, encoding="utf-8")
        print(f"Wrote assets/{fname} ({len(content)} bytes)")


if __name__ == "__main__":
    main()
