"""The OFFLINE cryptographic check of the second time stamp, and its record. It runs openssl on the recorded reply: the token answers THIS request (imprint and nonce), its imprint is the manifest's digest, the certificate that
ACTUALLY signed it is the pinned one, chains to the pinned root (and to nothing else) and is not on the CRL captured with the attempt, and the token's time lies within the attempt. It binds the log to the request, the reply, the manifest, the certificates and the CRL by their digests.
FreeTSA's root has no critical basicConstraints, so -x509_strict is not used (amendment Q2-A1, bound to the two pinned certificates). No network. Exit: 0 passed, 1 failed, 3 nothing to check.
--record appends the verification block to the execution record (once)."""
import datetime, json, os, subprocess, sys, tempfile

import yaml

import send_second_stamp as s

def openssl(*args):
    return subprocess.run(["openssl"] + list(args), capture_output=True, text=True, timeout=60)


def signer_of(token, certificates, work, at):
    """the certificate(s) whose signature the token carries, verified up to the pinned root only: PEM bytes, or None"""
    out = os.path.join(work, "signer.pem")
    if os.path.exists(out):
        os.remove(out)
    r = openssl("cms", "-verify", "-inform", "DER", "-in", token, "-binary", *s.TRUST_ONLY, "-CAfile", certificates["ca"], "-purpose", "timestampsign", "-attime", at, "-signer", out, "-out", os.path.join(work, "tstinfo"))
    if r.returncode != 0:
        return None
    with open(out, "rb") as f:
        return f.read()


def check():
    """(passed, log lines)"""
    e = s.gate.load(s.EXECUTION)
    block = s.gate.load(s.RECORD)["second_stamp"]
    r = e.get("response") or {}
    if r.get("http_status") != 200:
        raise s.Refused("there is no HTTP 200 reply to check")
    with open(os.path.join(s.ROOT, block["verification_profile"]["path"]), "rb") as f:
        profile_bytes = f.read()
    pins = json.loads(profile_bytes)
    files = {"request": os.path.join(s.ROOT, block["request"]["path"]), "response": os.path.join(s.ROOT, r["body"]["path"]), "manifest": os.path.join(s.ROOT, block["manifest"]["path"]),
             "ca": os.path.join(s.ROOT, pins["ca"]["file"]), "tsa": os.path.join(s.ROOT, pins["tsa"]["file"]), "crl": os.path.join(s.ROOT, e["preflight"]["crl"]["path"])}
    lines, digests = [], {}
    for name, path in files.items():
        with open(path, "rb") as f:
            digests[name] = s.sha(f.read())
        lines.append("%s_sha256: %s" % (name, digests[name]))
    lines.append("profile_sha256: %s" % s.sha(profile_bytes))
    failed = []

    def step(label, ok):
        lines.append("%s: %s" % (label, "OK" if ok else "FAILED"))
        if not ok:
            failed.append(label)

    step("recorded digests", digests["response"] == r["body"]["sha256"] and digests["request"] == block["request"]["sha256"] and digests["manifest"] == block["manifest"]["sha256"]
         and s.sha(profile_bytes) == block["verification_profile"]["sha256"] and digests["crl"] == e["preflight"]["crl"]["sha256"])
    for name in ("ca", "tsa"):
        with open(files[name], "rb") as f:
            step("pinned %s certificate" % name, digests[name] == pins[name]["sha256"] and s.fingerprint(f.read()) == pins[name]["fingerprint"])
    text = openssl("ts", "-reply", "-in", files["response"], "-text")
    stamped = next((l[len("Time stamp: "):] for l in text.stdout.splitlines() if l.startswith("Time stamp: ")), None)
    moment = None
    for form in ("%b %d %H:%M:%S %Y %Z", "%b %d %H:%M:%S.%f %Y %Z"):
        try:
            moment = moment or datetime.datetime.strptime(stamped or "", form)
        except ValueError:
            pass
    step("a token with a time", moment is not None)
    if moment is not None:
        lines.append("token_time: %sZ" % moment.strftime("%Y-%m-%dT%H:%M:%S"))
        sent = s.gate.moment(e["attempts"][0]["sent"], "sent")
        received = s.gate.moment(r["received"], "received")
        skew = datetime.timedelta(seconds=pins["check"]["skew_seconds"])
        step("the token's time lies within the attempt", sent - skew <= moment.replace(microsecond=0) <= received + skew)
        at = str(int(moment.replace(tzinfo=datetime.timezone.utc).timestamp()))
        chain = ["-CAfile", files["ca"], "-untrusted", files["tsa"], "-attime", at]
        step("the token answers this request", openssl("ts", "-verify", "-queryfile", files["request"], "-in", files["response"], *chain).returncode == 0)
        step("the token is over the manifest digest", openssl("ts", "-verify", "-digest", digests["manifest"], "-in", files["response"], *chain).returncode == 0)
        # -untrusted only helps to build a chain: WHO signed is established from the signature itself
        with tempfile.TemporaryDirectory() as work:
            token = os.path.join(work, "token.der")
            openssl("ts", "-reply", "-in", files["response"], "-token_out", "-out", token)
            actual = signer_of(token, files, work, at)
            one = actual is not None and actual.count(b"BEGIN CERTIFICATE") == 1
            step("the signer chains to the pinned root", one)
            if one:
                lines.append("signer_fingerprint: %s" % s.fingerprint(actual))
            step("the signer is the pinned certificate", one and s.fingerprint(actual) == pins["tsa"]["fingerprint"])
            signer = os.path.join(work, "actual.pem")
            with open(signer, "wb") as f:
                f.write(actual or b"")
            step("the signer is not revoked", one and openssl("verify", *s.TRUST_ONLY, "-purpose", "timestampsign", "-crl_check", "-CRLfile", files["crl"], "-CAfile", files["ca"], "-attime", at, signer).returncode == 0)
    lines.append("STAMP FAILED" if failed else "STAMP OK")
    return not failed, lines


def main(argv):
    try:
        passed, lines = check()
    except (s.Refused, s.gate.Invalid, OSError, KeyError) as e:
        print("nothing to check: %s" % e); return 3
    print("\n".join(lines))
    if "--record" in argv:
        e = s.gate.load(s.EXECUTION)
        if "verification" in e:
            print("a verification is already recorded; it is not overwritten"); return 3
        data = ("\n".join(lines) + "\n").encode("utf-8")
        log = os.path.join(s.RESULTS, "verify.log")
        s.create(log, data)
        e["verification"] = {"checked": s.now(), "result": "passed" if passed else "failed", "log": {"path": os.path.relpath(log, s.ROOT), "sha256": s.sha(data)}}
        s.replace(s.EXECUTION, yaml.safe_dump(e, sort_keys=False).encode("utf-8"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
