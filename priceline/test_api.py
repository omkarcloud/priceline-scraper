"""Offline tests for the transport's reading of the site's answers
(priceline/fetch.py) and the endpoint logic (priceline/api.py), with the
network replaced by fakes (the answers are the fixtures).

    python -m pytest priceline/test_api.py -q
"""
import gzip
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from priceline import api, fetch, refs, schemas  # noqa: E402
from scraper_errors import BadRequest, Blocked, NotFound, UpstreamError  # noqa: E402

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def fixture(name):
    path = os.path.join(FX, name + ".json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    with gzip.open(path + ".gz", "rt", encoding="utf-8") as f:
        return json.load(f)


# ---- the transport -------------------------------------------------------------------

class Answer:
    def __init__(self, status=200, body="", headers=None):
        self.status_code = status
        self.text = body if isinstance(body, str) else json.dumps(body)
        self.content = self.text.encode()
        self.headers = headers or {}


class Jar(dict):
    """The session's cookie jar: clear() is all the transport calls."""


class Session:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []
        self.cookies = Jar(_pxhd="set by the last answer")
        self.closed = False

    def request(self, method, url, headers=None, data=None, timeout=None):
        self.calls.append({"method": method, "url": url, "headers": headers, "body": data,
                           "cookies": dict(self.cookies)})
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        self.cookies["_pxhd"] = "set again"
        return answer

    def close(self):
        self.closed = True


@pytest.fixture
def transport(monkeypatch):
    """fetch._session() hands out fake sessions, one per (re)try; no sleeping between tries."""
    made = []

    def use(*answers):
        queue = list(answers)
        made.clear()                    # each use() starts a new exchange

        def build(exit=None, impersonate="chrome"):
            session = Session([queue.pop(0)])
            made.append(session)
            return session
        monkeypatch.setattr(fetch.egress, "exit_session", build)
        fetch._drop_session()
        return made
    monkeypatch.setattr(config, "RETRY_BACKOFF", 0)
    yield use
    fetch._drop_session()


def test_no_cookie_goes_back_and_the_page_headers_do(transport):
    made = transport(Answer(body=fixture("car_companies")))
    assert fetch.fetch_car_companies()["partners"]["partners"]
    call = made[0].calls[0]
    assert call["cookies"] == {}                                     # the jar is emptied before every call
    assert call["method"] == "GET" and call["url"] == "https://www.priceline.com/pws/v0/drive/partners"
    assert call["headers"]["sec-fetch-site"] == "same-origin"
    assert "accept-language" not in call["headers"] and "user-agent" not in call["headers"]   # the session's own


def test_a_graph_call_is_one_named_operation(transport):
    made = transport(Answer(body=fixture("hotel_details_41226")))
    assert fetch.fetch_hotel_content("41226")["hotelInfo"]["name"] == "Royalton New York"
    call = made[0].calls[0]
    assert call["url"] == "https://www.priceline.com/pws/v0/pcln-graph/?gqlOp=getInventoryQlContent"
    body = json.loads(call["body"])
    assert body["operationName"] == "getInventoryQlContent" and body["variables"]["hotelId"] == "41226"
    assert "rtlHotelDetails" in body["query"]
    assert call["headers"]["apollographql-client-name"] == "relax"


@pytest.mark.parametrize("answer, error", [
    (Answer(403, '{"appId":"PX9aTjSd0n","blockScript":"/9aTjSd0n/captcha/captcha.js"}'), Blocked),
    (Answer(200, {"appId": "PX9aTjSd0n", "blockScript": "/9aTjSd0n/captcha/captcha.js", "vid": ""}), Blocked),
    (Answer(429, "slow down"), Blocked),
    (Answer(403, "<title>Just a moment...</title>", {"cf-mitigated": "challenge"}), Blocked),
    (Answer(502, "bad gateway"), UpstreamError),
    (Answer(200, "<html>not json</html>"), UpstreamError),
    (ConnectionError("reset"), UpstreamError),
])
def test_refusals_are_retried_on_a_fresh_session(transport, answer, error):
    made = transport(answer, Answer(body=fixture("car_companies")))
    assert fetch.fetch_car_companies()["partners"]["partners"]          # the second session answered
    assert len(made) == 2 and made[0].closed
    transport(*[answer] * config.MAX_RETRIES)
    with pytest.raises(error):
        fetch.fetch_car_companies()
    assert len(made) == config.MAX_RETRIES


def test_a_refused_variable_is_a_bad_request_and_not_retried(transport):
    made = transport(Answer(400, {"errors": [{"message": "invalid input value at `$filters[0].filterType`",
                                              "extensions": {"code": "VALIDATION_INVALID_TYPE_VARIABLE"}}]}))
    with pytest.raises(BadRequest, match="invalid input value"):
        fetch.fetch_hotel_listings({"searchType": "DEFAULT", "searchString": "1"}, "20270115", "20270117")
    assert len(made) == 1


# ---- what each call reads from an answer -----------------------------------------------

NYC = {"searchType": "DEFAULT", "searchString": "3000016152"}


def test_hotel_listings(transport):
    made = transport(Answer(body=fixture("hotel_search_new_york")))
    listing = fetch.fetch_hotel_listings(NYC, "20270115", "20270117", adults=2, children_ages=[5, 9], rooms=2,
                                         currency="EUR", sort="PRICE", filters=[{"filterType": "AMENITY", "values": ["SPOOL"]}],
                                         offset=50, preferred_hotel_ids=["41226"])
    assert len(listing["listings"]) == 30
    sent = json.loads(made[0].calls[0]["body"])["variables"]
    details = sent["requestDetails"]
    assert details["occupancy"] == {"adults": "2", "children": [{"age": "5"}, {"age": "9"}]}   # ages as text
    assert (details["checkIn"], details["roomCount"], details["countryData"]["currencyCode"]) == ("20270115", 2, "EUR")
    assert details["preferredHotelIds"] == ["41226"]
    assert sent["pagination"] == {"offset": 50, "pageSize": fetch.HOTEL_PAGE_SIZE} and sent["sort"] == "PRICE"
    assert sent["locationSearch"] == NYC and sent["filters"][0]["values"] == ["SPOOL"]
    assert sent["cguid"] == sent["context"]["cguid"] and len(sent["cguid"]) == 32


def test_hotel_listings_no_rows_and_unknown_place(transport):
    transport(Answer(body=fixture("hotel_search_no_rows")))
    assert fetch.fetch_hotel_listings(NYC, "20270115", "20270117") is None
    made = transport(Answer(body=fixture("hotel_search_unknown_place")))
    with pytest.raises(NotFound, match="location not found"):
        fetch.fetch_hotel_listings({"searchType": "DEFAULT", "searchString": "999999999999"}, "20270115", "20270117")
    assert len(made) == 1                                              # final: not retried


@pytest.mark.parametrize("reason, info, words", [
    ("CHECK_IN_PAST", "", "check_in"), ("BOOKING_WINDOW_EXCEEDED", "", "that far ahead"),
    ("SEARCH_FAILED", "Length of stay greater than 30 is not supported.", "30 nights"),
])
def test_hotel_listings_refused_dates(reason, info, words):
    answer = {"data": {"standaloneHotelListings": None}, "errors": [
        {"message": "Search Failed: ", "extensions": {"noResultsReason": reason, "additionalInfo": info}}]}
    with pytest.raises(BadRequest, match=words):
        fetch._read_hotel_listings(answer, "hotel search")


def test_hotel_listings_other_failure_is_retryable():
    answer = {"data": {"standaloneHotelListings": None}, "errors": [
        {"message": "Search Failed: ", "extensions": {"noResultsReason": "SEARCH_FAILED", "additionalInfo": "timeout"}}]}
    with pytest.raises(UpstreamError):
        fetch._read_hotel_listings(answer, "hotel search")


def test_unknown_hotel_is_not_found(transport):
    made = transport(Answer(body=fixture("hotel_details_unknown")))      # HTTP 200, an empty shell
    with pytest.raises(NotFound, match="hotel 999999999 not found"):
        fetch.fetch_hotel_content("999999999")
    assert len(made) == 1


def test_rooms_reviews_similar_calendar(transport):
    transport(Answer(body=fixture("hotel_rooms_unknown")))
    assert fetch.fetch_hotel_rooms("999999999", "20270115", "20270117")["rooms"] is None
    made = transport(Answer(body=fixture("hotel_reviews_41226")))
    entry = fetch.fetch_hotel_reviews("41226", page=3, sort="LOWEST_SCORE",
                                      filters=[{"filterType": "RATING", "values": ["1,2"]}])
    assert entry["hotelReviews"]["reviews"]
    sent = json.loads(made[-1].calls[0]["body"])["variables"]
    assert (sent["hotelIds"], sent["offset"], sent["limit"], sent["sort"]) == (["41226"], 3, fetch.REVIEW_PAGE_SIZE,
                                                                               "LOWEST_SCORE")
    transport(Answer(body=fixture("similar_hotels_none")))
    assert fetch.fetch_similar_hotels("999999999", "2027-01-15", "2027-01-17")["similarRetailHotels"] == []
    transport(Answer(body=fixture("hotel_calendar_unknown_city")))
    assert fetch.fetch_hotel_price_guidance("999999999999", "20270115", "20270214") == []


def test_flights(transport):
    made = transport(Answer(body=fixture("flights_one_way_nyc_lax")))
    found = fetch.fetch_flights([fetch.flight_slice(1, "NYC", "LAX", "2027-01-15", "FASTEST")],
                                [{"sliceId": 1, "numOfStops": 0, "stopsFilterType": "MAX"}], lower=101, upper=200,
                                cabin="BUS", adults=2, children=1)
    assert len(found["listings"]) == 30
    sent = json.loads(made[0].calls[0]["body"])["variables"]["input"]
    assert sent["itineraryType"] == "ONE_WAY" and sent["slices"][0]["sortOptions"] == ["FASTEST"]
    assert sent["displayParameters"] == {"sliceRefId": [1], "lowerBound": 101, "upperBound": 200}
    assert sent["passengers"] == {"adults": 2, "children": 1, "infants": 0} and sent["searchOptions"]["cabinClass"] == "BUS"
    assert len(sent["requestId"]) == 36 and sent["requestId"] != sent["clientSessionId"]
    assert made[0].calls[0]["headers"]["x-pcln-search-source"].startswith("appname:mflysearch-pagename:listing")


def test_flights_none_unknown_airport_and_retry_ids(transport):
    transport(Answer(body=fixture("flights_none")))
    assert fetch.fetch_flights([fetch.flight_slice(1, "LAX", "LAX", "2027-01-15")], []) is None
    made = transport(Answer(body=fixture("flights_unknown_airport")))
    with pytest.raises(NotFound, match="airport ZZZ not found"):
        fetch.fetch_flights([fetch.flight_slice(1, "NYC", "ZZZ", "2027-01-15")], [])
    assert len(made) == 1
    made = transport(Answer(502, "x"), Answer(body=fixture("flights_one_way_nyc_lax")))
    fetch.fetch_flights([fetch.flight_slice(1, "NYC", "LAX", "2027-01-15")], [])
    ids = [json.loads(session.calls[0]["body"])["variables"]["input"]["requestId"] for session in made]
    assert len(set(ids)) == 2                                           # a new request id on every try


def test_flight_details_and_price_guide(transport):
    made = transport(Answer(body=fixture("flight_details_one_way")))
    assert fetch.fetch_flight_details("TOKEN", adults=2)["slices"]
    sent = json.loads(made[0].calls[0]["body"])["variables"]["input"]
    assert sent["priceKey"] == "TOKEN" and sent["airPriceMetaInfo"]["adults"] == 2
    for name in ("flight_details_unknown", "flight_details_expired"):     # a made-up token, one a day old
        made = transport(Answer(body=fixture(name)))
        with pytest.raises(NotFound, match="token is unknown or has expired"):
            fetch.fetch_flight_details("CgJ2MRIkabcdefghijklmnopqrstuvwx")
        assert len(made) == 1 and len(made[0].calls) == 1
    # the same wording around a failure of the site's own backend is no unknown token: it is retried
    down = json.loads(json.dumps(fixture("flight_details_unknown")).replace("[400 Bad Request]",
                                                                           "[503 Service Unavailable]"))
    made = transport(Answer(body=down), Answer(body=fixture("flight_details_one_way")))
    assert fetch.fetch_flight_details("TOKEN")["slices"] and len(made) == 2
    transport(*[Answer(body=down)] * config.MAX_RETRIES)
    with pytest.raises(UpstreamError):
        fetch.fetch_flight_details("TOKEN")
    transport(Answer(body=fixture("flight_calendar_none")))
    assert fetch.fetch_flight_price_guide("NYC", "ZZZ", "2027-01-15") == []
    transport(Answer(body=fixture("flight_calendar_nyc_lax")))
    assert len(fetch.fetch_flight_price_guide("NYC", "LAX", "2027-01-15")) > 20


def test_cars(transport):
    made = transport(Answer(body=fixture("cars_unknown_location")))
    with pytest.raises(NotFound, match="Couldn't find pickup location ZZZ"):
        fetch.fetch_cars("ZZZ", "ZZZ", "20270115-10:00", "20270117-10:00")
    assert len(made) == 1
    sent = json.loads(made[0].calls[0]["body"])["variables"]
    assert sent["clientCountryCode"] == "US" and sent["pickupDateTime"] == "20270115-10:00"
    assert sent["isAirportSearch"] is True and sent["includePeerToPeer"] is True
    with pytest.raises(BadRequest, match="pickup-date-time is after"):
        fetch._read_cars({"data": {"rcSearch": None}, "errors": [
            {"message": "INVALID_REQUEST|pickup-date-time is after return-date-time"}]}, "cars")


# ---- the endpoints ---------------------------------------------------------------------

@pytest.fixture
def no_cache(monkeypatch):
    """cached_call runs the function: every test sees its own fakes."""
    monkeypatch.setattr(api, "cached_call", lambda namespace, data, fn, ttl: fn(**data))


def test_hotels_search_by_city(no_cache, monkeypatch):
    seen = {}

    def fake(location_search, check_in, check_out, adults, children_ages, rooms, currency, sort, filters, offset,
             page_size, pinned):
        seen.update(location_search=location_search, check_in=check_in, filters=filters, offset=offset, pinned=pinned,
                    sort=sort)
        return fixture("hotel_search_new_york")["data"]["standaloneHotelListings"]
    monkeypatch.setattr(api, "fetch_hotel_listings", fake)
    params = {"location": {"city": "3000016152"}, "latitude": None, "longitude": None, "bounding_box": None,
              "check_in": "2027-01-15", "check_out": "2027-01-17", "adults": 2, "children_ages": None, "rooms": 1,
              "currency": "USD", "sort": "PRICE", "page": 2, "stars": ["4", "5"], "amenities": ["SPOOL"],
              "min_price": 100, "max_price": None, "free_cancellation": True, "pay_later": None, "deal_type": "RTL"}
    found = api.hotels_search(**params)
    assert seen["location_search"] == {"searchType": "DEFAULT", "searchString": "3000016152"}
    assert (seen["check_in"], seen["offset"], seen["pinned"], seen["sort"]) == ("20270115", 50, [], "PRICE")
    assert seen["filters"] == [
        {"filterType": "SET_YOUR_BUDGET", "values": ["100", "500"]}, {"filterType": "HOTEL_STAR_LEVEL", "values": ["4", "5"]},
        {"filterType": "AMENITY", "values": ["SPOOL"]}, {"filterType": "PRODUCT", "values": ["RTL"]},
        {"filterType": "RATE_OPTION", "values": ["FREE_CANCELLATION"]}]
    assert found["pagination"]["page"] == 2 and found["pagination"]["items_per_page"] == 50
    assert found["pagination"]["total_count"] > 700 and found["matched_location"] is None
    assert found["check_in"] == "2027-01-15" and found["results"][0]["pricing"]["currency"] == "USD"


BASE_STAY = {"latitude": None, "longitude": None, "bounding_box": None, "check_in": "2027-01-15",
             "check_out": "2027-01-17", "adults": 2, "children_ages": None, "rooms": 1, "currency": "USD"}


@pytest.mark.parametrize("first, expected, pinned", [
    ({"type": "CITY", "id": "3000035825", "cityID": "3000035825", "itemName": "London, United Kingdom"},
     {"searchType": "DEFAULT", "searchString": "3000035825"}, []),
    ({"type": "POI", "id": "78326305", "cityID": "3000016152", "itemName": "Times Square - New York, NY"},
     {"searchType": "NEARBY", "searchString": "78326305"}, []),
    ({"type": "AIRPORT", "id": "JFK", "cityID": "5000436138", "itemName": "John F Kennedy Intl Airport (JFK)"},
     {"searchType": "NEARBY", "searchString": "JFK"}, []),
    ({"type": "HOTEL", "id": "41226", "cityID": "3000016152", "itemName": "Royalton New York"},
     {"searchType": "DEFAULT", "searchString": "3000016152"}, ["41226"]),
])
def test_a_place_name_is_looked_up_first(no_cache, monkeypatch, first, expected, pinned):
    seen = {}
    monkeypatch.setattr(api, "fetch_hotel_places", lambda text: {"searchItems": [first]})

    def fake(location_search, *args):
        seen["location_search"], seen["pinned"] = location_search, args[-1]
        return None
    monkeypatch.setattr(api, "fetch_hotel_listings", fake)
    found = api.hotels_search(location={"text": "somewhere"}, sort="RECOMMENDED", page=1, **BASE_STAY)
    assert seen == {"location_search": expected, "pinned": pinned}
    assert found["matched_location"] == first["itemName"]
    assert found["results"] == [] and found["pagination"]["total_count"] == 0    # no rows is an empty page


def test_a_place_name_nobody_knows_is_not_found(no_cache, monkeypatch):
    monkeypatch.setattr(api, "fetch_hotel_places", lambda text: {"searchItems": []})
    with pytest.raises(NotFound, match="'zzzz' not found"):
        api.hotels_search(location={"text": "zzzz"}, sort="RECOMMENDED", page=1, **BASE_STAY)


def test_point_and_window_searches(no_cache, monkeypatch):
    seen = []
    monkeypatch.setattr(api, "fetch_hotel_listings", lambda location_search, *args: seen.append(location_search))
    api.hotels_search(location=None, sort="RECOMMENDED", page=1, **{**BASE_STAY, "latitude": 40.7, "longitude": -74.0})
    api.hotels_search(location={"city": "3000016152"}, sort="RECOMMENDED", page=1,
                      **{**BASE_STAY, "bounding_box": "40.77,-73.96,40.75,-73.99"})
    assert seen[0] == {"searchType": "CITY_CENTER", "centerCoordinates": {"latitude": 40.7, "longitude": -74.0}}
    assert seen[1] == {"searchType": "BOUNDING_BOX", "searchString": "3000016152", "searchCoordinates": [
        {"latitude": 40.77, "longitude": -73.96}, {"latitude": 40.75, "longitude": -73.99}]}


def test_hotels_filters_reads_the_first_page(no_cache, monkeypatch):
    seen = {}

    def fake(location_search, check_in, check_out, adults, children_ages, rooms, currency, sort, filters, offset,
             page_size, pinned):
        seen.update(sort=sort, offset=offset)
        return fixture("hotel_search_new_york")["data"]["standaloneHotelListings"]
    monkeypatch.setattr(api, "fetch_hotel_listings", fake)
    found = api.hotels_filters(location={"city": "3000016152"}, **BASE_STAY)
    assert seen == {"sort": "RECOMMENDED", "offset": 0}
    assert found["total_count"] > 700 and "results" not in found
    assert {"amenities", "stars", "neighborhoods"} <= {item["param"] for item in found["filters"]}
    assert found["sorts"] == ["recommended", "price", "review_score", "savings"]


def test_hotel_details_carries_the_rating(no_cache, monkeypatch):
    monkeypatch.setattr(api, "fetch_hotel_content", lambda hotel: fixture("hotel_details_41226")["data"]["rtlHotelDetails"])
    monkeypatch.setattr(api, "fetch_hotel_reviews",
                        lambda *args: fixture("hotel_reviews_41226")["data"]["reviewsByHotelIds"][0])
    hotel = api.hotel_details("41226")
    assert (hotel["name"], hotel["guest_rating"]) == ("Royalton New York", 7.7) and hotel["review_count"] > 2000
    keys = list(hotel)
    assert keys.index("guest_rating") == keys.index("property_type") + 1          # beside the stars, not at the end

    def failing(*args):
        raise fetch.PricelineUpstreamError("reviews are down")
    monkeypatch.setattr(api, "fetch_hotel_reviews", failing)
    hotel = api.hotel_details("41226")
    assert hotel["name"] == "Royalton New York" and hotel["guest_rating"] is None and hotel["review_scores"] == []


def test_rooms_of_an_unknown_hotel_are_not_found(no_cache, monkeypatch):
    stay = {"check_in": "2027-01-15", "check_out": "2027-01-17", "adults": 2, "children_ages": None, "rooms": 1,
            "currency": "USD"}
    monkeypatch.setattr(api, "fetch_hotel_rooms", lambda *args: fixture("hotel_rooms_unknown")["data"]["rtlHotelDetails"])

    def unknown(hotel):
        raise fetch.PricelineNotFound(f"hotel {hotel} not found on Priceline")
    monkeypatch.setattr(api, "fetch_hotel_content", unknown)
    with pytest.raises(NotFound):
        api.hotel_rooms("999999999", **stay)
    # a real hotel with nothing on sale answers with no rooms
    monkeypatch.setattr(api, "fetch_hotel_content", lambda hotel: fixture("hotel_details_41226")["data"]["rtlHotelDetails"])
    found = api.hotel_rooms("41226", **stay)
    assert found["rooms"] == [] and found["hotel"]["name"] == "Royalton New York"
    monkeypatch.setattr(api, "fetch_hotel_rooms", lambda *args: fixture("hotel_rooms_41226")["data"]["rtlHotelDetails"])
    found = api.hotel_rooms("41226", **stay)
    assert found["room_count"] == 20 and found["hotel"]["link"].endswith("/from/20270115/to/20270117/rooms/1")
    assert found["room_quantity"] == 1 and len(found["rooms"]) == 20 and found["check_in"] == "2027-01-15"


def test_hotel_reviews_page(no_cache, monkeypatch):
    seen = {}

    def fake(hotel, page, page_size, sort, filters):
        seen.update(page=page, sort=sort, filters=filters)
        return fixture("hotel_reviews_41226")["data"]["reviewsByHotelIds"][0]
    monkeypatch.setattr(api, "fetch_hotel_reviews", fake)
    found = api.hotel_reviews("41226", "LOWEST_SCORE", "1,2", "COUPLE", None, "staff", 2)
    assert seen == {"page": 2, "sort": "LOWEST_SCORE", "filters": [
        {"filterType": "RATING", "values": ["1,2"]}, {"filterType": "TRAVELER", "values": ["COUPLE"]},
        {"filterType": "THEME", "values": ["staff"]}]}
    assert found["pagination"]["page"] == 2 and found["pagination"]["items_per_page"] == fetch.REVIEW_PAGE_SIZE
    assert found["pagination"]["total_count"] <= fetch.MAX_REVIEWS and found["rating"] == 7.7


def test_hotel_reviews_pages_end_at_the_served_cap(no_cache, monkeypatch):
    # The Luxor (49205): the site counts 6,676 reviews but serves the 2,000 newest; page 41 is a 400.
    raw = fixture("hotel_reviews_41226")["data"]["reviewsByHotelIds"][0]
    raw = {**raw, "hotelReviews": {**raw["hotelReviews"], "totalReviews": 6676, "totalPages": 134}}
    monkeypatch.setattr(api, "fetch_hotel_reviews", lambda *args: raw)
    found = api.hotel_reviews("49205", None, None, None, None, None, 40)
    assert found["pagination"]["total_count"] == fetch.MAX_REVIEWS
    assert found["pagination"]["total_pages"] == fetch.MAX_REVIEWS // fetch.REVIEW_PAGE_SIZE == 40


def test_flight_pages(no_cache, monkeypatch):
    seen = {}

    def fake(slices, slice_filters, shown_slice, lower, upper, cabin, adults, children, infants):
        seen.update(slices=slices, filters=slice_filters, shown=shown_slice, lower=lower, upper=upper)
        return fixture("flights_one_way_nyc_lax")["data"]["airSearchResp"]
    monkeypatch.setattr(api, "fetch_flights", fake)
    base = {"origin": "NYC", "destination": "LAX", "date": "2027-01-15", "adults": 1, "children": 0, "infants": 0,
            "cabin_class": "ECO", "sort": "LOWEST_PRICE", "nonstop_only": True, "airlines": ["DL"],
            "departure_airports": ["JFK"], "departure_time": ["Evening"], "carry_on_included": True, "page": 1}
    found = api.flights_search_one_way(**base)
    assert (seen["shown"], seen["lower"], seen["upper"]) == (1, 1, 100) and len(seen["slices"]) == 1
    assert seen["filters"] == [{"sliceId": 1, "numOfStops": 0, "stopsFilterType": "MAX", "includedCarriers": ["DL"],
                                "origAirports": ["JFK"], "timebands": [{"takeoff": ["Evening"], "landing": []}],
                                "attributes": ["CARRY_ON"]}]
    row = found["results"][0]
    assert "departure_token" not in row and "/details/" in row["link"] and row["token"] in row["link"]
    assert found["trip_type"] == "one_way" and found["cabin_class"] == "economy" and found["currency"] == "USD"
    assert found["pagination"]["total_count"] > 200
    # a page past the end: the site answers the first window again, which is not that page
    found = api.flights_search_one_way(**{**base, "page": 40})
    assert seen["lower"] == 3901 and found["results"] == [] and found["pagination"]["total_count"] > 200


def test_round_trip_and_the_way_back(no_cache, monkeypatch):
    seen = {}

    def fake(slices, slice_filters, shown_slice, lower, upper, cabin, adults, children, infants):
        seen.update(slices=slices, filters=slice_filters, shown=shown_slice)
        name = "flights_round_trip_returns" if shown_slice == 2 else "flights_round_trip_departures"
        return fixture(name)["data"]["airSearchResp"]
    monkeypatch.setattr(api, "fetch_flights", fake)
    base = {"origin": "NYC", "destination": "LAX", "date": "2027-01-15", "return_date": "2027-01-22", "adults": 1,
            "children": 0, "infants": 0, "cabin_class": "ECO", "sort": "RECOMMENDED", "nonstop_only": True, "page": 1}
    found = api.flights_search_round_trip(**base)
    assert seen["shown"] == 1 and [s["departDate"] for s in seen["slices"]] == ["2027-01-15", "2027-01-22"]
    assert seen["slices"][1]["origins"][0]["location"] == "LAX"
    assert [f["numOfStops"] for f in seen["filters"]] == [0, 7]          # the filters go on the listed flights
    assert found["results"][0]["departure_token"] and "link" not in found["results"][0]
    found = api.flights_returning(**base, departure_token="3022027-01-15T17:59AAAAJFKLAX0")
    assert seen["shown"] == 2 and seen["filters"][0] == {"sliceId": 1, "numOfStops": 7, "stopsFilterType": "MAX",
                                                         "sliceKey": "3022027-01-15T17:59AAAAJFKLAX0"}
    assert seen["filters"][1]["numOfStops"] == 0
    row = found["results"][0]
    assert "departure_token" not in row and "NYC-LAX-20270115/LAX-NYC-20270122/details/" in row["link"]


def test_the_way_back_without_a_token_takes_the_first_departure(no_cache, monkeypatch):
    calls = []

    def fake(slices, slice_filters, shown_slice, lower, upper, cabin, adults, children, infants):
        calls.append({"shown": shown_slice, "filters": slice_filters})
        name = "flights_round_trip_returns" if shown_slice == 2 else "flights_round_trip_departures"
        return fixture(name)["data"]["airSearchResp"]
    monkeypatch.setattr(api, "fetch_flights", fake)
    departures = fixture("flights_round_trip_departures")["data"]["airSearchResp"]
    first = (departures.get("recommendedListings") or departures["listings"])[0]["slices"][0]["sliceKey"]
    base = {"origin": "NYC", "destination": "LAX", "date": "2027-01-15", "return_date": "2027-01-22", "adults": 1,
            "children": 0, "infants": 0, "cabin_class": "ECO", "sort": "RECOMMENDED", "nonstop_only": True,
            "page": 2, "departure_token": None}
    found = api.flights_returning(**base)
    # the departures are read with no filter, page 1; the caller's filters and page go on the way back
    assert [call["shown"] for call in calls] == [1, 2]
    assert calls[0]["filters"][0]["numOfStops"] == 7 and calls[1]["filters"][1]["numOfStops"] == 0
    assert calls[1]["filters"][0]["sliceKey"] == first
    keys = list(found)
    assert found["departure_token"] == first and keys.index("departure_token") == keys.index("trip_type") + 1
    assert found["pagination"]["page"] == 2


def test_the_way_back_of_a_trip_without_flights(no_cache, monkeypatch):
    monkeypatch.setattr(api, "fetch_flights", lambda *args: None)
    found = api.flights_returning(origin="NYC", destination="LAX", date="2027-01-15", return_date="2027-01-22",
                                  adults=1, children=0, infants=0, cabin_class="ECO", sort="RECOMMENDED", page=1,
                                  departure_token=None)
    assert found["results"] == [] and found["departure_token"] is None and found["pagination"]["total_count"] == 0


DETAILS_BY_SEARCH = {"flight": None, "origin": "NYC", "destination": "LAX", "date": "2027-01-15",
                     "return_date": None, "cabin_class": "BUS", "adults": 2, "children": 0, "infants": 0}


def test_flight_details_by_its_search_opens_the_first_fare(no_cache, monkeypatch):
    seen = {}

    def flights(slices, slice_filters, shown_slice, lower, upper, cabin, adults, children, infants):
        seen.update(slices=slices, filters=slice_filters, cabin=cabin, adults=adults)
        return fixture("flights_one_way_nyc_lax")["data"]["airSearchResp"]

    def details(flight, adults, children, infants):
        seen.update(flight=flight, details_adults=adults)
        return fixture("flight_details_one_way")["data"]["airPriceResponse"]
    monkeypatch.setattr(api, "fetch_flights", flights)
    monkeypatch.setattr(api, "fetch_flight_details", details)
    fare = api.flight_details(**DETAILS_BY_SEARCH)
    rows = fixture("flights_one_way_nyc_lax")["data"]["airSearchResp"]
    first = ((rows.get("recommendedListings") or []) + rows["listings"])[0]["priceKey"]
    assert seen["flight"] == first and seen["details_adults"] == 2
    assert (seen["cabin"], seen["adults"], len(seen["slices"])) == ("BUS", 2, 1)
    assert seen["slices"][0]["sortOptions"] == ["RECOMMENDED"] and seen["filters"][0]["numOfStops"] == 7
    assert fare["slices"] and fare["price"]["total"] > 0


def test_flight_details_by_a_round_trip_search(no_cache, monkeypatch):
    shown, seen = [], {}

    def flights(slices, slice_filters, shown_slice, lower, upper, cabin, adults, children, infants):
        shown.append(shown_slice)
        name = "flights_round_trip_returns" if shown_slice == 2 else "flights_round_trip_departures"
        return fixture(name)["data"]["airSearchResp"]
    monkeypatch.setattr(api, "fetch_flights", flights)
    monkeypatch.setattr(api, "fetch_flight_details", lambda flight, *args: seen.update(flight=flight) or
                        fixture("flight_details_one_way")["data"]["airPriceResponse"])
    api.flight_details(**{**DETAILS_BY_SEARCH, "return_date": "2027-01-22"})
    returns = fixture("flights_round_trip_returns")["data"]["airSearchResp"]
    assert shown == [1, 2] and seen["flight"] == ((returns.get("recommendedListings") or []) +
                                                   returns["listings"])[0]["priceKey"]


def test_flight_details_by_a_search_without_flights(no_cache, monkeypatch):
    monkeypatch.setattr(api, "fetch_flights", lambda *args: None)
    with pytest.raises(NotFound, match="no flights found from NYC to LAX on 2027-01-15"):
        api.flight_details(**DETAILS_BY_SEARCH)


def test_flight_details_by_token_asks_no_search(no_cache, monkeypatch):
    monkeypatch.setattr(api, "fetch_flights", lambda *args: pytest.fail("no search for a token"))
    monkeypatch.setattr(api, "fetch_flight_details", lambda flight, *args: {"priceKey": flight, "slices": []})
    fare = api.flight_details(flight="TOKEN", origin=None, destination=None, date=None, return_date=None,
                              cabin_class=None, adults=1, children=0, infants=0)
    assert fare["token"] == "TOKEN"


@pytest.fixture
def car_list(no_cache, monkeypatch):
    seen = {}

    def fake(pickup, dropoff, pickup_at, dropoff_at, currency, sort, driver_age, include_peer_to_peer):
        seen.update(pickup=pickup, dropoff=dropoff, pickup_at=pickup_at, dropoff_at=dropoff_at, sort=sort)
        return fixture("cars_lax")["data"]["rcSearch"]
    monkeypatch.setattr(api, "fetch_cars", fake)
    return seen


def _cars(**params):
    data = schemas.CarSearchSchema().load({"pickup_location": "LAX", "pickup_date": "2027-01-15",
                                           "dropoff_date": "2027-01-17", **params})
    return api.cars_search(**data)


@pytest.mark.skipif(schemas.date.today().isoformat() > "2027-01-14", reason="the fixture's dates have passed")
def test_cars_search_pages_one_list(car_list):
    first = _cars()
    assert car_list == {"pickup": "LAX", "dropoff": "LAX", "pickup_at": "20270115-10:00",
                        "dropoff_at": "20270117-10:00", "sort": "DEFAULT"}
    total = first["pagination"]["total_count"]
    assert total == first["unfiltered_count"] > 500 and len(first["results"]) == 100
    assert first["pagination"]["total_pages"] == -(-total // 100)
    assert first["pickup_datetime"] == "2027-01-15T10:00" and first["link"].endswith("/LAX/LAX/20270115-10:00/20270117-10:00/list")
    last = _cars(page=str(first["pagination"]["total_pages"]))
    assert 0 < len(last["results"]) <= 100 and last["results"][0]["id"] != first["results"][0]["id"]
    assert _cars(page="90")["results"] == []


@pytest.mark.skipif(schemas.date.today().isoformat() > "2027-01-14", reason="the fixture's dates have passed")
@pytest.mark.parametrize("params, check", [
    ({"deal_type": "express"}, lambda car: car["deal_type"] == "express"),
    ({"deal_type": "peer_to_peer"}, lambda car: car["company"]["name"] == "Turo"),
    ({"companies": "al,av"}, lambda car: car["company"]["code"] in ("AL", "AV")),
    ({"car_types": "economy, Compact"}, lambda car: {"Economy", "Compact"} & set(car["categories"])),
    ({"fuel_type": "electric"}, lambda car: car["fuel_type"] == "electric"),
    ({"unlimited_mileage": "true"}, lambda car: car["is_unlimited_mileage"]),
    ({"min_seats": "7"}, lambda car: car["seats"] >= 7),
    ({"max_price": "150"}, lambda car: min(r["total_price"] for r in [car["pricing"]] + car["other_rates"]) <= 150),
    ({"min_price": "400"}, lambda car: max(r["total_price"] for r in [car["pricing"]] + car["other_rates"]) >= 400),
    ({"payment": "pay_later"}, lambda car: any(not r["is_pay_now"] for r in [car["pricing"]] + car["other_rates"])),
    ({"free_cancellation": "true"},
     lambda car: any(r["is_free_cancellation"] for r in [car["pricing"]] + car["other_rates"])),
])
def test_cars_search_filters(car_list, params, check):
    found = _cars(**params)
    assert 0 < found["pagination"]["total_count"] < found["unfiltered_count"]
    assert all(check(car) for car in found["results"])


@pytest.mark.skipif(schemas.date.today().isoformat() > "2027-01-14", reason="the fixture's dates have passed")
def test_cars_search_by_place_name_and_one_way(car_list, monkeypatch):
    monkeypatch.setattr(api, "fetch_car_places", lambda text: {"searchItems": [
        {"type": "POI", "id": "123", "itemName": "A museum"},
        {"type": "AIRPORT", "id": "MIA", "itemName": "Miami Intl Airport (MIA), Miami, FL"}]})
    found = _cars(pickup_location="Miami", dropoff_location="MCO", sort="price")
    assert (car_list["pickup"], car_list["dropoff"], car_list["sort"]) == ("MIA", "MCO", "TOTAL_PRICE")
    assert found["matched_location"] == "Miami Intl Airport (MIA), Miami, FL"
    monkeypatch.setattr(api, "fetch_car_places", lambda text: {"searchItems": []})
    with pytest.raises(NotFound, match="see cars/locations"):
        _cars(pickup_location="zzzzqq")


def test_small_lists(no_cache, monkeypatch):
    monkeypatch.setattr(api, "fetch_hotel_places", lambda text: fixture("hotel_places_london"))
    found = api.locations_autocomplete("London")
    assert found["query"] == "London" and found["count"] == len(found["results"]) == 40
    monkeypatch.setattr(api, "fetch_city_at", lambda latitude, longitude: fixture("city_at_open_water"))
    with pytest.raises(NotFound, match="no city found"):
        api.locations_nearby(0.0, -150.0)
    monkeypatch.setattr(api, "fetch_city_at", lambda latitude, longitude: fixture("city_at_times_square"))
    assert api.locations_nearby(40.758, -73.9855)["city"]["name"] == "New York"
    monkeypatch.setattr(api, "fetch_top_places", lambda city_id, city_name, limit: fixture("top_places_unknown_city"))
    with pytest.raises(NotFound):
        api.locations_attractions({"city": "999999999999"}, 10)
    monkeypatch.setattr(api, "fetch_top_places", lambda city_id, city_name, limit: fixture("top_places_new_york"))
    found = api.locations_attractions({"text": "New York"}, 10)
    assert found["city"]["id"] == "3000016152" and found["count"] == 10
    monkeypatch.setattr(api, "fetch_car_companies", lambda: fixture("car_companies"))
    assert api.cars_companies()["count"] == 61
    monkeypatch.setattr(api, "fetch_hotel_price_guidance", lambda city, start, end, currency: (
        fixture("hotel_calendar_new_york")["data"]["hotelsPriceGuidance"]["data"]["datePriceMap"]
        if (start, end) == ("20270115", "20270213") else []))
    found = api.hotels_calendar(location="3000016152", start_date="2027-01-15", days=30, currency="USD")
    assert found["count"] == 31 and found["city_id"] == "3000016152"
    monkeypatch.setattr(api, "fetch_flight_price_guide",
                        lambda origin, destination, day, cabin, days: fixture("flight_calendar_nyc_lax")["data"]["airPriceGuide"]["records"])
    found = api.flights_calendar(origin="NYC", destination="LAX", date="2027-01-15", cabin_class="ECO")
    assert found["count"] > 20 and found["cabin_class"] == "economy"


@pytest.mark.parametrize("name", ["hotel_search_new_york", "hotel_search_near_place"])
def test_hotels_search_takes_every_value_hotels_filters_lists(name):
    raw = fixture(name)["data"]["standaloneHotelListings"]
    for item in api.parsers.parse_hotel_filters(raw):
        if " / " in item["param"]:
            continue                                                    # the budget steps: two params
        for option in item["options"]:
            schemas.HotelSearchSchema().load({"location": "3000016152", item["param"]: option["value"]})
    for sort in api.parsers.parse_hotel_sorts(raw):
        schemas.HotelSearchSchema().load({"location": "3000016152", "sort": sort})


def test_tables_agree_with_the_site():
    """Every public value of a refs.py table is one the site's own filter lists carry (the fixtures)."""
    listing = fixture("hotel_search_new_york")["data"]["standaloneHotelListings"]["searchSummary"]
    options = {item["filterType"]: {option["value"] for option in item["options"]} for item in listing["filters"]}
    assert set(refs.AMENITIES.values()) == options["AMENITY"]
    near = fixture("hotel_search_near_place")["data"]["standaloneHotelListings"]["searchSummary"]
    near_types = next({option["value"] for option in item["options"]} for item in near["filters"]
                      if item["filterType"] == "PROPERTY_TYPE")
    assert set(refs.PROPERTY_TYPES.values()) == options["PROPERTY_TYPE"] | near_types   # Guesthouses: only there
    assert set(refs.THEMES.values()) == options["PROPERTY_THEME"]
    assert set(refs.DEAL_TYPES.values()) == options["PRODUCT"] and set(refs.BEDS.values()) == options["BEDS"]
    assert {str(n) for n in refs.MIN_GUEST_RATINGS} == options["GUEST_RATING"]
    assert set(refs.HOTEL_SORTS.values()) == {option["value"] for option in listing["sort"]["options"]}
    reviews = fixture("hotel_reviews_41226")["data"]["reviewsByHotelIds"][0]["filterSummary"]
    assert set(refs.REVIEW_SORTS.values()) == {option["value"] for option in reviews["sortOptions"]}
    by_type = {item["filterType"]: {option["value"] for option in item["options"]} for item in reviews["filters"]}
    assert set(refs.REVIEW_RATINGS.values()) == by_type["RATING"]
    assert set(refs.REVIEW_SEASONS.values()) == by_type["TIME_OF_YEAR"]
    assert by_type["TRAVELER"] <= set(refs.TRAVELER_TYPES.values())
    assert by_type["THEME"] <= set(refs.REVIEW_TOPICS)                  # this hotel's: amenities, cleanliness too
    flights = fixture("flights_one_way_nyc_lax")["data"]["airSearchResp"]["filterDefaults"]
    assert {option["value"] for option in flights["SORT_OPTIONS"]} | {"RECOMMENDED"} == set(refs.FLIGHT_SORTS.values())
    bands = {band["label"] for band in flights["TIME"][0]["categories"][0]["takeoff"]["timebands"]}
    assert bands == set(refs.TIME_BANDS.values())
