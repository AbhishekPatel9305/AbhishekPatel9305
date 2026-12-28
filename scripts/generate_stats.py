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


def kpi_icon(kind: str, accent: str) -> str:
    """Return a crisp, animated mini vector icon anchored inside x=156..198, y=14..46."""
    if kind == "contribs":
        return f"""<g transform="translate(156, 16)">
      <path d="M 0 18 L 8 18 L 13 6 L 20 26 L 26 11 L 31 18 L 40 18"
            fill="none" stroke="{accent}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"
            stroke-opacity="0.28"/>
      <path d="M 0 18 L 8 18 L 13 6 L 20 26 L 26 11 L 31 18 L 40 18"
            fill="none" stroke="#4ADE80" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"
            stroke-dasharray="76" stroke-dashoffset="76">
        <animate attributeName="stroke-dashoffset" values="76;0;0" keyTimes="0;0.55;1" dur="2.6s" repeatCount="indefinite"/>
        <animate attributeName="opacity" values="1;1;0.15" keyTimes="0;0.75;1" dur="2.6s" repeatCount="indefinite"/>
      </path>
      <circle r="2.6" fill="#4ADE80" filter="url(#glow)">
        <animateMotion path="M 0 18 L 8 18 L 13 6 L 20 26 L 26 11 L 31 18 L 40 18" dur="2.6s" repeatCount="indefinite"/>
      </circle>
    </g>"""

    if kind == "repos":
        return f"""<g transform="translate(158, 16)">
      <line x1="8" y1="7" x2="8" y2="25" stroke="{accent}" stroke-width="1.4" stroke-opacity="0.65"/>
      <path d="M 8 25 C 16 25, 22 14, 30 14" fill="none" stroke="{accent}" stroke-width="1.4" stroke-opacity="0.65"/>
      <circle r="2.2" fill="#FFFFFF" filter="url(#glow)">
        <animateMotion path="M 8 7 L 8 25 C 16 25, 22 14, 30 14" dur="2.8s" repeatCount="indefinite"/>
      </circle>
      <circle cx="8" cy="7" r="3.2" fill="#090F1D" stroke="{accent}" stroke-width="1.7"/>
      <circle cx="8" cy="25" r="3.2" fill="#090F1D" stroke="{accent}" stroke-width="1.7"/>
      <circle cx="30" cy="14" r="3.4" fill="{accent}" filter="url(#glow)">
        <animate attributeName="r" values="3.0;4.1;3.0" dur="2.2s" repeatCount="indefinite"/>
      </circle>
    </g>"""

    if kind == "stars":
        return f"""<g transform="translate(178, 30)">
      <g>
        <animateTransform attributeName="transform" type="scale" values="0.9;1.12;0.9" dur="2.8s" repeatCount="indefinite"/>
        <path d="M 0 -13 L 3.4 -4.2 L 12.8 -3.5 L 5.6 2.6 L 7.9 11.8 L 0 6.8 L -7.9 11.8 L -5.6 2.6 L -12.8 -3.5 L -3.4 -4.2 Z"
              fill="{accent}" fill-opacity="0.18" stroke="{accent}" stroke-width="1.5" stroke-linejoin="round"/>
      </g>
      <circle cx="-13" cy="-9" r="1.5" fill="#FFFFFF">
        <animate attributeName="opacity" values="0;1;0" dur="1.9s" begin="0.2s" repeatCount="indefinite"/>
      </circle>
      <circle cx="14" cy="-6" r="1.3" fill="{accent}">
        <animate attributeName="opacity" values="0;1;0" dur="2.1s" begin="1.0s" repeatCount="indefinite"/>
      </circle>
      <circle cx="11" cy="10" r="1.4" fill="#FFFFFF">
        <animate attributeName="opacity" values="0;1;0" dur="2.4s" begin="0.6s" repeatCount="indefinite"/>
      </circle>
    </g>"""

    # followers: radar sonar rings
    return f"""<g transform="translate(178, 30)">
      <circle r="4" fill="none" stroke="{accent}" stroke-width="1.3">
        <animate attributeName="r" values="4;16" dur="2.4s" repeatCount="indefinite"/>
        <animate attributeName="stroke-opacity" values="0.85;0" dur="2.4s" repeatCount="indefinite"/>
      </circle>
      <circle r="4" fill="none" stroke="{accent}" stroke-width="1.2">
        <animate attributeName="r" values="4;16" dur="2.4s" begin="1.2s" repeatCount="indefinite"/>
        <animate attributeName="stroke-opacity" values="0.75;0" dur="2.4s" begin="1.2s" repeatCount="indefinite"/>
      </circle>
      <circle r="4.2" fill="{accent}" filter="url(#glow)">
        <animate attributeName="opacity" values="1;0.65;1" dur="1.8s" repeatCount="indefinite"/>
      </circle>
    </g>"""


def render_kpi_tile(*, value: str, label: str, accent: str, hint: str, delay: float, kind: str) -> str:
    v = escape(value)
    lbl = escape(label)
    h = escape(hint)
    sheen_begin = round(delay * 0.9, 2)
    enter_begin = round(delay * 0.25, 2)
    icon_svg = kpi_icon(kind, accent)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="212" height="82" viewBox="0 0 212 82" role="img" aria-label="{v} {lbl}">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070C18"/>
      <stop offset="100%" stop-color="#0F172A"/>
    </linearGradient>
    <linearGradient id="sheen" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{accent}" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="orb" cx="85%" cy="35%" r="55%">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.20">
        <animate attributeName="stop-opacity" values="0.10;0.28;0.10" dur="3.6s" begin="{delay}s" repeatCount="indefinite"/>
      </stop>
      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="cardClip">
      <rect x="0.75" y="0.75" width="210.5" height="80.5" rx="11"/>
    </clipPath>
    <filter id="glow" x="-100%" y="-100%" width="300%" height="300%">
      <feGaussianBlur stdDeviation="2.0" result="b"/>
      <feMerge>
        <feMergeNode in="b"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>

  <g clip-path="url(#cardClip)" opacity="0">
    <animate attributeName="opacity" from="0" to="1" begin="{enter_begin}s" dur="0.45s" fill="freeze"/>
    <animateTransform attributeName="transform" type="translate" from="0 10" to="0 0" begin="{enter_begin}s" dur="0.5s" calcMode="spline" keySplines="0.16 1 0.3 1" fill="freeze"/>

    <!-- Base + ambient glow orb -->
    <rect x="0.75" y="0.75" width="210.5" height="80.5" rx="11" fill="url(#bg)" stroke="#1E293B" stroke-width="1.5"/>
    <rect x="0.75" y="0.75" width="210.5" height="80.5" rx="11" fill="url(#orb)"/>

    <!-- Sequential holo sheen wave -->
    <rect x="-120" y="0" width="92" height="82" fill="url(#sheen)" transform="skewX(-18)">
      <animate attributeName="x" values="-120;280;280" keyTimes="0;0.42;1" dur="5.2s" begin="{sheen_begin}s" repeatCount="indefinite"/>
    </rect>

    <!-- HUD Corner Brackets -->
    <path d="M 196 9 L 203 9 L 203 16" fill="none" stroke="{accent}" stroke-width="1.1" stroke-opacity="0.45"/>
    <path d="M 9 66 L 9 73 L 16 73" fill="none" stroke="{accent}" stroke-width="1.1" stroke-opacity="0.45"/>

    <!-- Pulsing top energy bar -->
    <rect x="16" y="0.75" width="54" height="2.8" rx="1.4" fill="{accent}">
      <animate attributeName="opacity" values="0.45;1;0.45" dur="2.6s" begin="{delay}s" repeatCount="indefinite"/>
      <animate attributeName="width" values="42;64;42" dur="3.4s" begin="{delay}s" repeatCount="indefinite"/>
    </rect>

    <!-- Bottom laser scanline -->
    <rect x="-70" y="79.4" width="70" height="1.8" rx="0.9" fill="{accent}" opacity="0.8">
      <animate attributeName="x" values="-70;220;220" keyTimes="0;0.5;1" dur="4.2s" begin="{sheen_begin}s" repeatCount="indefinite"/>
    </rect>

    <!-- Animated accent icon -->
    {icon_svg}

    <!-- KPI Value, Label & Action Hint -->
    <text x="16" y="37" fill="{accent}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Arial, sans-serif" font-size="25" font-weight="800">{v}</text>
    <text x="16" y="55" fill="#94A3B8" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10" font-weight="600" letter-spacing="0.4">{lbl}</text>
    <text x="16" y="70" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="9.2">{h} ↗</text>
  </g>
</svg>
"""


def render_lower_svg(stats: dict) -> str:
    weeks = stats["weekly_totals"] or [0]
    max_w = max(max(weeks), 1)
    peak_idx = weeks.index(max(weeks))
    bar_area_x = 466
    bar_base_y = 84
    max_bar_h = 46
    bar_w = 18
    bar_gap = 7

    week_bars_svg = []
    peak_cx = bar_area_x + 9
    peak_top_y = bar_base_y - max_bar_h

    for i, val in enumerate(weeks):
        h = max(4, round((val / max_w) * max_bar_h)) if val > 0 else 4
        x = bar_area_x + i * (bar_w + bar_gap)
        y = bar_base_y - h
        opacity = 0.28 if val == 0 else min(1.0, 0.50 + (val / max_w) * 0.50)
        fill = "#1E293B" if val == 0 else ("#2DD4BF" if val >= max_w * 0.65 else "#3B82F6")
        delay = round(i * 0.045, 3)

        if i == peak_idx and val > 0:
            peak_cx = x + bar_w / 2
            peak_top_y = y

        extra = ""
        if i == len(weeks) - 1 and val > 0:
            # Gentle live breathing pulse on the current week bar
            extra = '<animate attributeName="fill-opacity" values="0.65;1;0.65" dur="2.1s" begin="1.1s" repeatCount="indefinite"/>'

        week_bars_svg.append(
            f'<rect x="{x}" y="{bar_base_y}" width="{bar_w}" height="0" rx="3.5" fill="{fill}" fill-opacity="{opacity:.2f}">'
            f'<animate attributeName="y" to="{y}" begin="{delay}s" dur="0.55s" fill="freeze" calcMode="spline" keySplines="0.16 1 0.3 1"/>'
            f'<animate attributeName="height" to="{h}" begin="{delay}s" dur="0.55s" fill="freeze" calcMode="spline" keySplines="0.16 1 0.3 1"/>'
            f"{extra}</rect>"
        )

    peak_beacon_svg = ""
    if max(weeks) > 0:
        beacon_y = max(32, peak_top_y - 6)
        peak_beacon_svg = (
            f'<g opacity="0"><animate attributeName="opacity" from="0" to="1" begin="0.9s" dur="0.4s" fill="freeze"/>'
            f'<circle cx="{peak_cx:.1f}" cy="{beacon_y}" r="2.6" fill="#2DD4BF" filter="url(#lglow)"/>'
            f'<circle cx="{peak_cx:.1f}" cy="{beacon_y}" r="2.6" fill="none" stroke="#2DD4BF" stroke-width="1">'
            f'<animate attributeName="r" values="2.6;9.5" dur="2.0s" repeatCount="indefinite"/>'
            f'<animate attributeName="stroke-opacity" values="0.85;0" dur="2.0s" repeatCount="indefinite"/>'
            f"</circle></g>"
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
        seg_delay = round(i * 0.08, 2)
        lang_segs.append(
            f'<rect x="{cur_x:.1f}" y="{lang_bar_y}" width="0" height="8" fill="{color}">'
            f'<animate attributeName="width" to="{seg_w:.1f}" begin="{seg_delay}s" dur="0.65s" fill="freeze" calcMode="spline" keySplines="0.16 1 0.3 1"/>'
            f"</rect>"
        )
        cur_x += seg_w

        row = i // 3
        col = i % 3
        lx = 24 + col * 136
        ly = 68 + row * 19
        lang_legend.append(
            f'<circle cx="{lx + 4}" cy="{ly - 4}" r="3.5" fill="{color}">'
            f'<animate attributeName="opacity" values="1;0.45;1" dur="2.8s" begin="{round(i * 0.35, 2)}s" repeatCount="indefinite"/>'
            f"</circle>"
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
      <stop offset="50%" stop-color="#3B82F6" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="barShine" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>
      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.55"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="radarSweep" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#2DD4BF" stop-opacity="0"/>
      <stop offset="85%" stop-color="#2DD4BF" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#2DD4BF" stop-opacity="0.55"/>
    </linearGradient>
    <clipPath id="clip">
      <rect width="900" height="114" rx="12"/>
    </clipPath>
    <clipPath id="langClip">
      <rect x="{lang_bar_x}" y="{lang_bar_y}" width="{lang_bar_w}" height="8" rx="4"/>
    </clipPath>
    <clipPath id="sparkClip">
      <rect x="462" y="30" width="404" height="58"/>
    </clipPath>
    <filter id="lglow" x="-120%" y="-120%" width="340%" height="340%">
      <feGaussianBlur stdDeviation="2.2" result="b"/>
      <feMerge>
        <feMergeNode in="b"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>

  <g clip-path="url(#clip)">
    <rect x="0.75" y="0.75" width="898.5" height="112.5" rx="11.25" fill="url(#bg)" stroke="#1E293B" stroke-width="1.5"/>
    <rect x="-260" y="0" width="240" height="114" fill="url(#sheen)">
      <animate attributeName="x" values="-260;940" dur="6.2s" repeatCount="indefinite"/>
    </rect>

    <!-- Bottom glowing laser rail -->
    <rect x="-180" y="111.5" width="180" height="2" fill="url(#barShine)">
      <animate attributeName="x" values="-180;920" dur="5.0s" repeatCount="indefinite"/>
    </rect>

    <!-- Header label + radar ping live dot -->
    <circle cx="28" cy="21" r="3.2" fill="none" stroke="#4ADE80" stroke-width="1.1">
      <animate attributeName="r" values="3.2;9.5" dur="2.0s" repeatCount="indefinite"/>
      <animate attributeName="stroke-opacity" values="0.8;0" dur="2.0s" repeatCount="indefinite"/>
    </circle>
    <circle cx="28" cy="21" r="3.2" fill="#4ADE80" filter="url(#lglow)">
      <animate attributeName="opacity" values="1;0.45;1" dur="1.8s" repeatCount="indefinite"/>
    </circle>
    <text x="40" y="25" fill="#94A3B8" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10" font-weight="600" letter-spacing="0.6">TOP LANGUAGES &amp; 16-WEEK ACTIVITY</text>
    <text x="876" y="25" text-anchor="end" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="9.6">live · synced {updated_label}</text>

    <!-- Top Languages bar & animated shimmer -->
    <rect x="{lang_bar_x}" y="{lang_bar_y}" width="{lang_bar_w}" height="8" rx="4" fill="#1E293B"/>
    <g clip-path="url(#langClip)">
      {''.join(lang_segs)}
      <rect x="{lang_bar_x - 80}" y="{lang_bar_y}" width="80" height="8" fill="url(#barShine)">
        <animate attributeName="x" values="{lang_bar_x - 80};{lang_bar_x + lang_bar_w + 40}" dur="3.6s" begin="1.0s" repeatCount="indefinite"/>
      </rect>
    </g>
    {''.join(lang_legend)}

    <!-- Divider with traveling data pulse -->
    <line x1="444" y1="34" x2="444" y2="96" stroke="#1E293B" stroke-width="1"/>
    <circle cx="444" r="2.2" fill="#2DD4BF" filter="url(#lglow)">
      <animate attributeName="cy" values="34;96;34" dur="3.8s" repeatCount="indefinite"/>
      <animate attributeName="opacity" values="0;1;0" dur="3.8s" repeatCount="indefinite"/>
    </circle>

    <!-- 16-Week Sparkline + oscilloscope scanline + peak beacon -->
    <g clip-path="url(#sparkClip)">
      <rect x="424" y="34" width="38" height="52" fill="url(#radarSweep)">
        <animate attributeName="x" values="424;870" dur="4.4s" begin="1.1s" repeatCount="indefinite"/>
      </rect>
      {''.join(week_bars_svg)}
    </g>
    {peak_beacon_svg}
    <text x="876" y="100" text-anchor="end" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="9.2">LAST 16 WEEKS</text>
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
            kind="contribs",
        ),
        "stat-repos.svg": render_kpi_tile(
            value=str(stats["total_repos"]),
            label="PUBLIC REPOS",
            accent="#2DD4BF",
            hint=repos_hint,
            delay=0.5,
            kind="repos",
        ),
        "stat-stars.svg": render_kpi_tile(
            value=str(stats["total_stars"]),
            label="TOTAL STARS",
            accent="#FACC15",
            hint="View starred",
            delay=1.0,
            kind="stars",
        ),
        "stat-followers.svg": render_kpi_tile(
            value=str(stats["followers"]),
            label="FOLLOWER" if stats["followers"] == 1 else "FOLLOWERS",
            accent="#60A5FA",
            hint="See followers",
            delay=1.5,
            kind="followers",
        ),
        "stats-lower.svg": render_lower_svg(stats),
    }

    for fname, content in tiles.items():
        (ASSETS_DIR / fname).write_text(content, encoding="utf-8")
        print(f"Wrote assets/{fname} ({len(content)} bytes)")


if __name__ == "__main__":
    main()
