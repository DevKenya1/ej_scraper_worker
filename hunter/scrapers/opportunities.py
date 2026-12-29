"""
People publicly asking for a developer or consultant:
Hacker News "Freelancer? Seeking freelancer?" thread (official Algolia API).
"""
import re
from datetime import datetime, timezone
from html import unescape

from .common import http_get

HN_API = "https://hn.algolia.com/api/v1/search_by_date"
SCORE = 60
MAX_THREAD_AGE_DAYS = 45      # the thread is meant to be monthly
SEEKING_FREELANCER = re.compile(r"\bseeking (a )?freelancers?\b", re.I)

WANTED = re.compile(
    r"\b(websites?|web ?sites?|web developers?|web development|web apps?|shopify|wordpress|django|react(\.?js)?|"
    r"next\.?js|security audits?|penetration test(ing)?|chat ?bots?|consulting|consultants?)\b", re.I)
UNWANTED = re.compile(r"\b(for hire|seeking work|looking for work)\b", re.I)


def clean_text(html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html or "")
    return re.sub(r"\s+", " ", unescape(text)).strip()


class NoCurrentThread(Exception):
    """No recent freelancer thread. This is normal, not a failure."""


def _lead(source, source_id, name, text, offer, url):
    return dict(source=source, source_id=source_id[:60], name=name[:200], description=text[:700],
                offer=offer, url=url[:500], score=SCORE, pitch="")


def _matches(text: str) -> bool:
    return bool(WANTED.search(text)) and not UNWANTED.search(text)


def find_hn_thread(data) -> str:
    """Story id of the newest freelancer thread. Results arrive newest first."""
    for hit in data.get("hits", []):
        if "freelancer" in (hit.get("title") or "").lower():
            posted = datetime.fromtimestamp(hit["created_at_i"], timezone.utc)
            if (datetime.now(timezone.utc) - posted).days > MAX_THREAD_AGE_DAYS:
                break
            return str(hit["objectID"])
    raise NoCurrentThread("no current freelancer thread")


def parse_hn(data, thread_id):
    out = []
    for hit in data.get("hits", []):
        if str(hit.get("parent_id")) != str(thread_id):
            continue            # replies to a post are not posts
        html = hit.get("comment_text") or ""
        text = clean_text(html)
        if not SEEKING_FREELANCER.search(text) or not _matches(text):
            continue
        first_line = clean_text(html.split("<p>")[0])[:80]
        out.append(_lead("hackernews", str(hit["objectID"]), f"HN {hit.get('author', 'user')}: {first_line}", text,
                         "consulting", f"https://news.ycombinator.com/item?id={hit['objectID']}"))
    return out


def fetch_hn():
    stories = http_get(HN_API, params={"tags": "story,author_whoishiring", "query": "freelancer"}).json()
    thread_id = find_hn_thread(stories)
    comments = http_get(HN_API, params={"tags": f"comment,story_{thread_id}", "hitsPerPage": 1000}).json()
    return parse_hn(comments, thread_id)


def fetch_opportunities():
    items, errors = [], []
    try:
        items = fetch_hn()
    except NoCurrentThread:
        raise
    except Exception as exc:
        errors.append(f"hackernews: {exc}")
    return items, errors
