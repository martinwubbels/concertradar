"""Public listings only. Match private taste words in the browser."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from urllib.parse import urljoin, urlsplit

from discover_venues import FULL, ROOT, agenda_links, fetch
from extract_event_details import Metadata, walk
from quality import COVER

CITIES = ["6-Groningen", "16-Zwolle", "1413814143-Assen",
          "1478706053-Emmen", "1485337077-Hoogeveen"]
SOURCES = {city.split("-")[1]: "https://muziekladder.nl/nl/muziek/"+city+"/" for city in CITIES}
SOURCES.update({
    "Festival der Aa": "https://festivalderaa.nl/programma/",
    "Zomerfolk": "https://zomerfolk.nl/",
    "Streektaalzang": "https://www.streektaalzang.nl/",
    "Willow Avalon": "https://www.willowavalonmusic.com/",
    "Henry Wagons": "https://www.wagonsmusic.com/tour",
    "Razorlight": "https://www.razorlightofficial.com/",
    "Rick Hilberts": "https://www.nijend24.nl/motv/",
    "Nijend24": "https://www.nijend24.nl/agenda/",
    "Heather Nova": "https://www.heathernova.com/dates/",
    "Hiqpy": "https://www.hiqpy.nl/",
    "The Teskey Brothers": "https://www.theteskeybrothers.com/",
})
OUT = ROOT / "data/watch.json"


# Public artist pages only. Local app settings never leave the browser.
ARTISTS = {
    "Willow Avalon": "10320959-willow-avalon",
    "Henry Wagons": "3008101-henry-wagons",
    "Razorlight": "175131-razorlight",
    "Lance Roark": "10248615-lance-roark",
    "Muireann Bradley": "10316648-muireann-bradley",
    "Josiah and the Bonnevilles": "8791609-josiah-and-the-bonnevilles",
    "Pert Near Sandstone": "207070-pert-near-sandstone",
    "Johnny Mullenax": "10365444-johnny-mullenax",
    "Eli Paperboy Reed": "575234-eli-paperboy-reed",
}
for artist, slug in ARTISTS.items():
    SOURCES["Songkick · " + artist] = "https://www.songkick.com/artists/" + slug


def artist_calendar(source, html):
    for group in re.findall(r'<ol[^>]*(?:artist|tour)-calendar-summary[^>]*>(.*?)</ol>', html, re.S):
        for card in group.split("</li>"):
            match = re.search(r'<time datetime="(\d{4}-\d\d-\d\d)', card)
            if not match:
                continue
            for href, label in agenda_links(card):
                if href and re.fullmatch(r"/(?:concerts|festivals)/[\w/-]+", href):
                    yield source.split(" · ")[-1] + " · " + label, match[1], "https://www.songkick.com" + href
                    break


def official_artist_dates(source, page, base):
    """Explicit dated visible tour cards, unverified until event-page review."""
    if source not in ("Heather Nova", "Hiqpy"):
        return
    months = {key: i for group in ("jan feb mrt apr mei jun jul aug sep okt nov dec",
                                   "jan feb mar apr may jun jul aug sep oct nov dec")
              for i, key in enumerate(group.split(), 1)}
    lines = [" ".join(x.split()) for x in page.visible if x.strip()]
    for idx, line in enumerate(lines):
        match = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\s+(20\d\d)\s*\+?", line)
        if not match:
            continue
        day, month, year = match.groups()
        try:
            when = date(int(year), months[month[:3].lower()], int(day)).isoformat()
        except (ValueError, KeyError):
            continue
        # The title remains an artist watch signal, not a confirmed venue or ticket status.
        yield source + " · tourdatum", when, base


def listings(source, base, html):
    if source.startswith("Songkick · "):
        yield from artist_calendar(source, html)
        return
    # Three anchors per Muziekladder gig. The first carries the title.
    seen = set()
    for href, title in agenda_links(html):
        match = re.fullmatch(r"/nl/gig/[a-f0-9]+_(\d{4}-\d\d-\d\d)_[\w.-]+", href or "")
        if match and title and href not in seen:
            seen.add(href)
            yield title, match[1], urljoin(base, href)
        if source == "Festival der Aa" and "/programma/item/" in (href or "") and title:
            url = urlsplit(urljoin(base, href))
            if url.hostname == "festivalderaa.nl":
                yield title, "", "https://festivalderaa.nl" + url.path
    page = Metadata()
    page.feed(html)
    yield from official_artist_dates(source, page, base)
    for raw in page.scripts:
        try:
            for item in walk(json.loads(raw)):
                if item.get("startDate") and item.get("name"):
                    yield str(item["name"]), str(item["startDate"])[:10], base
        except ValueError:
            continue
    if "muziekladder.nl" not in base:
        body = " ".join(" ".join(page.visible).split())
        if source == "Rick Hilberts" and source in body and len(page.headings) == 1:
            yield " ".join(page.headings[0]) + " · " + source, "", base
        for line in page.visible:
            line = " ".join(line.split())
            if not re.search("bezoekers|bijgewerkt", line, re.I) and 5 < len(line) < 160 and re.search(r"\b(?:\d{1,2}[-./ ]\w+[-./ ]20\d\d|20\d\d-\d\d-\d\d)\b", line):
                yield line, "", base


def check(pair):
    source, url = pair
    try:
        base, html = fetch(url)
        if urlsplit(base).scheme != "https":
            raise ValueError("https")
        rows = list(listings(source, base, html))
        if source.startswith("Songkick · ") and '/calendar"' in html:
            try:
                _, calendar = fetch(url + "/calendar")
                rows = list(artist_calendar(source, calendar)) or rows
            except (OSError, ValueError):
                return source, rows, "Alleen verkorte touragenda bereikbaar"
        return source, rows, ""
    except (OSError, ValueError) as err:
        return source, [], type(err).__name__


def main():
    today = date.today()
    until = today + timedelta(days=366 if FULL else 92)
    sources, items = {}, {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for source, rows, error in pool.map(check, SOURCES.items()):
            dates = set()
            count = 0
            for title, day, url in rows:
                if day:
                    try:
                        if not today <= date.fromisoformat(day) <= until:
                            continue
                    except ValueError:
                        continue
                    dates.add(day[:7])
                count += 1
                items.setdefault((source, title.casefold(), day),
                                 dict(source=source, title=title[:160], date=day, url=url,
                                      cover_review=bool(COVER.search(title))))
            sources[source] = dict(count=count, months=sorted(dates),
                                   issue=error or ("" if dates else "Geen gedateerde resultaten"))
    output = dict(checked=str(today), until=str(until), sources=sources,
                  unverified=list(items.values()))
    OUT.write_text(json.dumps(output, ensure_ascii=False, indent=2)+"\n")
    print(len(items), "public listings", sources)


if __name__ == "__main__":
    main()
