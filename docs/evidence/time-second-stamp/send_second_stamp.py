"""The ONE sender of the second time stamp. It sends only when the repository's gate says so (check_t3_readiness.py --second-may-send), and it consumes the right to send ATOMICALLY before the first byte leaves.
Order: gate verdict, preflight (downloads and compares the authority's certificates, CRL and policy pages; a failure consumes nothing), claim, execution record, ONE request without redirect or retry, reply record.
THE CLAIM is keyed by the digest of the request bytes, so neither editing the GO nor deleting the execution record gives the right back. It is taken in two places, each by an atomic create: a file in the user's state
directory and a Git ref of this repository. Either one refuses. TRUST BOUNDARY: one user on one machine and one repository; removing both, or sending from another machine or with another tool, is outside what this can prevent.
Exit: 0 a token reply is recorded, 1 sent but no token (never repeat), 3 nothing was sent. --loopback URL (tests only) replaces the authority with a server on 127.0.0.1; no other host is accepted."""
import datetime, hashlib, json, os, subprocess, sys, tempfile, urllib.error, urllib.parse, urllib.request

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
PREREQ = os.path.join(ROOT, "docs", "evidence", "time-execution-prereq")
sys.path.insert(0, PREREQ)
import second_stamp as gate

D = os.path.join(ROOT, "docs", "design", "time-evidence")
RECORD, GO, EXECUTION = (os.path.join(D, n) for n in ("t3-execution-prerequisites.yaml", "t3-second-stamp-go.yaml", "t3-second-stamp-execution.yaml"))
RESULTS = os.path.join(HERE, "results")


class Refused(Exception):
    """nothing was sent"""


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def create(path, data):
    """atomic and exclusive: the file is new and on disk, or this raises"""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    directory = os.open(os.path.dirname(path), os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def replace(path, data):
    """the whole file or the old one"""
    tmp = path + ".new"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def git(*args, data=None):
    return subprocess.run(["git", "-C", ROOT] + list(args), input=data, capture_output=True, timeout=60)


def state_dir():
    return os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state"), "cic-t3")


def claim_places(request_sha):
    return os.path.join(state_dir(), request_sha + ".claim"), "refs/t3-second-stamp/" + request_sha


def claim(request_sha, note):
    """take the one right to send this request; whatever fails afterwards, it stays taken"""
    path, ref = claim_places(request_sha)
    if git("rev-parse", "--verify", "--quiet", ref).returncode == 0:
        raise Refused("the right to send this request is already used (ref %s)" % ref)
    os.makedirs(state_dir(), mode=0o700, exist_ok=True)
    try:
        create(path, note)
    except FileExistsError:
        raise Refused("the right to send this request is already used (%s)" % path)
    blob = git("hash-object", "-w", "--stdin", data=note)
    if blob.returncode or git("update-ref", ref, blob.stdout.decode().strip(), "0" * 40).returncode:
        raise Refused("the claim could not be recorded in the repository; the right is treated as used")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None                      # a redirect is a reply, not a reason to send the request again


def opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


def rebase(url, loopback):
    if loopback is None:
        return url
    target = urllib.parse.urlsplit(loopback)
    if target.scheme != "http" or target.hostname != "127.0.0.1":
        raise Refused("--loopback accepts only http://127.0.0.1")
    return urllib.parse.urlunsplit((target.scheme, target.netloc, urllib.parse.urlsplit(url).path, "", ""))


def fetch(url, timeout):
    try:
        with opener().open(url, timeout=timeout) as reply:
            return reply.read(8 * 1024 * 1024)
    except OSError as e:
        raise Refused("preflight download failed (%s): %s" % (url, e))


def fingerprint(pem):
    r = subprocess.run(["openssl", "x509", "-noout", "-fingerprint", "-sha256"], input=pem, capture_output=True, timeout=60)
    return r.stdout.decode().strip().split("=")[-1] if r.returncode == 0 else None


def preflight(pins, loopback, folder, timeout):
    """what the authority serves today is what was pinned, and its certificate is not revoked"""
    for name in ("ca", "tsa"):
        served = fetch(rebase(pins[name]["url"], loopback), timeout)
        with open(os.path.join(HERE, "anchors", name + (".pem" if name == "ca" else ".crt")), "rb") as f:
            local = f.read()
        if fingerprint(served) != pins[name]["fingerprint"] or fingerprint(local) != pins[name]["fingerprint"]:
            raise Refused("the %s certificate differs from the pinned one" % name)
    for page in pins["policy"]:
        if sha(fetch(rebase(page["url"], loopback), timeout)) != page["sha256"]:
            raise Refused("a policy document differs: %s" % page["url"])
    crl = os.path.join(folder, "crl.pem")
    der = fetch(rebase(pins["crl"]["url"], loopback), timeout)
    converted = subprocess.run(["openssl", "crl", "-inform", "DER", "-out", crl], input=der, capture_output=True, timeout=60)
    anchors = os.path.join(HERE, "anchors")
    if converted.returncode or subprocess.run(["openssl", "verify", "-purpose", "timestampsign", "-crl_check", "-CRLfile", crl, "-CAfile", os.path.join(anchors, "ca.pem"), os.path.join(anchors, "tsa.crt")], capture_output=True, timeout=60).returncode:
        raise Refused("the certificate does not verify against the fresh CRL")


def may_send():
    r = subprocess.run([sys.executable, os.path.join(PREREQ, "check_t3_readiness.py"), "--second-may-send"], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise Refused("the gate does not permit sending:\n" + "\n".join(l for l in r.stdout.splitlines() if l.startswith(("SECOND", "T3 second"))))


def send(endpoint, request, timeout):
    """exactly one POST: (status, body) of any HTTP reply, or (None, the transport error)"""
    try:
        with opener().open(urllib.request.Request(endpoint, data=request, method="POST", headers={"Content-Type": "application/timestamp-query"}), timeout=timeout) as reply:
            return reply.status, reply.read(1024 * 1024)
    except urllib.error.HTTPError as e:
        return e.code, e.read(1024 * 1024)
    except Exception as e:  # after the claim every failure is an uncertain outcome, and it is recorded as one
        return None, "%s: %s" % (type(e).__name__, e)


def run(loopback=None, timeout=90):
    may_send()
    block = gate.load(RECORD)["second_stamp"]
    with open(os.path.join(HERE, "pins.json"), encoding="utf-8") as f:
        pins = json.load(f)
    if pins["endpoint"] != block["endpoint"] or pins["authority"] != block["authority"]:
        raise Refused("the pins are not those of the recorded authority")
    with open(os.path.join(ROOT, block["request"]["path"]), "rb") as f:
        request = f.read()
    if sha(request) != block["request"]["sha256"]:
        raise Refused("the request bytes differ from the recorded ones")
    os.makedirs(RESULTS, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        preflight(pins, loopback, folder, timeout)
        with open(os.path.join(folder, "crl.pem"), "rb") as f:
            crl = f.read()
    endpoint = rebase(block["endpoint"], loopback)
    with open(GO, "rb") as f:
        go_sha = sha(f.read())
    attempt = {"sent": now(), "request_sha256": block["request"]["sha256"]}
    claim(block["request"]["sha256"], json.dumps(dict(attempt, go_sha256=go_sha, pid=os.getpid()), sort_keys=True).encode("utf-8"))
    record = {"execution_format": 1, "gate": "t3-second-stamp", "go_sha256": go_sha, "attempts": [attempt]}
    create(EXECUTION, yaml.safe_dump(record, sort_keys=False).encode("utf-8"))
    replace(os.path.join(RESULTS, "crl.pem"), crl)
    status, body = send(endpoint, request, timeout)
    received = now()
    if status is None:
        record["response"] = {"received": received, "transport_error": body}
    else:
        replace(os.path.join(RESULTS, "response.body"), body)
        record["response"] = {"received": received, "http_status": status, "body": {"path": os.path.relpath(os.path.join(RESULTS, "response.body"), ROOT), "sha256": sha(body)}}
    replace(EXECUTION, yaml.safe_dump(record, sort_keys=False).encode("utf-8"))
    return status


def main(argv):
    arg = lambda n: argv[argv.index(n) + 1] if n in argv and argv.index(n) + 1 < len(argv) else None
    if any(a.startswith("--") and a not in ("--loopback", "--timeout") for a in argv):
        print("REFUSED: unknown argument"); return 3
    try:
        status = run(arg("--loopback"), float(arg("--timeout") or 90))
    except Refused as e:
        print("REFUSED, nothing was sent: %s" % e); return 3
    print("sent once; HTTP status %s%s" % (status, "" if status == 200 else ": NO TOKEN, do not repeat"))
    return 0 if status == 200 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
