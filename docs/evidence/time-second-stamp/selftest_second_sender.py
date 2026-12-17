"""Self-test of send_second_stamp.py and verify_second_stamp.py against a LOCAL, simulated authority on 127.0.0.1 with its own test CA, inside an operating-system sandbox (bwrap: no network, read-only root). A copy of docs/ in a new Git repository; the anchors and pins of the copy are the test
authority's; the recorded manifest and request are the real ones. Nothing leaves the machine. Exit: 0 all as expected, 1 otherwise, 2 the self-test could not run."""
import datetime, hashlib, json, os, pwd, re, shutil, signal, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
SENDER = os.path.join("docs", "evidence", "time-second-stamp")
CHECK = os.path.join("docs", "evidence", "time-execution-prereq", "check_t3_readiness.py")
D = os.path.join("docs", "design", "time-evidence")
REQUEST = os.path.join(SENDER, "request-2.tsq")
SUPERSEDED = "9a2a038890c4dad52c33a585a2407bd2a9081abf6be23ec14c10c4708d22c817"
bad = 0


STATE_PARENT = os.path.join(pwd.getpwuid(os.getuid()).pw_dir, ".local", "state")   # where the REAL claims live
REDIRECTING = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE", "LD_PRELOAD", "LD_LIBRARY_PATH", "SSL_CERT_FILE", "SSL_CERT_DIR", "OPENSSL_CONF", "OPENSSL_MODULES",
               "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")


def interfaces():
    with open("/proc/net/dev") as f:
        return [line.split(":")[0].strip() for line in f.read().splitlines()[2:]]


def mounts():
    with open("/proc/mounts") as f:
        return {line.split()[1]: line.split()[2] for line in f}


def enter_sandbox():
    """the whole self-test (with everything it starts, mutated or not) runs without a network, with a read-only root, an empty /tmp and an empty directory in place of the real state. Without that it does not run."""
    if os.environ.get("T3_SANDBOX") == "1" and interfaces() == ["lo"] and mounts().get(STATE_PARENT) == "tmpfs":
        return
    os.makedirs(STATE_PARENT, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("TMPDIR", "XDG_STATE_HOME")}
    env.update(T3_SANDBOX="1", HOME="/tmp", PYTHONDONTWRITEBYTECODE="1")
    args = ["bwrap", "--die-with-parent", "--unshare-net", "--unshare-pid", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", STATE_PARENT, "--ro-bind", ROOT, ROOT,
            sys.executable, "-u", os.path.abspath(__file__)]
    try:
        os.execvpe("bwrap", args, env)
    except OSError as e:
        print("INCOMPLETE: no operating-system isolation (bwrap): %s" % e)
        sys.exit(2)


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

    def __init__(self, folder, form=None):
        """form: how its tokens look. None is the form of the tokens FreeTSA issued before 14 December 2026 (RSA signer, whole seconds, no accuracy);
        a dict may add "extra" lines of the time-stamping configuration (accuracy, millisecond genTime, ESSCertIDv2) and ask for an ECDSA P-384 signer signed with SHA-512"""
        form = form or {}
        self.folder = folder
        os.makedirs(folder)
        self.write("ext.cnf", "extendedKeyUsage=critical,timeStamping\nbasicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature\n")
        self.write("tsa.cnf", "[tsa]\ndefault_tsa=t\n[t]\nserial=serial\nsigner_cert=tsa.crt\ncerts=ca.pem\nsigner_key=tsa.key\nsigner_digest=%s\ndefault_policy=1.2.3.4.1\ndigests=sha256\n%s" % (form.get("digest", "sha256"), form.get("extra", "")))
        self.write("ca.cnf", "[ca]\ndefault_ca=c\n[c]\ndatabase=index.txt\ncrlnumber=crlnumber\ndefault_md=sha256\ndefault_crl_days=30\n")
        for name, text in (("serial", "01\n"), ("crlnumber", "01\n"), ("index.txt", "")):
            self.write(name, text)
        openssl(folder, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem", "-days", "60", "-subj", "/CN=test root", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        if form.get("ec"):
            openssl(folder, "ecparam", "-name", "secp384r1", "-genkey", "-noout", "-out", "tsa.key")
            openssl(folder, "req", "-new", "-key", "tsa.key", "-out", "tsa.csr", "-subj", "/CN=test tsa")
        else:
            openssl(folder, "req", "-newkey", "rsa:2048", "-nodes", "-keyout", "tsa.key", "-out", "tsa.csr", "-subj", "/CN=test tsa")
        openssl(folder, "x509", "-req", "-in", "tsa.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-out", "tsa.crt", "-days", "30", "-extfile", "ext.cnf", *(("-sha512",) if form.get("ec") else ()))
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

    def crl_after(self, form, *steps, seconds=None):
        """a CRL of this authority, after the given openssl ca steps, made on a copy so that the authority stays as it is; seconds: how long it is valid"""
        with tempfile.TemporaryDirectory() as d:
            twin = os.path.join(d, "a")
            shutil.copytree(self.folder, twin)
            ca = ("ca", "-config", "ca.cnf", "-keyfile", "ca.key", "-cert", "ca.pem")
            for step in steps:
                openssl(twin, *ca, *step)
            openssl(twin, *ca, "-gencrl", "-out", "crl.pem", *(() if seconds is None else ("-crlsec", str(seconds))))
            openssl(twin, "crl", "-in", "crl.pem", "-outform", form, "-out", "out")
            with open(os.path.join(twin, "out"), "rb") as f:
                return f.read()

    def twin_signer(self):
        """a second time-stamping certificate under the SAME root: not the pinned one"""
        openssl(self.folder, "req", "-newkey", "rsa:2048", "-nodes", "-keyout", "tsa2.key", "-out", "tsa2.csr", "-subj", "/CN=test tsa two")
        openssl(self.folder, "x509", "-req", "-in", "tsa2.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-out", "tsa2.crt", "-days", "30", "-extfile", "ext.cnf")
        with open(os.path.join(self.folder, "tsa.cnf")) as f:
            text = f.read()
        self.write("tsa2.cnf", text.replace("signer_cert=tsa.crt", "signer_cert=tsa2.crt").replace("signer_key=tsa.key", "signer_key=tsa2.key"))

    def reply(self, request, config="tsa.cnf"):
        with tempfile.TemporaryDirectory() as d:
            q, r = os.path.join(d, "q"), os.path.join(d, "r")
            with open(q, "wb") as f:
                f.write(request)
            openssl(self.folder, "ts", "-reply", "-config", config, "-queryfile", q, "-out", r)
            with open(r, "rb") as f:
                return f.read()

    def fingerprint(self, name):
        r = subprocess.run(["openssl", "x509", "-in", name, "-noout", "-fingerprint", "-sha256"], cwd=self.folder, check=True, capture_output=True, text=True)
        return r.stdout.strip().split("=")[1]


class Server:
    def __init__(self, authority):
        self.authority, self.mode, self.posts, self.served = authority, "ok", [], {}
        self.hold_crl, self.crl_asked, self.crl_release = False, threading.Event(), threading.Event()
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
                files = {"/files/cacert.pem": "ca.pem", "/files/tsa.crt": "tsa.crt", "/crl/root_ca.crl": "crl.pem"}
                if self.path == "/crl/root_ca.crl" and owner.hold_crl:
                    owner.crl_asked.set()
                    owner.crl_release.wait(60)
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
                if owner.mode == "big":
                    return self.answer(200, b"x" * (1024 * 1024 + 1))
                if owner.mode == "short":
                    self.send_response(200)
                    self.send_header("Content-Length", "1000")
                    self.end_headers()
                    self.wfile.write(b"x" * 10)
                    self.close_connection = True
                    return
                if owner.mode == "nolength":
                    body = owner.authority.reply(request)
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(body)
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
        self.crl_release.set()
        self.httpd.shutdown()
        self.httpd.server_close()


class Case:
    """a repository of its own, a state directory of its own, a simulated authority of its own"""

    def __init__(self, authority, go=True, synthetic=True):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "repo")
        shutil.copytree(os.path.join(ROOT, "docs"), os.path.join(self.root, "docs"), ignore=shutil.ignore_patterns("__pycache__", "*.bundle", "results.new", "preflight"))
        for stale in ("response.body", "verify.log", "crl.pem"):
            if os.path.exists(self.path(os.path.join(SENDER, "results", stale))):
                os.remove(self.path(os.path.join(SENDER, "results", stale)))
        for name in ("t3-second-stamp-go.yaml", "t3-second-stamp-execution.yaml"):
            if os.path.exists(self.path(os.path.join(D, name))):
                os.remove(self.path(os.path.join(D, name)))
        subprocess.run(["git", "init", "-q", self.root], check=True, capture_output=True)
        home = os.path.join(self.tmp.name, "home")
        os.makedirs(home)
        self.env = dict({k: v for k, v in os.environ.items() if k not in REDIRECTING}, HOME=home, XDG_STATE_HOME=os.path.join(self.tmp.name, "state"), PYTHONDONTWRITEBYTECODE="1")
        self.server = Server(authority)
        for name in ("ca.pem", "tsa.crt"):
            shutil.copy(os.path.join(authority.folder, name), self.path(os.path.join(SENDER, "anchors", name)))
        pins = self.pins()
        for name, file in (("ca", "ca.pem"), ("tsa", "tsa.crt")):
            pins[name].update(fingerprint=authority.fingerprint(file), sha256=sha(authority.read(file)))
        for page in pins["policy"]:
            page["sha256"] = sha(authority.pages["/" + page["url"].rsplit("/", 1)[1]])
        self.set_pins(pins)
        if synthetic:
            self.synthetic_request()
        with open(self.path(REQUEST), "rb") as f:
            self.request = f.read()
        self.request_sha = sha(self.request)
        self.commit = self.commit_all()
        if go:
            self.give_go()

    def synthetic_request(self):
        """a request of this case's own (new nonce): no test ever sends, or claims, a live one"""
        manifest = os.path.join("docs", "evidence", "time-manifest", "results", "DRYRUN-manifest.txt")
        with open(self.path(manifest), "rb") as f:
            digest = sha(f.read())
        openssl(self.tmp.name, "ts", "-query", "-digest", digest, "-sha256", "-cert", "-out", self.path(REQUEST))
        self.name_in_record("request-2\\.tsq", self.path(REQUEST))

    def name_in_record(self, pattern, file):
        record = self.path(os.path.join(D, "t3-execution-prerequisites.yaml"))
        with open(file, "rb") as f:
            digest = sha(f.read())
        with open(record) as f:
            text = f.read()
        text, n = re.subn(r'(%s, sha256: ")[0-9a-f]{64}' % pattern, lambda m: m.group(1) + digest, text)
        assert n == 1, pattern
        with open(record, "w") as f:
            f.write(text)

    def commit_all(self):
        who = ["-c", "user.name=self-test", "-c", "user.email=self-test@example.invalid", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "-C", self.root, "add", "-A", "--", ".", ":(exclude)docs/evidence/time-second-stamp/results/preflight"], check=True, capture_output=True)
        subprocess.run(["git", "-C", self.root] + who + ["commit", "-q", "--allow-empty", "-m", "case"], check=True, capture_output=True)
        return subprocess.run(["git", "-C", self.root, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()

    def path(self, rel):
        return os.path.join(self.root, rel)

    def give_go_unchecked(self):
        """a GO over whatever is there now; when the gate has no digest to give, a GO over nothing"""
        try:
            self.give_go()
        except IndexError:
            pass

    def pins(self):
        with open(self.path(os.path.join(SENDER, "pins.json"))) as f:
            return json.load(f)

    def set_pins(self, pins):
        """write the profile and re-name it in the record (what a person preparing a new GO would do)"""
        with open(self.path(os.path.join(SENDER, "pins.json")), "w") as f:
            json.dump(pins, f)
        self.name_in_record("pins\\.json", self.path(os.path.join(SENDER, "pins.json")))

    def rewrite(self, rel, change):
        with open(self.path(rel), "rb") as f:
            data = f.read()
        with open(self.path(rel), "wb") as f:
            f.write(change(data))

    def give_go(self, **changed):
        o = self.run(CHECK, "--second-digest").stdout
        digest = o.split("second prepared_digest: ")[1].split()[0]
        with open(self.path(os.path.join(D, "t3-execution-prerequisites.yaml"))) as f:
            b = yaml.safe_load(f)["second_stamp"]
        g = {"go_format": 1, "gate": "t3-second-stamp", "approved": True, "stated_by": "owner", "date": time.strftime("%Y-%m-%d", time.gmtime()), "reference": "self-test", "prepared_digest": digest, "executor": "self-test",
             "authority": b["authority"], "endpoint": b["endpoint"], "manifest_sha256": b["manifest"]["sha256"], "request_sha256": b["request"]["sha256"], "max_requests": 1, "waived": b["waived"], "full_t3_status": "NOT_PREPARED", "implementation_commit": self.commit, "execution_environment": "clean-checkout",
             "supersedes_request_sha256": b["recovery"]["supersedes_request_sha256"], "owner_acknowledges_unproven": True}
        g.update(changed)
        with open(self.path(os.path.join(D, "t3-second-stamp-go.yaml")), "w") as f:
            yaml.safe_dump(g, f, sort_keys=False)

    def run(self, rel, *args):
        return subprocess.run([sys.executable, self.path(rel)] + list(args), capture_output=True, text=True, env=self.env, timeout=120)

    def real(self, *flags, **env):
        """the sender as it would run for real (no --loopback); inside the sandbox there is no network to reach anything with"""
        return subprocess.run([sys.executable] + list(flags or ("-I",)) + [self.path(os.path.join(SENDER, "send_second_stamp.py"))], capture_output=True, text=True, env=dict(self.env, **env), timeout=120)

    def send(self, *args):
        return self.run(os.path.join(SENDER, "send_second_stamp.py"), "--loopback", self.server.url, *args)

    def start(self):
        return subprocess.Popen([sys.executable, self.path(os.path.join(SENDER, "send_second_stamp.py")), "--loopback", self.server.url], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env)

    def verify(self, *args, flags=("-I",), **env):
        return subprocess.run([sys.executable] + list(flags) + [self.path(os.path.join(SENDER, "verify_second_stamp.py"))] + list(args), capture_output=True, text=True, env=dict(self.env, **env), timeout=120)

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


def plant(c, digest):
    directory = os.path.join(c.env["XDG_STATE_HOME"], "cic-t3")
    os.makedirs(directory, exist_ok=True)
    c.old = os.path.join(directory, digest + ".claim")
    with open(c.old, "wb") as f:
        f.write(b"old claim")


def main():
    work = tempfile.TemporaryDirectory()
    authority = Authority(os.path.join(work.name, "tsa"))
    other = Authority(os.path.join(work.name, "other"))

    # ---- the isolation of this self-test itself: not a setting the tested code could undo
    report("isolation: only the loopback interface exists, the real state directory is an empty tmpfs", interfaces() == ["lo"] and mounts().get(STATE_PARENT) == "tmpfs" and not os.path.exists(os.path.join(STATE_PARENT, "cic-t3")), str(interfaces()))
    probe = "import socket\ntry:\n    socket.create_connection(('192.0.2.1', 9), 1)\n    print('OUT')\nexcept OSError:\n    print('held')\n"
    for flags in ((), ("-S",), ("-I",)):
        r = subprocess.run([sys.executable] + list(flags) + ["-c", probe], capture_output=True, text=True, env={"HOME": "/nonexistent"}, timeout=60)
        report("isolation: a child%s cannot connect anywhere else" % (" started with %s" % flags[0] if flags else ""), r.stdout.strip() == "held", r.stdout + r.stderr)
    try:
        open(os.path.join(ROOT, "probe"), "w").close()
        writable = True
    except OSError:
        writable = False
    report("isolation: the repository under test cannot be written", not writable)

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
                              ("a changed policy page", "/freetsa.html", b"changed\n")):
        c.server.served = {path: body}
        r = c.send()
        report("preflight: %s: refused, nothing consumed" % label, r.returncode == 3 and not c.server.posts and not c.claim_file() and not c.refs(), r.stdout)
    expired = {form: authority.crl_after(form, seconds=1) for form in ("PEM", "DER")}
    time.sleep(2)
    for form in ("PEM", "DER"):
        for label, body in (("that is damaged", authority.crl_after(form)[:200]), ("that has expired", expired[form]), ("of another authority", other.crl_after(form)),
                            ("that revokes the signer", authority.crl_after(form, ("-revoke", "tsa.crt")))):
            c.server.served = {"/crl/root_ca.crl": body}
            r = c.send()
            report("preflight: a %s CRL %s: refused, nothing consumed" % (form, label), r.returncode == 3 and "against the fresh CRL" in r.stdout and not c.server.posts and not c.claim_file() and not c.refs(), r.stdout)
    c.server.served = {}
    r = c.send()
    report("the right survived the refused preflights: sent once, a token", r.returncode == 0 and r.stdout.strip() == "sent once; HTTP status 200" and len(c.server.posts) == 1, r.stdout + r.stderr)
    report("the bytes received are exactly the recorded request", c.server.posts == [c.request])
    with open(c.claim_file()[0]) as f:
        note = json.load(f)
    report("the claim says which request, GO, commit and mode took the right", note["request_sha256"] == c.request_sha and note["implementation_commit"] == c.commit and note["mode"] == "loopback" and note["go_sha256"] == c.execution()["go_sha256"], str(note))
    report("the claim is in both places, the gate says RESPONSE_RECORDED", len(c.claim_file()) == 1 and len(c.refs()) == 1 and c.state() == "RESPONSE_RECORDED", c.state())
    r = c.send()
    report("a second run: refused, no second request", r.returncode == 3 and len(c.server.posts) == 1, r.stdout)
    r = c.verify()
    report("offline check without --record: passed, records nothing", r.returncode == 0 and "STAMP OK" in r.stdout and "verification" not in c.execution(), r.stdout)
    r = c.verify()
    report("offline check: the log names the approved commit and openssl", "implementation_commit: %s\n" % c.commit in r.stdout and "\nopenssl: OpenSSL " in r.stdout, r.stdout)
    def refused(label, needle, **how):
        r = c.verify("--record", **how)
        report("offline check: %s: refused, nothing recorded" % label, r.returncode == 3 and needle in r.stdout and "verification" not in c.execution(), r.stdout + r.stderr)

    refused("without -I", "python3 -I", flags=())
    refused("a redirecting variable", "not clean", OPENSSL_CONF="/dev/null")
    program = c.path(os.path.join(SENDER, "verify_second_stamp.py"))
    with open(program, "rb") as f:
        original = f.read()
    with open(program, "ab") as f:
        f.write(b"# changed\n")
    refused("the program differs from the approved commit", "differs from the commit")
    with open(program, "wb") as f:
        f.write(original)
    planted = c.path(os.path.join(SENDER, "planted.py"))
    open(planted, "w").close()
    refused("a file put beside the program", "files beside")
    os.remove(planted)
    go = c.path(os.path.join(D, "t3-second-stamp-go.yaml"))
    with open(go, "rb") as f:
        given = f.read()
    with open(go, "ab") as f:
        f.write(b"# changed\n")
    refused("a GO changed after the attempt", "not the one the attempt")
    with open(go, "wb") as f:
        f.write(given)
    r = c.verify("--record")
    report("offline check recorded: PASSED_CHECK_RECORDED", r.returncode == 0 and c.state() == "PASSED_CHECK_RECORDED", r.stdout + c.state())
    r = c.verify("--record")
    report("a recorded check is not overwritten", r.returncode == 3, r.stdout)
    c.close()

    # ---- the profile and the anchors are part of what was approved
    def unapproved(label, change, expect="gate does not permit"):
        c = Case(authority)
        change(c)
        r = c.send()
        report("%s: refused, nothing consumed" % label, r.returncode == 3 and expect in r.stdout and not c.server.posts and not c.claim_file() and not c.refs(), r.stdout)
        c.close()

    pins_rel, anchors = os.path.join(SENDER, "pins.json"), os.path.join(SENDER, "anchors")
    unapproved("the profile edited after the GO", lambda c: c.rewrite(pins_rel, lambda d: d + b" "))
    unapproved("the profile edited AND named anew in the record", lambda c: c.set_pins(dict(c.pins(), crl={"url": "https://example.invalid/x.crl"})))
    unapproved("another trust anchor in the repository", lambda c: shutil.copy(os.path.join(other.folder, "ca.pem"), c.path(os.path.join(anchors, "ca.pem"))))
    unapproved("another TSA certificate in the repository", lambda c: shutil.copy(os.path.join(other.folder, "tsa.crt"), c.path(os.path.join(anchors, "tsa.crt"))))

    def prepared(change):
        def act(c):
            os.remove(c.path(os.path.join(D, "t3-second-stamp-go.yaml")))
            change(c)
            c.give_go_unchecked()
        return act

    unapproved("a profile of another endpoint, with a GO over it", prepared(lambda c: c.set_pins(dict(c.pins(), endpoint="https://example.invalid/tsr"))))
    unapproved("a profile of another authority, with a GO over it", prepared(lambda c: c.set_pins(dict(c.pins(), authority="Other"))))
    r_ = Case(authority)
    r = r_.run(os.path.join(SENDER, "send_second_stamp.py"), "--loopback", "https://127.0.0.1:1")
    report("a loopback that is not plain http: refused by the sender itself", r.returncode == 3 and "accepts only" in r.stdout, r.stdout)
    r_.close()

    # ---- conditions the gate does not see, so the sender's own must hold
    c = Case(authority)
    pins = c.pins()
    pins["ca"]["fingerprint"] = other.fingerprint("ca.pem")
    os.remove(c.path(os.path.join(D, "t3-second-stamp-go.yaml")))
    c.set_pins(pins)
    c.commit = c.commit_all()
    c.give_go()
    c.server.served = {"/files/cacert.pem": other.read("ca.pem")}
    r = c.send()
    report("served certificate matches the pinned fingerprint, the repository's anchor does not: refused", r.returncode == 3 and "certificate differs" in r.stdout and not c.server.posts and not c.claim_file(), r.stdout)
    c.close()
    c = Case(authority)
    c.send()
    mode = lambda path: oct(os.stat(path).st_mode & 0o777)
    report("claim file and execution record are readable by their owner only", mode(c.claim_file()[0]) == "0o600" and mode(os.path.dirname(c.claim_file()[0])) == "0o700", mode(c.claim_file()[0]))
    c.close()

    # ---- what changes during the preflight stops the send
    for label, rel in (("the GO", os.path.join(D, "t3-second-stamp-go.yaml")), ("the prerequisites record", os.path.join(D, "t3-execution-prerequisites.yaml"))):
        c = Case(authority)
        c.server.hold_crl = True
        p = c.start()
        c.server.crl_asked.wait(60)
        c.rewrite(rel, lambda d: d + b"# edited\n")
        c.server.crl_release.set()
        out = p.communicate(timeout=120)[0]
        report("%s edited during the preflight: refused, nothing consumed" % label, p.returncode == 3 and "changed during the preflight" in out and not c.server.posts and not c.claim_file(), out)
        c.close()

    # ---- both forms of the CRL are read; the DER form is kept as it came and the offline check passes on it
    c = Case(authority)
    body = authority.crl_after("DER")
    c.server.served = {"/crl/root_ca.crl": body}
    r = c.send()
    with open(c.path(c.execution()["preflight"]["crl-der"]["path"]), "rb") as f:
        report("preflight: a DER CRL: sent once, the served bytes kept as they came", r.returncode == 0 and len(c.server.posts) == 1 and f.read() == body, r.stdout)
    r = c.verify()
    report("preflight: a DER CRL: the offline check passes", r.returncode == 0 and "STAMP OK" in r.stdout, r.stdout)
    c.close()

    # ---- what the authority served is archived, byte for byte
    c = Case(authority)
    c.send()
    kept = c.execution()["preflight"]
    want = {"ca": authority.read("ca.pem"), "tsa": authority.read("tsa.crt"), "crl-der": authority.read("crl.pem"), "policy-1": authority.pages["/freetsa.html"], "policy-2": authority.pages["/freetsa_cps.pdf"]}
    ok = set(kept) == set(want) | {"crl"}
    for name, data in want.items():
        with open(c.path(kept.get(name, {}).get("path", "missing")), "rb") as f:
            ok = ok and f.read() == data and kept[name]["sha256"] == sha(data)
    report("certificates, CRL and policy documents are kept with their digests", ok, str(sorted(kept)))
    c.rewrite(kept["policy-1"]["path"], lambda d: d + b"x")
    report("an archived document changed afterwards: the gate says INVALID", c.state() == "INVALID", c.state())
    c.close()

    c = Case(authority)
    lock = c.path(os.path.join(".git", "refs", "t3-second-stamp", c.request_sha + ".lock"))
    os.makedirs(os.path.dirname(lock))
    open(lock, "w").close()
    r = c.send()
    report("the claim cannot be written to the repository: nothing is sent, the right counts as used", r.returncode == 3 and "could not be recorded" in r.stdout and not c.server.posts and len(c.claim_file()) == 1, r.stdout)
    c.close()
    # ---- the live requests, the state directory of a test, and the one further attempt
    c = Case(authority, synthetic=False)
    r = c.send()
    report("a test never sends a live request", r.returncode == 3 and "never sends a live request" in r.stdout and not c.server.posts and not c.claim_file(), r.stdout)
    c.close()
    c = Case(authority)
    for label, value in (("without XDG_STATE_HOME", None), ("with XDG_STATE_HOME naming the real state", STATE_PARENT)):
        env = dict(c.env, XDG_STATE_HOME=value) if value else {k: v for k, v in c.env.items() if k != "XDG_STATE_HOME"}
        r = subprocess.run([sys.executable, c.path(os.path.join(SENDER, "send_second_stamp.py")), "--loopback", c.server.url], capture_output=True, text=True, env=env, timeout=120)
        report("a test %s: refused" % label, r.returncode == 3 and "of its own" in r.stdout and not c.server.posts, r.stdout)
    c.close()
    for label, place in (("the superseded request's claim file", "file"), ("the superseded request's ref", "ref")):
        c = Case(authority)
        if place == "file":
            plant(c, SUPERSEDED)
        else:
            blob = subprocess.run(["git", "-C", c.root, "hash-object", "-w", "--stdin"], input=b"old", capture_output=True, check=True).stdout.decode().strip()
            subprocess.run(["git", "-C", c.root, "update-ref", "refs/t3-second-stamp/" + SUPERSEDED, blob], check=True, capture_output=True)
        r = c.send()
        untouched = (open(c.old, "rb").read() == b"old claim") if place == "file" else "refs/t3-second-stamp/" + SUPERSEDED in c.refs()
        report("%s is there: the further attempt is made and it is left as it was" % label, r.returncode == 0 and len(c.server.posts) == 1 and untouched, r.stdout + r.stderr)
        c.close()
    c = Case(authority)
    plant(c, "0" * 64)
    r = c.send()
    report("a claim of any other request is there: refused (one further attempt, not one per new request)", r.returncode == 3 and "another attempt" in r.stdout and not c.server.posts, r.stdout)
    c.close()
    c = Case(authority)
    c.send()
    for name in ("response.body",):
        os.remove(c.path(os.path.join(SENDER, "results", name)))
    os.remove(c.path(os.path.join(D, "t3-second-stamp-execution.yaml")))
    os.remove(c.path(os.path.join(D, "t3-second-stamp-go.yaml")))
    c.synthetic_request()
    c.commit = c.commit_all()
    c.give_go()
    r = c.send()
    report("after one attempt, ANOTHER request with a new GO is refused", r.returncode == 3 and "another attempt" in r.stdout and len(c.server.posts) == 1, r.stdout)
    c.close()

    def refused_by_gate(label, expect, act):
        c = Case(authority, go=False)
        act(c)
        r = c.send()
        o = c.run(CHECK).stdout
        report("%s: refused" % label, r.returncode == 3 and ("SECOND-FAIL %s" % expect) in o and not c.server.posts and not c.claim_file(), o[-600:])
        c.close()

    def old_request(c):
        with open(os.path.join(ROOT, SENDER, "request.tsq"), "rb") as f:
            c.rewrite(REQUEST, lambda d, old=f.read(): old)
        c.name_in_record("request-2\\.tsq", c.path(REQUEST))
    refused_by_gate("the superseded request as the request", "request.superseded", old_request)
    for label, changed, expect in (("a GO without the acknowledgement of what is unproven", {"owner_acknowledges_unproven": False}, "go.unproven-not-acknowledged"), ("a GO for another environment", {"execution_environment": "any"}, "go.environment"),
                                   ("a GO without a full commit id", {"implementation_commit": "abc123"}, "go.implementation"), ("a GO superseding something else", {"supersedes_request_sha256": "0" * 64}, "go.supersedes")):
        refused_by_gate(label, expect, lambda c, changed=changed: c.give_go(**changed))

    # ---- the code: the same commit, nothing beside it, also at the second look after the preflight
    c = Case(authority)
    for rel in (os.path.join(SENDER, "results", "preflight", "earlier", "ca"), os.path.join(SENDER, "__pycache__", "x.pyc"), os.path.join("docs", "evidence", "time-execution-prereq", "__pycache__", "y.pyc")):
        os.makedirs(os.path.dirname(c.path(rel)), exist_ok=True)
        open(c.path(rel), "w").close()
    r = c.send()
    report("leftovers of an earlier run and compiled caches do not stop a send", r.returncode == 0 and len(c.server.posts) == 1, r.stdout + r.stderr)
    c.close()
    c = Case(authority)
    with open(c.path(os.path.join(SENDER, "README.md")), "a") as f:
        f.write("changed\n")
    r = c.send()
    report("the sender judges every file of the two directories: a changed text file stops it", r.returncode == 3 and "differs from the commit" in r.stdout and not c.server.posts and not c.claim_file(), r.stdout + r.stderr)
    c.close()
    for label, rel, expect in (("code edited during the preflight", os.path.join(SENDER, "verify_second_stamp.py"), "differs from the commit"), ("a file put beside the code during the preflight", os.path.join(SENDER, "yaml.py"), "files beside")):
        c = Case(authority)
        c.server.hold_crl = True
        p = c.start()
        c.server.crl_asked.wait(60)
        with open(c.path(rel), "a") as f:
            f.write("# changed\n")
        c.server.crl_release.set()
        out = p.communicate(timeout=120)[0]
        report("%s: refused, nothing consumed" % label, p.returncode == 3 and expect in out and not c.server.posts and not c.claim_file(), out)
        c.close()
    probe = "import sys\nsys.path.insert(0, sys.argv[1])\nimport send_second_stamp as s\nfor loopback, request in ((None, s.LIVE_REQUESTS[0]), (None, s.LIVE_REQUESTS[1]), ('x', 'f' * 64), ('x', s.LIVE_REQUESTS[0]), ('x', s.LIVE_REQUESTS[1])):\n    try:\n        s.never_live_in_a_test(loopback, request)\n        print('passes')\n    except s.Refused:\n        print('refused')\n"
    c = Case(authority)
    r = subprocess.run([sys.executable, "-c", probe, c.path(SENDER)], capture_output=True, text=True, env=c.env, timeout=60)
    report("the live requests are refused in a test and only there (the guard alone, nothing sent)", r.stdout.split() == ["passes", "passes", "passes", "refused", "refused"], r.stdout + r.stderr)
    c.close()

    probe = "import datetime as d, sys\nsys.path.insert(0, sys.argv[1])\nimport verify_second_stamp as v\nsent, received, skew, one = d.datetime(2026, 12, 15, 10, 0, 0), d.datetime(2026, 12, 15, 10, 0, 5), d.timedelta(seconds=300), d.timedelta(seconds=1)\nfor t in (sent - skew - one, sent - skew, received + skew, received + skew + one / 2, received + skew + one):\n    print(v.within(t, sent, received, skew))\n"
    c = Case(authority)
    r = subprocess.run([sys.executable, "-c", probe, c.path(SENDER)], capture_output=True, text=True, env=c.env, timeout=60)
    report("the time window: both limits belong to it, a second outside does not, a fraction is cut", r.stdout.split() == ["False", "True", "True", "True", "False"], r.stdout + r.stderr)
    c.close()
    c = Case(authority)
    c.server.mode = "hang"
    began = time.monotonic()
    r = c.send("--timeout", "3")
    report("--timeout is what limits the wait for a silent authority", r.returncode == 1 and time.monotonic() - began < 45 and "transport_error" in c.execution()["response"], r.stdout + r.stderr)
    c.close()

    # ---- what a real run demands. Inside the sandbox nothing can be reached: a run that passes every local check stops at the first download
    c = Case(authority)
    r = c.real()
    report("real run, clean: passes the local checks, stops at the first download, nothing consumed", r.returncode == 3 and "preflight download failed" in r.stdout and not c.claim_file() and not os.path.exists(os.path.join(STATE_PARENT, "cic-t3")), r.stdout + r.stderr)
    r = c.real("-E")
    report("real run without -I: refused", r.returncode == 3 and "python3 -I" in r.stdout, r.stdout + r.stderr)
    for name in ("PYTHONPATH", "SSL_CERT_FILE", "OPENSSL_CONF", "GIT_DIR", "https_proxy"):
        r = c.real(**{name: "/nonexistent"})
        report("real run with %s set: refused" % name, r.returncode == 3 and "not clean" in r.stdout and name in r.stdout, r.stdout + r.stderr)
    code = os.path.join(SENDER, "verify_second_stamp.py")
    with open(c.path(code), "rb") as f:
        original = f.read()
    c.rewrite(code, lambda d: d + b"# changed\n")
    r = c.real()
    report("real run, code edited after the commit of the GO: refused", r.returncode == 3 and "differs from the commit" in r.stdout, r.stdout + r.stderr)
    c.commit_all()
    r = c.real()
    report("real run, the edit committed, the GO naming the earlier commit: refused", r.returncode == 3 and "differs from the commit" in r.stdout, r.stdout + r.stderr)
    c.rewrite(code, lambda d: original)
    c.commit_all()
    r = c.real()
    report("real run, the reviewed code again (record commits on top are fine): local checks pass", "preflight download failed" in r.stdout, r.stdout + r.stderr)
    planted = c.path(os.path.join(SENDER, "yaml.py"))
    open(planted, "w").close()
    r = c.real()
    report("real run, an untracked file beside the code: refused", r.returncode == 3 and "files beside" in r.stdout, r.stdout + r.stderr)
    os.remove(planted)
    os.remove(c.path(os.path.join(D, "t3-second-stamp-go.yaml")))
    c.give_go(implementation_commit="0" * 40)
    r = c.real()
    report("real run, a GO naming a commit that is not there: refused", r.returncode == 3 and "not part of this checkout" in r.stdout, r.stdout + r.stderr)
    os.remove(c.path(os.path.join(D, "t3-second-stamp-go.yaml")))
    c.give_go()
    other_attempt = os.path.join(STATE_PARENT, "cic-t3")
    os.makedirs(other_attempt)                                             # the sandbox's own, empty stand-in for the real one
    open(os.path.join(other_attempt, "1" * 64 + ".claim"), "w").close()
    r = c.real()
    report("real run: the claims are looked for in the real state directory, whatever XDG_STATE_HOME says", r.returncode == 3 and "another attempt" in r.stdout, r.stdout + r.stderr)
    shutil.rmtree(other_attempt)
    c.close()

    # ---- the offline check rejects what does not belong to this request
    def tampered(label, needle, change, auth=None):
        c = Case(auth or authority)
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

    authority.twin_signer()
    for name, file in (("ca", "ca.pem"), ("tsa", "tsa.crt")):
        anchor = os.path.join(SENDER, "anchors", file)
        tampered("the same %s certificate in other bytes" % name, "pinned %s certificate" % name, lambda c, anchor=anchor: c.rewrite(anchor, lambda d: d + b"\n"))

        def other_print(c, name=name):
            pins = c.pins()
            pins[name]["fingerprint"] = other.fingerprint("ca.pem")
            c.set_pins(pins)
        tampered("another %s fingerprint in the profile" % name, "pinned %s certificate" % name, other_print)

    def trusted_elsewhere(c):
        put_reply(c, other.reply(c.request))
    c = Case(authority)
    c.send()
    trusted_elsewhere(c)
    r = c.verify(SSL_CERT_FILE=os.path.join(other.folder, "ca.pem"), SSL_CERT_DIR=other.folder)
    report("offline check: another authority whose root the environment trusts: refused before openssl", r.returncode == 3 and "not clean" in r.stdout and "STAMP OK" not in r.stdout, r.stdout)
    c.close()
    tampered("a reply of another authority", "the signer chains to the pinned root", trusted_elsewhere)
    tampered("a token signed by another certificate of the SAME root than the pinned one", "the signer is the pinned certificate", lambda c: put_reply(c, authority.reply(c.request, "tsa2.cnf")))
    manifest_sha = sha(open(os.path.join(ROOT, "docs", "evidence", "time-manifest", "results", "DRYRUN-manifest.txt"), "rb").read())
    tampered("a reply to another request over the same digest (nonce)", "the token answers this request", lambda c: put_reply(c, authority.reply(other_query(manifest_sha))))
    tampered("a token over another digest", "the token is over the manifest digest", lambda c: put_reply(c, authority.reply(other_query("0" * 64))))
    tampered("a token of another authority", "the token answers this request", lambda c: put_reply(c, other.reply(c.request)))
    tampered("bytes that are no token", "a token with a time", lambda c: put_reply(c, b"not a token"))
    def stale(c):
        e = c.execution()
        e["attempts"][0]["sent"], e["response"]["received"] = "2030-01-01T00:00:00Z", "2030-01-01T00:00:05Z"
        with open(c.path(os.path.join(D, "t3-second-stamp-execution.yaml")), "w") as f:
            yaml.safe_dump(e, f, sort_keys=False)
    tampered("a token made outside the attempt's time", "the token's time lies within the attempt", stale)
    def revoked(c, auth=None):
        with tempfile.TemporaryDirectory() as d:
            twin = os.path.join(d, "tsa")
            shutil.copytree((auth or authority).folder, twin)
            openssl(twin, "ca", "-config", "ca.cnf", "-revoke", "tsa.crt", "-keyfile", "ca.key", "-cert", "ca.pem")
            openssl(twin, "ca", "-config", "ca.cnf", "-gencrl", "-keyfile", "ca.key", "-cert", "ca.pem", "-out", "crl.pem")
            e = c.execution()
            shutil.copy(os.path.join(twin, "crl.pem"), c.path(e["preflight"]["crl"]["path"]))
        with open(os.path.join(twin, "crl.pem") if os.path.exists(twin) else c.path(e["preflight"]["crl"]["path"]), "rb") as f:
            e["preflight"]["crl"]["sha256"] = sha(f.read())
        with open(c.path(os.path.join(D, "t3-second-stamp-execution.yaml")), "w") as f:
            yaml.safe_dump(e, f, sort_keys=False)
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
    for field, rel in (("request", REQUEST), ("manifest", os.path.join("docs", "evidence", "time-manifest", "results", "DRYRUN-manifest.txt"))):
        c = Case(authority)
        c.send()
        with open(c.path(rel), "ab") as f:
            f.write(b"x")
        r = c.verify()
        report("offline check: the %s file changed after the attempt: failed" % field, r.returncode == 1 and "recorded digests: FAILED" in r.stdout, r.stdout)
        c.close()
    for label, rel_of in (("the archived CRL", lambda c: c.execution()["preflight"]["crl"]["path"]), ("the verification profile", lambda c: os.path.join(SENDER, "pins.json"))):
        c = Case(authority)
        c.send()
        c.rewrite(rel_of(c), lambda d: d + b"\n")
        r = c.verify()
        report("offline check: %s changed after the attempt: failed" % label, r.returncode == 1 and "recorded digests: FAILED" in r.stdout, r.stdout)
        c.close()
    for label, minutes, passes in (("four minutes", 4, True), ("six minutes", 6, False)):
        for direction, sign in (("before", -1), ("after", 1)):
            c = Case(authority)
            c.send()
            e = c.execution()
            made = datetime.datetime.strptime(e["attempts"][0]["sent"], "%Y-%m-%dT%H:%M:%SZ")
            moved = (made - sign * datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")
            e["attempts"][0]["sent"], e["response"]["received"] = moved, moved
            with open(c.path(os.path.join(D, "t3-second-stamp-execution.yaml")), "w") as f:
                yaml.safe_dump(e, f, sort_keys=False)
            r = c.verify()
            report("offline check: a token %s %s the attempt: %s" % (label, direction, "accepted" if passes else "failed"), r.returncode == (0 if passes else 1), r.stdout)
            c.close()
    # ---- the form of the tokens: FreeTSA's policy page of 15 December 2026 describes a signed accuracy field (+-500 ms), a genTime with millisecond resolution,
    # SHA-512 signatures, an ECDSA P-384 signer and the ESSCertIDv2 attribute; tokens before 14 December had none of them. Synthetic tokens of each form: the check must pass
    # exactly what it passed before, and refuse exactly what it refused before. (What the provider declares as accuracy is not proof of the time: nothing here checks it.)
    def facts(c):
        body = c.path(os.path.join(SENDER, "results", "response.body"))
        text = subprocess.run(["openssl", "ts", "-reply", "-in", body, "-text"], capture_output=True, text=True, check=True).stdout
        with tempfile.TemporaryDirectory() as d:
            token = os.path.join(d, "token.der")
            subprocess.run(["openssl", "ts", "-reply", "-in", body, "-token_out", "-out", token], capture_output=True, check=True)
            tree = subprocess.run(["openssl", "asn1parse", "-inform", "DER", "-in", token], capture_output=True, text=True, check=True).stdout
        return {"fraction": re.search(r"Time stamp: .*:\d\d\.\d+ ", text) is not None, "accuracy": "0x01F4 millis" in text, "essV2": "signingCertificateV2" in tree, "ecdsa": "ecdsa-with-SHA512" in tree}

    millis, accuracy, old_ess = "clock_precision_digits=3\n", "accuracy=secs:0, millisecs:500\nordering=no\n", "ess_cert_id_alg=sha1\n"   # OpenSSL 3 writes ESSCertIDv2 unless told otherwise
    current = Authority(os.path.join(work.name, "current"), {"ec": True, "digest": "sha512", "extra": millis + accuracy + "ess_cert_id_alg=sha256\n"})
    forms = (("one-second genTime, no accuracy, ESSCertID (before 14 December)", Authority(os.path.join(work.name, "before"), {"extra": old_ess}), {"fraction": False, "accuracy": False, "essV2": False, "ecdsa": False}),
             ("millisecond genTime", Authority(os.path.join(work.name, "millis"), {"extra": millis + old_ess}), {"fraction": True, "accuracy": False, "essV2": False, "ecdsa": False}),
             ("signed accuracy of 500 ms", Authority(os.path.join(work.name, "accuracy"), {"extra": accuracy + old_ess}), {"fraction": False, "accuracy": True, "essV2": False, "ecdsa": False}),
             ("millisecond genTime, signed accuracy, ESSCertIDv2, ECDSA P-384 signed with SHA-512 (since 15 December)", current, {"fraction": True, "accuracy": True, "essV2": True, "ecdsa": True}))
    for label, auth, expect in forms:
        c = Case(auth)
        c.send()
        got = facts(c)
        r = c.verify()
        report("token form: %s: the token has that form" % label, got == expect, str(got))
        report("token form: %s: the offline check passes" % label, r.returncode == 0 and "STAMP OK" in r.stdout and "token_time: " in r.stdout and "FAILED" not in r.stdout, r.stdout)
        c.close()
    current.twin_signer()
    tampered("[current form] a reply of another authority", "the signer chains to the pinned root", lambda c: put_reply(c, other.reply(c.request)), current)
    tampered("[current form] a token signed by another certificate of the SAME root", "the signer is the pinned certificate", lambda c: put_reply(c, current.reply(c.request, "tsa2.cnf")), current)
    tampered("[current form] a reply to another request over the same digest (nonce)", "the token answers this request", lambda c: put_reply(c, current.reply(other_query(manifest_sha))), current)
    tampered("[current form] a token over another digest", "the token is over the manifest digest", lambda c: put_reply(c, current.reply(other_query("0" * 64))), current)
    tampered("[current form] a signer on the CRL", "the signer is not revoked", lambda c: revoked(c, current), current)
    tampered("[current form] another root in the anchors", "pinned ca certificate", lambda c: shutil.copy(os.path.join(other.folder, "ca.pem"), c.path(os.path.join(SENDER, "anchors", "ca.pem"))), current)
    tampered("[current form] a token made outside the attempt's time", "the token's time lies within the attempt", stale, current)
    # the limits of the time window with a millisecond token: the check cuts the token's time to whole seconds, so it accepts a token whose whole second is on the limit
    # (up to 999 ms beyond it) and refuses the whole second after; 300 s is the allowed skew of the pinned profile
    for label, sent_shift, received_shift, passes in (("the whole second is on the upper limit", -300, -300, True), ("one second beyond the upper limit", -300, -301, False),
                                                      ("the whole second is on the lower limit", 300, 300, True), ("one second before the lower limit", 301, 301, False)):
        c = Case(current)
        c.send()
        e = c.execution()
        token_second = datetime.datetime.strptime(next(l for l in c.verify().stdout.splitlines() if l.startswith("token_time: "))[len("token_time: "):], "%Y-%m-%dT%H:%M:%SZ")
        stamp = lambda shift: (token_second + datetime.timedelta(seconds=shift)).strftime("%Y-%m-%dT%H:%M:%SZ")
        sent, received = stamp(sent_shift), stamp(received_shift)
        c.rewrite(os.path.join(D, "t3-second-stamp-execution.yaml"), lambda d: yaml.safe_dump(dict(e, attempts=[dict(e["attempts"][0], sent=sent)] + e["attempts"][1:], response=dict(e["response"], received=received)), sort_keys=False).encode("utf-8"))
        r = c.verify()
        report("token form: a millisecond token, %s: %s" % (label, "accepted" if passes else "failed"), r.returncode == (0 if passes else 1) and ("STAMP OK" in r.stdout) == passes, r.stdout)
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
    c = Case(authority)
    c.server.mode = "nolength"
    r = c.send()
    report("a reply without a declared length is taken whole", r.returncode == 0 and c.verify().returncode == 0, r.stdout)
    c.close()
    for label, mode in (("a reply over the size limit", "big"), ("a reply shorter than it declares", "short")):
        c = Case(authority)
        c.server.mode = mode
        r = c.send()
        e = c.execution()["response"]
        incomplete = c.path(os.path.join(SENDER, "results", "response.incomplete"))
        ok = r.returncode == 1 and set(e) == {"received", "transport_error"} and os.path.exists(incomplete) and not os.path.exists(c.path(os.path.join(SENDER, "results", "response.body")))
        report("%s: an error, not evidence; nothing to verify, no repeat" % label, ok and c.verify().returncode == 3 and c.send().returncode == 3 and len(c.server.posts) == 1, r.stdout + str(e))
        c.close()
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
    reply = c.path(os.path.join(SENDER, "results", "response.body"))
    os.rename(reply, reply + ".aside")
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
    report("the claim file deleted too: the Git ref refuses", r.returncode == 3 and "already used" in r.stdout and len(c.server.posts) == 1, r.stdout)
    with open(claim_path, "wb") as f:
        f.write(saved)
    subprocess.run(["git", "-C", c.root, "update-ref", "-d", c.refs()[0]], check=True, capture_output=True)
    r = c.send()
    report("the ref deleted, the claim file there: the file refuses", r.returncode == 3 and "already used" in r.stdout and len(c.server.posts) == 1, r.stdout)
    os.remove(claim_path)
    os.rename(reply + ".aside", reply)
    r = c.send()
    report("the record and both claims removed, the saved reply there: still refused", r.returncode == 3 and "already there" in r.stdout and len(c.server.posts) == 1, r.stdout)
    os.remove(reply)
    r = c.send()
    report("OUTSIDE the trust boundary, both places, the record and the reply removed: it sends again (documented)", r.returncode == 0 and len(c.server.posts) == 2, r.stdout)
    c.close()

    print("self-test: %s" % ("all as expected" if not bad else "%d problem(s)" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    enter_sandbox()
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as e:
        print("INCOMPLETE: %r" % (e,)); sys.exit(2)
