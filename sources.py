"""Vetted news sources for the daily digest.

Only outlets with strong fact-checking / correction standards are used:
wire services (AP, Reuters), public broadcasters (PBS, NPR, BBC, WNYC/Gothamist),
and established newsrooms/trade publications with published editorial standards.

Any link whose domain is not in ALLOWED_DOMAINS is dropped, so adding a feed
from an unlisted outlet will not leak into the digest by accident.
"""

from urllib.parse import quote_plus


def google_news(query: str, days: int = 1) -> str:
    """AP and Reuters no longer publish public RSS feeds. A Google News search
    restricted with `site:` returns only their articles (we re-check the
    original outlet domain on every item before it is used)."""
    return (
        "https://news.google.com/rss/search?q="
        + quote_plus(f"{query} when:{days}d")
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
    "newyorker.com": "The New Yorker",
    "timeout.com": "Time Out New York",
    "donyc.com": "DoNYC",
}


def timeout_list(path: str) -> dict:
    """A Time Out 'things to do' list: one item per numbered heading."""
    return {"page": "https://www.timeout.com/newyork/" + path, "mode": "headings",
            "heading": "h3", "same_site": "timeout.com"}


def donyc(path: str) -> dict:
    """A DoNYC listings page: one item per event card (/events/YYYY/M/D/slug)."""
    return {"page": "https://donyc.com/" + path, "mode": "links",
            "link_pattern": r"donyc\.com/events/\d{4}/\d{1,2}/\d{1,2}/[^/?#]+"}

CATEGORIES = {
    "world": {
        "label": "World News",
        "short": "World",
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
        "short": "Tech & AI",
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
        "short": "Fashion",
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
        "short": "NYC",
        "max_age_hours": 96,  # openings and premieres are announced days ahead
        "focus": "the hottest new things to see and do in New York City right now",
        "guidance": (
            "This tab is a going-out guide, NOT a news section. Pick new and buzzy things "
            "people can actually attend in New York City: Broadway and Off-Broadway openings, "
            "new museum and gallery exhibitions, museum or venue openings, galas and benefits, "
            "concerts, dance and opera premieres, festivals, pop-ups, and notable restaurant or "
            "venue openings. Rank by how new, notable, and talked-about they are, and prefer "
            "things happening today through the next week or that just opened or were just "
            "announced. Items picked by Time Out or DoNYC editors are a strong signal. Skip "
            "routine club gigs, long-running shows that opened months ago (unless there is "
            "news about them), sports, and paid or sponsored listings. EXCLUDE "
            "crime, politics, government, transit, weather, real estate, and other local news, "
            "and exclude reviews of things that are not in New York City. When the input says "
            "where or when something happens, include the venue and dates in the summary."
        ),
        "feeds": [
            # Editors' picks: what to do this week / weekend
            timeout_list("things-to-do/things-to-do-in-new-york-this-week"),
            timeout_list("things-to-do/things-to-do-in-nyc-this-weekend"),
            donyc("best-concerts-events-new-york-city"),
            donyc("new-concerts-events-new-york-city"),  # just announced
            donyc("events/weekend"),
            # Openings and premieres from Time Out's news desk and arts critics
            {"page": "https://www.timeout.com/newyork/news", "mode": "links",
             "link_pattern": r"timeout\.com/newyork/news/[a-z0-9-]+-\d{6}/?$"},
            "https://rss.nytimes.com/services/xml/rss/nyt/Theater.xml",
            "https://rss.nytimes.com/services/xml/rss/nyt/ArtandDesign.xml",
            "https://rss.nytimes.com/services/xml/rss/nyt/Dance.xml",
            "https://rss.nytimes.com/services/xml/rss/nyt/Music.xml",
            google_news("site:newyorker.com goings on about town", days=4),
            google_news("site:gothamist.com (arts OR events OR opening OR museum OR theater)", days=4),
        ],
    },
}
