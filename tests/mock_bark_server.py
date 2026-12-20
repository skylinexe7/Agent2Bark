#!/usr/bin/env python3
"""Tiny standalone mock Bark server for manual / LaunchAgent tests.

Usage: python3 tests/mock_bark_server.py --port 18080 --output /tmp/bark-requests.jsonl
"""
from __future__ import annotations

import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18080)
    parser.add_argument("--output", default="/tmp/bark-requests.jsonl")
    args = parser.parse_args()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:
                payload = {"_raw": raw.decode("utf-8", "replace")}
            payload.pop("device_key", None)
            record = {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "path": self.path, "payload": payload}
            with open(args.output, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
            body = json.dumps({"code": 200, "message": "success"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"mock Bark listening on http://127.0.0.1:{args.port} -> {args.output}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
