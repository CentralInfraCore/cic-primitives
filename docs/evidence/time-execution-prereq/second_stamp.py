"""The gate of the SECOND time stamp (gate t3-second-stamp), used by check_t3_readiness.py. It is an ISOLATED one-request exception from the standing NOT_PREPARED refusal: it never changes the verdict of the full T3 or
of the first stamp, and its best state is the acceptance of ONE token, not of T3. It checks FORM and bindings; it sends nothing and verifies no signature.
States: NOT_DECLARED (no second_stamp block), PREPARED_FOR_OWNER_GO, GO_RECORDED (one request may be sent), ATTEMPTED (sent, no reply recorded), RESPONSE_RECORDED, VERIFICATION_FAILED, VERIFIED, ACCEPTED, INVALID.
Fail closed: an unknown, missing, duplicated or contradictory field, or any error while reading, is INVALID. A defect is printed as SECOND-FAIL <label>."""
import hashlib, json, os, re

import yaml

ENDPOINTS = {"FreeTSA": "https://freetsa.org/tsr"}                       # one authority, one endpoint: another needs a change of this table under review
SHA = re.compile(r"[0-9a-f]{64}")
DATE = re.compile(r"\d{4}-\d\d-\d\d")
TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
# TimeStampReq, version 1, messageImprint SHA-256: the bytes between the outer length and the 32-byte digest
REQUEST_HEADER = bytes.fromhex("0201013031300d060960864801650304020105000420")
BLOCK_KEYS = {"statement", "authority", "endpoint", "manifest", "request", "first_token_record", "waived", "independence_shown"}
GO_KEYS = {"go_format", "gate", "approved", "stated_by", "date", "reference", "prepared_digest", "executor", "authority", "endpoint", "manifest_sha256", "request_sha256", "max_requests", "waived", "full_t3_status"}


class Invalid(Exception):
    pass


class _Strict(yaml.SafeLoader):
    """a YAML loader that refuses a repeated key instead of silently keeping the last one"""


def _mapping(loader, node, deep=False):
    keys = [loader.construct_object(k, deep=True) for k, _ in node.value]
    if len(keys) != len(set(keys)):
        raise Invalid("record.duplicate-key")
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def load(path):
    with open(path, "rb") as f:
        return yaml.load(f.read(), Loader=_Strict)


def need(ok, label):
    if not ok:
        raise Invalid(label)


def exact(d, keys, label):
    need(isinstance(d, dict) and set(d) == keys, label)


def read_bound(root, ref, label):
    """the bytes of a file named as {path, sha256}; the path stays under the root"""
    exact(ref, {"path", "sha256"}, label + ".form")
    path, sha = ref["path"], ref["sha256"]
    need(isinstance(path, str) and not os.path.isabs(path) and ".." not in path.split("/"), label + ".path")
    full = os.path.join(root, path)
    need(os.path.isfile(full), label + ".file")
    with open(full, "rb") as f:
        data = f.read()
    need(hashlib.sha256(data).hexdigest() == sha, label + ".digest")
    return data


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
    need(st["kind"] == "owner_statement" and DATE.fullmatch(str(st["date"])) and str(st["reference"]).strip() and str(st["authenticity"]).strip(), "block.statement")
    need(b["independence_shown"] is False, "block.independence")           # nothing here can show that two authorities are independent
    name = b["authority"]
    need(isinstance(name, str) and name in ENDPOINTS, "authority.unknown")
    need(b["endpoint"] == ENDPOINTS[name], "authority.endpoint")
    have = {c.get("id"): c for c in rec["first_stamp"]["conditions"] + rec["conditions"]}
    conditions = [have.get(i) or {} for i in ctx["authorities"][name]]
    amendment = next((a for a in rec["amendments"] if a.get("id") == ctx["amended"].get(name) and a.get("status") == "confirmed"), None)
    # the gate knows only authorities that count under an amendment: no confirmed amendment, no request
    need(all(c.get("status") == "verified" for c in conditions) and amendment is not None, "authority.incomplete")
    # the first stamp: recorded, valid, by ANOTHER authority, and the source of the only manifest that may be stamped
    need(ctx["first_state"] == "GO_RECORDED", "first.not-recorded")
    with open(ctx["first_go_path"], "rb") as f:
        first_bytes = f.read()
    first = load(ctx["first_go_path"])
    used = first.get("accepted_authorities")
    need(isinstance(used, list) and used and name not in used, "authority.same-as-first")
    manifest = read_bound(ctx["root"], b["manifest"], "manifest")
    need(b["manifest"]["sha256"] == first.get("manifest_sha256"), "manifest.not-the-first")
    token_record = b["first_token_record"]
    exact(token_record, {"path", "must_contain"}, "first.token-record")
    p = os.path.join(ctx["root"], str(token_record["path"]))
    need(os.path.isfile(p) and str(token_record["must_contain"]).strip(), "first.token-record")
    with open(p, encoding="utf-8", errors="replace") as f:
        need(token_record["must_contain"] in f.read(), "first.token-record")
    # the request: the exact bytes, asking for the digest of that manifest
    request = read_bound(ctx["root"], b["request"], "request")
    start = 2
    need(request[:1] == b"\x30" and request[start:start + len(REQUEST_HEADER)] == REQUEST_HEADER, "request.form")
    need(request[start + len(REQUEST_HEADER):start + len(REQUEST_HEADER) + 32] == hashlib.sha256(manifest).digest(), "request.other-digest")
    # what is missing for the full T3 is written out, exactly
    need(isinstance(b["waived"], list) and sorted(map(str, b["waived"])) == sorted(ctx["open_pre"]), "waived.not-the-open-conditions")
    expected = sorted(({k: r.get(k) for k in ("id", "repo", "path", "ref", "commit")} for r in ctx["inventory"].get("open_records", [])), key=lambda r: str(r["id"]))
    digest = prepared_digest(b, conditions, amendment, first_bytes, expected)
    return b, digest


def _go(path, block, digest, full_state):
    g = load(path)
    exact(g, GO_KEYS, "go.form")
    need(g["go_format"] == 1 and g["gate"] == "t3-second-stamp" and g["approved"] is True and g["stated_by"] == "owner", "go.form")
    need(DATE.fullmatch(str(g["date"])) and str(g["reference"]).strip() and str(g["executor"]).strip(), "go.form")
    need(g["prepared_digest"] == digest, "go.digest")
    need(g["authority"] == block["authority"] and g["endpoint"] == block["endpoint"], "go.authority")
    need(g["manifest_sha256"] == block["manifest"]["sha256"], "go.manifest")
    need(g["request_sha256"] == block["request"]["sha256"], "go.request")
    need(type(g["max_requests"]) is int and g["max_requests"] == 1, "go.more-than-one-request")
    need(isinstance(g["waived"], list) and sorted(map(str, g["waived"])) == sorted(map(str, block["waived"])), "go.waived")
    need(g["full_t3_status"] == full_state, "go.full-status")


def _execution(path, go_path, root, block):
    e = load(path)
    need(isinstance(e, dict) and set(e) <= {"execution_format", "gate", "go_sha256", "attempts", "response", "verification", "acceptance"} and {"execution_format", "gate", "go_sha256", "attempts"} <= set(e), "execution.form")
    need(e["execution_format"] == 1 and e["gate"] == "t3-second-stamp", "execution.form")
    with open(go_path, "rb") as f:
        need(e["go_sha256"] == hashlib.sha256(f.read()).hexdigest(), "execution.other-go")
    a = e["attempts"]
    need(isinstance(a, list) and len(a) == 1, "execution.attempt-count")
    exact(a[0], {"sent", "request_sha256"}, "execution.attempt")
    need(TIME.fullmatch(str(a[0]["sent"])) and a[0]["request_sha256"] == block["request"]["sha256"], "execution.attempt")
    if "response" not in e:
        need("verification" not in e and "acceptance" not in e, "execution.order")
        return "ATTEMPTED"
    r = e["response"]
    need(isinstance(r, dict) and set(r) in ({"http_status", "body"}, {"transport_error"}), "response.form")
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
    exact(v, {"result", "log"}, "verification.form")
    need(v["result"] in ("passed", "failed"), "verification.form")
    need(body is not None and r["http_status"] == 200, "verification.without-token")
    log = read_bound(root, v["log"], "verification.log")
    lines = log.decode("utf-8", errors="replace").splitlines()
    if v["result"] == "failed":
        need("acceptance" not in e, "acceptance.of-a-failure")
        return "VERIFICATION_FAILED"
    need("STAMP OK" in lines, "verification.log-says-otherwise")
    need(bytes.fromhex(block["manifest"]["sha256"]) in body, "verification.token-other-digest")     # not a signature check: verify.sh does that
    if "acceptance" not in e:
        return "VERIFIED"
    c = e["acceptance"]
    exact(c, {"stated_by", "date", "reference"}, "acceptance.form")
    need(c["stated_by"] == "owner" and DATE.fullmatch(str(c["date"])) and str(c["reference"]).strip(), "acceptance.form")
    return "ACCEPTED"


def evaluate(ctx):
    """(state, label of the defect or None, prepared digest or None)"""
    try:
        need(not ctx["base_invalid"], "base.invalid")
        block, digest = _prepared(ctx)
        has_go, has_exec = os.path.lexists(ctx["go_path"]), os.path.lexists(ctx["execution_path"])
        if block is None:
            need(not has_go and not has_exec, "block.missing")
            return "NOT_DECLARED", None, None
        if not has_go:
            need(not has_exec, "execution.without-go")
            return "PREPARED_FOR_OWNER_GO", None, digest
        _go(ctx["go_path"], block, digest, ctx["full_state"])
        if not has_exec:
            return "GO_RECORDED", None, digest
        return _execution(ctx["execution_path"], ctx["go_path"], ctx["root"], block), None, digest
    except Invalid as e:
        return "INVALID", str(e), None
    except Exception as e:  # fail closed: whatever cannot be judged is refused
        return "INVALID", "unreadable:%s" % type(e).__name__, None
