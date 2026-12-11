"""Raw Priceline JSON -> clean dicts for every /priceline/* endpoint. Pure
functions, no I/O; every one tolerates a missing or null field.

The fixtures in priceline/fixtures/ are the site's own answers, captured
2026-12-10 through priceline/fetch.py (see test_parsers.py for which
parser reads which).

What a reader should know about the raw data:
  * hotel amounts arrive as text ("121.39"), flight amounts as floats, car
    amounts as numbers; all leave here as numbers with a `currency` beside;
  * an Express Deal hotel row has no name of its own ("A 4-Star Hotel in
    the Times Square Area"), an id that changes with every search, scores
    as a floor ("9+") and no star number, only "4-Star Hotel";
  * a rental car arrives twice when it has a pay-now and a pay-later rate
    (once with the pay-now rate, once with both): the row with every rate
    is kept;
  * a car's `dailyPrice` and `transmission` are empty in every row the
    site sends for the search the scraper makes (all-inclusive totals), so
    neither is in the result;
  * flight times are the airport's local time, without an offset.
"""
import re

from scraper_utils.dates import iso_datetime, iso_day, year_month
from scraper_utils.text import clean, multiline, plain
from scraper_utils.values import as_dict, as_list, first_float, first_int, g, number
from priceline import refs

SITE = refs.SITE


def _num(value):
    """A number from the site's number-or-text amounts; '' and junk -> None."""
    if isinstance(value, str):
        value = value.replace(",", "").strip()
    return number(value)


def _first_number(value):
    """The first number in a text ('4-Star Hotel' -> 4, '$144' -> 144, '9.5' -> 9.5)."""
    return _num(first_float(clean(value)))


def _positive(value):
    """_num(), with 0 read as "not given" (the site writes 0 for a price it does not show)."""
    found = _num(value)
    return found if found else None


def _text_list(values):
    return [text for text in (clean(v) for v in as_list(values)) if text]


def _absolute(link):
    """'//s1.pclncdn.com/x.png' -> 'https://s1.pclncdn.com/x.png'."""
    text = clean(link)
    if not text:
        return None
    if text.startswith("//"):
        return "https:" + text
    if text.startswith("/"):
        return SITE + text
    return text if text.startswith("http") else "https://" + text


def _labels(items, key="label"):
    return [text for text in (clean(as_dict(item).get(key)) for item in as_list(items)) if text]


# ---- places --------------------------------------------------------------------------

_PLACE_TYPES = {"CITY": "city", "POI": "place", "AIRPORT": "airport", "HOTEL": "hotel", "NEIGHBOURHOOD": "area",
                "PARTNER_LOC": "rental_counter"}


def _coordinate(value):
    found = _num(value)
    return found if found else None      # the site writes 0.0 for "no coordinate"


def _address(value):
    text = clean(value)
    return None if text == "null" else text      # the site writes the word for a hotel with no address


def parse_hotel_places(raw):
    """The hotel search box's answer -> [place]. `id` is what hotels/search
    takes for a city; a hotel's id is its hotels/details id."""
    out = []
    for item in as_list(as_dict(raw).get("searchItems")):
        item = as_dict(item)
        kind = _PLACE_TYPES.get(item.get("type"), clean(item.get("type")))
        out.append({
            "id": clean(item.get("id")),
            "type": kind,
            "name": clean(item.get("itemName")),
            "short_name": clean(item.get("displayLine1")),
            "category": clean(item.get("poiCategoryNameV2") or item.get("poiCategoryName")) if kind == "place" else None,
            "address": _address(item.get("address")),
            "city_id": clean(item.get("cityID")),
            "city": clean(item.get("cityName")),
            "state_code": clean(item.get("stateCode")),
            "province": clean(item.get("provinceName")),
            "country": clean(item.get("countryName") or item.get("country")),
            "country_code": clean(item.get("countryCode")),
            "latitude": _coordinate(item.get("lat")),
            "longitude": _coordinate(item.get("lon")),
            "is_trending": bool(item.get("trending")),
            "is_popular": bool(item.get("popular")),
        })
    return out


def parse_airports(raw):
    """The flight search box's answer -> [airport or city code]."""
    out = []
    for item in as_list(as_dict(raw).get("searchItems")):
        item = as_dict(item)
        is_city = item.get("subType") == "GDS_CITY"
        state = clean(item.get("stateCode"))
        out.append({
            "code": clean(item.get("id")),
            "type": "city" if is_city else "airport",
            "name": clean(item.get("itemName")),
            "short_name": clean(item.get("displayLine1")),
            "city": clean(item.get("cityName")),
            "city_code": clean(item.get("cityCode")),
            "city_id": clean(item.get("cityID")),
            "state_code": None if state == "--" else state,
            "country": clean(item.get("country")),
            "country_code": clean(item.get("countryCode")),
            "latitude": _coordinate(item.get("lat")),
            "longitude": _coordinate(item.get("lon")),
            "time_zone": clean(item.get("timeZoneName")),
        })
    return out


def parse_car_places(raw):
    """The car search box's answer -> [pick-up place]. `id` is what
    cars/search takes for an airport (its code) or a city."""
    out = []
    for item in as_list(as_dict(raw).get("searchItems")):
        item = as_dict(item)
        kind = _PLACE_TYPES.get(item.get("type"), clean(item.get("type")))
        counter = kind == "rental_counter"
        out.append({
            "id": clean(item.get("id")),
            "type": kind,
            "name": clean(item.get("itemName") or item.get("displayName")),
            "short_name": clean(item.get("displayLine1")),
            "airport_name": clean(item.get("airportName")),
            "address": clean(" ".join(filter(None, [item.get("addressLine1"), item.get("addressLine2")]))),
            "postal_code": clean(item.get("postalCode")),
            "phone": clean(item.get("phoneNumber")),
            "company": {"code": clean(item.get("partnerCode")), "name": clean(item.get("partnerName"))}
            if counter and item.get("partnerCode") else None,
            "city_id": clean(item.get("cityID")),
            "city": clean(item.get("cityName")),
            "state_code": clean(item.get("stateCode")),
            "country": clean(item.get("countryName") or item.get("country")),
            "country_code": clean(item.get("isoCountryCode") or item.get("countryCode")),
            "latitude": _coordinate(item.get("lat")),
            "longitude": _coordinate(item.get("lon")),
            "time_zone": clean(item.get("javaTimeZoneName")),
        })
    return out


def _geo_city(city):
    city = as_dict(city)
    if not city.get("cityID"):
        return None
    return {
        "id": str(city["cityID"]),
        "name": clean(city.get("cityName")),
        "state_code": clean(city.get("stateCode")),
        "state": clean(city.get("stateName")),
        "country": clean(city.get("countryName")),
        "country_code": clean(city.get("isoCountryCode") or city.get("countryCode")),
        "latitude": _coordinate(city.get("latitude")),
        "longitude": _coordinate(city.get("longitude")),
        "distance_miles": _num(city.get("distance")),
        "utc_offset_minutes": _num(city.get("gmtTimeZoneOffset")),
    }


def parse_city_at(raw):
    """The city-at-a-point answer -> {"city": .., "nearby_cities": [..]},
    or None when the point is in no city the site knows (open water)."""
    match = as_dict(as_dict(raw).get("exactMatch"))
    city = _geo_city(match.get("matchedCity"))
    if not city:
        return None
    city["display_name"] = clean(match.get("displayText"))
    return {"city": city,
            "nearby_cities": [c for c in (_geo_city(item) for item in as_list(match.get("surroundingCities"))) if c]}


def parse_top_places(raw):
    """A city's top places -> [place]; `id` is what hotels/search takes as
    `near_attraction`."""
    out = []
    for item in as_list(as_dict(raw).get("searchItems")):
        item = as_dict(item)
        out.append({
            "id": clean(item.get("id")),
            "name": clean(item.get("displayLine1")) or clean(item.get("itemName")),
            "full_name": clean(item.get("itemName")),
            "category": clean(item.get("poiCategoryNameV2") or item.get("poiCategoryName")),
            "city_id": clean(item.get("cityID")),
            "city": clean(item.get("cityName")),
            "state_code": clean(item.get("stateCode")),
            "country": clean(item.get("countryName")),
            "country_code": clean(item.get("countryCode")),
            "latitude": _coordinate(item.get("lat")),
            "longitude": _coordinate(item.get("lon")),
        })
    return out


# ---- hotels: search ------------------------------------------------------------------

def _score(value):
    """'9.0' -> (9.0, False); the floor an Express Deal shows, '9+' -> (9, True)."""
    text = clean(value)
    if not text:
        return None, False
    return _first_number(text), text.endswith("+")


def _review_scores(review_info):
    """reviewInfo.reviewSummary -> (overall, is the overall a floor, [{name, score}], review count)."""
    summary = as_dict(as_dict(review_info).get("reviewSummary"))
    scores, overall, floor = [], None, False
    for item in as_list(summary.get("scores")):
        item = as_dict(item)
        value, is_floor = _score(item.get("score"))
        name = clean(item.get("label"))
        if not name or value is None:
            continue
        if name.lower() == "overall" or item.get("type") == "OVERALL":
            overall, floor = value, is_floor
        else:
            scores.append({"name": name, "score": value})
    total = as_dict(summary.get("total"))
    count = first_int(str(total.get("count") or total.get("label") or "").replace(",", "") or None)
    return overall, floor, scores, count


def _images(items):
    out = []
    for image in as_list(items):
        image = as_dict(image)
        link = _absolute(image.get("fastlyUrl") or image.get("source"))
        if link:
            out.append({"link": link, "caption": clean(image.get("alt"))})
    return out


def _brand_id(value):
    """The brand's id (what the `brands` filter takes); the site writes 0 for a hotel without one."""
    text = clean(value)
    return None if text in (None, "0") else text


def _money(block, key="amount"):
    return _num(as_dict(block).get(key))


def _hotel_pricing(rate, currency):
    """A row's minRateSummary -> the prices of the stay."""
    rate = as_dict(rate)
    price = as_dict(rate.get("minPrice") or rate.get("price"))
    total = as_dict(rate.get("grandTotal"))
    before_tax = as_dict(rate.get("grandTotalExcludingTax"))
    cancellation = as_dict(rate.get("cancellationPolicy"))
    label = clean(cancellation.get("label"))
    return {
        "currency": clean(price.get("currencyCode")) or currency,
        "price_per_night": _money(price),
        "original_price_per_night": _money(price, "strikePrice"),
        "savings_percent": _money(price, "savingsPercentage"),
        "price_per_night_with_fees": _money(rate.get("nightlyPerRoomExcludingTax") or rate.get("nightlyAllRoomsExcludingTax")),
        "price_per_night_with_taxes_and_fees": _money(rate.get("nightlyRateIncludingTaxesAndFees")),
        "stay_price": _money(rate.get("exclusivePerStay")),
        "total_before_tax": _money(before_tax),
        "original_total_before_tax": _money(before_tax, "strikePrice"),
        "taxes": _money(rate.get("preAndPostPaidTaxes")),
        "fees": _money(rate.get("preAndPostPaidFees") or rate.get("propertyFeesPerStay")),
        "taxes_and_fees": _money(rate.get("taxesAndFeesPerStay")),
        "total_price": _money(total) if total else _money(rate.get("totalPrice")),
        "original_total_price": _money(total, "strikePrice"),
        "price_summary": clean(price.get("description")),
        "cancellation_policy": label,
        "is_fully_refundable": ("refundable" in label.lower() and "non" not in label.lower()) if label else None,
        "free_cancellation_until": clean(cancellation.get("cancelDate")),
        "offers": _labels(rate.get("merchandisingOptions")),
        "program": clean(g(rate, "rtlRateBookingDetails", "programName")),
        "payment_note": clean(rate.get("paymentDisclaimer")),
        "notice": clean(rate.get("upsellDisclaimer")),
        "urgency_message": clean(rate.get("urgencyMessaging")),
    }


def parse_hotel_row(row, currency=None, check_in=None, check_out=None, rooms=1):
    row = as_dict(row)
    info = as_dict(row.get("hotelInfo"))
    is_express = row.get("productType") == "EXPRESS_DEAL"
    overall, floor, scores, review_count = _review_scores(info.get("reviewInfo"))
    location = as_dict(info.get("location"))
    neighborhood = as_dict(info.get("neighborhood"))
    brand = as_dict(info.get("brand"))
    brand_name = clean(brand.get("name"))
    has_brand = bool(brand_name) and brand_name.lower() != "no brand"
    chain = clean(brand.get("ownerName"))
    hotel_id = clean(info.get("id"))
    stars = _num(info.get("starRating")) or _first_number(info.get("starLevelText"))
    return {
        "id": hotel_id,
        "name": clean(info.get("name")),
        "link": None if is_express or not hotel_id else refs.hotel_link(hotel_id, check_in, check_out, rooms),
        "deal_type": "express" if is_express else "standard",
        "is_sponsored": bool(as_dict(row.get("sponsoredInfo")).get("label")),
        "star_rating": stars,
        "property_type": clean(g(info, "propertyInfo", "type")),
        "description": clean(info.get("shortDescription")),
        "guest_rating": overall,
        "is_guest_rating_a_minimum": floor,
        "review_count": review_count,
        "review_scores": scores,
        "badges": _labels(info.get("traitBadges")),
        "themes": _text_list(g(info, "propertyInfo", "hotelThemes")),
        "brand": {"id": _brand_id(brand.get("brandId")), "name": brand_name,
                  "chain": None if not chain or chain.lower() == "no chain" else chain} if has_brand else None,
        "address": clean(info.get("streetAddress")),
        "neighborhood": {"id": clean(neighborhood.get("id")), "name": clean(neighborhood.get("name")),
                         "description": multiline(neighborhood.get("description"))}
        if neighborhood.get("name") else None,
        # an Express Deal names its hotel after booking: it is of one of these brands
        "possible_brands": [name for name in (clean(g(item, "logo", "alt")) or clean(as_dict(item).get("name"))
                                              for item in as_list(g(info, "guaranteedBrands", "brands"))) if name],
        "distance": clean(g(row, "distanceFromLocation", "label")),
        "location": {
            "city_id": clean(location.get("id")),
            "city": clean(location.get("city")),
            "state_code": clean(location.get("stateCode")),
            "country_code": clean(location.get("countryCode")),
            "time_zone": clean(location.get("timeZone")),
            "latitude": _num(g(info, "geoCoordinate", "latitude")),
            "longitude": _num(g(info, "geoCoordinate", "longitude")),
        },
        "amenities": [{"code": clean(a.get("code")), "name": clean(a.get("name"))}
                      for a in map(as_dict, as_list(info.get("amenities"))) if a.get("name")],
        "images": _images(info.get("images")),
        # a list row carries no per-night price with taxes and no deadline: those are in hotels/rooms
        "pricing": {key: value for key, value in _hotel_pricing(row.get("minRateSummary"), currency).items()
                    if key not in ("price_per_night_with_taxes_and_fees", "taxes_and_fees", "free_cancellation_until")},
        "sold_out_message": clean(row.get("soldOutMessage")),
    }


def parse_hotel_search(raw, currency=None, check_in=None, check_out=None, rooms=1):
    """The raw standaloneHotelListings object (None = no rows) ->
    {"place", "total_count", "price_insight", "results"}."""
    raw = as_dict(raw)
    summary = as_dict(raw.get("searchSummary"))
    place = as_dict(summary.get("location"))
    guidance = as_dict(raw.get("priceGuidance"))
    return {
        "place": {
            "city_id": clean(place.get("id")),
            "name": clean(place.get("name")),
            "city": clean(place.get("city")),
            "state_code": clean(place.get("stateCode")),
            "state": clean(place.get("stateName")),
            "country_code": clean(place.get("countryCode")),
            "country": clean(place.get("countryName")),
            "latitude": _num(g(place, "centerGeoCoordinate", "latitude")),
            "longitude": _num(g(place, "centerGeoCoordinate", "longitude")),
        } if place.get("id") or place.get("name") else None,
        "total_count": _num(g(summary, "pagination", "totalAvailableHotels")) or 0,
        "price_insight": {
            "summary": clean(guidance.get("label")),
            "by_star_level": [{
                "star_level": first_int(clean(item.get("label"))),
                "summary": clean(item.get("description")),
                "min_price": _first_number(g(item, "priceRange", "min")),
                "median_price": _first_number(g(item, "priceRange", "median")),
                "max_price": _first_number(g(item, "priceRange", "max")),
            } for item in map(as_dict, as_list(guidance.get("starLevelInsights")))],
        } if guidance.get("label") else None,
        "results": [parse_hotel_row(row, currency, check_in, check_out, rooms) for row in as_list(raw.get("listings"))],
    }


# The site's filter type -> the hotels/search param it is, and the table
# that turns an option's value into what that param takes.
_REVERSE = {name: {token: public for public, token in table.items()} for name, table in (
    ("amenities", refs.AMENITIES), ("property_types", refs.PROPERTY_TYPES), ("theme", refs.THEMES),
    ("deal_type", refs.DEAL_TYPES), ("beds", refs.BEDS))}
_FILTER_PARAMS = {
    "NEIGHBORHOOD": "neighborhoods", "HOTEL_STAR_LEVEL": "stars", "AMENITY": "amenities",
    "GUEST_RATING": "min_guest_rating", "BEDS": "beds", "PROPERTY_TYPE": "property_types", "ALL_BRANDS": "brands",
    "PRODUCT": "deal_type", "PROPERTY_THEME": "theme", "NEARBY_ATTRACTION": "near_attraction",
    "SET_YOUR_BUDGET_LIST": "min_price / max_price",
}


def parse_hotel_filters(raw):
    """searchSummary.filters -> [{param, title, is_multiple, options}] for
    the filters hotels/search takes, each option with the value that param
    accepts and the hotels behind it. Rate options are two flags, listed
    under their own params."""
    out = []
    summary = as_dict(as_dict(raw).get("searchSummary"))
    for item in as_list(summary.get("filters")):
        item = as_dict(item)
        kind = item.get("filterType")
        options = [as_dict(option) for option in as_list(item.get("options"))]
        if kind == "RATE_OPTION":
            for option in options:
                param = {"FREE_CANCELLATION": "free_cancellation", "PAY_LATER": "pay_later"}.get(option.get("value"))
                if param:
                    out.append({"param": param, "title": clean(option.get("label")), "is_multiple": False,
                                "options": [{"value": "true", "label": clean(option.get("label")),
                                             "description": clean(option.get("description")),
                                             "count": _num(option.get("count"))}]})
            continue
        param = _FILTER_PARAMS.get(kind)
        if not param:
            continue
        reverse = _REVERSE.get(param, {})
        rows = []
        for option in options:
            value = clean(option.get("value"))
            if value is None:
                continue
            rows.append({"value": reverse.get(value, value), "label": clean(option.get("label")),
                         "description": clean(option.get("description")), "count": _num(option.get("count"))})
        out.append({"param": param, "title": clean(item.get("title")),
                    "is_multiple": item.get("flexibleFilter") == "MULTI", "options": rows})
    return out


def parse_hotel_sorts(raw):
    """searchSummary.sort -> the sorts of this search, as hotels/search takes
    them. A search around a place also offers "Nearby" (PROXIMITY), which
    hotels/search does not take: it is left out."""
    names = {token: name for name, token in refs.HOTEL_SORTS.items()}
    found = (names.get(clean(option.get("value"))) for option in map(as_dict, as_list(
        g(raw, "searchSummary", "sort", "options"))))
    return [name for name in found if name]


# ---- hotels: details, rooms ----------------------------------------------------------

def parse_hotel_details(raw):
    """The raw rtlHotelDetails content object -> one hotel."""
    raw = as_dict(raw)
    info = as_dict(raw.get("hotelInfo"))
    location = as_dict(info.get("location"))
    brand = as_dict(info.get("brand"))
    brand_name = clean(brand.get("name"))
    has_brand = bool(brand_name) and brand_name.lower() != "no brand"
    chain = clean(brand.get("ownerName"))
    neighborhood = as_dict(info.get("neighborhood"))
    property_info = as_dict(info.get("propertyInfo"))
    review = as_dict(as_dict(info.get("reviewInfo")).get("reviewSummary"))
    hotel_id = clean(info.get("id"))
    groups = []
    for group in map(as_dict, as_list(info.get("amenityCategories"))):
        names = [name for name in (clean(as_dict(a).get("name")) for a in as_list(group.get("amenities"))) if name]
        if names:
            groups.append({"name": clean(group.get("text")), "amenities": names})
    policies = []
    for policy in map(as_dict, as_list(info.get("propertyPolicies"))):
        description = as_dict(policy.get("description"))
        lines = _text_list(description.get("policyList"))
        for extra in (description.get("highlight"), description.get("listHeader"), description.get("title")):
            if clean(extra):
                lines.insert(0, clean(extra))
        policies.append({"type": (clean(policy.get("type")) or "").lower() or None, "name": clean(policy.get("label")),
                         "details": lines})
    sustainability = as_dict(info.get("sustainability"))
    photo_groups = [{"name": clean(group.get("groupName")), "images": _images(group.get("images"))}
                    for group in map(as_dict, as_list(info.get("imageGroups")))]
    images = _images(info.get("images"))
    return {
        "id": hotel_id,
        "name": clean(info.get("name")),
        "link": refs.hotel_link(hotel_id) if hotel_id else None,
        "star_rating": _num(info.get("starRating")) or _first_number(info.get("starLevelText")),
        "property_type": clean(property_info.get("type")),
        "description": multiline(info.get("description")),
        "badges": _labels(info.get("traitBadges")) + _labels(info.get("badges")),
        "themes": _text_list(property_info.get("hotelThemes")),
        "recently_opened": clean(property_info.get("recentlyOpened")),
        "recently_renovated": clean(property_info.get("recentlyRenovated")),
        "tax_id": clean(property_info.get("taxId")),
        "brand": {"id": _brand_id(g(raw, "searchInfo", "brandId")), "name": brand_name,
                  "chain": None if not chain or chain.lower() == "no chain" else chain,
                  "description": multiline(brand.get("aiBrandDescription"))} if has_brand else None,
        "address": clean(info.get("address")),
        "neighborhood": {"name": clean(neighborhood.get("name")),
                         "description": multiline(neighborhood.get("aiAreaDescription"))}
        if neighborhood.get("name") else None,
        "location": {
            "city_id": clean(location.get("id")),
            "city": clean(location.get("city")),
            "state_code": clean(location.get("stateCode")),
            "state": clean(location.get("stateName")),
            "country_code": clean(location.get("countryCode")),
            "country": clean(location.get("countryName")),
            "latitude": _num(g(info, "geoCoordinate", "latitude")),
            "longitude": _num(g(info, "geoCoordinate", "longitude")),
        },
        "review_summary": {
            "text": multiline(property_info.get("aiPropertyReviewSummary")),
            "sections": [{"title": clean(section.get("title")), "text": multiline(section.get("body"))}
                         for section in map(as_dict, as_list(review.get("summarySections"))) if section.get("body")],
            "disclaimer": clean(review.get("disclaimer")),
        } if property_info.get("aiPropertyReviewSummary") or review.get("summarySections") else None,
        "amenities": [name for name in (clean(as_dict(a).get("name")) for a in as_list(info.get("amenities"))) if name],
        "amenity_groups": groups,
        "policies": policies,
        "policy_summary": [{"title": clean(section.get("title")), "items": _labels(section.get("items"), "detail")}
                           for section in map(as_dict, as_list(g(info, "policySummary", "sections")))],
        "important_information": multiline(info.get("importantInfo")),
        "sustainability": {"summary": clean(sustainability.get("sustainableText")),
                           "practices": _text_list(sustainability.get("sustainablePractices"))}
        if sustainability.get("sustainableText") or sustainability.get("sustainablePractices") else None,
        "image_count": len(images),
        "images": images,
        "image_groups": [group for group in photo_groups if group["images"]],
    }


_MONTHS = {name: number for number, name in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
     "december"), start=1)}
_DEADLINE = re.compile(r"(?:until\s+)?([A-Za-z]+)\s+(\d{1,2})(?:,?\s+(\d{4}))?\s+at\s+(\d{1,2}):(\d{2})\s*([ap])m", re.I)


def cancellation_deadline(text, check_in=None):
    """'until January 12 at 11:59pm' -> '2027-01-12T23:59:00', the hotel's
    own clock (no offset). The site leaves the year out: it is the year of
    the last such day on or before `check_in` (YYYY-MM-DD). None for no
    text, for a text that is not a deadline, and when the year cannot be
    known (no `check_in`)."""
    match = _DEADLINE.search(clean(text) or "")
    if not match:
        return None
    month = _MONTHS.get(match.group(1).lower())
    day, hour, minute = int(match.group(2)), int(match.group(4)) % 12, int(match.group(5))
    if match.group(6).lower() == "p":
        hour += 12
    year = int(match.group(3)) if match.group(3) else None
    if year is None and check_in and re.match(r"^\d{4}-\d{2}-\d{2}", check_in):
        year = int(check_in[:4])
        if (month or 0, day) > (int(check_in[5:7]), int(check_in[8:10])):
            year -= 1
    if not month or not year or not 1 <= day <= 31 or minute > 59:
        return None
    return f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:00"


def _room_rate(rate, currency, check_in=None):
    rate = as_dict(rate)
    pricing = _hotel_pricing({**rate, "grandTotal": rate.get("totalPrice")}, currency)
    cancellation = as_dict(rate.get("cancellationPolicy"))
    return {
        "label": clean(rate.get("label")),
        "price_per_night": pricing["price_per_night"],
        "original_price_per_night": pricing["original_price_per_night"],
        "savings_percent": pricing["savings_percent"],
        "price_per_night_with_fees": pricing["price_per_night_with_fees"],
        "price_per_night_with_taxes_and_fees": pricing["price_per_night_with_taxes_and_fees"],
        "stay_price": _money(rate.get("totalPriceExcludingTaxesAndFeePerStay")),
        "total_before_tax": pricing["total_before_tax"],
        "original_total_before_tax": pricing["original_total_before_tax"],
        "taxes": _money(rate.get("totalPreAndPostPaidTaxesPerStay") or rate.get("preAndPostPaidTaxes")),
        "fees": _money(rate.get("totalFeesExcludingTax")),
        "property_fees": _money(rate.get("propertyFeesPerStay")),
        "taxes_and_fees": pricing["taxes_and_fees"],
        "total_price": pricing["total_price"],
        "original_total_price": pricing["original_total_price"],
        "price_summary": pricing["price_summary"],
        "mandatory_fee": clean(g(rate, "mandatoryFee", "description")),
        "cancellation_policy": pricing["cancellation_policy"],
        "cancellation_details": multiline(cancellation.get("description")),
        "is_fully_refundable": pricing["is_fully_refundable"],
        "free_cancellation_until": cancellation_deadline(cancellation.get("cancelDate"), check_in),
        "amenities": _labels(rate.get("amenities"), "name"),
        "benefits": _labels(g(rate, "benefitTiers", "benefits")) or _labels(g(rate, "benefitTiers", "benefits"), "description"),
        "offers": pricing["offers"],
        "program": clean(g(rate, "rtlRateBookingDetails", "programName")),
        "notices": [text for text in (clean(rate.get(key)) for key in (
            "upsellDisclaimer", "paymentDisclaimer", "pricedOccupancyDisclaimer", "metaDisclaimer",
            "unlockedDealDisclaimer", "urgencyMessaging")) if text],
    }


def parse_hotel_rooms(raw, currency=None, check_in=None):
    """The raw rtlHotelDetails rates object -> {"lowest_rate", "highlights",
    "top_amenities", "stand_outs", "rooms"} (rooms is [] when nothing is
    on sale for the stay)."""
    raw = as_dict(raw)
    rooms = []
    for room in map(as_dict, as_list(raw.get("rooms"))):
        rates = [_room_rate(rate, currency, check_in) for rate in as_list(room.get("rates"))]
        rooms.append({
            "name": clean(room.get("description")),
            "summary": multiline(room.get("summary")),
            "beds": clean(room.get("beddingDescription")),
            "max_occupancy": first_int(clean(room.get("maxOccupancy"))),
            "size_sq_ft": _positive(room.get("roomSize")),
            "features": _text_list(room.get("roomProperties")),
            "amenities": _labels(room.get("amenities"), "name"),
            "facilities": _text_list(room.get("facilities")),
            "images": _images(room.get("images")),
            "rate_count": len(rates),
            "rates": rates,
        })
    lowest = as_dict(raw.get("minRateSummary"))
    reasons = as_dict(g(raw, "aiContent", "personalizedReasons"))
    return {
        "lowest_rate": {key: value for key, value in _hotel_pricing(lowest, currency).items()
                        if key not in ("price_summary", "cancellation_policy", "is_fully_refundable",
                                       "free_cancellation_until", "notice", "urgency_message", "program",
                                       "payment_note")}
        if lowest else None,
        "highlights": [{"title": clean(item.get("title")), "description": clean(item.get("description"))}
                       for item in map(as_dict, as_list(g(raw, "topContent", "topReasonsToBook")))],
        "top_amenities": _labels(g(raw, "topContent", "topAmenities"), "name"),
        "stand_outs": [{"title": clean(item.get("title")), "description": clean(item.get("description"))}
                       for item in map(as_dict, as_list(reasons.get("reasons")))],
        "room_count": len(rooms),
        "rooms": rooms,
    }


# ---- hotels: reviews, similar, calendar ----------------------------------------------

_NO_TEXT = {"n/a", "na", "n.a.", "-", "--", "."}


def _review_text(value):
    """A review's own words; what a guest types to skip the box ("n/a", "-") is no text."""
    text = multiline(value)
    return None if text is None or text.strip().lower() in _NO_TEXT else text


def parse_hotel_reviews(raw):
    """One raw entry of reviewsByHotelIds -> {"rating", "review_count",
    "served_count", "total_pages", "scores", "breakdown", "results"}.
    `review_count` is every review the hotel has, `served_count` how many
    of them the site hands out."""
    raw = as_dict(raw)
    reviews = as_dict(raw.get("hotelReviews"))
    overall, _, scores, count = _review_scores({"reviewSummary": raw.get("reviewSummary")})
    results = []
    for review in map(as_dict, as_list(reviews.get("reviews"))):
        by_type = {clean(as_dict(s).get("type")): _num(as_dict(s).get("score")) for s in as_list(review.get("scores"))}
        reviewer = as_dict(review.get("reviewerInfo"))
        location = clean(reviewer.get("location"))
        results.append({
            "id": clean(review.get("reviewId")),
            "date": year_month(clean(review.get("entryDate"))),
            "rating": by_type.get("OVERALL"),
            "title": _review_text(review.get("genericText")),
            "positive_text": _review_text(review.get("positiveRemark")),
            "negative_text": _review_text(review.get("negativeRemark")),
            "scores": {"cleanliness": by_type.get("CLEANLINESS"), "staff": by_type.get("STAFF"),
                       "location": by_type.get("LOCATION")},
            "reviewer": {
                "name": clean(reviewer.get("name")),
                "traveler_type": (clean(g(reviewer, "travelerType", "type")) or "").lower() or None,
                # a two-letter code is a country ("sa"); anything longer is a town
                "location": location.upper() if location and len(location) == 2 else location,
            },
        })
    breakdown = []
    for item in map(as_dict, as_list(g(raw, "filterSummary", "filters"))):
        breakdown.append({"name": (clean(item.get("filterType")) or "").lower(), "title": clean(item.get("title")),
                          "options": [{"label": clean(o.get("label")), "count": _num(o.get("count"))}
                                      for o in map(as_dict, as_list(item.get("options")))]})
    return {
        "rating": overall,
        "review_count": count,
        "served_count": _num(reviews.get("totalReviews")) or 0,
        "total_pages": _num(reviews.get("totalPages")) or 0,
        "scores": scores,
        "breakdown": breakdown,
        "results": results,
    }


def parse_similar_hotels(raw, check_in=None, check_out=None, rooms=1):
    """The raw similarRetailHotels object -> [hotel]."""
    out = []
    for hotel in map(as_dict, as_list(as_dict(raw).get("similarRetailHotels"))):
        price = as_dict(hotel.get("price"))
        hotel_id = clean(hotel.get("id"))
        out.append({
            "id": hotel_id,
            "name": clean(hotel.get("name")),
            "link": refs.hotel_link(hotel_id, check_in, check_out, rooms) if hotel_id else None,
            "star_rating": _positive(hotel.get("starRating")),
            "guest_rating": _positive(hotel.get("reviewScore")),
            "image": _absolute(hotel.get("thumbnail")),
            "is_in_same_area": hotel.get("sameZone") if isinstance(hotel.get("sameZone"), bool) else None,
            "has_similar_star_rating": hotel.get("similarStarRating")
            if isinstance(hotel.get("similarStarRating"), bool) else None,
            "has_similar_guest_rating": hotel.get("similarReviewScore")
            if isinstance(hotel.get("similarReviewScore"), bool) else None,
            "latitude": _coordinate(hotel.get("lat")),
            "longitude": _coordinate(hotel.get("lon")),
            "pricing": {
                "currency": clean(price.get("currencyCode")),
                "price_per_night": _num(price.get("averageNightlyPrice")),
                "total_before_tax": _num(price.get("grandTotalExcludingTax")),
                "total_price": _num(price.get("grandTotal")),
            } if price.get("averageNightlyPrice") is not None or price.get("grandTotal") is not None else None,
        })
    return out


# None = every star level together.
_STAR_LEVELS = {"All_Star": None, "Star_1": 1, "Star_2": 2, "Star_3": 3, "Star_4": 4, "Star_5": 5}
_PRODUCTS = {"RTL": "standard", "SOPQ": "express"}


def parse_hotel_calendar(date_price_map):
    """The raw datePriceMap list -> [{date, min/average/max over every
    standard hotel, prices: one line per star level (null = all of them)
    and deal type}]."""
    out = []
    for day in map(as_dict, as_list(date_price_map)):
        prices, overall = [], {}
        for value in map(as_dict, as_list(day.get("values"))):
            line = {
                "star_level": _STAR_LEVELS.get(value.get("starRating")),
                "deal_type": _PRODUCTS.get(value.get("product"), (clean(value.get("product")) or "").lower() or None),
                "min_price": _num(value.get("minPrice")),
                "average_price": _num(value.get("avgPrice")),
                "max_price": _num(value.get("maxPrice")),
                "min_price_with_fees": _num(value.get("minPriceIncMandPropFees")),
                "average_price_with_fees": _num(value.get("avgPriceIncMandPropFees")),
                "max_price_with_fees": _num(value.get("maxPriceIncMandPropFees")),
            }
            prices.append(line)
            if value.get("starRating") == "All_Star" and line["deal_type"] == "standard":
                overall = line
        out.append({
            "date": refs.dashed_date(day.get("date")),
            "min_price": overall.get("min_price"),
            "average_price": overall.get("average_price"),
            "max_price": overall.get("max_price"),
            "prices": prices,
        })
    return out


# ---- flights -------------------------------------------------------------------------

# How a fare brand treats an extra: the site's one-letter code.
_OFFER_TYPES = {"C": "included", "F": "fee", "N": "not_available"}


def _prices(items):
    """The site's price list [{type: TOTAL_PRICE | AVG_PRICE | ADULT | ..}] -> one dict."""
    by_type = {as_dict(item).get("type"): as_dict(item) for item in as_list(items)}
    total = by_type.get("TOTAL_PRICE") or {}
    out = {
        "currency": clean(total.get("currencyCode")) or next((clean(p.get("currencyCode")) for p in by_type.values()
                                                             if p.get("currencyCode")), None),
        "total": _num(total.get("amount")),
        "per_traveler": _num(as_dict(by_type.get("AVG_PRICE")).get("amount")),
        "adult": _num(as_dict(by_type.get("ADULT")).get("amount")),
    }
    # a child's and an infant's price are there only when the search has one
    for key, kinds in (("child", ("CHILD",)), ("infant", ("INFANT", "LAP_INFANT", "INFANT_ON_LAP"))):
        found = next((by_type[kind] for kind in kinds if kind in by_type), None)
        if found:
            out[key] = _num(found.get("amount"))
    if "baseFare" in total or "taxesAndFees" in total:
        out["base_fare"] = _num(total.get("baseFare"))
        out["taxes_and_fees"] = _num(total.get("taxesAndFees"))
    return out


def _local_time(value):
    """'2027-01-15T17:59:00' as written: the airport's own clock, no offset."""
    text = clean(value)
    return text if text and re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", text) else None


def _stop(info, airports=None):
    info = as_dict(info)
    airport = as_dict(info.get("airport"))
    code = clean(airport.get("code"))
    known = as_dict((airports or {}).get(code))
    return {
        "airport_code": code,
        "airport_name": clean(airport.get("name")) or clean(known.get("name")),
        "city": clean(airport.get("displayLocation")) or clean(known.get("location")) or clean(known.get("city")),
        "country_code": clean(airport.get("isoCountryCode")) or clean(known.get("isoCountryCode")),
        "time": _local_time(g(info, "time", "dateTime")),
    }


def _duration_minutes(value):
    """'366' or 366 -> 366; '6h 28m' -> 388."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    text = clean(value)
    if not text:
        return None
    if text.isdigit():
        return int(text)
    hours = re.search(r"(\d+)\s*h", text)
    minutes = re.search(r"(\d+)\s*m", text)
    if not hours and not minutes:
        return None
    return (int(hours.group(1)) if hours else 0) * 60 + (int(minutes.group(1)) if minutes else 0)


def _segment(segment, airlines, airports=None):
    segment = as_dict(segment)
    display = as_dict(segment.get("displayText"))
    marketing = clean(segment.get("marketingAirline"))
    operating = clean(segment.get("operatingAirline"))
    cabin = clean(segment.get("cabinClass"))
    return {
        "flight_number": f"{marketing}{segment.get('flightNumber')}" if marketing and segment.get("flightNumber")
        else clean(segment.get("flightNumber")),
        "airline": {"code": marketing, "name": airlines.get(marketing)},
        "operating_airline": {"code": operating, "name": airlines.get(operating)} if operating else None,
        "operated_by": clean(display.get("operatedByText")),
        "notes": [text for text in (clean(display.get(key)) for key in (
            "planeChangeText", "differentAirportText", "layoverText")) if text],
        "aircraft": clean(display.get("equipmentText")),
        "aircraft_code": clean(segment.get("equipment")),
        "cabin_class": refs.CABIN_NAMES.get(cabin, (cabin or "").lower() or None),
        "cabin_name": clean(segment.get("cabinName") or display.get("displayCabinName")),
        "duration_minutes": _duration_minutes(segment.get("duration")),
        "stop_count": _num(segment.get("stopQuantity")),
        "is_overnight": bool(segment.get("isOvernight")),
        "seats_available": _positive(segment.get("seatsAvailable")),
        "departure": _stop(segment.get("departInfo"), airports),
        "arrival": _stop(segment.get("arrivalInfo"), airports),
    }


def _slice(item, airlines, airports=None):
    item = as_dict(item)
    seconds = _num(item.get("durationInSeconds"))
    return {
        "duration_minutes": _duration_minutes(item.get("durationInMinutes")) if item.get("durationInMinutes")
        else (int(seconds // 60) if seconds else _duration_minutes(item.get("duration"))),
        "stop_count": _num(item.get("stops")),
        "is_overnight": bool(item.get("isOvernight")),
        "days_later": _num(item.get("overnightDays")) or 0,
        "badges": _labels(item.get("merchandisingBadges"), "title"),
        "departure": _stop(item.get("departInfo"), airports),
        "arrival": _stop(item.get("arrivalInfo"), airports),
        "layovers": [{"airport_code": clean(g(layover, "airport", "code")),
                      "airport_name": clean(g(layover, "airport", "name")),
                      "duration_minutes": _duration_minutes(layover.get("duration"))}
                     for layover in map(as_dict, as_list(item.get("layoverInfo")))],
        "segments": [_segment(segment, airlines, airports) for segment in as_list(item.get("segments"))],
    }


def _extras(items):
    """A fare brand's extras -> [{name, status}], the first line per name."""
    out, seen = [], set()
    for item in map(as_dict, as_list(items)):
        name = clean(item.get("name"))
        if not name or name in seen:
            continue
        seen.add(name)
        out.append({"name": name, "status": _OFFER_TYPES.get(item.get("offerType")),
                    "details": clean(item.get("description"))})
    return out


def parse_flight_row(row, airlines):
    row = as_dict(row)
    brands = []
    for brand in map(as_dict, as_list(row.get("fareBrands"))):
        price = _prices(brand.get("price"))
        brands.append({
            "name": clean(brand.get("name")),
            "token": clean(brand.get("priceKey")),
            "total_price": price["total"],
            "price_difference": _num(g(brand, "pricing", "amountInFloat")),
            "is_selected": bool(brand.get("isSelected")),
            "fare_type": (clean(brand.get("fareType")) or "").lower() or None,
            "seats_available": _positive(brand.get("seatsAvailable")),
            "legroom": clean(brand.get("legroom")),
            "includes": clean(brand.get("ancillaryInclusionInfo")),
            "extras": _extras(brand.get("ancillaries")),
        })
    slices = [_slice(item, airlines) for item in as_list(row.get("slices"))]
    first = as_dict(g(row, "slices", 0))
    return {
        "token": clean(row.get("priceKey")),
        "departure_token": clean(first.get("sliceKey")),
        "position": _positive(row.get("listingPosition")),
        "price": _prices(row.get("price")),
        "seats_available": _positive(row.get("seatsAvailable")),
        "airlines": [{"code": clean(a.get("code")), "name": clean(a.get("name"))}
                     for a in map(as_dict, as_list(row.get("airlines") or row.get("marketingAirlines")))],
        # filled when another carrier flies a leg ("American Airlines" selling a regional partner's flight)
        "operated_by": _labels(row.get("operatedByAirlines"), "airline"),
        "is_basic_economy": bool(row.get("isBEC")),
        "is_separate_tickets": bool(row.get("isFused")),
        "free_cancellation_until": iso_datetime(g(row, "voidWindowInfo", "timeStamp")),
        "slices": slices,
        "fare_brands": brands,
    }


def _filter_options(defaults):
    """filterDefaults -> the counts and lowest prices behind each filter."""
    defaults = as_dict(defaults)

    def option(item, value_key="value"):
        item = as_dict(item)
        price = item.get("minPrice") if item.get("minPrice") is not None else _first_number(item.get("secondaryLabel"))
        return {"value": clean(item.get(value_key)), "label": clean(item.get("primaryLabel")),
                "count": _num(item.get("count")), "price_from": _num(price)}
    airports = as_dict(g(defaults, "AIRPORTS", 0))
    return {
        "stops": [{"max_stops": {"0": 0, "1": 1}.get(str(item.get("value")), 2), "label": clean(item.get("primaryLabel")),
                   "count": _num(item.get("count")), "price_from": _first_number(item.get("secondaryLabel"))}
                  for item in map(as_dict, as_list(defaults.get("NUM_OF_STOPS")))],
        "airlines": [option(item) for item in as_list(defaults.get("AIRLINES"))],
        "departure_airports": [option(item) for item in as_list(airports.get("originAirports"))],
        "arrival_airports": [option(item) for item in as_list(airports.get("destinationAirports"))],
    }


def parse_flight_search(raw):
    """The raw airSearchResp object (None = no flights) -> {"trip_type",
    "total_count", "lowest_price", "nonstop_lowest_price", "filter_options",
    "results"}. With the recommended sort the site sets its top picks apart;
    they lead the results here, flagged."""
    raw = as_dict(raw)
    meta = as_dict(raw.get("listingsMetaData"))
    airlines = {clean(a.get("code")): clean(a.get("name")) for a in map(as_dict, as_list(raw.get("airline")))}
    results = []
    for is_pick, rows in ((True, raw.get("recommendedListings")), (False, raw.get("listings"))):
        for row in as_list(rows):
            parsed = parse_flight_row(row, airlines)
            results.append({**parsed, "is_recommended": is_pick})
    return {
        "trip_type": {"OW": "one_way", "RT": "round_trip"}.get(meta.get("tripType")),
        "total_count": _num(meta.get("totalFilteredItineraries")) or 0,
        "unfiltered_count": _num(meta.get("totalItineraries")) or 0,
        "window_start": _num(meta.get("lowerBound")),
        "lowest_price": _positive(meta.get("minimumListingPrice")),
        "nonstop_lowest_price": _positive(meta.get("nonStopPrice")),
        "filter_options": _filter_options(raw.get("filterDefaults")),
        "results": results,
    }


def parse_flight_details(raw):
    """The raw airPriceResponse object -> one fare: its flights, price
    parts, baggage, the fare brands of each flight and every other fare
    the same flights are sold at."""
    raw = as_dict(raw)
    airlines = {clean(a.get("code")): clean(a.get("name")) for a in map(as_dict, as_list(raw.get("airline")))}
    airports = {clean(a.get("code")): a for a in map(as_dict, as_list(raw.get("airport")))}
    slices = []
    for item in as_list(raw.get("slices")):
        parsed = _slice(item, airlines, airports)
        for end in (parsed["departure"], parsed["arrival"]):
            known = as_dict(airports.get(end["airport_code"]))
            end["latitude"] = _num(known.get("latitude"))
            end["longitude"] = _num(known.get("longitude"))
            end["utc_offset"] = clean(known.get("gmtTimeZoneOffset"))
        parsed["stops_text"] = clean(g(item, "displayText", "stopsText"))
        # e.g. "Arrives at a different airport (LGA)" on the way back
        parsed["notes"] = [text for text in (clean(g(item, "displayText", key)) for key in (
            "departureOpenJaw", "arrivalOpenJaw", "cabinClassDisclosureText")) if text]
        slices.append(parsed)
    info = as_dict(raw.get("fareBrandsInfo"))
    per_slice = {brand.get("key"): brand for item in map(as_dict, as_list(info.get("slices")))
                 for brand in map(as_dict, as_list(item.get("fareBrands")))}
    brand_names, brands = {}, []
    for brand in map(as_dict, as_list(info.get("fareBrandsByKey"))):
        shown = as_dict(per_slice.get(brand.get("key")))
        brand_names[brand.get("key")] = clean(brand.get("displayName") or brand.get("name"))
        brands.append({
            "name": clean(brand.get("displayName") or brand.get("name")),
            "airline": {"code": clean(brand.get("airline")), "name": airlines.get(clean(brand.get("airline")))},
            "tier": _num(brand.get("brandTier")),
            "slice_numbers": [n for n in as_list(brand.get("sliceIds")) if isinstance(n, int)],
            "is_default": bool(brand.get("defaultBrand")),
            "is_selected": bool(brand.get("isSelected")),
            "price_from": _num(g(brand, "totalUpsellDisplayPrice", "amount")),
            "price_difference": _num(g(shown, "pricing", "amountInFloat")),
            "legroom": clean(shown.get("legroom")),
            "extras": _extras(brand.get("ancillaries")),
        })
    options = []
    for option in map(as_dict, as_list(info.get("upsellOptions"))):
        reference = as_dict(option.get("fareFamilyReference"))
        price = _prices(option.get("price"))
        options.append({
            "token": clean(option.get("priceKey")),
            "fare_brands": [brand_names.get(reference[key]) for key in sorted(reference) if brand_names.get(reference[key])],
            "total_price": price["total"],
            "base_fare": price.get("base_fare"),
            "taxes_and_fees": price.get("taxes_and_fees"),
            "seats_available": _positive(option.get("seatsAvailable")),
            "change_policy": clean(g(option, "changeFeeInfo", "description")),
            "cabins": [{"segment": _num(c.get("segmentId")), "cabin_name": clean(c.get("cabinName")),
                        "origin": clean(c.get("origAirport")), "destination": clean(c.get("destAirport"))}
                       for c in map(as_dict, as_list(option.get("cabinClassBySegment")))],
        })
    baggage = []
    for entry in map(as_dict, as_list(g(raw, "baggage", "data"))):
        bags = []
        for group in map(as_dict, as_list(entry.get("baggageOptions"))):
            for bag in map(as_dict, as_list(group.get("bags"))):
                bags.append({
                    "type": (clean(group.get("type")) or "").lower() or None,
                    "name": clean(bag.get("name")),
                    "availability": (clean(bag.get("availability")) or "").lower() or None,
                    "cost": _num(bag.get("cost")),
                    "currency": clean(bag.get("currencyCode")),
                    "weight": clean(bag.get("weight")),
                    "dimensions": clean(bag.get("dimensions")),
                })
        baggage.append({
            "slice_number": _num(entry.get("sliceId")),
            "airline": {"code": clean(entry.get("airlineCode")), "name": clean(entry.get("airlineName"))},
            "policy_link": _absolute(entry.get("baggageInfoUrl")),
            "bags": bags,
        })
    return {
        "token": clean(raw.get("priceKey")),
        "trip_type": "round_trip" if len(slices) > 1 else "one_way",
        "price": _prices(raw.get("price")),
        "is_basic_economy": bool(raw.get("isBEC")),
        "is_separate_tickets": bool(raw.get("isFused")),
        "has_seat_selection": bool(raw.get("isSeatEligible")),
        "has_paid_bags": bool(raw.get("isPaidBaggageEligible")),
        "free_cancellation_until": iso_datetime(g(raw, "voidWindowInfo", "timeStamp")),
        "slices": slices,
        "baggage": baggage,
        "baggage_note": clean(g(raw, "baggage", "disclaimer")),
        "fare_brands": brands,
        "fare_options": options,
    }


def parse_flight_calendar(records):
    """The raw price guide records -> [{date, price, ...}], by date."""
    out = []
    for record in map(as_dict, as_list(records)):
        fare = as_dict(record.get("minimumFare"))
        times = as_dict(fare.get("commonAttributes"))
        stops = [as_dict(s).get("stops") for s in as_list(fare.get("listOfStops"))]
        cabin = clean(record.get("cabinClass"))
        for date in as_list(record.get("dates"))[:1]:
            out.append({
                "date": clean(date),
                "price": _num(fare.get("amtPerPax")),
                "currency": clean(fare.get("currency")),
                "airline_code": clean(fare.get("validatingCarrier")),
                "origin_airport": clean(g(record, "origins", 0, "airportCode")),
                "destination_airport": clean(g(record, "destinations", 0, "airportCode")),
                "stop_count": stops[0] if stops and isinstance(stops[0], int) else None,
                "departure_time": clean(g(times, "takeOffTimes", 0)),
                "arrival_time": clean(g(times, "landingTimes", 0)),
                "cabin_class": refs.CABIN_NAMES.get(cabin, (cabin or "").lower() or None),
                "is_private_fare": bool(fare.get("isPrivateFare")),
            })
    return sorted(out, key=lambda row: row["date"] or "")


# ---- cars ----------------------------------------------------------------------------

def _car_place(place):
    place = as_dict(place)
    if not place:
        return None
    return {
        "location_id": clean(place.get("locationId")),
        "name": clean(place.get("displayName")),
        "airport_code": clean(place.get("airportCode")),
        "counter_type": (clean(place.get("counterType")) or "").lower() or None,
        "counter_name": clean(place.get("counterDisplayName")),
        "counter_rating": _positive(place.get("counterRating")),
        "address": clean(place.get("line1")),
        # the return place carries only "Los Angeles, CA"
        "city": clean(place.get("city") or place.get("associatedCityName"))
        or (clean(place.get("cityName")) or "").split(",")[0].strip() or None,
        "state_code": clean(place.get("provinceCode")),
        "postal_code": clean(place.get("postalCode")),
        "country_code": clean(place.get("countryCode")),
        "country": clean(place.get("countryName")),
        "latitude": _coordinate(place.get("lat")),
        "longitude": _coordinate(place.get("lng")),
        "distance_miles": _num(place.get("distanceFromSearchLocation")),
    }


def _car_rate(rate):
    rate = as_dict(rate)
    cancellation = as_dict(rate.get("cancellationDetails"))
    return {
        "currency": clean(rate.get("currencyCode")),
        "total_price": _num(rate.get("totalPrice")),
        "original_total_price": _positive(rate.get("strikeTotalPrice")),
        "savings_percent": _positive(rate.get("savingsPercent")),
        "savings_total": _positive(rate.get("savingsPriceTotal")),
        "rate_plan": (clean(rate.get("ratePlan")) or "").lower() or None,
        "is_pay_now": bool(rate.get("isPrepay")),
        "is_free_cancellation": bool(rate.get("isFreeCancellation")),
        "is_cancellation_allowed": bool(rate.get("isCancellationAllowed")),
        "cancellation_policy": clean(cancellation.get("heading")),
        "cancellation_details": clean(cancellation.get("description")),
        "is_credit_card_required": bool(rate.get("isCreditCardRequired")),
        "extra_charge_per_mile": _num(g(rate, "rateDistance", "extraChargePerUnit")),
    }


def counter_ratings(raw):
    """{rental counter id: what renters say about it} from the answer's
    counterRatings: the overall score, and a line per subject (a score out
    of 10, or a text for the wait: "0-15 Minutes")."""
    block = as_dict(as_dict(raw).get("counterRatings"))
    labels = {item.get("ratingCategoryType"): clean(item.get("ratingLabel"))
              for item in map(as_dict, as_list(block.get("categories")))}
    out = {}
    for place in map(as_dict, as_list(block.get("partnerLocations"))):
        if not place.get("id"):
            continue
        out[place["id"]] = {
            "rating": _positive(place.get("averageRating")),
            "review_count": _positive(place.get("numberOfReviews")),
            "breakdown": [{"name": labels.get(line.get("ratingCategoryType"))
                           or (clean(line.get("ratingCategoryType")) or "").replace("_", " ").capitalize(),
                           "rating": _positive(line.get("rating")), "text": clean(line.get("text"))}
                          for line in map(as_dict, as_list(place.get("ratings")))
                          if line.get("rating") is not None or line.get("text")],
        }
    return out


def parse_car(vehicle, categories=None, counters=None):
    vehicle = as_dict(vehicle)
    features = as_dict(vehicle.get("vehicleFeatures"))
    partner = as_dict(vehicle.get("partner"))
    ratings = as_dict(vehicle.get("ratings"))
    host = as_dict(vehicle.get("peerToPeerHostAttributes"))
    is_shared = bool(vehicle.get("isPeerToPeer"))
    is_express = vehicle.get("dealType") == "express"
    rates = [_car_rate(rate) for rate in as_list(vehicle.get("rate"))]
    mileage = _positive(features.get("mileage"))
    pickup = _car_place(vehicle.get("pickupLocation"))
    if pickup:
        pickup["counter_reviews"] = (counters or {}).get(pickup["location_id"])
    return {
        "id": clean(vehicle.get("id")),
        "name": clean(vehicle.get("nameDisplay")),
        "example": clean(vehicle.get("exampleDisplay")),
        "deal_type": "peer_to_peer" if is_shared else "express" if is_express else "standard",
        "car_code": clean(vehicle.get("code")),
        "categories": [(categories or {}).get(code) or code for code in _text_list(vehicle.get("categoryIds"))],
        "is_exact_model": bool(vehicle.get("isExactMakeAndModel")),
        "image": _absolute(vehicle.get("imageUrl")),
        "company": {"code": clean(partner.get("code")), "name": clean(partner.get("name")),
                    "short_name": clean(partner.get("nameShort")), "logo": _absolute(partner.get("url"))}
        if partner.get("code") or partner.get("name") else None,
        # an Express Deal names the company only after booking: it is one of these
        "possible_companies": _labels(vehicle.get("expressLogos"), "name") if is_express else [],
        "rating": _positive(ratings.get("rating")) or (_positive(host.get("vehicleRating")) if is_shared else None),
        "review_count": _positive(ratings.get("numberOfReviews"))
        or (_positive(host.get("numberOfReviews")) if is_shared else None),
        "is_all_star_host": bool(host.get("allStarHost")) if is_shared else None,
        "seats": _positive(features.get("peopleCapacity")),
        "bags": _positive(features.get("bagCapacity")),
        "doors": first_int(clean(features.get("numberOfDoors"))),
        "fuel_type": (clean(features.get("fuelType")) or "").lower() or None,
        "has_air_conditioning": bool(features.get("isAC")),
        "is_unlimited_mileage": bool(features.get("isUnlimitedMileage")),
        "mileage_limit": mileage,
        "mileage_unit": (clean(features.get("mileageUnit")) or "").lower() or None if mileage else None,
        "inclusions": _text_list(features.get("inclusions")) + _text_list(features.get("promotionInclusions")),
        "highlights": _labels(vehicle.get("vehicleHighlights")),
        "pickup_service": clean(vehicle.get("preCheckInDisplay")),
        "pickup_service_details": clean(vehicle.get("preCheckInDescriptionDisplay")),
        "price_tier": clean(vehicle.get("priceFilterCategory")),
        "collection": clean(g(vehicle, "vehicleCollection", "label")),
        "cancellation_summary": clean(g(vehicle, "cancellationSummary", "heading")),
        "rental_days": _positive(vehicle.get("numRentalDays")),
        "pricing": rates[0] if rates else None,
        "other_rates": rates[1:],
        "pickup": pickup,
        # the return place arrives without an address, a rating or a distance
        "dropoff": {key: value for key, value in (_car_place(vehicle.get("returnLocation")) or {}).items()
                    if key in ("location_id", "name", "airport_code", "counter_type", "counter_name", "city",
                               "state_code", "latitude", "longitude")} or None,
    }


def car_categories(raw):
    """{the site's category id: its label} from the car type filter ("economy004" -> "Economy")."""
    out = {}
    for item in map(as_dict, as_list(as_dict(raw).get("filters"))):
        if item.get("id") in ("carTypeFilter", "carSizeFilter"):
            for option in map(as_dict, as_list(item.get("filterItems"))):
                if option.get("id") and clean(option.get("label")):
                    out.setdefault(option["id"], clean(option["label"]))
    return out


def parse_car_search(raw):
    """The raw rcSearch object -> {"is_one_way", "results"}: every car once,
    in the site's order."""
    raw = as_dict(raw)
    categories = car_categories(raw)
    counters = counter_ratings(raw)
    best, order = {}, []
    for vehicle in map(as_dict, as_list(raw.get("vehicles"))):
        key = vehicle.get("id")
        if key not in best:
            order.append(key)
            best[key] = vehicle
        elif len(as_list(vehicle.get("rate"))) > len(as_list(best[key].get("rate"))):
            best[key] = vehicle
    return {
        "is_one_way": bool(raw.get("isOneWay")),
        "results": [parse_car(best[key], categories, counters) for key in order],
    }


def parse_car_companies(raw):
    """The raw partners answer -> [rental company]."""
    out = []
    for partner in map(as_dict, as_list(g(raw, "partners", "partners"))):
        images = as_dict(partner.get("images"))
        logo = images.get("SIZE384X192") or images.get("SIZE192X96") or next(iter(images.values()), None)
        out.append({
            "code": clean(partner.get("partnerCode")),
            "name": clean(partner.get("partnerNameShort")) or clean(partner.get("partnerName")),
            "legal_name": clean(partner.get("partnerName")),
            "phone": clean(partner.get("phoneNumber")),
            "logo": _absolute(logo),
            "is_active": bool(partner.get("active")),
            "is_peer_to_peer": bool(partner.get("peerToPeerParticipant")),
            "discount_fields": [text for text in (plain(v) for v in as_dict(partner.get("partnerPrograms")).values())
                                if text],
            "created_date": iso_day(partner.get("creationDate")),
            "updated_date": iso_day(partner.get("modificationDate")),
        })
    return out
