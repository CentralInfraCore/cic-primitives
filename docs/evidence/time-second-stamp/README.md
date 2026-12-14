# Evidence: the sender and the offline check of the second time stamp (2026-12-14)

**Nothing was requested from any authority in preparing this.** A request needs the gate `t3-second-stamp` in `GO_RECORDED`, which needs a new owner GO.

| File | What it does |
|---|---|
| `send_second_stamp.py` | the one sender: the gate's `--second-may-send`, then a preflight (certificates, policy pages, fresh CRL; a failure consumes nothing), then the CLAIM, then exactly one request without redirect or retry, then the reply record |
| `verify_second_stamp.py` | the offline cryptographic check with `openssl` (the token answers this request, is over the manifest digest, chains to the pinned root, signer not revoked, time within the attempt); the log names the digests of what it used; `--record` writes it once |
| `pins.json`, `anchors/` | the authority's addresses, certificate fingerprints and policy-page digests, as captured on 2026-12-11 |
| `request.tsq` | the unchanged request of 2026-12-11 |
| `selftest_second_sender.py`, `results/selftest-second-sender-output.txt` | against a simulated authority on 127.0.0.1 with its own test CA: 42 cases, among them eight parallel senders, a killed sender, a timeout, a dropped connection, a redirect and the removal of the traces |

Run, after the GO only: `python3 send_second_stamp.py`, then `python3 verify_second_stamp.py --record`.

## The right to send, and its trust boundary

The claim is keyed by the digest of the request bytes and is taken by an exclusive create of `~/.local/state/cic-t3/<digest>.claim` (or under `XDG_STATE_HOME`) and of the Git ref `refs/t3-second-stamp/<digest>`. Either one refuses. Deleting the execution record or editing the GO gives nothing back. **Outside the boundary** (not prevented, and the self-test shows it): another machine or user, a fresh clone on a machine without the state file, removing both places, or a request made with another tool. The claim is local; it is not pushed.

## Limits

* A failure after the claim leaves the right used, even if nothing reached the authority. That is the intended direction.
* If the process dies while the request is out, the reply is lost: the record stays `ATTEMPTED`.
* Mutation testing of the two programs (a one-off run of 145 mutants, not part of CI): 115 killed. The 30 survivors are size and time limits, the 5 minute skew window, the file mode of the state directory, formatting arguments, and two guards whose failure a later step refuses anyway. They are NOT covered.
* The gate still only validates records; this check is what looks at the signature, and the gate does not run it.
* The simulated authority is not FreeTSA: its real behaviour (it answered HTTP 500 four times on 2026-12-11) is not tested.
