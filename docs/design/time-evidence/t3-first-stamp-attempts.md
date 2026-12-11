# T3 first time stamp: the attempts

| # | sent (UTC) | authority | request (SHA-256 of `request.tsq`) | result |
|---|---|---|---|---|
| 1 | 2026-12-11T13:28:45Z | FreeTSA, `https://freetsa.org/tsr` | 9a2a038890c4dad52c33a585a2407bd2a9081abf6be23ec14c10c4708d22c817 | **HTTP 500** (nginx, `text/html`, 259 bytes; the body was not kept). **No token.** |

The manifest digest was sent once. Before sending: the manifest was rebuilt from fresh clones and was identical to the backed-up one (`e8b457e6…2045`, 92 records), the prepared-state digest was `f684ee7a…e6d4`, the published root and responder certificate were identical to the pinned ones, the root CRL was valid with no entry. No second request was made: the owner asked for a stop on any deviation.
