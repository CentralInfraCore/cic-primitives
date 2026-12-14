"""Self-test of send_second_stamp.py and verify_second_stamp.py against a LOCAL, simulated authority on 127.0.0.1 with its own test CA. A copy of docs/ in a new Git repository; the anchors and pins of the copy are the test
authority's; the recorded manifest and request are the real ones. Nothing leaves the machine. Exit: 0 all as expected, 1 otherwise, 2 the self-test could not run."""
import hashlib, json, os, shutil, signal, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
SENDER = os.path.join("docs", "evidence", "time-second-stamp")
CHECK = os.path.join("docs", "evidence", "time-execution-prereq", "check_t3_readiness.py")
D = os.path.join("docs", "design", "time-evidence")
bad = 0


def report(label, ok, extra=""):
    global bad
    print("%-112s %s %s" % (label, "OK" if ok else "FAIL", "" if ok else extra), flush=True)
    bad += not ok


def sha(data):
    return hashlib.sha256(data).hexdigest()


def openssl(folder, *args):
    subprocess.run(["openssl"] + list(args), cwd=folder, check=True, capture_output=True, timeout=120)


class Authority:
    """a test CA, a time-stamping certificate, a CRL and the two policy pages"""

    def __init__(self, folder):
        self.folder = folder
        os.makedirs(folder)
        self.write("ext.cnf", "extendedKeyUsage=critical,timeStamping\nbasicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature\n")
        self.write("tsa.cnf", "[tsa]\ndefault_tsa=t\n[t]\nserial=serial\nsigner_cert=tsa.crt\ncerts=ca.pem\nsigner_key=tsa.key\nsigner_digest=sha256\ndefault_policy=1.2.3.4.1\ndigests=sha256\n")
        self.write("ca.cnf", "[ca]\ndefault_ca=c\n[c]\ndatabase=index.txt\ncrlnumber=crlnumber\ndefault_md=sha256\ndefault_crl_days=30\n")
        for name, text in (("serial", "01\n"), ("crlnumber", "01\n"), ("index.txt", "")):
            self.write(name, text)
        openssl(folder, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem", "-days", "60", "-subj", "/CN=test root", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        openssl(folder, "req", "-newkey", "rsa:2048", "-nodes", "-keyout", "tsa.key", "-out", "tsa.csr", "-subj", "/CN=test tsa")
        openssl(folder, "x509", "-req", "-in", "tsa.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-out", "tsa.crt", "-days", "30", "-extfile", "ext.cnf")
        self.crl()
        self.pages = {"/freetsa.html": b"the service page\n", "/freetsa_cps.pdf": b"the practice statement\n"}

    def write(self, name, text):
        with open(os.path.join(self.folder, name), "w") as f:
            f.write(text)

    def read(self, name):
        with open(os.path.join(self.folder, name), "rb") as f:
            return f.read()

    def crl(self):
        openssl(self.folder, "ca", "-config", "ca.cnf", "-gencrl", "-keyfile", "ca.key", "-cert", "ca.pem", "-out", "crl.pem")
        openssl(self.folder, "crl", "-in", "crl.pem", "-outform", "DER", "-out", "crl.der")

    def reply(self, request):
        with tempfile.TemporaryDirectory() as d:
            q, r = os.path.join(d, "q"), os.path.join(d, "r")
            with open(q, "wb") as f:
                f.write(request)
            openssl(self.folder, "ts", "-reply", "-config", "tsa.cnf", "-queryfile", q, "-out", r)
            with open(r, "rb") as f:
                return f.read()

    def fingerprint(self, name):
        r = subprocess.run(["openssl", "x509", "-in", name, "-noout", "-fingerprint", "-sha256"], cwd=self.folder, check=True, capture_output=True, text=True)
        return r.stdout.strip().split("=")[1]


class Server:
    def __init__(self, authority):
        self.authority, self.mode, self.posts, self.slow, self.served = authority, "ok", [], 0.0, {}
        self.release, self.got_post = threading.Event(), threading.Event()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, code, body=b"", headers=()):
                self.send_response(code)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                a = owner.authority
                files = {"/files/cacert.pem": "ca.pem", "/files/tsa.crt": "tsa.crt", "/crl/root_ca.crl": "crl.der"}
                if self.path == "/crl/root_ca.crl":
                    time.sleep(owner.slow)
                if self.path in owner.served:
                    return self.answer(200, owner.served[self.path])
                if self.path in files:
                    return self.answer(200, a.read(files[self.path]))
                if self.path in a.pages:
                    return self.answer(200, a.pages[self.path])
                self.answer(404)

            def do_POST(self):
                request = self.rfile.read(int(self.headers["Content-Length"]))
                owner.posts.append(request)
                owner.got_post.set()
                if owner.mode == "hang":
                    owner.release.wait(60)
                    return
                if owner.mode == "drop":
                    self.close_connection = True
                    return
                if owner.mode == "500":
                    return self.answer(500, b"error")
                if owner.mode == "307":
                    return self.answer(307, headers=(("Location", self.path),))
                self.answer(200, owner.authority.reply(request), (("Content-Type", "application/timestamp-reply"),))

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.httpd.handle_error = lambda *a: None
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]

    def close(self):
        self.release.set()
        self.httpd.shutdown()
        self.httpd.server_close()


class Case:
    """a repository of its own, a state directory of its own, a simulated authority of its own"""

    def __init__(self, authority, go=True):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "repo")
        shutil.copytree(os.path.join(ROOT, "docs"), os.path.join(self.root, "docs"), ignore=shutil.ignore_patterns("__pycache__", "*.bundle", "results.new"))
        for stale in ("response.body", "verify.log", "crl.pem"):
            if os.path.exists(self.path(os.path.join(SENDER, "results", stale))):
                os.remove(self.path(os.path.join(SENDER, "results", stale)))
        for name in ("t3-second-stamp-go.yaml", "t3-second-stamp-execution.yaml"):
            if os.path.exists(self.path(os.path.join(D, name))):
                os.remove(self.path(os.path.join(D, name)))
        subprocess.run(["git", "init", "-q", self.root], check=True, capture_output=True)
        self.env = dict(os.environ, XDG_STATE_HOME=os.path.join(self.tmp.name, "state"), PYTHONDONTWRITEBYTECODE="1")
        self.server = Server(authority)
        for name in ("ca.pem", "tsa.crt"):
            shutil.copy(os.path.join(authority.folder, name), self.path(os.path.join(SENDER, "anchors", name)))
        with open(self.path(os.path.join(SENDER, "pins.json"))) as f:
            pins = json.load(f)
        pins["ca"]["fingerprint"], pins["tsa"]["fingerprint"] = authority.fingerprint("ca.pem"), authority.fingerprint("tsa.crt")
        for page in pins["policy"]:
            page["sha256"] = sha(authority.pages["/" + page["url"].rsplit("/", 1)[1]])
        with open(self.path(os.path.join(SENDER, "pins.json")), "w") as f:
            json.dump(pins, f)
        if go:
            self.give_go()

    def path(self, rel):
        return os.path.join(self.root, rel)

    def give_go(self):
        o = self.run(CHECK, "--second-digest").stdout
        digest = o.split("second prepared_digest: ")[1].split()[0]
        with open(self.path(os.path.join(D, "t3-execution-prerequisites.yaml"))) as f:
            b = yaml.safe_load(f)["second_stamp"]
        g = {"go_format": 1, "gate": "t3-second-stamp", "approved": True, "stated_by": "owner", "date": time.strftime("%Y-%m-%d", time.gmtime()), "reference": "self-test", "prepared_digest": digest, "executor": "self-test",
             "authority": b["authority"], "endpoint": b["endpoint"], "manifest_sha256": b["manifest"]["sha256"], "request_sha256": b["request"]["sha256"], "max_requests": 1, "waived": b["waived"], "full_t3_status": "NOT_PREPARED"}
        with open(self.path(os.path.join(D, "t3-second-stamp-go.yaml")), "w") as f:
            yaml.safe_dump(g, f, sort_keys=False)

    def run(self, rel, *args):
        return subprocess.run([sys.executable, self.path(rel)] + list(args), capture_output=True, text=True, env=self.env, timeout=120)

    def send(self, *args):
        return self.run(os.path.join(SENDER, "send_second_stamp.py"), "--loopback", self.server.url, *args)

    def start(self):
        return subprocess.Popen([sys.executable, self.path(os.path.join(SENDER, "send_second_stamp.py")), "--loopback", self.server.url], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env)

    def verify(self, *args):
        return self.run(os.path.join(SENDER, "verify_second_stamp.py"), *args)

    def state(self):
        o = self.run(CHECK).stdout
        return [l for l in o.splitlines() if l.startswith("T3 second time stamp: ")][-1].split(": ")[1]

    def execution(self):
        with open(self.path(os.path.join(D, "t3-second-stamp-execution.yaml"))) as f:
            return yaml.safe_load(f)

    def claim_file(self):
        d = os.path.join(self.env["XDG_STATE_HOME"], "cic-t3")
        return [os.path.join(d, n) for n in os.listdir(d)] if os.path.isdir(d) else []

    def refs(self):
        r = subprocess.run(["git", "-C", self.root, "for-each-ref", "--format=%(refname)", "refs/t3-second-stamp/"], capture_output=True, text=True, check=True)
        return r.stdout.split()

    def close(self):
        self.server.close()
        self.tmp.cleanup()


def main():
    work = tempfile.TemporaryDirectory()
    authority = Authority(os.path.join(work.name, "tsa"))
    other = Authority(os.path.join(work.name, "other"))

    # ---- nothing is sent
    c = Case(authority, go=False)
    r = c.send()
    report("no GO: refused, no request, no claim", r.returncode == 3 and "gate does not permit" in r.stdout and not c.server.posts and not c.claim_file() and not c.refs(), r.stdout)
    c.give_go()
    r = c.run(os.path.join(SENDER, "send_second_stamp.py"), "--loopback", "http://example.invalid")
    report("a loopback that is not 127.0.0.1: refused", r.returncode == 3 and "127.0.0.1" in r.stdout and not c.claim_file(), r.stdout)
    r = c.send("--force")
    report("an unknown argument: refused", r.returncode == 3 and not c.server.posts, r.stdout)
    for label, path, body in (("a served root that differs", "/files/cacert.pem", other.read("ca.pem")), ("a served TSA certificate that differs", "/files/tsa.crt", other.read("tsa.crt")),
                              ("a changed policy page", "/freetsa.html", b"changed\n"), ("a CRL of another authority", "/crl/root_ca.crl", other.read("crl.der"))):
        c.server.served = {path: body}
        r = c.send()
        report("preflight: %s: refused, nothing consumed" % label, r.returncode == 3 and not c.server.posts and not c.claim_file() and not c.refs(), r.stdout)
    c.server.served = {}
    r = c.send()
    report("the right survived the refused preflights: sent once, a token", r.returncode == 0 and r.stdout.strip() == "sent once; HTTP status 200" and len(c.server.posts) == 1, r.stdout + r.stderr)
    request = open(os.path.join(ROOT, SENDER, "request.tsq"), "rb").read()
    report("the bytes received are exactly the recorded request", c.server.posts == [request])
    report("the claim is in both places, the gate says RESPONSE_RECORDED", len(c.claim_file()) == 1 and len(c.refs()) == 1 and c.state() == "RESPONSE_RECORDED", c.state())
    r = c.send()
    report("a second run: refused, no second request", r.returncode == 3 and len(c.server.posts) == 1, r.stdout)
    r = c.verify()
    report("offline check without --record: passed, records nothing", r.returncode == 0 and "STAMP OK" in r.stdout and "verification" not in c.execution(), r.stdout)
    r = c.verify("--record")
    report("offline check recorded: PASSED_CHECK_RECORDED", r.returncode == 0 and c.state() == "PASSED_CHECK_RECORDED", r.stdout + c.state())
    r = c.verify("--record")
    report("a recorded check is not overwritten", r.returncode == 3, r.stdout)
    c.close()

    # ---- the pins, the local anchors, the loopback and the claim itself
    for label, change in (("another endpoint in the pins", {"endpoint": "https://example.invalid/tsr"}), ("another authority in the pins", {"authority": "Other"})):
        c = Case(authority)
        rel = os.path.join(SENDER, "pins.json")
        with open(c.path(rel)) as f:
            pins = json.load(f)
        with open(c.path(rel), "w") as f:
            json.dump(dict(pins, **change), f)
        r = c.send()
        report("%s: refused, nothing consumed" % label, r.returncode == 3 and "pins" in r.stdout and not c.server.posts and not c.claim_file(), r.stdout)
        c.close()
    c = Case(authority)
    shutil.copy(os.path.join(other.folder, "tsa.crt"), c.path(os.path.join(SENDER, "anchors", "tsa.crt")))
    r = c.send()
    report("a local anchor that differs while the served one is right: refused", r.returncode == 3 and "certificate differs" in r.stdout and not c.claim_file(), r.stdout)
    r = c.run(os.path.join(SENDER, "send_second_stamp.py"), "--loopback", "https://127.0.0.1:1")
    report("a loopback that is not plain http: refused by the sender itself", r.returncode == 3 and "accepts only" in r.stdout, r.stdout)
    c.close()
    c = Case(authority)
    request_sha = sha(open(os.path.join(ROOT, SENDER, "request.tsq"), "rb").read())
    lock = c.path(os.path.join(".git", "refs", "t3-second-stamp", request_sha + ".lock"))
    os.makedirs(os.path.dirname(lock))
    open(lock, "w").close()
    r = c.send()
    report("the claim cannot be written to the repository: nothing is sent, the right counts as used", r.returncode == 3 and "could not be recorded" in r.stdout and not c.server.posts and len(c.claim_file()) == 1, r.stdout)
    c.close()
    c = Case(authority)
    del c.env["XDG_STATE_HOME"]
    c.env["HOME"] = os.path.join(c.tmp.name, "home")
    r = c.send()
    claims = os.path.join(c.env["HOME"], ".local", "state", "cic-t3")
    ok = r.returncode == 0 and os.path.isdir(claims) and len(os.listdir(claims)) == 1
    report("without XDG_STATE_HOME the claim lies under the home directory, readable by its owner only", ok and oct(os.stat(os.path.join(claims, os.listdir(claims)[0])).st_mode & 0o777) == "0o600", r.stdout + r.stderr)
    c.close()

    # ---- the offline check rejects what does not belong to this request
    def tampered(label, needle, change):
        c = Case(authority)
        c.send()
        change(c)
        r = c.verify()
        report("offline check: %s: failed" % label, r.returncode == 1 and "%s: FAILED" % needle in r.stdout and "STAMP OK" not in r.stdout, r.stdout)
        c.close()

    def put_reply(c, data):
        rel = os.path.join(SENDER, "results", "response.body")
        with open(c.path(rel), "wb") as f:
            f.write(data)
        e = c.execution()
        e["response"]["body"]["sha256"] = sha(data)
        with open(c.path(os.path.join(D, "t3-second-stamp-execution.yaml")), "w") as f:
            yaml.safe_dump(e, f, sort_keys=False)

    def other_query(digest):
        with tempfile.TemporaryDirectory() as d:
            q = os.path.join(d, "q")
            openssl(d, "ts", "-query", "-digest", digest, "-sha256", "-cert", "-out", q)
            with open(q, "rb") as f:
                return f.read()

    manifest_sha = sha(open(os.path.join(ROOT, "docs", "evidence", "time-manifest", "results", "DRYRUN-manifest.txt"), "rb").read())
    tampered("a reply to another request over the same digest (nonce)", "the token answers this request", lambda c: put_reply(c, authority.reply(other_query(manifest_sha))))
    tampered("a token over another digest", "the token is over the manifest digest", lambda c: put_reply(c, authority.reply(other_query("0" * 64))))
    tampered("a token of another authority", "the token answers this request", lambda c: put_reply(c, other.reply(request)))
    tampered("bytes that are no token", "a token with a time", lambda c: put_reply(c, b"not a token"))
    def stale(c):
        e = c.execution()
        e["attempts"][0]["sent"], e["response"]["received"] = "2030-01-01T00:00:00Z", "2030-01-01T00:00:05Z"
        with open(c.path(os.path.join(D, "t3-second-stamp-execution.yaml")), "w") as f:
            yaml.safe_dump(e, f, sort_keys=False)
    tampered("a token made outside the attempt's time", "the token's time lies within the attempt", stale)
    def revoked(c):
        with tempfile.TemporaryDirectory() as d:
            twin = os.path.join(d, "tsa")
            shutil.copytree(authority.folder, twin)
            openssl(twin, "ca", "-config", "ca.cnf", "-revoke", "tsa.crt", "-keyfile", "ca.key", "-cert", "ca.pem")
            openssl(twin, "ca", "-config", "ca.cnf", "-gencrl", "-keyfile", "ca.key", "-cert", "ca.pem", "-out", "crl.pem")
            shutil.copy(os.path.join(twin, "crl.pem"), c.path(os.path.join(SENDER, "results", "crl.pem")))
    tampered("a signer on the CRL", "the signer is not revoked", revoked)
    tampered("another root in the anchors", "pinned ca certificate", lambda c: shutil.copy(os.path.join(other.folder, "ca.pem"), c.path(os.path.join(SENDER, "anchors", "ca.pem"))))

    for field, change in (("response", lambda e, b: e["response"]["body"].__setitem__("sha256", "0" * 64)),):
        c = Case(authority)
        c.send()
        e = c.execution()
        change(e, None)
        with open(c.path(os.path.join(D, "t3-second-stamp-execution.yaml")), "w") as f:
            yaml.safe_dump(e, f, sort_keys=False)
        r = c.verify()
        report("offline check: the recorded %s digest differs: failed" % field, r.returncode == 1 and "recorded digests: FAILED" in r.stdout, r.stdout)
        c.close()
    for field, rel in (("request", os.path.join(SENDER, "request.tsq")), ("manifest", os.path.join("docs", "evidence", "time-manifest", "results", "DRYRUN-manifest.txt"))):
        c = Case(authority)
        c.send()
        with open(c.path(rel), "ab") as f:
            f.write(b"x")
        r = c.verify()
        report("offline check: the %s file changed after the attempt: failed" % field, r.returncode == 1 and "recorded digests: FAILED" in r.stdout, r.stdout)
        c.close()
    c = Case(authority)
    r = c.verify()
    report("offline check before any attempt: nothing to check", r.returncode == 3, r.stdout)
    c.close()

    # ---- one attempt, whatever happens
    def once(label, mode, code, check, *args):
        c = Case(authority)
        c.server.mode = mode
        r = c.send(*args)
        first = r.returncode == code and len(c.server.posts) == 1 and check(c.execution()["response"])
        again = c.send(*args)
        report("%s: one request, recorded, never repeated" % label, first and "NO TOKEN, do not repeat" in r.stdout and again.returncode == 3 and len(c.server.posts) == 1, r.stdout + r.stderr + again.stdout)
        c.close()

    once("HTTP 500", "500", 1, lambda x: x["http_status"] == 500)
    once("a redirect", "307", 1, lambda x: x["http_status"] == 307)
    once("a dropped connection", "drop", 1, lambda x: "transport_error" in x)
    once("a timeout", "hang", 1, lambda x: "transport_error" in x, "--timeout", "3")

    c = Case(authority)
    c.server.mode = "hang"
    p = c.start()
    c.server.got_post.wait(60)
    p.send_signal(signal.SIGKILL)
    p.communicate()
    c.server.mode = "ok"
    r = c.send()
    report("the sender killed while the request is out: ATTEMPTED, no second request", r.returncode == 3 and len(c.server.posts) == 1 and c.state() == "ATTEMPTED", r.stdout + c.state())
    c.close()

    c = Case(authority)
    c.server.slow = 2.0
    ps = [c.start() for _ in range(8)]
    for p in ps:
        p.communicate(timeout=120)
    codes = sorted(p.returncode for p in ps)
    report("eight senders at once: exactly one request, seven refusals", len(c.server.posts) == 1 and codes == [0] + [3] * 7, "posts=%d codes=%s" % (len(c.server.posts), codes))
    c.close()

    # ---- removing the traces does not give the right back inside the trust boundary
    c = Case(authority)
    c.send()
    execution = c.path(os.path.join(D, "t3-second-stamp-execution.yaml"))
    os.remove(execution)
    r = c.send()
    report("the execution record deleted: the gate allows, the claim refuses", c.state() == "GO_RECORDED" and r.returncode == 3 and "already used" in r.stdout and len(c.server.posts) == 1, r.stdout)
    with open(c.path(os.path.join(D, "t3-second-stamp-go.yaml")), "a") as f:
        f.write("# edited\n")
    r = c.send()
    report("the GO edited as well: still refused", r.returncode == 3 and len(c.server.posts) == 1, r.stdout)
    claim_path = c.claim_file()[0]
    with open(claim_path, "rb") as f:
        saved = f.read()
    os.remove(claim_path)
    r = c.send()
    report("the claim file deleted too: the Git ref refuses", r.returncode == 3 and "ref refs/t3-second-stamp/" in r.stdout and len(c.server.posts) == 1, r.stdout)
    with open(claim_path, "wb") as f:
        f.write(saved)
    subprocess.run(["git", "-C", c.root, "update-ref", "-d", c.refs()[0]], check=True, capture_output=True)
    r = c.send()
    report("the ref deleted, the claim file there: the file refuses", r.returncode == 3 and "already used" in r.stdout and len(c.server.posts) == 1, r.stdout)
    os.remove(claim_path)
    r = c.send()
    report("OUTSIDE the trust boundary, both places and the record removed: it sends again (documented)", r.returncode == 0 and len(c.server.posts) == 2, r.stdout)
    c.close()

    print("self-test: %s" % ("all as expected" if not bad else "%d problem(s)" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as e:
        print("INCOMPLETE: %r" % (e,)); sys.exit(2)
