"""The ONE sender of the second time stamp. It sends only when the repository's gate says so (check_t3_readiness.py --second-may-send), and it consumes the right to send ATOMICALLY before the first byte leaves.
It runs only from a checkout whose code equals the commit the GO names; outside --loopback also only as `python3 -I`, with no redirecting environment variable, and its claim directory comes from the password database.
Order: gate verdict, preflight (downloads and compares the authority's certificates, CRL and policy pages; a failure consumes nothing), claim, execution record, ONE request without redirect or retry, reply record.
THE CLAIM is keyed by the digest of the request bytes, so neither editing the GO nor deleting the execution record gives the right back. It is taken in two places, each by an atomic create: a file in the user's state
directory and a Git ref of this repository. Either one refuses, and so does a claim of any other request than the superseded one. TRUST BOUNDARY: one user on one machine and one repository; removing both, or sending from another machine or with another tool, is outside what this can prevent.
Exit: 0 a token reply is recorded, 1 sent but no token (never repeat), 3 nothing was sent. --loopback URL (tests only) replaces the authority with a server on 127.0.0.1; no other host is accepted, a live request is never sent and XDG_STATE_HOME must be a directory of its own."""
import datetime, hashlib, http.client, json, os, pwd, subprocess, sys, tempfile, urllib.error, urllib.parse, urllib.request

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
PREREQ = os.path.join(ROOT, "docs", "evidence", "time-execution-prereq")
sys.dont_write_bytecode = True                      # -I ignores the environment: nothing is written beside the reviewed code
sys.path.insert(0, PREREQ)
import second_stamp as gate

D = os.path.join(ROOT, "docs", "design", "time-evidence")
RECORD, GO, EXECUTION = (os.path.join(D, n) for n in ("t3-execution-prerequisites.yaml", "t3-second-stamp-go.yaml", "t3-second-stamp-execution.yaml"))
RESULTS = os.path.join(HERE, "results")
PREFLIGHT_LIMIT = 8 * 1024 * 1024
REPLY_LIMIT = 1024 * 1024
# nothing but the CA file given on the command line is trusted: no system store, no SSL_CERT_DIR
TRUST_ONLY = ("-no-CApath", "-no-CAstore")
# the requests of this repository that are real: a --loopback (test) run never sends them
LIVE_REQUESTS = (gate.SUPERSEDED_REQUEST, "6542cf10ed3900facbee609124977729c3522ff0d20165fc6723868a67948410")
REFS = "refs/t3-second-stamp/"
CODE_DIRS = ("docs/evidence/time-second-stamp", "docs/evidence/time-execution-prereq")
REDIRECTING = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE", "LD_PRELOAD", "LD_LIBRARY_PATH", "SSL_CERT_FILE", "SSL_CERT_DIR", "OPENSSL_CONF", "OPENSSL_MODULES",
               "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")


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


def real_state_dir():
    """from the password database: no environment variable moves it"""
    return os.path.join(pwd.getpwuid(os.getuid()).pw_dir, ".local", "state", "cic-t3")


def state_dir(loopback):
    if loopback is None:
        return real_state_dir()
    chosen = os.environ.get("XDG_STATE_HOME")
    if not chosen or os.path.realpath(os.path.join(chosen, "cic-t3")) == os.path.realpath(real_state_dir()):
        raise Refused("--loopback needs an XDG_STATE_HOME of its own")
    return os.path.join(chosen, "cic-t3")


def claim_places(request_sha, directory):
    return os.path.join(directory, request_sha + ".claim"), REFS + request_sha


def no_other_attempt(request_sha, directory):
    """one further attempt after the superseded request: any trace of another one stops here. The superseded request's own claim stays where it is and is not touched"""
    refs = git("for-each-ref", "--format=%(refname)", REFS)
    if refs.returncode:
        raise Refused("the claims of the repository cannot be read")
    found = set(refs.stdout.decode().split())
    found = {name[len(REFS):] for name in found} | ({n[:-len(".claim")] for n in os.listdir(directory) if n.endswith(".claim")} if os.path.isdir(directory) else set())
    if request_sha in found:
        raise Refused("the right to send this request is already used (%s or %s%s)" % (claim_places(request_sha, directory)[0], REFS, request_sha))
    others = sorted(found - {gate.SUPERSEDED_REQUEST})
    if others:
        raise Refused("another attempt under this gate exists (%s); a further one needs a new decision" % ", ".join(others))


def claim(request_sha, note, directory):
    """take the one right to send this request; whatever fails afterwards, it stays taken"""
    path, ref = claim_places(request_sha, directory)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    try:
        create(path, note)
    except FileExistsError:
        raise Refused("the right to send this request is already used (%s)" % path)
    blob = git("hash-object", "-w", "--stdin", data=note)
    if blob.returncode or git("update-ref", ref, blob.stdout.decode().strip(), "0" * 40).returncode:
        raise Refused("the claim could not be recorded in the repository; the right is treated as used")


def clean_environment():
    """outside --loopback: isolated mode and no variable that changes what is loaded, trusted or contacted"""
    if not sys.flags.isolated:
        raise Refused("run it as: python3 -I %s" % os.path.basename(sys.argv[0]))
    present = sorted(n for n in REDIRECTING if os.environ.get(n))
    if present:
        raise Refused("the environment is not clean: %s" % ", ".join(present))


def reviewed_code(commit, programs_only=False):
    """the programs in this checkout are those of the commit the GO names; nothing was put beside them. programs_only: a changed data file is not judged here (the offline check compares those by digest)"""
    if git("merge-base", "--is-ancestor", commit, "HEAD").returncode:
        raise Refused("the commit the GO names is not part of this checkout")
    paths = [d + "/*.py" for d in CODE_DIRS] if programs_only else list(CODE_DIRS)
    if git("diff", "--quiet", commit, "--", *paths).returncode:
        raise Refused("the code differs from the commit the GO names")
    status = git("status", "--porcelain", "--untracked-files=all", "--ignored", "--", *CODE_DIRS)
    # results/ holds what a run downloads and receives: data, nothing imports from there
    # changed files are git diff's job; this looks only for files that are NOT of the commit (untracked, ignored)
    extra = [line[3:] for line in status.stdout.decode().splitlines() if line[:2] in ("??", "!!") and "__pycache__" not in line and not line[3:].startswith(CODE_DIRS[0] + "/results/")]
    if status.returncode or extra:
        raise Refused("there are files beside the reviewed code: %s" % ", ".join(extra[:3]))


def never_live_in_a_test(loopback, request_sha):
    if loopback is not None and request_sha in LIVE_REQUESTS:
        raise Refused("--loopback never sends a live request: a test uses a synthetic one")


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
    served = fetch(rebase(pins["crl"]["url"], loopback), timeout)
    keep("crl-der", served)     # the served bytes as they came, PEM or DER: "crl-der" is only the name of this entry in the record
    kept["crl"] = os.path.join(folder, "crl")
    form = "PEM" if served.startswith(b"-----BEGIN X509 CRL-----") else "DER"
    converted = subprocess.run(["openssl", "crl", "-inform", form, "-out", kept["crl"]], input=served, capture_output=True, timeout=60)
    if converted.returncode or subprocess.run(["openssl", "verify", *TRUST_ONLY, "-purpose", "timestampsign", "-crl_check", "-CRLfile", kept["crl"], "-CAfile", os.path.join(ROOT, pins["ca"]["file"]),
                                               os.path.join(ROOT, pins["tsa"]["file"])], capture_output=True, timeout=60).returncode:
        raise Refused("the certificate does not verify against the fresh CRL")
    return kept


def may_send():
    r = subprocess.run([sys.executable, "-I", "-B", os.path.join(PREREQ, "check_t3_readiness.py"), "--second-may-send"], capture_output=True, text=True, timeout=120)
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
    if loopback is None:
        clean_environment()
    may_send()
    block, pins, approved = snapshot()
    request = approved[os.path.join(ROOT, block["request"]["path"])]
    request_sha = sha(request)
    never_live_in_a_test(loopback, request_sha)
    directory = state_dir(loopback)
    commit = gate.load(GO)["implementation_commit"]
    reviewed_code(commit)
    no_other_attempt(request_sha, directory)
    endpoint = rebase(block["endpoint"], loopback)
    folder = os.path.join(RESULTS, "preflight", "%s-%d" % (now().replace(":", ""), os.getpid()))
    os.makedirs(folder)
    kept = preflight(pins, loopback, folder, timeout)
    # the gate again, on the same files as before: what is executed is what was approved
    may_send()
    if snapshot()[2] != approved:
        raise Refused("the records changed during the preflight")
    reviewed_code(commit)
    # a reply that could not be saved after sending would be lost: what is left of an earlier attempt stops this one first
    for name in ("response.body", "response.incomplete"):
        if os.path.lexists(os.path.join(RESULTS, name)):
            raise Refused("%s is already there: an attempt was made" % name)
    go_sha = sha(approved[GO])
    attempt = {"sent": now(), "request_sha256": block["request"]["sha256"]}
    note = dict(attempt, go_sha256=go_sha, pid=os.getpid(), implementation_commit=commit, mode="loopback" if loopback is not None else "authority")
    claim(request_sha, json.dumps(note, sort_keys=True).encode("utf-8"), directory)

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
