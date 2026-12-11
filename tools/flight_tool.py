import os
import re
import certifi
import airportsdata
from fastapi import params
import pycountry
import requests
from dotenv import load_dotenv

load_dotenv()

os.environ["SSL_CERT_FILE"] = certifi.where()
os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()

API_KEY = os.getenv("AVIATIONSTACK_API_KEY")

DEFAULT_ORIGIN_DATA = os.getenv("DEFAULT_ORIGIN_DATA", "DAC")

BASE_URL = "http://api.aviationstack.com/v1/flights"    

AIRPORTS = airportsdata.load('IATA')  # Load IATA airport data


COUNTRY_ALIASES = {
    "USA": "United States",
    "UK": "United Kingdom",
    "UAE": "United Arab Emirates",
    "KSA": "Saudi Arabia",
    "South Korea": "Korea, Republic of",
    "North Korea": "Korea, Democratic People's Republic of",
    "Russia": "Russian Federation",
    "Iran": "Iran, Islamic Republic of",
    "Venezuela": "Venezuela, Bolivarian Republic of",
    "Bolivia": "Bolivia, Plurinational State of",
    "Moldova": "Moldova, Republic of",
    "Syria": "Syrian Arab Republic",
    "Tanzania": "Tanzania, United Republic of",
    "Laos": "Lao People's Democratic Republic",
    "Brunei": "Brunei Darussalam",
    "Czech Republic": "Czechia",
    "Slovakia": "Slovak Republic",
    "Ivory Coast": "Côte d'Ivoire",
    "Cape Verde": "Cabo Verde",
    "East Timor": "Timor-Leste",
    "Swaziland": "Eswatini",
    "Micronesia": "Micronesia, Federated States of",
    "Palestine": "Palestine, State of",
    "Saint Kitts and Nevis": "Saint Kitts and Nevis",
    "Saint Lucia": "Saint Lucia",
}   

COUNTRY_MAIN_AIRPORT = {
    "United States": "JFK",
    "United Kingdom": "LHR",
    "United Arab Emirates": "DXB",
    "Saudi Arabia": "RUH",
    "Korea, Republic of": "ICN",
    "Korea, Democratic People's Republic of": "FNJ",
    "Russian Federation": "SVO",
    "Iran, Islamic Republic of": "IKA",
    "Venezuela, Bolivarian Republic of": "CCS",
    "Bolivia, Plurinational State of": "VVI",
    "Moldova, Republic of": "KIV",
    "Syrian Arab Republic": "DAM",
    "Tanzania, United Republic of": "DAR",
    "Lao People's Democratic Republic": "VTE",
    "Brunei Darussalam": "BWN",
    "Czechia": "PRG",
    "Slovak Republic": "BTS",
    "Côte d'Ivoire": "ABJ",
    "Cabo Verde": "RAI",
    "Timor-Leste": "DIL",
    "Eswatini": "SHO",
    "Micronesia, Federated States of": "PNI",
    "Palestine, State of": "GZA",
    "Saint Kitts and Nevis": "SKB",
    "Saint Lucia": "UVF",
}

CITY_MAIN_AIRPORT = {
    "New York": "JFK",
    "London": "LHR",
    "Dubai": "DXB",
    "Riyadh": "RUH",
    "Seoul": "ICN",
    "Moscow": "SVO",
    "Tehran": "IKA",
    "Caracas": "CCS",
    "La Paz": "VVI",
    "Chisinau": "KIV",
    "Damascus": "DAM",
    "Dar es Salaam": "DAR",
    "Vientiane": "VTE",
    "Bandar Seri Begawan": "BWN",
    "Prague": "PRG",
    "Bratislava": "BTS",
    "Abidjan": "ABJ",
    "Praia": "RAI",
    "Dili": "DIL",
    "Mbabane": "SHO",
    "Palikir": "PNI",
    "Gaza": "GZA",
    "Basseterre": "SKB",
}

def clean_text(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r'[^a-zA-Z0-9\s]', '', text)
    text = re.sub(r'\s+', ' ', text)
    stop_words = [
        "flight", "flights", "ticket","tickets","trip","travel",
        "plan","complete","days","including","hotel",
        "hotels","sightseeing","under","budget","info","information"    
    ]
    words = [W for W in text.split() if W not in stop_words]
    return " ".join(words).strip()


def country_name_to_code(text: str):
    text = clean_text(text)

    if text in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[text]

    try:
        country = pycountry.countries.lookup(text)
        return country.alpha_2
    except LookupError:
        pass

    #Detect country name inside longer text
    for country in pycountry.countries:
        country_name = country.name.lower()
        if country_name in text:
            return country.alpha_2


    for alias, code in COUNTRY_ALIASES.items():
        if alias in text:
            return code
    return None        


def airport_country_matches(airport: dict, country_code: str) -> bool:
    airport_country = str(airport.get("country", "")).upper().strip()
    if airport_country == country_code:
        return True

    try:
        country = pycountry.countries.get(alpha_2=country_code)
        if country and airport_country.lower() == country.name.lower():
            return True
    except Exception:
        pass
    return False


def get_best_airport_for_country(country_code: str):
    preferred = COUNTRY_MAIN_AIRPORT.get(country_code)

    if preferred and preferred in AIRPORTS:
        return preferred

    candidates = []

    for data,airport in AIRPORTS.items():
        if not data:
            continue

        if airport_country_matches(airport, country_code):
            name = str(airport.get("name", "")).lower()
            city = str(airport.get("city", "")).lower()

            score = 0

            if "international" in name:
                score += 50
            if "intl" in name:
                score += 40
            if "capital" in name:
                score += 20
            if city:
                score +=5

            candidates.append((score, data))

    if not candidates:
        return None

    candidates.sort(reverse=True)
    return candidates[0][1]


def resolve_location_to_data(location: str):
    """
    converts country/city/airport/DATA into DATA code

    Examples:
    Bangladesh -> DAC
    Japan -> NRT
    Dhaka -> DAC
    Tokyo -> NRT
    DAC -> DAC
    """

    if not location:
        return None

    raw_location = location.strip()

    #Direct DATA Code
    if re.fullmatch(r"[A-Z]{3}", raw_location):
        code = raw_location.upper()
        if code in AIRPORTS:
            return code

    location_cleaned = clean_text(raw_location)

    if not location_cleaned:
        return None

    #city preferred airport
    if location_cleaned in CITY_MAIN_AIRPORT:
        return CITY_MAIN_AIRPORT[location_cleaned]

    #country preferred airport
    country_code = country_name_to_code(location_cleaned)
    if country_code:
        airport = get_best_airport_for_country(country_code)
        if airport:
            return airport

    #Exact city match from airport database
    city_matches = []
    for data, airport in AIRPORTS.items():
        city = str(airport.get("city", "")).lower().strip()
        name = str(airport.get("name", "")).lower().strip()

        score = 0

        if city == location_cleaned:
            score += 100
        elif location_cleaned in city:
            score += 70

        if location_cleaned in name:
            score += 50

        if "international" in name:
            score += 10

        if score > 0:
            city_matches.append((score, data))

    if city_matches:
        city_matches.sort(reverse=True)
        return city_matches[0][1]
    
    return None

def find_location_mentions(query: str):
   """
   Finds country or city names inside a natural language query

   """

   q = query.lower()
   mentions = []

   #Country aliases
   for alias in COUNTRY_ALIASES:
         if re.search(rf"\b{re.escape(alias)}\b", q):
              mentions.append(alias)

   #Country names from pycountry
   for country in pycountry.countries:
         name = country.name.lower()
         if len(name) >=4 and re.search(rf"\b{re.escape(name)}\b", q):
              mentions.append(name)

    #city names from our preferred city map
   for city in CITY_MAIN_AIRPORT:
        if re.search(rf"\b{re.escape(city)}\b", q):
            mentions.append(city)

    #Remove duplicate while keeping order
   unique_mentions = []
   for item in mentions:
        if item not in unique_mentions:
             unique_mentions.append(item)

   return unique_mentions

def parse_route(query: str):
    """
    Returns:
    dep_data, arr_data

    Can return:
    None, None  -> global live flights
    DAC, NRT    -> filtered route
    DAC, None   -> all flights from DAC
    None, NRT   -> all flights to NRT
    """

    q=query.strip()
    q_lower = q.lower()

    #Global / all-country query
    global_keywords = [""
    "all country",
    "all countries",
    "global_flight",
    "global flights",
    "all flight",
    "all flights",
    "worldwide flight",
    "worldwide flights",
    ]

    if any(keyword in q_lower for keyword in global_keywords):
        return None, None

    #Direct DATA code route: DAC to NRT
    codes = re.findall(r"\b([A-Z]{3})\b", q)
    if len(codes) >= 2:
        dep = codes[0].upper()
        arr = codes[1].upper()
        return dep, arr

    # Pattern: from X to Y
    match = re.search(
        r"\bfrom\s+(.+?)\s+\bto\s+(.+?)(?:\s+(?:on|for|under|including|with|in|at)\b|[.!?]|$)",
        q_lower,
    )

    if match:
        origin_text = match.group(1)
        dest_text = match.group(2)

        dep_data = resolve_location_to_data(origin_text)
        arr_data = resolve_location_to_data(dest_text)

        return dep_data, arr_data

    # Pattern: Y to X
    match = re.search(
        r"\bto\s+(.+?)\s+\bfrom\s+(.+?)(?:\s+(?:on|for|under|including|with|in|at)\b|[.!?]|$)",
        q_lower,
    )

    if match:
        dest_text = match.group(1)
        origin_text = match.group(2)

        dep_data = resolve_location_to_data(origin_text)
        arr_data = resolve_location_to_data(dest_text)

        return dep_data, arr_data

    # Pattern: flights from X
    match = re.search(r"\bfrom\s+(.+?)(?:[.!?]|$)", q_lower)

    if match:
        origin_text = match.group(1)
        dep_data = resolve_location_to_data(origin_text)
        return dep_data, None

    # Pattern: flights to X
    match = re.search(r"\bto\s+(.+?)(?:[.!?]|$)", q_lower)

    if match:
        dest_text = match.group(1)
        arr_data = resolve_location_to_data(dest_text)
        return None, arr_data

    #Fallback: find any country or city mentions
    mentions = find_location_mentions(q)

    if len(mentions) >= 2:
        dep_data = resolve_location_to_data(mentions[0])
        arr_data = resolve_location_to_data(mentions[1])
        return dep_data, arr_data

    if len(mentions) == 1:
        arr_data = resolve_location_to_data(mentions[0])
        return DEFAULT_ORIGIN_DATA, arr_data

    return None, None

def format_flight_info(flight: dict) -> str:
    airline = flight.get("airline", {}).get("name") or "Unknown Airline"
    flight_number = flight.get("flight", {}).get("data") or "Unknown Flight Number"
    status = flight.get("flight_status") or "Unknown Status"

    dep = flight.get("departure", {}) or {}
    arr = flight.get("arrival", {}) or {}

    dep_airport = dep.get("airport") or "unknown departure airport"
    dep_data = dep.get("data") or "Unknown"
    dep_terminal = dep.get("terminal") or "N/A"
    dep_gate = dep.get("gate") or "N/A"
    dep_scheduled = dep.get("scheduled") or "Unknown"
    dep_delay = dep.get("delay")
    dep_delay_text = f"{dep_delay} minutes" if dep_delay is not None else "N/A"

    arr_airport = arr.get("airport") or "Unknown arrival airport"
    arr_data = arr.get("data") or "Unknown"
    arr_terminal = arr.get("terminal") or "N/A"
    arr_gate = arr.get("gate") or "N/A"
    arr_scheduled = arr.get("scheduled") or "Unknown"
    arr_delay = arr.get("delay")
    arr_delay_text = f"{arr_delay} minutes" if arr_delay is not None else "N/A"

    return f"""
Airline: {airline}
Flight: {flight_number}
Status: {status}

Departure:
- Airport: {dep_airport}
- DATA: {dep_data}
- TERMINAL: {dep_terminal}
- GATE: {dep_gate}
- SCHEDULED: {dep_scheduled}
- Delay: {dep_delay_text}

Arrival:
- Airport: {arr_airport}
- DATA: {arr_data}
- TERMINAL: {arr_terminal}
- GATE: {arr_gate}
- SCHEDULED: {arr_scheduled}
- Delay: {arr_delay_text}
""".strip()

def search_flights(query: str, limit: int = 10):
    if not API_KEY:
        return (
            "Flight API error: AVIATIONSTACK_API_KEY is missing.\n"
            "please add this in your .env file:\n"
            "AVIATIONSTACK_API_KEY=your_api_key_here\n"
        )

    dep_iata, arr_iata = parse_route(query)

    params = {
        "access_key": API_KEY,
        "limit": min(limit, 100),
    }

    if dep_iata:
        params["dep_iata"] = dep_iata

    if arr_iata:
        params["arr_iata"] = arr_iata

    try:
        response = requests.get(BASE_URL, params=params, timeout=30)
        data = response.json()
    except requests.RequestException as e:
        return f"Flight API request failed: {e}"
    except ValueError:
        return "Flight API returned invalid JSON."

    if "error" in data:
        error = data["error"]
        return (
            "Flight API error: \n"
            f"Code: {error.get('code', 'Unknown')}\n"
            f"Message: {error.get('message', 'Unknown error')}"
        )
    flight_data = data.get("data", [])

    if not flight_data:
        route_text = ""

        if dep_iata and arr_iata:
            route_text = f" for route {dep_iata} to {arr_iata}"
        elif dep_iata:
            route_text = f" from {dep_iata}"
        elif arr_iata:
            route_text = f" to {arr_iata}"

        return (
            f"No live flight data found{route_text}.\n\n"
            "Note: Aviationstack API provides live/status flight data, not ticket prices. "
            "for actual fare prices, use a flight-pricing API such as Amadeus. "
        )

    route_info = "Global live flights"

    if dep_iata and arr_iata:
        route_info = f"Live flights from {dep_iata} to {arr_iata}"
    elif dep_iata:
        route_info = f"Live flights from {dep_iata}"
    elif arr_iata:
        route_info = f"Live flights to {arr_iata}"

    formatted_flights = [format_flight_info(flight) for flight in flight_data[:limit]]

    return f"{route_info}:\n\n" + "\n\n---\n\n".join(formatted_flights)


if __name__ == "__main__":
    print(search_flights("Plan a 7 days japan trip from Bangladesh"))
    print("\n" + "=" * 80 + "\n")
    print(search_flights("all country flight info"))
