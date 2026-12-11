"""Priceline transport: plain curl_cffi on the calls www.priceline.com's own
pages make. No browser, no login, no token and NO cookies. Egress: one
session per thread on the exit config.PRICELINE_EXIT names
(egress.exit_session); a retryable failure drops the session, so the retry
rides a fresh exit.

The site (behind Cloudflare and HUMAN's bot manager) serves three kinds of
call, all open to a plain request (measured 2026-12-10):

  * GRAPH   POST /pws/v0/pcln-graph/?gqlOp=<operation>   one GraphQL gateway
      getStandaloneHotelListings   hotel search: rows, total, filter options
      getInventoryQlContent        one hotel's content
      RtlHotelStandaloneDetails    one hotel's rooms and rates for a stay
      getReviewsByHotelIds         a hotel's reviews, by page number
      getSimilarRetailHotels       hotels like one hotel
      getHotelsPriceGuidance       a city's prices per date
      airSearchResp                flight search (one-way, round trip, the
                                   return leg of a chosen departure)
      airPriceResponse             one fare's details
      airPriceGuideRetailOW        the cheapest fare per departure date
      rcSearch                     every rental car of a search
  * PLACES  GET /svcs/ac/index/...  and  /pws/v0/index/...   the search
      boxes' suggestion lists (hotel places, airports, car pick-up places),
      the city at a point, a city's top places
  * GET /pws/v0/drive/partners      the rental companies

What the transport depends on:
  * a call that returns the `_pxhd` cookie an earlier answer set is refused
    on some exits (HTTP 403 with HUMAN's block JSON: a US residential exit
    1 of 4, without cookies 10 of 10), so every call goes out with an empty
    cookie jar;
  * introspection is off and variables are validated strictly: a wrong enum
    value or type is HTTP 400 with `VALIDATION_INVALID_TYPE_VARIABLE`;
  * the site's failures arrive as HTTP 200: an `errors` list (hotels, cars)
    or an `error` object inside the data (flights). Each fetch function
    below reads its own and raises the matching error class;
  * the flight calls want a new uuid `requestId` (and `clientSessionId`)
    per request.

Each kind of call sends the headers the page that makes it sends (the
Apollo client name and version of that page's app). The tracing headers a
page adds per request (newrelic, traceparent) are left out: no call needs
them.

Failure taxonomy (scraper_errors, mapped to HTTP by route_glue):
  PricelineUpstreamError  transport failure / 5xx / unparseable    — retryable
  PricelineBlocked        403 / 429 / a challenge or block page    — retryable
  PricelineBadRequest     the site refused a value                 — never retried
  PricelineNotFound       unknown hotel / place / airport / fare   — never retried
"""
import os
import sys
import threading
import uuid
from urllib.parse import quote

# Allow direct execution (python priceline/fetch.py): flat imports resolve
# like under the server. Idempotent when imported normally.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import egress
import fastjson
from scraper_errors import BadRequest, Blocked, NotFound, UpstreamError
from scraper_utils import pages, retry, sessions
from scraper_utils.values import g
from priceline import queries
from priceline.refs import SITE

IMPERSONATE = "chrome"
# Answers take 1-9 s through an exit (the car list is 5-20 MB).
API_TIMEOUT = 40
CAR_TIMEOUT = 75

GRAPH_PATH = "/pws/v0/pcln-graph/"

HOTEL_PAGE_SIZE = 50        # rows per hotel search call: 30 is the page's own, 200 the most that comes back whole
REVIEW_PAGE_SIZE = 50       # reviews per call: over 100 the site returns nothing
MAX_REVIEWS = 2000          # the site serves a hotel's 2,000 newest reviews and no more
FLIGHT_PAGE_SIZE = 100      # flights per call (a window of the list; 400 in one call was served whole)
SUGGESTIONS = 10            # places of each kind a suggestion call returns at most
MAX_STAY_NIGHTS = 30        # "Length of stay greater than 30 is not supported"

_BASE = {"origin": SITE, "sec-fetch-dest": "empty", "sec-fetch-mode": "cors", "sec-fetch-site": "same-origin"}
# One dict per kind of call: what the page that makes it sends.
HOTEL_LIST_HEADERS = {
    **_BASE, "accept": "application/graphql-response+json,application/json;q=0.9",
    "apollographql-client-name": "relax-ui-browser", "apollographql-client-version": "main-0.0.194",
    "content-type": "application/json", "referer": SITE + "/relax-ui/listings",
}
HOTEL_HEADERS = {
    **_BASE, "accept": "*/*", "apollographql-client-name": "relax",
    "apollographql-client-version": "master-1.1.1446-v3", "authtoken": "", "content-type": "application/json",
    "referer": SITE + "/relax/at/",
}
FLIGHT_HEADERS = {
    **_BASE, "accept": "application/json, text/plain, */*", "apollographql-client-name": "m-fly-search",
    "apollographql-client-version": "main-0.0.420", "content-type": "application/json",
    "referer": SITE + "/m/fly/search/",
}
FLIGHT_SEARCH_HEADERS = {**FLIGHT_HEADERS,
                         "x-pcln-search-source": "appname:mflysearch-pagename:listing-searchtype:ugs"}
FLIGHT_DETAILS_HEADERS = {**FLIGHT_HEADERS, "workflow-id": "undefined",
                          "x-pcln-search-source": "appname:mflysearch-pagename:details-searchtype:ugs"}
CAR_HEADERS = {
    **_BASE, "accept": "application/json, text/plain, */*", "apollographql-client-name": "drive-search-responsive",
    "apollographql-client-version": "main-0.0.745", "content-type": "application/json",
    "referer": SITE + "/drive/search/r/listings/", "x-pcln-search-source": "appname:drive-pagename:listing-searchtype:ugs",
}
GET_HEADERS = {"accept": "application/json, text/plain, */*", "referer": SITE + "/",
               "sec-fetch-dest": "empty", "sec-fetch-mode": "cors", "sec-fetch-site": "same-origin"}


class PricelineUpstreamError(UpstreamError):
    """Transport failure, 5xx, or an answer that is not the expected JSON — retryable."""


class PricelineBlocked(PricelineUpstreamError, Blocked):
    """403 / 429, HUMAN's block JSON or a Cloudflare challenge page — retried on a fresh exit."""


class PricelineBadRequest(BadRequest):
    """The site refused a value (dates, a filter) — never retried."""


class PricelineNotFound(NotFound):
    """No such hotel / place / airport / fare — never retried."""


# ---- sessions ------------------------------------------------------------------------

# One curl session per worker thread (a curl handle must not be shared
# across threads). Nothing else lives here: the site needs no token.
_local = threading.local()


def _session():
    sess = getattr(_local, "session", None)
    if sess is None:
        sess = _local.session = egress.exit_session(config.PRICELINE_EXIT, impersonate=IMPERSONATE)
    # No cookie goes back to the site: see the module docstring.
    sess.cookies.clear()
    return sess


def _drop_session():
    """Close the thread's session so the retry rides a fresh exit."""
    sessions.drop(_local)


def _on_failure(error):
    _drop_session()
    print(f"priceline: attempt failed: {error}")


def _retrying(fn):
    """fn() under the shared retry policy: PricelineUpstreamError only
    (Blocked included), each retry on a fresh session; BadRequest and
    NotFound surface at once."""
    return retry.run(fn, config, PricelineUpstreamError, _on_failure)


def _send(method, url, label, headers, body=None, timeout=API_TIMEOUT):
    """One request -> the decoded JSON body. A transport failure is
    retryable; a 403 / 429, the bot manager's block JSON and a challenge
    page are Blocked; a GraphQL validation error (HTTP 400) is BadRequest."""
    try:
        resp = _session().request(method, url, headers=headers, data=body, timeout=timeout)
    except Exception as e:
        raise PricelineUpstreamError(f"{label}: request failed: {type(e).__name__}: {e}")
    status = resp.status_code
    text = resp.text if status >= 400 else ""
    if status in (403, 429) or pages.is_challenged(status, resp.headers, text):
        raise PricelineBlocked(f"HTTP {status} for {label}")
    if status >= 500:
        raise PricelineUpstreamError(f"HTTP {status} for {label}")
    try:
        data = fastjson.loads(resp.content)
    except ValueError:
        raise PricelineUpstreamError(f"{label}: HTTP {status}, not JSON: {resp.text[:120]!r}")
    if status == 400:
        raise PricelineBadRequest(f"{label}: {_first_message(data)[:200] or 'the site refused the request'}")
    if status != 200:
        raise PricelineUpstreamError(f"HTTP {status} for {label}")
    if isinstance(data, dict) and data.get("appId") and data.get("blockScript"):
        raise PricelineBlocked(f"block page for {label}")
    return data


def _first_message(data):
    return str(g(data, "errors", 0, "message", default="") or g(data, "error", default="") or "")


def get_json(path, label):
    """GET a JSON path of the site -> the decoded body."""
    return _retrying(lambda: _send("GET", SITE + path, label, GET_HEADERS))


def graphql(operation, query, variables, headers, label, read=None, timeout=API_TIMEOUT):
    """POST one operation -> read(the whole decoded answer), or the answer
    itself ({"data": .., "errors": ..}) without `read`. `read` runs inside
    the retry loop, so a retryable error it raises is tried again on a
    fresh exit. `variables` may be a function, called per attempt (a new
    request id on every try)."""
    url = f"{SITE}{GRAPH_PATH}?gqlOp={operation}"

    def once():
        sent = variables() if callable(variables) else variables
        body = fastjson.dumps({"operationName": operation, "variables": sent, "query": query})
        answer = _send("POST", url, label, headers, body, timeout)
        if not isinstance(answer, dict) or (answer.get("data") is None and not answer.get("errors")):
            raise PricelineUpstreamError(f"{label}: the answer carries no data")
        return read(answer) if read else answer
    return _retrying(once)


def _errors(answer):
    """The answer's `errors` as [(message, extensions)]."""
    out = []
    for error in answer.get("errors") or []:
        if isinstance(error, dict):
            extensions = error.get("extensions") if isinstance(error.get("extensions"), dict) else {}
            out.append((str(error.get("message") or ""), extensions))
    return out


def _visitor_id():
    """The visitor id the pages send (`cguid`): any text is accepted, so a
    new one per call ties no two calls together."""
    return uuid.uuid4().hex


# ---- places --------------------------------------------------------------------------

def fetch_hotel_places(text):
    """The hotel search box's suggestions for `text` -> the raw answer
    (searchItems: cities, places, airports, hotels)."""
    n = SUGGESTIONS
    return get_json(f"/svcs/ac/index/hotels/{quote(text, safe='')}/{n}/{n}/{n}/{n}", f"hotel places {text!r}")


def fetch_airports(text):
    """The flight search box's suggestions -> the raw answer (searchItems:
    airports and city codes)."""
    return get_json(f"/svcs/ac/index/flights/{quote(text, safe='')}/0/{SUGGESTIONS * 3}/0/0", f"airports {text!r}")


def fetch_car_places(text):
    """The car search box's suggestions -> the raw answer (searchItems:
    airports, cities, places, rental counters)."""
    n = SUGGESTIONS
    return get_json(f"/pws/v0/index/drive/search/{quote(text, safe='')}"
                    f"?numCities={n}&numAirports={n}&numPOIs={n}&numPartnerLocations={n}", f"car places {text!r}")


def fetch_city_at(latitude, longitude):
    """The city at a point and the cities around it -> the raw answer
    (exactMatch is null over open water)."""
    return get_json(f"/svcs/ac/index/hotels/rtlsearch/geo/{latitude}/{longitude}/5?version=1",
                    f"city at {latitude},{longitude}")


def fetch_top_places(city_id=None, city_name=None, limit=10):
    """A city's top places -> the raw answer (searchItems)."""
    which = f"cityId={city_id}" if city_id else f"cityName={quote(city_name, safe='')}"
    return get_json(f"/pws/v0/index/relax/search/topPOIByCityIdOrCityName?{which}&numPOIs={limit}",
                    f"top places of {city_id or city_name}")


def fetch_car_companies():
    """The rental companies -> the raw answer (partners.partners)."""
    return get_json("/pws/v0/drive/partners", "car companies")


# ---- hotels --------------------------------------------------------------------------

_NO_ROWS = ("NO_AVAILABILITY",)
_DATE_REASONS = {
    "CHECK_IN_PAST": "check_in: the date is in the past",
    "BOOKING_WINDOW_EXCEEDED": "check_in: the site takes no bookings that far ahead",
}


def _occupancy(adults, children_ages):
    # Ages go as text inside objects; a bare number is refused with HTTP 400.
    return {"adults": str(adults), "children": [{"age": str(age)} for age in children_ages or []]}


def fetch_hotel_listings(location_search, check_in, check_out, adults=2, children_ages=None, rooms=1,
                         currency="USD", sort="RECOMMENDED", filters=None, offset=0, page_size=HOTEL_PAGE_SIZE,
                         preferred_hotel_ids=None):
    """One page of a hotel search -> the raw `standaloneHotelListings`
    object, or None when the search has no rows (no availability, a page
    past the end). `location_search` is the site's own object
    ({"searchType": "DEFAULT", "searchString": <city id>}, NEARBY + a place
    id, CITY_CENTER + centerCoordinates, BOUNDING_BOX + two corners); dates
    are YYYYMMDD. Raises PricelineNotFound for a place the site does not
    know and PricelineBadRequest for dates it refuses."""
    cguid = _visitor_id()
    variables = {
        "appCode": "DESKTOP", "cguid": cguid, "context": {"cguid": cguid, "appCode": "DESKTOP"},
        "isWhiteLabel": False, "isDesktop": True, "filters": filters or [],
        "filterOptions": {"includeAttractions": True, "includePriceRegulationBasedBudgetFilters": False,
                          "personalizedFilterOrderEnabled": True},
        "listingType": "CLASSIC", "traitBadgesPageType": "LISTINGS",
        "requestDetails": {
            "checkIn": check_in, "checkOut": check_out,
            "countryData": {"countryCode": "US", "locale": "en-us", "currencyCode": currency},
            "roomCount": rooms, "occupancy": _occupancy(adults, children_ages),
            "referral": {"clickId": "", "sourceId": "DT", "refId": "DTDIRECT"},
            "preferredHotelIds": preferred_hotel_ids or [],
        },
        "pagination": {"offset": offset, "pageSize": page_size},
        "selectedAmenities": [], "firstName": "", "pageType": "LISTING", "sort": sort,
        "locationSearch": location_search,
    }
    label = f"hotel search {location_search.get('searchString') or location_search.get('searchType')} offset {offset}"
    return graphql(queries.HOTEL_LISTINGS_OPERATION, queries.HOTEL_LISTINGS, variables, HOTEL_LIST_HEADERS, label,
                   lambda answer: _read_hotel_listings(answer, label))


def _read_hotel_listings(answer, label):
    listing = g(answer, "data", "standaloneHotelListings")
    if isinstance(listing, dict) and isinstance(listing.get("listings"), list):
        return listing
    reasons = [extensions.get("noResultsReason") for _, extensions in _errors(answer)]
    details = " ".join(str(extensions.get("additionalInfo") or "") for _, extensions in _errors(answer))
    if "DESTINATION_NOT_FOUND" in reasons:
        raise PricelineNotFound("location not found on Priceline (see locations/autocomplete)")
    for reason, message in _DATE_REASONS.items():
        if reason in reasons:
            raise PricelineBadRequest(message)
    if "Length of stay greater than" in details:
        raise PricelineBadRequest(f"check_out: a stay is {MAX_STAY_NIGHTS} nights at most")
    if any(reason in _NO_ROWS for reason in reasons):
        return None
    raise PricelineUpstreamError(f"{label}: {_first_message(answer)[:120] or 'no listings'} {reasons[:1]}")


def fetch_hotel_content(hotel_id):
    """One hotel's content -> the raw `rtlHotelDetails` object (hotelInfo,
    mediaContent, searchInfo). Raises PricelineNotFound for an id the site
    answers with an empty shell (HTTP 200, a blank name)."""
    cguid = _visitor_id()
    variables = {"hotelId": str(hotel_id), "isWhiteLabel": False, "skipTopContent": True, "favoriteCguid": cguid,
                 "includeIsFavorite": True, "includeSplitReviewSummary": True, "appc": "DESKTOP", "appId": "relax",
                 "cguid": cguid, "authToken": None}
    label = f"hotel {hotel_id}"
    answer = graphql(queries.HOTEL_CONTENT_OPERATION, queries.HOTEL_CONTENT, variables, HOTEL_HEADERS, label)
    details = g(answer, "data", "rtlHotelDetails")
    if not isinstance(details, dict) or not g(details, "hotelInfo", "name"):
        if _errors(answer) and not isinstance(details, dict):
            raise PricelineUpstreamError(f"{label}: {_first_message(answer)[:160]}")
        raise PricelineNotFound(f"hotel {hotel_id} not found on Priceline")
    return details


def fetch_hotel_rooms(hotel_id, check_in, check_out, adults=2, children_ages=None, rooms=1, currency="USD"):
    """One hotel's rooms and rates for a stay -> the raw `rtlHotelDetails`
    object (rooms is null or empty when nothing is on sale). Dates are
    YYYYMMDD. An unknown hotel answers the same as a sold-out one here, so
    the caller checks the id against the content call."""
    cguid = _visitor_id()
    variables = {
        "clientDisplayCopy": {}, "hotelId": str(hotel_id), "includeAiAmenities": False,
        "includeNightlyWithFees": False,
        "hotelRequest": {
            "checkIn": check_in, "checkOut": check_out,
            "countryData": {"countryCode": "US", "locale": "en-us", "currencyCode": currency},
            "isCartMultiRoom": False, "occupancy": _occupancy(adults, children_ages),
            "partnerTypeData": {"plf": "PCLN", "gpcd": "PCLN"},
            "referral": {"clickId": "", "sourceId": "DT", "refId": "DIRECT"}, "roomCount": rooms,
        },
        "isCartMultiRoom": False, "noAvailabilityFromCheckout": False, "price": 0, "skipTopContent": False,
        "skipQdp": False, "upsellStringCompletion": {}, "appc": "DESKTOP", "appId": "relax", "cguid": cguid,
        "currency": currency, "authToken": None,
    }
    label = f"hotel {hotel_id} rooms"
    answer = graphql(queries.HOTEL_ROOMS_OPERATION, queries.HOTEL_ROOMS, variables, HOTEL_HEADERS, label)
    details = g(answer, "data", "rtlHotelDetails")
    if not isinstance(details, dict):
        raise PricelineUpstreamError(f"{label}: {_first_message(answer)[:160] or 'no data'}")
    return details


def fetch_hotel_reviews(hotel_id, page=1, page_size=REVIEW_PAGE_SIZE, sort=None, filters=None):
    """One page of a hotel's reviews -> the raw entry of `reviewsByHotelIds`
    (hotelReviews, reviewSummary, filterSummary). `filters` is the site's
    list of {filterType, value}. An unknown hotel answers like one without
    reviews: 0 of 0."""
    variables = {"hotelIds": [str(hotel_id)], "input": {"cguid": _visitor_id(), "appCode": "DESKTOP"},
                 "limit": page_size, "offset": page, "filters": filters or None, "skipFilterSummary": False,
                 "sort": sort}
    label = f"hotel {hotel_id} reviews page {page}"
    answer = graphql(queries.HOTEL_REVIEWS_OPERATION, queries.HOTEL_REVIEWS, variables, HOTEL_HEADERS, label)
    entry = g(answer, "data", "reviewsByHotelIds", 0)
    if not isinstance(entry, dict):
        raise PricelineUpstreamError(f"{label}: {_first_message(answer)[:160] or 'no data'}")
    return entry


def fetch_similar_hotels(hotel_id, check_in, check_out, rooms=1, currency="USD", limit=50):
    """Hotels like one hotel -> the raw `similarRetailHotels` object (its
    list is empty, with an errorMessage, for a hotel the site has none
    for). Dates are YYYY-MM-DD here."""
    variables = {"addErrToResponse": True, "appCode": "DESKTOP", "checkIn": check_in, "checkOut": check_out,
                 "cguid": _visitor_id(), "currencyCode": currency, "hotelIds": [str(hotel_id)], "isRetail": True,
                 "maxRequested": limit, "refClickID": "", "rID": "DTDIRECT", "roomCount": rooms,
                 "visitId": _visitor_id()}
    label = f"hotels like {hotel_id}"
    answer = graphql(queries.HOTEL_SIMILAR_OPERATION, queries.HOTEL_SIMILAR, variables, HOTEL_HEADERS, label)
    similar = g(answer, "data", "similarRetailHotels")
    if not isinstance(similar, dict):
        raise PricelineUpstreamError(f"{label}: {_first_message(answer)[:160] or 'no data'}")
    return similar


def fetch_hotel_price_guidance(city_id, start, end, currency="USD"):
    """A city's hotel prices per date -> the raw `datePriceMap` list ([] for
    a city the site has no prices for). Dates are YYYYMMDD."""
    variables = {"includeMandPropFees": True, "currency": currency, "entityId": str(city_id), "entityType": "CITY",
                 "startDate": start, "endDate": end, "product": "ALL", "appCode": "DESKTOP"}
    label = f"hotel prices of city {city_id}"
    answer = graphql(queries.HOTEL_PRICE_GUIDANCE_OPERATION, queries.HOTEL_PRICE_GUIDANCE, variables,
                     HOTEL_HEADERS, label)
    data = g(answer, "data", "hotelsPriceGuidance", "data")
    if not isinstance(data, dict):
        raise PricelineUpstreamError(f"{label}: {_first_message(answer)[:160] or 'no data'}")
    return data.get("datePriceMap") or []


# ---- flights -------------------------------------------------------------------------

_NO_FLIGHTS = "No Itineraries Found"
_BAD_AIRPORT = "trip_query.slices' value:"


def flight_slice(slice_id, origin, destination, date, sort="RECOMMENDED"):
    return {"sliceId": slice_id, "origins": [{"location": origin, "type": "AIRPORT"}],
            "destinations": [{"location": destination, "type": "AIRPORT"}], "departDate": date,
            "sortOptions": [sort]}


def fetch_flights(slices, slice_filters, shown_slice=1, lower=1, upper=FLIGHT_PAGE_SIZE, cabin="ECO",
                  adults=1, children=0, infants=0):
    """One window of a flight search -> the raw `airSearchResp` object, or
    None when the site has no flights for it. `slices` is one flight_slice()
    for a one-way trip, two for a round trip; `slice_filters` the site's
    filter object per slice ({"sliceId", "numOfStops", "stopsFilterType",
    ...}; a chosen departure is its `sliceKey` on slice 1); `shown_slice`
    the slice whose flights are listed. Raises PricelineNotFound for an
    airport code the site does not know."""
    def variables():
        return {"input": {
            "client": "PCLN_FLIGHTS", "itineraryType": "ROUND_TRIP" if len(slices) > 1 else "ONE_WAY",
            "slices": slices, "plfCode": "PCLN", "isFireFly": True, "isUSOnly": False, "appCode": "DESKTOP",
            "requestType": "STANDALONE_REQUEST", "packageSearchQuery": {},
            "filter": {"sliceFilters": slice_filters, "exactDateFilters": None},
            "passengers": {"adults": adults, "children": children, "infants": infants},
            "displayParameters": {"sliceRefId": [shown_slice], "lowerBound": lower, "upperBound": upper},
            "searchOptions": {"preferredCarriers": None, "excludedCarriers": None,
                              "maxLayoverDurationInMinutes": None, "stopsFilterType": None, "jetOnly": False,
                              "cabinClass": cabin, "includeFusedItineraries": True, "upsell": True,
                              "enablePreferredCabinClass": False, "numOfRenderedListings": None},
            "includeFareBasisCode": True,
            "expressDeal": {"allowAltAirports": True, "openJawAllowed": True, "includeFused": True},
            "referrals": [{"external": {"refClickId": "", "refId": "DIRECT", "referralSourceId": "DT"}}],
            "mergeItineraryList": True, "clientCountryCode": "US",
            "requestId": str(uuid.uuid4()), "clientSessionId": str(uuid.uuid4()),
            "expFlags": {"AIR_ENABLE_CHILD_PRICING": True, "enableLapInfants": True},
            "uncheckFilterInitialRequest": True,
        }}
    first = slices[0]
    label = f"flights {first['origins'][0]['location']}-{first['destinations'][0]['location']} {first['departDate']}"

    def read(answer):
        result = g(answer, "data", "airSearchResp")
        if not isinstance(result, dict):
            raise PricelineUpstreamError(f"{label}: {_first_message(answer)[:160] or 'no data'}")
        if isinstance(result.get("listings"), list) or isinstance(result.get("recommendedListings"), list):
            return result
        message = str(g(result, "error", "message", default="") or "")
        if _NO_FLIGHTS in message:
            return None
        if _BAD_AIRPORT in message:
            code = message.split(_BAD_AIRPORT, 1)[1].strip().split(" ")[0]
            raise PricelineNotFound(f"airport {code} not found on Priceline (see airports/autocomplete)")
        if "depart_date_times" in message:
            raise PricelineBadRequest("date: the site refused the date")
        raise PricelineUpstreamError(f"{label}: {message[-160:] or 'no listings'}")
    return graphql(queries.FLIGHT_SEARCH_OPERATION, queries.FLIGHT_SEARCH, variables, FLIGHT_SEARCH_HEADERS, label,
                   read)


def fetch_flight_details(token, adults=1, children=0, infants=0, trip_type="OW"):
    """One fare -> the raw `airPriceResponse` object. The token (the
    site's price key) alone names the fare: the item key the page also
    sends is not checked. Raises PricelineNotFound for a token the site
    does not hold (unknown, or older than its search session)."""
    def variables():
        return {"input": {
            "itemKey": uuid.uuid4().hex, "priceKey": token,
            "referrals": {"refId": "DIRECT", "referralSourceId": "DT", "refClickId": ""},
            "transactionId": str(uuid.uuid4()), "requestId": str(uuid.uuid4()), "workflowStep": "UPSELLS",
            "airPriceMetaInfo": {"appCode": "DESKTOP", "adults": adults, "children": children, "infants": infants},
            "matchOptions": {"expressDeals": True}, "productId": 1, "tripType": trip_type,
            "clientCountryCode": "US",
        }}
    label = "flight details"

    def read(answer):
        result = g(answer, "data", "airPriceResponse")
        if not isinstance(result, dict):
            raise PricelineUpstreamError(f"{label}: {_first_message(answer)[:160] or 'no data'}")
        if result.get("slices"):
            return result
        message = str(g(result, "error", "message", default="") or "")
        # Every failure of this call is worded "...QueryExecutor.getItem Operation ... resulted in
        # Error :: <cause>": the cause tells an unknown token (the fare store's 400 / 404) or an
        # expired one ("Data not found in Hybrid Cache": a token is kept about a day, 2026-12-11)
        # from a failure of the site's own backend, which is retried.
        if "Bad Request" in message or "not found" in message.lower():
            raise PricelineNotFound("flight not found: the token is unknown or has expired (search again)")
        raise PricelineUpstreamError(f"{label}: {message[-160:] or 'no fare'}")
    return graphql(queries.FLIGHT_DETAILS_OPERATION, queries.FLIGHT_DETAILS, variables, FLIGHT_DETAILS_HEADERS,
                   label, read)


def fetch_flight_price_guide(origin, destination, date, cabin="ECO", days=30):
    """The cheapest fare per departure date, `days` days from `date` -> the
    raw `records` list ([] when the site has none for the route, which is
    also what an unknown code answers). Codes are city codes (NYC, LON)."""
    def variables():
        return {"input": {
            "trips": [{"originCity": [origin], "destinationCity": [destination],
                       "departDateRange": {"fromDate": date, "rangePlusMinus": 0, "rangePlus": days,
                                           "rangeMinus": 0}}],
            "size": 720, "consumer": "PCLN-FLIGHTS", "requestId": str(uuid.uuid4()), "fareType": "ALL",
            "cabinClass": cabin,
        }}
    label = f"flight prices {origin}-{destination} from {date}"
    answer = graphql(queries.FLIGHT_PRICE_GUIDE_OPERATION, queries.FLIGHT_PRICE_GUIDE, variables, FLIGHT_HEADERS,
                     label)
    guide = g(answer, "data", "airPriceGuide")
    if not isinstance(guide, dict):
        raise PricelineUpstreamError(f"{label}: {_first_message(answer)[:160] or 'no data'}")
    if isinstance(guide.get("records"), list):
        return guide["records"]
    message = str(g(guide, "error", "message", default="") or "")
    if "Zero results" in message or not message:
        return []
    raise PricelineUpstreamError(f"{label}: {message[:160]}")


# ---- cars ----------------------------------------------------------------------------

def fetch_cars(pickup, dropoff, pickup_at, dropoff_at, currency="USD", sort="DEFAULT", driver_age=None,
               include_peer_to_peer=True):
    """Every rental car of a search, in the order of `sort` -> the raw
    `rcSearch` object (vehicles, filters, counterRatings, ...). Locations
    are airport codes or the car search's own city ids; times are
    'YYYYMMDD-HH:MM'. The visitor country is sent as US: any other country
    gets about a fifth of the list, with no Express Deals and no car
    sharing. Raises PricelineNotFound for an unknown location and
    PricelineBadRequest for times the site refuses."""
    variables = {
        "clientDate": "", "sort": sort, "combineRates": True, "apc": "DESKTOP_RC", "isPosIntl": False,
        "lang": "en-us", "locale": "en-us", "plfCode": "PCLN", "rguid": "", "sourceId": "RCWEB_SEARCH",
        "useDailyPrice": False, "clientCountryCode": "US", "couponCode": "", "currencyCode": currency, "dct": "",
        "dealCampaigns": "", "detailsKey": "", "discountPartnerCode": "",
        "driverAge": str(driver_age) if driver_age else "", "id": "", "ipaddr": "",
        "includePeerToPeer": bool(include_peer_to_peer), "limitPeerToPeer": True, "offerToken": "",
        "paidSearchCode": "", "partnerCollections": "", "partnerCorpDiscountCode": "",
        "partnerCorpDiscountNumbers": "", "partnerLoyaltyCodes": "", "partnerPromotionCode": "",
        "partnerPromotionCodes": "", "partnerRateCode": "", "partnerRateCodes": "", "partnerRefId": "",
        "partnerSourceId": "", "preferredPartnerCode": "", "rates": "", "removePartner": "", "removeVehicleId": "",
        "securityDeposit": "", "seti": [], "isSignedIn": False, "authToken": "", "isPackage": False,
        "pickupDateTime": pickup_at, "returnDateTime": dropoff_at, "isAirportSearch": len(pickup) == 3,
        "isUsOrCa": True, "pickupLocation": pickup, "returnLocation": dropoff, "includePartnerReveal": True,
    }
    label = f"cars {pickup}-{dropoff} {pickup_at}"
    return graphql(queries.CAR_SEARCH_OPERATION, queries.CAR_SEARCH, variables, CAR_HEADERS, label,
                   lambda answer: _read_cars(answer, label), timeout=CAR_TIMEOUT)


def _read_cars(answer, label):
    result = g(answer, "data", "rcSearch")
    if isinstance(result, dict):
        return result
    message = _first_message(answer)
    kind, _, text = message.partition("|")
    if kind == "NOT_FOUND":
        raise PricelineNotFound(f"{text.strip() or 'location not found'} (see cars/locations)")
    if kind == "INVALID_REQUEST":
        raise PricelineBadRequest(text.strip() or "the site refused the search")
    raise PricelineUpstreamError(f"{label}: {message[:160] or 'no data'}")
