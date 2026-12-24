"""Render the last seven days of WakaTime activity for the profile README."""

import json
import os
import time
from collections import Counter
from datetime import date, timedelta
from html import escape
from http.client import HTTPException, HTTPSConnection
from pathlib import Path

COLORS = ("#63b3ff", "#55d6bc", "#b099ff", "#ffbc75", "#a3b1c2")
EDITOR_NAMES = {"codex vscode": "Codex for VS Code", "vs code": "VS Code", "claude code": "Claude Code"}
EDITOR_COLORS = {"Codex for VS Code": "#55d6bc", "VS Code": "#63b3ff", "Claude Code": "#ff986f"}
SUMMARIES = "/api/v1/users/current/summaries?range=Last%207%20Days%20from%20Yesterday"


def fetch_days(token):
    if not token:
        raise SystemExit("Set WAKATIME_OAUTH_TOKEN in Actions secrets (https://wakatime.com/oauth).")

    for delay in (0, 10, 30):
        time.sleep(delay)
        conn = HTTPSConnection("wakatime.com", timeout=20)
        try:
            conn.request("GET", SUMMARIES,
                         headers={"Authorization": f"Bearer {token}"})
            response = conn.getresponse()
            status = response.status
            if status in (401, 403):
                raise SystemExit(
                    f"WakaTime HTTP {status}: check WAKATIME_OAUTH_TOKEN and read_summaries access. "
                    "Plugin API keys cannot read stats."
                )
            if status == 200:
                return json.load(response)["data"]
            elif status in (202, 429) or status >= 500:
                reason = f"WakaTime HTTP {status}"
            else:
                raise SystemExit(f"Unexpected WakaTime HTTP {status}")
        except (OSError, HTTPException) as exc:
            reason = f"WakaTime connection failed ({type(exc).__name__})"
        finally:
            conn.close()
        print(reason)
    raise SystemExit("Could not fetch current WakaTime stats after three attempts.")


def duration(seconds, *, compact=False):
    if 0 < seconds < 60:
        return "&lt;1m"
    hours, minutes = divmod(round(seconds / 60), 60)
    if compact:
        return f"{hours}:{minutes:02}" if seconds else "–"
    return f"{hours}h {minutes:02}m" if hours else f"{minutes}m"


def top_five(counts, remainder):
    rows = counts.most_common()
    if len(rows) > 5:
        return rows[:4] + [(remainder, sum(value for _, value in rows[4:]))]
    return rows


def summarize(days):
    # Keep project names, file paths and machine names out of both public cards.
    activity = {}
    languages = Counter()
    editors = Counter()
    for day in days:
        day_date = date.fromisoformat(day["range"]["date"])
        activity[day_date] = day["grand_total"]["total_seconds"]
        for lang in day["languages"]:
            if lang["name"] != "Other" and lang["total_seconds"] > 0:
                languages[lang["name"]] += lang["total_seconds"]
        for editor in day["editors"]:
            if editor["total_seconds"] > 0:
                name = editor["name"]
                editors[EDITOR_NAMES.get(name.casefold(), name)] += editor["total_seconds"]

    if len(days) != 7 or len(activity) != 7 or max(activity) - min(activity) != timedelta(days=6):
        raise ValueError("Expected seven consecutive days from WakaTime")
    total = sum(activity.values())
    classified = sum(languages.values())
    if min(activity.values()) < 0 or classified > total + 1:
        raise ValueError("Inconsistent WakaTime activity totals")

    start, end = min(activity), max(activity)
    period = f"{start:%b} {start.day} – {end:%b} {end.day}, {end.year}"
    return period, sorted(activity.items()), languages, editors


def render_activity(period, activity, languages):
    rows = top_five(languages, "More languages")
    total = sum(seconds for _, seconds in activity)
    classified = sum(languages.values())
    active = sum(seconds > 0 for _, seconds in activity)
    peak = max(seconds for _, seconds in activity)
    svg = [f"""<svg xmlns="http://www.w3.org/2000/svg" width="700" height="292" viewBox="0 0 700 292" role="img" aria-labelledby="title">
  <title id="title">WakaTime · {duration(total)} · {period}</title>
  <defs>
    <linearGradient id="bar" x2="0" y2="1">
      <stop stop-color="#6fc4ff"/><stop offset="1" stop-color="#3982dd"/>
    </linearGradient>
    <linearGradient id="peak" x2="0" y2="1">
      <stop stop-color="#74efd4"/><stop offset="1" stop-color="#2ab1a3"/>
    </linearGradient>
    <clipPath id="track"><rect x="390" y="99" width="286" height="7" rx="3.5"/></clipPath>
  </defs>
  <rect x=".5" y=".5" width="699" height="291" rx="9" fill="#161b22" stroke="#30363d"/>
  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="15" fill="#e6edf3">
    <circle cx="28" cy="24" r="11" stroke="#63b3ff" stroke-width="2" fill="none"/>
    <path d="M20 21l5 8 3-5 3 5 5-8" fill="none" stroke="#63b3ff" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <text x="44" y="30" fill="#63b3ff" font-size="16" font-weight="700">WakaTime</text>
    <text x="136" y="30" font-size="16" font-weight="500">Weekly Activity</text>
    <text x="678" y="29" fill="#a3b1c2" font-size="14" text-anchor="end">{period}</text>
    <path d="M16 48h668M365 70v200M390 248h286" stroke="#2b3440"/>
    <text x="24" y="98" font-size="34" font-weight="650">{duration(total)}</text>
    <text x="340" y="96" text-anchor="end" fill="#a3b1c2">{active} active day{"" if active == 1 else "s"}</text>
    <path d="M24 143h316M24 192h316" stroke="#293342" stroke-dasharray="3 5"/>
    <path d="M24 242h316" stroke="#36414e"/>"""]

    for i, (day, seconds) in enumerate(activity):
        height = max(3, 99 * seconds / peak) if seconds else 0
        fill = "peak" if seconds == peak else "bar"
        svg.append(f"""    <g transform="translate({44 + i * 46} 242)" text-anchor="middle" font-size="13">
      <rect x="-14" y="{-height:.2f}" width="28" height="{height:.2f}" rx="4" fill="url(#{fill})"/>
      <text y="{-height - 9:.2f}">{duration(seconds, compact=True)}</text>
      <text y="24" fill="#a3b1c2">{day:%a}</text>
    </g>""")

    svg.append(f"""    <text x="390" y="85" font-weight="600">Languages</text>
    <text x="676" y="85" text-anchor="end" font-weight="600">{duration(classified)}</text>
    <rect x="390" y="99" width="286" height="7" rx="3.5" fill="#30363d"/>
    <text x="390" y="272" fill="#a3b1c2">Unclassified</text>
    <text x="676" y="272" text-anchor="end" fill="#a3b1c2">{duration(max(0, total - classified))}</text>""")
    if not rows:
        svg.append('    <text x="390" y="181" fill="#a3b1c2">No languages recorded</text>')

    x = 390
    for i, (name, seconds) in enumerate(rows):
        width = 286 * seconds / classified
        label = name if len(name) <= 21 else name[:20] + "…"
        svg.append(f"""    <rect x="{x:.2f}" y="99" width="{width:.2f}" height="7" fill="{COLORS[i]}" clip-path="url(#track)"/>
    <g transform="translate(0 {133 + i * 25})">
      <circle cx="395" cy="-5" r="4.5" fill="{COLORS[i]}"/>
      <text x="411">{escape(label)}</text>
      <text x="676" text-anchor="end">{duration(seconds)}</text>
    </g>""")
        x += width
    svg.append("  </g>\n</svg>\n")
    return "\n".join(svg)


def render_tools(period, editors):
    rows = top_five(editors, "Other tools")
    total = sum(editors.values())
    height = 72 + 38 * max(len(rows), 1)
    svg = [f"""<svg xmlns="http://www.w3.org/2000/svg" width="700" height="{height}" viewBox="0 0 700 {height}" role="img" aria-labelledby="title">
  <title id="title">AI Tools &amp; Editors · {period}</title>
  <rect x=".5" y=".5" width="699" height="{height - 1}" rx="9" fill="#161b22" stroke="#30363d"/>
  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="15" fill="#e6edf3">
    <rect x="17" y="14" width="22" height="20" rx="4" fill="none" stroke="#55d6bc" stroke-width="2"/>
    <path d="M22 20l4 4-4 4m7 0h5" fill="none" stroke="#55d6bc" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
    <text x="47" y="30" font-size="16" font-weight="600">AI Tools &amp; Editors</text>
    <text x="678" y="29" fill="#a3b1c2" font-size="14" text-anchor="end">{period}</text>
    <path d="M16 48h668" stroke="#2b3440"/>"""]
    if not rows:
        svg.append('    <text x="24" y="84" fill="#a3b1c2">No editor activity recorded</text>')
    for i, (name, seconds) in enumerate(rows):
        share = seconds / total
        color = EDITOR_COLORS.get(name, COLORS[i])
        label = name if len(name) <= 19 else name[:18] + "…"
        svg.append(f"""    <g transform="translate(0 {79 + i * 38})">
      <circle cx="28" r="4.5" fill="{color}"/>
      <text x="44" y="5">{escape(label)}</text>
      <rect x="222" y="-4" width="290" height="8" rx="4" fill="#303b49"/>
      <rect x="222" y="-4" width="{290 * share:.2f}" height="8" rx="4" fill="{color}"/>
      <text x="598" y="5" text-anchor="end">{duration(seconds)}</text>
      <text x="676" y="5" text-anchor="end" fill="#a3b1c2">{share:.1%}</text>
    </g>""")
    svg.append("  </g>\n</svg>\n")
    return "\n".join(svg)


if __name__ == "__main__":
    days = fetch_days(os.environ.get("WAKATIME_OAUTH_TOKEN", "").strip())
    period, activity, languages, editors = summarize(days)
    Path("images/stat.svg").write_text(render_activity(period, activity, languages), encoding="utf-8")
    Path("images/tools.svg").write_text(render_tools(period, editors), encoding="utf-8")
