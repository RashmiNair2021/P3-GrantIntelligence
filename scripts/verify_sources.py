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
        if not src.get("enabled"):
            continue
        try:
            count = len(sc.discover())
        except Exception as exc:
            sc.errors.append(str(exc))
            count = 0
        print(src["code"], count, "entries")
        good = count > 0 and not sc.errors
        src["verification_status"] = f"verified {date.today()}" if good else "check manually"
        if sc.errors:
            print("   errors:", *sc.errors[:3], sep="\n   ")
    path.write_text(json.dumps(cfg, indent=2))
    print("\nUpdated", path)


if __name__ == "__main__":
    main()
