# T3 second time stamp: the consumed right of 2026-12-14 and the recovery

**Public summary. The originals (the claim file, its metadata, the reconstruction scripts and results) are preserved outside this repository; their digests are below.** Prepared by the working session that caused the incident: **not an independent investigation**.

## Three histories, kept apart

| Event | Evidential status |
|---|---|
| 2026-12-11, four requests to FreeTSA with request 1 | **sent**, HTTP 500 each, no accepted token (`t3-first-stamp-attempts.md`). HTTP 500 does not prove that the service processed nothing |
| 2026-12-14, mutation test runs of the sender | that **no external POST** left the machine is supported by code analysis and an isolated re-run; **it is not proven by independent network evidence** |
| request 2 (new nonce, same manifest) | prepared; **no approved GO** |

## The incident

A one-off mutation run, not confined by the operating system and using the bytes of request 1, ran a mutant that wrote the local one-shot claim of that request into the real state directory of the developer (13:05:05Z). Two of the 145 mutants can do that; both leave the address rewriting to 127.0.0.1 unchanged. The claim's `go_sha256` equals, byte for byte, the digest of the GO the self-test generates.

In both such runs other mutants addressed `freetsa.org` with `GET` for the public root certificate (the preflight stops there). No mutant issued a `POST` to any address other than 127.0.0.1 in the re-run.

The claim is **preserved unchanged and is never reused**. Request 1 is never sent again: the gate refuses its digest.

## The recovery (owner statement S12)

| | Request 1 | Request 2 |
|---|---|---|
| File | `docs/evidence/time-second-stamp/request.tsq` | `docs/evidence/time-second-stamp/request-2.tsq` |
| SHA-256 | `9a2a038890c4dad52c33a585a2407bd2a9081abf6be23ec14c10c4708d22c817` | `6542cf10ed3900facbee609124977729c3522ff0d20165fc6723868a67948410` |
| Nonce | `0xCC32A9842B9E993E` | `0x93AF61BE37D5256F` |
| Manifest digest | `e8b457e62d9411fec5846215ffa91e2ea5ea5bbd7fd3540932d6180314592045` | the same, byte for byte |

A further GO permits **one further attempt**, not the first or only attempt of the history.

## What was weak, and what changed

The self-test used the live request, and its isolation was environment settings, which mutated or hostile code can leave. Now: send tests use synthetic requests only; the sender's loopback mode refuses the live requests; the self-test runs only in a sandbox without network and with a read-only root (`bwrap`); outside loopback the claim directory does not follow environment variables, the sender must run from a clean checkout of the commit the GO names, and any claim of a request other than request 1 stops it.

## Digests of the preserved originals

| Original | SHA-256 |
|---|---|
| the claim file | `2baae460a38a04fdec5ed2700bee237e8c0ea4bc239c5d362ea033fafa7e5c1c` |
| incident record | `f2c54865495488fbf3094c7e724bd880a85a4971ebe0289d40b62e6d6cb2cfb0` |
| recovery record | `7eeef06d29cb4e0c4d838f2a76eb34dba9f656c60b89d34a911964c836f048f5` |
