# 🚀 Priceline Scraper

Priceline Scraper is a **free and open-source** scraper that gets you **unlimited** detailed Priceline hotel, flight and rental car data for free.

## ✨ What Can I Get?

- 🏨 **Live prices for 4,000+ hotels across 8 big US cities** — stars, guest rating, address, photos, price per night, taxes, fees and total, Express Deals included
- ✈️ **300+ flights for one route on one day** — airlines, stops, times, flight numbers, fare brands, baggage fees and the full price breakdown
- 🚗 **800+ rental cars at LAX in one search** — car type, seats, company, total price, free cancellation, counter ratings, Turo cars and Express Deals included
- ⭐ **Up to 2,000 guest reviews per hotel** — scores, likes, dislikes and traveler type, plus every room rate and day-by-day price calendars

## 🏨 Example: A Full Priceline Hotel

```json
{
  "id": "50564",
  "name": "Bellagio by MGM",
  "link": "https://www.priceline.com/relax/at/50564",
  "star_rating": 5,
  "guest_rating": 8.4,
  "review_count": 5376,
  "review_scores": [{ "name": "Location", "score": 9.4 }, { "name": "Cleanliness", "score": 9 }],
  "description": "Set behind the famous Fountains of Bellagio, this luxury Las Vegas Strip hotel and casino offers multiple dining options and elegant rooms with marble private bathrooms. …",
  "brand": { "id": "31", "name": "MGM Resorts International" },
  "address": "3600 Las Vegas Boulevard South, Las Vegas, NV",
  "neighborhood": { "name": "The Strip - Central West" },
  "location": { "city_id": "3000015284", "city": "Las Vegas", "state_code": "NV", "latitude": 36.113999, "longitude": -115.173 },
  "review_summary": {
    "text": "Guests rave about the Bellagio's prime location, friendly staff, and exceptional cleanliness. …",
    "sections": [{ "title": "Guests Love", "text": "The central location offers breathtaking fountain views and the botanical conservatory. Comfortable king beds and pristine outdoor pools enhance the stay." }]
  },
  "amenities": ["Casino", "Outdoor pool", "Spa/sauna", "Golf course", "Room service"],
  "policies": [{ "type": "check_in", "name": "Check-in", "details": ["After 3:00 PM"] }],
  "image_count": 99,
  "images": [{ "link": "https://assets.pclncdn.com/bstatic/xdata/images/hotel/193378702.jpg?k=…", "caption": "The Bellagio hotel's facade is illuminated at dusk, featuring a large fountain display in the foreground." }]
}
```

*Trimmed for readability.*

## 🚀 Unlimited Free Priceline Data — Get It in 60 Seconds

1️⃣ Clone and install:
```bash
git clone https://github.com/omkarcloud/priceline-scraper
cd priceline-scraper
python -m pip install -r requirements.txt
```

2️⃣ Start the API:
```bash
python run.py
```

Priceline sits behind PerimeterX. On your own computer it just works, with no proxy.

Running it on a cloud server (AWS, Google Cloud, Azure)? Priceline refuses server addresses. Set `PRICELINE_PROXY=http://user:pass@host:port` to a datacenter proxy and keep going.

3️⃣ Get your first data:
```bash
curl "http://localhost:8000/hotels/details?hotel=50564"
```

```json
{
  "id": "50564",
  "name": "Bellagio by MGM",
  "link": "https://www.priceline.com/relax/at/50564",
  "star_rating": 5,
  "guest_rating": 8.4,
  "review_count": 5376,
  "address": "3600 Las Vegas Boulevard South, Las Vegas, NV",
  "brand": { "id": "31", "name": "MGM Resorts International", "chain": "MGM Resorts International" },
  "location": { "city": "Las Vegas", "state_code": "NV", "country": "United States", "latitude": 36.113999, "longitude": -115.173 },
  "amenities": ["Casino", "Outdoor pool", "Spa/sauna"],
  "policies": [
    { "type": "check_in", "name": "Check-in", "details": ["After 3:00 PM"] },
    { "type": "check_out", "name": "Check-out", "details": ["Before 11:00 AM"] }
  ],
  "image_count": 99
}
```

All 19 endpoints are now live at `http://localhost:8000`.

## 📚 Endpoints

19 endpoints cover hotels, flights and rental cars.

| Endpoint | Path | Returns |
|---|---|---|
| Hotel Details | `/hotels/details` | The whole hotel profile: photos, amenities, policies, review summary |
| Location Suggestions | `/locations/autocomplete` | City, landmark, airport and hotel ids for any place name |
| Search Hotels | `/hotels/search` | Every hotel of a place with live prices, filters and sorts |
| Hotel Rooms | `/hotels/rooms` | Every room and rate for your dates, taxes and fees included |
| Hotel Reviews | `/hotels/reviews` | Guest reviews with scores, traveler type, likes and dislikes |
| Similar Hotels | `/hotels/similar` | Hotels like this one, priced for your dates |
| Hotel Price Calendar | `/hotels/calendar` | Lowest, average and highest price per night, per star level |
| Airport Suggestions | `/airports/autocomplete` | Airport and city codes for any city name |
| Search One-Way / Round-Trip Flights | `/flights/search-one-way`, `/flights/search-round-trip` | Every flight of a day with fares, stops and fare brands |
| Returning Flights | `/flights/returning-flights` | The flights back for your departure, priced as a round trip |
| Flight Details | `/flights/details` | Price breakdown, baggage fees, fare brands and aircraft of one fare |
| Flight Price Calendar | `/flights/calendar` | The cheapest fare per day, 31 days at a time |
| Car Pick-Up Locations | `/cars/locations` | Airport, city and rental counter ids for any place |
| Search Rental Cars | `/cars/search` | Every rental car with prices, companies, Turo cars and Express Deals |
| Hotel Filters | `/hotels/filters` | Every filter of a hotel search with hotel counts |
| Rental Car Companies | `/cars/companies` | All 61 rental companies with codes, phones and logos |
| Nearby Cities / City Attractions | `/locations/nearby`, `/locations/attractions` | The city at a point, its neighbors and top attractions |


## 🔍 Exploring Parameters

The same API is published on RapidAPI, and its playground is the easiest place to try parameters and see raw responses. Once a request looks right, run it locally for **unlimited free** data.

1. [Subscribe to the free plan](https://rapidapi.com/OmkarCloud/api/best-priceline-scraper-free-1000-calls/pricing) — 1,000 calls/month, no credit card.
2. [Try the endpoints in the playground](https://rapidapi.com/OmkarCloud/api/best-priceline-scraper-free-1000-calls/playground) — every param is pre-filled, so you see real data in one click.
3. Copy the generated code and replace `https://best-priceline-scraper-free-1000-calls.p.rapidapi.com` with `http://localhost:8000`. It will now run against your local API.

```python
import requests

# generated by the playground, host swapped for the local API
response = requests.get(
    "http://localhost:8000/hotels/details",
    params={"hotel": "50564"},
)
print(response.json())
```

## 💬 Have Questions? We Have Answers.

You're a developer — we know how hard completing a project can be. So we offer full support: just message us and we'll reply ✅ with a solution within 1 working day.

[![Message Us on WhatsApp about Priceline Scraper](https://raw.githubusercontent.com/omkarcloud/assets/master/images/whatsapp-us.png)](https://www.omkar.cloud/l/priceline-scraper-github-whatsapp)

[![Ask Us by Email about Priceline Scraper](https://raw.githubusercontent.com/omkarcloud/assets/master/images/ask-on-email.png)](mailto:happy.to.help@omkar.cloud?subject=Help%20with%20Priceline%20Scraper%20API&body=I%20need%20help%20using%20the%20Priceline%20Scraper%20API.)

## ⚡ Popular Scrapers by Omkar Cloud

- [**Google Maps Scraper (3,100+ GitHub Stars)**](https://github.com/omkarcloud/google-maps-scraper) — type "dentists in New York", get every business as a ready-to-call lead list: phones, emails, websites & reviews. Up to 100K free leads/month.
- [**G2 Scraper**](https://www.omkar.cloud/tools/g2-scraper) — G2 product details, ratings & AI-found contacts
- [**Website Email Contact Scraper**](https://www.omkar.cloud/tools/website-email-contact-scraper) — emails, phones & socials from any website
- [**AliExpress Scraper**](https://www.omkar.cloud/tools/aliexpress-scraper-api) — live product details, SKU variants, stock & shipping
- [**Booking Scraper**](https://www.omkar.cloud/tools/booking-scraper) — Booking.com hotels: prices, ratings, rooms & amenities
- [**Etsy Scraper**](https://www.omkar.cloud/tools/etsy-scraper) — Etsy products: prices, discounts, shops & variations

## ⭐ Love It? [Star It ⭐!](https://github.com/omkarcloud/priceline-scraper)

Star the repo ⭐ and become my star hero!

It's just 1 click, but it means the world to me.

[![Star us on GitHub](https://raw.githubusercontent.com/omkarcloud/google-maps-scraper/master/screenshots/star-us.png)](https://github.com/omkarcloud/priceline-scraper)
