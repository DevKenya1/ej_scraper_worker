"""
Job sources that publish official APIs / RSS feeds (no HTML scraping, no ToS issues):
Remotive, RemoteOK, We Work Remotely, Hacker News "Who is hiring?" (Algolia API).
"""
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape

from .common import http_get

KEYWORDS = {
    # strong matches for your stack
    "django": 14, "react": 12, "next.js": 14, "nextjs": 14, "full stack": 14, "full-stack": 14,
    "fullstack": 14, "python": 12, "typescript": 10, "supabase": 10,
    "cybersecurity": 14, "cyber security": 14, "security engineer": 12, "penetration": 12,
    "appsec": 12, "network": 6, "soc analyst": 10, "ai engineer": 12, "llm": 10,
    "machine learning": 8, "automation": 6, "web developer": 10, "frontend": 8, "backend": 8,
}
EXCLUDE = ["senior staff", "principal", "10+ years", "12+ years", "clearance"]
MAX_AGE_DAYS = 21
MIN_SCORE = 20
FLEX_BONUS = 12

# --- Gate 1: employment type -------------------------------------------------
ACCEPTED_TYPES = {"full_time", "part_time"}
REJECTED_TYPES = {"contract", "freelance", "internship", "temporary"}
REJECT_TITLE = re.compile(r"\b(?<!smart )(?<!smart-)(contract|contractor|freelance|intern|internship|temporary|temp)\b", re.I)
REJECT_TYPE_TEXT = re.compile(
    r"\b(contract (role|position|basis|job)|\d+[- ]months? contract|independent contractor|"
    r"freelance (role|position|basis|contract|job)|temporary (role|position|contract|job)|internship)\b", re.I)
TYPE_TEXT = re.compile(r"\b(full|part)[- ]?time\b", re.I)

# --- Contract lane: what the employment gate turns away, but is still worth seeing
CONTRACT_TYPES = {"contract", "freelance", "consulting"}
CONTRACT_TITLE = re.compile(r"\b(?<!smart )(?<!smart-)(contract|contractor|freelance|consulting|consultant)\b", re.I)
CONTRACT_TEXT = re.compile(
    r"\b(contract (role|position|basis|job)|\d+[- ]months? contract|independent contractor|"
    r"freelance (role|position|basis|contract|job)|consulting (role|position|basis|contract|engagement))\b", re.I)
SHORT_TERM_TITLE = re.compile(r"\b(intern|internship|temporary|temp)\b", re.I)
SHORT_TERM_TEXT = re.compile(r"\b(internship|temporary (role|position|contract|job))\b", re.I)

# --- Titles that are too senior ----------------------------------------------
TOO_SENIOR_TITLE = re.compile(r"\b(senior staff|principal|director|head of|vice president)\b", re.I)

# --- Hacker News "Who is hiring?" --------------------------------------------
HN_API = "https://hn.algolia.com/api/v1/search_by_date"
HN_MAX_THREAD_AGE_DAYS = 45
HN_CONTRACT = re.compile(r"\b(?<!smart )(?<!smart-)(contract|contracts|contractor|contractors|contracting|freelance|freelancers?|consulting|consultants?)\b", re.I)
# Job seekers sometimes post in the hiring thread by mistake.
HN_SEEKER = re.compile(r"^\s*location:|\bwilling to relocate\b|\bseeking work\b", re.I)
HN_NEGATED = re.compile(r"\b(no|not) (remote|contract\w*|freelanc\w*|consult\w*)", re.I)
REMOTE_FILLER = re.compile(r"\b(fully|remote|onsite|on-site|hybrid|or|and|ok|friendly)\b|100%|[^a-z]", re.I)

# --- Gate 2: open to someone in Kenya ----------------------------------------
RESTRICTED = [
    # Upper case only, so that "join us only if..." is not read as "US only".
    re.compile(r"\b(US|U\.S\.|UK|EU)[ -]([Oo]nly\b|ONLY\b|[Rr]esidents\b|[Cc]itizens\b)"),
    re.compile(r"\b(usa|united states|united kingdom|europe|north america)[ -]only\b", re.I),
    re.compile(r"\bmust be (located|based) in\b(?! (kenya|nairobi|africa|emea))", re.I),
]
OPEN_LOCATION = re.compile(r"\b(worldwide|anywhere|global|africa|kenya|nairobi|emea)\b", re.I)
OTHER_AFRICA = re.compile(r"\b(south|north|west|central) africa\b", re.I)
PLAIN_REMOTE = {"", "remote", "fully remote", "100% remote"}

# --- Bonus: flexibility ------------------------------------------------------
# A bare "async" is not enough: it usually means async code, not async work.
FLEXIBLE = re.compile(
    r"\bflexible (working )?(hours|schedule)|\bflexible working\b|\bwork(ing)? (from )?anywhere\b|"
    r"\bwork(ing)? async(hronously)?\b|\basync(hronous)?[- ](first|work|working|culture|communication|environment|team|company)\b",
    re.I)


def score_job(title: str, tags: str, text: str) -> int:
    hay = f"{title} {tags} {text}".lower()
    if any(x in hay for x in EXCLUDE):
        return 0
    score = sum(w for k, w in KEYWORDS.items() if k in hay)
    if any(k in title.lower() for k in ("junior", "graduate", "entry", "intern")):
        score += 10
    return min(score, 100)


def _clean(html: str, limit=400) -> str:
    text = re.sub(r"<[^>]+>", " ", html or "")
    return re.sub(r"\s+", " ", unescape(text)).strip()[:limit]


def _fresh(dt):
    if dt is None:
        return False            # no date means we cannot tell that it is recent
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - dt).days <= MAX_AGE_DAYS


def _full(html: str) -> str:
    return _clean(html, limit=None)


def employment_type(declared: str, title: str, text: str) -> str:
    """'full_time', 'part_time', or '' when the job must be skipped."""
    if REJECT_TITLE.search(title):
        return ""
    declared = re.sub(r"[- ]", "_", (declared or "").strip().lower())
    if declared in ACCEPTED_TYPES:
        return declared
    if declared in REJECTED_TYPES or REJECT_TYPE_TEXT.search(text):
        return ""
    found = TYPE_TEXT.search(f"{title} . {text}")
    return f"{found.group(1).lower()}_time" if found else ""


def open_to_kenya(location: str, title: str, text: str) -> bool:
    hay = f"{location} . {title} . {text}"
    if any(p.search(hay) for p in RESTRICTED):
        return False
    location = (location or "").strip()
    if location.lower() in PLAIN_REMOTE:
        return True
    return bool(OPEN_LOCATION.search(OTHER_AFRICA.sub("", location)))


def is_contract(declared: str, title: str, text: str) -> bool:
    """For jobs the employment gate turned down. Internships and temporary roles never qualify."""
    declared = re.sub(r"[- ]", "_", (declared or "").strip().lower())
    if SHORT_TERM_TITLE.search(title) or declared in {"internship", "temporary"}:
        return False
    if declared in CONTRACT_TYPES:
        return True
    if SHORT_TERM_TEXT.search(text):
        return False
    return bool(CONTRACT_TITLE.search(title) or CONTRACT_TEXT.search(text))


def has_keyword(title: str, tags: str) -> bool:
    hay = f"{title} {tags}".lower()
    return any(k in hay for k in KEYWORDS)


def dedupe(jobs):
    """One job per title and company: employment beats contract, then the higher score wins."""
    best = {}
    for j in jobs:
        key = tuple(" ".join(j[f].lower().split()) for f in ("title", "company"))
        rank = (j["kind"] == "employment", j["score"])
        if key not in best or rank > (best[key]["kind"] == "employment", best[key]["score"]):
            best[key] = j
    return list(best.values())


def filter_jobs(jobs):
    """Keep only jobs that pass every gate, and fill in kind, employment_type, flexible and score."""
    kept = []
    for job in jobs:
        j = dict(job)
        text = j.pop("text", "") or j["summary"]
        declared = j.pop("declared_type", "")
        if not j["url"] or not _fresh(j["posted_at"]):
            continue
        j["employment_type"] = employment_type(declared, j["title"], text)
        if j["employment_type"]:
            j["kind"] = "employment"
        elif is_contract(declared, j["title"], text):
            j["kind"] = "contract"
        else:
            continue
        if TOO_SENIOR_TITLE.search(j["title"]) or not has_keyword(j["title"], j["tags"]):
            continue
        if not open_to_kenya(j["location"], j["title"], text):
            continue
        score = score_job(j["title"], j["tags"], text)
        if score < MIN_SCORE or any(x in text.lower() for x in EXCLUDE):
            continue
        j["flexible"] = bool(FLEXIBLE.search(f"{j['title']} . {text}"))
        j["score"] = min(score + (FLEX_BONUS if j["flexible"] else 0), 100)
        kept.append(j)
    return dedupe(kept)


def parse_remotive(data):
    out = []
    for j in data.get("jobs", []):
        try:
            posted = datetime.fromisoformat(j["publication_date"]).replace(tzinfo=timezone.utc)
        except Exception:
            posted = None
        out.append(dict(source="remotive", url=j["url"], title=j["title"], company=j.get("company_name", ""),
                        location=j.get("candidate_required_location", ""), tags=", ".join(j.get("tags", []))[:300],
                        salary=j.get("salary", "")[:120], posted_at=posted, summary=_clean(j.get("description", "")),
                        text=_full(j.get("description", "")), declared_type=j.get("job_type", "")))
    return out


def parse_remoteok(data):
    out = []
    for j in data:
        if not isinstance(j, dict) or not j.get("url"):
            continue            # first element is a legal notice
        try:
            posted = datetime.fromisoformat(j["date"])
        except Exception:
            posted = None
        out.append(dict(source="remoteok", url=j["url"], title=j.get("position", ""), company=j.get("company", ""),
                        location=j.get("location", "Remote"), tags=", ".join(j.get("tags", []))[:300],
                        salary=(f'${j["salary_min"]}-{j["salary_max"]}' if j.get("salary_min") else ""),
                        posted_at=posted, summary=_clean(j.get("description", "")),
                        text=_full(j.get("description", ""))))
    return out


def parse_wwr(xml_text):
    out = []
    root = ET.fromstring(xml_text)
    for item in root.iter("item"):
        title_full = (item.findtext("title") or "").strip()
        company, _, title = title_full.partition(":")
        if not title:
            company, title = "", title_full
        try:
            posted = parsedate_to_datetime(item.findtext("pubDate"))
        except Exception:
            posted = None
        out.append(dict(source="weworkremotely", url=(item.findtext("link") or "").strip(), title=title.strip(),
                        company=company.strip(), location=item.findtext("region") or "Remote", tags="",
                        salary="", posted_at=posted, summary=_clean(item.findtext("description") or ""),
                        text=_full(item.findtext("description") or ""),
                        declared_type=item.findtext("type") or ""))
    return out


def find_hiring_thread(data) -> str:
    """Id of the latest "Who is hiring?" thread, or '' if it is too old. Results arrive newest first."""
    for hit in data.get("hits", []):
        if "who is hiring" in (hit.get("title") or "").lower():
            age = datetime.now(timezone.utc) - datetime.fromtimestamp(hit["created_at_i"], timezone.utc)
            return str(hit["objectID"]) if age.days < HN_MAX_THREAD_AGE_DAYS else ""
    return ""


def parse_hn_hiring(data, thread_id):
    """Top-level comments that offer remote contract, freelance or consulting work."""
    out = []
    for hit in data.get("hits", []):
        if str(hit.get("parent_id")) != str(thread_id):
            continue
        html = hit.get("comment_text") or ""
        text = _full(html)
        if HN_SEEKER.search(text):
            continue
        said = HN_NEGATED.sub(" ", text)
        if not re.search(r"\bremote\b", said, re.I) or not HN_CONTRACT.search(said):
            continue
        # The usual first line is "Company | Role | Location | ...".
        parts = [p.strip() for p in _full(html.split("<p>")[0]).split("|")]
        company, title = (parts[0], " | ".join(parts[1:])) if len(parts) > 1 else ("", parts[0])
        # "REMOTE" alone is open; "REMOTE (US)" keeps its qualifier for the Kenya gate to judge.
        remote = [p for p in parts[1:] if re.search(r"\bremote\b", p, re.I)]
        location = next((p for p in remote if REMOTE_FILLER.sub("", p)), "Remote")
        out.append(dict(source="hackernews", url=f"https://news.ycombinator.com/item?id={hit['objectID']}",
                        title=title[:250], company=company[:200], location=location[:200], tags="", salary="",
                        posted_at=datetime.fromtimestamp(hit["created_at_i"], timezone.utc),
                        summary=_clean(html), text=text, declared_type="contract"))
    return out


def fetch_hn_hiring():
    stories = http_get(HN_API, params={"tags": "story,author_whoishiring", "query": "hiring"}).json()
    thread_id = find_hiring_thread(stories)
    if not thread_id:
        return []
    comments = http_get(HN_API, params={"tags": f"comment,story_{thread_id}", "hitsPerPage": 1000}).json()
    return parse_hn_hiring(comments, thread_id)


def fetch_jobs():
    jobs, errors = [], []
    sources = [
        ("remotive", lambda: parse_remotive(http_get("https://remotive.com/api/remote-jobs",
                                                     params={"category": "software-dev", "limit": 150}).json())),
        ("remoteok", lambda: parse_remoteok(http_get("https://remoteok.com/api").json())),
        ("wwr", lambda: parse_wwr(http_get("https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss").text)),
        ("hackernews", fetch_hn_hiring),
    ]
    for name, fn in sources:
        try:
            jobs.extend(fn())
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    return filter_jobs(jobs), errors
