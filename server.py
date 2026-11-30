# Servidor local com banco SQLite (sem dependências externas - só Python 3.8+)
import json, os, socket, sqlite3, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "pedidos.db")
PORT = int(os.environ.get("PORT", 8000))
lock = threading.Lock()

def run(sql, args=(), many=None, fetch=False):
    with lock:
        c = sqlite3.connect(DB)
        c.row_factory = sqlite3.Row
        try:
            if many is not None:
                c.executemany(sql, many)
            else:
                cur = c.execute(sql, args)
                if fetch:
                    return cur.fetchall()
            c.commit()
        finally:
            c.close()

def init():
    run("CREATE TABLE IF NOT EXISTS orders(idx INTEGER PRIMARY KEY, id TEXT, ch TEXT, data TEXT, done INTEGER DEFAULT 0, at INTEGER)")
    run("CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)")

def get_state():
    meta = {r["k"]: r["v"] for r in run("SELECT k,v FROM meta", fetch=True)}
    rows = run("SELECT * FROM orders ORDER BY idx", fetch=True)
    return {
        "headers": json.loads(meta.get("headers", "[]")),
        "colId": meta.get("colId", ""), "colCh": meta.get("colCh", ""),
        "orders": [{"id": r["id"], "ch": r["ch"], "d": json.loads(r["data"]),
                    "done": bool(r["done"]), "at": r["at"]} for r in rows],
    }

def do_import(b):
    run("DELETE FROM orders"); run("DELETE FROM meta")
    run("INSERT INTO orders(idx,id,ch,data,done,at) VALUES(?,?,?,?,?,?)",
        many=[(i, o["id"], o["ch"], json.dumps(o["d"], ensure_ascii=False), int(o.get("done", 0)), o.get("at"))
              for i, o in enumerate(b.get("orders", []))])
    run("INSERT INTO meta VALUES('headers',?)", (json.dumps(b.get("headers", []), ensure_ascii=False),))
    run("INSERT INTO meta VALUES('colId',?)", (b.get("colId", ""),))
    run("INSERT INTO meta VALUES('colCh',?)", (b.get("colCh", ""),))

class H(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/api/state"):
            return self.send(200, get_state())
        with open(os.path.join(BASE, "index.html"), "rb") as f:
            self.send(200, f.read(), "text/html")

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
        p = self.path
        if p == "/api/import":
            do_import(b)
        elif p == "/api/confirm":
            run("UPDATE orders SET done=1, at=? WHERE idx=?", (b["at"], b["i"]))
        elif p == "/api/setch":
            run("UPDATE orders SET ch=? WHERE idx=?", (b["ch"], b["i"]))
        else:
            return self.send(404, {"ok": False})
        self.send(200, {"ok": True})

    def log_message(self, *a):
        pass

def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80)); ip = s.getsockname()[0]; s.close(); return ip
    except Exception:
        return "127.0.0.1"

if __name__ == "__main__":
    init()
    print("=" * 56)
    print(" Conferência de Pedidos - Mais Q Pneu")
    print(f" Neste computador:  http://localhost:{PORT}")
    print(f" Na TV / outros:    http://{local_ip()}:{PORT}/#painel")
    print(" Banco de dados:    pedidos.db (nesta pasta)")
    print(" Para encerrar: feche esta janela (Ctrl+C)")
    print("=" * 56)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
