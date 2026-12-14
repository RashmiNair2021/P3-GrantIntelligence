"""Check official portal URLs, robots.txt and call-listing pages before enabling scrapers.

Run from a machine with internet access:  python -m scripts.verify_sources
Prints reachability, robots permission and how many call links each listing page yields,
then marks verified sources in config/websites.json (verification_status).
"""
import json
from datetime import date

from config.settings import BASE_DIR
from scrapers.scraper_manager import build_scraper


def main() -> None:
    path = BASE_DIR / "config" / "websites.json"
    cfg = json.loads(path.read_text())
    for src in cfg["sources"]:
        sc = build_scraper(src)
        report = []
        for url in [src["home_url"], *src.get("listing_urls", [])]:
            ok_robots = sc.allowed(url)
            r = sc.fetch(url) if ok_robots else None
            n = len(sc.parse_listing(__import__("bs4").BeautifulSoup(r.text, "lxml"), url)) if r is not None else 0
            report.append((url, ok_robots, r.status_code if r is not None else None, n))
            print(f"{src['code']:<12} robots={'ok' if ok_robots else 'DISALLOWED':<10} "
                  f"status={report[-1][2]}  call_links={n:<4} {url}")
        good = any(x[2] == 200 and x[3] > 0 for x in report)
        src["verification_status"] = f"verified {date.today()}" if good else "check manually"
        if sc.errors:
            print("   errors:", *sc.errors[:3], sep="\n   ")
    path.write_text(json.dumps(cfg, indent=2))
    print("\nUpdated", path)


if __name__ == "__main__":
    main()
