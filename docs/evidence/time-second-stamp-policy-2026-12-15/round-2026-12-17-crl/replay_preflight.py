"""Replays the sender's preflight() on the bytes FreeTSA really served on 2026-12-17 (refused-attempt/preflight/), from a server on 127.0.0.1.
Only preflight() is called: nothing is claimed, recorded or sent. Run it without a network:
    bwrap --unshare-net --dev-bind / / python3 -I replay_preflight.py [repository root of the sender to replay]
It depends on the date: the served CRL and the pinned certificates must still be valid when it runs."""
import hashlib, json, os, socket, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
SENDER = os.path.join(ROOT, "docs", "evidence", "time-second-stamp")
SAVED = os.path.join(HERE, "refused-attempt", "preflight")
SERVED = {"/files/cacert.pem": "ca", "/files/tsa.crt": "tsa", "/freetsa.html": "policy-1", "/freetsa_cps.pdf": "policy-2", "/crl/root_ca.crl": "crl-der"}
asked = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        asked.append("GET " + self.path)
        with open(os.path.join(SAVED, SERVED[self.path]), "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        asked.append("POST " + self.path)
        self.send_response(500)
        self.end_headers()


def main():
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=3).close()
        print("REFUSED: there is a network"); return 2
    except OSError:
        print("network: none")
    sys.dont_write_bytecode = True
    sys.path.insert(0, SENDER)
    import send_second_stamp as sender
    with open(os.path.join(SENDER, "pins.json"), "rb") as f:
        pins = json.loads(f.read())
    for name in sorted(SERVED.values()):
        with open(os.path.join(SAVED, name), "rb") as f:
            print("served %s sha256 %s" % (name, hashlib.sha256(f.read()).hexdigest()))
    print(subprocess.run(["openssl", "version"], capture_output=True, text=True).stdout.strip())
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as folder:
            kept = sender.preflight(pins, "http://127.0.0.1:%d" % server.server_address[1], folder, 30)
            print("preflight: PASSED, kept: %s" % ", ".join(sorted(kept)))
            rc = 0
    except sender.Refused as e:
        print("preflight: REFUSED: %s" % e)
        rc = 1
    finally:
        server.shutdown()
    print("requests: %s" % "; ".join(asked))
    return rc


if __name__ == "__main__":
    sys.exit(main())
