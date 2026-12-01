"""Resolve optional locations and derive environmental context via Open-Meteo.

Only fixed public API hosts are contacted. Coordinates stay out of the planner
and request logs. In-memory weather cache expires after ten minutes.
"""
import json
import math
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from src.environment import Environment, season_for, time_for

_CACHE = {}
_COUNTRIES = {}
_COUNTRY_LOCK = threading.Lock()
_LAST_COUNTRY_REQUEST = 0.0
_LOCK = threading.Lock()


class WeatherUnavailable(RuntimeError):
    pass


def get_json(url):
    try:
        request = Request(url, headers={'User-Agent': 'VibeFinder-class-project/1.0'})
        with urlopen(request, timeout=10) as response:
            return json.load(response)
    except Exception as exc:
        raise WeatherUnavailable('Weather service is unavailable. Try again shortly.') from exc


def coordinate(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError('Invalid latitude or longitude.')
    return round(float(value), 2)


def resolve_location(payload, fetch=get_json, details=False):
    if not isinstance(payload, dict):
        raise ValueError('Expected a location object.')
    if 'latitude' in payload or 'longitude' in payload:
        result=(coordinate(payload.get('latitude'), -90, 90), coordinate(payload.get('longitude'), -180, 180), 'Your area')
        return (*result,None) if details else result
    name = payload.get('location')
    if not isinstance(name, str) or not 2 <= len(name.strip()) <= 120:
        raise ValueError('Enter a city, optionally with a country code, or numeric latitude and longitude.')
    parts = [p.strip() for p in name.split(',')]
    params = {'name': parts[0], 'count': 10, 'language': 'en', 'format': 'json'}
    if len(parts) > 1 and len(parts[-1]) == 2:
        params['countryCode'] = parts[-1].upper()
    data = fetch('https://geocoding-api.open-meteo.com/v1/search?' + urlencode(params))
    matches = data.get('results', [])
    if not matches:
        raise ValueError('Location not found. Try a city and two-letter country code, such as Chicago, US.')
    if len(parts) > 1:
        qualifiers = {p.casefold() for p in parts[1:]}
        preferred = [m for m in matches if qualifiers <= {str(m.get(k, '')).casefold() for k in ('country', 'country_code', 'admin1', 'admin2')}]
        if preferred:
            matches = preferred
    hit = matches[0]
    label = ', '.join(str(hit[k]) for k in ('name','admin1','country_code') if hit.get(k))
    result=(coordinate(hit['latitude'], -90, 90), coordinate(hit['longitude'], -180, 180), label)
    country=str(hit.get('country_code','')).upper()
    return (*result,country if len(country)==2 and country.isalpha() else None) if details else result


def weather_category(code):
    if code in (0,1): return 'clear'
    if code in (2,3,45,48): return 'cloudy'
    if code in (71,73,75,77,85,86): return 'snow'
    if code in (95,96,99): return 'storm'
    if code in (51,53,55,56,57,61,63,65,66,67,80,81,82): return 'rain'
    raise WeatherUnavailable('Weather service returned an unknown weather code.')


def context_from_weather(data, latitude, label, now=None):
    try:
        current = data.get('current')
        if current is None:
            legacy = data['current_weather']
            current = {'weather_code':legacy['weathercode'],
                       'temperature_2m':legacy['temperature'],'time':legacy['time']}
        offset = data['utc_offset_seconds']
        if not isinstance(offset, (int,float)) or not -50400 <= offset <= 50400:
            raise ValueError('Invalid time zone offset.')
        local = (now or datetime.now(timezone.utc)).astimezone(timezone(timedelta(seconds=offset)))
        context = Environment.from_dict({
            'weather': weather_category(current['weather_code']),
            'temperature_c': current['temperature_2m'],
            'time_of_day': time_for(local.hour),
            'season': season_for(local.month, latitude < 0),
        })
        return {'context': context.to_dict(), 'location': label,
                'timezone': data['timezone'], 'local_time': local.isoformat(timespec='minutes'),
                'observed_at': current['time'], 'source':'Open-Meteo',
                'season_method':'meteorological, adjusted for hemisphere'}
    except (KeyError, ValueError, TypeError) as exc:
        raise WeatherUnavailable('Weather service returned incomplete context.') from exc


def location_context(payload, fetch=None, now=None):
    fetcher = fetch or get_json
    latitude, longitude, label, country = resolve_location(payload, fetcher, details=True)
    key = (latitude, longitude)
    # Cache only weather observations; recalculate local time on every request.
    with _LOCK:
        cached = _CACHE.get(key) if fetch is None else None
    if cached and time.monotonic() - cached[0] < 600:
        data = cached[1]
    else:
        base = 'https://api.open-meteo.com/v1/forecast?'
        params = {'latitude':latitude, 'longitude':longitude, 'timezone':'auto'}
        try:
            data = fetcher(base + urlencode({**params, 'current':'temperature_2m,weather_code'}))
        except WeatherUnavailable:
            # The compact current-weather endpoint can remain available when
            # the multi-variable current endpoint is overloaded.
            data = fetcher(base + urlencode({**params, 'current_weather':'true'}))
        if fetch is None:
            with _LOCK:
                if len(_CACHE) >= 128: _CACHE.clear()
                _CACHE[key] = (time.monotonic(), data)
    result=context_from_weather(data, latitude, label, now)
    if country:
        result['region']={'country_code':country,'source':'Open-Meteo geocoding'}
    else:
        country=country_for_coordinates(latitude,longitude,fetcher)
        result['region']={'country_code':country,'source':'OpenStreetMap Nominatim' if country else 'unavailable'}
    return result


def country_for_coordinates(latitude,longitude,fetch=get_json):
    """Country-only reverse lookup; rounded coordinates, cached in memory.

    Nominatim's public service allows at most one request per second. The
    lock covers all app requests. Country lookup failure never hides weather.
    """
    global _LAST_COUNTRY_REQUEST
    key=(latitude,longitude)
    with _COUNTRY_LOCK:
        cached=_COUNTRIES.get(key)
        if cached and time.monotonic()-cached[0]<86400:return cached[1]
        delay=1.1-(time.monotonic()-_LAST_COUNTRY_REQUEST)
        if delay>0:time.sleep(delay)
        _LAST_COUNTRY_REQUEST=time.monotonic()
        try:
            data=fetch('https://nominatim.openstreetmap.org/reverse?'+urlencode({
                'lat':latitude,'lon':longitude,'format':'jsonv2','zoom':3,'addressdetails':1}))
            country=str(data.get('address',{}).get('country_code','')).upper()
            country=country if len(country)==2 and country.isascii() and country.isalpha() else None
        except (WeatherUnavailable,ValueError,TypeError,AttributeError):country=None
        if len(_COUNTRIES)>=128:_COUNTRIES.clear()
        _COUNTRIES[key]=(time.monotonic() if country else time.monotonic()-86100,country)
        return country
