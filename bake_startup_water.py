"""Rebuild lossless water data after changing terrain, bridges, or water algorithms.
Requires the same Python Playwright dependency as verify_app.py.
Usage: python3 bake_startup_water.py [--browser /path/to/chrome]
"""
import argparse
import functools
import gzip
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--browser', help='Optional Chromium executable path')
args = parser.parse_args()
server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(SimpleHTTPRequestHandler, directory=str(ROOT)))
Thread(target=server.serve_forever, daemon=True).start()
try:
    with sync_playwright() as p:
        options = {'headless': True}
        if args.browser:
            options['executable_path'] = args.browser
        browser = p.chromium.launch(**options)
        page = browser.new_page()
        page.goto(f'http://127.0.0.1:{server.server_port}/?splash=1&rebuildWater=1')
        page.wait_for_function('window.__papertrails?.state.ready', timeout=120000)
        arrays = page.evaluate("""() => ['uWaterTex', 'uFlowTex'].map(key =>
            Array.from(__papertrails.groundSeasonUniforms[key].value.image.data))""")
        raw = b''.join(bytes(values) for values in arrays)
        assert len(raw) == 1310720
        target = ROOT / 'assets/startup-water-v1.bin.gz'
        target.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
        print(f'{target}: {target.stat().st_size} bytes; SHA256(raw)={hashlib.sha256(raw).hexdigest()}')
        browser.close()
finally:
    server.shutdown()
    server.server_close()
