"""Use the scraper straight from Python, no server needed.

    python main.py

Each call validates its params with the same schema the API uses (so the
defaults apply) and returns the same JSON the API does, except that a list
keeps its `pagination` block instead of next / previous links. The results
are written to output/*.json.
"""
import json
import os

from priceline import api, schemas
from schema_fields import load_query

os.makedirs("output", exist_ok=True)


def run(schema_cls, impl, **params):
    data, error = load_query(schema_cls, {k: str(v) for k, v in params.items()})
    if error:
        raise ValueError(error)
    return impl(**data)


def save(name, data):
    path = os.path.join("output", name)
    with open(path, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"saved {path}")


if __name__ == "__main__":
    # the Bellagio's full profile: stars, address, description, 99 photos, amenities, policies
    save("hotels_details.json", run(schemas.HotelSchema, api.hotel_details, hotel='50564'))

    # places matching "las vegas": cities, landmarks, airports and hotels, with their ids
    save("locations_autocomplete.json", run(schemas.SuggestSchema, api.locations_autocomplete, query='las vegas'))

    # Las Vegas hotels with live prices for a one-night stay a month from today, 50 per page
    save("hotels_search.json", run(schemas.HotelSearchSchema, api.hotels_search, location='Las Vegas'))
