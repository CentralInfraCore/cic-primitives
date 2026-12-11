# The first external time stamp of the 92 open records (2026-12-11)

**One RFC 3161 token from one authority. This is not the closing of T3.**

| | |
|---|---|
| manifest | 92 records, 28347 bytes, SHA-256 `e8b457e62d9411fec5846215ffa91e2ea5ea5bbd7fd3540932d6180314592045`; registry `bc8759637ca8`, rebuilt from fresh clones before the request |
| authority | Stamper (I. T. Consultancy Ltd), `https://timestamp.stamper.itconsult.co.uk/stamp-tsa`, policy `tsa_policy1` |
| time in the token | **2026-12-11 15:52:19 UTC** (accuracy 5 s), serial `0x3DE434` (Stamper id 4056116) |
| `response.tsr` SHA-256 | `9df7f0701857c8f931aff93dfbb6a7e7923e470c06f5e24d26c1df667261a8a0` |
| root / responder SHA-256 | `39:21:CA:82:…:CB:1D:2C:8D` / `9E:39:B3:5E:…:BF:1F:68:60`, equal to the pinned files |
| verification | `openssl ts -verify` against the request and against the manifest digest: OK; the responder verifies with `-x509_strict` |
| GO | `t3-first-stamp-go.yaml` (S10), recorded before the request; a probe with random data verified first |

**Kept outside the repository**, in the project's offline package (`stamps/stamper-2026-12-11/`: manifest, request, the raw reply, token, certificates, Stamper's PGP signature of the reply, the policy pages, the probe, `verify.sh`, `SHA256SUMS` = `1a41de8b8590de8fcfbb467909c29736786a1afaa0b9ab70a436dbdcadfa1c79`) and on the USB copy, read back after unmounting: `STAMP OK`. The records' own package verified unchanged (`RESTORE OK`).

**Limits.** The anchor is self-published (research C-SP-3 stays open); the certificates name no CRL or OCSP, so a compromise of the key could not be learnt from them; the PGP signature was kept, **not** verified. One authority and two copies: the end state of T3 (two independent authorities, three copies in two failure domains) is **not** reached, and the capture conditions of the full machine are not marked. The manifest covers the 92 records, not the commit signatures of the repositories.
