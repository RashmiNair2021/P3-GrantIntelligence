"""Generic listing scraper used for portals added from the admin dashboard
(BIRAC, Startup India, MeitY, MSME, AIM, TDB, MSInS, iDEX, state portals)."""
from scrapers.base_scraper import BaseScraper


class GenericListingScraper(BaseScraper):
    code = "GENERIC"
