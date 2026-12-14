"""The ONE sender of the second time stamp. It sends only when the repository's gate says so (check_t3_readiness.py --second-may-send), and it consumes the right to send ATOMICALLY before the first byte leaves.
Order: gate verdict, preflight (downloads and compares the authority's certificates, CRL and policy pages; a failure consumes nothing), claim, execution record, ONE request without redirect or retry, reply record.
THE CLAIM is keyed by the digest of the request bytes, so neither editing the GO nor deleting the execution record gives the right back. It is taken in two places, each by an atomic create: a file in the user's state
directory and a Git ref of this repository. Either one refuses. TRUST BOUNDARY: one user on one machine and one repository; removing both, or sending from another machine or with another tool, is outside what this can prevent.
Exit: 0 a token reply is recorded, 1 sent but no token (never repeat), 3 nothing was sent. --loopback URL (tests only) replaces the authority with a server on 127.0.0.1; no other host is accepted."""
import datetime, hashlib, http.client, json, os, subprocess, sys, tempfile, urllib.error, urllib.parse, urllib.request

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
PREREQ = os.path.join(ROOT, "docs", "evidence", "time-execution-prereq")
sys.path.insert(0, PREREQ)
import second_stamp as gate

D = os.path.join(ROOT, "docs", "design", "time-evidence")
RECORD, GO, EXECUTION = (os.path.join(D, n) for n in ("t3-execution-prerequisites.yaml", "t3-second-stamp-go.yaml", "t3-second-stamp-execution.yaml"))
RESULTS = os.path.join(HERE, "results")
PREFLIGHT_LIMIT = 8 * 1024 * 1024
REPLY_LIMIT = 1024 * 1024
# nothing but the CA file given on the command line is trusted: no system store, no SSL_CERT_DIR
TRUST_ONLY = ("-no-CApath", "-no-CAstore")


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


def complete(reply, limit):
    """the whole body: (bytes, None), or (what arrived, why it is not the whole reply). Never a silently cut one."""
    try:
        data = reply.read(limit + 1)
    except http.client.IncompleteRead as e:
        return e.partial, "the reply ended before its declared length"
    if len(data) > limit:
        return data[:limit], "the reply is larger than %d bytes" % limit
    declared = reply.headers.get("Content-Length")
    if declared is not None and declared.strip() != str(len(data)):
        return data, "the reply ended before its declared length"
    return data, None


def fetch(url, timeout):
    try:
        with opener().open(url, timeout=timeout) as reply:
            data, why = complete(reply, PREFLIGHT_LIMIT)
    except (OSError, http.client.HTTPException) as e:
        raise Refused("preflight download failed (%s): %s" % (url, e))
    if why:
        raise Refused("preflight download failed (%s): %s" % (url, why))
    return data


def fingerprint(pem):
    r = subprocess.run(["openssl", "x509", "-noout", "-fingerprint", "-sha256"], input=pem, capture_output=True, timeout=60)
    return r.stdout.decode().strip().split("=")[-1] if r.returncode == 0 else None


def preflight(pins, loopback, folder, timeout):
    """download what the authority serves today into folder (the original bytes stay there, whatever the outcome), then require it to be what was pinned and the pinned certificate not to be revoked; returns {name: path}"""
    kept = {}

    def keep(name, data):
        kept[name] = os.path.join(folder, name)
        create(kept[name], data)

    for name in ("ca", "tsa"):
        served = fetch(rebase(pins[name]["url"], loopback), timeout)
        keep(name, served)
        with open(os.path.join(ROOT, pins[name]["file"]), "rb") as f:
            local = f.read()
        if fingerprint(served) != pins[name]["fingerprint"] or fingerprint(local) != pins[name]["fingerprint"]:
            raise Refused("the %s certificate differs from the pinned one" % name)
    for number, page in enumerate(pins["policy"], 1):
        data = fetch(rebase(page["url"], loopback), timeout)
        keep("policy-%d" % number, data)
        if sha(data) != page["sha256"]:
            raise Refused("a policy document differs: %s" % page["url"])
    der = fetch(rebase(pins["crl"]["url"], loopback), timeout)
    keep("crl-der", der)
    kept["crl"] = os.path.join(folder, "crl")
    converted = subprocess.run(["openssl", "crl", "-inform", "DER", "-out", kept["crl"]], input=der, capture_output=True, timeout=60)
    if converted.returncode or subprocess.run(["openssl", "verify", *TRUST_ONLY, "-purpose", "timestampsign", "-crl_check", "-CRLfile", kept["crl"], "-CAfile", os.path.join(ROOT, pins["ca"]["file"]),
                                               os.path.join(ROOT, pins["tsa"]["file"])], capture_output=True, timeout=60).returncode:
        raise Refused("the certificate does not verify against the fresh CRL")
    return kept


def may_send():
    r = subprocess.run([sys.executable, os.path.join(PREREQ, "check_t3_readiness.py"), "--second-may-send"], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise Refused("the gate does not permit sending:\n" + "\n".join(l for l in r.stdout.splitlines() if l.startswith(("SECOND", "T3 second"))))


def send(endpoint, request, timeout):
    """exactly one POST: (status, body, None) for a whole HTTP reply, or (None, what arrived, why it is no reply)"""
    try:
        try:
            reply = opener().open(urllib.request.Request(endpoint, data=request, method="POST", headers={"Content-Type": "application/timestamp-query"}), timeout=timeout)
        except urllib.error.HTTPError as e:
            reply = e
        with reply:
            data, why = complete(reply, REPLY_LIMIT)
            return (None, data, why) if why else (reply.getcode(), data, None)
    except Exception as e:  # after the claim every failure is an uncertain outcome, and it is recorded as one
        return None, b"", "%s: %s" % (type(e).__name__, e)


def snapshot():
    """everything the decision to send rests on, read once: {path: bytes}"""
    block = gate.load(RECORD)["second_stamp"]
    paths = [RECORD, GO, os.path.join(D, "t3-first-stamp-go.yaml")] + [os.path.join(ROOT, block[k]["path"]) for k in ("request", "manifest", "verification_profile")]
    with open(os.path.join(ROOT, block["verification_profile"]["path"]), "rb") as f:
        pins = json.loads(f.read())
    paths += [os.path.join(ROOT, pins[n]["file"]) for n in ("ca", "tsa")]
    seen = {}
    for path in paths:
        with open(path, "rb") as f:
            seen[path] = f.read()
    return block, pins, seen


def run(loopback=None, timeout=90):
    may_send()
    block, pins, approved = snapshot()
    request = approved[os.path.join(ROOT, block["request"]["path"])]
    endpoint = rebase(block["endpoint"], loopback)
    folder = os.path.join(RESULTS, "preflight", "%s-%d" % (now().replace(":", ""), os.getpid()))
    os.makedirs(folder)
    kept = preflight(pins, loopback, folder, timeout)
    # the gate again, on the same files as before: what is executed is what was approved
    may_send()
    if snapshot()[2] != approved:
        raise Refused("the records changed during the preflight")
    # a reply that could not be saved after sending would be lost: what is left of an earlier attempt stops this one first
    for name in ("response.body", "response.incomplete"):
        if os.path.lexists(os.path.join(RESULTS, name)):
            raise Refused("%s is already there: an attempt was made" % name)
    go_sha = sha(approved[GO])
    attempt = {"sent": now(), "request_sha256": block["request"]["sha256"]}
    claim(block["request"]["sha256"], json.dumps(dict(attempt, go_sha256=go_sha, pid=os.getpid()), sort_keys=True).encode("utf-8"))

    def bound(path):
        with open(path, "rb") as f:
            return {"path": os.path.relpath(path, ROOT), "sha256": sha(f.read())}

    record = {"execution_format": 1, "gate": "t3-second-stamp", "go_sha256": go_sha, "attempts": [attempt], "preflight": {name: bound(path) for name, path in kept.items()}}
    create(EXECUTION, yaml.safe_dump(record, sort_keys=False).encode("utf-8"))
    status, body, why = send(endpoint, request, timeout)
    received = now()
    if why:
        if body:
            create(os.path.join(RESULTS, "response.incomplete"), body)   # kept for diagnosis; no record calls it a reply
        record["response"] = {"received": received, "transport_error": why}
    else:
        create(os.path.join(RESULTS, "response.body"), body)
        record["response"] = {"received": received, "http_status": status, "body": bound(os.path.join(RESULTS, "response.body"))}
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
