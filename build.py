#!/usr/bin/env python3
"""Build the daily news digest.

    python build.py            # fetch feeds, summarize with Claude, write output/
    python build.py --no-ai    # skip Claude; use the feeds' own descriptions
    python build.py --open     # open the page in your browser when done
"""

from __future__ import annotations

import argparse
import html
import json
import re
import socket
import sys
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import anthropic
import feedparser

from sources import ALLOWED_DOMAINS, CATEGORIES

MODEL = "claude-opus-5-5"
TOP_N = 5
MAX_AGE = timedelta(hours=36)
MAX_CANDIDATES = 60
OUT_DIR = Path(__file__).parent / "output"

socket.setdefaulttimeout(20)
feedparser.USER_AGENT = "daily-digest/1.0 (+personal RSS reader)"


# ---------------------------------------------------------------- fetching

def outlet_for(url: str) -> str | None:
    host = (urlparse(url).hostname or "").lower()
    for domain, name in ALLOWED_DOMAINS.items():
        if host == domain or host.endswith("." + domain):
            return name
    return None


def clean_text(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def fetch_category(feeds: list[str]) -> list[dict]:
    now = datetime.now(timezone.utc)
    items, seen = [], set()
    for url in feeds:
        parsed = feedparser.parse(url)
        if parsed.bozo and not parsed.entries:
            print(f"  ! could not read {url}: {parsed.get('bozo_exception')}", file=sys.stderr)
            continue
        for e in parsed.entries:
            link = e.get("link", "")
            # Google News items carry the original outlet in <source url="...">.
            source_href = (e.get("source") or {}).get("href") or link
            outlet = outlet_for(source_href)
            if not outlet or not link:
                continue

            title = clean_text(e.get("title", ""))
            if "news.google.com" in link:
                title = re.sub(r"\s+-\s+[^-]+$", "", title)  # drop " - AP News" suffix
                summary = ""  # Google's description is just a link list
            else:
                summary = clean_text(e.get("summary", ""))[:600]

            key = re.sub(r"\W+", "", title.lower())
            if not title or key in seen:
                continue

            published = None
            ts = e.get("published_parsed") or e.get("updated_parsed")
            if ts:
                published = datetime(*ts[:6], tzinfo=timezone.utc)
                if now - published > MAX_AGE:
                    continue

            seen.add(key)
            items.append({
                "title": title,
                "summary": summary,
                "link": link,
                "outlet": outlet,
                "published": published.isoformat() if published else None,
            })
    items.sort(key=lambda i: i["published"] or "", reverse=True)
    return items[:MAX_CANDIDATES]


# ------------------------------------------------------------- summarizing

SCHEMA = {
    "type": "object",
    "properties": {
        "stories": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "headline": {"type": "string"},
                    "summary": {"type": "string"},
                    "source_ids": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["headline", "summary", "source_ids"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["stories"],
    "additionalProperties": False,
}

SYSTEM = """You are the editor of a daily news briefing. You receive a numbered list of \
articles published in the last day by reputable, fact-checked outlets. Choose the \
{n} most important distinct stories and summarize each one.

Rules:
- Rank by significance and public impact. A story covered by several outlets is a \
strong signal of importance. Skip opinion columns, quizzes, recipes, shopping guides, \
newsletters, and promotional content.
- Each story must be a different event; group articles about the same event together.
- Write a neutral, factual 2-3 sentence summary using ONLY information in the \
provided headlines and descriptions. Do not add facts, numbers, quotes, or context \
that is not in the input. If the input is thin, keep the summary short rather than \
filling gaps.
- Write a clear, neutral headline of your own (no clickbait).
- source_ids must be the [id] numbers of the articles the story is based on, most \
relevant first. Use only ids from the list."""


def summarize(client: anthropic.Anthropic, focus: str, items: list[dict]) -> list[dict]:
    listing = "\n\n".join(
        f"[{i}] {it['outlet']} | {it['published'] or 'date unknown'}\n"
        f"Headline: {it['title']}\n"
        f"Description: {it['summary'] or '(none)'}"
        for i, it in enumerate(items)
    )
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={
            "effort": "medium",
            "format": {"type": "json_schema", "schema": SCHEMA},
        },
        system=SYSTEM.format(n=TOP_N),
        messages=[{
            "role": "user",
            "content": f"Category focus: {focus}.\n\nArticles:\n\n{listing}",
        }],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("model declined the request")
    text = "".join(b.text for b in resp.content if b.type == "text")
    stories = []
    for s in json.loads(text)["stories"]:
        ids = [i for i in dict.fromkeys(s["source_ids"]) if 0 <= i < len(items)]
        if ids:  # links always come from the real feed items, never from the model
            stories.append({
                "headline": s["headline"],
                "summary": s["summary"],
                "sources": [items[i] for i in ids],
            })
    return stories[:TOP_N]


def first_sentences(text: str, n: int = 2, limit: int = 320) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text)
    out = " ".join(parts[:n])
    return out if len(out) <= limit else out[:limit].rsplit(" ", 1)[0] + "…"


def fallback(items: list[dict]) -> list[dict]:
    """No-AI mode: most recent items, using the outlet's own description."""
    return [{
        "headline": it["title"],
        "summary": first_sentences(it["summary"]) or "Open the article for details.",
        "sources": [it],
    } for it in items[:TOP_N]]


# ---------------------------------------------------------------- rendering

def render(digest: dict, generated: datetime) -> str:
    tabs, panels = [], []
    for i, (key, cat) in enumerate(digest.items()):
        tabs.append(
            f'<button role="tab" data-tab="{key}" aria-selected="{str(i == 0).lower()}">'
            f'{html.escape(cat["label"])}</button>'
        )
        if cat["stories"]:
            cards = []
            for n, s in enumerate(cat["stories"], 1):
                links = " · ".join(
                    f'<a href="{html.escape(src["link"])}" target="_blank" rel="noopener">'
                    f'{html.escape(src["outlet"])}</a>'
                    for src in s["sources"]
                )
                cards.append(
                    f'<article><span class="rank">{n}</span><div>'
                    f'<h2><a href="{html.escape(s["sources"][0]["link"])}" target="_blank" '
                    f'rel="noopener">{html.escape(s["headline"])}</a></h2>'
                    f'<p>{html.escape(s["summary"])}</p>'
                    f'<p class="src">Sources: {links}</p></div></article>'
                )
            body = "\n".join(cards)
        else:
            body = '<p class="empty">No stories could be fetched for this category today.</p>'
        panels.append(f'<section role="tabpanel" id="{key}"{"" if i == 0 else " hidden"}>{body}</section>')

    outlets = ", ".join(sorted(set(ALLOWED_DOMAINS.values())))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Daily Brief — {generated:%B %-d, %Y}</title>
<style>
  :root {{ --fg:#1b1b1f; --muted:#6b6b76; --bg:#fafaf8; --card:#fff; --line:#e6e4df; --accent:#b3261e; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --fg:#ececef; --muted:#9a9aa5; --bg:#141417; --card:#1d1d22; --line:#2e2e35; --accent:#ff8a80; }}
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font:16px/1.55 -apple-system, "Segoe UI", system-ui, sans-serif; color:var(--fg); background:var(--bg); }}
  main {{ max-width:760px; margin:0 auto; padding:32px 20px 64px; }}
  header h1 {{ font-family:Georgia, serif; font-size:2rem; margin:0; }}
  header p {{ color:var(--muted); margin:4px 0 24px; }}
  [role=tablist] {{ display:flex; gap:4px; border-bottom:1px solid var(--line); margin-bottom:20px; overflow-x:auto; }}
  [role=tab] {{ font:inherit; font-weight:600; background:none; border:0; border-bottom:3px solid transparent;
               padding:10px 14px; color:var(--muted); cursor:pointer; white-space:nowrap; }}
  [role=tab][aria-selected=true] {{ color:var(--fg); border-color:var(--accent); }}
  article {{ display:flex; gap:16px; background:var(--card); border:1px solid var(--line); border-radius:10px;
             padding:18px 20px; margin-bottom:12px; }}
  .rank {{ font:700 1.4rem Georgia, serif; color:var(--accent); min-width:1.2em; }}
  h2 {{ font-size:1.1rem; margin:0 0 6px; line-height:1.35; }}
  h2 a {{ color:inherit; text-decoration:none; }} h2 a:hover {{ text-decoration:underline; }}
  article p {{ margin:0 0 8px; }}
  .src {{ font-size:.85rem; color:var(--muted); margin:0; }}
  .src a {{ color:var(--accent); }}
  .empty, footer {{ color:var(--muted); font-size:.85rem; }}
  footer {{ margin-top:32px; border-top:1px solid var(--line); padding-top:12px; }}
</style></head>
<body><main>
<header><h1>Daily Brief</h1><p>{generated:%A, %B %-d, %Y} · updated {generated:%-I:%M %p}</p></header>
<nav role="tablist">{"".join(tabs)}</nav>
{"".join(panels)}
<footer>Summaries are AI-generated from headlines and descriptions published by: {html.escape(outlets)}.
Always check the linked source for full details.</footer>
</main>
<script>
  const tabs = document.querySelectorAll('[role=tab]');
  function show(key) {{
    tabs.forEach(t => t.setAttribute('aria-selected', t.dataset.tab === key));
    document.querySelectorAll('[role=tabpanel]').forEach(p => p.hidden = p.id !== key);
  }}
  tabs.forEach(t => t.onclick = () => {{ show(t.dataset.tab); history.replaceState(null, '', '#' + t.dataset.tab); }});
  if (location.hash && document.getElementById(location.hash.slice(1))) show(location.hash.slice(1));
</script>
</body></html>"""


# --------------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-ai", action="store_true", help="skip Claude summaries")
    ap.add_argument("--open", action="store_true", help="open the page when done")
    args = ap.parse_args()

    client = None
    if not args.no_ai:
        try:
            client = anthropic.Anthropic()
        except anthropic.AnthropicError as e:
            print(f"! No Claude credentials ({e}); using feed descriptions.\n"
                  "  Run `ant auth login` or set ANTHROPIC_API_KEY for AI summaries.", file=sys.stderr)
    digest = {}
    for key, cat in CATEGORIES.items():
        print(f"{cat['label']}: fetching…")
        items = fetch_category(cat["feeds"])
        print(f"  {len(items)} candidate articles")
        stories = []
        if items and client:
            try:
                stories = summarize(client, cat["focus"], items)
            except (anthropic.APIError, RuntimeError, ValueError, TypeError) as e:
                print(f"  ! Claude summary failed ({e}); using feed descriptions", file=sys.stderr)
        digest[key] = {"label": cat["label"], "stories": stories or fallback(items)}

    generated = datetime.now()
    OUT_DIR.mkdir(exist_ok=True)
    page = render(digest, generated)
    (OUT_DIR / "index.html").write_text(page, encoding="utf-8")
    (OUT_DIR / f"{generated:%Y-%m-%d}.html").write_text(page, encoding="utf-8")
    (OUT_DIR / f"{generated:%Y-%m-%d}.json").write_text(json.dumps(digest, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_DIR / 'index.html'}")
    if args.open:
        webbrowser.open((OUT_DIR / "index.html").as_uri())


if __name__ == "__main__":
    main()
