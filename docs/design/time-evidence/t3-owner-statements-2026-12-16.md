# The owner's statement of 2026-12-16 on the new GO record (transcribed, verbatim)

**Transcribed statement: not signed, and not verifiable by this repository.** It is a GO to PREPARE and integrate a GO record. **It is NOT the execution confirmation, and not a GO to merge or to send.**

## S17: the GO for one further attempt after the policy-pin update

**Provenance (stated plainly).** The text below was drafted by the independent review, not by the owner, as a text to be sent "if you agree". The owner pasted the whole review into the working session on 2026-12-16 in answer to the executor's question whether to create the GO record pull request. The executor asked for a confirmation in the owner's own words; the owner answered:

> miért félsz?

> hányszor illesztettem be tanácsadó szövegét? azt hiszed nem olvasom el azt hiszed nem értek vele egyet?

The executor took this as the owner's statement that they had read the pasted text and agree with it, said so before committing, and the owner reviews the pull request before any merge.

The review's clarification of acceptance point 6, quoted:

> Egyetlen pontosítást tennék a 6. ponthoz: a helyi küldési jog nem fogyott el, de a külső hálózati eseményekről nincs független bizonyíték. Ezt a különbséget őrizzük meg.

The adopted text:

> GO. Elfogadom a döntési csomag mind a hat pontját a fenti pontosítással, a december 11-i négy HTTP 500-as küldés előzményeit és az egyszeri kísérlet fennmaradó kockázatait.
>
> Engedélyezem az új GO rekord létrehozását a megadott értékekkel:
> - approved: true
> - owner_acknowledges_unproven: true
> - implementation_commit: 67c8a762c2448a48849c6c379bbdc0f4c5d9b1fc
> - max_requests: 1
> Készítsd el a külön PR-t, futtasd le a teljes CI-t, és add át független review-ra.
>
> Sem a merge-et, sem a tényleges küldést, sem a claim módosítását nem engedélyezem ezzel a döntéssel. A korábbi EXECUTION GO továbbra is elhasznált.

## The six acceptance points (the executor's decision package, in English)

1. The new content of the policy page (`210253a6...`) and the pin update are accepted for this attempt.
2. The provider's accuracy statements (±500 ms, millisecond `genTime`) are not independently verified.
3. No real FreeTSA token of the new form has been checked; the verifier's compatibility is synthetic only.
4. The offline check compares the token's time cut to whole seconds with a tolerance of 300 s, so up to 999 ms more is accepted at the upper limit. Accepted.
5. The earlier EXECUTION GO (S15) is spent and is not used for any start, from an old checkout either.
6. The refused preflight did not consume the LOCAL right to send (no claim, no ref). There is no independent evidence about external network events.
