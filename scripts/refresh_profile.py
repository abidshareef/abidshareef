#!/usr/bin/env python3
"""Render the public engineering pulse. No third-party packages or private data."""
import argparse
import json
import os
from collections import Counter
from datetime import datetime, timezone, timedelta
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen

OWNER = "abidshareef"
FEATURED = {"innovaithon", "orca", "stratiqa", "raastavaani", "sih26168", "stocksense"}

def public_repositories():
    """Fetch only the owner's public repositories, paginating safely."""
    repos = []
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "abidshareef-profile-pulse"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for page in range(1, 101):
        url = f"https://api.github.com/users/{OWNER}/repos?type=owner&per_page=100&page={page}"
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            batch = json.load(response)
        if not isinstance(batch, list):
            raise ValueError("Unexpected GitHub API response")
        repos.extend(batch)
        if len(batch) < 100:
            return repos
    raise RuntimeError("Repository pagination exceeded the safety limit")

def parse_date(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, TypeError, AttributeError):
        return None

def summarize(rows, now):
    if not isinstance(rows, list):
        raise ValueError("Expected a list of repository records")
    seen = set()
    public = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        owner = row.get("owner") or {}
        # Explicitly reject private/unknown visibility and other owners.
        if (owner.get("login") or "").lower() != OWNER or not (
            row.get("private") is False or row.get("visibility") == "public"
        ) or row.get("private") is True:
            continue
        name = row.get("name")
        if not isinstance(name, str) or name.lower() == OWNER or name.lower() in seen:
            continue
        seen.add(name.lower())
        public.append(row)
    if not public:
        raise ValueError("No verified public project repositories; refusing to overwrite the last good card")
    open_repos = [r for r in public if r.get("archived") is False]
    date_rows = [(parse_date(r.get("pushed_at")), r) for r in public]
    has_dates = all(date is not None for date, _ in date_rows)
    has_stars = all(isinstance(r.get("stargazers_count"), int) and r["stargazers_count"] >= 0 for r in public)
    has_languages = all("language" in r for r in public)
    recent = sorted(((date, r) for date, r in date_rows if date), key=lambda pair: pair[0], reverse=True)
    language_counts = Counter(r["language"] for r in public if isinstance(r.get("language"), str) and r["language"]) if has_languages else Counter()
    return {
        "count": len(public),
        "unarchived": len(open_repos),
        "featured": sum(r["name"].lower() in FEATURED for r in public),
        "stars": sum(r["stargazers_count"] for r in public) if has_stars else None,
        "pushed_30d": sum(now - timedelta(days=30) <= date <= now for date, _ in recent) if has_dates else None,
        "languages": language_counts.most_common(3),
        "recent": [(r["name"], date.strftime("%d %b")) for date, r in recent[:3]] if has_dates else [],
    }

def render(stats, now, initial=False):
    """Generate SVG from escaped public metadata; no script or remote images."""
    metrics = [(stats["count"], "PUBLIC REPOS"), (stats["unarchived"], "NOT ARCHIVED"), (stats["featured"], "FEATURED WORK")]
    if stats["stars"] is not None:
        metrics[1] = (stats["stars"], "TOTAL STARS")
    if stats["pushed_30d"] is not None:
        metrics[2] = (stats["pushed_30d"], "PUSHED IN 30 DAYS")
    detailed = bool(stats["recent"] or stats["languages"])
    H = 276 if detailed else 180
    xml = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{H}" viewBox="0 0 1200 {H}" role="img" aria-labelledby="title desc">']
    xml.append('<title id="title">Engineering pulse — public GitHub snapshot</title>')
    xml.append(f'<desc id="desc">{escape("; ".join(f"{value} {label.lower()}" for value, label in metrics))}. Excludes the profile repository.</desc>')
    xml.append(f'<rect x=".7" y=".7" width="1198.6" height="{H-1.4}" rx="15" fill="#0B0B0C" stroke="#34363A" stroke-width="1.4"/>')
    xml.append('<style>text{font-family:Arial,Helvetica,sans-serif}.mono{font-family:monospace}.label{font-size:14px;letter-spacing:1.5px;fill:#A7A9AD}.num{font-size:41px;font-weight:700;fill:#F4F3EE}.detail{font-size:17px;fill:#F4F3EE}.small{font-size:14px;fill:#A7A9AD}</style>')
    xml.append('<circle cx="42" cy="32" r="5" fill="#E84C60"/><text x="58" y="37" class="mono label" fill="#E84C60" style="fill:#FF6575">ENGINEERING PULSE / PUBLIC GITHUB DATA</text>')
    for i, (value, label) in enumerate(metrics):
        x=40+i*380
        xml.append(f'<rect x="{x}" y="55" width="360" height="88" rx="10" fill="#151619" stroke="#34363A"/>')
        xml.append(f'<text x="{x+21}" y="106" class="num">{escape(str(value))}</text><text x="{x+21}" y="129" class="mono label">{escape(label)}</text>')
    if detailed:
        xml.append('<path d="M40 160H1160" stroke="#34363A"/>')
        xml.append('<text x="40" y="183" class="mono label">MOST RECENT PUBLIC REPO PUSHES</text>')
        for i,(name,date) in enumerate(stats["recent"]):
            # Names can contain special chars and may exceed the available column.
            display = name if len(name)<=31 else name[:28]+"..."
            xml.append(f'<text x="40" y="{207+i*21}" class="detail">{escape(display)}</text><text x="455" y="{207+i*21}" class="mono small" text-anchor="end">{escape(date)}</text>')
        xml.append('<text x="620" y="183" class="mono label">PRIMARY LANGUAGES (REPOS BY COUNT)</text>')
        for i,(lang,count) in enumerate(stats["languages"]):
            width = min(260, max(8, 260 * count / max(1, stats["count"])))
            label = lang if len(lang)<=24 else lang[:21]+"..."
            y=199+i*21
            xml.append(f'<text x="620" y="{y+8}" class="detail">{escape(label)}</text><rect x="820" y="{y-3}" width="260" height="8" rx="4" fill="#28292d"/><rect x="820" y="{y-3}" width="{width:.1f}" height="8" rx="4" fill="#E84C60"/><text x="1155" y="{y+8}" class="mono small" text-anchor="end">{count}</text>')
    note = "Verified public repository snapshot" if initial else "Refreshed from GitHub API"
    xml.append(f'<text x="40" y="{H-12}" class="mono small">{note} · {now.strftime("%Y-%m-%d")} UTC · profile repo excluded</text></svg>')
    return "\n".join(xml)+"\n"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, help="Render from an explicitly supplied public repository JSON snapshot")
    parser.add_argument("--output", type=Path, default=Path("assets/engineering-pulse.svg"))
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    rows = json.loads(args.snapshot.read_text()) if args.snapshot else public_repositories()
    stats = summarize(rows, now)
    card = render(stats, now, initial=bool(args.snapshot))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_suffix(".tmp")
    tmp.write_text(card, encoding="utf-8")
    tmp.replace(args.output)

if __name__ == "__main__":
    main()
