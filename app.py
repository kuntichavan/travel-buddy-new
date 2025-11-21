# app.py
import os, json, time
from flask import Flask, request, jsonify
import requests
from datetime import datetime, time as dtime
from dotenv import load_dotenv
load_dotenv()  # This loads environment variables from .env automatically


# Timezone support
try:
    from zoneinfo import ZoneInfo
    IST = ZoneInfo("Asia/Kolkata")
    UTC = ZoneInfo("UTC")
except Exception:
    import pytz
    IST = pytz.timezone("Asia/Kolkata")
    UTC = pytz.utc

app = Flask(__name__, static_folder="static", static_url_path="/static")

# Load city codes
CITY_CODES = {}
try:
    with open("city_codes.json", "r", encoding="utf-8") as f:
        CITY_CODES = json.load(f)
except Exception as e:
    print("Warning: city_codes.json not loaded:", e)

def get_city_code(name):
    if not name: return None
    return CITY_CODES.get(name.strip().lower())

# Environment keys
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "")
AMADUS_CLIENT_ID = os.getenv("AMADUES_CLIENT_ID", "")
AMADUS_CLIENT_SECRET = os.getenv("AMADUES_CLIENT_SECRET", "")
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")
DIALOGFLOW_PROJECT_ID = os.getenv("DIALOGFLOW_PROJECT_ID", "")
DIALOGFLOW_SA_JSON = os.getenv("DIALOGFLOW_SA_JSON", "")

# Dialogflow Service Account
DF_SA_PATH = "/tmp/dialogflow_service_account.json"
if DIALOGFLOW_SA_JSON:
    try:
        sa = json.loads(DIALOGFLOW_SA_JSON)
        with open(DF_SA_PATH, "w", encoding="utf-8") as f:
            json.dump(sa, f)
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = DF_SA_PATH
        print("Dialogflow SA written to", DF_SA_PATH)
    except Exception as e:
        print("Failed to write Dialogflow SA JSON:", e)

# Amadeus token caching
_amadeus_token = None
_amadeus_exp = 0
def get_amadeus_token():
    global _amadeus_token, _amadeus_exp
    if _amadeus_token and _amadeus_exp > time.time() + 30:
        return _amadeus_token
    if not AMADUS_CLIENT_ID or not AMADUS_CLIENT_SECRET:
        return None
    url = "https://test.api.amadeus.com/v1/security/oauth2/token"
    payload = {"grant_type": "client_credentials", "client_id": AMADUS_CLIENT_ID, "client_secret": AMADUS_CLIENT_SECRET}
    headers = {"Content-Type":"application/x-www-form-urlencoded"}
    r = requests.post(url, data=payload, headers=headers, timeout=10)
    if r.status_code==200:
        j = r.json()
        _amadeus_token = j.get("access_token")
        _amadeus_exp = time.time() + j.get("expires_in", 1800)
        return _amadeus_token
    return None

# Amadeus flights
def amadeus_flights(origin, dest, date, adults=1):
    token = get_amadeus_token()
    if not token: return None, "Amadeus credentials missing"
    url = "https://test.api.amadeus.com/v2/shopping/flight-offers"
    params = {"originLocationCode": origin, "destinationLocationCode": dest, "departureDate": date, "adults": adults, "max":3}
    headers = {"Authorization": f"Bearer {token}"}
    r = requests.get(url, params=params, headers=headers, timeout=10)
    if r.status_code==200: return r.json(), None
    return None, f"Amadeus error {r.status_code}"

# Amadeus hotels
def amadeus_hotels(city_code, checkin, checkout):
    token = get_amadeus_token()
    if not token: return None, "Amadeus credentials missing"
    url = "https://test.api.amadeus.com/v1/shopping/hotel-offers"
    params = {"cityCode": city_code, "checkInDate": checkin, "checkOutDate": checkout, "page[limit]":3}
    headers = {"Authorization": f"Bearer {token}"}
    r = requests.get(url, params=params, headers=headers, timeout=10)
    if r.status_code==200: return r.json(), None
    return None, f"Amadeus hotels error {r.status_code}"

# Google directions
def google_directions(origin, destination, mode="driving"):
    if not GOOGLE_MAPS_API_KEY: return None, "Google Maps API key missing"
    url = "https://maps.googleapis.com/maps/api/directions/json"
    params = {"origin": origin, "destination": destination, "mode":mode, "key": GOOGLE_MAPS_API_KEY}
    r = requests.get(url, params=params, timeout=10)
    if r.status_code!=200: return None, f"Google Directions error {r.status_code}"
    j = r.json()
    if j.get("status")!="OK" or not j.get("routes"): return None, "No routes found"
    leg = j["routes"][0]["legs"][0]
    return {"distance": leg["distance"]["text"], "duration": leg["duration"]["text"]}, None

# Weather
def current_weather(city):
    if not OPENWEATHER_API_KEY: return None, "OpenWeatherMap key missing"
    url = "https://api.openweathermap.org/data/2.5/weather"
    params = {"q": city, "appid": OPENWEATHER_API_KEY, "units": "metric"}
    r = requests.get(url, params=params, timeout=10)
    if r.status_code!=200: return None, f"Weather API {r.status_code}"
    return r.json(), None

# Parse Dialogflow datetime to IST
def parse_to_ist(val):
    if not val: return None
    s = val
    if s.endswith("Z"): s = s[:-1] + "+00:00"
    if len(s)==10 and s.count("-")==2:
        dt = datetime.fromisoformat(s)
        try:
            return datetime.combine(dt.date(), dtime(0,0)).replace(tzinfo=IST)
        except Exception:
            return IST.localize(datetime.combine(dt.date(), dtime(0,0)))
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        try: dt = dt.replace(tzinfo=UTC)
        except Exception: dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(IST)

def text_response(txt):
    return {"fulfillmentMessages": [{"text": {"text": [txt]}}]}

@app.route("/", methods=["GET"])
def home():
    return "✅ Travel Buddy Webhook running", 200

@app.route("/webhook", methods=["POST"])
def webhook():
    req = request.get_json(force=True, silent=True)
    print("INCOMING:", json.dumps(req)[:2000])
    query = req.get("queryResult", {})
    intent = query.get("intent", {}).get("displayName", "")
    params = query.get("parameters", {}) or {}

    # Weather
    if intent == "Check_Weather":
        city = params.get("city")
        if not city: return jsonify(text_response("Which city?"))
        weather, err = current_weather(city)
        if err: return jsonify(text_response(err))
        desc = weather["weather"][0]["description"].capitalize()
        temp = weather["main"]["temp"]; feels = weather["main"]["feels_like"]; hum = weather["main"]["humidity"]
        return jsonify(text_response(f"🌤 Weather in {city}: {temp}°C (feels like {feels}°C), {desc}. Humidity {hum}%."))

    # Flight
    if intent == "Book_Flight":
        origin = params.get("source") or params.get("origin") or params.get("departure")
        destination = params.get("destination")
        date_raw = (params.get("date") or "").split("T")[0]
        if not origin or not destination or not date_raw:
            return jsonify(text_response("Please provide origin, destination and date."))
        origin_code = get_city_code(origin) or origin.upper()
        dest_code = get_city_code(destination) or destination.upper()
        flights, ferr = amadeus_flights(origin_code, dest_code, date_raw)
        if ferr: return jsonify(text_response(f"Flight search failed: {ferr}"))
        offers = flights.get("data", [])[:3]
        if not offers: return jsonify(text_response("No flights found."))
        txt = f"✈️ Flights {origin}->{destination} on {date_raw}:\n"
        for o in offers:
            price = o.get("price", {}).get("total", "N/A")
            duration = o.get("itineraries", [{}])[0].get("duration", "")
            carrier = (o.get("validatingAirlineCodes") or [""])[0]
            txt += f"- {carrier or 'Airline'} • {price} • {duration}\n"
        return jsonify(text_response(txt))

    # Hotel
    if intent == "Book_Hotel":
        city = params.get("city")
        checkin = (params.get("checkin_date") or "").split("T")[0]
        checkout = (params.get("checkout_date") or "").split("T")[0]
        if not city or not checkin or not checkout: return jsonify(text_response("Please provide city and dates."))
        code = get_city_code(city)
        if not code:
            return jsonify(text_response("Cannot find city code for hotels."))
        hotels, herr = amadeus_hotels(code, checkin, checkout)
        if herr: return jsonify(text_response(f"Hotel search failed: {herr}"))
        offers = hotels.get("data", [])[:3]
        t = f"Hotels in {city} ({checkin}->{checkout}):\n"
        for o in offers:
            name = o.get("hotel", {}).get("name","Hotel")
            price = o.get("offers", [{}])[0].get("price", {}).get("total","N/A")
            t += f"🏨 {name} — {price}\n"
        return jsonify(text_response(t))

    # Smart Travel Packages
    if intent == "Smart_Packaging":
        origin = params.get("source") or params.get("origin") or params.get("departure")
        dest = params.get("destination") or params.get("city")
        checkin = (params.get("checkin_date") or "").split("T")[0] if params.get("checkin_date") else None
        checkout = (params.get("checkout_date") or "").split("T")[0] if params.get("checkout_date") else None
        adults = params.get("adults") or 1

        missing = []
        if not origin: missing.append("origin city")
        if not dest: missing.append("destination city")
        if not checkin: missing.append("check-in date")
        if not checkout: missing.append("check-out date")
        if missing:
            return jsonify(text_response(f"Please provide: {', '.join(missing)}"))

        origin_code = get_city_code(origin)
        dest_code = get_city_code(dest)
        if not origin_code or not dest_code:
            return jsonify(text_response("Cannot find airport codes for these cities."))

        flights, ferr = amadeus_flights(origin_code, dest_code, checkin, adults)
        flight_info = ["No flights found."] if ferr or not flights.get("data") else [
            f"✈️ {(f.get('validatingAirlineCodes') or ['Airline'])[0]}: {f['price']['total']} • {f['itineraries'][0]['duration']}" 
            for f in flights.get("data")[:3]
        ]

        hotels, herr = amadeus_hotels(dest_code, checkin, checkout)
        hotel_info = ["No hotels found."] if herr or not hotels.get("data") else [
            f"🏨 {h['hotel']['name']} — {h['offers'][0]['price']['total']}" 
            for h in hotels.get("data")[:3]
        ]

        txt = f"Smart travel package for {dest} ({checkin} → {checkout}):\n\nFlights:\n"
        txt += "\n".join(flight_info)
        txt += "\n\nHotels:\n" + "\n".join(hotel_info)
        txt += "\n\nPlease proceed with booking for real-time availability."
        return jsonify(text_response(txt))

    # AR Preview
    if intent == "AR_Preview":
        place = params.get("place")
        if not place: return jsonify(text_response("Please tell me which place to preview in AR."))
        links = {"taj mahal":"https://yourcdn.com/ar/tajmahal.glb","goa":"https://yourcdn.com/ar/goabeach.glb"}
        link = links.get(place.lower())
        return jsonify(text_response(f"Open AR preview: {link}" if link else f"AR preview for {place} not available."))

    # Trip Guidance
    if intent == "Trip_Guidance":
        dest = params.get("destination")
        if not dest: return jsonify(text_response("Please provide the destination to get guidance."))
        suggestions = [
            f"📌 Best time to visit {dest}.",
            f"🚌 Suggested transport options in {dest}.",
            f"🍴 Try local cuisine at {dest}.",
            f"🏨 Book hotels close to attractions."
        ]
        return jsonify(text_response("\n".join(suggestions)))

    return jsonify(text_response("Sorry, I don't have an answer for that yet."))

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
