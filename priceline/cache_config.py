"""Cache TTL per /priceline/* endpoint (cache.py, keyed on the validated
params). Prices move through the day, so everything priced is kept for
minutes; what describes a place or a hotel is kept for hours.

Shared rows: hotels/search and hotels/filters slice ONE cached listing
answer per search page; hotels/details and hotels/reviews share the
review page that carries the hotel's rating; every page, filter and sort
of a cars/search is cut from ONE cached car list.
"""
from datetime import timedelta

# Suggestion lists, a city at a point, a city's top places: reference data.
PLACES_CACHE = timedelta(days=1)
# The place a `location` text resolves to (its first suggestion).
PLACE_LOOKUP_CACHE = timedelta(days=1)
# One page of a hotel search: rates and availability change within the hour.
HOTEL_SEARCH_CACHE = timedelta(minutes=15)
# A hotel's description, photos, amenities and policies change rarely.
HOTEL_DETAILS_CACHE = timedelta(hours=12)
# Rooms and rates of one stay: sold and repriced all day.
HOTEL_ROOMS_CACHE = timedelta(minutes=10)
# New reviews arrive a few times a day on a busy hotel.
HOTEL_REVIEWS_CACHE = timedelta(hours=6)
# Similar hotels with their prices for a stay.
HOTEL_SIMILAR_CACHE = timedelta(minutes=30)
# A city's price range per date: an aggregate the site itself updates slowly.
HOTEL_CALENDAR_CACHE = timedelta(hours=3)
# Fares and seat counts move minute by minute; a flight token also has to
# be alive when the caller sends it to flights/details.
FLIGHT_SEARCH_CACHE = timedelta(minutes=5)
# One fare by its token: as short-lived as the search that produced it.
FLIGHT_DETAILS_CACHE = timedelta(minutes=5)
# The cheapest fare per day comes from other visitors' recent searches.
FLIGHT_CALENDAR_CACHE = timedelta(hours=1)
# The whole car list of a search (5-20 MB upstream): every page and filter
# of it is served from this row.
CAR_SEARCH_CACHE = timedelta(minutes=15)
# The rental companies: a reference list.
CAR_COMPANIES_CACHE = timedelta(days=1)
