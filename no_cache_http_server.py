#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local preview HTTP server on 127.0.0.1:8972 with strict Cache-Control: no-store headers."""
from __future__ import annotations

import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class NoCacheHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()


if __name__ == "__main__":
    serve_dir = str(Path(__file__).resolve().parent)
    handler = functools.partial(NoCacheHandler, directory=serve_dir)
    srv = ThreadingHTTPServer(("127.0.0.1", 8972), handler)
    print(f"Serving {serve_dir} on http://127.0.0.1:8972 (NO-CACHE)...", flush=True)
    srv.serve_forever()
