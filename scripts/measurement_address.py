"""Where the six sites live now and lived before, for read-only measurement.

The sites moved from GitHub Pages to choice-kurashi.com. Google Analytics kept
the same property, so both host names belong to one series. Search Console has
separate properties: the new address is a *domain* property shared by all six
sites, so every query must carry a page filter for exactly one site.
"""
import datetime as dt
import re

HOST = "choice-kurashi.com"
FORMER_HOST = "stusaurus.github.io"
HOSTS = (HOST, FORMER_HOST)
GSC_DOMAIN_PROPERTY = "sc-domain:" + HOST
# Food moved on 2026-12-21, the other five sites on 2026-12-22 (JST).
MOVED_ON = dt.date(2026, 12, 21)
DAILY_MOVED_ON = dt.date(2026, 12, 22)


def site_url(repo, host=HOST):
    return "https://" + host + "/" + repo + "/"


def gsc_property(site):
    """The Search Console property that holds this site's data."""
    return GSC_DOMAIN_PROPERTY if site.startswith("https://" + HOST + "/") else site


def scoped(body, site):
    """Limit a Search Analytics body to one site when its property is shared.

    An existing dimensionFilterGroups entry already names exact pages of the
    site and is kept unchanged. Former URL-prefix properties need no filter.
    """
    if gsc_property(site) == site or "dimensionFilterGroups" in body:
        return body
    return {**body, "dimensionFilterGroups": [{"groupType": "and", "filters": [{
        "dimension": "page", "operator": "includingRegex",
        "expression": "^" + re.escape(site).replace("\\-", "-")}]}]}
