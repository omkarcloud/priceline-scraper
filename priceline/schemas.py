"""Marshmallow request schemas for every /priceline/* route.

ONE param per input (never a sibling `url` / `id` pair):

    location     hotels: a place name ("Paris"), a city id from
                 locations/autocomplete (3000016152) OR a priceline.com
                 hotel search link
    hotel        a hotel id (41226) OR a priceline.com hotel link
    origin /     a 3-letter airport or city code (JFK, NYC), see
    destination  airports/autocomplete
    flight       the `token` of a flights search row OR a priceline.com
                 flight details link; flights/details also takes the
                 search itself (origin + destination) and opens its
                 first fare
    pickup_location / dropoff_location
                 cars: an airport code (LAX), a location id from
                 cars/locations, a place name OR a priceline.com car
                 search link

Dates default to a stay a month from today, so every search answers
without one. A choice param takes the public names of the refs.py tables;
a value the site would ignore is refused here with the list of valid ones.
"""
import re
from datetime import date, timedelta

from marshmallow import ValidationError, fields, post_load, validate, validates_schema

from schema_fields import (BaseSchema, ChoiceField, CommaListField, DateField, Flag, PageField, PositiveInt,
                           QueryField, RefField, StrippedString)
from scraper_utils.schema import max_length
from priceline import refs
from priceline.fetch import MAX_REVIEWS, MAX_STAY_NIGHTS, REVIEW_PAGE_SIZE

DAYS_AHEAD = 30                 # where a search without dates starts
MAX_HOTEL_PAGE = 100            # 50 rows a page: 5,000 hotels, more than any city has on sale
MAX_FLIGHT_PAGE = 50            # 100 rows a page
MAX_CAR_PAGE = 100              # 100 rows a page
MAX_REVIEW_PAGE = MAX_REVIEWS // REVIEW_PAGE_SIZE
BUDGET_TOP = 500                # the budget filter's top stop: "$500+" (no upper limit)
# a departure token names its first flight's day: "3022027-01-15T17:59AAAAJFKLAX0"
_TOKEN_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}")


class HotelRefField(RefField):
    resolver = staticmethod(refs.resolve_hotel)


class LocationRefField(RefField):
    resolver = staticmethod(refs.resolve_location)


class CityRefField(RefField):
    resolver = staticmethod(refs.resolve_city)


class AirportField(RefField):
    resolver = staticmethod(refs.resolve_airport)


class FlightRefField(RefField):
    resolver = staticmethod(refs.resolve_flight)


class CarLocationField(RefField):
    resolver = staticmethod(refs.resolve_car_location)


class DefaultedChoice(ChoiceField):
    """A choice whose empty value means its default, as a missing one does."""

    def _deserialize(self, value, attr, data, **kwargs):
        value = super()._deserialize(value, attr, data, **kwargs)
        return self.load_default if value is None and isinstance(self.load_default, str) else value


class IntListField(fields.Field):
    """'5, 9' -> [5, 9]: whole numbers between `low` and `high`, at most `max_items`."""

    def __init__(self, low, high, max_items, **kwargs):
        kwargs.setdefault("load_default", None)
        super().__init__(**kwargs)
        self.low, self.high, self.max_items = low, high, max_items

    def _deserialize(self, value, attr, data, **kwargs):
        parts = [part.strip() for part in str(value or "").split(",") if part.strip()]
        if not parts:
            return None
        out = []
        for part in parts:
            if not part.isdigit() or not self.low <= int(part) <= self.high:
                raise ValidationError(f"Must be whole numbers from {self.low} to {self.high}, separated by commas.")
            out.append(int(part))
        if len(out) > self.max_items:
            raise ValidationError(f"At most {self.max_items} values.")
        return out


class IdListField(fields.Field):
    """'910051081, 910003910' -> ['910051081', '910003910']: the site's numeric ids."""

    def __init__(self, max_items=10, **kwargs):
        kwargs.setdefault("load_default", None)
        super().__init__(**kwargs)
        self.max_items = max_items

    def _deserialize(self, value, attr, data, **kwargs):
        parts = [part.strip() for part in str(value or "").split(",") if part.strip()]
        if not parts:
            return None
        if any(not part.isdigit() or len(part) > 15 for part in parts):
            raise ValidationError("Must be ids (numbers) separated by commas, as hotels/filters lists them.")
        if len(parts) > self.max_items:
            raise ValidationError(f"At most {self.max_items} values.")
        return list(dict.fromkeys(parts))


class TimeField(StrippedString):
    """'10:00' / '9:30' -> 'HH:MM' on the half hour, as the car search takes it."""

    def _deserialize(self, value, attr, data, **kwargs):
        value = super()._deserialize(value, attr, data, **kwargs)
        if value is None:
            return self.load_default if isinstance(self.load_default, str) else None
        parts = value.split(":")
        if len(parts) != 2 or not all(part.isdigit() for part in parts) or int(parts[0]) > 23 \
                or parts[1] not in ("00", "30"):
            raise ValidationError("Must be a time on the hour or half hour as HH:MM (e.g. 10:00, 17:30).")
        return f"{int(parts[0]):02d}:{parts[1]}"


def _coordinate(low, high, description):
    return fields.Float(load_default=None, validate=validate.Range(min=low, max=high),
                        metadata={"description": description})


def _choice(table, description, default=None):
    """A choice over a refs.py table ({public name: the site's token}) or a
    list of names. `default` is a public name: a missing or empty param gets
    what that name stands for."""
    if default is None:
        return ChoiceField(table, metadata={"description": description})
    loaded = table[default] if isinstance(table, dict) else default
    return DefaultedChoice(table, load_default=loaded, metadata={"description": description})


def _list(table, description, max_items=10):
    names = list(table)
    return CommaListField(allowed=names, value_map=dict(table) if isinstance(table, dict) else None, upper=False,
                          max_items=max_items, load_default=None, metadata={"description": description})


def _currency():
    return DefaultedChoice({code: code for code in refs.CURRENCIES}, load_default="USD", metadata={
        "description": "currency of the prices (default USD): " + ", ".join(refs.CURRENCIES)})


def _shift(day, days):
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


class SuggestSchema(BaseSchema):
    query = QueryField(max_length=80, metadata={"description": "the first letters or the name of a place"})


class NearbySchema(BaseSchema):
    latitude = fields.Float(required=True, validate=validate.Range(min=-90, max=90),
                            metadata={"description": "latitude of the point, e.g. 40.758"})
    longitude = fields.Float(required=True, validate=validate.Range(min=-180, max=180),
                             metadata={"description": "longitude of the point, e.g. -73.9855"})


class AttractionsSchema(BaseSchema):
    location = RefField(required=True, resolver=refs.resolve_location, metadata={
        "description": "a city id from locations/autocomplete (3000016152), a city name (Paris) or a "
                       "priceline.com hotel search link"})
    limit = PositiveInt(max_value=30, load_default=10, metadata={"description": "how many places (default 10, max 30)"})


# ---- hotels --------------------------------------------------------------------------

class _Stay(BaseSchema):
    """The dates and guests a hotel price is for."""
    check_in = DateField(bound="future", default_days_ahead=DAYS_AHEAD, metadata={
        "description": f"first night as YYYY-MM-DD (default: {DAYS_AHEAD} days from today)"})
    check_out = DateField(bound="future", metadata={
        "description": f"day of departure as YYYY-MM-DD (default: the day after check_in; a stay is "
                       f"{MAX_STAY_NIGHTS} nights at most)"})
    adults = PositiveInt(max_value=8, load_default=2, metadata={"description": "adults per search (default 2, max 8)"})
    children_ages = IntListField(0, 17, 6, metadata={
        "description": "the age of each child, separated by commas (e.g. 5,9); none by default"})
    rooms = PositiveInt(max_value=9, load_default=1, metadata={"description": "rooms (default 1, max 9)"})
    currency = _currency()

    @post_load
    def _fill_stay(self, data, **kwargs):
        if not data.get("check_out"):
            data["check_out"] = _shift(data["check_in"], 1)
        nights = (date.fromisoformat(data["check_out"]) - date.fromisoformat(data["check_in"])).days
        if nights < 1:
            raise ValidationError({"check_out": ["Must be after check_in."]})
        if nights > MAX_STAY_NIGHTS:
            raise ValidationError({"check_out": [f"A stay is {MAX_STAY_NIGHTS} nights at most."]})
        return data


class _HotelSearchInputs(_Stay):
    """What hotels/search and hotels/filters share: the place and the filters."""
    location = LocationRefField(required=False, load_default=None, metadata={
        "description": "where to look: a place name (Paris, Times Square, JFK), a city id from "
                       "locations/autocomplete (3000016152) or a priceline.com hotel search link"})
    latitude = _coordinate(-90, 90, "search around a point instead of `location`: its latitude (with longitude)")
    longitude = _coordinate(-180, 180, "longitude of that point")
    bounding_box = StrippedString(load_default=None, validate=max_length(80), metadata={
        "description": "only hotels inside a map window of the `location` city: north,east,south,west in "
                       "degrees (e.g. 40.77,-73.96,40.75,-73.99)"})
    min_price = fields.Integer(strict=False, load_default=None, validate=validate.Range(min=0, max=BUDGET_TOP),
                               metadata={"description": "lowest price per night, in the request currency (0-500)"})
    max_price = fields.Integer(strict=False, load_default=None, validate=validate.Range(min=1, max=BUDGET_TOP),
                               metadata={"description": "highest price per night (1-500; 500 means no upper limit, "
                                                        "as on the site's own budget filter)"})
    stars = _list(refs.STARS, "star levels to keep, separated by commas: 1, 2, 3, 4, 5", max_items=5)
    min_guest_rating = fields.Integer(strict=False, load_default=None, validate=validate.OneOf(
        refs.MIN_GUEST_RATINGS, error="Must be one of: 5, 6, 7, 8, 9."), metadata={
        "description": "lowest guest rating out of 10: 5, 6, 7, 8 or 9"})
    amenities = _list(refs.AMENITIES, "amenities every hotel must have, separated by commas: "
                      + ", ".join(refs.AMENITIES), max_items=len(refs.AMENITIES))
    property_types = _list(refs.PROPERTY_TYPES, "property types to keep, separated by commas: "
                           + ", ".join(refs.PROPERTY_TYPES), max_items=len(refs.PROPERTY_TYPES))
    theme = _choice(refs.THEMES, "one property theme: " + ", ".join(refs.THEMES))
    beds = _list(refs.BEDS, "number of beds in the room, separated by commas: 1, 2, 3 (3 = three or more)",
                 max_items=3)
    neighborhoods = IdListField(metadata={
        "description": "neighborhood ids of the city, separated by commas (hotels/filters lists them)"})
    brands = IdListField(metadata={"description": "brand ids, separated by commas (hotels/filters lists them)"})
    near_attraction = IdListField(max_items=1, metadata={
        "description": "id of one attraction of the city (hotels/filters or locations/attractions list them): "
                       "the hotels around it, each with its distance"})
    hotel_name = StrippedString(load_default=None, validate=max_length(80), metadata={
        "description": "only hotels whose name has these words"})
    deal_type = _choice(refs.DEAL_TYPES, "standard = named hotels only; express = Express Deals only (the hotel "
                                         "is named after booking); both by default")
    free_cancellation = Flag(metadata={"description": "true = only hotels with a fully refundable rate"})
    pay_later = Flag(metadata={"description": "true = only hotels with a pay-at-the-hotel rate"})

    @validates_schema
    def _check_place(self, data, **kwargs):
        has_point = data.get("latitude") is not None or data.get("longitude") is not None
        if has_point and (data.get("latitude") is None or data.get("longitude") is None):
            raise ValidationError({"longitude": ["latitude and longitude go together."]})
        if not data.get("location") and not has_point:
            raise ValidationError({"location": ["Give a location, or latitude and longitude."]})
        if data.get("min_price") is not None and data.get("max_price") is not None \
                and data["min_price"] >= data["max_price"]:
            raise ValidationError({"max_price": ["Must be above min_price."]})
        box = data.get("bounding_box")
        if box:
            try:
                north, east, south, west = (float(part) for part in box.split(","))
                valid = -90 <= south < north <= 90 and -180 <= west <= 180 and -180 <= east <= 180
            except ValueError:
                valid = False
            if not valid:
                raise ValidationError({"bounding_box": ["Must be north,east,south,west in degrees, north above south."]})
            if "city" not in (data.get("location") or {}):
                raise ValidationError({"bounding_box": ["Needs `location` as a city id or a hotel search link."]})


class HotelSearchSchema(_HotelSearchInputs):
    sort = _choice(refs.HOTEL_SORTS, "recommended (default), price (lowest first), review_score, savings",
                   default="recommended")
    page = PageField(max_page=MAX_HOTEL_PAGE, metadata={"description": "page number, 50 hotels a page"})


class HotelFiltersSchema(_HotelSearchInputs):
    pass


class HotelSchema(BaseSchema):
    hotel = HotelRefField(required=True, metadata={
        "description": "a hotel id (41226) or a priceline.com hotel link"})


class HotelRoomsSchema(_Stay):
    hotel = HotelRefField(required=True, metadata={
        "description": "a hotel id (41226) or a priceline.com hotel link"})


class HotelReviewsSchema(BaseSchema):
    hotel = HotelRefField(required=True, metadata={
        "description": "a hotel id (41226) or a priceline.com hotel link"})
    sort = _choice(refs.REVIEW_SORTS, "most_recent (default), highest_score, lowest_score", default="most_recent")
    rating = _choice(refs.REVIEW_RATINGS, "only reviews with a score in this band: 9-10, 7-8, 5-6, 3-4, 1-2")
    traveler_type = _choice(refs.TRAVELER_TYPES, "only reviews by this kind of traveler: "
                            + ", ".join(refs.TRAVELER_TYPES))
    time_of_year = _choice(refs.REVIEW_SEASONS, "only stays in these months: mar-may, jun-aug, sep-nov, dec-feb")
    topic = _choice(list(refs.REVIEW_TOPICS), "only reviews about: " + ", ".join(refs.REVIEW_TOPICS))
    page = PageField(max_page=MAX_REVIEW_PAGE, metadata={
        "description": f"page number, {REVIEW_PAGE_SIZE} reviews a page (the site serves a hotel's "
                       f"{MAX_REVIEWS:,} newest)"})


class SimilarHotelsSchema(BaseSchema):
    hotel = HotelRefField(required=True, metadata={
        "description": "a hotel id (41226) or a priceline.com hotel link"})
    check_in = DateField(bound="future", default_days_ahead=DAYS_AHEAD, metadata={
        "description": f"first night as YYYY-MM-DD (default: {DAYS_AHEAD} days from today)"})
    check_out = DateField(bound="future", metadata={
        "description": "day of departure as YYYY-MM-DD (default: the day after check_in)"})
    rooms = PositiveInt(max_value=9, load_default=1, metadata={"description": "rooms (default 1, max 9)"})
    currency = _currency()
    limit = PositiveInt(max_value=50, load_default=25, metadata={
        "description": "how many hotels at most (default 25, max 50; the site has about 20 per hotel)"})

    @post_load
    def _fill_stay(self, data, **kwargs):
        if not data.get("check_out"):
            data["check_out"] = _shift(data["check_in"], 1)
        nights = (date.fromisoformat(data["check_out"]) - date.fromisoformat(data["check_in"])).days
        if not 1 <= nights <= MAX_STAY_NIGHTS:
            raise ValidationError({"check_out": [f"Must be 1 to {MAX_STAY_NIGHTS} nights after check_in."]})
        return data


class HotelCalendarSchema(BaseSchema):
    location = CityRefField(required=True, metadata={
        "description": "a city id from locations/autocomplete (3000016152) or a priceline.com hotel search link"})
    start_date = DateField(bound="future", default_days_ahead=1, metadata={
        "description": "first date as YYYY-MM-DD (default: tomorrow)"})
    days = PositiveInt(max_value=90, load_default=30, metadata={
        "description": "how many days from start_date (default 30, max 90; the site prices about 88 days ahead)"})
    currency = _currency()


# ---- flights -------------------------------------------------------------------------

class _FlightSearch(BaseSchema):
    origin = AirportField(required=True, metadata={
        "description": "where from: a 3-letter airport or city code (JFK, NYC), see airports/autocomplete"})
    destination = AirportField(required=True, metadata={
        "description": "where to: a 3-letter airport or city code (LAX, LON)"})
    date = DateField(bound="future", default_days_ahead=DAYS_AHEAD, metadata={
        "description": f"day of departure as YYYY-MM-DD (default: {DAYS_AHEAD} days from today)"})
    adults = PositiveInt(max_value=8, load_default=1, metadata={"description": "adults (default 1, max 8)"})
    children = fields.Integer(strict=False, load_default=0, validate=validate.Range(min=0, max=7),
                              metadata={"description": "children of 2 to 11 (default 0)"})
    infants = fields.Integer(strict=False, load_default=0, validate=validate.Range(min=0, max=4),
                             metadata={"description": "infants under 2 on a lap (default 0)"})
    cabin_class = _choice(refs.CABIN_CLASSES, "economy (default), premium_economy, business, first",
                          default="economy")
    sort = _choice(refs.FLIGHT_SORTS, "recommended (default), lowest_price, fastest, earliest, latest",
                   default="recommended")
    nonstop_only = Flag(metadata={"description": "true = only nonstop flights"})
    airlines = CommaListField(max_items=10, load_default=None, metadata={
        "description": "only these airlines: 2-letter codes separated by commas (AA,DL); the answer's "
                       "filter_options lists the ones flying the route"})
    departure_airports = CommaListField(max_items=6, load_default=None, metadata={
        "description": "for a city code as origin: only these of its airports (JFK,EWR)"})
    departure_time = _list(refs.TIME_BANDS, "takeoff time bands, separated by commas: early_morning (12a-5a), "
                           "morning (5a-12p), afternoon (12p-6p), evening (6p-12a)", max_items=4)
    carry_on_included = Flag(metadata={"description": "true = only fares that include a carry-on bag"})
    page = PageField(max_page=MAX_FLIGHT_PAGE, metadata={"description": "page number, 100 flights a page"})

    @validates_schema
    def _check_route(self, data, **kwargs):
        if data.get("origin") and data.get("origin") == data.get("destination"):
            raise ValidationError({"destination": ["Must differ from origin."]})
        for name in ("airlines", "departure_airports"):
            size = 2 if name == "airlines" else 3
            if any(len(code) != size or not code.isalnum() for code in data.get(name) or []):
                raise ValidationError({name: [f"Must be {size}-letter codes separated by commas."]})
        if (data.get("adults") or 1) + (data.get("children") or 0) > 8:
            raise ValidationError({"children": ["Adults and children together are 8 at most."]})
        if (data.get("infants") or 0) > (data.get("adults") or 1):
            raise ValidationError({"infants": ["One lap infant per adult at most."]})


class FlightsOneWaySchema(_FlightSearch):
    pass


class FlightsRoundTripSchema(_FlightSearch):
    return_date = DateField(bound="future", metadata={
        "description": "day of the flight back as YYYY-MM-DD (default: 7 days after date)"})

    @post_load
    def _fill_return(self, data, **kwargs):
        if not data.get("return_date"):
            data["return_date"] = _shift(data["date"], 7)
        if data["return_date"] < data["date"]:
            raise ValidationError({"return_date": ["Must be on or after date."]})
        return data


class ReturningFlightsSchema(FlightsRoundTripSchema):
    departure_token = StrippedString(load_default=None, validate=max_length(120), metadata={
        "description": "the `departure_token` of the chosen row of flights/search-round-trip (same origin, "
                       "destination and dates); without it, the way back for the first departure that search "
                       "lists"})

    @validates_schema
    def _check_token_date(self, data, **kwargs):
        # A token names one flight on one day: sent with another date the site answers no flights at all.
        token, day = data.get("departure_token"), data.get("date")
        found = _TOKEN_DATE.search(token or "")
        if found and day and found.group(1) != day:
            raise ValidationError({"departure_token": [
                f"This departure leaves on {found.group(1)}: send date={found.group(1)} (and the return_date of "
                "that search) with it."]})


class FlightDetailsSchema(BaseSchema):
    """One fare: by its token (from a search row), or by the search itself
    (origin + destination), which opens the first fare that search lists. A
    token lives about a day; the search never goes stale."""
    flight = FlightRefField(required=False, load_default=None, metadata={
        "description": "the `token` of a flights search row (or of one of its fare brands), or a priceline.com "
                       "flight details link; leave it out to give origin and destination instead"})
    origin = AirportField(required=False, load_default=None, metadata={
        "description": "without a token: where from, a 3-letter airport or city code (JFK, NYC); the first fare "
                       "of that search is opened"})
    destination = AirportField(required=False, load_default=None, metadata={
        "description": "without a token: where to, a 3-letter airport or city code (LAX, LON)"})
    date = DateField(bound="future", metadata={
        "description": f"without a token: day of departure as YYYY-MM-DD (default: {DAYS_AHEAD} days from today)"})
    return_date = DateField(bound="future", metadata={
        "description": "without a token: day of the flight back as YYYY-MM-DD, for a round trip (default: one "
                       "way)"})
    cabin_class = _choice(refs.CABIN_CLASSES, "without a token: economy (default), premium_economy, business, "
                                              "first")
    adults = PositiveInt(max_value=8, load_default=1, metadata={"description": "adults, as in the search (default 1)"})
    children = fields.Integer(strict=False, load_default=0, validate=validate.Range(min=0, max=7),
                              metadata={"description": "children, as in the search (default 0)"})
    infants = fields.Integer(strict=False, load_default=0, validate=validate.Range(min=0, max=4),
                             metadata={"description": "lap infants, as in the search (default 0)"})

    _SEARCH = ("origin", "destination", "date", "return_date", "cabin_class")

    @validates_schema
    def _check_flight_or_search(self, data, **kwargs):
        given = [name for name in self._SEARCH if data.get(name) is not None]
        if data.get("flight"):
            if given:
                raise ValidationError({given[0]: [
                    "Give a flight token, or origin and destination: not both (a token already names its flights)."]})
            return
        if not data.get("origin") or not data.get("destination"):
            raise ValidationError({"flight": ["Give a flight token, or origin and destination."]})
        if data["origin"] == data["destination"]:
            raise ValidationError({"destination": ["Must differ from origin."]})
        if (data.get("adults") or 1) + (data.get("children") or 0) > 8:
            raise ValidationError({"children": ["Adults and children together are 8 at most."]})
        if (data.get("infants") or 0) > (data.get("adults") or 1):
            raise ValidationError({"infants": ["One lap infant per adult at most."]})

    @post_load
    def _fill_search(self, data, **kwargs):
        if data.get("flight"):
            return data
        data["date"] = data.get("date") or _shift(date.today().isoformat(), DAYS_AHEAD)
        data["cabin_class"] = data.get("cabin_class") or refs.CABIN_CLASSES["economy"]
        if data.get("return_date") and data["return_date"] < data["date"]:
            raise ValidationError({"return_date": ["Must be on or after date."]})
        return data


class FlightCalendarSchema(BaseSchema):
    origin = AirportField(required=True, metadata={
        "description": "where from: a 3-letter CITY code (NYC, LON), see airports/autocomplete"})
    destination = AirportField(required=True, metadata={"description": "where to: a 3-letter city code (LAX, PAR)"})
    date = DateField(bound="future", default_days_ahead=1, metadata={
        "description": "first day of departure as YYYY-MM-DD (default: tomorrow); the answer covers 31 days"})
    cabin_class = _choice(refs.CALENDAR_CABIN_CLASSES, "economy (default), business, first (the calendar holds "
                                                        "no premium economy fares)", default="economy")


# ---- cars ----------------------------------------------------------------------------

class CarSearchSchema(BaseSchema):
    pickup_location = CarLocationField(required=True, metadata={
        "description": "where to pick the car up: an airport code (LAX), a location id from cars/locations, a "
                       "place name (Miami) or a priceline.com car search link"})
    dropoff_location = CarLocationField(required=False, load_default=None, metadata={
        "description": "where to return it, for a one-way rental (default: the pick-up place)"})
    pickup_date = DateField(bound="future", default_days_ahead=DAYS_AHEAD, metadata={
        "description": f"day of pick-up as YYYY-MM-DD (default: {DAYS_AHEAD} days from today)"})
    pickup_time = TimeField(load_default="10:00", metadata={"description": "time of pick-up as HH:MM (default 10:00)"})
    dropoff_date = DateField(bound="future", metadata={
        "description": "day of return as YYYY-MM-DD (default: 3 days after pickup_date)"})
    dropoff_time = TimeField(load_default="10:00", metadata={"description": "time of return as HH:MM (default 10:00)"})
    driver_age = fields.Integer(strict=False, load_default=None, validate=validate.Range(min=18, max=99),
                                metadata={"description": "the driver's age when under 25 or over 70 (18-99): "
                                                         "the site then lists only the cars that driver may rent"})
    currency = _currency()
    sort = _choice(refs.CAR_SORTS, "recommended (default), price (lowest first), car_type", default="recommended")
    include_peer_to_peer = Flag(load_default=True, metadata={
        "description": "false = leave out car sharing (Turo) cars (default true)"})
    deal_type = _choice(list(refs.CAR_DEAL_TYPES), "standard, express (the company is named after booking) or "
                                                    "peer_to_peer; all by default")
    car_types = CommaListField(upper=False, max_items=12, load_default=None, metadata={
        "description": "car types to keep, separated by commas, as the rows name them (economy, compact, "
                       "standard suv, minivan, ...)"})
    companies = CommaListField(max_items=20, load_default=None, metadata={
        "description": "rental company codes to keep, separated by commas (AL,AV,ZE), see cars/companies"})
    fuel_type = _choice(list(refs.CAR_FUEL_TYPES), "gasoline, hybrid or electric")
    payment = _choice(list(refs.CAR_PAYMENTS), "pay_now or pay_later")
    free_cancellation = Flag(metadata={"description": "true = only cars with a free-cancellation rate"})
    unlimited_mileage = Flag(metadata={"description": "true = only cars with unlimited mileage"})
    min_seats = PositiveInt(max_value=15, metadata={"description": "fewest seats"})
    min_price = fields.Float(load_default=None, validate=validate.Range(min=0),
                             metadata={"description": "lowest total price of the rental"})
    max_price = fields.Float(load_default=None, validate=validate.Range(min=0),
                             metadata={"description": "highest total price of the rental"})
    page = PageField(max_page=MAX_CAR_PAGE, metadata={"description": "page number, 100 cars a page"})

    @post_load
    def _fill_rental(self, data, **kwargs):
        if not data.get("dropoff_date"):
            data["dropoff_date"] = _shift(data["pickup_date"], 3)
        start = (data["pickup_date"], data["pickup_time"])
        end = (data["dropoff_date"], data["dropoff_time"])
        if end <= start:
            raise ValidationError({"dropoff_date": ["The return must be after the pick-up."]})
        if data.get("min_price") is not None and data.get("max_price") is not None \
                and data["min_price"] > data["max_price"]:
            raise ValidationError({"max_price": ["Must not be below min_price."]})
        return data


class EmptySchema(BaseSchema):
    pass
