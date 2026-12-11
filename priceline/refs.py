"""Reference resolvers and the site's own value tables for /priceline/*.

ONE param per input: each resolver takes a bare id OR a priceline.com link
and returns what the upstream call needs. They raise ValueError with a
message for the API caller (schema_fields.RefField turns it into a 400).

The tables map a public param value to the token the site's calls take.
Every token was sent to the site and seen to change the answer
(2026-12-10); the lists are the ones the site's own filter panels carry.
"""
import re
from urllib.parse import parse_qs, unquote, urlparse

SITE = "https://www.priceline.com"

_HOSTS = ("priceline.com",)


def _site_link(value):
    """urlparse() of a priceline.com link (with or without the scheme), or
    None when `value` is not a link. Another site's link raises."""
    text = value.strip()
    if not re.match(r"^(https?://|www\.|priceline\.com)", text, re.I):
        return None
    parsed = urlparse(text if re.match(r"^https?://", text, re.I) else "https://" + text)
    host = (parsed.hostname or "").lower()
    if not any(host == h or host.endswith("." + h) for h in _HOSTS):
        raise ValueError("Must be a priceline.com link.")
    return parsed


# ---- hotels ---------------------------------------------------------------------------

_HOTEL_PATHS = (re.compile(r"/relax/at/(\d+)(?:/|$)"), re.compile(r"/hotel-deals/[^?#]*?/H(\d+)(?:/|$)"),
                re.compile(r"/hotel/(\d+)(?:/|$)"))
_CITY_PATHS = (re.compile(r"/relax/in/(\d+)(?:/|$)"), re.compile(r"/hotel-deals/[^?#]*?/P(\d+)(?:/|$)"))


def resolve_hotel(value):
    """A hotel id (41226) or a priceline.com hotel link -> the id as text.
    Links read: /relax/at/<id>/from/..., /hotel-deals/en-us/P<city>/H<id>/<name>."""
    text = (value or "").strip()
    if re.fullmatch(r"\d{1,15}", text):
        return text
    parsed = _site_link(text)
    if parsed is not None:
        for pattern in _HOTEL_PATHS:
            match = pattern.search(parsed.path)
            if match:
                return match.group(1)
        for key in ("hotelId", "hotelid", "hotel-id"):
            found = parse_qs(parsed.query).get(key)
            if found and found[0].isdigit():
                return found[0]
    raise ValueError("Must be a hotel id (e.g. 41226) or a priceline.com hotel link.")


def hotel_link(hotel_id, check_in=None, check_out=None, rooms=1):
    """The hotel's page; with a stay, the page priced for it."""
    if check_in and check_out:
        return f"{SITE}/relax/at/{hotel_id}/from/{compact_date(check_in)}/to/{compact_date(check_out)}/rooms/{rooms}"
    return f"{SITE}/relax/at/{hotel_id}"


def resolve_location(value):
    """Where to look for hotels -> {"city": id} for a city id (3000016152) or
    a priceline.com hotel search link, else {"text": the words} for a place
    name the endpoint looks up first."""
    text = (value or "").strip()
    if re.fullmatch(r"\d{4,15}", text):
        return {"city": text}
    parsed = _site_link(text)
    if parsed is not None:
        for pattern in _CITY_PATHS:
            match = pattern.search(parsed.path)
            if match:
                return {"city": match.group(1)}
        found = parse_qs(parsed.query).get("destination")
        if found and found[0].isdigit():
            return {"city": found[0]}
        raise ValueError("That priceline.com link names no hotel search (expected /relax/in/<city id>/...).")
    if len(text) < 2:
        raise ValueError("Must be a place name, a city id from locations/autocomplete, or a priceline.com hotel "
                         "search link.")
    return {"text": text}


def resolve_city(value):
    """A city id or a hotel search link -> the id (hotels/calendar)."""
    found = resolve_location(value)
    if "city" not in found:
        raise ValueError("Must be a city id from locations/autocomplete (e.g. 3000016152) or a priceline.com "
                         "hotel search link.")
    return found["city"]


def city_search_link(city_id, check_in, check_out, rooms=1):
    return f"{SITE}/relax/in/{city_id}/from/{compact_date(check_in)}/to/{compact_date(check_out)}/rooms/{rooms}"


def compact_date(iso):
    """'2027-01-15' -> '20270115' (how the hotel calls write a date)."""
    return iso.replace("-", "") if iso else iso


def dashed_date(compact):
    """'20270115' -> '2027-01-15'; anything else -> None."""
    text = str(compact or "")
    return f"{text[:4]}-{text[4:6]}-{text[6:8]}" if re.fullmatch(r"\d{8}", text) else None


HOTEL_SORTS = {"recommended": "RECOMMENDED", "price": "PRICE", "review_score": "REVIEW_SCORE", "savings": "SAVINGS"}

# The amenity filter's options (searchSummary.filters, AMENITY).
AMENITIES = {
    "free_breakfast": "FBRKFST", "free_parking": "FPRKING", "airport_shuttle": "AIRSHUTTL",
    "pets_allowed": "PETALLOW", "fitness_center": "FITSPA", "pool": "SPOOL", "restaurant": "RESTRNT",
    "accessible": "HANDFAC", "free_internet": "FINTRNT", "spa": "SPA", "casino": "CASINO",
    "waterfront": "BCHFRNT", "all_inclusive": "INCLUSIVE", "hot_tub": "HOTTUB", "non_smoking": "NSMKFAC",
    "adults_only": "ADULTONLY", "business_center": "BUSCNTR",
}
# "guesthouse" is on the panel of the captured search around a place, not on the city's
# (fixtures/hotel_search_near_place); it is the one token of this table read from a panel and not sent yet.
PROPERTY_TYPES = {
    "hotel": "1003", "inn": "1013", "aparthotel": "1014", "hostel": "1002", "apartment": "1001",
    "motel": "1004", "resort": "1005", "holiday_home": "1015", "guesthouse": "1022",
}
THEMES = {"family_friendly": "1", "luxury": "4", "comfort": "5", "business_friendly": "6", "spa_wellness": "7",
          "renovated": "9"}
DEAL_TYPES = {"standard": "RTL", "express": "SOPQ"}
BEDS = {"1": "1", "2": "2", "3": "3+"}
STARS = ("1", "2", "3", "4", "5")
MIN_GUEST_RATINGS = (5, 6, 7, 8, 9)

# Currencies the site prices hotels in (the page's supportedCurrencies list).
CURRENCIES = ("USD", "CAD", "AED", "AUD", "BRL", "CNY", "DKK", "EUR", "GBP", "HKD", "INR", "MXN", "MYR", "NZD",
              "PHP", "RUB", "SGD", "THB", "TWD")

REVIEW_SORTS = {"most_recent": "MOST_RECENT", "highest_score": "HIGHEST_SCORE", "lowest_score": "LOWEST_SCORE"}
REVIEW_RATINGS = {"9-10": "9,10", "7-8": "7,8", "5-6": "5,6", "3-4": "3,4", "1-2": "1,2"}
REVIEW_SEASONS = {"mar-may": "3,4,5", "jun-aug": "6,7,8", "sep-nov": "9,10,11", "dec-feb": "12,1,2"}
TRAVELER_TYPES = {
    "business": "BUSINESS", "family_young_children": "FAMILY_WITH_YOUNG_CHILDREN",
    "family_teens": "FAMILY_WITH_TEENS", "solo": "SOLO", "couple": "COUPLE", "senior": "SENIOR", "group": "GROUP",
}
# The THEME filter's options differ per hotel (41226 offers location, rooms, staff, amenities,
# cleanliness): every one seen so far. "amenities" and "cleanliness" were read from that hotel's
# panel (fixtures/hotel_reviews_41226) and not sent yet.
REVIEW_TOPICS = ("location", "rooms", "staff", "amenities", "cleanliness", "breakfast", "value")


# ---- flights --------------------------------------------------------------------------

def resolve_airport(value):
    """An airport or city code (JFK, NYC) in any letter case -> 'JFK'."""
    text = (value or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", text):
        raise ValueError("Must be a 3-letter airport or city code from airports/autocomplete (e.g. JFK, NYC).")
    return text


_PRICE_KEY = re.compile(r"[A-Za-z0-9_\-=+/]{24,600}")


def resolve_flight(value):
    """A flight token (the `token` of a search row) or a priceline.com flight
    details link -> the token."""
    text = (value or "").strip()
    parsed = _site_link(text)
    if parsed is not None:
        found = parse_qs(parsed.query).get("price-key")
        if found and _PRICE_KEY.fullmatch(found[0]):
            return found[0]
        match = re.search(r"/details/([^/?#]+)", parsed.path)
        if match and _PRICE_KEY.fullmatch(unquote(match.group(1))):
            return unquote(match.group(1))
        raise ValueError("That priceline.com link names no flight (expected .../details/<token>).")
    if _PRICE_KEY.fullmatch(text):
        return text
    raise ValueError("Must be a flight token from a flights search row, or a priceline.com flight details link.")


def flight_link(origin, destination, date, token, return_date=None, adults=1):
    """The fare's details page on the site."""
    slices = f"{origin}-{destination}-{compact_date(date)}"
    if return_date:
        slices += f"/{destination}-{origin}-{compact_date(return_date)}"
    return f"{SITE}/m/fly/search/{slices}/details/{token}?num-adults={adults}&price-key={token}"


CABIN_CLASSES = {"economy": "ECO", "premium_economy": "PEC", "business": "BUS", "first": "FST"}
CABIN_NAMES = {token: name for name, token in CABIN_CLASSES.items()}
# The flight price calendar holds no premium economy fares: 0 days on NYC-LAX, NYC-LON and NYC-MIA,
# where economy had 10-22 and business 27-31 (2026-12-11).
CALENDAR_CABIN_CLASSES = {name: token for name, token in CABIN_CLASSES.items() if name != "premium_economy"}
FLIGHT_SORTS = {"recommended": "RECOMMENDED", "lowest_price": "LOWEST_PRICE", "fastest": "FASTEST",
                "earliest": "EARLIEST", "latest": "LATEST"}
# The takeoff bands of the time filter: 12a-5a, 5a-12p, 12p-6p, 6p-12a.
TIME_BANDS = {"early_morning": "Early Morning", "morning": "Morning", "afternoon": "Afternoon", "evening": "Evening"}


# ---- cars -----------------------------------------------------------------------------

def resolve_car_location(value):
    """Where to pick a car up -> {"code": 'LAX'} for an airport code,
    {"code": id} for a city id from cars/locations, the pick-up of a
    priceline.com car search link, else {"text": the words} for a place name
    the endpoint looks up first."""
    text = (value or "").strip()
    if re.fullmatch(r"[A-Za-z]{3}", text):
        return {"code": text.upper()}
    if re.fullmatch(r"\d{6,20}", text):
        return {"code": text}
    parsed = _site_link(text)
    if parsed is not None:
        match = re.search(r"/drive/search/r/listings/([^/]+)/", parsed.path)
        if match:
            return resolve_car_location(unquote(match.group(1)))
        raise ValueError("That priceline.com link names no car search (expected /drive/search/r/listings/...).")
    if len(text) < 2:
        raise ValueError("Must be an airport code (LAX), a location id from cars/locations, or a place name.")
    return {"text": text}


def car_search_link(pickup, dropoff, pickup_at, dropoff_at):
    return f"{SITE}/drive/search/r/listings/{pickup}/{dropoff}/{pickup_at}/{dropoff_at}/list"


def car_datetime(date, time):
    """'2027-01-15', '10:00' -> '20270115-10:00' (how the car search writes it)."""
    return f"{compact_date(date)}-{time}"


CAR_SORTS = {"recommended": "DEFAULT", "price": "TOTAL_PRICE", "car_type": "VEHICLE"}
CAR_DEAL_TYPES = ("standard", "express", "peer_to_peer")
CAR_FUEL_TYPES = ("gasoline", "hybrid", "electric")
CAR_PAYMENTS = ("pay_now", "pay_later")
