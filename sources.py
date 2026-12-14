"""Vetted news sources for the daily digest.

Only outlets with strong fact-checking / correction standards are used:
wire services (AP, Reuters), public broadcasters (PBS, NPR, BBC, WNYC/Gothamist),
and established newsrooms/trade publications with published editorial standards.

Any link whose domain is not in ALLOWED_DOMAINS is dropped, so adding a feed
from an unlisted outlet will not leak into the digest by accident.
"""

from urllib.parse import quote_plus


def google_news(query: str) -> str:
    """AP and Reuters no longer publish public RSS feeds. A Google News search
    restricted with `site:` returns only their articles (we re-check the
    original outlet domain on every item before it is used)."""
    return (
        "https://news.google.com/rss/search?q="
        + quote_plus(f"{query} when:1d")
        + "&hl=en-US&gl=US&ceid=US:en"
    )


ALLOWED_DOMAINS = {
    "apnews.com": "AP",
    "reuters.com": "Reuters",
    "pbs.org": "PBS NewsHour",
    "npr.org": "NPR",
    "bbc.com": "BBC",
    "bbc.co.uk": "BBC",
    "nytimes.com": "The New York Times",
    "arstechnica.com": "Ars Technica",
    "technologyreview.com": "MIT Technology Review",
    "theverge.com": "The Verge",
    "vogue.com": "Vogue",
    "wwd.com": "WWD",
    "businessoffashion.com": "The Business of Fashion",
    "gothamist.com": "Gothamist (WNYC)",
    "thecity.nyc": "THE CITY",
}

CATEGORIES = {
    "world": {
        "label": "World News",
        "focus": "the most significant international and U.S. national news stories",
        "feeds": [
            google_news("site:apnews.com world"),
            google_news("site:reuters.com world"),
            "https://www.pbs.org/newshour/feeds/rss/world",
            "https://feeds.npr.org/1004/rss.xml",
            "https://feeds.bbci.co.uk/news/world/rss.xml",
        ],
    },
    "tech": {
        "label": "Tech & AI",
        "focus": "technology news, with a strong emphasis on artificial intelligence "
                 "(AI models, companies, policy, research, and industry impact)",
        "feeds": [
            google_news("site:apnews.com artificial intelligence"),
            google_news("site:reuters.com technology AI"),
            "https://feeds.npr.org/1019/rss.xml",
            "https://arstechnica.com/ai/feed/",
            "https://www.technologyreview.com/topic/artificial-intelligence/feed",
            "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
        ],
    },
    "fashion": {
        "label": "Fashion",
        "focus": "fashion industry news: designers, brands, runway shows, retail, and trends",
        "feeds": [
            "https://rss.nytimes.com/services/xml/rss/nyt/FashionandStyle.xml",
            "https://www.vogue.com/feed/rss",
            "https://wwd.com/feed/",
            google_news("site:businessoffashion.com"),
            google_news("site:apnews.com fashion"),
        ],
    },
    "nyc": {
        "label": "NYC Happenings",
        "focus": "what is happening in New York City: local news that affects residents, "
                 "plus notable events, openings, and culture",
        "feeds": [
            "https://rss.nytimes.com/services/xml/rss/nyt/NYRegion.xml",
            "https://gothamist.com/feed",
            "https://www.thecity.nyc/feed/",
            google_news('site:apnews.com "New York City"'),
        ],
    },
}
