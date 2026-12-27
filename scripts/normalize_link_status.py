#!/usr/bin/env python3
"""Zet bekende niet-toegestane link_status om, zonder de smoke test te verruimen.

artist_tour, artist_page en official_agenda worden venue_or_generic,
tenzij de URL duidelijk een specifieke eventpagina is. Dan wordt het event_page.
Andere onbekende statussen blijven staan, zodat de controle ze blijft afkeuren.
"""
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data" / "concerts.json"

ALLOWED = {"event_page", "event_page_unverified", "venue_or_generic"}
REWRITE = {"artist_tour", "artist_page", "official_agenda"}
EVENT_MARKERS = {
    "agenda",
    "events",
    "event",
    "programma",
    "voorstelling",
    "voorstellingen",
    "veranstaltung",
    "concerten",
    "concert",
    "produktion",
}
LISTING = {
    "liste",
    "list",
    "seite",
    "page",
    "pages",
    "archief",
    "archive",
    "kalender",
    "calendar",
    "overzicht",
    "all",
    "maand",
    "month",
}
LANG = {"nl", "en", "de", "fr"}


def clear_event_page(url):
    """True alleen als het pad duidelijk één optreden aanwijst."""
    if not isinstance(url, str) or not url.startswith("https://"):
        return False
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    segs = [part.lower() for part in parsed.path.split("/") if part]
    if segs and segs[0] in LANG:
        segs = segs[1:]
    if len(segs) < 2 or segs[0] not in EVENT_MARKERS:
        return False
    rest = segs[1:]
    if any(part in LISTING for part in rest):
        return False
    if not any(any(ch.isalpha() for ch in part) for part in rest):
        return False
    return True


def replacement_for(event):
    status = event.get("link_status")
    if status not in REWRITE:
        return None
    if clear_event_page(event.get("url")):
        return "event_page"
    return "venue_or_generic"


def replace_status_in_block(raw, event_id, old, new):
    marker = '"id": "%s"' % event_id
    start = raw.find(marker)
    if start < 0 or raw.find(marker, start + 1) >= 0:
        raise SystemExit("Kan concert %s niet eenduidig vinden in data/concerts.json" % event_id)
    end = raw.find("\n    }", start)
    if end < 0:
        raise SystemExit("Kan het blok van concert %s niet afbakenen" % event_id)
    block = raw[start:end]
    old_line = '"link_status": "%s"' % old
    if block.count(old_line) != 1:
        raise SystemExit("Kan link_status van concert %s niet eenduidig aanpassen" % event_id)
    block = block.replace(old_line, '"link_status": "%s"' % new, 1)
    return raw[:start] + block + raw[end:]


def main():
    raw = CATALOG.read_text(encoding="utf-8")
    data = json.loads(raw)
    changes = []
    for event in data["events"]:
        new = replacement_for(event)
        if new is None or new == event.get("link_status"):
            continue
        changes.append((event["id"], event.get("name"), event.get("link_status"), new, event.get("url")))
    for event_id, _name, old, new, _url in changes:
        raw = replace_status_in_block(raw, event_id, old, new)
    if changes:
        CATALOG.write_text(raw, encoding="utf-8")
    if not changes:
        print("Geen niet-toegestane link_status omgezet.")
        return 0
    print("Omgezette link_status:")
    for event_id, name, old, new, url in changes:
        print("- %s (%s): %s -> %s | %s" % (name, event_id, old, new, url))
    return 0


if __name__ == "__main__":
    sys.exit(main())
