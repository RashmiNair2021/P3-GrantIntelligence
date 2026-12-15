from datetime import date
import json
from database.schemas import FundingSchema
from processing.deadline_validator import classify_status
from scrapers.anrf_scraper import ANRFScraper
from scrapers.dst_scraper import DSTScraper


def test_anrf_feed_window():
    rows = [{"1": ["AI for Science and Engineering", "AISE", "2026/11/20 15:50:00",
                    "2026/12/21 16:59:59", "/ANRF/aise_anrf"]}]
    raw = "var schemeobj = " + json.dumps({"items": rows})
    url = "https://www.anrfonline.in/ANRF/resources/app_srv/serb/gl/jssrc/schemeinterval.js"
    it, = ANRFScraper.parse_feed(raw, url, today=date(2026,12,15))
    assert it.closes_at == "2026-12-21T16:59:59+05:30"
    assert not ANRFScraper.parse_feed(raw, url, today=date(2026,12,22))


def test_dst_detail():
    item = DSTScraper.from_post(dict(ID=42165, post_name="csri-post-doctoral-fellowship-csri-pdf",
        acf_data={"title":"CSRI-Post Doctoral Fellowship (CSRI-PDF)",
                  "long_description":"Last Date of Proposal Submission: 31 December 2026"}),
        "https://www.dst.gov.in/offerings/call-for-proposals")
    assert item.url.endswith("UjNxIDNtQWa")
    assert item.closing_hint == date(2026,12,31)


def test_stale_and_conflicting_dates():
    s = FundingSchema(closing_date=date(2027,1,1), last_verified="2026-12-15")
    assert classify_status(s,date(2026,12,17)) == "verification_required"
    s.date_conflict = True
    assert classify_status(s,date(2026,12,15)) == "verification_required"
