"""Find new articles through RSS feeds and web-wide news search, then read their text."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import re
import time
import tomllib
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

from .schema import Article

AGENT = "newsgraph/0.1 (research project; reads a few articles a day)"
GDELT = "https://api.gdeltproject.org/api/v2/doc/doc?mode=artlist&format=json&maxrecords=50&sort=hybridrel&timespan=1d&query="


def load_config(path="config/sources.toml") -> dict:
    return tomllib.loads(Path(path).read_text(encoding="utf8"))


def get(url: str, timeout: int = 20) -> bytes:
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=timeout) as response:
        return response.read(5_000_000)


def clean_url(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


def article_id(url: str) -> str:
    return sha256(clean_url(url).encode()).hexdigest()[:16]


def on_topic(text: str, keywords: list[str]) -> bool:
    return re.search(r"\b(?:" + "|".join(map(re.escape, keywords)) + r")\b", text, re.I) is not None


def from_feed(name: str, url: str) -> list[dict]:
    import feedparser
    rows = []
    for entry in feedparser.parse(get(url)).entries:
        when = entry.get("published_parsed") or entry.get("updated_parsed")
        if entry.get("link") and when:
            rows.append({"url": entry.link, "title": " ".join(entry.get("title", "").split()), "publisher": name,
                         "summary": re.sub(r"<[^>]+>", " ", entry.get("summary", "")), "published": date(*when[:3])})
    return rows


def from_gdelt(query: str, waits=(8, 20, 45, 90)) -> list[dict]:
    """GDELT allows one request every five seconds and often answers 429, so wait and ask again."""
    for wait in (*waits, None):
        try:
            rows = json.loads(get(GDELT + quote(query), 40) or b"{}").get("articles", [])
            break
        except (OSError, ValueError):  # Throttled, timed out, or a plain-text notice instead of JSON.
            if wait is None:
                raise
            time.sleep(wait)
    return [{"url": r["url"], "title": " ".join(r["title"].split()), "publisher": r["domain"], "summary": "",
             "published": datetime.strptime(r["seendate"][:8], "%Y%m%d").date()} for r in rows]


HACKER_NEWS = "https://hn.algolia.com/api/v1/search_by_date?"
# Posts and repositories, not articles.
NOT_NEWS = re.compile(r"(?:^|\.)(?:github\.com|reddit\.com|twitter\.com|x\.com|youtube\.com|youtu\.be|arxiv\.org|wikipedia\.org)$")


def from_hacker_news(query: str, days: int, points: int = 10) -> list[dict]:
    """Links from any site that Hacker News readers voted up. Open API, no key."""
    since = int(time.time()) - days * 86400
    found = json.loads(get(HACKER_NEWS + urlencode({
        "query": query, "tags": "story", "hitsPerPage": 50, "typoTolerance": "false",
        "restrictSearchableAttributes": "title", "numericFilters": f"created_at_i>{since},points>={points}"})))["hits"]
    rows = []
    for hit in found:
        site = urlsplit(hit.get("url") or "").netloc.lower().removeprefix("www.")
        if site and not NOT_NEWS.search(site):
            rows.append({"url": hit["url"], "title": " ".join(hit["title"].split()), "publisher": site, "summary": "",
                         "published": date.fromisoformat(hit["created_at"][:10])})
    return rows


def discover(config: dict, seen: set[str], today: date | None = None, log=print) -> list[dict]:
    """New, recent, on-topic links. Sources take turns so one busy feed cannot fill the day."""
    today = today or datetime.now(timezone.utc).date()
    oldest = today - timedelta(days=config["max_age_days"])
    queues = []
    jobs = [(name, lambda n=name, u=url: from_feed(n, u)) for name, url in config["feeds"].items()]
    search = config.get("search", {})
    jobs += [(f"search {q}", lambda q=q: from_hacker_news(q, config["max_age_days"])) for q in search.get("hacker_news", [])]
    jobs += [("search GDELT", lambda q=q: from_gdelt(q)) for q in search.get("gdelt", [])]
    for name, job in jobs:
        try:
            rows = job()
        except Exception as error:  # One broken source must not stop the run.
            log(f"  {name}: skipped ({type(error).__name__}: {str(error)[:80]})")
            continue
        fresh = [r for r in rows if oldest <= r["published"] <= today + timedelta(days=1)
                 and on_topic(r["title"] + " " + r["summary"], config["filter"]["keywords"])
                 and not r["title"].lower().startswith("sponsored")]
        log(f"  {name}: {len(rows)} found, {len(fresh)} recent and on topic")
        queues.append(sorted(fresh, key=lambda r: r["published"], reverse=True))
        if name == "search GDELT":
            time.sleep(6)
    picked, titles = [], set()
    while any(queues):
        for queue in queues:
            if not queue:
                continue
            row = queue.pop(0)
            row["id"], title = article_id(row["url"]), re.sub(r"\W+", " ", row["title"].lower()).strip()
            if row["id"] in seen or title in titles:
                continue
            titles.add(title)
            seen = seen | {row["id"]}
            picked.append(row)
    return picked


PROMO = re.compile(r"^(?:Get|Follow|Download|Also add|Sign up|Subscribe|Read more|Related)\b.{0,220}(?:inbox|feeds|app|newsletter|source)", re.I)
# What follows an author biography is the biography and the reader comments.
BIOGRAPHY = re.compile(r"^[A-Z][\w.'’-]+ (?:[A-Z][\w.'’-]+ ){1,3}is an? (?:\w+ ){0,3}(?:writer|editor|reporter|journalist|contributor|enthusiast)\b")


def story(text: str) -> str:
    """Drop newsletter lines, author biographies and comments."""
    kept = []
    for line in text.splitlines():
        if BIOGRAPHY.match(line.strip()):
            break
        if not PROMO.match(line.strip()):
            kept.append(line)
    return "\n".join(kept)


class Reader:
    """Downloads article text where robots.txt allows it."""

    def __init__(self):
        self.rules: dict[str, RobotFileParser | None] = {}

    def permitted(self, url: str) -> bool:
        root = "{0.scheme}://{0.netloc}".format(urlsplit(url))
        if root not in self.rules:
            parser = RobotFileParser()
            try:
                parser.parse(get(root + "/robots.txt", 10).decode("utf8", "replace").splitlines())
            except Exception:
                parser = None
            self.rules[root] = parser
        rules = self.rules[root]
        return rules is None or rules.can_fetch(AGENT, url)

    def read(self, row: dict) -> Article | None:
        import trafilatura
        if not self.permitted(row["url"]):
            return None
        text = trafilatura.extract(get(row["url"]).decode("utf8", "replace"), include_comments=False,
                                   include_tables=False, favor_precision=True) or ""
        text = story(text)
        if len(text.split()) < 80:
            return None
        return Article(id=row["id"], url=clean_url(row["url"]), title=row["title"], publisher=row["publisher"],
                       published=row["published"], text=text)
