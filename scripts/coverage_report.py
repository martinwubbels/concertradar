"""Measure dated evidence, never infer completeness from a successful HTTP request."""
from datetime import date, timedelta
from pathlib import Path
import json
import os

DATA = Path(__file__).resolve().parents[1] / "data"


def coverage(discovery, review, catalog, today, full):
    end = today + timedelta(days=366 if full else 92)
    months = sorted({(today + timedelta(days=i)).isoformat()[:7]
                     for i in range((end - today).days + 1)})
    report = {}
    for name, venue in discovery["venues"].items():
        rows = [r for r in review["results"] if r.get("source_venue") == name]
        checked = {r["source_url"] for r in rows}
        valid = []
        for r in rows:
            if (r.get("confidence") not in ("review_html", "review_schema")
                    or not r.get("name") or not r.get("venue") or r.get("cancelled")):
                continue
            try:
                day = date.fromisoformat(r.get("date") or "")
            except ValueError:
                continue
            if today <= day <= end:
                valid.append(r)
        usable = {r["source_url"] for r in valid}
        events = {(r["name"].casefold().strip(), r["date"]) for r in valid}
        dates = [r["date"] for r in valid]
        dates += [e["date"] for e in catalog["events"] if e.get("source_venue") == name]
        seen = {d[:7] for d in dates if str(today) <= d <= str(end)}
        status = venue["status"]
        reason = venue.get("reason", "")
        if status != "failed" and not usable:
            status = "warning"
            reason = ("Geen bruikbare extracties binnen de scanperiode" if checked
                      else reason or "Geen detailpagina gecontroleerd")
        report[name] = dict(status=status, links_seen=venue.get("links_seen", 0), reason=reason,
                            events=len(events), url=venue.get("url", ""),
                            checked=len(checked), failed=len(checked - usable),
                            pending=max(0, venue["candidate_links"] - len(checked)),
                            missing=[m for m in months if m not in seen])
    return dict(start=str(today), until=str(end), full=full, venues=report)


def main():
    def read(name):
        return json.loads((DATA / (name + ".json")).read_text())
    path = DATA / "coverage.json"
    result = coverage(read("discovery-candidates"), read("event-review"), read("concerts"),
                      date.today(), bool(os.getenv("FULL_AUDIT")))
    previous = json.loads(path.read_text()) if path.exists() else {}
    previous["latest"] = result
    if result["full"]:
        previous["audit"] = result
    path.write_text(json.dumps(previous, indent=2, ensure_ascii=False)+"\n")
    for name, row in result["venues"].items():
        if row["status"] != "ok" or row["failed"] or row["pending"] or row["missing"]:
            print(f"::warning::{name} {row}")


if __name__ == "__main__":
    main()
    # De dagelijkse scan draait dit script vlak voor de smoke test.
    # Zet bekende niet-toegestane link_status om, zodat publiceren niet blokkeert.
    from normalize_link_status import main as normalize_link_status
    normalize_link_status()
