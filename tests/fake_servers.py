"""Faux serveurs locaux pour les tests : Ollama, serveur compatible OpenAI (LM Studio…), Hugging Face."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def serve(handler_cls) -> tuple[ThreadingHTTPServer, str]:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


class _Base(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def body(self):
        n = int(self.headers.get("content-length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def send_json(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class FakeOllama(_Base):
    models = ["ministral-3:3b"]
    last_chat: dict = {}

    def do_GET(self):
        if self.path == "/api/version":
            return self.send_json({"version": "0.13.5"})
        if self.path == "/api/tags":
            return self.send_json({"models": [{"name": m, "size": 3_000_000_000,
                                               "details": {"parameter_size": "3.4B"}} for m in self.models]})
        self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        b = self.body()
        if self.path == "/api/chat":
            FakeOllama.last_chat = b
            page = 1
            user = b["messages"][-1]["content"]
            if 'page="' in user:
                page = user.split('page="')[1].split('"')[0]
            self.send_response(200)
            self.send_header("content-type", "application/x-ndjson")
            self.end_headers()
            for piece in [f"Réponse d'Ollama ({b['model']})", f" [p. {page}]."]:
                self.wfile.write((json.dumps({"message": {"role": "assistant", "content": piece}, "done": False}) + "\n").encode())
            self.wfile.write((json.dumps({"done": True}) + "\n").encode())
            return
        if self.path == "/api/pull":
            self.send_response(200)
            self.end_headers()
            for done in (0, 50, 100):
                self.wfile.write((json.dumps({"status": "pulling", "digest": "sha256:a", "total": 100,
                                              "completed": done}) + "\n").encode())
            self.wfile.write(b'{"status": "success"}\n')
            FakeOllama.models.append(b["model"])
            return
        self.send_json({"error": "not found"}, 404)

    def do_DELETE(self):
        b = self.body()
        if self.path == "/api/delete" and b.get("model") in FakeOllama.models:
            FakeOllama.models.remove(b["model"])
            return self.send_json({})
        self.send_json({"error": "not found"}, 404)


class FakeOpenAI(_Base):
    """Serveur compatible OpenAI sans l'API REST de LM Studio (vLLM, LocalAI, Jan…)."""

    def do_GET(self):
        if self.path == "/v1/models":
            return self.send_json({"data": [{"id": "modele-local-7b"}]})
        self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        b = self.body()
        if self.path == "/v1/chat/completions":
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.end_headers()
            for piece in ["Réponse du serveur local", f" ({b['model']})."]:
                self.wfile.write(f"data: {json.dumps({'choices': [{'delta': {'content': piece}}]})}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return
        self.send_json({"error": "not found"}, 404)


def fake_hf(content: bytes):
    """Sert un fichier unique et respecte l'en-tête Range (reprise de téléchargement)."""
    class H(_Base):
        requests: list = []

        def do_GET(self):
            rng = self.headers.get("Range")
            H.requests.append(rng)
            start = int(rng.split("=")[1].split("-")[0]) if rng else 0
            part = content[start:]
            self.send_response(206 if rng else 200)
            self.send_header("content-length", str(len(part)))
            self.end_headers()
            self.wfile.write(part)
    return H
