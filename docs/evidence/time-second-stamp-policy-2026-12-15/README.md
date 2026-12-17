# Evidence: the refused preflight of 2026-12-15 and the FreeTSA policy page (2026-12-15)

**No time stamp was requested. The sender stopped in its preflight, before the claim and before any request.** The files here are what that run and the read-only checks after it kept. Nothing in `docs/evidence/time-second-stamp/` other than `pins.json` (one digest) was changed for it; see that directory's README.

## 1. What happened

* The sender was started once, under the owner's EXECUTION GO of 2026-12-15 (S15 in `docs/design/time-evidence/t3-owner-statements-2026-12-15.md`), from a clean clone of `devel` at `9d42c613ba5fad52eddddacb8b16b597926ab28a`, as `python3 -I docs/evidence/time-second-stamp/send_second_stamp.py`, after the gate said `GO_RECORDED` (`--second-may-send` exit 0) and the environment (no `PYTHONPATH`, `SSL_CERT_*`, `OPENSSL_*`, `LD_*`, proxy variable) and all bindings had been checked.
* Its preflight kept what the authority served (`refused-attempt/preflight/`: `ca`, `tsa`, `policy-1`) and refused: `REFUSED, nothing was sent: a policy document differs: https://freetsa.org/freetsa.html` (exit 3, `refused-attempt/send-output.txt`).
* **The EXECUTION GO is spent for this implementation.** It named the implementation `c13113460fcb...`, the GO digest `d6af9a32...` and the pin of that day; it authorised one run, and that run was made. It is not a permission for another start, **not even from an old checkout of `c13113460fcb...`**. That is a procedural rule: mechanically such a run is refused only as long as the provider's page stays as it is now (the old pin would again differ from it), not by any later control.
* **What shows that nothing was sent.** The sender's own message, and its order (the preflight comes before the claim, and the claim before the request): no claim file for request 2 exists, no `refs/t3-second-stamp/*` ref exists, the claim of the superseded request is byte-identical (`refused-attempt/claim-state-after.txt`, sha256 `2baae460a38a04fdec5ed2700bee237e8c0ea4bc239c5d362ea033fafa7e5c1c`). **No network capture was taken**, so this is not an independent proof; the right of the one further attempt is, by the gate's own design, unspent.

## 2. What differs: the policy page

| | digest (sha256) | bytes | source |
|---|---|---|---|
| pinned (before) | `7890c11764bfd43b10ffca2d1fc0ecc06389cb64b49476c15fc8e4791838e942` | 9673 | pinned on 2026-12-11 (`docs/design/time-evidence/t3-tsa-research.yaml`, S-FT-POLICY); **the Internet Archive's snapshot of 2026-12-10 13:30:57 UTC has exactly these bytes** (`policy-page/freetsa.html.2026-12-10-internet-archive.html`) |
| served now | `210253a608fb707594370db9e5031575a2ecaf007c16e7254c64331eda864762` | 15447 | the preflight of the run (20:04 UTC) and a read-only fetch (20:11 UTC) are identical; `Last-Modified: Tue, 15 Dec 2026 00:36:06 GMT` |

The earlier copy is a **secondary source** (an archive's), authenticated only by its digest being the pinned one. With it the whole page was compared (`policy-page/text-diff.txt`, text with tags removed; the raw HTML differs in 3 removed and 55 added lines):

* **Nothing of the earlier text was changed or removed.** Sections 1 to 6 (usage limits, availability, commercial use, donations, dedicated instances, hosting) are identical. The earlier sections 7 to 9 (Logs and Privacy, Certificate Notifications, Contact) only moved to 10 to 12.
* **Added:** a "Last updated: 15 December 2026" line and three sections. 7: time source and accuracy; 8: the timestamp policy OID and the signing certificate's profile; 9: certificate fingerprints and revocation.
* **What the added sections state (the provider's statements, not verified here):** a declared accuracy of +-500 ms in the signed `accuracy` field of every token; `genTime` with millisecond resolution (truncated); `ordering` false; tokens issued before 14 December 2026 have no accuracy field and a one-second `genTime` (the page says none should be inferred from them); NTP from NIST and Cloudflare, automatic suspension above 100 ms offset; "not subject to any third-party audit"; the signer is ECDSA P-384 under the RSA root, tokens are signed with SHA-512, and "since 15 December 2026" they carry `SigningCertificateV2` (ESSCertIDv2, SHA-256) where earlier ones carry `SigningCertificate` (SHA-1). The page names 14 December for the accuracy change and 15 December for the attribute: the two dates are the provider's and are not reconciled here.
* **Not known:** what else on the service changed on 14/15 December. Only this page, the certificates, the CPS and the CRL were compared. The HTTP 500 replies of 2026-12-11 are not explained by any of this.

## 3. The rest of what the authority serves (read-only fetches, 2026-12-15 20:11 UTC; `read-only-fetch/`)

| file | sha256 | against |
|---|---|---|
| `https://www.freetsa.org/freetsa_cps.pdf` | `50a2728c7d044479116acf50393ca9505698ebbf77f281a3a73e5c1414ca5a8c` | equals the pin (`Last-Modified: 11 Aug 2026`) |
| `https://freetsa.org/files/cacert.pem` | `2151b61137ffa86bf664691ba67e7da0b19f98c758e3d228d5d8ebf27e044438` | equals the pin and the anchor; fingerprint A6:37:9E:7C:...:AA:BC |
| `https://freetsa.org/files/tsa.crt` | `8bfb0305bb64e2571ca507552ef3245cb1c2fee8728e0ff8689225081ea13467` | equals the pin and the anchor; fingerprint 32:E8:41:A9:...:91:FC |
| `https://freetsa.org/crl/root_ca.crl` | `13d85acc0dd6a7ace445822b09dcba0de4236e84d60494dcbe6d7a6c97031935` | byte-identical to `docs/evidence/time-tsa-research/freetsa/root_ca.crl` (lastUpdate 2026-09-18, nextUpdate 2027-09-18); no pin exists for it, the sender archives the CRL it saw |

The certificates and the CRL are not copied here (they are the files already in the repository); the PDF and the response headers are (the headers with their line ends changed from CRLF to LF, which is the only change to them).

## 4. The pin update (this PR)

`docs/evidence/time-second-stamp/pins.json`: the policy page's digest `7890c117...` becomes `210253a6...`; **nothing else of the profile changes** (the endpoint, the two certificates and their fingerprints, the CPS digest, `check`). The profile's own digest, which the record `t3-execution-prerequisites.yaml` names, becomes `2c39b256c80fb514b76e954110309c519b61f13f0b61ba6e122bd5d8899d85e5`, and the prepared digest of the record `6e6dfad56ed46be585d5a128d40aa1f4303acbe826e77aa8789ec461c5939197` (it was `81e7555c...`).

Taking the new digest as the pin means: the sender will accept this page as the one it has seen, and the verification profile is bound to it. It does **not** mean the owner accepted the new terms; the page's statements about accuracy are the provider's.

## 5. What the offline check does with the new token form

The existing `verify_second_stamp.py` and `send_second_stamp.py` are **unchanged** (byte for byte). The self-test now builds synthetic tokens of four forms (whole-second time and an ESSCertID (SHA-1); millisecond `genTime`; a signed accuracy of 500 ms; all of it with ESSCertIDv2 and an ECDSA P-384 signer signed with SHA-512) and shows, by looking into each token, that it has the form it claims. In each form the check passes a genuine token, and for the newest form it refuses what it refused before: another authority's reply, another certificate of the same root, another nonce, another digest, a revoked signer, another root among the anchors, a token outside the attempt's time. The time-window limits are tested with a millisecond token. **What this does not show:** that FreeTSA's real tokens pass: no real token of the new form was ever seen, only OpenSSL's synthetic ones; and the accuracy a provider declares is not checked, and is not independent proof of the time.

* The check cuts the token's time to whole seconds before comparing it with the window: a millisecond token whose whole second is on the limit is accepted (up to 999 ms beyond the limit), the whole second after is refused. The window is the attempt widened by 300 s on both sides, so this is a sub-second leniency on a five-minute tolerance. It is **an observation, not changed**; the test pins the behaviour. The owner's acceptance of it (or not) belongs to the new GO; the check states that it verifies the token's time cut to whole seconds with a tolerance of 300 s, which is not the provider's declared accuracy and not evidence of it.

## Magyarul (rövid)

* **Mi történt:** a küldő az EXECUTION GO alapján egyszer indult, a preflightban megtagadta a küldést (`a policy document differs`, kilépési kód 3), a claim és a kérés előtt. Új claim nincs, a régi claim bájtra azonos. Hálózati forgalomfelvétel nem készült, ezért ez nem független bizonyíték.
* **Mi változott:** a szolgáltató `freetsa.html` oldala. A korábbi példány (Internet Archive, 2026-12-10) bájtra a pinelt digestet adja; az új oldal csak hozzáad (frissítési sor, 7.–9. szakasz), a régi szöveg nem változott, a régi 7.–9. szakasz a 10.–12. lett. Az új szakaszok a szolgáltató állításai (±500 ms pontosság, ezredmásodperces `genTime`, SHA-512, ECDSA P-384, `SigningCertificateV2`); nincs ellenőrizve.
* **Ami nem változott:** a CPS PDF, a CA- és a TSA-tanúsítvány és a CRL (a CRL a tárban lévővel bájtra azonos).
* **A pin:** csak a policy-oldal digestje (`7890c117…` → `210253a6…`). A profil új digestje `2c39b256…85e5`, az előkészített digest `6e6dfad5…3197`.
* **Verifier:** változatlan; szintetikus tokenekkel négy alakban működik (lásd fent). Valódi, új alakú FreeTSA tokent még nem láttunk; a szolgáltató pontossági állítása nem független időbizonyíték.
* **Megfigyelés (nem módosítva):** az ellenőrzés egész másodpercre vágja a token idejét, ezért a határon egy ezredmásodperces token legfeljebb 999 ms-mal a határ túloldalán is elfogadott.

## The second round, 2026-12-17 (`round-2026-12-17/`)

The sender run under S18 (implementation `67c8a762...`) was refused in its preflight: `freetsa.html` had changed again (provider's line "Last updated: 16 December 2026"). No request was made, no new claim, the old claim is byte for byte the same (`refused-attempt/claim-state-after.txt`; no network capture was taken, so this is not independent proof). The raw difference to the page of 15 December (`policy-page/raw-diff.txt`) is five lines: the date, two links from `http` to `https`, and the serial numbers of the two certificates added to the text (they are the serials of the pinned certificates). The CPS PDF, the CA and TSA certificates and the CRL are unchanged (`read-only-fetch/SHA256SUMS`). Only the page's pin changes: `210253a6...` becomes `a5c13d9f...`; the profile's digest `82eb5798fce715ce980bc81eaa1aed353610c5e803b7de96bc6a25b0d6a0807b`, the prepared digest `4078295e1bb3a224cb411cd37b9688b88fcb925818e048b7585dadcef0f38331`. The programs are unchanged. EXECUTION GO S18 is spent, from an old checkout either.

**Magyarul:** a 2026-12-17-i futást a preflight elutasította, kérés nem ment ki. Az oldal öt sorban változott (dátum, két link, két sorszám), más nem változott. Csak a pin módosul. Az S18 elhasznált.

## The CRL round, 2026-12-17 (`round-2026-12-17-crl/`)

The sender run under S21 passed the certificates and both policy documents and was refused at the CRL: `the certificate does not verify against the fresh CRL`. No request was made. **The cause was in our code, not at the provider:** `https://freetsa.org/crl/root_ca.crl` is PEM and the sender read it as DER only; the simulated authority of the self-test served DER, so no gate could see it. The sender could never have sent.

The fix reads either form; the verification is unchanged and the served bytes are kept as they came. `replay_preflight.py` runs the sender's `preflight()` without a network on the five replies saved from that run (`refused-attempt/preflight/`): with the fix it passes (`replay-output.txt`), with the code before it refuses (`replay-output-before-fix.txt`). The replay depends on the date (the pinned certificates and the CRL must be valid), so it is a recorded run and not part of CI. The offline check has not been run on a real FreeTSA token: there is none yet.

`claim-state-after.txt` writes the home directory as `~`.

**Magyarul:** a 2026-12-17-i második futást a CRL-ellenőrzés állította meg, mert a FreeTSA CRL-je PEM, a sender pedig csak DER-t olvasott. Kérés nem ment ki. A javítás mindkét formát olvassa; a mentett valódi válaszokon a preflight átmegy, a régi kóddal elutasít. Az S21 elhasznált.
