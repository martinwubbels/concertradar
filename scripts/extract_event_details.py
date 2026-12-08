#!/usr/bin/env python3
"""Extract event metadata from discovered official URLs, WITHOUT updating concerts.

JSON-LD schema.org MusicEvent/Event provides names/dates/venues/offers.
Other pages may omit fields; these stay unverified. Never invent availability.
"""
import json
import re
import urllib.error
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
MAX_PAGES = 100
HEADERS = {"User-Agent": "ConcertRadar/1.0 personal music calendar", "Accept": "text/html,application/xhtml+xml"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")

class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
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
        if "@graph" in x:
            yield from walk(x["@graph"])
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
    return {"name": obj.get("name") or "", "date": date, "venue": venue, "city": city,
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
    if len(headings) != 1:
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
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=9) as response:
        if "html" not in response.headers.get("Content-Type", "").lower():
            return [], "not_html"
        final_url = response.geturl()
        html = response.read(750_000).decode("utf-8", "replace")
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
                found.append(event)
    if not found and urllib.parse.urlsplit(final_url).path.rstrip("/") == urllib.parse.urlsplit(url).path.rstrip("/"):
        fallback = hedon_html_event(m, final_url, datetime.now(timezone.utc).date())
        if fallback:
            found.append(fallback)
    return found, None

def main():
    discover = json.loads(INPUT.read_text(encoding="utf-8"))
    known = json.loads(CATALOG.read_text(encoding="utf-8")).get("events", [])
    known_urls = {e.get("url", "").rstrip("/") for e in known}
    candidates = [e for e in discover.get("candidates", []) if e.get("review_priority") != "low_nonmusic"]
    # Prevent one large venue crowding out smaller stages completely.
    groups = {}
    for candidate in candidates:
        groups.setdefault(candidate.get("venue", "unknown"), []).append(candidate)
    try:
        previous = json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    previous_cursor = previous.get("cursor_by_venue") or {}
    # Start where each venue's previous extraction left off. This avoids
    # rereading the same first five events forever on large agenda pages.
    totals = {name: len(items) for name, items in groups.items()}
    for name, items in groups.items():
        offset = int(previous_cursor.get(name, 0) or 0) % len(items)
        groups[name] = items[offset:] + items[:offset]
    selected_by_venue = {}
    selected = []
    while len(selected) < MAX_PAGES and any(groups.values()):
        for group in groups.values():
            if group and len(selected) < MAX_PAGES:
                selected.append(group.pop(0))
                name = selected[-1].get("venue", "unknown")
                selected_by_venue[name] = selected_by_venue.get(name, 0) + 1
    next_cursor = {
        name: (int(previous_cursor.get(name, 0) or 0) + selected_by_venue.get(name, 0)) % size
        for name, size in totals.items() if size
    }
    results = []
    stats = {"checked": 0, "structured_events": 0, "needs_review": 0, "failed": 0,
             "candidate_venues": len(totals), "selected_by_venue": selected_by_venue}
    for item in selected:
        url = item["url"]
        if url.rstrip("/") in known_urls:
            continue
        stats["checked"] += 1
        try:
            parsed, error = read_page(url)
            if parsed:
                stats["structured_events"] += sum(e.get("confidence") != "review_html" for e in parsed)
                stats["html_candidates"] = stats.get("html_candidates", 0) + sum(e.get("confidence") == "review_html" for e in parsed)
                for event in parsed[:3]:
                    confidence = event.get("confidence") or ("review_schema" if event["name"] and event["date"] and event["venue"] else "incomplete")
                    results.append({**event, "source_url": url, "source_venue": item.get("venue"),
                                    "confidence": confidence, "review_required": True})
            else:
                stats["needs_review"] += 1
                results.append({"source_url": url, "source_venue": item.get("venue"),
                                "link_title": item.get("title", ""), "review_required": True,
                                "reason": error or "no_music_event_schema"})
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            stats["failed"] += 1
            results.append({"source_url": url, "source_venue": item.get("venue"),
                            "review_required": True, "reason": str(e)[:150]})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(),
       "description": "Candidates only, not confirmed concerts or ticket status",
       "stats": stats, "cursor_by_venue": next_cursor, "results": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(stats)

if __name__ == "__main__":
    main()
