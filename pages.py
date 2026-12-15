"""Read event listings from web pages that have no RSS feed (Time Out, DoNYC).

Each page is flattened into a stream of headings, links and text, then split into
items in one of two ways:

  "headings": one item per <h3> heading (Time Out's numbered "things to do" lists)
  "links":    one item per link matching a URL pattern (DoNYC event cards)

The parsers only rely on loose page structure, so small redesigns don't break them.
If a page can't be read, or yields nothing, it is skipped with a warning.
"""

from __future__ import annotations

import html
import re
import sys
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 daily-digest/1.0"
)
SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "nav", "footer", "form", "button"}
BLOCK_TAGS = {"p", "div", "li", "section", "article", "h1", "h2", "h3", "h4", "br", "time", "span"}
CTA = re.compile(r"(read more|read review|buy tickets?|get tickets|book now|rsvp|recommended|follow|share|save)", re.I)
AD_MARKERS = re.compile(r"\b(paid content|advertising|sponsored|promoted)\b", re.I)
MAX_ITEMS_PER_PAGE = 20


class _Flatten(HTMLParser):
    """Turns HTML into a list of tokens: ("h", text), ("a", href, text), ("t", text)."""

    def __init__(self, base: str, heading_tag: str):
        super().__init__(convert_charrefs=True)
        self.base, self.heading_tag = base, heading_tag
        self.tokens: list[tuple] = []
        self.skip = 0
        self.href: str | None = None
        self.buf: list[str] = []
        self.in_heading = False

    def _flush(self):
        text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        self.buf = []
        if not text:
            return
        if self.in_heading:
            self.tokens.append(("h", text))
        elif self.href:
            self.tokens.append(("a", self.href, text))
        else:
            self.tokens.append(("t", text))

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "a":
            self._flush()
            href = dict(attrs).get("href")
            self.href = urljoin(self.base, href) if href else None
            if self.href and not self.in_heading:
                self.tokens.append(("a", self.href, ""))  # marks the link even if it wraps only an image
        elif tag == self.heading_tag:
            self._flush()
            self.in_heading = True
        elif tag in BLOCK_TAGS:
            self._flush()

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag == "a":
            self._flush()
            self.href = None
        elif tag == self.heading_tag:
            self._flush()
            self.in_heading = False
        elif tag in BLOCK_TAGS:
            self._flush()

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=20) as r:
        charset = r.headers.get_content_charset() or "utf-8"
        return r.read().decode(charset, errors="replace")


def _join(texts: list[str], limit: int = 500) -> str:
    out = " · ".join(dict.fromkeys(t for t in texts if t))
    return out if len(out) <= limit else out[:limit].rsplit(" ", 1)[0] + "…"


def by_headings(tokens: list[tuple], page_url: str, same_site: str) -> list[dict]:
    items, cur = [], None
    for tok in tokens:
        if tok[0] == "h":
            if cur:
                items.append(cur)
            cur = {"title": re.sub(r"^\d+\.\s*", "", tok[1]), "texts": [], "link": None}
        elif cur is not None:
            if tok[0] == "a":
                if cur["link"] is None and same_site in tok[1]:
                    cur["link"] = tok[1]
                if tok[2]:
                    cur["texts"].append(tok[2])
            else:
                cur["texts"].append(tok[1])
    if cur:
        items.append(cur)
    out = []
    for it in items:
        body = " ".join(it["texts"])
        if AD_MARKERS.search(body) or len(it["title"]) < 4:
            continue
        # Drop call-to-action words that carry no information.
        texts = [t for t in it["texts"] if not CTA.fullmatch(t)]
        out.append({"title": it["title"], "summary": _join(texts), "link": it["link"] or page_url, "published": None})
    return out


def by_links(tokens: list[tuple], pattern: str) -> list[dict]:
    rx = re.compile(pattern)
    items: dict[str, dict] = {}
    order: list[str] = []
    cur = None
    for tok in tokens:
        if tok[0] == "a" and rx.search(tok[1]):
            href = tok[1].split("?")[0]
            if href not in items:
                items[href] = {"title": "", "texts": []}
                order.append(href)
            cur = items[href]
            if tok[2] and not cur["title"]:
                cur["title"] = tok[2]
            elif tok[2]:
                cur["texts"].append(tok[2])
        elif cur is not None:
            text = tok[2] if tok[0] == "a" else tok[1]
            if text and not cur["title"]:
                cur["title"] = text
            elif text:
                cur["texts"].append(text)
            if len(cur["texts"]) > 12:  # long gap with no new card: stop collecting
                cur = None
    out = []
    for href in order:
        it = items[href]
        if len(it["title"]) < 3 or AD_MARKERS.search(it["title"]):
            continue
        texts = [t for t in it["texts"] if not CTA.fullmatch(t)]
        out.append({"title": it["title"], "summary": _join(texts, 300), "link": href,
                    "published": _date_from_url(href)})
    return out


def _date_from_url(url: str) -> datetime | None:
    """Time Out news URLs end in -MMDDYY; DoNYC event URLs contain /YYYY/M/D/ (event date)."""
    m = re.search(r"/news/[^/]*-(\d{2})(\d{2})(\d{2})/?$", url)
    if m:
        try:
            return datetime(2000 + int(m[3]), int(m[1]), int(m[2]), tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def read_page(source: dict) -> list[dict]:
    url = source["page"]
    try:
        doc = _fetch(url)
    except Exception as e:  # network errors, 403s from bot protection, bad encodings
        print(f"  ! could not read {url}: {e}", file=sys.stderr)
        return []
    flat = _Flatten(url, source.get("heading", "h3"))
    flat.feed(doc)
    flat._flush()
    if source["mode"] == "headings":
        items = by_headings(flat.tokens, url, source.get("same_site", ""))
    else:
        items = by_links(flat.tokens, source["link_pattern"])
    for it in items:
        it["title"] = html.unescape(it["title"])
    if not items:
        print(f"  ! no listings found on {url} (the page layout may have changed)", file=sys.stderr)
    return items[:MAX_ITEMS_PER_PAGE]
