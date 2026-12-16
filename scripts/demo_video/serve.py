import importlib.util, os, sys
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse
ROOT = sys.argv[1]; sys.path.insert(0, ROOT)
H = {}
for n in ("checkin", "group", "people", "results"):
    s = importlib.util.spec_from_file_location("api_" + n, os.path.join(ROOT, "api", n + ".py"))
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m); H[n] = m.handler
class R(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=os.path.join(ROOT, "public"), **k)
    def _api(self, meth):
        p = urlparse(self.path).path
        if p.startswith("/api/"):
            n = p[5:].strip("/").removesuffix(".py")
            if n in H:
                getattr(H[n], meth)(self); return True
        return False
    def do_GET(self):
        if not self._api("do_GET"): super().do_GET()
    def do_POST(self):
        if not self._api("do_POST"): self.send_error(404)
ThreadingHTTPServer(("127.0.0.1", 8765), R).serve_forever()
