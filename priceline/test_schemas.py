"""Offline tests for the /priceline/* request schemas and the id / link
resolvers behind them.

    python -m pytest priceline/test_schemas.py -q
"""
import os
import sys
from datetime import date, timedelta

import pytest
from marshmallow import ValidationError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from priceline import refs, schemas  # noqa: E402
from schema_fields import load_query  # noqa: E402

SOON = (date.today() + timedelta(days=40)).isoformat()
LATER = (date.today() + timedelta(days=43)).isoformat()


def _errors(schema, params):
    with pytest.raises(ValidationError) as e:
        schema().load(params)
    return e.value.normalized_messages()


# ---- resolvers -----------------------------------------------------------------------

@pytest.mark.parametrize("value", [
    "41226", " 41226 ",
    "https://www.priceline.com/relax/at/41226/from/20270115/to/20270117/rooms/1",
    "www.priceline.com/relax/at/41226",
    "https://www.priceline.com/hotel-deals/en-us/P3000016152/H41226/royalton-new-york?x=1",
])
def test_resolve_hotel(value):
    assert refs.resolve_hotel(value) == "41226"


@pytest.mark.parametrize("value", ["royalton", "", "https://www.booking.com/hotel/41226",
                                   "https://www.priceline.com/relax/in/3000016152/from/20270115/to/20270117/rooms/1"])
def test_resolve_hotel_refuses(value):
    with pytest.raises(ValueError):
        refs.resolve_hotel(value)


@pytest.mark.parametrize("value, expected", [
    ("3000016152", {"city": "3000016152"}),
    ("https://www.priceline.com/relax/in/3000016152/from/20270115/to/20270117/rooms/1?sort=PRICE", {"city": "3000016152"}),
    ("https://www.priceline.com/hotel-deals/en-us/P3000016152/H11286903/yotel", {"city": "3000016152"}),
    ("Paris", {"text": "Paris"}), ("times square", {"text": "times square"}), ("JFK", {"text": "JFK"}),
])
def test_resolve_location(value, expected):
    assert refs.resolve_location(value) == expected


@pytest.mark.parametrize("value", ["x", "https://www.expedia.com/Paris", "https://www.priceline.com/rentalcars/"])
def test_resolve_location_refuses(value):
    with pytest.raises(ValueError):
        refs.resolve_location(value)


def test_resolve_city_wants_an_id():
    assert refs.resolve_city("3000016152") == "3000016152"
    with pytest.raises(ValueError):
        refs.resolve_city("Paris")


@pytest.mark.parametrize("value, expected", [("jfk", "JFK"), (" NYC ", "NYC")])
def test_resolve_airport(value, expected):
    assert refs.resolve_airport(value) == expected


@pytest.mark.parametrize("value", ["New York", "JF", "J1K", ""])
def test_resolve_airport_refuses(value):
    with pytest.raises(ValueError):
        refs.resolve_airport(value)


TOKEN = "CgJ2MRIkNGI5OTVlMDQtY2I0Yi00YzEwLWI0YjItZGE5NmQzMjBkYTdjGAEiB0NMQVNTSUMqBQieAhABMgVndXNlNDow"


@pytest.mark.parametrize("value", [
    TOKEN,
    f"https://www.priceline.com/m/fly/search/NYC-LAX-20270115/details/{TOKEN}?&num-adults=1&price-key={TOKEN}",
    f"https://www.priceline.com/m/fly/search/NYC-LAX-20270115/details/{TOKEN}",
])
def test_resolve_flight(value):
    assert refs.resolve_flight(value) == TOKEN


@pytest.mark.parametrize("value", ["abc", "", "https://www.priceline.com/m/fly/search/NYC-LAX-20270115/"])
def test_resolve_flight_refuses(value):
    with pytest.raises(ValueError):
        refs.resolve_flight(value)


@pytest.mark.parametrize("value, expected", [
    ("lax", {"code": "LAX"}), ("99993000016152", {"code": "99993000016152"}), ("Miami", {"text": "Miami"}),
    ("https://www.priceline.com/drive/search/r/listings/LAX/SFO/20270115-10:00/20270117-10:00/list", {"code": "LAX"}),
])
def test_resolve_car_location(value, expected):
    assert refs.resolve_car_location(value) == expected


def test_links_and_dates():
    assert refs.compact_date("2027-01-15") == "20270115" and refs.dashed_date("20270115") == "2027-01-15"
    assert refs.dashed_date("soon") is None
    assert refs.car_datetime("2027-01-15", "10:00") == "20270115-10:00"
    assert refs.hotel_link("41226") == "https://www.priceline.com/relax/at/41226"
    assert refs.flight_link("NYC", "LAX", "2027-01-15", "T", "2027-01-22", 2) == (
        "https://www.priceline.com/m/fly/search/NYC-LAX-20270115/LAX-NYC-20270122/details/T?num-adults=2&price-key=T")


# ---- hotels --------------------------------------------------------------------------

def test_hotel_search_defaults():
    data = schemas.HotelSearchSchema().load({"location": "Paris"})
    assert data["location"] == {"text": "Paris"}
    assert data["check_in"] == (date.today() + timedelta(days=schemas.DAYS_AHEAD)).isoformat()
    assert data["check_out"] == (date.today() + timedelta(days=schemas.DAYS_AHEAD + 1)).isoformat()
    assert (data["adults"], data["rooms"], data["currency"], data["sort"], data["page"]) == (2, 1, "USD", "RECOMMENDED", 1)
    assert data["children_ages"] is None and data["stars"] is None and data["free_cancellation"] is None


def test_hotel_search_values_become_the_sites_tokens():
    data = schemas.HotelSearchSchema().load({
        "location": "3000016152", "check_in": SOON, "check_out": LATER, "stars": "4, 5", "amenities": "Pool,free_breakfast",
        "property_types": "hotel,resort", "theme": "luxury", "beds": "3", "deal_type": "express", "sort": "Price",
        "currency": "eur", "children_ages": "5, 9", "min_guest_rating": "8", "neighborhoods": "910051081,910003910",
        "brands": "2303", "near_attraction": "909481320", "free_cancellation": "true", "pay_later": "0",
        "min_price": "100", "max_price": "300", "hotel_name": " Hilton  Garden ", "page": "3"})
    assert data["location"] == {"city": "3000016152"}
    assert data["stars"] == ["4", "5"] and data["amenities"] == ["SPOOL", "FBRKFST"]
    assert data["property_types"] == ["1003", "1005"] and data["theme"] == "4" and data["beds"] == ["3+"]
    assert data["deal_type"] == "SOPQ" and data["sort"] == "PRICE" and data["currency"] == "EUR"
    assert data["children_ages"] == [5, 9] and data["min_guest_rating"] == 8
    assert data["neighborhoods"] == ["910051081", "910003910"] and data["near_attraction"] == ["909481320"]
    assert data["free_cancellation"] is True and data["pay_later"] is False
    assert data["hotel_name"] == "Hilton Garden" and data["page"] == 3


def test_hotel_search_by_point_and_by_window():
    data = schemas.HotelSearchSchema().load({"latitude": "40.7061", "longitude": "-74.0087"})
    assert data["latitude"] == 40.7061 and data["location"] is None
    data = schemas.HotelSearchSchema().load({"location": "3000016152", "bounding_box": "40.77,-73.96,40.75,-73.99"})
    assert data["bounding_box"] == "40.77,-73.96,40.75,-73.99"


@pytest.mark.parametrize("params, field, words", [
    ({}, "location", "Give a location"),
    ({"latitude": "40.7"}, "longitude", "go together"),
    ({"location": "Paris", "sort": "cheapest"}, "sort", "recommended, price, review_score, savings"),
    ({"location": "Paris", "stars": "7"}, "stars", "is not one of"),
    ({"location": "Paris", "amenities": "helipad"}, "amenities", "is not one of"),
    ({"location": "Paris", "theme": "party"}, "theme", "Must be one of"),
    ({"location": "Paris", "currency": "XXX"}, "currency", "Must be one of"),
    ({"location": "Paris", "min_guest_rating": "10"}, "min_guest_rating", "5, 6, 7, 8, 9"),
    ({"location": "Paris", "children_ages": "5,40"}, "children_ages", "0 to 17"),
    ({"location": "Paris", "neighborhoods": "soho"}, "neighborhoods", "ids"),
    ({"location": "Paris", "check_in": "2020-01-01"}, "check_in", "future"),
    ({"location": "Paris", "check_in": SOON, "check_out": SOON}, "check_out", "after check_in"),
    ({"location": "Paris", "check_in": SOON, "check_out": (date.today() + timedelta(days=80)).isoformat()},
     "check_out", "30 nights"),
    ({"location": "Paris", "min_price": "300", "max_price": "100"}, "max_price", "above min_price"),
    ({"location": "Paris", "max_price": "900"}, "max_price", "500"),
    ({"location": "Paris", "bounding_box": "40.77,-73.96,40.75,-73.99"}, "bounding_box", "city id"),
    ({"location": "3000016152", "bounding_box": "40.75,-73.96,40.77,-73.99"}, "bounding_box", "north above south"),
    ({"location": "Paris", "page": "0"}, "page", ""),
    ({"location": "Paris", "color": "blue"}, "color", "Unknown"),
])
def test_hotel_search_refuses(params, field, words):
    errors = _errors(schemas.HotelSearchSchema, params)
    assert field in errors and words in " ".join(errors[field])


def test_hotel_filters_takes_no_sort_or_page():
    assert "sort" in _errors(schemas.HotelFiltersSchema, {"location": "Paris", "sort": "price"})
    assert "page" in _errors(schemas.HotelFiltersSchema, {"location": "Paris", "page": "2"})


def test_hotel_one_param_for_id_or_link():
    link = "https://www.priceline.com/relax/at/326303/from/20270115/to/20270117/rooms/1"
    assert schemas.HotelSchema().load({"hotel": link}) == {"hotel": "326303"}
    assert "hotel" in _errors(schemas.HotelSchema, {})
    assert "hotel id" in " ".join(_errors(schemas.HotelSchema, {"hotel": "royalton"})["hotel"])
    assert schemas.HotelRoomsSchema().load({"hotel": "41226"})["check_out"] > schemas.HotelRoomsSchema().load(
        {"hotel": "41226"})["check_in"]


def test_hotel_reviews():
    data = schemas.HotelReviewsSchema().load({"hotel": "41226", "sort": "lowest_score", "rating": "1-2",
                                              "traveler_type": "couple", "time_of_year": "Jun-Aug", "topic": "Staff"})
    assert data == {"hotel": "41226", "sort": "LOWEST_SCORE", "rating": "1,2", "traveler_type": "COUPLE",
                    "time_of_year": "6,7,8", "topic": "staff", "page": 1}
    assert schemas.HotelReviewsSchema().load({"hotel": "41226"})["sort"] == "MOST_RECENT"
    assert schemas.HotelReviewsSchema().load({"hotel": "41226", "sort": ""})["sort"] == "MOST_RECENT"
    for params, field in (({"hotel": "41226", "sort": "oldest"}, "sort"), ({"hotel": "41226", "rating": "11"}, "rating"),
                          ({"hotel": "41226", "page": str(schemas.MAX_REVIEW_PAGE + 1)}, "page")):
        assert field in _errors(schemas.HotelReviewsSchema, params)


def test_similar_and_calendar():
    data = schemas.SimilarHotelsSchema().load({"hotel": "41226", "check_in": SOON})
    assert data["check_out"] == (date.fromisoformat(SOON) + timedelta(days=1)).isoformat() and data["limit"] == 25
    assert "limit" in _errors(schemas.SimilarHotelsSchema, {"hotel": "41226", "limit": "0"})
    data = schemas.HotelCalendarSchema().load({"location": "3000016152"})
    assert data == {"location": "3000016152", "start_date": (date.today() + timedelta(days=1)).isoformat(),
                    "days": 30, "currency": "USD"}
    assert "city id" in " ".join(_errors(schemas.HotelCalendarSchema, {"location": "Paris"})["location"])
    assert "days" in _errors(schemas.HotelCalendarSchema, {"location": "3000016152", "days": "400"})


# ---- places --------------------------------------------------------------------------

def test_place_schemas():
    assert schemas.SuggestSchema().load({"query": "  new   york "}) == {"query": "new york"}
    assert "query" in _errors(schemas.SuggestSchema, {"query": ""})
    assert schemas.NearbySchema().load({"latitude": "40.758", "longitude": "-73.9855"}) == {
        "latitude": 40.758, "longitude": -73.9855}
    assert "latitude" in _errors(schemas.NearbySchema, {"latitude": "95", "longitude": "0"})
    assert "longitude" in _errors(schemas.NearbySchema, {"latitude": "40"})
    assert schemas.AttractionsSchema().load({"location": "Paris"}) == {"location": {"text": "Paris"}, "limit": 10}
    assert "limit" in _errors(schemas.AttractionsSchema, {"location": "Paris", "limit": "500"})


# ---- flights -------------------------------------------------------------------------

def test_flights_one_way():
    data = schemas.FlightsOneWaySchema().load({"origin": "nyc", "destination": "lax"})
    assert (data["origin"], data["destination"], data["cabin_class"], data["sort"]) == ("NYC", "LAX", "ECO", "RECOMMENDED")
    assert (data["adults"], data["children"], data["infants"], data["page"]) == (1, 0, 0, 1)
    data = schemas.FlightsOneWaySchema().load({
        "origin": "NYC", "destination": "LAX", "date": SOON, "cabin_class": "Business", "sort": "fastest",
        "nonstop_only": "true", "airlines": "dl, ua", "departure_airports": "jfk", "departure_time": "evening,morning",
        "carry_on_included": "yes"})
    assert data["cabin_class"] == "BUS" and data["sort"] == "FASTEST" and data["nonstop_only"] is True
    assert data["airlines"] == ["DL", "UA"] and data["departure_airports"] == ["JFK"]
    assert data["departure_time"] == ["Evening", "Morning"] and data["carry_on_included"] is True


@pytest.mark.parametrize("params, field", [
    ({"origin": "NYC"}, "destination"),
    ({"origin": "New York", "destination": "LAX"}, "origin"),
    ({"origin": "NYC", "destination": "NYC"}, "destination"),
    ({"origin": "NYC", "destination": "LAX", "date": "2020-01-01"}, "date"),
    ({"origin": "NYC", "destination": "LAX", "sort": "cheapest"}, "sort"),
    ({"origin": "NYC", "destination": "LAX", "cabin_class": "coach"}, "cabin_class"),
    ({"origin": "NYC", "destination": "LAX", "airlines": "DELTA"}, "airlines"),
    ({"origin": "NYC", "destination": "LAX", "departure_time": "noon"}, "departure_time"),
    ({"origin": "NYC", "destination": "LAX", "adults": "6", "children": "4"}, "children"),
    ({"origin": "NYC", "destination": "LAX", "infants": "2"}, "infants"),
])
def test_flights_refuse(params, field):
    assert field in _errors(schemas.FlightsOneWaySchema, params)


def test_flights_round_trip_and_way_back():
    data = schemas.FlightsRoundTripSchema().load({"origin": "NYC", "destination": "LAX", "date": SOON})
    assert data["return_date"] == (date.fromisoformat(SOON) + timedelta(days=7)).isoformat()
    assert "return_date" in _errors(schemas.FlightsRoundTripSchema, {
        "origin": "NYC", "destination": "LAX", "date": LATER, "return_date": SOON})
    # without a token the way back is for the round trip's first departure
    assert schemas.ReturningFlightsSchema().load({"origin": "NYC", "destination": "LAX"})["departure_token"] is None
    token = f"302{SOON}T17:59AAAAJFKLAX0"
    data = schemas.ReturningFlightsSchema().load({"origin": "NYC", "destination": "LAX", "date": SOON,
                                                  "departure_token": token})
    assert data["departure_token"] == token
    # a token names its day: sent with another date the site finds nothing, so it is refused
    errors = _errors(schemas.ReturningFlightsSchema, {"origin": "NYC", "destination": "LAX", "date": LATER,
                                                      "departure_token": token})
    assert f"send date={SOON}" in " ".join(errors["departure_token"])
    two_legs = f"5109{SOON}T15:10DLDLLGARDU0-462{SOON}T19:07DLDLRDULAX0"
    assert schemas.ReturningFlightsSchema().load({"origin": "NYC", "destination": "LAX", "date": SOON,
                                                  "departure_token": two_legs})["departure_token"] == two_legs


def test_flight_details_and_calendar():
    data = schemas.FlightDetailsSchema().load({"flight": TOKEN})
    assert data == {"flight": TOKEN, "adults": 1, "children": 0, "infants": 0, "origin": None, "destination": None,
                    "date": None, "return_date": None, "cabin_class": None}
    assert "flight token" in " ".join(_errors(schemas.FlightDetailsSchema, {"flight": "abc"})["flight"])
    data = schemas.FlightCalendarSchema().load({"origin": "nyc", "destination": "lon"})
    assert data == {"origin": "NYC", "destination": "LON", "cabin_class": "ECO",
                    "date": (date.today() + timedelta(days=1)).isoformat()}
    # the price calendar holds no premium economy fares
    assert "cabin_class" in _errors(schemas.FlightCalendarSchema, {"origin": "NYC", "destination": "LAX",
                                                                   "cabin_class": "premium_economy"})
    assert schemas.FlightCalendarSchema().load({"origin": "NYC", "destination": "LAX",
                                                "cabin_class": "first"})["cabin_class"] == "FST"


def test_flight_details_by_its_search():
    data = schemas.FlightDetailsSchema().load({"origin": "nyc", "destination": "lax"})
    assert (data["flight"], data["origin"], data["destination"], data["return_date"]) == (None, "NYC", "LAX", None)
    assert data["date"] == (date.today() + timedelta(days=schemas.DAYS_AHEAD)).isoformat()
    assert data["cabin_class"] == "ECO"
    data = schemas.FlightDetailsSchema().load({"origin": "NYC", "destination": "LAX", "date": SOON,
                                               "return_date": LATER, "cabin_class": "business", "adults": "2"})
    assert (data["date"], data["return_date"], data["cabin_class"], data["adults"]) == (SOON, LATER, "BUS", 2)


@pytest.mark.parametrize("params, field, words", [
    ({}, "flight", "or origin and destination"),
    ({"origin": "NYC"}, "flight", "or origin and destination"),
    ({"flight": TOKEN, "origin": "NYC"}, "origin", "not both"),
    ({"flight": TOKEN, "date": SOON}, "date", "not both"),
    ({"origin": "NYC", "destination": "NYC"}, "destination", "differ"),
    ({"origin": "NYC", "destination": "LAX", "date": LATER, "return_date": SOON}, "return_date", "on or after"),
    ({"origin": "NYC", "destination": "LAX", "cabin_class": "coach"}, "cabin_class", "Must be one of"),
])
def test_flight_details_refuses(params, field, words):
    errors = _errors(schemas.FlightDetailsSchema, params)
    assert field in errors and words in " ".join(errors[field])


# ---- cars ----------------------------------------------------------------------------

def test_car_search_defaults():
    data = schemas.CarSearchSchema().load({"pickup_location": "lax"})
    assert data["pickup_location"] == {"code": "LAX"} and data["dropoff_location"] is None
    assert data["pickup_time"] == data["dropoff_time"] == "10:00"
    assert data["dropoff_date"] == (date.fromisoformat(data["pickup_date"]) + timedelta(days=3)).isoformat()
    assert (data["currency"], data["sort"], data["include_peer_to_peer"], data["page"]) == ("USD", "DEFAULT", True, 1)


def test_car_search_values():
    data = schemas.CarSearchSchema().load({
        "pickup_location": "Miami", "dropoff_location": "MCO", "pickup_date": SOON, "dropoff_date": LATER,
        "pickup_time": "9:30", "dropoff_time": "17:00", "sort": "price", "deal_type": "Express",
        "car_types": "Economy, Standard SUV", "companies": "al,av", "fuel_type": "electric", "payment": "pay_later",
        "free_cancellation": "true", "unlimited_mileage": "true", "min_seats": "5", "min_price": "50",
        "max_price": "300", "driver_age": "22", "include_peer_to_peer": "false", "currency": "eur"})
    assert data["pickup_location"] == {"text": "Miami"} and data["dropoff_location"] == {"code": "MCO"}
    assert data["pickup_time"] == "09:30" and data["sort"] == "TOTAL_PRICE" and data["deal_type"] == "express"
    assert data["car_types"] == ["Economy", "Standard SUV"] and data["companies"] == ["AL", "AV"]
    assert data["include_peer_to_peer"] is False and data["driver_age"] == 22 and data["currency"] == "EUR"


@pytest.mark.parametrize("params, field", [
    ({}, "pickup_location"),
    ({"pickup_location": "LAX", "sort": "cheapest"}, "sort"),
    ({"pickup_location": "LAX", "pickup_time": "25:00"}, "pickup_time"),
    ({"pickup_location": "LAX", "pickup_time": "10:15"}, "pickup_time"),
    ({"pickup_location": "LAX", "pickup_date": LATER, "dropoff_date": SOON}, "dropoff_date"),
    ({"pickup_location": "LAX", "fuel_type": "diesel"}, "fuel_type"),
    ({"pickup_location": "LAX", "payment": "cash"}, "payment"),
    ({"pickup_location": "LAX", "deal_type": "luxury"}, "deal_type"),
    ({"pickup_location": "LAX", "driver_age": "12"}, "driver_age"),
    ({"pickup_location": "LAX", "min_price": "300", "max_price": "100"}, "max_price"),
])
def test_car_search_refuses(params, field):
    assert field in _errors(schemas.CarSearchSchema, params)


def test_error_body_names_the_field():
    data, body = load_query(schemas.HotelSearchSchema, {"location": "Paris", "sort": "cheapest"})
    assert data is None and body["error"].startswith("Invalid parameters: sort")
    assert schemas.EmptySchema().load({}) == {}
    assert "x" in _errors(schemas.EmptySchema, {"x": "1"})


def test_every_field_is_described():
    for name in dir(schemas):
        schema = getattr(schemas, name)
        if isinstance(schema, type) and issubclass(schema, schemas.BaseSchema) and schema is not schemas.BaseSchema:
            for field_name, field in schema().fields.items():
                assert field.metadata.get("description"), f"{name}.{field_name} has no description"
