# Daily Brief

A daily news page with four tabs (World News, Tech & AI, Fashion, NYC Happenings). Each tab shows
the top 5 stories with a 2–3 sentence summary and links to the sources.

## Setup

```bash
git clone https://github.com/graceqa/daily-tea.git && cd daily-tea
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
ant auth login        # or: export ANTHROPIC_API_KEY=...
```

## Run

```bash
.venv/bin/python build.py --open     # AI-ranked and AI-summarized
.venv/bin/python build.py --no-ai    # no Claude: newest items + the outlet's own description
```

Output goes to `output/index.html`. A dated copy (`YYYY-MM-DD.html` / `.json`) is kept as an archive.

## Run it every morning (macOS, 7:00 AM)

Run `crontab -e` and add:

```
0 7 * * * cd /path/to/daily-tea && .venv/bin/python build.py >> output/build.log 2>&1
```

## How sources are controlled

- `sources.py` lists the feeds for each category and an **allowlist of outlet domains**. Any item
  from a domain that isn't on the allowlist is thrown away, even if a feed includes it.
- AP and Reuters no longer publish public RSS feeds. Their stories come from a Google News search
  limited to `site:apnews.com` / `site:reuters.com`. Each item's original outlet is checked against
  the allowlist, and the links go through a Google News redirect to the article.
- Claude chooses the top 5 from that day's articles (stories covered by several outlets rank
  higher) and writes summaries using **only** the headlines and descriptions it was given. It never
  supplies links. Every link on the page comes straight from a feed.
- To add or remove an outlet, edit `ALLOWED_DOMAINS` and the `feeds` lists in `sources.py`.

## Public hosting (GitHub Pages)

`.github/workflows/publish.yml` rebuilds the page twice a day (5 AM and 3 PM Eastern, adjusted for daylight saving time)
on GitHub's servers and publishes
it at `https://graceqa.github.io/daily-tea/`. One-time setup on github.com:

1. **Settings → Secrets and variables → Actions → New repository secret**: name it
   `ANTHROPIC_API_KEY` and paste an API key from the Claude Console. Without it the page still
   publishes, using each outlet's own descriptions.
2. **Settings → Pages → Build and deployment → Source**: choose **GitHub Actions**.
3. **Actions tab → "Build and publish daily brief" → Run workflow** to publish right away.

It also rebuilds on every push to `main`. GitHub may start scheduled runs a few minutes late.
