import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_CHAT_BODY_BYTES = 16 * 1024

INDEX_HTML = """<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>Akash AI</title><style>
*{box-sizing:border-box}body{margin:0;background:#0b0d10;color:#eee;font:15px system-ui,sans-serif}main{max-width:900px;margin:auto;height:100vh;display:flex;flex-direction:column}header{padding:16px 18px;border-bottom:1px solid #252932;font-weight:700}#chat{flex:1;overflow:auto;padding:18px}.m{max-width:85%;padding:12px 14px;margin:10px 0;border-radius:14px;white-space:pre-wrap;line-height:1.5}.user{margin-left:auto;background:#233047}.ai{background:#171a20}footer{display:flex;gap:8px;padding:12px;border-top:1px solid #252932}textarea{flex:1;resize:none;background:#12151a;color:#fff;border:1px solid #30343d;border-radius:12px;padding:12px}button{border:0;border-radius:12px;padding:0 18px;background:#fff;color:#000;font-weight:700}small{opacity:.6}</style></head><body><main><header>⚡ Akash AI <small>personal agent</small></header><div id="chat"></div><footer><textarea id="q" rows="2" placeholder="Ask Akash AI anything..."></textarea><button onclick="send()">Send</button></footer></main><script>
const chat=document.getElementById('chat'),q=document.getElementById('q');function add(t,c){let d=document.createElement('div');d.className='m '+c;d.textContent=t;chat.appendChild(d);chat.scrollTop=chat.scrollHeight}
async function send(){let x=q.value.trim();if(!x)return;q.value='';add(x,'user');add('Thinking…','ai');let last=chat.lastChild;try{let r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:x})});let j=await r.json();last.remove();add(j.answer||j.error||'No response','ai')}catch(e){last.remove();add('Connection error: '+e,'ai')}}q.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send()}});add('Ready. Ask me anything.','ai');
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_text(self, code, body, ctype="text/plain; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, code, payload):
        self.send_text(code, json.dumps(payload), "application/json")

    def local_host(self):
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if port == 80:
            hosts.update(("127.0.0.1", "localhost"))
        host = self.headers.get("Host", "")
        return host if host in hosts else None

    def do_GET(self):
        if self.local_host() is None:
            return self.send_json(403, {"error": "Local access only"})
        if self.path in ("/", "/index.html"):
            self.send_text(200, INDEX_HTML, "text/html; charset=utf-8")
        elif self.path == "/api/health":
            self.send_json(200, {"ok": True, "name": "Akash AI"})
        else:
            self.send_text(404, "Not found")

    def do_POST(self):
        host = self.local_host()
        origin = self.headers.get("Origin")
        if host is None or (origin is not None and origin != f"http://{host}"):
            return self.send_json(403, {"error": "Local access only"})
        if self.path != "/api/chat":
            return self.send_text(404, "Not found")
        if self.headers.get_content_type() != "application/json":
            return self.send_json(415, {"error": "Expected application/json"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.send_json(400, {"error": "Invalid request body"})
        if length <= 0:
            return self.send_json(400, {"error": "Message required"})
        if length > MAX_CHAT_BODY_BYTES:
            return self.send_json(413, {"error": "Message is too large"})
        try:
            body = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return self.send_json(400, {"error": "Invalid JSON"})
        message = body.get("message") if isinstance(body, dict) else None
        if not isinstance(message, str) or not message.strip():
            return self.send_json(400, {"error": "Message required"})

        try:
            from main import chat

            answer = chat(message.strip())
        except Exception:
            return self.send_json(500, {"error": "Chat unavailable. Try again."})
        self.send_json(200, {"answer": answer})


def serve(host="127.0.0.1", port=8787):
    if host not in {"127.0.0.1", "localhost"}:
        raise ValueError("The Web UI can only listen on IPv4 loopback")
    with ThreadingHTTPServer((host, port), Handler) as server:
        print(f"Akash AI Web UI: http://127.0.0.1:{server.server_port}")
        server.serve_forever()
