"""Loopback-only UI, background jobs and scoped result downloads; no web framework."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import threading
from urllib.parse import urlparse
import uuid

from .config import DEFAULT, validate
from .export import export_curve

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT/'results'/'ui'


def serve(port=8765, open_browser=True):
    jobs = {}
    lock = threading.Lock()
    executor = ThreadPoolExecutor(max_workers=1)
    model_path = ROOT/'results'/'surrogate'/'model.json'

    def run_job(job_id, payload):
        nonlocal model_path
        out = RESULTS/job_id
        with lock:
            jobs[job_id]['status'] = 'running'
        try:
            action = payload['action']
            if action == 'solve':
                c = validate(payload['config'])
                if payload.get('use_surrogate'):
                    from .surrogate import predict
                    result = predict(c, model_path)
                else:
                    from .physics import solve_curve
                    result = solve_curve(c)
                export_curve(result, out)
                summary = {'engine': result['engine'], 'fallback_reason': result.get('fallback_reason'), 'points': result['points']}
            elif action == 'train':
                from .surrogate import train
                result = train(out, payload['config'], payload.get('domain'), payload.get('grid_size', 6), 12)
                model_path = out/'model.json'
                summary = {k: result[k] for k in ('validated', 'worst_curve_rms_relative', 'maximum_relative', 'timing', 'training_configurations', 'heldout_configurations')}
            elif action == 'calibrate':
                from .calibrate import fit
                result = fit(payload['measurement'], out, starts=payload.get('starts', 3))
                summary = {k: result[k] for k in ('status', 'parameters', 'non_unique', 'second_measurement', 'chi_squared')}
            else:
                raise ValueError('Unknown action')
            files = [p.name for p in out.iterdir() if p.is_file()]
            with lock:
                jobs[job_id].update(status='complete', summary=summary, files=files)
        except Exception as error:
            with lock:
                jobs[job_id].update(status='failed', error=str(error))

    class Handler(BaseHTTPRequestHandler):
        def send_json(self, data, status=200):
            encoded = json.dumps(data, allow_nan=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self):
            path = urlparse(self.path).path
            if path == '/api/default':
                return self.send_json(DEFAULT)
            if path == '/api/example-measurement':
                p = ROOT/'results'/'calibration'/'synthetic_measurement.json'
                if p.exists():
                    return self.send_json(json.loads(p.read_text()))
                return self.send_json({'error': 'Run the documented synthetic command first'}, 404)
            if path.startswith('/api/jobs/'):
                with lock:
                    job = deepcopy(jobs.get(path.rsplit('/', 1)[-1]))
                return self.send_json(job if job else {'error': 'Job not found'}, 200 if job else 404)
            if path == '/':
                file = ROOT/'web.html'
            elif path.startswith('/outputs/'):
                file = (RESULTS/path[len('/outputs/'):]).resolve()
                if not file.is_relative_to(RESULTS.resolve()) or not file.is_file():
                    return self.send_json({'error': 'File not found'}, 404)
            else:
                return self.send_json({'error': 'Not found'}, 404)
            try:
                data = file.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except OSError:
                self.send_json({'error': 'File not found'}, 404)

        def do_POST(self):
            if self.path != '/api/jobs':
                return self.send_json({'error': 'Not found'}, 404)
            origin = self.headers.get('Origin')
            if origin and urlparse(origin).netloc != self.headers.get('Host'):
                return self.send_json({'error': 'Origin mismatch'}, 403)
            try:
                if self.headers.get_content_type() != 'application/json':
                    raise ValueError('Expected application/json')
                size = int(self.headers.get('Content-Length', 0))
                if not 0 < size <= 2_000_000:
                    raise ValueError('Request size must be 1..2000000 bytes')
                payload = json.loads(self.rfile.read(size))
                action = payload.get('action')
                if action not in ('solve', 'train', 'calibrate'):
                    raise ValueError('Unknown action')
                if action == 'calibrate':
                    from .calibrate import prepare
                    prepare(payload['measurement'])
                else:
                    validate(payload['config'])
                job_id = uuid.uuid4().hex
                with lock:
                    jobs[job_id] = {'id': job_id, 'action': action, 'status': 'queued'}
                executor.submit(run_job, job_id, payload)
                self.send_json({'id': job_id}, 202)
            except (ValueError, KeyError, TypeError) as error:
                self.send_json({'error': str(error)}, 400)

        def log_message(self, fmt, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    url = f'http://127.0.0.1:{server.server_port}'
    print('APD simulator: '+url, flush=True)
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        executor.shutdown(wait=True, cancel_futures=True)
