"""The RECORD GATE of the SECOND time stamp (gate t3-second-stamp), used by check_t3_readiness.py. It is an ISOLATED one-request exception from the standing NOT_PREPARED refusal: it never changes the verdict of the full T3 or
of the first stamp.
IT VALIDATES RECORDS, NOT EVIDENCE: it checks forms, dates, digests of files and what the records say about each other. It sends nothing and verifies NO signature and NO certificate chain; a state that names a check or an
acceptance says that one is RECORDED, not that it happened or was sound.
States: NOT_DECLARED (no second_stamp block), PREPARED_FOR_OWNER_GO, GO_RECORDED (one request may be sent), ATTEMPTED (sent, no reply recorded), RESPONSE_RECORDED, FAILED_CHECK_RECORDED, PASSED_CHECK_RECORDED,
OWNER_ACCEPTANCE_RECORDED, INVALID.
Fail closed: an unknown, missing, duplicated or contradictory field, or any error while reading, is INVALID. A defect is printed as SECOND-FAIL <label>."""
import datetime, hashlib, json, os, re

import yaml

ENDPOINTS = {"FreeTSA": "https://freetsa.org/tsr"}                       # one authority, one endpoint: another needs a change of this table under review
SHA = re.compile(r"[0-9a-f]{64}")
DATE = re.compile(r"\d{4}-\d\d-\d\d")
TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
# AlgorithmIdentifier content: OID 2.16.840.1.101.3.4.2.1 (SHA-256) and NULL
SHA256_ALGORITHM = bytes.fromhex("06096086480165030402010500")
SUPERSEDED_REQUEST = "9a2a038890c4dad52c33a585a2407bd2a9081abf6be23ec14c10c4708d22c817"  # sent on 2026-12-11, its local right consumed on 2026-12-14: never again
BLOCK_KEYS = {"statement", "authority", "endpoint", "manifest", "request", "first_token_record", "waived", "independence_shown", "verification_profile", "recovery"}
GO_KEYS = {"go_format", "gate", "approved", "stated_by", "date", "reference", "prepared_digest", "executor", "authority", "endpoint", "manifest_sha256", "request_sha256", "max_requests", "waived", "full_t3_status",
           "implementation_commit", "execution_environment", "supersedes_request_sha256", "owner_acknowledges_unproven"}


class Invalid(Exception):
    pass


class _Strict(yaml.SafeLoader):
    """a YAML loader for decision records: a repeated key, a key that is not a scalar and an alias are refused instead of being resolved silently"""

    def compose_node(self, parent, index):
        need(not self.check_event(yaml.events.AliasEvent), "record.alias")
        return super().compose_node(parent, index)


def _mapping(loader, node):
    keys = [k.value for k, _ in node.value if isinstance(k, yaml.ScalarNode)]
    need(len(keys) == len(node.value), "record.key-form")
    need(len(keys) == len(set(keys)), "record.duplicate-key")
    return yaml.SafeLoader.construct_mapping(loader, node)


_Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def load(path):
    with open(path, "rb") as f:
        return yaml.load(f.read(), Loader=_Strict)


def need(ok, label):
    if not ok:
        raise Invalid(label)


def exact(d, keys, label):
    need(isinstance(d, dict) and set(d) == keys, label)


def inside(root, path, label):
    """the resolved file stays inside the resolved root: no symbolic link, absolute path or .. leads out of it"""
    need(os.path.realpath(path).startswith(os.path.realpath(root) + os.sep), label + ".outside")
    need(os.path.isfile(path), label + ".file")
    return path


def referenced(root, path, label):
    """a file a record names by a path relative to the root"""
    need(isinstance(path, str) and not os.path.isabs(path) and ".." not in path.split("/"), label + ".path")
    return inside(root, os.path.join(root, path), label)


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def read_bound(root, ref, label):
    """the bytes of a file named as {path, sha256}"""
    exact(ref, {"path", "sha256"}, label + ".form")
    data = read_bytes(referenced(root, ref["path"], label))
    need(hashlib.sha256(data).hexdigest() == ref["sha256"], label + ".digest")
    return data


def day(value, label):
    """a calendar date written as YYYY-MM-DD"""
    need(DATE.fullmatch(str(value)) is not None, label)
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError:
        raise Invalid(label)


def moment(value, label):
    """a UTC time written as YYYY-MM-DDTHH:MM:SSZ"""
    need(TIME.fullmatch(str(value)) is not None, label)
    try:
        return datetime.datetime.strptime(str(value), "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise Invalid(label)


def _tlv(data, pos, tag):
    """one DER element of the given tag at pos: (content, end). Lengths are definite and minimal."""
    need(len(data) >= pos + 2 and data[pos] == tag, "request.form")
    n, pos = data[pos + 1], pos + 2
    if n & 0x80:
        k = n & 0x7F
        need(k in (1, 2) and len(data) >= pos + k and data[pos] != 0, "request.form")
        n, pos = int.from_bytes(data[pos:pos + k], "big"), pos + k
        need(n >= 128, "request.form")
    need(len(data) >= pos + n, "request.form")
    return data[pos:pos + n], pos + n


def request_digest(data):
    """the message imprint of a TimeStampReq (RFC 3161) of EXACTLY the shape this gate admits: version 1, a SHA-256 imprint, no policy, one non-negative minimal nonce, certReq TRUE, no extensions, no trailing byte"""
    body, end = _tlv(data, 0, 0x30)
    need(end == len(data), "request.form")
    version, pos = _tlv(body, 0, 0x02)
    need(version == b"\x01", "request.form")
    imprint, pos = _tlv(body, pos, 0x30)
    algorithm, at = _tlv(imprint, 0, 0x30)
    need(algorithm == SHA256_ALGORITHM, "request.form")
    digest, at = _tlv(imprint, at, 0x04)
    need(at == len(imprint) and len(digest) == 32, "request.form")
    nonce, pos = _tlv(body, pos, 0x02)
    need(len(nonce) > 0 and nonce[0] < 0x80 and not (len(nonce) > 1 and nonce[0] == 0 and nonce[1] < 0x80), "request.form")
    cert_req, pos = _tlv(body, pos, 0x01)
    need(cert_req == b"\xff" and pos == len(body), "request.form")
    return digest


def prepared_digest(block, authority_conditions, amendment, first_go_bytes, expected_set):
    body = {"block": block, "authority_conditions": authority_conditions, "amendment": amendment,
            "first_go_sha256": hashlib.sha256(first_go_bytes).hexdigest(), "expected_set": expected_set}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def _prepared(ctx):
    """the block and its bindings; returns (block, digest)"""
    rec = load(ctx["record_path"])
    if "second_stamp" not in rec:
        return None, None
    b = rec["second_stamp"]
    exact(b, BLOCK_KEYS, "block.form")
    st = b["statement"]
    exact(st, {"kind", "date", "reference", "authenticity"}, "block.statement")
    need(st["kind"] == "owner_statement" and str(st["reference"]).strip() and str(st["authenticity"]).strip(), "block.statement")
    day(st["date"], "block.statement")
    need(b["independence_shown"] is False, "block.independence")           # nothing here can show that two authorities are independent
    name = b["authority"]
    need(isinstance(name, str) and name in ENDPOINTS, "authority.unknown")
    need(b["endpoint"] == ENDPOINTS[name], "authority.endpoint")
    have = {c.get("id"): c for c in rec["first_stamp"]["conditions"] + rec["conditions"]}
    conditions = [have.get(i) or {} for i in ctx["authorities"][name]]
    amendment = next((a for a in rec["amendments"] if a.get("id") == ctx["amended"].get(name) and a.get("status") == "confirmed"), None)
    # the gate knows only authorities that count under an amendment: no confirmed amendment, no request
    need(all(c.get("status") == "verified" for c in conditions) and amendment is not None, "authority.incomplete")
    for c in conditions:
        referenced(ctx["root"], c["evidence"]["path"], "authority.evidence")
    # the first stamp: recorded, valid, by ANOTHER authority, and the source of the only manifest that may be stamped
    need(ctx["first_state"] == "GO_RECORDED", "first.not-recorded")
    first_bytes = read_bytes(inside(ctx["root"], ctx["first_go_path"], "first.go"))
    first = load(ctx["first_go_path"])
    used = first.get("accepted_authorities")
    need(isinstance(used, list) and used and name not in used, "authority.same-as-first")
    manifest = read_bound(ctx["root"], b["manifest"], "manifest")
    need(b["manifest"]["sha256"] == first.get("manifest_sha256"), "manifest.not-the-first")
    token_record = b["first_token_record"]
    exact(token_record, {"path", "must_contain"}, "first.token-record")
    need(isinstance(token_record["must_contain"], str) and token_record["must_contain"].strip(), "first.token-record")
    need(token_record["must_contain"].encode("utf-8") in read_bytes(referenced(ctx["root"], token_record["path"], "first.token-record")), "first.token-record")
    # the request: the exact bytes, a complete RFC 3161 request for the digest of that manifest
    request = read_bound(ctx["root"], b["request"], "request")
    need(request_digest(request) == hashlib.sha256(manifest).digest(), "request.other-digest")
    # this request replaces one that must never be sent again; what is not known about that one is written out
    rc = b["recovery"]
    exact(rc, {"statement", "supersedes_request_sha256", "superseded_was_sent", "unproven", "incident_record"}, "recovery.form")
    ground = rc["statement"]
    exact(ground, {"kind", "date", "reference", "authenticity"}, "recovery.statement")
    need(ground["kind"] == "owner_statement" and str(ground["reference"]).strip() and str(ground["authenticity"]).strip(), "recovery.statement")
    day(ground["date"], "recovery.statement")
    need(rc["supersedes_request_sha256"] == SUPERSEDED_REQUEST, "recovery.supersedes")
    need(b["request"]["sha256"] != SUPERSEDED_REQUEST, "request.superseded")
    need(str(rc["superseded_was_sent"]).strip() and str(rc["unproven"]).strip(), "recovery.form")
    read_bound(ctx["root"], rc["incident_record"], "recovery.incident")
    # how the reply will be checked (addresses, certificates, pins, rules) is part of what the owner approves
    try:
        profile = json.loads(read_bound(ctx["root"], b["verification_profile"], "profile").decode("utf-8"))
        need(profile["authority"] == name and profile["endpoint"] == b["endpoint"], "profile.of-another-authority")
        for anchor in ("ca", "tsa"):
            read_bound(ctx["root"], {"path": profile[anchor]["file"], "sha256": profile[anchor]["sha256"]}, "profile.%s" % anchor)
    except (ValueError, KeyError, TypeError):
        raise Invalid("profile.form")
    # what is missing for the full T3 is written out, exactly
    need(isinstance(b["waived"], list) and sorted(map(str, b["waived"])) == sorted(ctx["open_pre"]), "waived.not-the-open-conditions")
    expected = sorted(({k: r.get(k) for k in ("id", "repo", "path", "ref", "commit")} for r in ctx["inventory"].get("open_records", [])), key=lambda r: str(r["id"]))
    digest = prepared_digest(b, conditions, amendment, first_bytes, expected)
    return b, digest


def _go(path, block, digest, full_state, first_go_path):
    """the date of a valid GO"""
    g = load(path)
    exact(g, GO_KEYS, "go.form")
    need(g["go_format"] == 1 and g["gate"] == "t3-second-stamp" and g["approved"] is True and g["stated_by"] == "owner", "go.form")
    need(str(g["reference"]).strip() and str(g["executor"]).strip(), "go.form")
    given = day(g["date"], "go.form")
    need(given >= day(block["statement"]["date"], "block.statement") and given >= day(load(first_go_path)["date"], "first.go-date"), "go.before-its-grounds")
    need(g["prepared_digest"] == digest, "go.digest")
    need(g["authority"] == block["authority"] and g["endpoint"] == block["endpoint"], "go.authority")
    need(g["manifest_sha256"] == block["manifest"]["sha256"], "go.manifest")
    need(g["request_sha256"] == block["request"]["sha256"], "go.request")
    need(type(g["max_requests"]) is int and g["max_requests"] == 1, "go.more-than-one-request")
    need(isinstance(g["waived"], list) and sorted(map(str, g["waived"])) == sorted(map(str, block["waived"])), "go.waived")
    need(g["full_t3_status"] == full_state, "go.full-status")
    # which code may act on this GO (the sender compares it with the checkout), and what the owner knows about the earlier request
    need(re.fullmatch(r"[0-9a-f]{40}", str(g["implementation_commit"])) is not None, "go.implementation")
    need(g["execution_environment"] == "clean-checkout", "go.environment")
    need(g["supersedes_request_sha256"] == block["recovery"]["supersedes_request_sha256"], "go.supersedes")
    need(g["owner_acknowledges_unproven"] is True, "go.unproven-not-acknowledged")
    return given


def _execution(path, go_path, root, block, given):
    e = load(path)
    need(isinstance(e, dict) and set(e) <= {"execution_format", "gate", "go_sha256", "attempts", "preflight", "response", "verification", "acceptance"} and {"execution_format", "gate", "go_sha256", "attempts", "preflight"} <= set(e), "execution.form")
    need(e["execution_format"] == 1 and e["gate"] == "t3-second-stamp", "execution.form")
    need(e["go_sha256"] == hashlib.sha256(read_bytes(go_path)).hexdigest(), "execution.other-go")
    a = e["attempts"]
    need(isinstance(a, list) and len(a) == 1, "execution.attempt-count")
    exact(a[0], {"sent", "request_sha256"}, "execution.attempt")
    need(a[0]["request_sha256"] == block["request"]["sha256"], "execution.attempt")
    sent = moment(a[0]["sent"], "execution.attempt")
    need(sent.date() >= given, "execution.before-the-go")
    # what the authority served before the attempt is kept, byte for byte
    kept = e["preflight"]
    need(isinstance(kept, dict) and {"ca", "tsa", "crl"} <= set(kept), "preflight.form")
    for name in sorted(map(str, kept)):
        read_bound(root, kept[name], "preflight")
    if "response" not in e:
        need("verification" not in e and "acceptance" not in e, "execution.order")
        return "ATTEMPTED"
    r = e["response"]
    need(isinstance(r, dict) and set(r) in ({"received", "http_status", "body"}, {"received", "transport_error"}), "response.form")
    received = moment(r["received"], "response.form")
    need(received >= sent, "response.before-the-attempt")
    body = None
    if "body" in r:
        need(type(r["http_status"]) is int, "response.form")
        body = read_bound(root, r["body"], "response")
    else:
        need(isinstance(r["transport_error"], str) and r["transport_error"].strip(), "response.form")
    if "verification" not in e:
        need("acceptance" not in e, "execution.order")
        return "RESPONSE_RECORDED"
    v = e["verification"]
    exact(v, {"result", "checked", "log"}, "verification.form")
    checked = moment(v["checked"], "verification.form")
    need(checked >= received, "verification.before-the-reply")
    need(v["result"] in ("passed", "failed"), "verification.form")
    need(body is not None and r["http_status"] == 200, "verification.without-token")
    log = read_bound(root, v["log"], "verification.log")
    lines = log.decode("utf-8", errors="replace").splitlines()
    if v["result"] == "failed":
        need("acceptance" not in e, "acceptance.of-a-failure")
        return "FAILED_CHECK_RECORDED"
    need("STAMP OK" in lines, "verification.log-says-otherwise")
    # the log names what it was made from: a log of another request, reply or manifest does not serve
    for name, value in (("request", block["request"]["sha256"]), ("response", r["body"]["sha256"]), ("manifest", block["manifest"]["sha256"])):
        need("%s_sha256: %s" % (name, value) in lines, "verification.log-of-something-else")
    need("implementation_commit: %s" % load(go_path)["implementation_commit"] in lines, "verification.log-of-another-implementation")
    need(bytes.fromhex(block["manifest"]["sha256"]) in body, "verification.token-other-digest")     # NOT a signature check: the gate validates records only
    if "acceptance" not in e:
        return "PASSED_CHECK_RECORDED"
    c = e["acceptance"]
    exact(c, {"stated_by", "date", "reference"}, "acceptance.form")
    need(c["stated_by"] == "owner" and str(c["reference"]).strip(), "acceptance.form")
    need(day(c["date"], "acceptance.form") >= checked.date(), "acceptance.before-the-check")
    return "OWNER_ACCEPTANCE_RECORDED"


def evaluate(ctx):
    """(state, label of the defect or None, prepared digest or None)"""
    try:
        need(not ctx["base_invalid"], "base.invalid")
        block, digest = _prepared(ctx)
        has_go, has_exec = os.path.lexists(ctx["go_path"]), os.path.lexists(ctx["execution_path"])
        for present, path, label in ((True, ctx["record_path"], "record"), (has_go, ctx["go_path"], "go"), (has_exec, ctx["execution_path"], "execution")):
            if present:
                inside(ctx["root"], path, label)
        if block is None:
            need(not has_go and not has_exec, "block.missing")
            return "NOT_DECLARED", None, None
        if not has_go:
            need(not has_exec, "execution.without-go")
            return "PREPARED_FOR_OWNER_GO", None, digest
        given = _go(ctx["go_path"], block, digest, ctx["full_state"], ctx["first_go_path"])
        if not has_exec:
            return "GO_RECORDED", None, digest
        return _execution(ctx["execution_path"], ctx["go_path"], ctx["root"], block, given), None, digest
    except Invalid as e:
        return "INVALID", str(e), None
    except Exception as e:  # fail closed: whatever cannot be judged is refused
        return "INVALID", "unreadable:%s" % type(e).__name__, None
