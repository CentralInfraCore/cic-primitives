# T3 first time stamp: the attempts

| # | sent (UTC) | authority | request (SHA-256 of `request.tsq`) | result |
|---|---|---|---|---|
| 1 | 2026-12-11T13:28:45Z | FreeTSA, `https://freetsa.org/tsr` | 9a2a038890c4dad52c33a585a2407bd2a9081abf6be23ec14c10c4708d22c817 | **HTTP 500** (nginx, `text/html`, 259 bytes; the body was not kept). **No token.** |
| 2 | 2026-12-11T13:46:45Z | the same | the same bytes | HTTP 500, the service's generic error page. No token. |
| 3 | 2026-12-11T14:02:03Z | the same | the same bytes | HTTP 500. No token. |
| 4 | 2026-12-11T14:17:21Z | the same | the same bytes | HTTP 500. No token. |

The manifest digest was sent once. Before sending: the manifest was rebuilt from fresh clones and was identical to the backed-up one (`e8b457e6…2045`, 92 records), the prepared-state digest was `f684ee7a…e6d4`, the published root and responder certificate were identical to the pinned ones, the root CRL was valid with no entry. No second request was made: the owner asked for a stop on any deviation.

## The repetition (owner GO S8, `t3-first-stamp-retry-go.yaml`): used up

Attempts 2 to 4 were the three further ones permitted, at least 15 minutes apart, each with its full HTTP reply kept (outside this repository). Before each one the root and responder certificates, the CRL, the practice statement and the service pages were downloaded and compared: **no difference**. One run of the checks before attempt 2 stopped on **a fault of the retry script, not a difference** (the CRL is served as PEM under a `.der` name and was read as DER); no request was sent in that run and it is not counted.

The cause of the 500 is **not known**. One observation, not a diagnosis: the service's published example hashes with SHA-512 and without a nonce; the request here carries a SHA-256 imprint (the manifest contract) and a nonce. A change of the request needs a new owner decision.

## The diagnostic probe (owner GO S9): random test data only

| probe | hash, nonce | sent (UTC) | result |
|---|---|---|---|
| A | SHA-256, with nonce | 2026-12-11T15:12:49Z | HTTP 500 |
| B | SHA-256, no nonce | 2026-12-11T15:13:06Z | HTTP 500 |
| C | SHA-512, no nonce (the service's own example) | 2026-12-11T15:13:23Z | HTTP 500 |

The CIC manifest digest was not sent. Neither the nonce nor the hash algorithm changes the outcome, so the earlier observation does not explain the failures. This **strengthens** the suspicion of a fault at the service; it does **not** show its cause (an address-based refusal would look the same; the published limit is 1 request per second and per address, and no daily quota is stated).

