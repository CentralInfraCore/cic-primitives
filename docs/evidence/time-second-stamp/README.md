# Evidence: the sender and the offline check of the second time stamp (2026-12-14)

**No time stamp was requested in preparing this.** A request needs the gate `t3-second-stamp` in `GO_RECORDED`, which needs a new owner GO.

| File | What it does |
|---|---|
| `send_second_stamp.py` | the one sender: the gate, a preflight that keeps what the authority serves (certificates, CRL, policy pages) under `results/preflight/`, the gate again plus an unchanged-files check, the CLAIM, exactly one request without redirect or retry, the reply record. An oversize or short reply is a transport error |
| `verify_second_stamp.py` | the offline check: the token answers this request, is over the manifest digest, and was signed by the PINNED certificate (established from the signature, not from what was offered to build the chain), chained to the pinned root only, not on the archived CRL, time within the attempt (5 minutes); the log names the digests of what it used; `--record` writes it once |
| `pins.json`, `anchors/` | the verification profile the record names by digest: addresses, certificate fingerprints and file digests, policy-page digests, check rules |
| `request.tsq` | the unchanged request of 2026-12-11 |
| `selftest_second_sender.py`, `results/selftest-second-sender-output.txt` | against a simulated authority on 127.0.0.1 with its own test CA: 69 cases. No process of a case can connect or resolve outside 127.0.0.1, and each has a temporary HOME |
| `mutate_second_sender.py`, `mutants-accepted.json`, `results/mutate-second-sender-output.txt` | mutation check of the two programs, CI job `t3-sender-mutation`: 169 mutants, 141 killed, 28 survivors accepted one by one with the reason; an unlisted survivor fails the job |

Run, after the GO only: `python3 send_second_stamp.py`, then `python3 verify_second_stamp.py --record`.

## The right to send, and its trust boundary

The claim is keyed by the digest of the request bytes and is taken by an exclusive create of `~/.local/state/cic-t3/<digest>.claim` (or under `XDG_STATE_HOME`) and of the Git ref `refs/t3-second-stamp/<digest>`. Either one refuses; so does a reply file left from an attempt. Deleting the execution record or editing the GO gives nothing back. **Outside the boundary** (not prevented, and the self-test shows it): another machine or user, a fresh clone on a machine without the state file, removing all traces, or a request made with another tool. The claim is local; it is not pushed.

## Limits

* A failure after the claim leaves the right used, even if nothing reached the authority. That is the intended direction.
* If the process dies while the request is out, the reply is lost: the record stays `ATTEMPTED`.
* The GO covers the profile and the anchors, **not the two programs**.
* The gate validates records; it does not run the offline check.
* The simulated authority is not FreeTSA: its real behaviour (it answered HTTP 500 four times on 2026-12-11) is not tested.

## What went wrong while preparing this (2026-12-14)

A one-off mutation run of the sender, made before the self-test was isolated, ran mutants that (a) ignored `XDG_STATE_HOME` and wrote a claim for the real request digest into the real home of the developer, and (b) ignored `--loopback` and most likely downloaded the public certificate from freetsa.org; the preflight stops there, so no time-stamp request could be sent (there is no network log to prove either way). The self-test and both mutation tools now confine network and HOME.
