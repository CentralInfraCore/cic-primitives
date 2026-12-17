# Evidence: the sender and the offline check of the second time stamp (2026-12-14)

**No time stamp was requested in preparing this.** A request needs the gate `t3-second-stamp` in `GO_RECORDED`, which needs a new owner GO (since the policy-pin update of 2026-12-15 there is none: see below). Why this is request 2: `docs/design/time-evidence/t3-second-stamp-incident-2026-12-14.md`.

| File | What it does |
|---|---|
| `send_second_stamp.py` | the one sender: the gate, the code check (the checkout equals the commit the GO names, nothing beside it), no other attempt than the superseded one, a preflight that keeps what the authority serves, the gate and the code again, the CLAIM, exactly one request without redirect or retry, the reply record |
| `verify_second_stamp.py` | the offline check: the token answers this request, is over the manifest digest, was signed by the PINNED certificate, chains to the pinned root only, not on the archived CRL, time within the attempt (5 minutes); `--record` writes it once |
| `pins.json`, `anchors/` | the verification profile the record names by digest |
| `request-2.tsq` | the request to be sent: new nonce, the same manifest |
| `request.tsq` | request 1 (sent on 2026-12-11): kept, **never sent again** |
| `selftest_second_sender.py`, `results/selftest-second-sender-output.txt` | 130 cases against a simulated authority with its own test CA and synthetic requests |
| `mutate_second_sender.py`, `mutants-accepted.json`, `results/mutate-second-sender-output.txt` | mutation check of the two programs: 204 mutants, 174 killed, 30 accepted one by one (equivalent 3, redundant 6, message 6, format 4, **bound 11**: a limit moved by one unit, NOT equivalent); a survivor not listed with class and reason fails it |

Run, after the GO only, from a clean checkout: `python3 -I send_second_stamp.py`, then `python3 -I verify_second_stamp.py --record`.

**The offline check is bound to the implementation too:** it runs only as `python3 -I` with no redirecting variable, requires the GO of the attempt unchanged (by digest), the programs of the commit that GO names and no file beside them, before and after the check; the log names the commit and the `openssl` version, and the gate accepts a passed check only with that commit line.

## The policy-pin update of 2026-12-15

On 2026-12-15 the one sender run was refused in its preflight: the provider's policy page `freetsa.html` had changed (it only gained sections; the old text is unchanged). Evidence and the comparison: `../time-second-stamp-policy-2026-12-15/`. In this directory **only `pins.json` changed** (the digest of that page; its own digest, which the record names, and the prepared digest changed with it), `selftest_second_sender.py` gained 19 cases, and the two programs are byte for byte the ones of `c13113460fcbcdec93ba08643789a0b46377097a`. The new cases build synthetic tokens in the forms FreeTSA's page describes (millisecond `genTime`, a signed accuracy of 500 ms, both together with ESSCertIDv2 and an ECDSA P-384 signer signed with SHA-512; and the earlier form), check that each token really has the form it is claimed to have, and show that the offline check passes it and, for the newest form, refuses a reply of another authority, another certificate of the same root, another nonce, another digest, a revoked signer, another root and a token outside the attempt's time; and the time window's limits with a millisecond token (the check cuts the token's time to whole seconds, so a token up to 999 ms beyond the limit is accepted: observed, not changed). The recorded mutation output below is that of the suite before these cases; the CI of the pin-update pull request (run 49639376280, head `3d4752dff060dc87a808cc02cedff462867db807`) measured again with the new cases: 204 mutants, 174 killed, 30 survived, all 30 accepted, 0 unaccepted, classes equivalent 3, redundant 6, message 6, format 4, bound 11, and the gate's own mutation 363/363 killed. **The same numbers, no further survivor killed**, so the recorded output and the list of accepted survivors stay as they are. No real token of the new form has been seen, and the accuracy a provider declares is not independent proof of the time.

The earlier GO is kept as history (`docs/design/time-evidence/history/`) and is not at the gate's path; a new GO is a draft only (`docs/design/time-evidence/drafts/`).

A second update followed on 2026-12-17 (the page changed again, five editorial lines; `../time-second-stamp-policy-2026-12-15/round-2026-12-17/`): again only `pins.json` changed.

## The isolation of the tests

The self-test re-executes itself under `bwrap`: no network interface but loopback, a read-only root, an empty `/tmp` and an empty directory in place of the real claim directory. Without `bwrap` it does not run. The mutation tool runs that self-test, so every mutant is confined the same way. A `--loopback` run of the sender also refuses the live requests and needs an `XDG_STATE_HOME` of its own.

## The right to send, and its trust boundary

The claim is keyed by the digest of the request bytes and is taken by an exclusive create of `~/.local/state/cic-t3/<digest>.claim` (outside `--loopback` from the password database: no variable moves it) and of the Git ref `refs/t3-second-stamp/<digest>`. A claim of **any** request other than request 1 stops the sender: one further attempt, not one per new request. **Outside the boundary** (not prevented): another machine or user, a clone on a machine without the state file, removing all traces, changing the programs together with the commit the GO names, or a request made with another tool.

## Limits

* A failure after the claim leaves the right used, even if nothing reached the authority. If the process dies while the request is out, the reply is lost.
* The code check compares the checkout with a commit; it does not protect against a changed interpreter, `openssl` or `git`, or a compiled cache planted in `__pycache__`.
* The offline check is bound to the GO commit: a fault found in it after the request cannot be fixed under the same GO. The recorded inputs stay, what to do then is the owner's decision.
* The real-mode checks are tested up to the first download; inside the sandbox nothing further can be reached.
* The gate validates records; it does not run the offline check.
* The preflight pins the provider's policy page byte for byte: any change of it refuses the sender (as on 2026-12-15). That is the intended failure, and needs a reviewed new pin and a new GO.
* The simulated authority is not FreeTSA: on 2026-12-11 the real one answered every request, its own published example included, with HTTP 500.

A third change followed on 2026-12-17: the sender reads the CRL as PEM or DER (the authority serves PEM; `../time-second-stamp-policy-2026-12-15/round-2026-12-17-crl/`). The GO of the commit before it is history only.
