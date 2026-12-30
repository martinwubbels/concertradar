#!/usr/bin/env python3
"""Extract event metadata from discovered official URLs, WITHOUT updating concerts.

JSON-LD schema.org MusicEvent/Event provides names/dates/venues/offers.
Other pages may omit fields; these stay unverified. Never invent availability.
"""
import json
from venue_pages import programme, fill_location
from http.client import HTTPException
import os
from concurrent.futures import ThreadPoolExecutor
import re
import urllib.error
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
import unicodedata
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data/discovery-candidates.json"
CATALOG = ROOT / "data/concerts.json"
OUT = ROOT / "data/event-review.json"
MAX_PAGES = 100 if not os.getenv("FULL_AUDIT") else float("inf")
HEADERS = {"User-Agent": "ConcertRadar/1.0 personal music calendar", "Accept": "text/html,application/xhtml+xml"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")

class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.dates = set()
        self.categories = {}
        self.in_jsonld = False
        self.buf = []
        self.meta = {}
        self.hidden = []
        self.in_h1 = False
        self.headings = []
        self.visible = []
    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        tag = tag.lower()
        if d.get("data-event-category2") and d.get("data-event-name"):
            self.categories[compact_name(d["data-event-name"])] = (
                d.get("data-event-category"), d["data-event-category2"])
        if tag == "time" or d.get("itemprop") == "startDate":
            day = (d.get("datetime") or d.get("content") or "")[:10]
            if DATE.fullmatch(day):
                self.dates.add(day)
        if tag in ("script", "style", "template", "noscript"):
            self.hidden.append(tag)
        if tag == "h1" and not self.hidden:
            self.in_h1 = True
            self.headings.append([])
        if tag.lower() == "script" and d.get("type", "").lower() == "application/ld+json":
            self.in_jsonld = True
            self.buf = []
        if tag.lower() == "meta":
            key = (d.get("property") or d.get("name") or "").lower()
            if key and d.get("content") and key not in self.meta:
                self.meta[key] = d["content"]
    def handle_data(self, value):
        if self.in_jsonld:
            self.buf.append(value)
        if not self.hidden:
            self.visible.append(value)
            if self.in_h1 and self.headings:
                self.headings[-1].append(value)
    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "h1":
            self.in_h1 = False
        if self.hidden and tag == self.hidden[-1]:
            self.hidden.pop()
        if tag.lower() == "script" and self.in_jsonld:
            self.scripts.append("".join(self.buf))
            self.in_jsonld = False
            self.buf = []

def walk(x):
    if isinstance(x, list):
        for v in x:
            yield from walk(v)
    elif isinstance(x, dict):
        for key in ("@graph", "itemListElement", "item", "mainEntity"):
            if key in x:
                yield from walk(x[key])
        yield x

def pick_name(x):
    if isinstance(x, str):
        return x
    if isinstance(x, dict):
        return x.get("name") or ""
    if isinstance(x, list):
        return ", ".join(filter(None, (pick_name(v) for v in x)))
    return ""

def parsed_event(obj):
    typ = obj.get("@type", "")
    types = typ if isinstance(typ, list) else [typ]
    if not any(t in ("Event", "MusicEvent", "Festival", "TheaterEvent") for t in types):
        return None
    date = str(obj.get("startDate", ""))[:10]
    if not DATE.match(date):
        return None
    location = obj.get("location") or {}
    loc = location[0] if isinstance(location, list) and location else location
    venue = pick_name(loc)
    address = loc.get("address", {}) if isinstance(loc, dict) else {}
    city = address.get("addressLocality", "") if isinstance(address, dict) else ""
    offers = obj.get("offers") or {}
    if isinstance(offers, list):
        offers = next((x for x in offers if isinstance(x, dict)), {})
    price = offers.get("price") if isinstance(offers, dict) else None
    try:
        price = float(str(price).replace(",", ".")) if price is not None else None
    except (ValueError, TypeError):
        price = None
    if price is not None and not 0 <= price <= 10000:
        price = None
    status_raw = offers.get("availability", "") if isinstance(offers, dict) else ""
    status = str(status_raw).rsplit("/", 1)[-1] if status_raw else None
    return {"cancelled": bool(re.search("Cancelled|Postponed", str(obj.get("eventStatus")))),
            "name": obj.get("name") or "", "date": date, "venue": venue, "city": city,
            "performer": pick_name(obj.get("performer")),
            "description": str(obj.get("description") or "")[:1200], "price": price,
            "currency": offers.get("priceCurrency") if isinstance(offers, dict) else None,
            "availability": status, "event_type": types, "schema_url": obj.get("url")}

# First-party HTML fallback. Do not manufacture MusicEvent schema or claim
# a ticket status. Initially enabled for the verified Hedon page layout.
MONTHS = {"jan":1,"feb":2,"mrt":3,"maa":3,"apr":4,"mei":5,"jun":6,
          "jul":7,"aug":8,"sep":9,"okt":10,"nov":11,"dec":12}
WEEKDAYS = {"ma":0,"di":1,"wo":2,"do":3,"vr":4,"za":5,"zo":6}
NL_DAY = re.compile(r"\bDatum\s+(ma|di|wo|do|vr|za|zo)(?:andag|nsdag|ensdag|nderdag|ijdag|terdag|ndag)?\.?\s+(\d{1,2})\s+([a-z]+)\.?(?:\s+(\d{4})\b)?", re.I)

def compact_name(value):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", value).casefold())

def hedon_html_event(page, url, today):
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or u.hostname not in ("hedon-zwolle.nl", "www.hedon-zwolle.nl"):
        return None
    match = re.fullmatch(r"/voorstelling/\d+/([a-z0-9-]+)/?", u.path, re.I)
    if not match:
        return None
    headings = [" ".join(" ".join(h).split()) for h in page.headings]
    headings = [h for h in headings if h]
    if not headings:  # Related cards also have h1 tags.
        return None
    name = headings[0]
    slug = compact_name(match.group(1))
    title = compact_name(name)
    if not title or not slug or not (slug == title or (len(title) >= 5 and slug.startswith(title))):
        return None
    visible = " ".join(" ".join(page.visible).split())
    # Restrict evidence to the main event, not related event cards.
    body = re.split(r"\bMeer als\b|\bMeer zoals\b", visible, maxsplit=1, flags=re.I)[0]
    if not re.search(r"\b(band|concert|livemuziek|rock|indie|album|muziek|festival|tour|dj|zanger|artiest)\b", body, re.I):
        return None
    days = list(NL_DAY.finditer(body))
    if len(days) != 1:
        return None
    weekday, day, month, year = days[0].groups()
    month_num = MONTHS.get(month.lower()[:3])
    if not month_num:
        return None
    possibilities = []
    for y in ([int(year)] if year else [today.year, today.year + 1]):
        try:
            d = date(y, month_num, int(day))
        except ValueError:
            continue
        if today <= d <= today + timedelta(days=366) and d.weekday() == WEEKDAYS[weekday.lower()]:
            possibilities.append(d)
    if re.search(r"\bLocatie\s+Extern\b", body, re.I):
        return None
    if len(possibilities) != 1:
        return None
    location = re.search(r"\bLocatie\s+(Hedon\s*[-–·]\s*(?:Grote|Kleine)\s+Zaal)\b", body, re.I)
    price_match = re.search(r"\bPrijs\s+€\s*(\d{1,4}(?:[,.]\d{2})?)\b", body)
    price = float(price_match.group(1).replace(",", ".")) if price_match else None
    return {"name": name.title() if name.isupper() else name,
            "date": possibilities[0].isoformat(), "venue": location.group(1) if location else "Hedon",
            "city": "Zwolle", "event_type": [], "price": price, "currency": "EUR" if price is not None else None,
            "availability": None, "confidence": "review_html", "source_method": "official_html",
            "date_year_inferred": year is None, "description": "Kandidaat uit de zichtbare officiële concertpagina; datum en tickets controleren."}

def read_page(url):
    try:
        return fetch_page(url)
    except urllib.error.HTTPError as error:
        if error.code not in (502, 503, 504):
            raise
        time.sleep(2)
        return fetch_page(url)


def fetch_page(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=9) as response:
        if "html" not in response.headers.get("Content-Type", "").lower():
            return [], "not_html"
        final_url = response.geturl()
        html = response.read(4_000_000).decode("utf-8", "replace")
    start, end = map(urllib.parse.urlsplit, (url, final_url))
    if end.hostname.removeprefix("www.") != start.hostname.removeprefix("www."):
        # De Tamboer also lists Het Podium concerts. Keep cross-site evidence provisional.
        if (start.hostname == "detamboer.nl" and end.hostname == "hetpodium.nl"
                and end.scheme == "https" and end.path.startswith("/agenda/")
                and start.path.rstrip("/").split("/")[-1] == end.path.rstrip("/").split("/")[-1]):
            rows, issue = parse_html(html, final_url)
            for row in rows:
                row.update(confidence="review_html", source_method="official_html")
            return rows, issue
        return [], "redirect_other_host"
    return parse_html(html, final_url)


def regional_html(page, url, today):
    """Only parse known title/date layouts, and only for the review queue."""
    host = urllib.parse.urlsplit(url).hostname.removeprefix("www.")
    body = " ".join(" ".join(page.visible).split())
    headings = [" ".join(" ".join(h).split()) for h in page.headings]
    if host == "podium34.nl":
        headings = list(dict.fromkeys(headings))
    if len(headings) != 1 or not headings[0]:
        return None
    name = headings[0]
    after = body.partition("View site in English")[-1] if "View site in English" in body else body
    after = after.partition(name)[2]
    inferred = False
    if host == "cafedeamer.nl":
        match = re.search(re.escape(name) + r" (\d{1,2}) ([a-z]+) (20\d\d)\b", body, re.I)
        if not match:
            return None
        day, month, year = match.groups()
        when = date(int(year), MONTHS.get(month[:3].lower(), 0), int(day))
    elif host == "podium34.nl":
        match = re.search(r"(20\d\d-\d\d-\d\d) " + re.escape(name), body)
        if not match:
            return None
        when = date.fromisoformat(match[1])
    elif host in ("simplon.nl", "denieuwekolk.nl"):
        if host == "simplon.nl":
            match = re.search(r"\b(ma|di|wo|do|vr|za|zo) (\d{1,2})\.(\d{1,2})\b", after[:250])
            if not match:
                return None
            weekday, day, month = match.groups()
            month = int(month)
        else:
            match = NL_DAY.search(body[:750])
            if not match:
                return None
            weekday, day, month, year = match.groups()
            month = MONTHS.get(month[:3].lower())
        options = [today + timedelta(days=n) for n in range(367)]
        hits = [d for d in options if d.day == int(day) and d.month == month
                and d.weekday() == WEEKDAYS[weekday.lower()]]
        if len(hits) != 1 or (host == "denieuwekolk.nl" and year and int(year) != hits[0].year):
            return None
        when = hits[0]
        inferred = True
    else:
        return None
    return dict(name=name, date=when.isoformat(), date_year_inferred=inferred,
                confidence="review_html", source_method="official_html", event_type=[])


def hedon_state(html, url):
    """Match only the Angular detail object, never the recommendations list."""
    match = re.fullmatch(r"/voorstelling/(\d+)/[^/]+/?", urllib.parse.urlsplit(url).path)
    if not match:
        return None
    for raw in re.findall(r'<script[^>]+id="ng-state"[^>]*>(.*?)</script>', html, re.S):
        try:
            state = json.loads(raw)
        except ValueError:
            continue
        if isinstance(state, dict):
            for value in state.values():
                item = value.get("b") if isinstance(value, dict) else None
                if isinstance(item, dict) and str(item.get("id")) == match[1]:
                    return item
    return None


def parse_html(html, final_url):
    m = Metadata()
    m.feed(html)
    found = []
    for raw in m.scripts:
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for item in walk(data):
            event = parsed_event(item)
            if event:
                if urllib.parse.urlsplit(final_url).hostname == "metropool.nl":
                    event["source_method"] = "schema"
                    category = m.categories.get(compact_name(str(event["name"])))
                    if category:
                        event["category"], event["genre"] = category
                fill_location(event, final_url, html)
                found.append(event)
    if not found:
        found = programme(html, m, final_url, datetime.now(timezone.utc).date())
    if not found:
        fallback = hedon_html_event(m, final_url, datetime.now(timezone.utc).date())
        if fallback:
            detail = hedon_state(html, final_url)
            if detail:
                if (compact_name(detail.get("title", "")) != compact_name(fallback["name"])
                        or str(detail.get("eventDate"))[:10] != fallback["date"]):
                    return [], "conflicting_hedon_details"
                fallback["date_year_inferred"] = False
                fallback["subtitle"] = str(detail.get("subtitle") or "")[:160]
            found.append(fallback)
        elif regional := regional_html(m, final_url, datetime.now(timezone.utc).date()):
            found.append(regional)
        elif len(m.headings) == len(m.dates) == 1 and "hedon-zwolle.nl" not in final_url:
            day = next(iter(m.dates))
            date.fromisoformat(day)
            name = " ".join(" ".join(m.headings[0]).split())
            if name:
                found.append(dict(name=name, date=day, confidence="review_html",
                                  source_method="official_html", event_type=[]))
    return found, None

def main():
    discover = json.loads(INPUT.read_text(encoding="utf-8"))
    known = json.loads(CATALOG.read_text(encoding="utf-8")).get("events", [])
    known_urls = {e.get("url", "").rstrip("/") for e in known}
    candidates = [e for e in discover.get("candidates", []) if os.getenv("FULL_AUDIT") or e.get("review_priority") != "low_nonmusic"]
    # Prevent one large venue crowding out smaller stages completely.
    groups = {}
    for candidate in candidates:
        groups.setdefault(candidate.get("venue", "unknown"), []).append(candidate)
    try:
        previous = json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    attempts = previous.get("attempted_at") or {}
    totals = {name: len(items) for name, items in groups.items()}
    for name, items in groups.items():
        # Discovery already rotates the list. Sort by last attempted URL,
        # not a second index that moves when new agenda links appear.
        groups[name] = sorted(items, key=lambda e: attempts.get(e["url"], ""))
    selected_by_venue = {}
    selected = []
    while len(selected) < MAX_PAGES and any(groups.values()):
        for group in groups.values():
            if group and len(selected) < MAX_PAGES:
                selected.append(group.pop(0))
                name = selected[-1].get("venue", "unknown")
                selected_by_venue[name] = selected_by_venue.get(name, 0) + 1
    results = []
    stats = {"checked": 0, "structured_events": 0, "needs_review": 0, "failed": 0,
             "candidate_venues": len(totals), "selected_by_venue": selected_by_venue}
    selected = [item for item in selected if os.getenv("FULL_AUDIT") or item.get("shared_programme") or item["url"].rstrip("/") not in known_urls]
    attempt_stamp = datetime.now(timezone.utc).isoformat()
    for item in selected:
        attempts[item["url"]] = attempt_stamp
    # Bound persisted history while retaining cross-run attempts.
    attempts = dict(sorted(attempts.items(), key=lambda pair: pair[1], reverse=True)[:5000])
    with ThreadPoolExecutor(max_workers=6) as pool:
        reads = {item["url"]: pool.submit(read_page, item["url"]) for item in selected}
    for item in selected:
        url = item["url"]
        stats["checked"] += 1
        try:
            parsed, error = reads[url].result()
            if parsed:
                stats["structured_events"] += sum(e.get("confidence") != "review_html" for e in parsed)
                stats["html_candidates"] = stats.get("html_candidates", 0) + sum(e.get("confidence") == "review_html" for e in parsed)
                for event in parsed:
                    if event.get("confidence") == "review_html":
                        event.setdefault("venue", item.get("venue"))
                    confidence = event.get("confidence") or ("review_schema" if event["name"] and event["date"] and event["venue"] else "incomplete")
                    results.append({**event, "source_url": url, "source_venue": item.get("venue"),
                                    "confidence": confidence, "review_required": True})
            else:
                stats["needs_review"] += 1
                results.append({"source_url": url, "source_venue": item.get("venue"),
                                "link_title": item.get("title", ""), "review_required": True,
                                "reason": error or "no_music_event_schema"})
        except (urllib.error.URLError, TimeoutError, OSError, HTTPException, ValueError, TypeError, AttributeError) as e:
            stats["failed"] += 1
            results.append({"source_url": url, "source_venue": item.get("venue"),
                            "review_required": True, "reason": str(e)[:150]})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(),
       "description": "Candidates only, not confirmed concerts or ticket status",
       "stats": stats, "attempted_at": attempts, "results": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(stats)

if __name__ == "__main__":
    main()
