"""Numbers and lists for the "Reading taste" page.

Everything is computed here at build time, like src/stats.py. Two small
hand-edited files feed it:
  data/genres.yml  topic genre of each book you've read
  data/picks.yml   pool of acclaimed books "read next" is chosen from
"""

import hashlib
import json
import logging
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml

import config
from src.book import Book
from src.stats import counts_in_stats

log = logging.getLogger(__name__)


def title_id(title: str) -> str:
    """Case, width and spacing don't matter when matching titles by hand."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", title)).strip().casefold()


# ---------------------------------------------------------------------------
# Genres of the books you've read
# ---------------------------------------------------------------------------

def load_genres(path: Path, books: list[Book]) -> dict[str, str]:
    """{book id: taste genre}. Warns about typos and untagged books; never fails."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    by_title = {}
    for b in books:
        for t in (b.title, b.second_title):
            if t:
                by_title.setdefault(title_id(t), b)
    result: dict[str, str] = {}
    for genre, titles in (data or {}).items():
        if genre not in config.TASTE_GENRES:
            log.warning("genres.yml: %r is not in TASTE_GENRES (config.py)", genre)
            continue
        for title in titles or []:
            book = by_title.get(title_id(str(title)))
            if book is None:
                log.warning("genres.yml: no book titled %r", title)
            elif book.id in result:
                log.warning("genres.yml: %r is listed twice", title)
            else:
                result[book.id] = genre
    for gap in genre_gaps(books, result):
        hint = (f" Suggested: {gap['suggested']} ({gap['reason']})." if gap["suggested"]
                else " No suggestion: pick one from TASTE_GENRES in config.py.")
        log.warning("genres.yml: %r has no genre yet (not counted on the taste page).%s", gap["title"], hint)
    return result


# ---------------------------------------------------------------------------
# Books with no genre yet: find them and suggest one
# ---------------------------------------------------------------------------

def _author_parts(author: str) -> set[str]:
    """"Louis Rosenfeld/ Peter Morville" -> {"louis rosenfeld", "peter morville"}."""
    return {title_id(p) for p in re.split(r"[/、,&]", author) if p.strip()}


def suggest_genre(book: Book, books: list[Book], genre_of: dict[str, str]) -> tuple[str, str] | None:
    """Best guess of a taste genre for `book`, as (genre, why). None if there's nothing to go on.

    In order of trust:
      1. the same author's other books that already have a genre,
      2. words in the title / second title / summary (config.TASTE_GENRE_HINTS),
      3. a Notion genre that points at one taste genre (config.TASTE_GENRE_FOR_NOTION),
      4. the genre most of your other books of the same Notion genre have.
    """
    order = config.TASTE_GENRES.index   # ties go to the genre listed first

    mine = _author_parts(book.author)
    votes: Counter = Counter()
    example: dict[str, str] = {}
    for other in books:
        if other.id != book.id and other.id in genre_of and mine & _author_parts(other.author):
            votes[genre_of[other.id]] += 1
            example.setdefault(genre_of[other.id], other.title)
    if votes:
        best = max(votes, key=lambda g: (votes[g], -order(g)))
        return best, f"same author as '{example[best]}'"

    text = title_id(" ".join([book.title, book.second_title, book.summary]))
    hits = {g: [k for k in words if title_id(k) in text] for g, words in config.TASTE_GENRE_HINTS.items()}
    hits = {g: found for g, found in hits.items() if found}
    if hits:
        best = max(hits, key=lambda g: (len(hits[g]), -order(g)))
        return best, f"mentions '{hits[best][0]}'"

    direct = config.TASTE_GENRE_FOR_NOTION.get(book.genre)
    if direct:
        return direct, f"marked {book.genre} in Notion"

    same = Counter(genre_of[o.id] for o in books
                   if o.id != book.id and o.id in genre_of and o.genre == book.genre)
    if same:
        best = max(same, key=lambda g: (same[g], -order(g)))
        return best, f"low confidence: your most common {book.genre} genre"
    return None


def genre_gaps(books: list[Book], genre_of: dict[str, str]) -> list[dict]:
    """Counted books with no genre yet, each with a suggestion (Fast-food needs none)."""
    gaps = []
    for b in books:
        if counts_in_stats(b) and b.id not in genre_of:
            guess = suggest_genre(b, books, genre_of)
            gaps.append({"title": b.title, "author": b.author,
                         "suggested": guess[0] if guess else None, "reason": guess[1] if guess else ""})
    return gaps


def write_genre_gaps(path: Path, gaps: list[dict]) -> None:
    """Save the gaps for scripts/check_genres.py (a build output, like the cover cache)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    gaps = sorted(gaps, key=lambda g: title_id(g["title"]))
    path.write_text(json.dumps(gaps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _round_shares(counts: list[int]) -> list[int]:
    """Whole percentages that add up to 100 (largest-remainder method)."""
    total = sum(counts)
    if not total:
        return [0] * len(counts)
    exact = [c * 100 / total for c in counts]
    floors = [int(x) for x in exact]
    order = sorted(range(len(counts)), key=lambda i: exact[i] - floors[i], reverse=True)
    for i in order[:100 - sum(floors)]:
        floors[i] += 1
    return floors


def genre_summary(books: list[Book], genre_of: dict[str, str]) -> dict:
    """Every genre's count and average rating, plus the top-N ratio rows.

    `top` rows (and a final "Other" row for everything else) have pct values that
    add up to 100 and start/end positions for the donut chart.
    """
    tagged = [b for b in books if counts_in_stats(b) and b.id in genre_of]
    rows = []
    for g in config.TASTE_GENRES:
        members = [b for b in tagged if genre_of[b.id] == g]
        rated = [b.rating for b in members if b.rating is not None]
        rows.append({
            "genre": g, "count": len(members), "rated": len(rated),
            "avg": round(sum(rated) / len(rated)) if rated else None,
        })
    rows = [r for r in rows if r["count"]]
    # More books first; ties keep the order of TASTE_GENRES (sort is stable).
    rows.sort(key=lambda r: -r["count"])

    top = rows[:config.TASTE_TOP_GENRES]
    rest = rows[config.TASTE_TOP_GENRES:]
    chart = [dict(r) for r in top]
    if rest:
        chart.append({"genre": "Other", "count": sum(r["count"] for r in rest), "avg": None, "other": True,
                      "genres": [r["genre"] for r in rest]})
    start = 0
    for r, pct in zip(chart, _round_shares([r["count"] for r in chart])):
        r["pct"], r["start"], r["end"] = pct, start, start + pct
        start += pct
    best = [r for r in rows if r["rated"] >= config.TASTE_MIN_RATED and r["avg"] is not None]
    all_rated = [b.rating for b in tagged if b.rating is not None]
    return {
        "avg": sum(all_rated) / len(all_rated) if all_rated else None,
        "total": len(tagged),
        "chart": chart,
        "all": rows,
        "top_genre": rows[0]["genre"] if rows else None,
        "best_genre": max(best, key=lambda r: (r["avg"], r["count"]))["genre"] if best else None,
        "best_genre_avg": max(best, key=lambda r: (r["avg"], r["count"]))["avg"] if best else None,
    }


# ---------------------------------------------------------------------------
# The "read next" pool
# ---------------------------------------------------------------------------

@dataclass
class ShelfBook:
    """A book that isn't in Notion (a recommendation)."""
    book: Book                       # gets its cover from src/enrich.py like any other book
    note: str = ""
    genre: str = ""
    sources: list[str] = field(default_factory=list)
    reason: str = ""
    shown: bool = False      # part of the first set of recommendations (the rest appear on shuffle)
    presets: list[str] = field(default_factory=list)   # which page presets can show it (see PRESETS)
    weight: float = 1.0      # how often it is drawn (data/feedback.yml: less / more)
    chinese: bool = False    # a Chinese-language book; the page keeps these to about 10% of a set


def _shelf_book(prefix: str, entry: dict) -> ShelfBook | None:
    title = str(entry.get("title") or "").strip()
    author = str(entry.get("author") or "").strip()
    if not title or not author:
        log.warning("%s: an entry needs both title and author: %r", prefix, entry)
        return None
    # A stable id (cache key and cover file name) that doesn't change when the list is reordered.
    uid = hashlib.sha1(f"{title}|{author}".encode()).hexdigest()[:16]
    book = Book(
        id=f"{prefix}-{uid}", title=title, author=author, genre="", year=0,
        second_title=str(entry.get("second_title") or "").strip(),
        isbn=re.sub(r"[^0-9Xx]", "", str(entry.get("isbn") or "")),
        cover_url=str(entry.get("cover_url") or "").strip(),
    )
    genre = str(entry.get("genre") or "").strip()
    if genre and genre not in config.TASTE_GENRES:
        log.warning("%s: %r has unknown genre %r", prefix, title, genre)
        genre = ""
    sources = entry.get("sources") or []
    return ShelfBook(book=book, note=str(entry.get("note") or "").strip(), genre=genre,
                     sources=[str(s) for s in sources])


def _load_shelf(path: Path, prefix: str) -> list[ShelfBook]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    items = [_shelf_book(prefix, e) for e in (data or []) if isinstance(e, dict)]
    return [i for i in items if i]


def load_pool(path: Path) -> list[ShelfBook]:
    return _load_shelf(path, "pick")


# The page's preset buttons. Each book is tagged with the presets it can appear in:
#   taste     genres you read most (your top TASTE_TOP_GENRES)
#   impress   genres you rate clearly highest: at least TASTE_MIN_RATED rated books,
#             average TASTE_IMPRESS_MARGIN points or more above your overall average
#   surprise  every other genre, so a step outside your usual reading. The pool is
#             hand-picked, so nothing in it is a book you'd never touch.
PRESETS = ("taste", "impress", "surprise")

# data/feedback.yml: what you thought of a recommended book, one line per book.
#   never  not shown at all (already read and didn't like it, or not interested)
#   less   drawn less often
#   more   drawn more often
def is_chinese(title: str) -> bool:
    """A Chinese-language title: has Han characters and no Japanese kana or Korean hangul."""
    has_han = any("\u4e00" <= c <= "\u9fff" for c in title)
    other = any("\u3040" <= c <= "\u30ff" or "\uac00" <= c <= "\ud7af" for c in title)
    return has_han and not other


FEEDBACK_WEIGHT = {"never": 0.0, "less": 0.3, "more": 2.0}


def load_feedback(path: Path) -> dict[str, float]:
    """title -> weight (0 means never show). Unknown words are ignored with a warning."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    out = {}
    for title, vote in (data or {}).items():
        word = str(vote).strip().lower()
        if word not in FEEDBACK_WEIGHT:
            log.warning("feedback.yml: %r has unknown vote %r (use never, less or more)", title, vote)
            continue
        out[title_id(str(title))] = FEEDBACK_WEIGHT[word]
    return out


def recommend(pool: list[ShelfBook], summary: dict, books: list[Book],
              n: int | None = None, feedback: dict[str, float] | None = None) -> list[ShelfBook]:
    """Every pool book that fits your taste, best first, each with a reason.

    score = how much you read the genre x how highly you rate it, plus a small
    bonus per list the book appears on. Books you've read are left out. Each
    book is tagged with its `presets`. The best n "taste" books are marked
    `shown` (the page's first set), keeping to TASTE_MAX_CHINESE Chinese-language
    books and TASTE_MAX_PER_GENRE of any one genre; the page's Shuffle button picks other combinations, drawing
    books with a higher `weight` more often (see data/feedback.yml).
    """
    n = config.TASTE_PICKS if n is None else n
    feedback = feedback or {}
    known = {title_id(t) for b in books for t in (b.title, b.second_title) if t}
    by_genre = {r["genre"]: r for r in summary["all"]}
    total = summary["total"] or 1

    scored = []
    for s in pool:
        if title_id(s.book.title) in known or (s.book.second_title and title_id(s.book.second_title) in known):
            continue
        s.weight = feedback.get(title_id(s.book.title), 1.0)
        s.chinese = is_chinese(s.book.title)
        if s.weight == 0:
            continue
        row = by_genre.get(s.genre)
        share = row["count"] / total if row else 0
        avg = (row["avg"] or 70) / 100 if row else 0.7
        if row:
            avg_text = f", {row['avg']}% on average" if row["avg"] is not None else ""
            s.reason = f"You've read {row['count']} in {s.genre}{avg_text}"
        else:
            s.reason = "Something outside your usual genres"
        if s.chinese:
            s.weight *= config.TASTE_CHINESE_WEIGHT
        scored.append(((share * avg + 0.04 * len(s.sources)) * s.weight, s))
    scored.sort(key=lambda t: -t[0])

    top = {r["genre"] for r in summary["all"][:config.TASTE_TOP_GENRES]}
    avg = summary.get("avg")
    loved = {r["genre"] for r in summary["all"]
             if avg is not None and r["rated"] >= config.TASTE_MIN_RATED and r["avg"] is not None and r["avg"] >= avg + config.TASTE_IMPRESS_MARGIN}
    for _, s in scored:
        s.presets = [p for p, ok in (("taste", s.genre in top), ("impress", s.genre in loved),
                                     ("surprise", s.genre not in top)) if ok]

    chosen = []
    for _, s in scored:
        if len(chosen) >= n:
            break
        if "taste" not in s.presets:
            continue
        if s.chinese and sum(c.chinese for c in chosen) >= config.TASTE_MAX_CHINESE:
            continue
        if sum(c.genre == s.genre for c in chosen) >= config.TASTE_MAX_PER_GENRE:
            continue
        chosen.append(s)
    for s in chosen:
        s.shown = True
    return [s for _, s in scored]


def build_taste(books: list[Book], all_time: dict, genre_of: dict[str, str],
                pool: list[ShelfBook], feedback: dict[str, float] | None = None) -> dict:
    """Everything templates/taste.html shows."""
    summary = genre_summary(books, genre_of)
    rated = [b for b in books if counts_in_stats(b) and b.rating is not None]
    loved = [b for b in rated if b.rating >= config.HIGH_RATING]
    return {
        "summary": summary,
        "loved": len(loved),                                    # rated HIGH_RATING or more
        "loved_pct": round(len(loved) * 100 / len(rated)) if rated else None,
        "loved_one_in": round(len(rated) / len(loved)) if loved else None,   # "about 1 in N rated books"
        "rated": len(rated),
        "genre_of": genre_of,
        "top_books": all_time["top10"],
        "total": all_time["total"],
        "avg_rating": all_time["avg_rating"],
        "picks": recommend(pool, summary, books, feedback=feedback),
        "picks_count": config.TASTE_PICKS,
        "max_chinese": config.TASTE_MAX_CHINESE,
        "max_per_genre": config.TASTE_MAX_PER_GENRE,
    }
