"""Opt-in real AI/catalog smoke evidence. Uses network and Codex allowance."""
import argparse
import json
from datetime import datetime, timezone
from src.web import dispatch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-live', action='store_true', help='Authorize real provider calls')
    args = parser.parse_args()
    if not args.run_live:
        parser.error('Pass --run-live to use network services and your Codex allowance.')
    cases = ['calm acoustic music for reading', 'fun exciting full of energy songs', 'happy music for a morning walk no metal']
    passed = 0
    for request in cases:
        payload = {'request': request, 'provider': 'codex', 'regional_mode': 'global',
                   'context': {'weather': 'clear', 'season': 'winter', 'time_of_day': 'morning'}}
        try:
            result = dispatch('/api/recommend', payload)
            songs = result.get('recommendations', [])
            checks = {'nonempty': bool(songs), 'catalog': result.get('catalog_source') == 'reccobeats',
                      'ai_planning': result.get('model_status', {}).get('planning') == 'codex',
                      'ai_ranking': result.get('model_status', {}).get('ranking') == 'codex'}
            passed += all(checks.values())
            row = {'captured_at': datetime.now(timezone.utc).isoformat(), 'input': payload,
                   'checks': checks, 'result': result}
        except Exception as exc:
            row = {'input': payload, 'checks': {'completed': False}, 'error': str(exc)}
        print(json.dumps(row, ensure_ascii=False), flush=True)
    print(json.dumps({'summary': {'passed': passed, 'total': len(cases),
        'scope': 'Live integration smoke checks; not listener satisfaction or geographic/language verification.'}}), flush=True)
    if passed != len(cases):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
