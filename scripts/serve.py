"""Serve dist/ over HTTP, for testing the built trainer in a normal browser.

The trainer is designed to run straight from a file:// URL and needs no server.
This exists only so it can be opened at a stable http://localhost address:
browser storage is keyed to the origin, so a file:// copy and a localhost copy
keep entirely separate switch data.

    python3 scripts/serve.py [port]
"""
from __future__ import annotations

import functools
import http.server
import os
import socketserver
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8787

# chdir explicitly: http.server's own command line calls os.getcwd() at import,
# which is not always permitted for a launched process.
os.chdir(ROOT / "dist")

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "dist"))
socketserver.TCPServer.allow_reuse_address = True
with socketserver.TCPServer(("127.0.0.1", PORT), handler) as httpd:
    print(f"serving {ROOT / 'dist'} at http://localhost:{PORT}/", flush=True)
    httpd.serve_forever()
