#!/usr/bin/env python3
"""Read-only comparison of public official event pages with the catalog.

Changes are suggestions, never automatic edits to ticket prices or bookings.
Uses schema.org event data where available. Generic venue home pages are ignored.
"""
import json
import os
import sys
import re
import unicodedata
import time
from http.client import HTTPException
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from extract_event_details import read_page

CATALOG = ROOT / "data/concerts.json"
OUT = ROOT / "data/changes.json"
MAX_CHECKS = 65

def is_event_link(url):
    try:
        parsed = urlsplit(url)
        parts = [x for x in parsed.path.split("/") if x]
        if parsed.scheme != "https" or not parsed.hostname or len(parts) < 2:
            return False
        # Exclude marketing home pages that return unrelated "first event" schema.
        return any(s in parsed.path.lower() for s in (
            "/programma/", "/agenda/", "/events/", "/event/",
            "/voorstelling/", "/produktion/", "/productie/", "/veranstaltung/", "/termin/"))
    except ValueError:
        return False

def comparable_names(a,b):
    def normalize(s):
        txt=unicodedata.normalize("NFKD",str(s or "")).casefold()
        return re.sub(r"[^a-z0-9]+"," ",txt).strip()
    x,y=normalize(a),normalize(b)
    if not x or not y:return False
    return x==y or (min(len(x),len(y))>=7 and (x in y or y in x))

def build(catalog, previous, fetch, now, full=False, limit=MAX_CHECKS, delay=0):
    """Rotate oldest checks first and retain still-open alerts on failed reads."""
    today = now.date().isoformat()
    stamp = now.isoformat()
    events = [e for e in catalog.get("events", []) if e.get("date", "") >= today
              and e.get("link_status") != "venue_or_generic" and is_event_link(e.get("url", ""))]
    valid_ids = {e["id"] for e in events}
    checks = {k: v for k, v in previous.get("checks", {}).items() if k in valid_ids}
    retained = {a["id"]: a for a in previous.get("alerts", []) if a.get("id") in valid_ids}
    events.sort(key=lambda e: (checks.get(e["id"], ""), e["date"], e["id"]))
    selected = events if full else events[:limit]
    stats = {"checked": 0, "matched": 0, "unreadable": 0, "mismatch": 0}
    for e in selected:
        stats["checked"] += 1
        checks[e["id"]] = stamp
        try:
            found, error = fetch(e["url"])
            matching = [x for x in found if comparable_names(x.get("name"), e["name"])]
            same = [x for x in matching if x.get("date") == e["date"]]
            candidates = same or matching
            # Multiple possible dates / event blobs are not reliable evidence.
            if len(candidates) != 1 or not candidates[0].get("date"):
                stats["unreadable"] += 1
                continue
            x = candidates[0]
            stats["matched"] += 1
            diffs = []
            if x["date"] != e["date"]:
                diffs.append(f"Datum eerder {e['date']}, pagina {x['date']}")
            if x.get("city") and e.get("city") and not x.get("location_inferred") and x["city"].casefold().strip() != e["city"].casefold().strip():
                diffs.append(f"Plaats eerder {e['city']}, pagina {x['city']}")
            if e.get("price") is not None and x.get("price") is not None:
                if x.get("currency") == "EUR" and abs(float(e["price"])-float(x["price"])) > 0.01:
                    diffs.append(f"Prijs eerder €{e['price']}, pagina €{x['price']}")
            if x.get("availability") == "SoldOut" and e.get("priority") != "UITVERKOCHT":
                diffs.append("Officiële metadata meldt uitverkocht")
            if x.get("cancelled"):
                diffs.append("Bron meldt annulering of uitstel; controleer de officiële pagina")
            if diffs:
                stats["mismatch"] += 1
                retained[e["id"]] = {"id": e["id"], "name": e["name"], "date": e["date"],
                    "url": e["url"], "description": "; ".join(diffs), "checked_at": stamp}
            else:
                retained.pop(e["id"], None)
        except (OSError, HTTPException, ValueError, TypeError, AttributeError) as exc:
            stats["unreadable"] += 1
            print(f"Skipped {e.get('id')}: {type(exc).__name__}: {exc}")
        if delay:
            time.sleep(delay)
    return {"generated_at": stamp, "type": "unverified_changes_only",
            "description": "Candidates for manual verification. Failed or unselected checks do not clear alerts.",
            "stats": stats, "eligible_count": len(events), "checks": checks,
            "alerts": sorted(retained.values(), key=lambda a: (a["date"], a["id"]))}


def main():
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    previous = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    out = build(catalog, previous, read_page, datetime.now(timezone.utc),
                full=bool(os.getenv("FULL_AUDIT")), delay=0.15)
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print(out["stats"])


if __name__ == "__main__":
    main()
