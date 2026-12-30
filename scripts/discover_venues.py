#!/usr/bin/env python3
"""Read-only discovery: find possible new event links on known official venue pages.

This intentionally does NOT add events automatically. Search/agenda links are not
confirmed performances. Inspect the generated candidate JSON and official event
pages before promoting anything to data/concerts.json.
No third-party packages, accounts, secrets or paid APIs required.
"""
import json
import os
from extract_event_details import Metadata, walk, parse_html
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data/concerts.json"
OUT = ROOT / "data/discovery-candidates.json"
VENUES = [
    ("SPOT Groningen", "https://www.spotgroningen.nl/programma/"),
    ("VERA Groningen", "https://www.vera-groningen.nl/programma/"),
    ("Simplon Groningen", "https://simplon.nl/programma/"),
    ("Hedon Zwolle", "https://www.hedon-zwolle.nl/"),
    ("Metropool", "https://metropool.nl/agenda/"),
    ("De Amer", "https://www.cafedeamer.nl/programma/"),
    ("d'Rentmeester", "https://www.drentmeester.nl/agenda"),
    ("De Vegafabriek", "https://www.devegafabriek.nl/muzikaal-menu/"),
    ("Podium34", "https://www.podium34.nl/concerten/"),
    ("Klein Paradiso", "https://delibre.nl/klein-paradiso/"),
    ("Nijend24", "https://www.nijend24.nl/agenda/"),
    ("Podium Zuidhaege", "https://podiumzuidhaege.nl/programma/"),
    ("De Tamboer", "https://detamboer.nl/programma"),
    ("ATLAS Theater", "https://www.atlastheater.nl/"),
    ("DNK Assen", "https://denieuwekolk.nl/theater/agenda"),
    ("Alte Weberei Nordhorn", "https://alteweberei.de/programm/"),
    ("EmslandArena Lingen", "https://www.emslandarena.com/"),
    ("Theater Meppen", "https://www.meppen-theater.de/termine/liste/"),
    ("Het Podium Hoogeveen", "https://hetpodium.nl/agenda"),
    ("Capitol Nordhorn", "https://www.capitol-nordhorn.de/veranstaltungen/liste/"),
    ("Poppunt Drenthe", "https://poppuntdrenthe.nl/agenda/"),
]
HEADERS = {"User-Agent": "ConcertRadar personal music calendar/1.0", "Accept": "text/html,application/xhtml+xml"}
FULL = bool(os.getenv("FULL_AUDIT"))
PATTERNS = ("/events_tickets_1/", "/concerten/", "/voorstellingen/", "/programma/", "/agenda/", "/events/", "/event/", "/voorstelling/", "/productie/", "/produktion/", "/veranstaltung/", "/termin/", "/veranstaltungen/", "/concert/")
NONMUSIC = re.compile(r"cabaret|musical|theaterweekend|dansvoorstelling|stand-up|comed(y|ie)|toneel|lezing|rondleiding|workshop|kindervoorstelling", re.I)
GENERIC = re.compile(r"/(verzameling|collectie|nieuws|categorie|category|page|tag|thema|abonnement|archief)(/|$)", re.I)
EXCLUDE = re.compile(r"/(tickets?|login|contact|privacy|cookies|nieuws|news|over-ons|about|zoeken|search|account|winkelwagen)(/|$)", re.I)

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.current_url = None
        self.label = []
    def handle_starttag(self, tag, attrs):
        if tag.lower()=="a":
            a=dict(attrs)
            self.current_url=a.get("href") or a.get("data-href")
            if "next" in (a.get("rel") or "").split():
                self.links.append((self.current_url, "next"))
            self.label=[]
    def handle_data(self, data):
        if self.current_url is not None:
            self.label.append(data)
    def handle_endtag(self, tag):
        if tag.lower()=="a" and self.current_url is not None:
            self.links.append((self.current_url, re.sub(r"\s+", " ", " ".join(self.label)).strip()[:130]))
            self.current_url=None
            self.label=[]

def normalize(url):
    x=urllib.parse.urlsplit(url)
    if x.hostname == "www.vera-groningen.nl":
        query = urllib.parse.parse_qs(x.query)
        event_id = query.get("p", [""])[0]
        if query.get("post_type") == ["events"] and event_id.isdigit():
            return f"https://www.vera-groningen.nl/?post_type=events&p={event_id}"
    return urllib.parse.urlunsplit((x.scheme,x.netloc,x.path.rstrip("/")+"/" if x.path.endswith("/") else x.path,"",""))

def fetch(page):
    req=urllib.request.Request(page,headers=HEADERS)
    with urllib.request.urlopen(req,timeout=9) as response:
        if "html" not in response.headers.get("Content-Type","").lower():
            raise ValueError("Not an HTML page")
        html=response.read(5_000_000).decode("utf-8","replace")
        base=response.geturl()
    return base, html


def agenda_links(html):
    parser=Links()
    parser.feed(html)
    meta = Metadata()
    meta.feed(html)
    for raw in meta.scripts:
        try:
            for node in walk(json.loads(raw)):
                if node.get("startDate") and isinstance(node.get("url"), str):
                    parser.links.append((node["url"], str(node.get("name") or "")))
        except ValueError:
            continue
    # VERA nests ticket buttons inside its event anchors.
    for href in re.findall(r'<a[^>]*class="event-link [^"]*"[^>]*href="([^"]+)"', html):
        parser.links.append((href.replace("&amp;", "&"), ""))
    return parser.links


class Scan(list):
    warning = ""


def collect(name, page):
    queue = [page]
    visited = set()
    links = []
    warning = ""
    while queue and len(visited) < (30 if FULL else 4):
        current = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)
        try:
            base, html = fetch(current)
        except (OSError, ValueError) as err:
            if not links:
                raise
            warning = "Paginering afgebroken: " + type(err).__name__
            break
        host = urllib.parse.urlsplit(base).hostname or ""
        if name in {"De Vegafabriek", "Klein Paradiso"}:
            rows, _ = parse_html(html, base)
            return Scan([dict(url=base, title=name, venue=name, discovery_source=page,
                              review_priority="review", shared_programme=True)] if rows else [])
        if name == "Poppunt Drenthe" and "jamr.live/embed/agenda/" in html:
            warning = "Externe Jamr-agenda zonder leesbare evenementlinks"
        # Metropool appends HTML fragments when visitors scroll down.
        if host == "metropool.nl" and "ticket-row" in html:
            numbers = re.findall(r'data-current-page="(\d+)"', html)
            if numbers:
                next_page = max(map(int, numbers)) + 1
                queue.append(f"https://metropool.nl/mvc/event/partial?pNumber={next_page}"
                             "&keyword=&genre=&tag=&type=&StartDate=&EndDate=&locatie=&label=&newAnnounced=False")
        for href, title in agenda_links(html):
            if not href or re.search(r"[{}\s]", href):
                continue
            url = urllib.parse.urljoin(base, href)
            parts = urllib.parse.urlsplit(url)
            if parts.hostname != host or parts.scheme != "https":
                continue
            if re.fullmatch(r"(next|volgende(?: pagina)?|weiter|laad meer|meer laden|[›»])", title.strip(), re.I) or re.search(r"/(?:page|seite)/\d+/?(?:[?].*)?$|[?&](?:page|paged)=\d+", url):
                if url not in visited and url not in queue:
                    queue.append(url)
            else:
                links.append((url, title))
    result = Scan(select_links(name, page, links))
    result.warning = warning or ("Paginalimiet bereikt" if queue else "")
    return result


def select_links(name, page, links):
    seen=set()
    out=[]
    for href,title in links:
        if not href or href.startswith(("#","mailto:","javascript:","tel:")):
            continue
        url=href
        parsed=urllib.parse.urlsplit(url)
        if parsed.scheme!="https" or "/bestel/" in parsed.path.lower() or EXCLUDE.search(parsed.path):
            continue
        path=parsed.path.lower()
        if name == "Capitol Nordhorn" and not re.fullmatch(r"/veranstaltung/[^/]+/?", path):
            continue
        if name == "Het Podium Hoogeveen" and not re.fullmatch(r"/agenda/[^/]+/?", path):
            continue
        if name == "DNK Assen" and not re.fullmatch(r"/theater/agenda/[^/]+/?", path):
            continue
        if name == "EmslandArena Lingen" and ("art_" in path or "vorverkaufsstellen" in path):
            continue
        zuid = name == "Podium Zuidhaege" and path.startswith("/a/")
        vera = name == "VERA Groningen" and "?post_type=events&p=" in normalize(url)
        nijend = (name == "Nijend24" and title.isupper() and
                  re.fullmatch(r"/[a-z0-9-]+/", path) and
                  path not in {"/over/", "/maillijst/", "/gegevens/", "/bezoekersvoorwaarden/"})
        if path.rstrip("/").endswith(("/reserveren", "/voorstellingen", "/concerten")) or GENERIC.search(parsed.path) or not (zuid or vera or nijend or any(p in path for p in PATTERNS)):
            continue
        if path.rstrip("/") in ("/agenda","/programma","/events","/event","/concert","/veranstaltungen"):
            continue
        clean=normalize(url)
        if clean in seen or clean==normalize(page):
            continue
        seen.add(clean)
        out.append({"url":clean,"title":title,"venue":name,"discovery_source":page,"review_priority":"low_nonmusic" if NONMUSIC.search(title) else "review"})
    return out

def main():
    original = json.loads(CATALOG.read_text(encoding="utf-8"))
    urls = {normalize(e.get("url", "")) for e in original.get("events", [])
            if str(e.get("url", "")).startswith("https://")}
    # Retain the last successful check when a venue is temporarily inaccessible.
    try:
        prior = json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        prior = {}
    older = prior.get("venues", {})
    cursor_by_venue = prior.get("cursor_by_venue") or {}
    next_cursor = {}
    now = datetime.now(timezone.utc).isoformat()
    by_venue = {}
    status = {}
    for name, url in VENUES:
        previous_ok = (older.get(name) or {}).get("last_ok_at")
        try:
            found = collect(name, url)
            new_links = [event for event in found if event.get("shared_programme") or event["url"] not in urls]
            if new_links:
                offset = int(cursor_by_venue.get(name, 0) or 0) % len(new_links)
                ordered = new_links[offset:] + new_links[:offset]
                by_venue[name] = ordered if FULL else ordered[:100]
                next_cursor[name] = (offset + len(by_venue[name])) % len(new_links)
            else:
                by_venue[name] = []
                next_cursor[name] = 0
            issue = getattr(found, "warning", "") or ("" if found else "Geen evenementlinks gevonden")
            status[name] = {
                "status": "warning" if issue else "ok", "reason": issue, "url": url, "checked_at": now,
                "last_ok_at": previous_ok if issue else now, "links_seen": len(found),
                "candidate_links": len(new_links),
            }
            print(f"{name}: {len(found)} links; {len(new_links)} candidates")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            next_cursor[name] = int(cursor_by_venue.get(name, 0) or 0)
            status[name] = {
                "status": "failed", "url": url, "checked_at": now,
                "last_ok_at": previous_ok, "links_seen": 0,
                "candidate_links": 0, "reason": str(error)[:160],
            }
            print(f"{name}: inaccessible ({error})")
    # Round robin. One large agenda must not displace smaller venues from the
    # published candidate feed (previously capped at 600 in venue order).
    candidates = []
    used = set()
    while (FULL or len(candidates) < 600) and any(by_venue.values()):
        for name, _ in VENUES:
            group = by_venue.get(name, [])
            if not group:
                continue
            item = group.pop(0)
            if item["url"] in used:
                continue
            used.add(item["url"])
            candidates.append(item)
            if not FULL and len(candidates) >= 600:
                break
    output = {
        "generated_at": now, "type": "unverified_links_not_events",
        "summary": {
            "venues_total": len(VENUES),
            "venues_ok": sum(v["status"] == "ok" for v in status.values()),
            "venues_warning": sum(v["status"] == "warning" for v in status.values()),
            "venues_failed": sum(v["status"] == "failed" for v in status.values()),
            "candidates": len(candidates),
            "policy": "Unverified venue links; not confirmations, tickets or a complete calendar",
        },
        "venues": status, "cursor_by_venue": next_cursor, "candidates": candidates,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(candidates)} unverified links; no masterlist changes")

if __name__=="__main__":
    main()
