"""Checks on the real data/picks.yml and data/feedback.yml.

These can only catch mistakes in the shape of the data (missing fields, a tag too
long to fit on one line, a duplicate book, a feedback line naming a book that isn't
in the pool). Whether an award claim is TRUE can't be tested offline: check each new
or changed source against a web page first (see CLAUDE.md).
"""

from pathlib import Path

import yaml

import config
from src.taste import load_feedback, load_pool, title_id

DATA = Path(__file__).resolve().parent.parent / "data"
MAX_TAG = 30


def test_every_pick_has_title_author_genre_and_a_short_source():
    raw = yaml.safe_load((DATA / "picks.yml").read_text(encoding="utf-8"))
    for e in raw:
        assert e.get("title") and e.get("author"), e
        assert e.get("genre") in config.TASTE_GENRES, e
        assert e.get("sources"), f"{e['title']} needs at least one source"
        for src in e["sources"]:
            assert len(src) <= MAX_TAG, f"{e['title']}: source {src!r} is too long for one line"


def test_no_book_is_in_the_pool_twice():
    titles = [title_id(s.book.title) for s in load_pool(DATA / "picks.yml")]
    assert len(titles) == len(set(titles))


def test_feedback_lines_name_books_that_are_in_the_pool():
    pool = {title_id(s.book.title) for s in load_pool(DATA / "picks.yml")}
    for title in load_feedback(DATA / "feedback.yml"):
        assert title in pool, f"feedback.yml names {title!r}, which is not in picks.yml"
