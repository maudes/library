"""Fill in missing ISBNs and covers from Google Books, then Open Library.

Rules:
- ISBN / Cover URL typed in Notion always win; no lookup for those.
- Results (including "not found") are cached in data/cache/books.json,
  keyed by Notion page id, so each book is looked up once.
- "Not found" is retried after config.RETRY_NOT_FOUND_DAYS days.
- If the title/author in Notion changes, the cached result is discarded.
- Network errors never fail the build; the book just shows the placeholder.
- Covers are downloaded into static/covers/ (no hotlinking).
"""

import json
import logging
import re
import time
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import requests

import config
from src.book import Book

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
CACHE_FILE = ROOT / "data" / "cache" / "books.json"
# Bump when the matching rules improve, so books without a cover are retried.
CACHE_VERSION = 7
COVERS_DIR = ROOT / "static" / "covers"

_session = requests.Session()
_session.headers["User-Agent"] = config.USER_AGENT


class LookupError_(Exception):
    """A source could not be reached (as opposed to "reached, but no match")."""


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

def _latin_share(text: str) -> float:
    """Fraction of the letters in `text` that are Latin (a–z, with accents)."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    latin = sum(1 for c in letters if unicodedata.normalize("NFD", c)[0].isascii())
    return latin / len(letters)


def is_english(text: str) -> bool:
    """True when most letters are Latin (so "1Q84（1）" or "AI 時代" don't count)."""
    return _latin_share(text) > 0.5


def _norm(text: str) -> str:
    """Lower-case, accents removed, punctuation and spaces removed."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if c.isalnum() and not unicodedata.combining(c))


def _title_core(text: str) -> str:
    """Title without subtitle, edition tag, series number or leading article:
    "Sapiens: A Brief…" -> "sapiens", "少年來了【新裝紀念版】" -> "少年來了",
    "The Black Book" -> "blackbook"."""
    # 【…】 is how Taiwanese listings add edition and marketing tags after the title.
    text = re.split(r"[:：(（【—–]| - ", text)[0]
    # Descriptors some editions add: "Crying in H Mart, A Memoir", "Vanish: A Novel"
    text = re.sub(r",?\s+(a|an)\s+(novel|memoir|thriller|mystery|novella)\b.*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^\s*(the|a|an)\s+", "", text, flags=re.IGNORECASE)
    return _norm(text)


def _author_tokens(text: str) -> set[str]:
    """Latin words (2+ letters) and individual CJK/Hangul characters of a name.

    Handles mixed forms like "石黑一雄(Kazuo Ishiguro)" -> {石,黑,一,雄,kazuo,ishiguro}.
    Single letters (initials like "S.") are skipped.
    """
    text = unicodedata.normalize("NFKC", text).replace("等", " ")
    ascii_text = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    words = {w for w in re.findall(r"[a-z]+", ascii_text) if len(w) > 1}
    chars = set(re.findall(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", text))
    return words | chars


def _alias_list(author: str) -> list[str]:
    """Other names for this author from config.AUTHOR_ALIASES."""
    names = []
    for name, aliases in config.AUTHOR_ALIASES.items():
        if name in author:
            names += [aliases] if isinstance(aliases, str) else list(aliases)
    return names


def _aliases(author: str) -> str:
    """The author plus all their alias names, as one string for authors_match."""
    return " ".join([author] + _alias_list(author))


def authors_match(ours: str, theirs: list[str]) -> bool:
    mine = _author_tokens(ours)
    other = set().union(*(_author_tokens(a) for a in theirs)) if theirs else set()
    shared = mine & other
    # Latin names: one shared surname/given-name word is enough.
    # CJK names: need two shared characters (a single common character is too weak).
    return any(len(t) > 1 for t in shared) or len(shared) >= 2


def titles_match(ours: str, theirs: str) -> bool:
    """Main titles (before any ":" subtitle, without "A Novel"/"A Memoir") must be identical.

    Substring matching is too loose: "Sapiens" would match "Summary of Sapiens".
    """
    a, b = _title_core(ours), _title_core(theirs)
    return bool(a) and a == b


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------

def _get_json(url: str, params: dict) -> dict:
    try:
        resp = _session.get(url, params=params, timeout=config.HTTP_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        raise LookupError_(str(exc)) from exc
    if resp.status_code != 200:
        raise LookupError_(f"HTTP {resp.status_code} from {url}")
    time.sleep(0.3)  # be polite to free APIs
    return resp.json()


def _pick_isbn13(isbns: list[str]) -> str:
    clean = [re.sub(r"[^0-9X]", "", i) for i in isbns]
    for i in clean:
        if len(i) == 13 and i[:3] in ("978", "979"):
            return i
    return ""


def search_google(title: str, author: str, api_key: str = "") -> list[dict]:
    # Plain keywords: Google's intitle:/inauthor: operators currently return
    # nothing. Results are checked by title and author in find_match anyway.
    q = f"{title} {author}".strip()
    params = {"q": q, "maxResults": 10, "printType": "books"}
    if api_key:
        params["key"] = api_key
    data = _get_json("https://www.googleapis.com/books/v1/volumes", params)
    results = []
    for item in data.get("items", []):
        info = item.get("volumeInfo", {})
        isbns = [x.get("identifier", "") for x in info.get("industryIdentifiers", [])
                 if x.get("type") == "ISBN_13"]
        image = (info.get("imageLinks") or {}).get("thumbnail", "")
        if image:
            # https, and a larger rendition than the default thumbnail
            image = image.replace("http://", "https://").replace("&edge=curl", "")
        results.append({
            "title": info.get("title", ""),   # main title only; "subtitle" is separate
            "authors": info.get("authors", []),
            "isbn": _pick_isbn13(isbns),
            "cover": image,
            "source": "google",
        })
    return results


def search_open_library(title: str, author: str) -> list[dict]:
    params = {"title": title, "limit": 5, "fields": "title,author_name,isbn,cover_i"}
    if author:
        params["author"] = author
    data = _get_json("https://openlibrary.org/search.json", params)
    results = []
    for doc in data.get("docs", []):
        cover = f"https://covers.openlibrary.org/b/id/{doc['cover_i']}-L.jpg" if doc.get("cover_i") else ""
        results.append({
            "title": doc.get("title", ""),
            "authors": doc.get("author_name", []),
            "isbn": _pick_isbn13(doc.get("isbn", [])),
            "cover": cover,
            "source": "openlibrary",
        })
    return results


# ---------------------------------------------------------------------------
# Choosing the right result
# ---------------------------------------------------------------------------

def search_plans(book: Book) -> list[str]:
    """Titles to search for, in order (always together with the author).

    The Main Title first (for Chinese titles this finds the edition you
    actually read), then the second title (English / Japanese original).

    A result must match BOTH title and author. Title-only matches were tried
    and rejected: common titles (e.g. "Never Let Me Go") collide with other
    books, and a wrong cover is worse than the placeholder. For books that
    aren't found, fill in ISBN / Cover URL in Notion.
    """
    titles = [book.title]
    # Any different second title: the English original, or the Japanese /
    # Korean original title (e.g. 砂の器 for 砂之器), which finds that edition.
    if book.second_title and book.second_title != book.title:
        titles.append(book.second_title)
    return titles


def find_match(book: Book, api_key: str = "") -> dict | None:
    """Return the best result, or None if every source answered "no match".

    Raises LookupError_ if a source failed and nothing was found, so the
    caller can avoid caching a false "not found".
    """
    failed = False
    best = None   # first match found: its ISBN is the edition you read
    # Names we accept for this author. Grows when a confirmed match lists the
    # author in another script, e.g. "石黑一雄(Kazuo Ishiguro)", so the English
    # edition can then be matched too.
    known_author = _aliases(book.author)
    titles = search_plans(book)
    for search in (lambda t, a: search_google(t, a, api_key), search_open_library):
        source_down = False
        for title in titles:
            # Query with the author first. If that finds nothing usable, query
            # the title alone: a Chinese author name in the query can bury the
            # Japanese/English edition. Every result is still checked below.
            for query_author in (book.author, *_alias_list(book.author), ""):
                try:
                    results = search(title, query_author)
                except LookupError_ as exc:
                    log.info("Lookup failed for %r: %s", book.title, exc)
                    failed = source_down = True
                    break
                found_here = False
                for r in results:
                    # The result may be any of the book's titles (e.g. searching
                    # the English title can return the Chinese edition).
                    if not (any(titles_match(t, r["title"]) for t in titles)
                            and authors_match(known_author, r["authors"])):
                        continue
                    found_here = True
                    known_author += " " + " ".join(r["authors"])
                    if best is None:
                        best = dict(r)
                    if best.get("cover"):
                        return best
                    if r.get("cover"):
                        # Compromise: the edition you read has no cover image, so use
                        # the cover of another matching edition (usually the original).
                        # Keep the first ISBN.
                        best["cover"] = r["cover"]
                        best["cover_from_other_edition"] = True
                        return best
                if found_here or not query_author:
                    break
            if source_down:
                break  # this source is down; try the next source
    if best is None and failed:
        raise LookupError_("one or more sources unavailable")
    return best


# ---------------------------------------------------------------------------
# Covers
# ---------------------------------------------------------------------------

def _safe_name(book_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "", book_id)


def download_cover(url: str, book_id: str) -> str:
    """Save an image to static/covers/; return its path relative to static/ ("" on failure)."""
    try:
        resp = _session.get(url, timeout=config.HTTP_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        log.info("Cover download failed for %s: %s", book_id, exc)
        return ""
    kind = resp.headers.get("Content-Type", "")
    # Tiny images are "no cover available" placeholders from the APIs.
    if resp.status_code != 200 or not kind.startswith("image/") or len(resp.content) < 2000:
        return ""
    ext = image_extension(resp.content)
    if not ext:
        return ""  # not an image we recognise
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    for old in COVERS_DIR.glob(_safe_name(book_id) + ".*"):
        old.unlink()  # drop a previous cover saved under another extension
    name = _safe_name(book_id) + ext
    (COVERS_DIR / name).write_bytes(resp.content)
    return f"covers/{name}"


def image_extension(data: bytes) -> str:
    """File extension from the image's own bytes ("" if not an image).

    Websites sometimes send the wrong Content-Type (e.g. WebP labelled as
    JPEG), so the file's signature decides.
    """
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    return ""


def _openlibrary_cover_by_isbn(isbn: str) -> str:
    # ?default=false makes Open Library return 404 instead of a blank image
    return f"https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false"


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def load_cache() -> dict:
    if CACHE_FILE.exists():
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    return {}


def save_cache(cache: dict) -> None:
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8")


def _signature(book: Book) -> str:
    """Changes when the fields used for the lookup change in Notion."""
    return "|".join([book.title, book.second_title, book.author, book.isbn, book.cover_url])


def _cover_exists(path: str) -> bool:
    return bool(path) and (COVERS_DIR.parent / path).exists()


def enrich(books: list[Book], api_key: str = "", today: date | None = None,
           offline: bool = False, prune: bool = True) -> None:
    """Fill book.isbn and book.cover in place, using and updating the cache.

    offline=True only uses what's already cached (no network at all).
    prune=True removes cache entries and cover files for books that are no
    longer in Notion. Turn it off for CSV builds, whose ids differ from Notion's.
    """
    today = today or date.today()
    cache = load_cache()
    stats = {"cached": 0, "looked_up": 0, "found": 0, "not_found": 0, "errors": 0}

    # Hand-picked covers from config.py act like a "Cover URL" typed in Notion.
    # (Part of the cache signature, so changing a link re-downloads the image.)
    titles = {b.title for b in books}
    for title in config.COVER_OVERRIDES:
        if title not in titles:
            log.warning("COVER_OVERRIDES: no book titled %r (check the title in Notion)", title)
    for book in books:
        if not book.cover_url and book.title in config.COVER_OVERRIDES:
            book.cover_url = config.COVER_OVERRIDES[book.title]

    for book in books:
        entry = cache.get(book.id)
        sig = _signature(book)
        fresh = (
            entry is not None
            and entry.get("signature") == sig
            # Books without a cover are looked up once more after the v2
            # matching fix (subtitles, leading "The", other-edition covers).
            and (entry.get("cover") or entry.get("v", 1) >= CACHE_VERSION)
            and (entry.get("cover") == "" or _cover_exists(entry.get("cover", "")))
            and not (
                entry.get("status") == "not_found"
                and date.fromisoformat(entry["checked"]) + timedelta(days=config.RETRY_NOT_FOUND_DAYS) <= today
            )
        )

        if not fresh and not offline:
            entry = _lookup(book, api_key, sig, today, stats)
            if entry is not None:
                cache[book.id] = entry
            # Save progress regularly so an interrupted build keeps its work.
            if stats["looked_up"] % 10 == 0:
                save_cache(cache)
        elif fresh:
            stats["cached"] += 1

        if entry:
            book.isbn = book.isbn or entry.get("isbn", "")
            book.cover = entry.get("cover", "") if _cover_exists(entry.get("cover", "")) else ""

    if prune:
        # Drop cache entries and covers for books that no longer exist in Notion.
        live = {b.id for b in books}
        for stale in [k for k in cache if k not in live]:
            del cache[stale]
        used = {Path(e.get("cover", "")).name for e in cache.values() if e.get("cover")}
        if COVERS_DIR.exists():
            for f in COVERS_DIR.iterdir():
                if f.name != ".gitkeep" and f.name not in used:
                    f.unlink()

    save_cache(cache)
    log.info("Covers/ISBN: %s", ", ".join(f"{k}={v}" for k, v in stats.items()))


def _lookup(book: Book, api_key: str, sig: str, today: date, stats: dict) -> dict | None:
    """Look one book up. Returns a cache entry, or None if we should retry next build."""
    stats["looked_up"] += 1
    entry = {"signature": sig, "checked": today.isoformat(), "isbn": "", "cover": "", "source": "",
             "v": CACHE_VERSION}

    match = None
    # Only search when Notion didn't already give us both values.
    if not (book.isbn and book.cover_url):
        try:
            match = find_match(book, api_key)
        except LookupError_:
            stats["errors"] += 1
            if not book.isbn and not book.cover_url:
                return None  # sources were down; don't cache a false "not found"

    isbn = book.isbn or (match or {}).get("isbn", "")
    cover_candidates = [book.cover_url, (match or {}).get("cover", "")]
    if isbn:
        cover_candidates.append(_openlibrary_cover_by_isbn(isbn))

    cover = ""
    for url in filter(None, cover_candidates):
        cover = download_cover(url, book.id)
        if cover:
            break

    entry.update(isbn=isbn if not book.isbn else "", cover=cover,
                 source=(match or {}).get("source", "notion" if book.isbn or book.cover_url else ""))
    # Note covers taken from another edition (e.g. the English original), so
    # they're easy to find later in the cache.
    if cover and (match or {}).get("cover_from_other_edition") and not book.cover_url:
        entry["cover_from_other_edition"] = True
    entry["status"] = "found" if (isbn or cover) else "not_found"
    stats["found" if entry["status"] == "found" else "not_found"] += 1
    return entry
