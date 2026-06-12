import os

import requests
from dotenv import load_dotenv

load_dotenv()

RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY", "")
RAPIDAPI_HOST = os.getenv("RAPIDAPI_HOST", "meteostat.p.rapidapi.com")
BASE_URL = f"https://{RAPIDAPI_HOST}"

HEADERS = {
    "x-rapidapi-key": RAPIDAPI_KEY,
    "x-rapidapi-host": RAPIDAPI_HOST,
}

# Target cities with their coordinates and country codes
TARGET_CITIES: dict[str, dict] = {
    "Milan": {"lat": 45.4654, "lon": 9.1859, "country_code": "IT"},
    "Rome": {"lat": 41.9028, "lon": 12.4964, "country_code": "IT"},
}


def fetch_nearby_stations(
    lat: float,
    lon: float,
    radius: int = 50,
    limit: int = 10,
) -> list[dict]:
    """Return stations within `radius` km of the given coordinates."""
    url = f"{BASE_URL}/stations/nearby"
    params = {"lat": lat, "lon": lon, "radius": radius, "limit": limit}
    resp = requests.get(url, headers=HEADERS, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json().get("data", [])


def fetch_station_meta(station_id: str) -> dict | None:
    """Return full metadata for a single station, or None on error."""
    url = f"{BASE_URL}/stations/meta"
    params = {"id": station_id}
    resp = requests.get(url, headers=HEADERS, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json().get("data")


def get_stations_for_all_cities() -> list[dict]:
    """
    Fetch nearby stations for every target city.
    Each returned dict is the raw Meteostat station record augmented with
    '_city_name' and '_country_code' keys.
    """
    all_stations: list[dict] = []

    for city_name, coords in TARGET_CITIES.items():
        print(f"[fetch_stations] Looking up stations near {city_name} …")
        try:
            stations = fetch_nearby_stations(coords["lat"], coords["lon"])
        except requests.RequestException as exc:
            print(f"  WARNING: Could not fetch stations for {city_name}: {exc}")
            continue

        for s in stations:
            s["_city_name"] = city_name
            s["_country_code"] = coords["country_code"]

        all_stations.extend(stations)
        print(f"  Found {len(stations)} station(s).")

    return all_stations
