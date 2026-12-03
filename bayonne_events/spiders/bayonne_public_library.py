"""Collect the public Bayonne Public Library LibCal calendar."""

from bayonne_events.spiders.ical import ICalendarSpider


class BayonnePublicLibrarySpider(ICalendarSpider):
    name = "bayonne_public_library"
    source_name = "Bayonne Public Library"
    feed_url = "https://bayonnelibrary.libcal.com/ical_subscribe.php?src=p&cid=17197"
