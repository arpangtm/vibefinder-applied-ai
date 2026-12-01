"""Evaluate the current prepared catalog reproducibly; no external services."""
from datetime import datetime, timezone
import json
from src import demo

NOW = datetime(2026, 12, 1, 18, tzinfo=timezone.utc)


def main():
    results = []
    outputs = {}
    cases = [
        ('nepal_calm', {'location': 'Kathmandu', 'request': 'calm acoustic music'}),
        ('japan_energy', {'location': 'Tokyo', 'request': 'fun exciting full of energy songs'}),
        ('language_override', {'location': 'Berlin', 'request': 'happy energetic music', 'language': 'hi'}),
        ('calm_global', {'location': 'Tokyo', 'request': 'calm acoustic music', 'language': 'any'}),
        ('energy_global', {'location': 'Tokyo', 'request': 'fun exciting full of energy songs', 'language': 'any'}),
        ('exclusions', {'location': 'Mumbai', 'request': 'top 3 calm music no rock', 'language': 'any'}),
    ]
    for name, payload in cases:
        result = demo.recommend(payload, NOW)
        repeated = demo.recommend(payload, NOW)
        songs = result['recommendations']
        outputs[name] = result
        checks = [bool(songs), result['external_requests'] == 0,
                  [s['id'] for s in songs] == [s['id'] for s in repeated['recommendations']]]
        if name == 'nepal_calm':
            checks.append(sum(s['language'] == 'ne' for s in songs) == 3)
        if name == 'japan_energy':
            checks.append(sum(s['language'] == 'ja' for s in songs) == 3)
        if name == 'language_override':
            checks.append(all(s['language'] == 'hi' for s in songs))
        if name == 'exclusions':
            checks.extend([len(songs) == 3, all('rock' not in s['demo_tags'] for s in songs)])
        row = {'case': name, 'input': payload, 'pass': all(checks),
               'provider': result['provider'], 'weather_live': result['surroundings']['weather_live'],
               'top': [{'title': s['title'], 'artist': s['artist'], 'language': s['language'],
                        'energy': s['audio_features'].get('energy')} for s in songs]}
        results.append(row)
        print(json.dumps(row, ensure_ascii=False))
    mean = lambda name: sum(s['audio_features']['energy'] for s in outputs[name]['recommendations']) / 5
    separation = mean('energy_global') > mean('calm_global')
    results.append({'case': 'energy_separation', 'pass': separation})
    print(json.dumps({'case': 'energy_separation', 'pass': separation,
                      'calm_mean': round(mean('calm_global'), 3), 'energy_mean': round(mean('energy_global'), 3)}))
    for name, payload in [('unsupported_city', {'location': 'Sydney'}),
                          ('invalid_language', {'language': 'not-a-language'}),
                          ('invalid_mode', {'search_mode': 'invalid'})]:
        try:
            demo.recommend(payload, NOW)
            row = {'case': name, 'pass': False, 'input': payload, 'error': 'Input incorrectly accepted'}
        except ValueError as exc:
            row = {'case': name, 'pass': True, 'input': payload, 'error': str(exc)}
        results.append(row)
        print(json.dumps(row))
    passed = sum(r['pass'] for r in results)
    print(f'SUMMARY: {passed}/{len(results)} passed; current 447-track prepared catalog; fixed clock {NOW.isoformat()}; zero external requests.')
    if passed != len(results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
