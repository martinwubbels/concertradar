#!/usr/bin/env python3
"""Zet bekende niet-toegestane link_status om, zonder de smoke test te verruimen.

artist_tour, artist_page en official_agenda worden venue_or_generic,
tenzij de URL duidelijk een specifieke eventpagina is. Dan wordt het event_page_unverified.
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
        return "event_page_unverified"
    return "venue_or_generic"


def normalize_catalog(data):
    """Only repair known legacy labels; keep all IDs and unrelated fields."""
    changes = []
    for event in data["events"]:
        old = event.get("link_status")
        new = replacement_for(event)
        if new is not None and new != old:
            event["link_status"] = new
            changes.append((event["id"], event.get("name"), old, new))
    return changes


def main():
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    changes = normalize_catalog(data)
    if changes:
        temporary = CATALOG.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(CATALOG)
    for event_id, name, old, new in changes:
        print(f"{name} ({event_id}): {old} -> {new}")
    print(f"{len(changes)} bekende legacy linkstatussen gecorrigeerd.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
