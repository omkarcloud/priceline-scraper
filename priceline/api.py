"""The /priceline/* endpoint functions (route_glue's route_table calls them
with the schema's loaded kwargs). Every endpoint caches through
cache.cached_call keyed on the validated params.

What is shared:
  * hotels/search and hotels/filters slice ONE cached listing answer per
    search page (`_listing`): the filter options ride on every page the
    site returns;
  * a `location` given as text is looked up once (`_place_for`): its first
    suggestion decides how the site is asked (a city, the hotels around a
    place or an airport, a city with one hotel pinned first);
  * hotels/details adds the hotel's rating from the cached first review
    page, which hotels/reviews serves too;
  * cars/search cuts every page, filter and sort from ONE cached car list
    per search (`_car_list`): the site sends the whole list in one answer
    and filters it in the browser.
"""
from datetime import date, timedelta

from cache import cached_call
from priceline import cache_config as ttl
from priceline import parsers, refs
from priceline.fetch import (FLIGHT_PAGE_SIZE, HOTEL_PAGE_SIZE, MAX_REVIEWS, REVIEW_PAGE_SIZE, PricelineNotFound, PricelineUpstreamError, fetch_airports, fetch_car_companies,
                             fetch_car_places, fetch_cars, fetch_city_at, fetch_flight_details,
                             fetch_flight_price_guide, fetch_flights, fetch_hotel_content, fetch_hotel_listings,
                             fetch_hotel_places, fetch_hotel_price_guidance, fetch_hotel_reviews,
                             fetch_hotel_rooms, fetch_similar_hotels, fetch_top_places, flight_slice)

CAR_PAGE_SIZE = 100          # cars per page of our own paging over the site's one list
CALENDAR_SPAN_DAYS = 31      # the site answers at most this many days of prices per call


def _pages(total, page_size):
    return -(-total // page_size) if total else 0


def _pagination(page, page_size, total):
    return {"page": page, "items_per_page": page_size, "total_pages": _pages(total, page_size),
            "total_count": total}


# ---- places --------------------------------------------------------------------------

def _hotel_places(query):
    return parsers.parse_hotel_places(fetch_hotel_places(query))


def _suggestions(namespace, query, fn):
    results = cached_call(namespace, {"query": query.lower()}, fn, ttl.PLACES_CACHE)
    return {"query": query, "count": len(results), "results": results}


def locations_autocomplete(query):
    """Cities, places, airports and hotels that match a text, as the hotel search box suggests them."""
    return _suggestions("priceline.hotel_places", query, _hotel_places)


def _airports(query):
    return parsers.parse_airports(fetch_airports(query))


def airports_autocomplete(query):
    """Airports and city codes that match a text, as the flight search box suggests them."""
    return _suggestions("priceline.airports", query, _airports)


def _car_places(query):
    return parsers.parse_car_places(fetch_car_places(query))


def cars_locations(query):
    """Pick-up places that match a text, as the car search box suggests them."""
    return _suggestions("priceline.car_places", query, _car_places)


def _city_at(latitude, longitude):
    return parsers.parse_city_at(fetch_city_at(latitude, longitude))


def locations_nearby(latitude, longitude):
    """The city at a point, and the cities around it."""
    point = {"latitude": round(latitude, 4), "longitude": round(longitude, 4)}
    found = cached_call("priceline.city_at", point, _city_at, ttl.PLACES_CACHE)
    if not found:
        raise PricelineNotFound("no city found at that point")
    return {**point, **found}


def _top_places(city_id, city_name, limit):
    return parsers.parse_top_places(fetch_top_places(city_id, city_name, limit))


def locations_attractions(location, limit):
    """The top places of a city; an id is what hotels/search takes as near_attraction."""
    key = {"city_id": location.get("city"), "city_name": (location.get("text") or "").lower() or None, "limit": limit}
    results = cached_call("priceline.top_places", key, _top_places, ttl.PLACES_CACHE)
    if not results:
        raise PricelineNotFound("city not found on Priceline (see locations/autocomplete)")
    first = results[0]
    return {"city": {"id": first["city_id"], "name": first["city"], "state_code": first["state_code"],
                     "country": first["country"]},
            "count": len(results), "results": results}


# ---- hotels: search, filters ---------------------------------------------------------

def _first_place(text):
    """The first suggestion for a text -> how to ask the site for hotels
    there, or None when it suggests nothing."""
    for place in parsers.parse_hotel_places(fetch_hotel_places(text)):
        if not place["id"]:
            continue
        if place["type"] == "city":
            return {"search_type": "DEFAULT", "search_string": place["id"], "hotel_id": None, "name": place["name"]}
        if place["type"] in ("place", "airport"):
            return {"search_type": "NEARBY", "search_string": place["id"], "hotel_id": None, "name": place["name"]}
        if place["type"] == "hotel" and place["city_id"]:
            return {"search_type": "DEFAULT", "search_string": place["city_id"], "hotel_id": place["id"],
                    "name": place["name"]}
    return None


def _place_for(text):
    found = cached_call("priceline.place_lookup", {"text": text.lower()}, _first_place, ttl.PLACE_LOOKUP_CACHE)
    if not found:
        raise PricelineNotFound(f"location {text!r} not found on Priceline (see locations/autocomplete)")
    return found


def _location_search(data):
    """The validated place params -> (the site's locationSearch object, hotel ids to pin first, what was matched)."""
    if data.get("latitude") is not None:
        return ({"searchType": "CITY_CENTER",
                 "centerCoordinates": {"latitude": data["latitude"], "longitude": data["longitude"]}}, [], None)
    location = data["location"]
    if "city" in location:
        if data.get("bounding_box"):
            north, east, south, west = (float(part) for part in data["bounding_box"].split(","))
            return ({"searchType": "BOUNDING_BOX", "searchString": location["city"],
                     "searchCoordinates": [{"latitude": north, "longitude": east},
                                           {"latitude": south, "longitude": west}]}, [], None)
        return {"searchType": "DEFAULT", "searchString": location["city"]}, [], None
    place = _place_for(location["text"])
    pinned = [place["hotel_id"]] if place.get("hotel_id") else []
    return {"searchType": place["search_type"], "searchString": place["search_string"]}, pinned, place["name"]


def _site_filters(data):
    """The validated filter params -> the site's filter list."""
    filters = []

    def add(kind, values):
        if values:
            filters.append({"filterType": kind, "values": [str(v) for v in values]})
    low, high = data.get("min_price"), data.get("max_price")
    if low is not None or high is not None:
        add("SET_YOUR_BUDGET", [low or 0, high if high is not None else 500])
    add("HOTEL_STAR_LEVEL", data.get("stars"))
    add("GUEST_RATING", [data["min_guest_rating"]] if data.get("min_guest_rating") else None)
    add("AMENITY", data.get("amenities"))
    add("PROPERTY_TYPE", data.get("property_types"))
    add("PROPERTY_THEME", [data["theme"]] if data.get("theme") else None)
    add("BEDS", data.get("beds"))
    add("NEIGHBORHOOD", data.get("neighborhoods"))
    add("ALL_BRANDS", data.get("brands"))
    add("NEARBY_ATTRACTION", data.get("near_attraction"))
    add("PROPERTY_NAME", [data["hotel_name"]] if data.get("hotel_name") else None)
    add("PRODUCT", [data["deal_type"]] if data.get("deal_type") else None)
    add("RATE_OPTION", [name for name, on in (("FREE_CANCELLATION", data.get("free_cancellation")),
                                              ("PAY_LATER", data.get("pay_later"))) if on])
    return filters


def _listing_record(location_search, pinned, check_in, check_out, adults, children_ages, rooms, currency, sort,
                    filters, page):
    raw = fetch_hotel_listings(location_search, refs.compact_date(check_in), refs.compact_date(check_out), adults,
                               children_ages, rooms, currency, sort, filters, (page - 1) * HOTEL_PAGE_SIZE,
                               HOTEL_PAGE_SIZE, pinned)
    search = parsers.parse_hotel_search(raw, currency, check_in, check_out, rooms)
    return {"search": search, "filters": parsers.parse_hotel_filters(raw), "sorts": parsers.parse_hotel_sorts(raw)}


def _listing(data, page, sort):
    location_search, pinned, matched = _location_search(data)
    key = {"location_search": location_search, "pinned": pinned, "check_in": data["check_in"],
           "check_out": data["check_out"], "adults": data["adults"], "children_ages": data.get("children_ages") or [],
           "rooms": data["rooms"], "currency": data["currency"], "sort": sort, "filters": _site_filters(data),
           "page": page}
    return cached_call("priceline.hotel_listing", key, _listing_record, ttl.HOTEL_SEARCH_CACHE), matched


def _stay(data):
    return {"check_in": data["check_in"], "check_out": data["check_out"], "adults": data["adults"],
            "children_ages": data.get("children_ages") or [], "rooms": data["rooms"], "currency": data["currency"]}


def hotels_search(**data):
    """Hotels of a place for a stay, 50 a page, Express Deals included."""
    record, matched = _listing(data, data["page"], data["sort"])
    search = record["search"]
    return {
        "matched_location": matched,
        "place": search["place"],
        **_stay(data),
        "price_insight": search["price_insight"],
        "results": search["results"],
        "pagination": _pagination(data["page"], HOTEL_PAGE_SIZE, search["total_count"]),
    }


def hotels_filters(**data):
    """Every filter of a hotel search with its options and the hotels behind each."""
    record, matched = _listing(data, 1, refs.HOTEL_SORTS["recommended"])
    search = record["search"]
    return {
        "matched_location": matched,
        "place": search["place"],
        **_stay(data),
        "total_count": search["total_count"],
        "sorts": record["sorts"],
        "filters": record["filters"],
    }


# ---- hotels: details, rooms, reviews, similar, calendar -------------------------------

def _hotel_record(hotel):
    return parsers.parse_hotel_details(fetch_hotel_content(hotel))


def _hotel(hotel):
    """One hotel's parsed content, cached; PricelineNotFound for an unknown id."""
    return cached_call("priceline.hotel", {"hotel": hotel}, _hotel_record, ttl.HOTEL_DETAILS_CACHE)


def _reviews_record(hotel, page, sort, filters):
    return parsers.parse_hotel_reviews(fetch_hotel_reviews(hotel, page, REVIEW_PAGE_SIZE, sort, filters))


def _reviews(hotel, page=1, sort=None, filters=None):
    key = {"hotel": hotel, "page": page, "sort": sort or refs.REVIEW_SORTS["most_recent"], "filters": filters or []}
    return cached_call("priceline.hotel_reviews", key, _reviews_record, ttl.HOTEL_REVIEWS_CACHE)


def hotel_details(hotel):
    """Everything Priceline shows about one hotel, apart from its rates (hotels/rooms)."""
    details = _hotel(hotel)
    try:
        reviews = _reviews(hotel)
    except PricelineUpstreamError:
        reviews = {}                    # the rating is an extra: the hotel is answered without it
    out = {}
    for key, value in details.items():
        out[key] = value
        if key == "property_type":
            out["guest_rating"] = reviews.get("rating")
            out["review_count"] = reviews.get("review_count")
            out["review_scores"] = reviews.get("scores") or []
    return out


def _rooms_record(hotel, check_in, check_out, adults, children_ages, rooms, currency):
    return parsers.parse_hotel_rooms(fetch_hotel_rooms(hotel, refs.compact_date(check_in), refs.compact_date(check_out),
                                                       adults, children_ages, rooms, currency), currency, check_in)


def hotel_rooms(hotel, **data):
    """The rooms of a hotel with every rate on sale for a stay."""
    stay = _stay(data)
    found = cached_call("priceline.hotel_rooms", {"hotel": hotel, **stay}, _rooms_record, ttl.HOTEL_ROOMS_CACHE)
    # A sold-out hotel and an unknown id answer alike here: the content call tells them apart.
    name = _hotel(hotel)["name"] if not found["rooms"] else None
    # `rooms` is the list of room types below: the number of rooms asked for is `room_quantity` here.
    asked = {("room_quantity" if key == "rooms" else key): value for key, value in stay.items()}
    return {
        "hotel": {"id": hotel, "name": name, "link": refs.hotel_link(hotel, stay["check_in"], stay["check_out"],
                                                                      stay["rooms"])},
        **asked,
        **found,
    }


def hotel_reviews(hotel, sort, rating, traveler_type, time_of_year, topic, page):
    """A hotel's guest reviews, 50 a page, with its scores."""
    filters = [{"filterType": kind, "values": [value]} for kind, value in (
        ("RATING", rating), ("TRAVELER", traveler_type), ("TIME_OF_YEAR", time_of_year), ("THEME", topic)) if value]
    found = _reviews(hotel, page, sort, filters)
    if not found["results"] and page == 1 and not filters:
        _hotel(hotel)                    # no reviews, or no such hotel? An unknown id raises NotFound
    return {
        "hotel": {"id": hotel, "link": refs.hotel_link(hotel)},
        "rating": found["rating"],
        "review_count": found["review_count"],
        "scores": found["scores"],
        "breakdown": found["breakdown"],
        "results": found["results"],
        # The site counts every review it holds (6,676 for the Luxor) but pages through its 2,000
        # newest only: past page 40 the schema answers 400, so the pages end there.
        "pagination": _pagination(page, REVIEW_PAGE_SIZE, min(found["served_count"], MAX_REVIEWS)),
    }


def _similar_record(hotel, check_in, check_out, rooms, currency):
    return parsers.parse_similar_hotels(fetch_similar_hotels(hotel, check_in, check_out, rooms, currency),
                                        check_in, check_out, rooms)


def hotels_similar(hotel, check_in, check_out, rooms, currency, limit):
    """Hotels like one hotel, priced for a stay."""
    key = {"hotel": hotel, "check_in": check_in, "check_out": check_out, "rooms": rooms, "currency": currency}
    results = cached_call("priceline.similar_hotels", key, _similar_record, ttl.HOTEL_SIMILAR_CACHE)
    if not results:
        _hotel(hotel)                    # none, or no such hotel? An unknown id raises NotFound
    results = results[:limit]
    return {"hotel": {"id": hotel, "link": refs.hotel_link(hotel, check_in, check_out, rooms)},
            "check_in": check_in, "check_out": check_out, "rooms": rooms, "currency": currency,
            "count": len(results), "results": results}


def _calendar_record(location, start_date, days, currency):
    start = date.fromisoformat(start_date)
    end = start + timedelta(days=days - 1)
    return parsers.parse_hotel_calendar(fetch_hotel_price_guidance(
        location, start.strftime("%Y%m%d"), end.strftime("%Y%m%d"), currency))


def hotels_calendar(**data):
    """A city's hotel prices per night: lowest, average and highest, per star level."""
    results = cached_call("priceline.hotel_calendar", data, _calendar_record, ttl.HOTEL_CALENDAR_CACHE)
    return {"city_id": data["location"], "currency": data["currency"], "start_date": data["start_date"],
            "count": len(results), "results": results}


# ---- flights -------------------------------------------------------------------------

def _slice_filter(slice_id, data, filtered=True, departure_token=None):
    """The site's filter object for one slice. `filtered` = the slice whose
    flights are listed: the caller's filters go on that one."""
    out = {"sliceId": slice_id, "numOfStops": 0 if filtered and data.get("nonstop_only") else 7,
           "stopsFilterType": "MAX"}
    if departure_token:
        out["sliceKey"] = departure_token
    if filtered:
        if data.get("airlines"):
            out["includedCarriers"] = data["airlines"]
        if data.get("departure_airports"):
            out["origAirports"] = data["departure_airports"]
        if data.get("departure_time"):
            out["timebands"] = [{"takeoff": data["departure_time"], "landing": []}]
        if data.get("carry_on_included"):
            out["attributes"] = ["CARRY_ON"]
    return out


def _flights_record(slices, slice_filters, shown_slice, lower, cabin, adults, children, infants):
    raw = fetch_flights(slices, slice_filters, shown_slice, lower, lower + FLIGHT_PAGE_SIZE - 1, cabin, adults,
                        children, infants)
    return parsers.parse_flight_search(raw)


def _flight_page(data, return_date=None, departure_token=None):
    page, sort = data["page"], data["sort"]
    origin, destination = data["origin"], data["destination"]
    slices = [flight_slice(1, origin, destination, data["date"], sort)]
    shown = 2 if departure_token else 1
    filters = [_slice_filter(1, data, shown == 1, departure_token)]
    if return_date:
        slices.append(flight_slice(2, destination, origin, return_date, sort))
        filters.append(_slice_filter(2, data, shown == 2))
    lower = (page - 1) * FLIGHT_PAGE_SIZE + 1
    key = {"slices": slices, "slice_filters": filters, "shown_slice": shown, "lower": lower,
           "cabin": data["cabin_class"], "adults": data["adults"], "children": data["children"],
           "infants": data["infants"]}
    found = cached_call("priceline.flights", key, _flights_record, ttl.FLIGHT_SEARCH_CACHE)
    total = found["total_count"]
    # A window past the end makes the site answer the whole list again: that is not this page.
    # Copies: the cached rows are not changed below.
    results = [dict(row) for row in found["results"]] \
        if lower <= total and found.get("window_start") in (None, lower) else []
    adults = data["adults"]
    is_departure_list = bool(return_date and not departure_token)
    for row in results:
        if is_departure_list:
            continue                      # a departure alone is not a fare: its departure_token opens the way back
        del row["departure_token"]
        row["link"] = refs.flight_link(origin, destination, data["date"], row["token"], return_date, adults) \
            if row.get("token") else None
    return {
        "origin": origin, "destination": destination, "date": data["date"], "return_date": return_date,
        "trip_type": "round_trip" if return_date else "one_way",
        "cabin_class": refs.CABIN_NAMES.get(data["cabin_class"]),
        "travelers": {"adults": adults, "children": data["children"], "infants": data["infants"]},
        "lowest_price": found["lowest_price"],
        "nonstop_lowest_price": found["nonstop_lowest_price"],
        "currency": next((row["price"]["currency"] for row in found["results"] if row["price"]["currency"]), None),
        "unfiltered_count": found["unfiltered_count"],
        "filter_options": found["filter_options"],
        "results": results,
        "pagination": _pagination(page, FLIGHT_PAGE_SIZE, total),
    }


def flights_search_one_way(**data):
    """Every one-way flight of a day, 100 a page; a row's `token` opens flights/details."""
    return _flight_page(data)


def flights_search_round_trip(**data):
    """The departure flights of a round trip, each priced with its cheapest way back; a row's
    `departure_token` opens flights/returning-flights."""
    return _flight_page(data, return_date=data["return_date"])


_NO_FILTERS = {"nonstop_only": None, "airlines": None, "departure_airports": None, "departure_time": None,
               "carry_on_included": None}


def _first_departure(data):
    """The departure_token of the first departure the round trip lists (the
    site's own order for the caller's sort, no filters), or None when the
    trip has no flights."""
    found = _flight_page({**data, **_NO_FILTERS, "page": 1}, return_date=data["return_date"])
    return next((row["departure_token"] for row in found["results"] if row.get("departure_token")), None)


def _with_after(answer, after, key, value):
    """`answer` with `key` placed right after the key `after`."""
    out = {}
    for name, item in answer.items():
        out[name] = item
        if name == after:
            out[key] = value
    return out


def flights_returning(**data):
    """The flights back for one chosen departure (by default the first one the round trip lists); a row's
    `token` is the whole round trip."""
    token = data.get("departure_token") or _first_departure(data)
    if not token:                         # the round trip has no flights: an empty page
        page = _flight_page({**data, "page": 1}, return_date=data["return_date"])
        return _with_after({**page, "results": []}, "trip_type", "departure_token", None)
    page = _flight_page(data, return_date=data["return_date"], departure_token=token)
    return _with_after(page, "trip_type", "departure_token", token)


def _first_fare(data):
    """The token of the first fare a search lists: a one-way search, or for a
    round trip the first way back of its first departure. NotFound when the
    search finds no flights."""
    search = {**data, **_NO_FILTERS, "page": 1, "sort": refs.FLIGHT_SORTS["recommended"]}
    if data.get("return_date"):
        departure = _first_departure(search)
        found = _flight_page(search, return_date=data["return_date"], departure_token=departure) \
            if departure else {"results": []}
    else:
        found = _flight_page(search)
    token = next((row["token"] for row in found["results"] if row.get("token")), None)
    if not token:
        raise PricelineNotFound(f"no flights found from {data['origin']} to {data['destination']} on "
                                f"{data['date']} (see flights/search-one-way)")
    return token


def _flight_details_record(flight, adults, children, infants):
    return parsers.parse_flight_details(fetch_flight_details(flight, adults, children, infants))


def flight_details(**data):
    """One fare: its flights, the price in parts, baggage, fare brands and every other fare of the same flights.
    Without a token, the first fare of the search that origin and destination name."""
    flight = data.get("flight") or _first_fare(data)
    key = {"flight": flight, "adults": data["adults"], "children": data["children"], "infants": data["infants"]}
    return cached_call("priceline.flight_details", key, _flight_details_record, ttl.FLIGHT_DETAILS_CACHE)


def _flight_calendar_record(origin, destination, date, cabin_class):
    return parsers.parse_flight_calendar(fetch_flight_price_guide(origin, destination, date, cabin_class,
                                                                 CALENDAR_SPAN_DAYS - 1))


def flights_calendar(**data):
    """The cheapest one-way fare per day of departure, 31 days from a date."""
    results = cached_call("priceline.flight_calendar", data, _flight_calendar_record, ttl.FLIGHT_CALENDAR_CACHE)
    return {"origin": data["origin"], "destination": data["destination"], "start_date": data["date"],
            "cabin_class": refs.CABIN_NAMES.get(data["cabin_class"]), "count": len(results), "results": results}


# ---- cars ----------------------------------------------------------------------------

def _first_car_place(text):
    """The first airport or city the car search box suggests -> its id, or None."""
    for place in parsers.parse_car_places(fetch_car_places(text)):
        if place["type"] in ("airport", "city") and place["id"]:
            return {"code": place["id"], "name": place["name"]}
    return None


def _car_place(location):
    if "code" in location:
        return location["code"], None
    found = cached_call("priceline.car_place_lookup", {"text": location["text"].lower()}, _first_car_place,
                        ttl.PLACE_LOOKUP_CACHE)
    if not found:
        raise PricelineNotFound(f"location {location['text']!r} not found on Priceline (see cars/locations)")
    return found["code"], found["name"]


def _car_list_record(pickup, dropoff, pickup_at, dropoff_at, currency, sort, driver_age, include_peer_to_peer):
    return parsers.parse_car_search(fetch_cars(pickup, dropoff, pickup_at, dropoff_at, currency, sort, driver_age,
                                               include_peer_to_peer))


def _car_matches(car, data):
    """Does a parsed car pass the caller's filters? A car with a pay-now and
    a pay-later rate passes a rate filter when either rate does."""
    rates = [rate for rate in [car.get("pricing")] + (car.get("other_rates") or []) if rate]
    if data.get("deal_type") and car["deal_type"] != data["deal_type"]:
        return False
    if data.get("car_types"):
        wanted = {name.lower() for name in data["car_types"]}
        if not wanted & {str(name).lower() for name in car.get("categories") or []}:
            return False
    if data.get("companies") and ((car.get("company") or {}).get("code") or "").upper() not in data["companies"]:
        return False
    if data.get("fuel_type") and car.get("fuel_type") != data["fuel_type"]:
        return False
    if data.get("unlimited_mileage") and not car.get("is_unlimited_mileage"):
        return False
    if data.get("min_seats") and (car.get("seats") or 0) < data["min_seats"]:
        return False
    if data.get("payment"):
        rates = [rate for rate in rates if rate["is_pay_now"] == (data["payment"] == "pay_now")]
    if data.get("free_cancellation"):
        rates = [rate for rate in rates if rate["is_free_cancellation"]]
    if data.get("min_price") is not None:
        rates = [rate for rate in rates if rate["total_price"] is not None and rate["total_price"] >= data["min_price"]]
    if data.get("max_price") is not None:
        rates = [rate for rate in rates if rate["total_price"] is not None and rate["total_price"] <= data["max_price"]]
    return bool(rates)


def cars_search(**data):
    """Every rental car of a search, 100 a page, Express Deals and car sharing included."""
    pickup, pickup_name = _car_place(data["pickup_location"])
    dropoff, dropoff_name = _car_place(data["dropoff_location"]) if data.get("dropoff_location") else (pickup, None)
    pickup_at = refs.car_datetime(data["pickup_date"], data["pickup_time"])
    dropoff_at = refs.car_datetime(data["dropoff_date"], data["dropoff_time"])
    key = {"pickup": pickup, "dropoff": dropoff, "pickup_at": pickup_at, "dropoff_at": dropoff_at,
           "currency": data["currency"], "sort": data["sort"], "driver_age": data.get("driver_age"),
           "include_peer_to_peer": data["include_peer_to_peer"]}
    found = cached_call("priceline.car_list", key, _car_list_record, ttl.CAR_SEARCH_CACHE)
    cars = [car for car in found["results"] if _car_matches(car, data)]
    page = data["page"]
    start = (page - 1) * CAR_PAGE_SIZE
    return {
        "matched_location": pickup_name,
        "pickup_location": pickup,
        "dropoff_location": dropoff,
        "pickup_datetime": f"{data['pickup_date']}T{data['pickup_time']}",
        "dropoff_datetime": f"{data['dropoff_date']}T{data['dropoff_time']}",
        "is_one_way": found["is_one_way"],
        "currency": data["currency"],
        "link": refs.car_search_link(pickup, dropoff, pickup_at, dropoff_at),
        "unfiltered_count": len(found["results"]),
        "results": cars[start:start + CAR_PAGE_SIZE],
        "pagination": _pagination(page, CAR_PAGE_SIZE, len(cars)),
    }


def _companies():
    return parsers.parse_car_companies(fetch_car_companies())


def cars_companies():
    """The rental companies Priceline sells, with their codes."""
    results = cached_call("priceline.car_companies", {}, _companies, ttl.CAR_COMPANIES_CACHE)
    return {"count": len(results), "results": results}
