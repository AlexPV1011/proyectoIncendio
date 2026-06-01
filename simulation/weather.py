"""
weather.py — Integración con la API abierta Open-Meteo.

Obtiene datos meteorológicos actuales para una ciudad y los traduce
en sugerencias de parámetros p y f para el modelo Drossel–Schwabl.
"""

import requests


# URL base de geocodificación (Open-Meteo Geocoding API)
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
# URL base de datos meteorológicos
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

# Valores por defecto para p y f
DEFAULT_P = 0.05
DEFAULT_F = 0.001


def get_coordinates(city: str) -> tuple[float, float, str]:
    """
    Obtiene las coordenadas geográficas de una ciudad usando la API
    de geocodificación de Open-Meteo.

    Args:
        city: Nombre de la ciudad a buscar.

    Returns:
        Tupla (latitud, longitud, nombre_completo).

    Raises:
        ValueError: Si la ciudad no se encuentra.
        requests.RequestException: Si hay un error de red.
    """
    response = requests.get(
        GEOCODING_URL,
        params={"name": city, "count": 1, "language": "es", "format": "json"},
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()

    results = data.get("results")
    if not results:
        raise ValueError(f"Ciudad '{city}' no encontrada.")

    result = results[0]
    lat = result["latitude"]
    lon = result["longitude"]
    name = f"{result['name']}, {result.get('country', '')}"
    return lat, lon, name


def get_current_weather(lat: float, lon: float) -> dict:
    """
    Obtiene los datos meteorológicos actuales para unas coordenadas dadas.

    Args:
        lat: Latitud.
        lon: Longitud.

    Returns:
        Diccionario con las variables meteorológicas actuales:
        wind_speed_10m (km/h), relative_humidity_2m (%), temperature_2m (°C).

    Raises:
        requests.RequestException: Si hay un error de red.
    """
    response = requests.get(
        WEATHER_URL,
        params={
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
            "wind_speed_unit": "kmh",
            "forecast_days": 1,
        },
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()
    return data.get("current", {})


def weather_to_params(weather: dict) -> tuple[float, float, dict]:
    """
    Traduce los datos meteorológicos a parámetros p y f del modelo.

    Lógica de ajuste:
      - Viento fuerte (> 30 km/h)    → p disminuye (los árboles caen).
      - Humedad alta (> 70 %)         → p aumenta (mejor crecimiento)
                                         y f aumenta (más tormentas).
      - Temperatura alta (> 35 °C)    → f aumenta (más tormentas).

    Args:
        weather: Diccionario de variables actuales (de get_current_weather).

    Returns:
        Tupla (p, f, reasoning) donde reasoning explica los ajustes aplicados.
    """
    wind_speed = weather.get("wind_speed_10m", 0)
    humidity = weather.get("relative_humidity_2m", 50)
    temperature = weather.get("temperature_2m", 20)

    p = DEFAULT_P
    f = DEFAULT_F
    reasons = []

    # Ajuste por viento
    if wind_speed > 30:
        p *= 0.6
        reasons.append(f"Viento fuerte ({wind_speed:.1f} km/h): p reducida (árboles caen).")

    # Ajuste por humedad
    if humidity > 70:
        p *= 1.4
        f *= 1.5
        reasons.append(f"Humedad alta ({humidity:.0f}%): p y f aumentadas (más crecimiento y tormentas).")

    # Ajuste por temperatura
    if temperature > 35:
        f *= 2.0
        reasons.append(f"Temperatura alta ({temperature:.1f}°C): f aumentada (más rayos).")

    # Limitar a rangos razonables
    p = round(min(max(p, 0.001), 0.2), 5)
    f = round(min(max(f, 0.0001), 0.05), 6)

    reasoning = {
        "applied_rules": reasons if reasons else ["Sin condiciones extremas: valores por defecto."],
        "wind_speed_kmh": wind_speed,
        "humidity_pct": humidity,
        "temperature_c": temperature,
    }

    return p, f, reasoning


def suggest_params(city: str) -> dict:
    """
    Punto de entrada principal: dada una ciudad, devuelve p, f sugeridos
    junto con los datos meteorológicos y el razonamiento aplicado.

    Args:
        city: Nombre de la ciudad.

    Returns:
        Diccionario con 'p', 'f', 'city', 'weather' y 'reasoning'.

    Raises:
        ValueError: Si la ciudad no se encuentra.
        requests.RequestException: Si hay un error de red.
    """
    lat, lon, full_name = get_coordinates(city)
    weather = get_current_weather(lat, lon)
    p, f, reasoning = weather_to_params(weather)

    return {
        "city": full_name,
        "latitude": lat,
        "longitude": lon,
        "p": p,
        "f": f,
        "weather": {
            "temperature_c": weather.get("temperature_2m"),
            "humidity_pct": weather.get("relative_humidity_2m"),
            "wind_speed_kmh": weather.get("wind_speed_10m"),
        },
        "reasoning": reasoning,
    }
