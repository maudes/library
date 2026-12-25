"""All settings that depend on your Notion database live here.

If you rename a column in Notion, change it here — nowhere else.
"""

# --- Notion column names -----------------------------------------------------
# Left: the name the code uses.  Right: the column name in your Notion database.
# Set a value to None if that column doesn't exist; the site will show "—".
PROPERTIES = {
    "title": "Main Title",
    "second_title": "/2nd Title",
    "author": "作者 | Arthur",
    "rating": "Rating",
    "genre": "Genre",
    "year": "Year",                      # the year you FINISHED the book
    "summary": "Summary | 朕．批閱",
    "isbn": "ISBN",                      # optional; overrides automatic lookup
    "cover_url": "Cover URL",            # optional; overrides automatic lookup
    "status": "朕已閱",                   # reading status; only STATUS_DONE books are listed
}

# Only books whose status is one of these appear on the site. Books marked
# 預計讀 (to read), 正在讀 (reading), or with no status are left out until you
# mark them Done. If the status column doesn't exist in Notion at all, every
# book is listed (with a build warning). Set to [] to turn the rule off.
STATUS_DONE = ["Done"]

# Column giving the order you read the books in (a Date or "Created time"
# column). Used to break rating ties (read earlier ranks higher) and for the
# list's "Reading order" sorts. It is NOT shown on the site: for books entered
# later, its year can differ from the Year column. Set to None to turn off.
DATE_PROPERTY = "Date"

# Fields a row must have. Rows missing any of these are skipped with a warning.
REQUIRED = ["title", "author", "genre", "year"]

# --- Genres ------------------------------------------------------------------
# Notion select value  ->  label shown on the site.
GENRE_MAP = {
    "Fiction": "Fiction",
    "Non-fiction": "Non-fiction",
    "Tool books": "Tool",
    "Fast-food type": "Fast-food",
}
FAST_FOOD = "Fast-food"
# Genres that count in statistics, in the order they appear in the pie chart.
STAT_GENRES = ["Fiction", "Non-fiction", "Tool"]
# All genres, in the order they appear in the list filter.
ALL_GENRES = STAT_GENRES + [FAST_FOOD]

# Google Analytics (same property as the blog on this domain). Tracking only
# runs on SITE_HOSTNAME, so local previews (localhost) never count as visits.
# Set GA_MEASUREMENT_ID = None to turn analytics off.
GA_MEASUREMENT_ID = "G-BHN5D0SF9L"
SITE_HOSTNAME = "maudes.github.io"

# Colour palettes visitors can shuffle between (the header button).
# "current" is the default; each other name needs a matching
# :root[data-palette="..."] block in static/style.css.
PALETTES = ["current", "lemons", "idea", "autumn"]

# The reading list's "80%+" filter shows books rated at least this much.
HIGH_RATING = 80

# --- Cover / ISBN lookup -----------------------------------------------------
# Other names for an author: used both to SEARCH (e.g. "落日 湊かなえ" finds
# the Japanese edition, "落日 湊佳苗" doesn't) and to accept matches. Needed
# when Notion has the Chinese name but editions list the English/Japanese one.
AUTHOR_ALIASES = {
    "伍綺詩": ["Celeste Ng"],
    "愛蓮娜．厄克特": ["Alaina Urquhart"],
    "譽田哲也": ["誉田哲也", "Tetsuya Honda"],
    "湊佳苗": ["湊かなえ", "Kanae Minato"],   # Japanese editions write her name in kana
}

# Hand-picked cover images, by Main Title exactly as in Notion. These win over
# automatic lookup (like a "Cover URL" column in Notion would). The image is
# downloaded once into static/covers/, so the link only needs to work once.
COVER_OVERRIDES = {
    "落日": "https://cdn.readmoo.com/cover/jg/nejjreo_460x580.jpg?v=1609989061",
    "小碎肉末": "https://cdn.readmoo.com/cover/fg/8fckmf9_460x580.jpg?v=1750319278",
    "噓噓、嗯嗯、屁屁": "https://cdn.readmoo.com/social/cover/bb/gi7ckgf_460x580.jpg",
    "成為怪物以前": "https://cdn.readmoo.com/cover/in/ckgfpko_460x580.jpg?v=1698216809",
    "最後的信仰；新聞倫理十二講": "https://m.media-amazon.com/images/S/compressed.photo.goodreads.com/books/1721398859i/216649178.jpg",
    "死亡祭儀": "https://cdn.readmoo.com/social/cover/pt/highuth_460x580.jpg",
    "鱷魚手記": "https://cdn.readmoo.com/cover/64/232bg19_460x580.jpg?v=1751015973",
    "我們沒有秘密": "https://m.media-amazon.com/images/S/compressed.photo.goodreads.com/books/1599446684i/55235942.jpg",
    "願你安息": "https://cdn.readmoo.com/cover/bg/d6lekcg_460x580.jpg",
    "運動博弈與彩券莊家不說的遊戲規則": "https://m.media-amazon.com/images/S/compressed.photo.goodreads.com/books/1525532987i/40041465.jpg",
    "巷仔口的社會學": "https://cdn.readmoo.com/cover/64/bbbcg41_460x580.jpg?v=0",
    "折傘的女人": "https://s2.eslite.com/unsafe/fit-in/x1200/filters:format(webp)/s.eslite.com/Upload/Product/201708/o/636390739856892500.jpg",
    "七層足印--李鄭屋徙置區口述歷史": "https://nrapp-prd.oss-cn-hongkong.aliyuncs.com/prod/9789620441721/9789620441721_bc_01.jpg?x-oss-process=image/resize,w_1480/quality,Q_80",
    "橫山家之味": "https://s2.eslite.com/unsafe/fit-in/x1200/filters:format(webp)/s.eslite.com/upload/product/o/2680409905007/ec301404.jpg",
    "再生": "https://s2.eslite.com/unsafe/fit-in/x1200/filters:format(webp)/s.eslite.com/b2b/vendor/es2448858502_ni20260429161806821/main1_230213_665839.jpg",
    "素食者": "https://covers.openlibrary.org/b/isbn/9780553448184-L.jpg",
    "台灣地方政治讀本": "https://s2.eslite.com/unsafe/fit-in/x1200/smart/filters:sharpen(sigma):format(webp)/s.eslite.com/b2b/newItem/2026/09/30/8141_134043845_582_mainCoverImage1.jpg",
}

# "Not found" results are cached; retry them after this many days.
RETRY_NOT_FOUND_DAYS = 30
HTTP_TIMEOUT_SECONDS = 10
USER_AGENT = "MaudesLibrary/1.0 (+https://github.com/maudes/library)"

# --- Doodles -----------------------------------------------------------------
# Each series is (folder, title, blurb, columns on wide screens) and a folder of images in static/doodles/<folder>/. Images show in
# file-name order (day-08.jpg, day-09-1.jpg, day-09-2.jpg ...). A file named
# day-<n>[-<k>] gets the caption "Day n"; any other name is the caption itself (hyphens become spaces).
DOODLE_SERIES = [
    ("shaonu-momete", "少女摩門特", "Those moments we shared", 5),
    ("30-days-challenge", "30 Days Challenge", "Sparkles of daily life", 4),
]

# --- Reading taste page (/taste/) ---------------------------------------------
# Topic genres, in the order they're listed in data/genres.yml. This is a
# different thing from the Notion "Genre" column (Fiction / Non-fiction / ...).
TASTE_GENRES = [
    "Police procedural", "Psychological thriller", "Classic mystery", "Literary fiction", "Fantasy & sci-fi", "Gender studies",
    "Society & politics", "History & anthropology", "Psychology & philosophy", "Memoir & biography", "Science & tools",
]
# Used only to SUGGEST a genre for a book that has none yet (a best-effort guess;
# you still add the title to data/genres.yml yourself). A book's title, second
# title and summary are searched for these words; the genre with most hits wins.
TASTE_GENRE_HINTS = {
    "Police procedural": ["警探", "刑警", "警察", "警局", "探員", "法醫", "側寫", "FBI", "detective", "profiler"],
    "Psychological thriller": ["心理懸疑", "心理驚悚", "催眠", "精神科", "失憶", "妄想", "psychological"],
    "Classic mystery": ["推理", "本格", "密室", "名偵探", "古典", "locked room", "whodunit"],
    "Literary fiction": ["文學獎", "文學", "literary"],
    "Fantasy & sci-fi": ["奇幻", "科幻", "魔法", "fantasy", "sci-fi"],
    "Gender studies": ["女性主義", "性別", "feminis", "gender"],
    "Society & politics": ["政治", "民主", "社會學", "politic"],
    "History & anthropology": ["歷史", "人類學", "anthropolog", "history"],
    "Psychology & philosophy": ["哲學", "心理學", "philosoph"],
    "Memoir & biography": ["回憶錄", "傳記", "自傳", "memoir", "biography"],
    "Science & tools": ["工具", "方法", "科學", "tool"],
}
# The Notion "Genre" values that point straight at one taste genre.
TASTE_GENRE_FOR_NOTION = {"Tool": "Science & tools"}

TASTE_TOP_GENRES = 5     # genres in the ratio chart; the rest become "其他"
TASTE_TOP_BOOKS = 10     # favourites shown
TASTE_PICKS = 9          # "read next" suggestions (a 3 x 3 grid)
TASTE_MAX_PER_GENRE = 3    # at most this many books of one genre per set
TASTE_MAX_CHINESE = 1    # at most this many Chinese-language books per set (about 10%)
TASTE_CHINESE_WEIGHT = 0.5   # and they are drawn half as often as other books
TASTE_IMPRESS_MARGIN = 5   # "Impress me" genres must average this many points above your overall average
TASTE_MIN_RATED = 3      # a genre needs this many rated books to be called "highest rated"
