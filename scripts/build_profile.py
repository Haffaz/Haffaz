#!/usr/bin/env python3
"""Rebuild the project cards and the "Recently shipped" list in README.md.

Reads profile.json, asks the GitHub API for each project's stars, language and
releases, writes a light and a dark SVG card per project into assets/cards/,
and rewrites the two marked blocks in README.md. Everything outside the
markers is left exactly as you wrote it.

Standard library only, so it runs on a bare GitHub Actions runner.

    python scripts/build_profile.py            # live data from GitHub
    python scripts/build_profile.py --offline  # cards from profile.json only
"""
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "profile.json"
README = ROOT / "README.md"
CARDS = ROOT / "assets" / "cards"
API = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
PLACEHOLDER_USER = "YOUR_GITHUB_USERNAME"

THEMES = {
    "dark": {
        "bg": "#0d1117", "border": "#30363d", "strip": "#010409", "dot": "#30363d",
        "text": "#e6edf3", "body": "#c9d1d9", "muted": "#9198a1", "chip": "#21262d",
        "ok_stroke": "#238636", "ok_text": "#3fb950",
    },
    "light": {
        "bg": "#ffffff", "border": "#d1d9e0", "strip": "#f6f8fa", "dot": "#d1d9e0",
        "text": "#1f2328", "body": "#3d444d", "muted": "#59636e", "chip": "#eff2f5",
        "ok_stroke": "#1a7f37", "ok_text": "#1a7f37",
    },
}

# GitHub's own language colours for the ones side projects usually use.
LANG_COLORS = {
    "TypeScript": "#3178c6", "JavaScript": "#f1e05a", "Go": "#00ADD8", "Rust": "#dea584",
    "Python": "#3572A5", "Swift": "#F05138", "Kotlin": "#A97BFF", "Shell": "#89e051",
    "Ruby": "#701516", "Java": "#b07219", "C": "#555555", "C++": "#f34b7d", "C#": "#178600",
    "Zig": "#ec915c", "Elixir": "#6e4a7e", "Dart": "#00B4AB", "Lua": "#000080",
    "HTML": "#e34c26", "CSS": "#663399", "Vue": "#41b883", "Svelte": "#ff3e00",
}

SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"


# ---------------------------------------------------------------- GitHub API

def api_get(path):
    req = urllib.request.Request(f"{API}{path}", headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "profile-readme-builder",
    })
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def full_name(project, username):
    repo = project["repo"]
    return repo if "/" in repo else f"{username}/{repo}"


def fetch_project(project, username, include_pre):
    """Return (repo_info, releases) for one project, or (None, []) on failure."""
    name = full_name(project, username)
    try:
        info = api_get(f"/repos/{name}")
        releases = api_get(f"/repos/{name}/releases?per_page=20")
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
        print(f"warning: could not read {name} from GitHub ({err}); using profile.json only",
              file=sys.stderr)
        return None, []
    releases = [r for r in releases
                if not r.get("draft") and (include_pre or not r.get("prerelease"))
                and r.get("published_at")]
    return info, releases


# ---------------------------------------------------------------- SVG cards

def wrap(text, width, max_lines):
    words, lines, line = text.split(), [], ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if len(candidate) <= width:
            line = candidate
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][: width - 1].rstrip() + "…"
    return lines


def chip_width(label, char_px=6.9):
    return round(len(label) * char_px + 18)


def format_stars(n):
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def icon_data_uri(path):
    """Embed the icon in the SVG: GitHub won't load other files from inside an SVG."""
    if not path:
        return None
    file = ROOT / path
    if not file.is_file():
        print(f"warning: icon {path} not found; card drawn without it", file=sys.stderr)
        return None
    mime = "image/png" if file.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(file.read_bytes()).decode()}"


def render_card(card, theme_name, accent):
    t = THEMES[theme_name]
    w, h = 420, 226
    e = lambda s: escape(str(s), quote=True)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-labelledby="t">',
        f'<title id="t">{e(card["name"])}: {e(card["pitch"])}</title>',
        f'<defs><clipPath id="c"><rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="10"/></clipPath></defs>',
        f'<g clip-path="url(#c)">',
        f'<rect width="{w}" height="{h}" fill="{t["bg"]}"/>',
        f'<rect width="{w}" height="84" fill="{t["strip"]}"/>',
        f'<line x1="0" y1="84.5" x2="{w}" y2="84.5" stroke="{t["border"]}"/>',
        "</g>",
        f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="10" fill="none" stroke="{t["border"]}"/>',
    ]

    # header: icon, name, platform, status pill
    icon = icon_data_uri(card.get("icon"))
    text_x = 20
    if icon:
        parts.append(f'<image x="20" y="18" width="48" height="48" href="{icon}"/>')
        text_x = 82
    parts.append(
        f'<text x="{text_x}" y="41" font-family="{MONO}" font-size="18" font-weight="700" '
        f'fill="{t["text"]}">{e(card["name"])}</text>'
    )
    if card.get("platform"):
        parts.append(
            f'<text x="{text_x}" y="62" font-family="{SANS}" font-size="12" '
            f'fill="{t["muted"]}">{e(card["platform"])}</text>'
        )
    if card.get("status"):
        pw = chip_width(card["status"], 6.6) + 4
        px = w - 20 - pw
        parts.append(
            f'<rect x="{px}.5" y="25.5" width="{pw}" height="22" rx="11" fill="none" stroke="{t["ok_stroke"]}"/>'
            f'<text x="{px + pw / 2}" y="41" text-anchor="middle" font-family="{SANS}" font-size="12" '
            f'fill="{t["ok_text"]}">{e(card["status"])}</text>'
        )

    # pitch, up to two lines
    for i, line in enumerate(wrap(card["pitch"], 50, 2)):
        parts.append(
            f'<text x="20" y="{114 + i * 20}" font-family="{SANS}" font-size="14" '
            f'fill="{t["body"]}">{e(line)}</text>'
        )

    # hint: a shell command ("$ …") in mono, anything else as a quiet note
    hint = card.get("hint", "")
    if hint.startswith("$ "):
        parts.append(
            f'<text x="20" y="163" font-family="{MONO}" font-size="12" fill="{t["body"]}">'
            f'<tspan fill="{e(accent)}">$</tspan> {e(hint[2:])}</text>'
        )
    elif hint:
        parts.append(
            f'<text x="20" y="163" font-family="{SANS}" font-size="12" fill="{t["muted"]}">{e(hint)}</text>'
        )

    # chips: language, stars, version
    x = 20
    chips = []
    if card.get("language"):
        chips.append(("lang", card["language"]))
    if card.get("stars") is not None:
        chips.append(("text", f"★ {format_stars(card['stars'])}"))
    if card.get("version"):
        chips.append(("text", card["version"]))
    for kind, label in chips:
        cw = chip_width(label) + (14 if kind == "lang" else 0)
        parts.append(f'<rect x="{x}" y="182" width="{cw}" height="22" rx="6" fill="{t["chip"]}"/>')
        tx = x + 9
        if kind == "lang":
            color = LANG_COLORS.get(label, t["muted"])
            parts.append(f'<circle cx="{x + 13}" cy="193" r="4.5" fill="{color}"/>')
            tx += 14
        parts.append(
            f'<text x="{tx}" y="197" font-family="{SANS}" font-size="12" fill="{t["muted"]}">{e(label)}</text>'
        )
        x += cw + 8

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"


# ---------------------------------------------------------------- README blocks

def replace_block(text, key, body):
    pattern = re.compile(rf"(<!-- {key}:start -->)(.*?)(<!-- {key}:end -->)", re.S)
    if not pattern.search(text):
        sys.exit(f"error: README.md is missing the <!-- {key}:start --> / <!-- {key}:end --> markers")
    return pattern.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(3)}", text)


def cards_block(cards):
    links = []
    for c in cards:
        s = slug(c["name"])
        alt = escape(f'{c["name"]}: {c["pitch"]}', quote=True)
        links.append(
            f'<a href="{c["url"]}"><picture>'
            f'<source media="(prefers-color-scheme: dark)" srcset="assets/cards/{s}-dark.svg">'
            f'<img alt="{alt}" src="assets/cards/{s}-light.svg" width="400">'
            f"</picture></a>"
        )
    return "<p>\n" + "\n".join(links) + "\n</p>"


def is_just_version(title, name, tag):
    """True for titles like "v1.1.0", "1.1.0" or "Switchboard 1.1.0" that add nothing to the tag."""
    norm = lambda s: re.sub(r"\s+", " ", s.strip().lower())
    version = tag.lower().lstrip("v")
    rest = norm(title)
    if rest.startswith(name.lower()):
        rest = rest[len(name):].strip()
    return rest.lstrip("v") == version


def releases_block(entries, limit):
    if not entries:
        return "_Nothing released yet. Releases on the projects above show up here automatically._"
    lines = []
    for name, rel in sorted(entries, key=lambda x: x[1]["published_at"], reverse=True)[:limit]:
        tag = rel.get("tag_name", "")
        title = (rel.get("name") or "").strip().replace("<", "&lt;").replace(">", "&gt;")
        d = datetime.strptime(rel["published_at"][:10], "%Y-%m-%d")
        date = f"{d.day} {d:%b %Y}"
        line = f'- [**{name}** `{tag}`]({rel["html_url"]})'
        if title and not is_just_version(title, name, tag):
            line += f" — {title}"
        lines.append(f"{line} <sub>· {date}</sub>")
    return "\n".join(lines)


# ---------------------------------------------------------------- main

def main():
    config = json.loads(CONFIG.read_text())
    username = config["username"]
    accent = config.get("accent", "#f0883e")
    rel_cfg = config.get("releases", {})
    offline = "--offline" in sys.argv or username == PLACEHOLDER_USER
    if username == PLACEHOLDER_USER:
        print("note: set \"username\" in profile.json to pull live stars and releases", file=sys.stderr)

    cards, entries = [], []
    for project in config["projects"]:
        info, releases = (None, []) if offline else fetch_project(
            project, username, rel_cfg.get("include_prereleases", False))
        card = {
            "name": project.get("name", project["repo"].split("/")[-1]),
            "pitch": project.get("pitch") or (info or {}).get("description") or "",
            "platform": project.get("platform", ""),
            "hint": project.get("hint", ""),
            "icon": project.get("icon"),
            "status": project.get("status", ""),
            "language": project.get("language") or (info or {}).get("language"),
            "stars": stars if (stars := (info or {}).get("stargazers_count")) is not None
                     and stars >= config.get("min_stars_shown", 1) else None,
            "version": releases[0]["tag_name"] if releases else project.get("version"),
            "url": (info or {}).get("html_url") or f"https://github.com/{full_name(project, username)}",
        }
        cards.append(card)
        entries += [(card["name"], r) for r in releases]

    CARDS.mkdir(parents=True, exist_ok=True)
    for card in cards:
        for theme in THEMES:
            (CARDS / f"{slug(card['name'])}-{theme}.svg").write_text(render_card(card, theme, accent))

    text = README.read_text()
    text = replace_block(text, "cards", cards_block(cards))
    if not offline:
        text = replace_block(text, "releases", releases_block(entries, rel_cfg.get("limit", 5)))
    README.write_text(text)
    print(f"built {len(cards)} cards, {min(len(entries), rel_cfg.get('limit', 5))} releases"
          + (" (offline)" if offline else ""))


if __name__ == "__main__":
    main()
