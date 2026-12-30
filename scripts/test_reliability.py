"""Regression tests for source rotation, data safety and venue fixes."""
import copy
import json
import tempfile
import unittest
from datetime import datetime, timezone, date
from pathlib import Path
from unittest.mock import patch

import normalize_link_status as norm
import check_concert_changes as changes
import check_sources as sources
import build_discoveries as feed
import discover_venues as discover
from extract_event_details import Metadata, parse_html
from watch import listings

NOW = datetime(2026, 12, 30, tzinfo=timezone.utc)

def record(i=1):
    return {"id": f"act-{i}", "name": f"Artist {i}", "date": "2027-01-23",
            "city": "Hoogeveen", "venue": "Het Podium", "price": 20,
            "url": f"https://hetpodium.nl/agenda/artist-{i}", "link_status": "event_page"}

class ReliabilityTests(unittest.TestCase):
    def test_normalization_preserves_catalog_and_rejects_unknown(self):
        data = {"events": [{"link_status": "official_agenda", **{k:v for k,v in record().items() if k != "link_status"}},
                           {**record(2), "link_status":"artist_tour", "url":"https://artist.nl/tour"},
                           {**record(3), "link_status":"unknown"}]}
        before = copy.deepcopy(data)
        self.assertEqual(len(norm.normalize_catalog(data)), 2)
        self.assertEqual([x["link_status"] for x in data["events"]], ["event_page_unverified", "venue_or_generic", "unknown"])
        for x,y in zip(data["events"], before["events"]):
            self.assertEqual({k:v for k,v in x.items() if k!="link_status"}, {k:v for k,v in y.items() if k!="link_status"})
        self.assertFalse(norm.normalize_catalog(data))

    def test_change_rotation_and_retained_alert(self):
        catalog = {"events": [record(i) for i in range(1, 5)]}
        seen = []
        def fetch(url):
            seen.append(url)
            row = next(e for e in catalog["events"] if e["url"] == url)
            return [{**row, "availability": "SoldOut", "currency": "EUR"}], None
        first = changes.build(catalog, {}, fetch, NOW, limit=2)
        self.assertEqual(len(first["alerts"]), 2)
        old_urls = seen[:]
        seen.clear()
        later = NOW.replace(day=31)
        second = changes.build(catalog, first, fetch, later, limit=2)
        self.assertFalse(set(old_urls) & set(seen))
        self.assertEqual(len(second["alerts"]), 4)
        third = changes.build(catalog, second, lambda url: ([], "missing"), later, full=True)
        self.assertEqual(len(third["alerts"]), 4)
        self.assertEqual(third["stats"]["unreadable"], 4)
        fourth = changes.build(catalog, third, lambda url: ([next(e for e in catalog["events"] if e["url"] == url)], None), later, full=True)
        self.assertFalse(fourth["alerts"])

    def test_ambiguous_change_not_reported(self):
        row = record()
        out = changes.build({"events":[row]}, {}, lambda _: ([{**row,"date":"2027-02-02"},{**row,"date":"2027-03-03"}], None), NOW)
        self.assertEqual(out["stats"]["unreadable"], 1)
        self.assertFalse(out["alerts"])

    def test_unavailable_source_does_not_clear_alert(self):
        row = record()
        before = {"alerts":[{"id":row["id"], "name":row["name"], "kind":"changed"}]}
        out = sources.build([row], before, lambda _: [], NOW.isoformat())
        self.assertEqual(out["alerts"], before["alerts"])

    def test_venue_urls_and_html(self):
        venues = dict(discover.VENUES)
        self.assertEqual(venues["Het Podium Hoogeveen"], "https://hetpodium.nl/agenda")
        capitol = venues["Capitol Nordhorn"]
        links = [(capitol+"seite/2/", "Weiter"), ("https://www.capitol-nordhorn.de/veranstaltung/tokunbo/", "TOKUNBO")]
        self.assertEqual(len(discover.select_links("Capitol Nordhorn", capitol, links)), 1)
        for url, html, artist, city in [
          ("https://hetpodium.nl/agenda/erwin-nyhoff-the-prodigal-sons", "<h1>Erwin Nyhoff</h1><h2>&amp; The Prodigal Sons</h2><p>za 23 januari 2027 20.30 uur</p>", "Erwin Nyhoff", "Hoogeveen"),
          ("https://www.capitol-nordhorn.de/veranstaltung/tokunbo/", "<h1>TOKUNBO</h1><p>18. April 2027 - 20:00</p>", "TOKUNBO", "Nordhorn")]:
            rows, _ = parse_html(html, url)
            self.assertEqual(len(rows), 1)
            self.assertEqual((rows[0]["name"], rows[0]["city"], rows[0]["confidence"]), (artist, city, "review_html"))

    def test_shared_programme_does_not_hide_other_event(self):
        url = "https://www.devegafabriek.nl/muzikaal-menu/"
        row = {"name":"Band A","date":"2030-01-02","venue":"De Vegafabriek","city":"Nijeveen","source_url":url,"confidence":"review_html","source_method":"official_html"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.multiple(feed, REVIEW=root/"review", CATALOG=root/"catalog", OUTPUT=root/"out"):
                feed.CATALOG.write_text(json.dumps({"events":[{"name":"Other Act","date":"2030-01-02","url":url}]}))
                feed.REVIEW.write_text(json.dumps({"results":[row,{**row,"name":"Band B"}]}))
                feed.build()
                self.assertEqual(len(json.loads(feed.OUTPUT.read_text())["events"]), 2)

    def test_artist_dates_are_explicit(self):
        rows = list(listings("Hiqpy", "https://www.hiqpy.nl/", "<h4>14 jan 2027</h4><h4>Eurosonic Noorderslag</h4><p>9 mei</p>"))
        self.assertIn(("Hiqpy · tourdatum","2027-01-14","https://www.hiqpy.nl/"), rows)
        self.assertNotIn("2027-05-09", [x[1] for x in rows])

if __name__ == "__main__":
    unittest.main()
