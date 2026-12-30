"""First-party programme layouts. Output stays in the review queue."""
import html
import re
from datetime import date, timedelta
from urllib.parse import urlsplit

MONTH = {v: i for group in (
    "jan feb mrt apr mei jun jul aug sep okt nov dec",
    "jan feb mar apr may jun jul aug sep oct nov dec",
    "jan feb mär apr mai jun jul aug sep okt nov dez",
    "jan feb maa apr mei jun jul aug sep okt nov dec"
) for i, v in enumerate(group.split(), 1)}
WEEK = {v: i for group in ("ma di wo do vr za zo", "mon tue wed thu fri sat sun",
                            "mo di mi do fr sa so") for i, v in enumerate(group.split())}


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def dates(day, month, year, today, weekday=None):
    num = MONTH.get(month[:3].lower())
    if not num:
        return []
    choices = []
    for y in [int(year)] if year else (today.year, today.year + 1):
        try:
            d = date(y, num, int(day))
        except ValueError:
            continue
        if weekday and d.weekday() != WEEK.get(weekday.lower()):
            continue
        if year or today <= d <= today + timedelta(days=366):
            choices.append(d)
    return choices if len(choices) == 1 else []


def programme(source, page, url, today):
    u = urlsplit(url)
    host = u.hostname.removeprefix("www.")
    body = " ".join(" ".join(page.visible).split())
    headings = [" ".join(" ".join(h).split()) for h in page.headings]
    title = next((h for h in headings if h), "")
    rows = []

    def add(name, venue, city, day, month, year=None, weekday=None, genre=""):
        for d in dates(day, month, year, today, weekday):
            if name.strip():
                rows.append(dict(name=name.strip(), venue=venue, city=city, date=str(d),
                                 date_year_inferred=not year, genre=genre,
                                 confidence="review_html", source_method="official_html",
                                 event_type=[]))

    if host == "vera-groningen.nl" and u.path.startswith("/events/"):
        main = source.split('<h3 class="artist', 1)
        if len(main) == 2:
            stamp = re.search(r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\w+ (\d{1,2}) (\w+)$", clean(main[0])[-60:], re.I)
            name = clean(main[1].split(">", 1)[-1].split("</h3>", 1)[0].split("<sup")[0])
            if stamp:
                nonmusic = re.search("Zienema|Exhibition|Clubquiz", body[:380], re.I)
                add(name, "VERA", "Groningen", stamp[2], stamp[3], weekday=stamp[1],
                    genre="film of expositie" if nonmusic else "")
    elif host == "nijend24.nl" and title:
        match = re.search(r"^(.+?) (\d{1,2}) ([a-z]+)(?: (20\d\d))?\b", title, re.I)
        if match:
            add(match[1], "Nijend24", "Anderen", *match.groups()[1:])
    elif host == "atlastheater.nl" and u.path.startswith("/voorstellingen/"):
        def field(key):
            m = re.search(r'class="performance-' + key + r'">([^<]+)', source)
            return clean(m[1]) if m else ""
        stamp = re.search(r'class="perf-date perf-page">\s*(\w{2}) (\d+) (\w+) (20\d\d)', source)
        if stamp:
            name = " – ".join(filter(None, (field("artist"), field("title"))))
            add(name, "ATLAS Theater", "Emmen", stamp[2], stamp[3], stamp[4], stamp[1], field("genre"))
    elif host == "alteweberei.de" and u.path.startswith("/produktion/"):
        for day, month, year in re.findall(r'class="aw-dates-(?:single|row)__date">[^<]*?, (\d+)\. (\w+) (20\d\d)', source):
            add(title, "Alte Weberei", "Nordhorn", day, month, year)
    elif host == "emslandarena.com" and 'class="event-header"' in source:
        header = clean(source.split('class="pull-left event-date">')[-1][:420])
        match = re.match(r"(\w{2}) (\d+) (\w+) (20\d\d)", header)
        if match:
            add(title, "EmslandArena", "Lingen", match[2], match[3], match[4], match[1],
                genre="sport" if "<strong>SPORT</strong>" in source else "")
    elif host == "devegafabriek.nl" and u.path == "/muzikaal-menu/":
        for day, month, year, name in re.findall(r"(\d{1,2}) (\w+) (20\d\d) (.{1,110}?) Aanvang concert:", body):
            add(name.removesuffix(" Kaashal, Kolderveen"), "De Vegafabriek", "Nijeveen", day, month, year)
    elif host == "hetpodium.nl" and re.fullmatch(r"/agenda/[^/]+/?", u.path) and len(headings) == 1 and title:
        # Official event detail uses an explicit Dutch weekday/date/year/time.
        after = body.partition(title)[2][:450]
        hits = re.findall(r"\b(ma|di|wo|do|vr|za|zo)\.? (\d{1,2}) (\w+) (20\d\d) \d{1,2}[.:]\d{2}", after, re.I)
        if len(set(hits)) == 1:
            weekday, day, month, year = hits[0]
            add(title, "Het Podium", "Hoogeveen", day, month, year, weekday.lower())
    elif host == "capitol-nordhorn.de" and re.fullmatch(r"/veranstaltung/[^/]+/?", u.path) and len(headings) == 1 and title:
        after = body.partition(title)[2][:350]
        hits = re.findall(r"\b(\d{1,2})\. (\w+) (20\d\d)\s*[-–]\s*\d{1,2}:\d{2}", after)
        if len(set(hits)) == 1:
            day, month, year = hits[0]
            add(title, "Capitol", "Nordhorn", day, month, year)
    elif host == "delibre.nl" and u.path == "/klein-paradiso/":
        for name, info in re.findall(r'<p class="[^"]*has-large-font-size">(.*?)</p>\s*<p class="[^"]*has-medium-font-size">(.*?)</p>', source, re.S):
            match = re.match(r"(ma|di|wo|do|vr|za|zo)\w+ (\d+) (\w+) \d+:\d+", clean(info), re.I)
            if match:
                add(clean(name), "Klein Paradiso", "Echten", match[2], match[3], weekday=match[1])
    return rows


def fill_location(event, url, source):
    """Missing schema location is a venue hint only, never automatic approval."""
    u = urlsplit(url)
    if event.get("venue") or not event.get("name"):
        return
    for host, prefix, venue, city in (
        ("denieuwekolk.nl", "/theater/agenda/", "DNK", "Assen"),
        ("podiumzuidhaege.nl", "/a/", "Podium Zuidhaege", "Assen"),
        ("hetpodium.nl", "/agenda/", "Het Podium", "Hoogeveen"),
        ("capitol-nordhorn.de", "/veranstaltung/", "Capitol", "Nordhorn"),
    ):
        if u.hostname.removeprefix("www.") == host and u.path.startswith(prefix):
            if venue == "DNK":
                badges = re.findall(r">([^<>]+)</div>", source.partition("<h1")[0][-1000:])
                if badges:
                    event["genre"] = clean(badges[-1])[:60]
            event.update(venue=venue, city=city, location_inferred=True,
                         confidence="review_html", source_method="official_html")
