"""Collect the public Bayonne School District calendar."""

from bayonne_events.spiders.ical import ICalendarSpider


class BayonneBoardOfEducationSpider(ICalendarSpider):
    name = "bayonne_board_of_education"
    source_name = "Bayonne Board of Education"
    feed_url = (
        "https://www.bboed.org/cf_calendar/feed.cfm"
        "?type=ical&feedID=E3C0D58EC5E44405AD6A31D2556243CD"
    )
