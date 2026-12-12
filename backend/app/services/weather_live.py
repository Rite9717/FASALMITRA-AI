"""Live Open-Meteo forecast fetcher for Kolar tomato postharvest & wait-horizon checks."""

from __future__ import annotations

import datetime as dt
import time
from typing import Any
from zoneinfo import ZoneInfo

import httpx

IST = ZoneInfo("Asia/Kolkata")
KOLAR_LAT = 13.1367
KOLAR_LON = 78.1292
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Median Kolar weather from historical Open-Meteo archive (used cleanly if offline/sandboxed)
FALLBACK_DAILY_WEATHER: dict[str, object] = {
    "temp_mean_c": 23.5,
    "temp_max_c": 27.5,
    "temp_min_c": 18.5,
    "humidity_pct": 70.0,
    "precip_mm": 0.1,
}

_CACHE_TTL_SECONDS = 1800
_WEATHER_CACHE: dict[tuple[float, float], tuple[float, list[dict[str, Any]]]] = {}


def fetch_kolar_weather_horizon(
    *,
    latitude: float = KOLAR_LAT,
    longitude: float = KOLAR_LON,
    days: int = 4,
    timeout_s: float = 4.0,
) -> tuple[str, list[dict[str, Any]]]:
    """Return (weather_source, list of daily dicts for D+0..D+3) with safe offline fallback."""
    cache_key = (round(latitude, 3), round(longitude, 3))
    now = time.monotonic()
    cached = _WEATHER_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS and len(cached[1]) >= days:
        return "open_meteo_live", cached[1]

    try:
        with httpx.Client(timeout=timeout_s) as client:
            resp = client.get(
                OPEN_METEO_FORECAST_URL,
                params={
                    "latitude": latitude,
                    "longitude": longitude,
                    "daily": "temperature_2m_max,temperature_2m_min,temperature_2m_mean,relative_humidity_2m_mean,precipitation_sum",
                    "forecast_days": max(4, days),
                    "timezone": "Asia/Kolkata",
                },
            )
            resp.raise_for_status()
            payload = resp.json()
        daily = payload.get("daily", {})
        times = daily.get("time") or []
        tmax = daily.get("temperature_2m_max") or []
        tmin = daily.get("temperature_2m_min") or []
        tmean = daily.get("temperature_2m_mean") or []
        rh = daily.get("relative_humidity_2m_mean") or []
        rain = daily.get("precipitation_sum") or []

        parsed: list[dict[str, Any]] = []
        for idx, day_str in enumerate(times):
            hi = float(tmax[idx]) if idx < len(tmax) and tmax[idx] is not None else 27.5
            lo = float(tmin[idx]) if idx < len(tmin) and tmin[idx] is not None else 18.5
            mean_val = (
                float(tmean[idx])
                if idx < len(tmean) and tmean[idx] is not None
                else round((hi + lo) / 2.0, 2)
            )
            parsed.append(
                {
                    "date": str(day_str),
                    "temp_mean_c": round(mean_val, 2),
                    "temp_max_c": round(hi, 2),
                    "temp_min_c": round(lo, 2),
                    "humidity_pct": round(
                        float(rh[idx]) if idx < len(rh) and rh[idx] is not None else 70.0,
                        1,
                    ),
                    "precip_mm": round(
                        float(rain[idx]) if idx < len(rain) and rain[idx] is not None else 0.0,
                        2,
                    ),
                }
            )
        if parsed:
            _WEATHER_CACHE[cache_key] = (now, parsed)
            return "open_meteo_live", parsed
    except Exception:
        pass

    today = dt.datetime.now(tz=IST).date()
    fallback_list = [
        {
            "date": str(today + dt.timedelta(days=offset)),
            **FALLBACK_DAILY_WEATHER,
        }
        for offset in range(max(4, days))
    ]
    return "historical_kolar_median_fallback", fallback_list


def holding_window_weather(days: list[dict[str, Any]], wait_days: int) -> dict[str, float]:
    """Aggregate the forecast over the whole holding window D+0 .. D+wait_days.

    A lot that is held for N days is exposed to every day of the window, not only the last one.
    Temperature and humidity are averaged; rainfall uses the wettest day so the single-day
    thresholds used when the ripening classifier was calibrated keep their meaning.

    The ripening training script calls this same function, so training and serving see
    identical weather features.
    """
    if not days:
        raise ValueError("holding_window_weather needs at least one forecast day")
    last_idx = min(max(int(wait_days), 0), len(days) - 1)
    window = days[: last_idx + 1]
    n = float(len(window))
    return {
        "ambient_temp_c": sum(float(d["temp_mean_c"]) for d in window) / n,
        "ambient_humidity_pct": sum(float(d["humidity_pct"]) for d in window) / n,
        "precip_mm": max(float(d["precip_mm"]) for d in window),
    }
