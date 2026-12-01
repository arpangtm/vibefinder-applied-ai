"""Optional context priors; explicit listener preferences always win.

Context is deliberately coarse. Never send coordinates to the planner or traces.
Weather/mood associations are editable design heuristics, not psychological facts.
"""
from dataclasses import dataclass, asdict
from typing import Optional

WEATHER = {
    'clear': {'energy': 0.65, 'valence': 0.75},
    'cloudy': {'energy': 0.45, 'likes_acoustic': True},
    'rain': {'energy': 0.35, 'likes_acoustic': True},
    'snow': {'energy': 0.30, 'likes_acoustic': True},
    'storm': {'energy': 0.35, 'likes_acoustic': True},
}
TIMES = {'morning': 0.55, 'afternoon': 0.65, 'evening': 0.45, 'night': 0.25}
SEASONS = {'spring': 0.60, 'summer': 0.70, 'autumn': 0.45, 'winter': 0.35}


def season_for(month: int, southern: bool = False) -> str:
    if not 1 <= month <= 12:
        raise ValueError('Month must be 1–12.')
    index = (month % 12) // 3
    if southern:
        index = (index + 2) % 4
    return ('winter', 'spring', 'summer', 'autumn')[index]


def time_for(hour: int) -> str:
    if not 0 <= hour <= 23:
        raise ValueError('Hour must be 0–23.')
    return 'morning' if 5 <= hour < 12 else 'afternoon' if 12 <= hour < 17 else 'evening' if 17 <= hour < 22 else 'night'


@dataclass(frozen=True)
class Environment:
    weather: Optional[str] = None
    season: Optional[str] = None
    time_of_day: Optional[str] = None
    temperature_c: Optional[float] = None

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValueError('Context must be an object.')
        values = {}
        for key, choices in (('weather', WEATHER), ('season', SEASONS), ('time_of_day', TIMES)):
            value = data.get(key)
            if value not in (None, ''):
                if not isinstance(value, str) or value not in choices:
                    raise ValueError(f'Invalid {key}.')
                values[key] = value
        temp = data.get('temperature_c')
        if temp is not None:
            if isinstance(temp, bool) or not isinstance(temp, (int, float)) or not -90 <= temp <= 60:
                raise ValueError('Temperature must be between -90 and 60 Celsius.')
            values['temperature_c'] = float(temp)
        return cls(**values)

    def defaults(self):
        profile, reasons, energies = {}, [], []
        if self.weather:
            hints = dict(WEATHER[self.weather])
            energies.append(hints.pop('energy'))
            profile.update(hints)
            reasons.append(f'{self.weather} weather')
        if self.time_of_day:
            energies.append(TIMES[self.time_of_day])
            reasons.append(self.time_of_day)
        if self.season:
            energies.append(SEASONS[self.season])
            reasons.append(self.season)
        if self.temperature_c is not None:
            energies.append(0.35 if self.temperature_c < 10 else 0.60 if self.temperature_c > 27 else 0.50)
            reasons.append(f'{self.temperature_c:g}°C')
        if energies:
            profile['energy'] = round(sum(energies) / len(energies), 3)
        return profile, reasons

    def to_dict(self):
        return {k: v for k, v in asdict(self).items() if v is not None}
