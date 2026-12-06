"""Build the site.

    python build.py                    # read Notion (needs .env), look up covers, write site/
    python build.py --csv export.csv   # use a Notion CSV export instead of the API
    python build.py --offline          # no cover/ISBN lookups; only use the cache
"""

import argparse
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from src.enrich import enrich
from src.posts import load_posts
from src.notion_source import capitalize_titles, load_from_csv, load_from_notion
from src.render import render
from src.stats import build_stats
from src.taste import build_taste, drop_read, genre_gaps, load_genres, load_pool, load_tbr, write_genre_gaps

ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Maude's Library into site/")
    parser.add_argument("--csv", help="read books from a Notion CSV export instead of the API")
    parser.add_argument("--offline", action="store_true", help="skip cover/ISBN lookups (use cache only)")
    parser.add_argument("--out", default=str(ROOT / "site"), help="output folder (default: site/)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    # Hide per-request noise from the HTTP libraries.
    for noisy in ("httpx", "urllib3", "notion_client"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    log = logging.getLogger("build")

    load_dotenv(ROOT / ".env")

    if args.csv:
        books = load_from_csv(args.csv)
    else:
        token = os.environ.get("NOTION_TOKEN")
        database_id = os.environ.get("NOTION_DATABASE_ID")
        if not token or not database_id:
            log.error("NOTION_TOKEN and NOTION_DATABASE_ID must be set (in .env locally, or GitHub Secrets).")
            return 1
        books = load_from_notion(token, database_id)
    log.info("Loaded %d books", len(books))

    # Books for the taste page (to-read, recommendations) get covers through the
    # same lookup, so they must be in the same enrich() call (it prunes the cache).
    tbr = drop_read(load_tbr(ROOT / "data" / "tbr.yml"), books)  # books you've read leave the to-read list
    pool = load_pool(ROOT / "data" / "picks.yml")
    shelf_books = [s.book for s in tbr + pool]

    # CSV rows have different ids from Notion pages, so never prune the
    # (Notion-keyed) cache during a CSV build.
    enrich(books + shelf_books, api_key=os.environ.get("GOOGLE_BOOKS_API_KEY", ""),
           offline=args.offline, prune=not args.csv)
    capitalize_titles(books)  # display only; must run after enrich (see its docstring)
    stats = build_stats(books)
    genre_of = load_genres(ROOT / "data" / "genres.yml", books)
    if not args.csv:  # a CSV preview has different books; don't overwrite the real report
        write_genre_gaps(ROOT / "data" / "cache" / "genre_gaps.json", genre_gaps(books, genre_of))
    taste = build_taste(books, stats["all_time"], genre_of, tbr, pool)
    posts = load_posts(ROOT / "posts")
    log.info("Loaded %d posts", len(posts))
    render(books, stats, Path(args.out), posts=posts, taste=taste)
    log.info("Site written to %s", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
