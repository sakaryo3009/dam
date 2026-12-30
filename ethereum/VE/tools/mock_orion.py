"""動作確認用の簡易な Orion の代役（本物の Orion ではない）。ポート 1026 で2件のダムを返す。"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ENTITIES = {
    f"urn:ngsi-ld:Dam:13-00{i}": {
        "id": f"urn:ngsi-ld:Dam:13-00{i}",
        "type": "WaterLevel",
        "waterLevel": {"type": "Number", "value": 100.0 + i},
    }
    for i in (1, 2)
}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body=None):
        data = json.dumps(body).encode() if body is not None else b""
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/v2/entities":
            return self._send(200, list(ENTITIES.values()))
        entity = ENTITIES.get(path.removeprefix("/v2/entities/"))
        self._send(200, entity) if entity else self._send(404, {"error": "NotFound"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        ENTITIES[body["id"]] = body
        self._send(201)


if __name__ == "__main__":
    print("mock Orion: http://localhost:1026")
    ThreadingHTTPServer(("127.0.0.1", 1026), Handler).serve_forever()
