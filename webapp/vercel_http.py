"""Small helpers shared by the Vercel functions in api/ (standard library only)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

MAX_BODY = 2_000_000          # the Gemini tape travels with each click


def send_json(handler, status, data):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def read_json(handler):
    n = int(handler.headers.get("Content-Length") or 0)
    if n <= 0 or n > MAX_BODY:
        raise ValueError("Missing or too large request body.")
    return json.loads(handler.rfile.read(n).decode("utf-8"))
