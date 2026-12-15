"""Self-test of the second-stamp gate (second_stamp.py): every state, every refusal, and that no state of it moves the verdict of the full T3 or of the first stamp. Each case runs check_t3_readiness.py on a COPY of docs/ in a
temporary root. A refusal counts only when the second verdict is INVALID, the intended SECOND-FAIL label is printed and --second-may-send exits 1. Exit: 0 all as expected, 1 otherwise, 2 the self-test could not run."""
import copy, hashlib, json, os, shutil, subprocess, sys, tempfile

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
CHECK = os.path.join(HERE, "check_t3_readiness.py")
D = os.path.join("docs", "design", "time-evidence")
REC, FIRSTGO = os.path.join(D, "t3-execution-prerequisites.yaml"), os.path.join(D, "t3-first-stamp-go.yaml")
INV = os.path.join("docs", "evidence", "time-expiry-inventory", "results", "inventory.json")
bad = 0
OUTSIDE = []
PINNED = "2d96533f22d6ccd348bb8d5dda0a761f11a2cb889500ff08c12c00b6842f9b3e"


def report(label, ok, extra=""):
    global bad
    print("%-112s %s %s" % (label, "OK" if ok else "FAIL", "" if ok else extra))
    bad += not ok


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Case:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        shutil.copytree(os.path.join(ROOT, "docs"), os.path.join(self.root, "docs"), ignore=shutil.ignore_patterns("__pycache__", "*.bundle"))
        self.go_path = os.path.join(self.root, "second-go.yaml")
        self.exec_path = os.path.join(self.root, "second-execution.yaml")

    def path(self, rel):
        return os.path.join(self.root, rel)

    def read(self, rel):
        with open(self.path(rel), "rb") as f:
            return f.read()

    def write(self, rel, data):
        os.makedirs(os.path.dirname(self.path(rel)), exist_ok=True)
        with open(self.path(rel), "wb") as f:
            f.write(data)

    def record(self, mut):
        r = yaml.safe_load(self.read(REC)); mut(r)
        self.write(REC, yaml.safe_dump(r, sort_keys=False, allow_unicode=True).encode("utf-8"))

    def block(self):
        return yaml.safe_load(self.read(REC))["second_stamp"]

    def run(self, *extra):
        args = ["--record", self.path(REC), "--inventory", self.path(INV), "--root", self.root, "--go", self.path("no-go.yaml"), "--first-go", self.path(FIRSTGO), "--second-go", self.go_path, "--second-execution", self.exec_path]
        r = subprocess.run([sys.executable, CHECK] + args + list(extra), capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def give_go(self, mut=None, text=None):
        _, o = self.run("--second-digest")
        digest = [l for l in o.splitlines() if l.startswith("second prepared_digest: ")][-1].split(": ")[1]
        b = self.block()
        g = {"go_format": 1, "gate": "t3-second-stamp", "approved": True, "stated_by": "owner", "date": "2026-12-15", "reference": "fixture", "prepared_digest": digest, "executor": "fixture", "authority": b["authority"],
             "endpoint": b["endpoint"], "manifest_sha256": b["manifest"]["sha256"], "request_sha256": b["request"]["sha256"], "max_requests": 1, "waived": list(b["waived"]), "full_t3_status": "NOT_PREPARED", "implementation_commit": "a" * 40, "execution_environment": "clean-checkout",
             "supersedes_request_sha256": b["recovery"]["supersedes_request_sha256"], "owner_acknowledges_unproven": True}
        if mut:
            mut(g)
        with open(self.go_path, "w", encoding="utf-8") as f:
            f.write(text(g) if text else yaml.safe_dump(g, sort_keys=False))

    def execute(self, upto, mut=None, status=200, body=None, log=None, result="passed", without=None):
        b = self.block()
        with open(self.go_path, "rb") as f:
            gsha = sha(f.read())
        e = {"execution_format": 1, "gate": "t3-second-stamp", "go_sha256": gsha, "attempts": [{"sent": "2026-12-15T10:00:00Z", "request_sha256": b["request"]["sha256"]}], "preflight": {}}
        for name in ("ca", "tsa", "crl"):
            data = b"fixture " + name.encode()
            self.write("evidence/preflight/" + name, data)
            e["preflight"][name] = {"path": "evidence/preflight/" + name, "sha256": sha(data)}
        if upto >= 2:
            token = b"fixture token " + bytes.fromhex(b["manifest"]["sha256"]) if body is None else body
            self.write("evidence/reply.bin", token)
            e["response"] = {"received": "2026-12-15T10:00:05Z", "http_status": status, "body": {"path": "evidence/reply.bin", "sha256": sha(token)}}
        if upto >= 3:
            if log is None:
                token_sha = e["response"]["body"]["sha256"]
                named = [("request", b["request"]["sha256"]), ("response", token_sha), ("manifest", b["manifest"]["sha256"])]
                log = "".join("%s_sha256: %s\n" % (n, "0" * 64 if n == without else v) for n, v in named).encode() + b"STAMP OK\n"
                if without != "implementation":
                    with open(self.go_path, encoding="utf-8") as f:
                        log += ("implementation_commit: %s\n" % yaml.safe_load(f)["implementation_commit"]).encode()
            self.write("evidence/verify.log", log)
            e["verification"] = {"checked": "2026-12-15T10:05:00Z", "result": result, "log": {"path": "evidence/verify.log", "sha256": sha(log)}}
        if upto >= 4:
            e["acceptance"] = {"stated_by": "owner", "date": "2026-12-15", "reference": "fixture"}
        if mut:
            mut(e)
        with open(self.exec_path, "w", encoding="utf-8") as f:
            f.write(yaml.safe_dump(e, sort_keys=False))


def lines(o):
    return {l.split(": ", 1)[0]: l.split(": ", 1)[1] for l in o.splitlines() if l.startswith("T3 ")}


def state_case(label, want, setup, may_send=False):
    c = Case()
    setup(c)
    rc, o = c.run("--second-may-send")
    v = lines(o)
    ok = v.get("T3 second time stamp") == want and rc == (0 if may_send else 1) and "SECOND-FAIL" not in o and v.get("T3 time-stamping") == "NOT_PREPARED" and v.get("T3 first time stamp") == "GO_RECORDED" and "\nFAIL-EXPECT" not in "\n" + o
    report("state: " + label, ok, "rc=%d %s" % (rc, v))


def refusal(label, needle, setup, others=True):
    """others: the first stamp and the full T3 keep their verdicts (false where the case itself breaks them)"""
    c = Case()
    setup(c)
    rc, o = c.run("--second-may-send")
    v = lines(o)
    ok = v.get("T3 second time stamp") == "INVALID" and ("SECOND-FAIL %s" % needle) in o.splitlines() and rc == 1
    if others:
        ok = ok and v.get("T3 time-stamping") == "NOT_PREPARED" and v.get("T3 first time stamp") == "GO_RECORDED"
    report("refused: " + label, ok, "rc=%d %s %s" % (rc, v, [l for l in o.splitlines() if "FAIL" in l]))


def go(c, **kw):
    c.give_go(**kw)


def ran(upto, **kw):
    def setup(c):
        c.give_go(); c.execute(upto, **kw)
    return setup


def main():
    # ---- the states
    state_case("the real record, no GO: PREPARED_FOR_OWNER_GO, sending refused", "PREPARED_FOR_OWNER_GO", lambda c: None)
    state_case("a valid GO: GO_RECORDED, the only state that permits sending", "GO_RECORDED", go, may_send=True)
    state_case("sent, no reply recorded: ATTEMPTED, a second attempt refused", "ATTEMPTED", ran(1))
    state_case("HTTP 500: RESPONSE_RECORDED, a repetition refused", "RESPONSE_RECORDED", ran(2, status=500, body=b"error"))
    state_case("transport error: RESPONSE_RECORDED", "RESPONSE_RECORDED", ran(1, mut=lambda e: e.__setitem__("response", {"received": "2026-12-15T10:01:30Z", "transport_error": "curl 28"})))
    state_case("a token, not verified yet: RESPONSE_RECORDED", "RESPONSE_RECORDED", ran(2))
    state_case("a failed check recorded", "FAILED_CHECK_RECORDED", ran(3, result="failed", log=b"Verification: FAILED\n"))
    state_case("a passed check recorded, not yet accepted", "PASSED_CHECK_RECORDED", ran(3))
    state_case("the owner's acceptance recorded, the full T3 still NOT_PREPARED", "OWNER_ACCEPTANCE_RECORDED", ran(4))
    def no_block(c):
        c.record(lambda r: r.pop("second_stamp"))
    state_case("no second_stamp block and no files: NOT_DECLARED", "NOT_DECLARED", no_block)

    # ---- the block
    def blk(fn):
        return lambda c: c.record(lambda r: fn(r["second_stamp"]))
    refusal("an unknown field in the block", "block.form", blk(lambda b: b.__setitem__("note", "x")))
    refusal("a missing field in the block", "block.form", blk(lambda b: b.pop("waived")))
    refusal("the statement is not the owner's", "block.statement", blk(lambda b: b["statement"].__setitem__("kind", "reviewer_recommendation")))
    PINS = "docs/evidence/time-second-stamp/pins.json"
    ANCHORS = {"ca": "docs/evidence/time-second-stamp/anchors/ca.pem", "tsa": "docs/evidence/time-second-stamp/anchors/tsa.crt"}
    def profile(change, raw=None):
        def act(c):
            data = raw
            if data is None:
                p = json.loads(c.read(PINS))
                change(p)
                data = json.dumps(p).encode()
            c.write(PINS, data)
            c.record(lambda r: r["second_stamp"]["verification_profile"].__setitem__("sha256", sha(data)))
        return act
    refusal("the profile changed without being named anew", "profile.digest", lambda c: c.write(PINS, c.read(PINS) + b" "))
    refusal("no profile file", "profile.file", lambda c: os.remove(c.path(PINS)))
    refusal("the profile reference has a further field", "profile.form", blk(lambda b: b["verification_profile"].__setitem__("note", "x")))
    refusal("a profile that is not JSON", "profile.form", profile(None, raw=b"not json"))
    refusal("a profile that is a list", "profile.form", profile(None, raw=b"[]"))
    refusal("a profile without anchors", "profile.form", profile(lambda p: p.pop("ca")))
    refusal("a profile of another authority", "profile.of-another-authority", profile(lambda p: p.__setitem__("authority", "Other")))
    refusal("a profile of another endpoint", "profile.of-another-authority", profile(lambda p: p.__setitem__("endpoint", "https://example.invalid/tsr")))
    for anchor, rel in ANCHORS.items():
        refusal("the %s anchor changed" % anchor, "profile.%s.digest" % anchor, lambda c, rel=rel: c.write(rel, b"x"))
        refusal("a %s anchor outside the repository" % anchor, "profile.%s.path" % anchor, profile(lambda p, anchor=anchor: p[anchor].__setitem__("file", "../x")))
    def reprofiled(c):
        c.give_go()
        profile(lambda p: p.__setitem__("crl", {"url": "https://example.invalid/x"}))(c)
    refusal("the profile changed and named anew after the GO", "go.digest", reprofiled)
    # ---- the recovery: one request replaces one that is never sent again
    def rec(fn):
        return blk(lambda b: fn(b["recovery"]))
    refusal("no recovery written out", "block.form", blk(lambda b: b.pop("recovery")))
    refusal("an unknown field in the recovery", "recovery.form", rec(lambda r: r.__setitem__("note", "x")))
    refusal("the recovery statement is not the owner's", "recovery.statement", rec(lambda r: r["statement"].__setitem__("kind", "reviewer_recommendation")))
    refusal("an unknown field in the recovery statement", "recovery.statement", rec(lambda r: r["statement"].__setitem__("note", "x")))
    for field in ("reference", "authenticity"):
        refusal("the recovery statement without a %s" % field, "recovery.statement", rec(lambda r, field=field: r["statement"].__setitem__(field, " ")))
    refusal("the recovery statement dated on a day that does not exist", "recovery.statement", rec(lambda r: r["statement"].__setitem__("date", "2026-12-32")))
    refusal("another superseded request", "recovery.supersedes", rec(lambda r: r.__setitem__("supersedes_request_sha256", "0" * 64)))
    for field in ("superseded_was_sent", "unproven"):
        refusal("the recovery without %s" % field, "recovery.form", rec(lambda r, field=field: r.__setitem__(field, "")))
    refusal("the incident record changed", "recovery.incident.digest", rec(lambda r: r["incident_record"].__setitem__("sha256", "0" * 64)))
    refusal("no incident record file", "recovery.incident.file", rec(lambda r: r["incident_record"].__setitem__("path", "docs/none")))
    refusal("the incident record outside the repository", "recovery.incident.path", rec(lambda r: r["incident_record"].__setitem__("path", "../x")))
    def superseded(c):
        old = "docs/evidence/time-second-stamp/request.tsq"
        c.record(lambda r: r["second_stamp"].__setitem__("request", {"path": old, "sha256": sha(c.read(old))}))
    refusal("the superseded request named as the request", "request.superseded", superseded)
    for label, needle, changed in (("a commit id that is short", "go.implementation", {"implementation_commit": "a" * 39}), ("a commit id that is not hexadecimal", "go.implementation", {"implementation_commit": "A" * 40}),
                                   ("another execution environment", "go.environment", {"execution_environment": "any"}), ("another superseded request in the GO", "go.supersedes", {"supersedes_request_sha256": "0" * 64}),
                                   ("what is unproven not acknowledged", "go.unproven-not-acknowledged", {"owner_acknowledges_unproven": False}), ("acknowledged as a text", "go.unproven-not-acknowledged", {"owner_acknowledges_unproven": "true"})):
        refusal("the GO with " + label, needle, lambda c, changed=changed: c.give_go(mut=lambda g: g.update(changed)))
    for field in ("implementation_commit", "execution_environment", "supersedes_request_sha256", "owner_acknowledges_unproven"):
        refusal("a GO without %s" % field, "go.form", lambda c, field=field: c.give_go(mut=lambda g: g.pop(field)))
    refusal("independence claimed as shown", "block.independence", blk(lambda b: b.__setitem__("independence_shown", True)))
    refusal("an authority the gate does not know", "authority.unknown", blk(lambda b: b.__setitem__("authority", "DigiCert")))
    refusal("another endpoint", "authority.endpoint", blk(lambda b: b.__setitem__("endpoint", "https://example.invalid/tsr")))
    refusal("the authority's conditions are not all verified (the first stamp's own GO no longer binds)", "base.invalid", lambda c: c.record(lambda r: [x.update(status="open", evidence=None) for x in r["first_stamp"]["conditions"] if x["id"] == "C-FT-4"]), others=False)
    def same(c):
        g = yaml.safe_load(c.read(FIRSTGO)); g["accepted_authorities"] = ["Stamper", "FreeTSA"]
        c.write(FIRSTGO, yaml.safe_dump(g, sort_keys=False).encode("utf-8"))
    refusal("the same authority as the first stamp", "authority.same-as-first", same)
    refusal("no first-stamp GO", "first.not-recorded", lambda c: os.remove(c.path(FIRSTGO)), others=False)
    refusal("the recorded manifest modified by one byte", "base.invalid", lambda c: c.write(c.block()["manifest"]["path"], c.read(c.block()["manifest"]["path"]) + b"\n"), others=False)
    def modified_copy(c):
        c.write("evidence/copy.txt", c.read(c.block()["manifest"]["path"]) + b"\n")
        c.record(lambda r: r["second_stamp"]["manifest"].__setitem__("path", "evidence/copy.txt"))
    refusal("a manifest modified by one byte under the recorded digest", "manifest.digest", modified_copy)
    def other_manifest(c):
        c.write("evidence/other-manifest.txt", b"another manifest\n")
        c.record(lambda r: r["second_stamp"].__setitem__("manifest", {"path": "evidence/other-manifest.txt", "sha256": sha(b"another manifest\n")}))
    refusal("another manifest, correctly hashed, than the first stamp's", "manifest.not-the-first", other_manifest)
    refusal("a manifest path leaving the root", "manifest.path", blk(lambda b: b["manifest"].__setitem__("path", "../x")))
    refusal("the first token record does not hold the token", "first.token-record", blk(lambda b: b["first_token_record"].__setitem__("must_contain", "0" * 64)))
    refusal("the request modified", "request.digest", lambda c: c.write(c.block()["request"]["path"], c.read(c.block()["request"]["path"]) + b"x"))
    def request_as(data):
        def setup(c):
            c.write("evidence/r.tsq", data(c.read(c.block()["request"]["path"])))
            c.record(lambda r: r["second_stamp"].__setitem__("request", {"path": "evidence/r.tsq", "sha256": sha(c.read("evidence/r.tsq"))}))
        return setup
    refusal("a request over another digest", "request.other-digest", request_as(lambda d: d[:24] + bytes([d[24] ^ 1]) + d[25:]))
    refusal("bytes that are not a time-stamp request", "request.form", request_as(lambda d: b"hello"))
    refusal("a missing condition not written out", "waived.not-the-open-conditions", blk(lambda b: b["waived"].pop()))
    refusal("a condition written out that is not missing", "waived.not-the-open-conditions", blk(lambda b: b["waived"].append("C-Q3-1")))
    def dup_block(c):
        c.write(REC, c.read(REC) + b"\nsecond_stamp: {authority: FreeTSA}\n")
    refusal("the block written twice (a contradiction a plain YAML load would hide)", "record.duplicate-key", dup_block)

    # ---- the module called directly: what the base checker would refuse first
    sys.path.insert(0, HERE)
    import check_t3_readiness as checker
    import second_stamp
    def direct(label, want, change):
        c = Case(); c.give_go()
        with open(c.path(INV), "rb") as f:
            inventory = yaml.safe_load(f)
        ctx = {"record_path": c.path(REC), "root": c.root, "go_path": c.go_path, "execution_path": c.exec_path, "first_go_path": c.path(FIRSTGO), "first_state": "GO_RECORDED", "base_invalid": False, "full_state": "NOT_PREPARED",
               "open_pre": c.block()["waived"], "authorities": checker.FIRST_AUTHORITIES, "amended": checker.AMENDED_AUTHORITIES, "inventory": inventory}
        change(ctx, c)
        got = second_stamp.evaluate(ctx)
        report("direct: " + label, got[0] == "INVALID" and got[1] == want, str(got[:2]))
    def cond_of(cid, **kw):
        return lambda x, c: c.record(lambda r: next(y for y in r["first_stamp"]["conditions"] if y["id"] == cid).update(**kw))
    direct("a condition of the authority is open", "authority.incomplete", cond_of("C-FT-4", status="open", evidence=None))
    direct("the amendment the authority counts under is only proposed", "authority.incomplete", lambda x, c: c.record(lambda r: r["amendments"][0].update(status="proposed")))
    direct("a condition of the authority is gone", "authority.incomplete", lambda x, c: c.record(lambda r: r["first_stamp"].__setitem__("conditions", [y for y in r["first_stamp"]["conditions"] if y["id"] != "C-FT-4"])))
    direct("a first stamp that is only prepared", "first.not-recorded", lambda x, c: x.update(first_state="PREPARED_FOR_OWNER_GO"))
    direct("a base record that is invalid", "base.invalid", lambda x, c: x.update(base_invalid=True))
    direct("the authority's verified conditions differ from the ones the GO bound", "go.digest", cond_of("C-FT-4", verified_on="2026-12-12"))
    direct("the amendment differs from the one the GO bound", "go.digest", lambda x, c: c.record(lambda r: r["amendments"][0].update(changes="changed")))
    direct("the expected set of open records differs from the one the GO bound", "go.digest", lambda x, c: x["inventory"]["open_records"].pop())

    # ---- the GO
    def go_with(**kw):
        return lambda c: c.give_go(mut=lambda g: g.update(kw))
    refusal("not approved", "go.form", go_with(approved=False))
    refusal("approved written as a string", "go.form", go_with(approved="yes"))
    refusal("not stated by the owner", "go.form", go_with(stated_by="reviewer"))
    refusal("the gate of the first stamp", "go.form", go_with(gate="t3-first-stamp"))
    refusal("an unknown field", "go.form", go_with(note="x"))
    refusal("a missing field", "go.form", lambda c: c.give_go(mut=lambda g: g.pop("executor")))
    refusal("another prepared state", "go.digest", go_with(prepared_digest="0" * 64))
    def changed_after(c):
        c.give_go(); c.record(lambda r: r["second_stamp"]["statement"].__setitem__("reference", "changed"))
    refusal("the block changed after the GO", "go.digest", changed_after)
    refusal("another authority in the GO", "go.authority", go_with(authority="Stamper"))
    refusal("another endpoint in the GO", "go.authority", go_with(endpoint="https://example.invalid/tsr"))
    refusal("another manifest digest in the GO", "go.manifest", go_with(manifest_sha256="0" * 64))
    refusal("another request digest in the GO", "go.request", go_with(request_sha256="0" * 64))
    refusal("two requests", "go.more-than-one-request", go_with(max_requests=2))
    refusal("max_requests written as true", "go.more-than-one-request", go_with(max_requests=True))
    refusal("the waived list differs", "go.waived", go_with(waived=[]))
    refusal("the GO claims the full T3 is prepared", "go.full-status", go_with(full_t3_status="PREPARED_FOR_OWNER_GO"))
    refusal("a repeated key in the GO", "record.duplicate-key", lambda c: c.give_go(text=lambda g: yaml.safe_dump(g) + "approved: false\n"))
    refusal("an empty GO file", "go.form", lambda c: open(c.go_path, "w").close())
    refusal("a GO file that is not YAML", "unreadable:ScannerError", lambda c: c.give_go(text=lambda g: "a: 'b\n"))
    refusal("a GO file without the block", "block.missing", lambda c: (c.give_go(), no_block(c)))
    refusal("execution recorded without a GO", "execution.without-go", lambda c: (c.give_go(), c.execute(1), os.remove(c.go_path)))

    # ---- the execution
    def mut(upto, fn, **kw):
        return ran(upto, mut=fn, **kw)
    refusal("a second attempt", "execution.attempt-count", mut(1, lambda e: e["attempts"].append(copy.deepcopy(e["attempts"][0]))))
    refusal("no attempt in the execution record", "execution.attempt-count", mut(1, lambda e: e.__setitem__("attempts", [])))
    refusal("an unknown field in the execution record", "execution.form", mut(1, lambda e: e.__setitem__("retry", 1)))
    refusal("the execution record of another gate", "execution.form", mut(1, lambda e: e.__setitem__("gate", "t3-first-stamp")))
    refusal("the execution record of another GO", "execution.other-go", mut(1, lambda e: e.__setitem__("go_sha256", "0" * 64)))
    refusal("the attempt sent another request", "execution.attempt", mut(1, lambda e: e["attempts"][0].__setitem__("request_sha256", "0" * 64)))
    refusal("a verification without a reply", "execution.order", mut(1, lambda e: e.__setitem__("verification", {"checked": "2026-12-15T10:05:00Z", "result": "passed", "log": {}})))
    refusal("an acceptance without a verification", "execution.order", mut(2, lambda e: e.__setitem__("acceptance", {})))
    refusal("a reply with both a status and a transport error", "response.form", mut(2, lambda e: e["response"].__setitem__("transport_error", "x")))
    refusal("the reply bytes changed", "response.digest", mut(2, lambda e: e["response"]["body"].__setitem__("sha256", "0" * 64)))
    refusal("an unknown verification result", "verification.form", ran(3, result="passed-with-remarks"))
    refusal("a verified token on HTTP 500", "verification.without-token", ran(3, status=500))
    refusal("a passed result whose log has no STAMP OK", "verification.log-says-otherwise", ran(3, log=b"Verification: FAILED\n"))
    for name in ("request", "response", "manifest"):
        refusal("a log that names another %s" % name, "verification.log-of-something-else", ran(3, without=name))
    refusal("a log that names no approved implementation", "verification.log-of-another-implementation", ran(3, without="implementation"))
    refusal("a token over another digest", "verification.token-other-digest", ran(3, body=b"a token over something else"))
    refusal("accepting a failed verification", "acceptance.of-a-failure", ran(4, result="failed"))
    refusal("an acceptance that is not the owner's", "acceptance.form", mut(4, lambda e: e["acceptance"].__setitem__("stated_by", "reviewer")))

    # ---- forms and types: each field on its own, so that no part of a condition is carried by another
    pinned = second_stamp.prepared_digest({"b": 1, "a": "\u00e1"}, [{"id": "x"}], None, b"first", [])
    report("digest: the canonical form of the prepared state is pinned", pinned == PINNED, pinned)
    for field in ("date", "reference", "authenticity"):
        refusal("the statement without a %s" % field, "block.statement", blk(lambda b, field=field: b["statement"].__setitem__(field, "")))
    refusal("an authority that is a list", "authority.unknown", blk(lambda b: b.__setitem__("authority", ["FreeTSA"])))
    for label, value in (("missing", None), ("a string", "Stamper"), ("empty", [])):
        def used(c, value=value):
            g = yaml.safe_load(c.read(FIRSTGO))
            if value is None:
                del g["accepted_authorities"]
            else:
                g["accepted_authorities"] = value
            c.write(FIRSTGO, yaml.safe_dump(g, sort_keys=False).encode("utf-8"))
        refusal("the first stamp's authorities %s" % label, "authority.same-as-first", used)
    refusal("a manifest path that is a number", "manifest.path", blk(lambda b: b["manifest"].__setitem__("path", 7)))
    def absolute(c):
        c.record(lambda r: r["second_stamp"]["manifest"].__setitem__("path", c.path(r["second_stamp"]["manifest"]["path"])))
    refusal("an absolute manifest path, even inside the root", "manifest.path", absolute)
    refusal("a manifest file that does not exist", "manifest.file", blk(lambda b: b["manifest"].__setitem__("path", "evidence/none")))
    refusal("a first token record that does not exist", "first.token-record.file", blk(lambda b: b["first_token_record"].__setitem__("path", "evidence/none")))
    refusal("an empty text to find in the token record", "first.token-record", blk(lambda b: b["first_token_record"].__setitem__("must_contain", " ")))
    refusal("a request that does not start as a sequence", "request.form", request_as(lambda d: b"\x31" + d[1:]))
    refusal("a request with another digest algorithm", "request.form", request_as(lambda d: d[:17] + b"\x02" + d[18:]))
    refusal("the waived list written as a mapping", "waived.not-the-open-conditions", blk(lambda b: b.__setitem__("waived", {x: 1 for x in b["waived"]})))
    refusal("GO format 2", "go.form", go_with(go_format=2))
    for field in ("date", "reference", "executor"):
        refusal("a GO without a %s" % field, "go.form", go_with(**{field: ""}))
    refusal("the GO's waived list written as a mapping", "go.waived", lambda c: c.give_go(mut=lambda g: g.__setitem__("waived", {x: 1 for x in g["waived"]})))
    def raw_execution(text):
        def setup(c):
            c.give_go()
            with open(c.exec_path, "w") as f:
                f.write(text)
        return setup
    refusal("an empty execution file", "execution.form", raw_execution(""))
    refusal("an execution record without its gate", "execution.form", ran(1, mut=lambda e: e.pop("gate")))
    refusal("execution format 2", "execution.form", ran(1, mut=lambda e: e.__setitem__("execution_format", 2)))
    refusal("no record of what the authority served", "execution.form", ran(1, mut=lambda e: e.pop("preflight")))
    refusal("the served documents are a list", "preflight.form", ran(1, mut=lambda e: e.__setitem__("preflight", [])))
    refusal("the served documents are a list of the right names", "preflight.form", ran(1, mut=lambda e: e.__setitem__("preflight", ["ca", "tsa", "crl"])))
    for name in ("ca", "tsa", "crl"):
        refusal("no served %s kept" % name, "preflight.form", ran(1, mut=lambda e: e["preflight"].pop(name)))
        refusal("the kept %s has another digest" % name, "preflight.digest", ran(1, mut=lambda e: e["preflight"][name].__setitem__("sha256", "0" * 64)))
    refusal("a kept document outside the repository", "preflight.path", ran(1, mut=lambda e: e["preflight"]["crl"].__setitem__("path", "../x")))
    refusal("a further kept document that is missing", "preflight.file", ran(1, mut=lambda e: e["preflight"].__setitem__("policy-1", {"path": "evidence/none", "sha256": "0" * 64})))
    refusal("the attempts written as a mapping", "execution.attempt-count", ran(1, mut=lambda e: e.__setitem__("attempts", {"one": e["attempts"][0]})))
    refusal("a sending time that is no time", "execution.attempt", ran(1, mut=lambda e: e["attempts"][0].__setitem__("sent", "soon")))
    refusal("an acceptance with no reply at all", "execution.order", ran(1, mut=lambda e: e.__setitem__("acceptance", {})))
    refusal("a reply that is a list", "response.form", ran(2, mut=lambda e: e.__setitem__("response", ["received", "transport_error"])))
    refusal("an HTTP status written as a string", "response.form", ran(2, status="200"))
    for label, value in (("empty", " "), ("a number", 28)):
        refusal("a transport error that is %s" % label, "response.form", ran(1, mut=lambda e, value=value: e.__setitem__("response", {"received": "2026-12-15T10:01:30Z", "transport_error": value})))
    refusal("a verification of a transport error", "verification.without-token", ran(1, mut=lambda e: e.update(response={"received": "2026-12-15T10:01:30Z", "transport_error": "curl 28"}, verification={"checked": "2026-12-15T10:05:00Z", "result": "failed", "log": {}})))
    for field in ("date", "reference"):
        refusal("an acceptance without a %s" % field, "acceptance.form", ran(4, mut=lambda e, field=field: e["acceptance"].__setitem__(field, "")))
    def exec_without_block(c):
        c.give_go(); c.execute(1); os.remove(c.go_path); no_block(c)
    refusal("an execution record without the block", "block.missing", exec_without_block)

    # ---- paths: nothing a record names, and no record, may resolve outside the root
    def linked(rel, label_target=None):
        def setup(c):
            out = tempfile.NamedTemporaryFile(delete=False); out.write(c.read(rel)); out.close(); OUTSIDE.append(out.name)
            os.remove(c.path(rel)); os.symlink(out.name, c.path(rel))
        return setup
    manifest_rel = "docs/evidence/time-manifest/results/DRYRUN-manifest.txt"
    def point(field, value):
        return lambda c: c.record(lambda r: r["second_stamp"][field].__setitem__("path", value))
    refusal("the request file a symbolic link leading out", "request.outside", linked("docs/evidence/time-second-stamp/request-2.tsq"))
    refusal("the first token record a symbolic link leading out", "first.token-record.outside", linked("docs/design/time-evidence/t3-first-stamp-record-2026-12-11.md"))
    def linked_copy(c):
        c.write("evidence/m.txt", c.read(manifest_rel)); linked("evidence/m.txt")(c); point("manifest", "evidence/m.txt")(c)
    refusal("the manifest a symbolic link leading out, although the bytes match", "manifest.outside", linked_copy)
    def linked_dir(c):
        out = tempfile.mkdtemp(); OUTSIDE.append(out)
        with open(os.path.join(out, "m.txt"), "wb") as f:
            f.write(c.read(manifest_rel))
        os.symlink(out, c.path("linked")); point("manifest", "linked/m.txt")(c)
    refusal("a directory on the way is a symbolic link leading out", "manifest.outside", linked_dir)
    for field, label in (("request", "request"), ("first_token_record", "first.token-record")):
        refusal("an absolute %s path" % field, label + ".path", lambda c, field=field: point(field, c.path(c.block()[field]["path"]))(c))
        refusal("a %s path with .." % field, label + ".path", point(field, "docs/../docs/x"))
    def linked_go(c):
        c.give_go(); out = tempfile.NamedTemporaryFile(delete=False); out.close(); OUTSIDE.append(out.name)
        shutil.copy(c.go_path, out.name); os.remove(c.go_path); os.symlink(out.name, c.go_path)
    refusal("the GO record a symbolic link leading out", "go.outside", linked_go)
    def linked_execution(c):
        ran(1)(c); out = tempfile.NamedTemporaryFile(delete=False); out.close(); OUTSIDE.append(out.name)
        shutil.copy(c.exec_path, out.name); os.remove(c.exec_path); os.symlink(out.name, c.exec_path)
    refusal("the execution record a symbolic link leading out", "execution.outside", linked_execution)
    def inner_link(c):
        os.rename(c.path("docs/evidence/time-second-stamp/request-2.tsq"), c.path("evidence.tsq")); os.symlink(c.path("evidence.tsq"), c.path("docs/evidence/time-second-stamp/request-2.tsq"))
    state_case("a symbolic link that stays inside the root is followed", "PREPARED_FOR_OWNER_GO", inner_link)
    def reply_link(c):
        ran(2)(c); linked("evidence/reply.bin")(c)
    refusal("the reply a symbolic link leading out", "response.outside", reply_link)
    def log_link(c):
        ran(3)(c); linked("evidence/verify.log")(c)
    refusal("the verification log a symbolic link leading out", "verification.log.outside", log_link)
    def evidence_link(c):
        linked("docs/evidence/time-tsa-research/results/check_tsa_research.txt")(c)
    refusal("the evidence of the authority's conditions a symbolic link leading out", "authority.evidence.outside", evidence_link)

    refusal("the first stamp's GO a symbolic link leading out", "first.go.outside", linked(FIRSTGO))
    refusal("the record itself a symbolic link leading out", "record.outside", linked(REC))

    # ---- the request as a whole DER structure (the recorded bytes are not changed: each case is a copy)
    def seq(content):
        return bytes([0x30, len(content)]) + content
    def parts(d):
        body = d[2:]
        imprint_end = 3 + 2 + body[4]
        return body[:3], body[3:imprint_end], body[imprint_end:-3], body[-3:]
    def built(fn):
        return request_as(lambda d: fn(*parts(d)))
    refusal("a trailing byte after the request", "request.form", request_as(lambda d: d + b"\x00"))
    refusal("an element after certReq", "request.form", built(lambda v, i, n, c: seq(v + i + n + c + b"\x05\x00")))
    refusal("certReq absent", "request.form", built(lambda v, i, n, c: seq(v + i + n)))
    refusal("certReq FALSE", "request.form", built(lambda v, i, n, c: seq(v + i + n + b"\x01\x01\x00")))
    refusal("no nonce", "request.form", built(lambda v, i, n, c: seq(v + i + c)))
    refusal("an empty nonce", "request.form", built(lambda v, i, n, c: seq(v + i + b"\x02\x00" + c)))
    refusal("a negative nonce", "request.form", built(lambda v, i, n, c: seq(v + i + b"\x02\x01\x80" + c)))
    refusal("a nonce with a needless leading zero", "request.form", built(lambda v, i, n, c: seq(v + i + b"\x02\x02\x00\x01" + c)))
    refusal("version 2", "request.form", built(lambda v, i, n, c: seq(b"\x02\x01\x02" + i + n + c)))
    refusal("a policy the gate does not admit", "request.form", built(lambda v, i, n, c: seq(v + i + b"\x06\x01\x2a" + n + c)))
    refusal("a length not in its minimal form", "request.form", request_as(lambda d: b"\x30\x81" + d[1:]))
    refusal("a length longer than the bytes", "request.form", request_as(lambda d: bytes([0x30, d[1] + 1]) + d[2:]))
    refusal("an element inside the imprint after the digest", "request.form", built(lambda v, i, n, c: seq(v + seq(i[2:] + b"\x05\x00") + n + c)))
    refusal("a digest of another length", "request.form", built(lambda v, i, n, c: seq(v + seq(i[2:17] + b"\x04\x1f" + i[19:-1]) + n + c)))
    for label, data, want in (("a long form length is read", b"\x30\x81\x80" + b"\x00" * 128, 128), ("two length bytes are read", b"\x30\x82\x01\x00" + b"\x00" * 256, 256)):
        report("der: " + label, len(second_stamp._tlv(data, 0, 0x30)[0]) == want)
    for label, data in (("a long form below 128", b"\x30\x81\x7f" + b"\x00" * 127), ("a leading zero length byte", b"\x30\x82\x00\x80" + b"\x00" * 128), ("an indefinite length", b"\x30\x80\x00\x00"), ("three length bytes", b"\x30\x83\x01\x00\x00" + b"\x00" * 65536)):
        try:
            second_stamp._tlv(data, 0, 0x30); got = "accepted"
        except second_stamp.Invalid as e:
            got = str(e)
        report("der: refused: " + label, got == "request.form", got)

    # ---- the written forms, and the DER reader's edges
    refusal("a date in a form Python would also read (basic ISO)", "go.form", go_with(date="20261215"))
    refusal("a time in a form Python would also read (one-digit day)", "execution.attempt", ran(1, mut=lambda e: e["attempts"][0].__setitem__("sent", "2026-12-15T1:00:00Z")))
    refusal("a text to find that is a number", "first.token-record", blk(lambda b: b["first_token_record"].__setitem__("must_contain", 7)))
    def refused_der(label, data, tag=0x30):
        try:
            second_stamp._tlv(data, 0, tag); got = "accepted"
        except Exception as e:
            got = str(e)
        report("der: refused: " + label, got == "request.form", got)
    refused_der("another tag than asked", b"\x31\x00")
    refused_der("one byte only", b"\x30")
    refused_der("fewer bytes than the length says", b"\x30\x05\x00")
    refused_der("a long form that stops after its first byte", b"\x30\x81")
    report("der: an empty element at the very end is read", second_stamp._tlv(b"\x05\x00", 0, 0x05) == (b"", 2))
    original = open(os.path.join(ROOT, "docs", "evidence", "time-second-stamp", "request.tsq"), "rb").read()
    version, imprint, _, cert = parts(original)
    for label, nonce, want in (("zero", b"\x00", True), ("two bytes without a leading zero", b"\x01\x02", True), ("a leading zero that is needed", b"\x00\x80", True),
                               ("a leading zero before 0x7f", b"\x00\x7f", False), ("two zero bytes", b"\x00\x00", False)):
        data = seq(version + imprint + bytes([0x02, len(nonce)]) + nonce + cert)
        try:
            got = second_stamp.request_digest(data) == imprint[-32:]
        except second_stamp.Invalid:
            got = False
        report("der: nonce %s is %s" % (label, "admitted" if want else "refused"), got == want)

    # ---- dates and times: real calendar values, in order
    for label, needle, setup in (
            ("a statement dated on a day that does not exist", "block.statement", blk(lambda b: b["statement"].__setitem__("date", "2026-12-32"))),
            ("a GO dated on a day that does not exist", "go.form", go_with(date="2026-02-30")),
            ("a GO older than the statement that asked for the gate", "go.before-its-grounds", go_with(date="2026-12-13")),
            ("a sending time on a day that does not exist", "execution.attempt", ran(1, mut=lambda e: e["attempts"][0].__setitem__("sent", "2026-12-32T10:00:00Z"))),
            ("sent before the GO", "execution.before-the-go", ran(1, mut=lambda e: e["attempts"][0].__setitem__("sent", "2026-12-14T23:59:59Z"))),
            ("a reply without its time", "response.form", ran(2, mut=lambda e: e["response"].pop("received"))),
            ("a reply time that is no time", "response.form", ran(2, mut=lambda e: e["response"].__setitem__("received", "2026-12-15T25:00:00Z"))),
            ("a reply before the attempt", "response.before-the-attempt", ran(2, mut=lambda e: e["response"].__setitem__("received", "2026-12-15T09:59:59Z"))),
            ("a check without its time", "verification.form", ran(3, mut=lambda e: e["verification"].pop("checked"))),
            ("a check before the reply", "verification.before-the-reply", ran(3, mut=lambda e: e["verification"].__setitem__("checked", "2026-12-15T10:00:04Z"))),
            ("an acceptance before the check", "acceptance.before-the-check", ran(4, mut=lambda e: e["acceptance"].__setitem__("date", "2026-12-14"))),
            ("an alias in a record", "record.alias", lambda c: c.give_go(text=lambda g: yaml.safe_dump(g) + "x: &a 1\ny: *a\n")),
            ("a key that is not a scalar", "record.key-form", lambda c: c.give_go(text=lambda g: yaml.safe_dump(g) + "? [a]\n: 1\n"))):
        refusal(label, needle, setup)
    def older_than_first(c):
        c.record(lambda r: r["second_stamp"]["statement"].__setitem__("date", "2026-12-01")); c.give_go(mut=lambda g: g.__setitem__("date", "2026-12-10"))
    refusal("a GO older than the first stamp's GO", "go.before-its-grounds", older_than_first)

    # ---- the default places of the records: the checker as it stands in a repository
    c = Case(); c.go_path, c.exec_path = c.path(os.path.join(D, "t3-second-stamp-go.yaml")), c.path(os.path.join(D, "t3-second-stamp-execution.yaml"))
    c.give_go(); c.execute(1)
    shutil.copytree(HERE, c.path(os.path.relpath(HERE, ROOT)), dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    r = subprocess.run([sys.executable, c.path(os.path.relpath(CHECK, ROOT))], capture_output=True, text=True, timeout=120)
    report("defaults: without any argument the GO and the execution record of the repository are read", lines(r.stdout).get("T3 second time stamp") == "ATTEMPTED", str(lines(r.stdout)))
    c = Case()
    rc, o = c.run("--second-digest")
    report("digest: --second-digest exits 0 with a digest of 64 hex characters", rc == 0 and len(o.split("second prepared_digest: ")[-1].strip()) == 64, "rc=%d" % rc)
    c.record(lambda r: r.pop("second_stamp"))
    rc, o = c.run("--second-digest")
    report("digest: --second-digest without a block exits 1", rc == 1, "rc=%d" % rc)

    # ---- no state of the second stamp can move the other gates
    c = Case(); c.give_go(); c.execute(4)
    rc, o = c.run()
    report("isolation: acceptance recorded, the plain run still exits 1 with NOT_PREPARED", rc == 1 and lines(o) == {"T3 first time stamp": "GO_RECORDED", "T3 time-stamping": "NOT_PREPARED", "T3 second time stamp": "OWNER_ACCEPTANCE_RECORDED"}, "rc=%d %s" % (rc, lines(o)))
    args = ["--record", c.path(REC), "--inventory", c.path(INV), "--root", c.root, "--first-go", c.path(FIRSTGO), "--second-go", c.go_path, "--second-execution", c.exec_path, "--go", c.go_path]
    r = subprocess.run([sys.executable, CHECK] + args, capture_output=True, text=True, timeout=120)
    report("isolation: the second GO presented as the full GO is INVALID there", r.returncode == 1 and lines(r.stdout).get("T3 time-stamping") == "INVALID" and "FAIL-EXPECT go." in r.stdout, str(lines(r.stdout)))
    args = ["--record", c.path(REC), "--inventory", c.path(INV), "--root", c.root, "--go", c.path("no-go.yaml"), "--first-go", c.go_path, "--second-go", c.go_path, "--second-execution", c.exec_path, "--first-stamp"]
    r = subprocess.run([sys.executable, CHECK] + args, capture_output=True, text=True, timeout=120)
    report("isolation: the second GO presented as the first-stamp GO is INVALID there", r.returncode == 1 and "FAIL-EXPECT firstgo.format" in r.stdout, str(lines(r.stdout)))
    def capture_from_second(r_):
        x = next(y for y in r_["conditions"] if y["id"] == "C-CAP-1")
        x.update(status="verified", verified_on="2026-12-15", evidence={"path": "evidence/reply.bin", "must_contain": "fixture token", "sha256": sha(c.read("evidence/reply.bin"))})
    c.record(capture_from_second)
    rc, o = c.run()
    report("isolation: the second token offered as capture evidence of the full T3 is refused (phase.without-go)", rc == 1 and "FAIL-EXPECT phase.without-go" in o and lines(o).get("T3 time-stamping") == "INVALID" and "SECOND-FAIL base.invalid" in o, str(lines(o)))
    refusal("a base record that is INVALID", "base.invalid", lambda c: c.record(lambda r: r.__setitem__("prerequisites_format", 1)), others=False)
    for p in OUTSIDE:
        shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
    print("self-test: %s" % ("all as expected" if not bad else "%d problem(s)" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as e:
        print("INCOMPLETE: %r" % (e,)); sys.exit(2)
