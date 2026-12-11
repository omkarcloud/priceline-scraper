"""Offline tests for priceline/parsers.py: every parser against every
fixture (a full answer, a sparse one, and what an empty or unknown answer
becomes).

    python -m pytest priceline/test_parsers.py -q
"""
import gzip
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from priceline import parsers  # noqa: E402

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def fixture(name):
    """A fixture by its name without the extension; a large one is kept packed."""
    path = os.path.join(FX, name + ".json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    with gzip.open(path + ".gz", "rt", encoding="utf-8") as f:
        return json.load(f)


def keys_of(value, prefix=""):
    """Every key path of a nested record (lists by their first item)."""
    out = set()
    if isinstance(value, dict):
        for key, item in value.items():
            out.add(prefix + key)
            out |= keys_of(item, prefix + key + ".")
    elif isinstance(value, list) and value:
        out |= keys_of(value[0], prefix)
    return out


def camel(keys):
    return [key for key in keys if any(ch.isupper() for ch in key.split(".")[-1])]


# ---- small readers -------------------------------------------------------------------

@pytest.mark.parametrize("value, expected", [
    ("121.39", 121.39), ("1,234.50", 1234.5), (89, 89), (168.4, 168.4), ("4", 4), ("", None), (None, None),
    ("n/a", None), (True, None),
])
def test_num(value, expected):
    assert parsers._num(value) == expected


@pytest.mark.parametrize("value, expected", [
    ("9.0", (9, False)), ("8.7", (8.7, False)), ("9+", (9, True)), ("", (None, False)), (None, (None, False)),
])
def test_score(value, expected):
    assert parsers._score(value) == expected


@pytest.mark.parametrize("value, expected", [
    ("366", 366), (366, 366), ("6h 28m", 388), ("2h", 120), ("45m", 45), ("", None), (None, None), ("soon", None),
])
def test_duration_minutes(value, expected):
    assert parsers._duration_minutes(value) == expected


@pytest.mark.parametrize("value, expected", [
    ("//s1.pclncdn.com/a.png", "https://s1.pclncdn.com/a.png"), ("/cart/x", "https://www.priceline.com/cart/x"),
    ("https://a.b/c", "https://a.b/c"), ("www.aa.com/bags", "https://www.aa.com/bags"), ("", None), (None, None),
])
def test_absolute(value, expected):
    assert parsers._absolute(value) == expected


@pytest.mark.parametrize("text, check_in, expected", [
    ("until January 12 at 11:59pm", "2027-01-15", "2027-01-12T23:59:00"),
    ("until December 30 at 03:59pm", "2027-01-02", "2026-12-30T15:59:00"),      # the year before the stay
    ("until January 7 at 12:05am", "2027-01-15", "2027-01-07T00:05:00"),
    ("March 3, 2027 at 9:00am", None, "2027-03-03T09:00:00"),
    ("until January 12 at 11:59pm", None, None), ("", "2027-01-15", None), (None, None, None),
    ("soon", "2027-01-15", None),
])
def test_cancellation_deadline(text, check_in, expected):
    assert parsers.cancellation_deadline(text, check_in) == expected


@pytest.mark.parametrize("value, expected", [
    ("Great stay", "Great stay"), ("n/a", None), ("N/A", None), (" - ", None), ("", None), (None, None),
    ("Nothing", "Nothing"),
])
def test_review_text(value, expected):
    assert parsers._review_text(value) == expected


# ---- places --------------------------------------------------------------------------

def test_hotel_places():
    places = parsers.parse_hotel_places(fixture("hotel_places_london"))
    assert len(places) == 40
    assert {place["type"] for place in places} == {"city", "airport", "place", "hotel"}
    city = places[0]
    assert city == {**city, "id": "3000035825", "type": "city", "name": "London, United Kingdom",
                    "city": "London", "country": "United Kingdom", "latitude": 51.50853, "longitude": -0.12574}
    airport = next(place for place in places if place["type"] == "airport")
    assert airport["id"] == "LHR"
    place = next(place for place in places if place["type"] == "place")
    assert place["category"] and place["city_id"]
    assert not camel(keys_of(places))
    assert parsers.parse_hotel_places(fixture("hotel_places_none")) == []
    assert parsers.parse_hotel_places(None) == []


def test_airports():
    airports = parsers.parse_airports(fixture("airports_london"))
    assert airports[0] == {**airports[0], "code": "LON", "type": "city", "city": "London", "latitude": None,
                           "state_code": None, "time_zone": "Europe/London"}
    heathrow = next(a for a in airports if a["code"] == "LHR")
    assert heathrow["type"] == "airport" and heathrow["city_code"] == "LON" and heathrow["latitude"] > 51
    assert parsers.parse_airports(fixture("airports_none")) == []


def test_hotel_places_reads_the_word_null_as_no_address():
    raw = {"searchItems": [{"id": "320213503", "type": "HOTEL", "itemName": "A flat - Wembley, United Kingdom",
                            "address": "null", "cityID": "3000035959"},
                           {"id": "1", "type": "HOTEL", "itemName": "A hotel", "address": "1 Null Street"}]}
    places = parsers.parse_hotel_places(raw)
    assert places[0]["address"] is None and places[1]["address"] == "1 Null Street"


def test_car_places():
    places = parsers.parse_car_places(fixture("car_places_london"))
    assert {place["type"] for place in places} == {"airport", "city", "place", "rental_counter"}
    assert places[0] == {**places[0], "id": "LHR", "type": "airport", "airport_name": "Heathrow Airport",
                         "country_code": "GB", "company": None}
    counter = next(place for place in places if place["type"] == "rental_counter")
    assert counter["company"]["code"] and counter["address"] and counter["phone"]
    assert parsers.parse_car_places(fixture("car_places_none")) == []


def test_city_at():
    found = parsers.parse_city_at(fixture("city_at_times_square"))
    assert found["city"] == {**found["city"], "id": "3000016152", "name": "New York", "state_code": "NY",
                             "country_code": "US", "display_name": "New York, NY"}
    assert [city["name"] for city in found["nearby_cities"]][:2] == ["Weehawken", "Hoboken"]
    assert found["nearby_cities"][0]["distance_miles"] == 3.4
    assert parsers.parse_city_at(fixture("city_at_open_water")) is None
    assert parsers.parse_city_at(None) is None


def test_top_places():
    places = parsers.parse_top_places(fixture("top_places_new_york"))
    assert len(places) == 10
    assert places[0] == {**places[0], "id": "78326305", "name": "Times Square", "city_id": "3000016152",
                         "category": "Monuments and Landmarks"}
    assert parsers.parse_top_places(fixture("top_places_unknown_city")) == []


def test_car_companies():
    companies = parsers.parse_car_companies(fixture("car_companies"))
    assert len(companies) == 61
    first = companies[0]
    assert first == {**first, "code": "DF", "name": "Driving Force", "legal_name": "DRIVING FORCE",
                     "phone": "1-800-936-9353", "is_active": True, "is_peer_to_peer": False,
                     "created_date": "2015-04-29"}
    assert first["logo"].startswith("https://")
    assert any(company["is_peer_to_peer"] for company in companies)
    assert parsers.parse_car_companies({}) == []


# ---- hotels: search ------------------------------------------------------------------

def _search(name="hotel_search_new_york"):
    return fixture(name)["data"]["standaloneHotelListings"]


def test_hotel_search():
    found = parsers.parse_hotel_search(_search(), "USD", "2027-01-15", "2027-01-17")
    assert found["place"] == {**found["place"], "city_id": "3000016152", "name": "New York, NY", "country_code": "US"}
    assert found["total_count"] > 700
    assert found["price_insight"]["by_star_level"][0] == {
        **found["price_insight"]["by_star_level"][0], "star_level": 1}
    assert len(found["results"]) == 30
    assert not camel(keys_of(found))


def test_hotel_row_standard():
    rows = parsers.parse_hotel_search(_search(), "USD", "2027-01-15", "2027-01-17")["results"]
    row = next(row for row in rows if row["deal_type"] == "standard")
    assert row["id"].isdigit() and row["name"]
    assert row["link"] == f"https://www.priceline.com/relax/at/{row['id']}/from/20270115/to/20270117/rooms/1"
    assert isinstance(row["star_rating"], (int, float)) and 1 <= row["star_rating"] <= 5
    assert 0 < row["guest_rating"] <= 10 and row["is_guest_rating_a_minimum"] is False
    assert row["review_count"] > 0 and row["review_scores"][0]["name"]
    assert row["location"]["latitude"] and row["location"]["city_id"] == "3000016152"
    assert row["images"][0]["link"].startswith("https://")
    pricing = row["pricing"]
    assert pricing["currency"] == "USD"
    assert 0 < pricing["price_per_night"] < pricing["total_price"]
    assert pricing["total_before_tax"] and pricing["taxes"]
    assert any(row["is_sponsored"] for row in rows)


def test_hotel_row_express():
    rows = parsers.parse_hotel_search(_search(), "USD", "2027-01-15", "2027-01-17")["results"]
    row = next(row for row in rows if row["deal_type"] == "express")
    assert row["link"] is None and row["address"] is None and row["brand"] is None
    assert row["name"].startswith("A ") and "Hotel" in row["name"]
    assert row["star_rating"] in (1, 2, 2.5, 3, 3.5, 4, 4.5, 5)        # read from "4-Star Hotel"
    assert row["is_guest_rating_a_minimum"] is True and row["guest_rating"] >= 5
    assert row["neighborhood"]["name"] and row["neighborhood"]["description"]
    assert any(row["possible_brands"] for row in rows if row["deal_type"] == "express")
    assert row["pricing"]["price_per_night"] > 0 and row["pricing"]["savings_percent"] > 0


def test_hotel_search_near_a_place_has_distances():
    rows = parsers.parse_hotel_search(_search("hotel_search_near_place"), "USD")["results"]
    assert any(row["distance"] for row in rows)
    prices = [row["pricing"]["price_per_night"] for row in rows if row["deal_type"] == "standard"]
    assert prices == sorted(prices)                                    # captured with the price sort


def test_hotel_search_without_rows():
    assert parsers.parse_hotel_search(None) == {"place": None, "total_count": 0, "price_insight": None, "results": []}


def test_hotel_filters():
    filters = {item["param"]: item for item in parsers.parse_hotel_filters(_search())}
    assert {"neighborhoods", "stars", "amenities", "min_guest_rating", "beds", "property_types", "brands",
            "deal_type", "theme", "near_attraction", "free_cancellation", "pay_later"} <= set(filters)
    amenities = {option["value"] for option in filters["amenities"]["options"]}
    assert {"pool", "free_breakfast", "fitness_center"} <= amenities    # the values hotels/search takes
    assert {option["value"] for option in filters["deal_type"]["options"]} == {"standard", "express"}
    assert filters["property_types"]["options"][0] == {"value": "hotel", "label": "Hotels", "description": None,
                                                       "count": filters["property_types"]["options"][0]["count"]}
    assert any(option["description"] for option in filters["deal_type"]["options"])
    assert filters["neighborhoods"]["is_multiple"] is True and filters["theme"]["is_multiple"] is False
    assert filters["neighborhoods"]["options"][0]["value"].isdigit()
    assert filters["free_cancellation"]["options"][0]["count"] > 0
    assert parsers.parse_hotel_filters(None) == []
    assert parsers.parse_hotel_sorts(_search()) == ["recommended", "price", "review_score", "savings"]
    # the search around a place lists one more property type ("Guesthouses") and one more sort ("Nearby")
    near = _search("hotel_search_near_place")
    types = next(item for item in parsers.parse_hotel_filters(near) if item["param"] == "property_types")
    assert "guesthouse" in {option["value"] for option in types["options"]}
    assert parsers.parse_hotel_sorts(near) == ["recommended", "price", "review_score", "savings"]


# ---- hotels: details, rooms ----------------------------------------------------------

def test_hotel_details():
    hotel = parsers.parse_hotel_details(fixture("hotel_details_41226")["data"]["rtlHotelDetails"])
    assert hotel == {**hotel, "id": "41226", "name": "Royalton New York", "star_rating": 4,
                     "link": "https://www.priceline.com/relax/at/41226", "address": "44 West 44th Street, New York, NY"}
    assert hotel["location"] == {**hotel["location"], "city_id": "3000016152", "city": "New York",
                                 "country": "United States", "latitude": 40.75552339}
    assert hotel["description"].startswith("This New York City hotel")
    assert hotel["image_count"] == len(hotel["images"]) > 20
    assert hotel["image_groups"][0]["name"] and hotel["image_groups"][0]["images"]
    assert len(hotel["amenities"]) > 20 and hotel["amenity_groups"][0]["amenities"]
    assert {"check_in", "check_out"} <= {policy["type"] for policy in hotel["policies"]}
    assert hotel["policies"][0]["details"] == ["After 3:00 PM"]
    assert hotel["policy_summary"][0]["items"]
    assert hotel["review_summary"]["text"] and hotel["review_summary"]["sections"][0]["title"] == "Guests Love"
    assert hotel["neighborhood"]["description"]
    assert hotel["brand"] is None                                      # the site writes "No brand"
    assert not camel(keys_of(hotel))


def test_hotel_details_sparse():
    hotel = parsers.parse_hotel_details(fixture("hotel_details_sparse_601999452")["data"]["rtlHotelDetails"])
    assert hotel["id"] == "601999452" and hotel["name"]
    assert hotel["review_summary"] is None or not hotel["review_summary"]["text"]
    assert isinstance(hotel["amenities"], list) and isinstance(hotel["images"], list)


def test_hotel_details_unknown_is_an_empty_shell():
    hotel = parsers.parse_hotel_details(fixture("hotel_details_unknown")["data"]["rtlHotelDetails"])
    assert hotel["name"] is None and hotel["address"] is None           # fetch raises NotFound on this


def test_hotel_rooms():
    found = parsers.parse_hotel_rooms(fixture("hotel_rooms_41226")["data"]["rtlHotelDetails"], "USD", "2027-01-15")
    assert found["room_count"] == len(found["rooms"]) == 20
    assert found["lowest_rate"]["price_per_night"] > 0 and found["lowest_rate"]["currency"] == "USD"
    assert found["highlights"][0]["title"] and found["top_amenities"] and found["stand_outs"]
    room = found["rooms"][0]
    assert room == {**room, "name": "Standard Queen Room", "beds": "1 Queen Bed", "max_occupancy": 2,
                    "size_sq_ft": 248}
    assert room["facilities"] and room["images"][0]["link"].startswith("https://")
    rate = room["rates"][0]
    assert rate["price_per_night"] < rate["total_price"]
    assert rate["total_price"] == pytest.approx(rate["stay_price"] + rate["fees"] + rate["taxes"], abs=0.02)
    assert rate["cancellation_policy"] == "Non Refundable" and rate["is_fully_refundable"] is False
    assert rate["mandatory_fee"] == "+$40 daily hotel fee"
    refundable = [rate for room in found["rooms"] for rate in room["rates"] if rate["is_fully_refundable"]]
    assert refundable and refundable[0]["free_cancellation_until"].startswith("2027-01-")
    assert refundable[0]["free_cancellation_until"] < "2027-01-15T00:00:00"
    assert not camel(keys_of(found))


def test_hotel_rooms_nothing_on_sale():
    found = parsers.parse_hotel_rooms(fixture("hotel_rooms_unknown")["data"]["rtlHotelDetails"], "USD")
    assert found == {"lowest_rate": None, "highlights": [], "top_amenities": [], "stand_outs": [], "room_count": 0,
                     "rooms": []}


# ---- hotels: reviews, similar, calendar ----------------------------------------------

def test_hotel_reviews():
    found = parsers.parse_hotel_reviews(fixture("hotel_reviews_41226")["data"]["reviewsByHotelIds"][0])
    assert found["rating"] == 7.7 and found["review_count"] > 2000
    assert 0 < found["served_count"] <= 2000 and found["total_pages"] > 1
    assert {score["name"] for score in found["scores"]} == {"Location", "Staff", "Cleanliness"}
    assert len(found["results"]) == 30
    review = found["results"][0]
    assert review["id"].isdigit() and len(review["date"]) == 7 and review["date"][4] == "-"
    assert 1 <= review["rating"] <= 10
    assert review["reviewer"]["name"] and review["reviewer"]["traveler_type"] == review["reviewer"]["traveler_type"].lower()
    assert {item["name"] for item in found["breakdown"]} >= {"rating", "time_of_year", "traveler"}
    assert any(review["positive_text"] for review in found["results"])
    assert not camel(keys_of(found))


def test_hotel_reviews_none():
    found = parsers.parse_hotel_reviews(fixture("hotel_reviews_none")["data"]["reviewsByHotelIds"][0])
    assert found["results"] == [] and found["served_count"] == 0 and found["rating"] is None
    assert found["review_count"] is None


def test_similar_hotels():
    hotels = parsers.parse_similar_hotels(fixture("similar_hotels_41226")["data"]["similarRetailHotels"],
                                          "2027-01-15", "2027-01-17")
    assert len(hotels) == 22
    priced = next(hotel for hotel in hotels if hotel["pricing"])
    assert priced["pricing"]["currency"] == "USD" and priced["pricing"]["price_per_night"] > 0
    assert priced["link"].endswith("/from/20270115/to/20270117/rooms/1")
    assert priced["star_rating"] and priced["latitude"] and priced["is_in_same_area"] in (True, False)
    assert any(hotel["pricing"] is None for hotel in hotels)            # the site prices only some of them
    assert parsers.parse_similar_hotels(fixture("similar_hotels_none")["data"]["similarRetailHotels"]) == []


def test_hotel_calendar():
    days = parsers.parse_hotel_calendar(
        fixture("hotel_calendar_new_york")["data"]["hotelsPriceGuidance"]["data"]["datePriceMap"])
    assert len(days) == 31 and days[0]["date"] == "2027-01-15"
    first = days[0]
    assert first["min_price"] <= first["average_price"] <= first["max_price"]
    assert {line["star_level"] for line in first["prices"]} == {None, 1, 2, 3, 4, 5}
    assert {line["deal_type"] for line in first["prices"]} == {"standard", "express"}
    assert parsers.parse_hotel_calendar(
        fixture("hotel_calendar_unknown_city")["data"]["hotelsPriceGuidance"]["data"]["datePriceMap"]) == []


# ---- flights -------------------------------------------------------------------------

def _flights(name):
    return fixture(name)["data"]["airSearchResp"]


def test_flight_search_one_way():
    found = parsers.parse_flight_search(_flights("flights_one_way_nyc_lax"))
    assert found["trip_type"] == "one_way" and found["total_count"] > 200
    assert found["lowest_price"] > 0 and found["window_start"] == 1
    assert len(found["results"]) == 30
    options = found["filter_options"]
    assert options["stops"][0] == {**options["stops"][0], "max_stops": 0, "label": "Nonstop"}
    assert {"value", "label", "count", "price_from"} == set(options["airlines"][0])
    assert options["departure_airports"] and options["arrival_airports"]
    assert not camel(keys_of(found))


def test_flight_row():
    row = parsers.parse_flight_search(_flights("flights_one_way_nyc_lax"))["results"][0]
    assert len(row["token"]) > 40 and row["departure_token"]
    assert row["price"] == {**row["price"], "currency": "USD"} and row["price"]["total"] > 0
    assert "child" not in row["price"]                                  # a search for one adult
    assert row["airlines"][0]["code"] and row["airlines"][0]["name"]
    flight = row["slices"][0]
    assert flight["duration_minutes"] > 300 and flight["stop_count"] in (0, 1, 2)
    assert flight["departure"]["airport_code"] in ("JFK", "EWR", "LGA")
    assert flight["departure"]["time"].startswith("2027-01-15T") and flight["arrival"]["airport_code"] == "LAX"
    assert len(flight["segments"]) == flight["stop_count"] + 1 == len(flight["layovers"]) + 1
    segment = flight["segments"][0]
    assert segment["flight_number"][:2] == segment["airline"]["code"] and segment["cabin_class"] == "economy"
    brand = row["fare_brands"][0]
    assert brand["name"] and brand["token"] and brand["total_price"] > 0
    assert {extra["status"] for extra in brand["extras"]} <= {"included", "fee", "not_available", None}


def test_flight_search_round_trip():
    departures = parsers.parse_flight_search(_flights("flights_round_trip_departures"))
    assert departures["trip_type"] == "round_trip"
    assert all(len(row["slices"]) == 1 and row["departure_token"] for row in departures["results"])
    returns = parsers.parse_flight_search(_flights("flights_round_trip_returns"))
    way_back = returns["results"][0]["slices"][0]
    assert way_back["departure"]["airport_code"] == "LAX" and way_back["departure"]["time"].startswith("2027-01-22T")


def test_flight_search_recommended_rows_lead():
    """With the recommended sort the site sometimes sets its top picks apart
    (`recommendedListings`): they are part of the page, not copies."""
    raw = dict(_flights("flights_one_way_nyc_lax"))
    rows = raw["listings"]
    raw["recommendedListings"], raw["listings"] = rows[:5], rows[5:]
    found = parsers.parse_flight_search(raw)
    assert [row["is_recommended"] for row in found["results"]] == [True] * 5 + [False] * 25
    assert [row["token"] for row in found["results"]] == [row["priceKey"] for row in rows]


def test_flight_row_operated_by_another_carrier():
    raw = dict(_flights("flights_one_way_nyc_lax")["listings"][0])
    raw["operatedByAirlines"] = [{"flightNumber": None, "airline": "American Airlines"}]
    assert parsers.parse_flight_row(raw, {})["operated_by"] == ["American Airlines"]


def test_prices_of_a_family():
    price = parsers._prices([{"type": "TOTAL_PRICE", "amount": 505.2, "currencyCode": "USD"},
                             {"type": "AVG_PRICE", "amount": 168.4}, {"type": "CHILD", "amount": 168.4},
                             {"type": "ADULT", "amount": 168.4}])
    assert price == {"currency": "USD", "total": 505.2, "per_traveler": 168.4, "adult": 168.4, "child": 168.4}


def test_flight_search_none():
    assert parsers.parse_flight_search(None)["results"] == []
    assert parsers.parse_flight_search(None)["total_count"] == 0


def test_flight_details_one_way():
    fare = parsers.parse_flight_details(fixture("flight_details_one_way")["data"]["airPriceResponse"])
    assert fare["trip_type"] == "one_way" and len(fare["slices"]) == 1
    price = fare["price"]
    assert price["total"] == pytest.approx(price["base_fare"] + price["taxes_and_fees"], abs=0.02)
    flight = fare["slices"][0]
    assert flight["departure"]["latitude"] and flight["departure"]["utc_offset"]
    assert flight["segments"][0]["aircraft"] and flight["segments"][0]["cabin_name"]
    assert fare["baggage"][0]["bags"][0] == {**fare["baggage"][0]["bags"][0], "type": "personal_item",
                                             "availability": "included", "cost": 0, "currency": "USD"}
    assert fare["baggage"][0]["policy_link"].startswith("https://")
    assert fare["fare_brands"] and fare["fare_brands"][0]["extras"]
    assert fare["fare_options"] and fare["fare_options"][0]["token"] and fare["fare_options"][0]["total_price"] > 0
    assert not camel(keys_of(fare))


def test_flight_details_round_trip():
    fare = parsers.parse_flight_details(fixture("flight_details_round_trip")["data"]["airPriceResponse"])
    assert fare["trip_type"] == "round_trip" and len(fare["slices"]) == 2
    assert {entry["slice_number"] for entry in fare["baggage"]} == {1, 2}
    assert all(option["fare_brands"] for option in fare["fare_options"])
    assert len(fare["fare_options"][0]["fare_brands"]) == 2             # one brand per direction


@pytest.mark.parametrize("name", ["flight_details_unknown", "flight_details_expired"])
def test_flight_details_unknown_token(name):
    fare = parsers.parse_flight_details(fixture(name)["data"]["airPriceResponse"])
    assert fare["slices"] == [] and fare["price"]["total"] is None      # fetch raises NotFound on this


def test_flight_calendar():
    days = parsers.parse_flight_calendar(fixture("flight_calendar_nyc_lax")["data"]["airPriceGuide"]["records"])
    assert len(days) > 20 and days == sorted(days, key=lambda day: day["date"])
    first = days[0]
    assert first == {**first, "date": "2027-01-15", "currency": "USD", "cabin_class": "economy"}
    assert first["price"] > 0 and len(first["airline_code"]) == 2 and first["stop_count"] in (0, 1, 2)
    assert first["origin_airport"] in ("JFK", "EWR", "LGA") and len(first["departure_time"]) == 5
    assert parsers.parse_flight_calendar(fixture("flight_calendar_none")["data"]["airPriceGuide"]["records"]) == []


# ---- cars ----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def cars():
    return parsers.parse_car_search(fixture("cars_lax")["data"]["rcSearch"])


def test_car_search_lists_every_car_once(cars):
    raw = fixture("cars_lax")["data"]["rcSearch"]["vehicles"]
    ids = [car["id"] for car in cars["results"]]
    assert len(ids) == len(set(ids)) == len({vehicle["id"] for vehicle in raw}) < len(raw)
    assert cars["is_one_way"] is False
    assert {car["deal_type"] for car in cars["results"]} == {"standard", "express", "peer_to_peer"}
    assert not camel(keys_of(cars))


def test_car_standard(cars):
    car = next(car for car in cars["results"] if car["deal_type"] == "standard" and car["other_rates"])
    assert car["name"] and car["example"] and car["car_code"] and car["categories"]
    assert all(not category[-1].isdigit() for category in car["categories"])   # labels, not "economy004"
    assert car["company"]["code"] and car["company"]["name"] and car["company"]["logo"].startswith("https://")
    assert car["seats"] >= 2 and car["fuel_type"] in ("gasoline", "hybrid", "electric")
    assert car["pricing"]["currency"] == "USD" and car["pricing"]["total_price"] > 0
    assert "daily_price" not in car["pricing"] and "transmission" not in car   # empty in every row the site sends
    # the same car at its pay-now and pay-later rate
    assert {car["pricing"]["is_pay_now"], car["other_rates"][0]["is_pay_now"]} == {True, False}
    assert car["pickup"]["airport_code"] == "LAX" and car["pickup"]["latitude"] and car["pickup"]["city"] == "Los Angeles"
    assert car["dropoff"]["city"] == "Los Angeles" and "address" not in car["dropoff"]
    assert car["rental_days"] == 2
    reviews = car["pickup"]["counter_reviews"]
    assert reviews["rating"] > 0 and reviews["review_count"] > 0
    assert {"Location", "Typical Wait Time"} <= {line["name"] for line in reviews["breakdown"]}
    assert any(line["text"] for line in reviews["breakdown"]) and car["pickup"]["country"] == "United States"


def test_car_express(cars):
    car = next(car for car in cars["results"] if car["deal_type"] == "express")
    assert car["company"] is None and len(car["possible_companies"]) > 1
    assert car["pricing"]["savings_percent"] > 0 and car["pricing"]["original_total_price"] > car["pricing"]["total_price"]


def test_car_peer_to_peer(cars):
    car = next(car for car in cars["results"] if car["deal_type"] == "peer_to_peer")
    assert car["company"]["name"] == "Turo" and car["is_exact_model"] is True and car["example"] is None
    assert car["is_all_star_host"] in (True, False)
    assert car["possible_companies"] == []


def test_car_categories():
    raw = fixture("cars_lax")["data"]["rcSearch"]
    categories = parsers.car_categories(raw)
    assert categories["economy004"] == "Economy" and len(categories) > 20
    assert parsers.car_categories(None) == {} and parsers.counter_ratings(None) == {}
    assert any(car["cancellation_summary"] for car in parsers.parse_car_search(raw)["results"])
    assert any(car["pricing"]["cancellation_details"] for car in parsers.parse_car_search(raw)["results"])
    assert parsers.parse_car_search(None) == {"is_one_way": False, "results": []}
