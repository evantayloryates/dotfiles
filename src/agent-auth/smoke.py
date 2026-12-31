"""Opt-in live smoke using a fresh Personal test item and a throwaway loopback issuer."""

import argparse
import http.client
import http.server
import secrets
import subprocess
import threading
from pathlib import Path

from credential import PERSONAL, field, op, require


def smoke(vault, browser):
    flags = ["--account", PERSONAL, "--vault", vault, "--format=json"]
    require(
        any(
            v["name"] == "Personal" and v["id"] == vault
            for v in op(["vault", "list", "--account", PERSONAL, "--format=json"])
        ),
        "Check vault.",
    )
    initial = "demo_" + secrets.token_hex(20)
    token = "demo_" + secrets.token_hex(20)
    title = "Disposable agent-auth smoke " + secrets.token_hex(6)
    item = op(
        ["item", "create", *flags, "--category", "API Credential", "--title", title]
    )
    require(item["title"] == title and item["vault"]["id"] == vault, "Item mismatch")
    target = item["id"]

    def read():
        return op(["item", "get", target, *flags])

    def run(action, *args, data=b""):
        params = [
            str(Path(__file__).resolve().parents[2] / "bin/agent-auth"),
            action,
            *flags[:-1],
            "--item",
            target,
            *args,
        ]
        subprocess.run(params, input=data, check=True)

    extra = ["--personal-non-aws", "--prefix", "demo_", "--length", "45"]
    try:
        print("Disposable item created", target, flush=True)
        run("pipe", *extra, data=initial.encode())
        run("usage", "--location", "local synthetic client")
        run("usage", "--location", "local synthetic client")
        run("mark", "--confirmed")
        assert field(read(), "notesPlain")["value"].startswith("🚨🚨🚨")

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if (
                    self.path != "/" + nonce + "/rotate"
                    or self.headers.get("Origin") != origin
                ):
                    return self.send_error(403)
                valid.add(token)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(token.encode())

            def do_GET(self):
                if self.path == "/check":
                    accepted = self.headers.get("Authorization") in {
                        "Bearer " + t for t in valid
                    }
                    self.send_response(200 if accepted else 401)
                    self.end_headers()
                    return
                if self.path != "/" + nonce:
                    return self.send_error(404)
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(b"""<title>Local credential test</title><h1>Disposable test issuer</h1>
                <button onclick="fetch(location.pathname+'/rotate',{method:'POST'}).then(r=>r.text()).then(t=>navigator.clipboard.writeText(t)).then(()=>this.textContent='Copied',()=>this.textContent='Clipboard blocked')">Create and copy disposable replacement</button>""")

        valid = {initial}
        nonce = secrets.token_hex(12)
        with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
            origin = f"http://127.0.0.1:{server.server_port}"

            def check(value):
                conn = http.client.HTTPConnection(
                    "127.0.0.1", server.server_port, timeout=3
                )
                try:
                    conn.request(
                        "GET", "/check", headers={"Authorization": "Bearer " + value}
                    )
                    return conn.getresponse().status
                finally:
                    conn.close()

            threading.Thread(target=server.serve_forever, daemon=True).start()
            assert check(initial) == 200 and check(token) == 401
            if browser:
                print(origin + "/" + nonce, flush=True)
                input("Open the disposable test page, then press Return here to arm. ")
                run("capture", *extra)
            else:
                valid.add(token)
                run("pipe", *extra, data=token.encode())
            saved = field(read(), "credential")["value"]
            assert saved == token and check(saved) == 200
            valid.remove(initial)
            assert check(initial) == 401 and check(saved) == 200
            server.shutdown()
            print("Loopback issuer verified old token rejected, replacement accepted.")
        run("resolve", "--personal-non-aws", "--revoked-and-verified")
        after = read()
        assert (
            field(after, "notesPlain")["value"] == "Known use: local synthetic client"
        )
        assert field(after, "credential")["value"] == token
        print("Disposable rotation verified.")
    finally:
        require(read()["title"] == title, "Refusing cleanup after unexpected rename")
        op(["item", "delete", target, *flags, "--archive"])
        assert target not in [
            obj["id"]
            for obj in op(["item", "list", *flags, "--categories", "API Credential"])
        ]
        print("Archived test item and verified absent from active vault.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--disposable-personal-vault", required=True)
    p.add_argument("--browser", action="store_true")
    a = p.parse_args()
    smoke(a.disposable_personal_vault, a.browser)
