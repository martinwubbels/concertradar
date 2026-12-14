"""Public page excerpts captured 2026-12-14. No network required."""
from datetime import date
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_discoveries as feed
from coverage_report import coverage
from discover_venues import agenda_links, select_links
from extract_event_details import parse_html
from promote_verified_concerts import eligible

TODAY = date(2026, 12, 14)
FIXTURES = Path(__file__).parent / "fixtures/venues-20261214.json"


class VenueTests(unittest.TestCase):
    def test_real_pages_stay_unverified(self):
        cases = json.loads(FIXTURES.read_text())
        self.assertEqual(len(cases), 9)
        with patch("extract_event_details.datetime") as clock:
            clock.now.return_value.date.return_value = TODAY
            for case in cases:
                with self.subTest(url=case["url"]):
                    rows, error = parse_html(case["html"], case["url"])
                    self.assertIsNone(error)
                    self.assertEqual([(r["name"], r["date"]) for r in rows],
                                     [(case["name"], case["date"])])
                    self.assertTrue(rows[0]["venue"])
                    self.assertIsNone(eligible(dict(rows[0], source_url=case["url"]), TODAY)[0])

    def test_vera_nested_button(self):
        href = "https://www.vera-groningen.nl/?post_type=events&p=152859&lang=en"
        links = agenda_links(f'<a class="event-link concert" href="{href}">Tramhaus'
                             '<object><a href="/tickets">Tickets</a></object></a>')
        self.assertIn(href, [link for link, _ in links])

    def test_dnk_booking_and_library_are_not_event_links(self):
        base = "https://denieuwekolk.nl/"
        links = [(base + path, "") for path in
                 ("theater/agenda/red-ons", "theater/agenda/red-ons/bestel/123", "bieb/agenda/schrijfcafe")]
        self.assertEqual([x["url"] for x in select_links("DNK Assen", base, links)], [links[0][0]])

    def test_failed_or_unchecked_is_never_healthy(self):
        data = {"venues": {"Test": dict(status="ok", candidate_links=2, links_seen=2)}}
        for results in ([], [dict(source_venue="Test", source_url="x", reason="no_music_event_schema")],
                        [dict(source_venue="Test", source_url="x", name="Band", date="2027-02-31",
                              venue="Test", confidence="review_schema")]):
            report = coverage(data, {"results":results}, {"events":[]}, TODAY, True)
            self.assertEqual(report["venues"]["Test"]["status"], "warning")

    def test_special_covers_and_shared_pages(self):
        rows = [dict(name=name, date=day, venue="Klein Paradiso", city="Echten",
                     source_url="https://delibre.nl/klein-paradiso/", confidence="review_html",
                     source_method="official_html", event_type=[])
                for name, day in [("Ode aan Prince", "2030-01-02"), ("Trio", "2030-02-03")]]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.multiple(feed, REVIEW=root/"review", CATALOG=root/"catalog", OUTPUT=root/"out"):
                feed.CATALOG.write_text('{"events":[]}')
                feed.REVIEW.write_text(json.dumps({"results":rows + rows}))
                feed.build()
                events = json.loads(feed.OUTPUT.read_text())["events"]
                self.assertEqual(len(events), 2)
                self.assertTrue(events[0]["cover_review"])
                self.assertEqual(events[0]["verification"], "candidate_unverified")
                self.assertFalse(events[1]["cover_review"])

    def test_orchestral_reinterpretation_from_hedon(self):
        # Visible heading and official subtitle on the Hedon page of 14 December.
        row = dict(name="Re:Freshed Orchestra: The Neptunes", date="2027-02-21",
                   subtitle="ORKESTRAAL EERBETOON AAN DE MUZIKALE ERFENIS VAN HIPHOP, R&B EN POP!",
                   venue="Hedon - Grote Zaal", city="Zwolle", source_venue="Hedon Zwolle",
                   source_url="https://www.hedon-zwolle.nl/voorstelling/33116/refreshed-orchestra-the-neptunes",
                   confidence="review_html", source_method="official_html", event_type=[])
        with tempfile.TemporaryDirectory() as tmp, patch.object(feed, "date") as clock:
            clock.today.return_value = TODAY
            root = Path(tmp)
            with patch.multiple(feed, REVIEW=root/"review", CATALOG=root/"catalog", OUTPUT=root/"out"):
                feed.CATALOG.write_text('{"events":[]}')
                feed.REVIEW.write_text(json.dumps({"results":[row]}))
                feed.build()
                event, = json.loads(feed.OUTPUT.read_text())["events"]
                self.assertTrue(event["cover_review"])
                self.assertTrue(event["review_required"])
                self.assertIsNone(eligible(row, TODAY)[0])
