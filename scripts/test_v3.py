import json
import unittest
from datetime import date
from unittest.mock import patch

import discover_venues as discover
from coverage_report import coverage
from extract_event_details import parse_html, CATALOG
from promote_verified_concerts import duplicates, official_page, eligible
from quality import COVER
from watch import listings


class V3Tests(unittest.TestCase):
    def test_hedon_cards_and_angular_detail(self):
        for number, name, label, day in (
            (33158, "Hiqpy", "zo 2 mei", "2027-05-02"),
            (33156, "Stone Foundation", "do 30 sep.", "2027-09-30"),
            (32901, "Bettie Serveert", "za 12 jun.", "2027-06-12"),
        ):
            url = f"https://www.hedon-zwolle.nl/voorstelling/{number}/" + name.lower().replace(" ", "-")
            state = json.dumps({"detail": {"b": dict(id=number, title=name, eventDate=day)}})
            html = (f"<h1>{name}</h1> Datum {label} Locatie Hedon - Grote Zaal Concert"
                    f"<h2>Meer zoals</h2><h1>Andere band</h1>Datum ma 1 jan."
                    f'<script id="ng-state">{state}</script>')
            with patch("extract_event_details.datetime") as clock:
                clock.now.return_value.date.return_value = date(2026, 12, 14)
                rows, _ = parse_html(html, url)
                self.assertEqual(rows[0]["date"], day)
                self.assertFalse(rows[0]["date_year_inferred"])
                self.assertFalse(parse_html(html.replace(day, "2028-01-01"), url)[0])
            found = [e for e in json.loads(CATALOG.read_text())["events"] if e["url"] == url]
            self.assertEqual([e["date"] for e in found], [day])

    def test_pagination_loop_and_jsonld(self):
        page = "https://example.org/agenda/"
        html = '<a rel="next" href="?page=2">›</a><a href="/event/a">A</a>'
        more = ('<script type="application/ld+json">{"itemListElement":[{"item":'
                '{"name":"B","startDate":"2027-05-02","url":"/event/b"}}]}</script>'
                '<a href="?page=2">Next</a><a href="/event/{{ item }}">Template</a>')
        with patch.object(discover, "fetch", side_effect=[(page, html), (page+"?page=2", more)]) as fetch:
            self.assertEqual([x["title"] for x in discover.collect("Test", page)], ["A", "B"])
            self.assertEqual(fetch.call_count, 2)

    def test_dynamic_metropool(self):
        url = "https://metropool.nl/agenda"
        html = '<a class="ticket-row" data-current-page="1" href="/agenda/a">A</a>'
        with patch.object(discover, "fetch", side_effect=[(url, html), (url, '<a href="/agenda/b">B</a>')]) as fetch:
            self.assertEqual(len(discover.collect("Metropool", url)), 2)
            self.assertIn("pNumber=2", fetch.call_args.args[0])

    def test_rejections(self):
        url = "https://www.meppen-theater.de/termin/horszowski-trio-2/"
        self.assertTrue(official_page(url))
        row = dict(name="Horszowski Trio", date="2027-01-01", venue="Theater", city="Meppen",
                   confidence="review_schema", event_type=["Event"], source_url=url, schema_url=url)
        self.assertEqual(eligible(row, date(2026, 12, 14))[1], "music_type_not_confirmed")
        for title in ("Call It Off plays Taylor Swift", "Queen coverband", "Tribute Night", "Ode aan Prince"):
            self.assertTrue(COVER.search(title))
        self.assertFalse(COVER.search("Undercover"))
        self.assertTrue(duplicates([dict(row, name="Horszowski Trio + A")],
                                   dict(row, name="Horszowski Trio + B", url=url)))

    def test_annual_gaps(self):
        data = {"venues": {"Test": dict(status="warning", candidate_links=2)}}
        review = {"results": [dict(source_venue="Test", source_url="x")]}
        report = coverage(data, review, {"events":[]}, date(2026, 12, 14), True)
        row = report["venues"]["Test"]
        self.assertEqual((row["pending"], row["failed"]), (1, 1))
        self.assertIn("2027-12", row["missing"])

    def test_independent_public_listing(self):
        html = '<a href="/nl/gig/abc_2027-05-02_hedon.nl">Hiqpy</a>'
        rows = list(listings("Zwolle", "https://muziekladder.nl", html*3))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][:2], ("Hiqpy", "2027-05-02"))

    def test_venue_category_blocks_tribute(self):
        url = "https://metropool.nl/agenda/pink-floyd-project"
        event = {"name":"Pink Floyd Project", "@type":"TheaterEvent", "startDate":"2027-01-09",
                 "location":{"name":"Metropool","address":{"addressLocality":"Hengelo"}}, "url":url}
        html = ('<a data-event-name="Pink Floyd Project" data-event-category="Concert" '
                'data-event-category2="Tribute"></a><script type="application/ld+json">'
                + json.dumps(event) + '</script>')
        row = parse_html(html, url)[0][0]
        row.update(source_url=url, confidence="review_schema")
        self.assertEqual(eligible(row, date(2026, 12, 14))[1], "cover_or_tribute")

    def test_zero_keeps_history(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"scan.json"
            out.write_text('{"venues":{"Empty":{"last_ok_at":"2026-01-01"}}}')
            with patch.multiple(discover, OUT=out, VENUES=[("Empty","https://example.org")]), patch.object(discover, "collect", return_value=[]):
                discover.main()
            result = json.loads(out.read_text())
            self.assertEqual(result["summary"]["venues_warning"], 1)
            self.assertEqual(result["venues"]["Empty"]["last_ok_at"], "2026-01-01")
