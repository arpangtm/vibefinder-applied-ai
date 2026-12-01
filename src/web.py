"""Loopback-only demo server. Run: python -m src.web."""
import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from src.agent import VibeFinderAgent, AgentResult, Recommendation
from src.retriever import normalize
from src.environment import Environment
from src.codex_planner import codex_generate, codex_status, check_model
from src.weather import location_context, WeatherUnavailable
from src.recommender import load_songs
import shutil
from src import music_catalog, reccobeats, demo

STATIC = Path(__file__).resolve().parent.parent / 'web'


def recommend(payload):
    if not isinstance(payload, dict):
        raise ValueError('Expected a JSON object.')
    request = payload.get('request', '')
    if not isinstance(request, str):
        raise ValueError('Request must be text.')
    use_ai = payload.get('use_ai', False)
    if not isinstance(use_ai, bool):
        raise ValueError('use_ai must be true or false.')
    context = Environment.from_dict(payload.get('context', {}))
    mode = payload.get('search_mode', 'vibe')
    if mode not in ('vibe', 'title'):
        raise ValueError('Invalid search mode.')
    if mode == 'title':
        agent = VibeFinderAgent(trace_path=None, use_llm=False)
        query = normalize(request.strip())
        if not query:
            raise ValueError('Enter a song title or artist.')
        matches = [s for s in agent.songs if query in normalize(s['title']) or query in normalize(s['artist'])]
        result = AgentResult(request=request, ok=bool(matches), planner='catalog',
            message='' if matches else 'No matching title or artist in this 20-track demo catalog.')
        result.recommendations = [Recommendation(i,s['title'],s['artist'],s['genre'],s['mood'],s['energy'],1.0,1.0,'Title or artist matches your search.') for i,s in enumerate(matches[:10],1)]
        return result.to_dict()
    provider = payload.get('provider', 'gemini' if use_ai else 'rules')
    if provider not in ('codex', 'gemini', 'rules'):
        raise ValueError('Unknown model provider.')
    # Each browser request gets a separate agent; no persisted location or queries.
    agent = VibeFinderAgent(trace_path=None, use_llm=provider != 'rules',
        llm_generate=codex_generate if provider == 'codex' else None)
    result = agent.run(request, context).to_dict()
    result['provider'] = provider if result['planner'] == 'llm' else 'rules'
    if provider != 'rules' and not agent.llm_planner:
        result['warnings'].append('AI is unavailable. Configure GEMINI_API_KEY and google-genai; using offline rules.')
    return result


def dispatch(path, payload):
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object.")
    if path=='/api/demo/context':return demo.resolve(payload)
    if path=='/api/demo/recommend':return demo.recommend(payload)
    if path=='/api/demo/test/location':
        result=demo.recommend(payload)
        return {'environment':result['surroundings'],'recommendation':result,'ok':result['ok'],'external_requests':0}
    if path == '/api/model/check':
        return check_model()
    if path == '/api/context':
        result = location_context(payload)
    elif path == '/api/test/location':
        resolved = location_context(payload)
        query = payload.get('request') or 'music for right now'
        try:
            recommendation=(recommend if payload.get('catalog')=='local' else lambda p:(music_catalog if payload.get('catalog')=='musicbrainz' else reccobeats).real_recommend(p,recommend))({
                'request':query,'context':resolved['context'],'region':resolved.get('region',{}),
                'regional_mode':payload.get('regional_mode','auto'),
                'provider':payload.get('provider','rules' if payload.get('catalog')=='local' else 'codex')})
            result={'environment':resolved,'recommendation':recommendation,'ok':recommendation.get('ok',False)}
        except music_catalog.CatalogUnavailable as exc:
            result={'environment':resolved,'recommendation':None,'ok':False,'catalog_error':str(exc)}

    else:
        # Browser coordinates are resolved here; raw coordinates never reach the model.
        if payload.get('coordinates') is not None:
            resolved = location_context(payload['coordinates'])
            payload['context'] = resolved['context']
            payload['region'] = resolved.get('region',{})
        else:
            resolved = None
        result = recommend(payload) if payload.get('catalog')=='local' else (music_catalog if payload.get('catalog')=='musicbrainz' else reccobeats).real_recommend(payload,recommend)
        if resolved:
            result['surroundings'] = resolved
    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # Do not write browser requests or context to disk.

    def respond(self, status, body, content_type='application/json; charset=utf-8'):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; connect-src 'self' https://api.open-meteo.com; script-src 'self'; style-src 'self'; img-src 'self' data: https://coverartarchive.org https://archive.org https://*.archive.org https://i.scdn.co https://*.scdn.co https://*.spotifycdn.com; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        files = {'/': ('demo.html', 'text/html'), '/live':('index.html','text/html'), '/demo-loading.js':('demo-loading.js','text/javascript'), '/demo.js':('demo.js','text/javascript'), '/demo-engine.js':('demo-engine.js','text/javascript'), '/demo-test.js':('demo-test.js','text/javascript'), '/app.js': ('app.js', 'text/javascript'), '/style.css': ('style.css', 'text/css'), '/test.js': ('test.js', 'text/javascript')}
        path = urlsplit(self.path).path
        if path=='/api/demo/bootstrap':
            self.respond(200,json.dumps(demo.bootstrap(),ensure_ascii=False).encode())
        elif path.startswith('/demo-assets/'):
            import re
            filename=path.removeprefix('/demo-assets/')
            if re.fullmatch(r'[a-f0-9-]{36}\.jpg',filename) and (demo.DATA/'artwork'/filename).is_file():self.respond(200,(demo.DATA/'artwork'/filename).read_bytes(),'image/jpeg')
            else:self.respond(404,b'{}')
        elif path.startswith('/api/artwork/'):
            thumbnail=reccobeats.artwork(path.removeprefix('/api/artwork/'))
            if thumbnail:
                self.send_response(302);self.send_header('Location',thumbnail);self.send_header('Content-Length','0');self.send_header('Cache-Control','public, max-age=3600');self.end_headers()
            else:self.respond(404,b'{}')
        elif path == '/api/library':
            try:
                result = reccobeats.library()
                self.respond(200, json.dumps(result).encode())
            except music_catalog.CatalogUnavailable as exc:
                self.respond(502, json.dumps({'error':str(exc)}).encode())
        elif path == '/api/status':
            self.respond(200, json.dumps({'ai_key_configured': bool(os.getenv('GEMINI_API_KEY') or os.getenv('GOOGLE_API_KEY')), 'codex_installed': bool(shutil.which('codex')), 'codex':codex_status()}).encode())
        elif path in ('/test','/live-test'):
            self.respond(200, (STATIC/('demo-test.html' if path=='/test' else 'test.html')).read_bytes(), 'text/html; charset=utf-8')
        elif path in files:
            name, mime = files[path]
            self.respond(200, (STATIC / name).read_bytes(), mime + '; charset=utf-8')
        else:
            self.respond(404, b'{"error":"Not found"}')

    def do_POST(self):
        if self.path not in ('/api/recommend', '/api/context', '/api/test/location', '/api/model/check','/api/demo/context','/api/demo/recommend','/api/demo/test/location'):
            self.respond(404, b'{"error":"Not found"}')
            return
        # Reject cross-origin POSTs, including hostile pages targeting localhost.
        origin = self.headers.get('Origin')
        if origin and origin != 'http://' + self.headers.get('Host', ''):
            self.respond(403, b'{"error":"Origin not allowed"}')
            return
        try:
            if self.headers.get_content_type() != 'application/json':
                raise ValueError('Use application/json.')
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 8192:
                raise ValueError('Request body must be 1–8192 bytes.')
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError('Expected a JSON object.')
            result = dispatch(self.path, payload)
            self.respond(200, json.dumps(result, allow_nan=False).encode())
        except (WeatherUnavailable, music_catalog.CatalogUnavailable) as exc:
            self.respond(502, json.dumps({'error':str(exc)}).encode())
        except (ValueError, TypeError) as exc:
            self.respond(400, json.dumps({'error': str(exc)}).encode())
        except Exception:
            self.respond(500, b'{"error":"Recommendation failed. Try again or disable AI."}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'VibeFinder: http://127.0.0.1:{args.port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
