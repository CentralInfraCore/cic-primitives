# The owner's statements of 2026-12-17 (transcribed, verbatim)

**Transcribed statements: not signed, and not verifiable by this repository.**

## S18: EXECUTION GO (spent; the attempt was REFUSED by the sender's preflight)

**Provenance.** The text was drafted by the independent review as a text for the owner's approval; the owner pasted the whole review into the working session on 2026-12-17 in answer to the executor's request for an EXECUTION GO, and the executor acted on it as the owner's approval. Result: the sender was started once and refused in its preflight; no request was made (`docs/evidence/time-second-stamp-policy-2026-12-15/round-2026-12-17/`). **It is spent: it is not used for another start, from an old checkout either.**

> EXECUTION GO – 2026-12-17
>
> Engedélyezem az S17 GO rekord szerinti második időbélyegzési kísérlet egyszeri végrehajtását.
> - Integrációs commit: e20db94f0d3047c31ba02997553e75c86449f6d0
> - Implementációs commit: 67c8a762c2448a48849c6c379bbdc0f4c5d9b1fc
> - GO digest: 3cb585f3aba08fbf74ab8b4a5b86ec21428ce929ab25936e303878a0aca42655
> - Post-merge CI: 49911734554, 11/11 PASS.
> A kötéseket és a claim állapotát közvetlenül a végrehajtás előtt ellenőrizd újra.
>
> Engedélyezett egyetlen sender-indítás, a beépített preflighttal, legfeljebb egy POST kéréssel. Bármilyen hiba esetén nincs újrapróbálkozás, pin-frissítés vagy automatikus kódmódosítás.
>
> A régi claim és a történeti evidenciák maradjanak érintetlenek. Minden új evidenciát őrizz meg.
>
> Token érkezése esetén futtasd le a kötött offline verifiert, és jelentsd az eredményt. A teljes T3 státuszát ne változtasd meg automatikusan, a #67 maradjon nyitva.

## S19: prepare a second policy-pin update

**Provenance.** The executor offered: "A) another pin round (pin PR, new GO PR, new EXECUTION GO); B) the policy page's pin stops being blocking" and asked whether to prepare the pin PR under A, without merge and without sending. The owner answered:

> A

## S20: conditional GO for the integration of #73 and of the new GO record

**Provenance.** The executor proposed a combined conditional decision and asked whether the owner approves it; the owner answered "elfogadom a javaslatokat:" and then pasted the independent review, which contains the decision text below, and after it "folytatás hajrá:" with the review's instruction to continue to the state before the EXECUTION GO. The text was drafted by the review, not by the owner.

> GO – feltételes integrációs engedély.
>
> Engedélyezem a #73 normál merge committal történő integrációját:
> - HEAD: ca8e08e0644fc8fda704fc90c752e718952ada8e
> - Bázis: e20db94f0d3047c31ba02997553e75c86449f6d0
> - CI: 49985353575, 11/11 PASS.
> Zöld post-merge CI után készítsd el az új GO rekordot a #73 integrációs commitjához kötve, az S17 elfogadásainak fenntartásával, az új policy-pin elfogadásával és az alábbi prepared digesttel:
>
> 4078295e1bb3a224cb411cd37b9688b88fcb925818e048b7585dadcef0f38331
>
> Az S15 és S18 EXECUTION GO elhasznált. A korábbi preflight-elutasítások külső hálózati eseményeiről továbbra sincs független bizonyíték. A harness finding nyitott marad.
>
> Engedélyezem az új GO PR merge-jét is, amennyiben kizárólag a GO rekord, a tulajdonosi nyilatkozat és a Makefile várt változásait tartalmazza, minden kötés egyezik, és a teljes CI sikeres.
>
> Bármely feltétel eltérése esetén HOLD. A küldéshez továbbra is külön EXECUTION GO szükséges.

## S21: EXECUTION GO (spent; the attempt was REFUSED by the sender's preflight)

**Provenance.** The text was drafted by the independent review as a text for the owner's approval; the owner pasted the whole review into the working session on 2026-12-17 in answer to the executor's request for an EXECUTION GO. Result: the sender was started once (13:03:53Z) and refused in its preflight (the CRL); no request was made (`docs/evidence/time-second-stamp-policy-2026-12-15/round-2026-12-17-crl/`). **It is spent.**

> EXECUTION GO – 2026-12-17
>
> Engedélyezem az S20 GO rekord szerinti egyszeri végrehajtást a megadott, ellenőrzött kötésekkel.
>
> Indítsd el egyszer a sendert a beépített preflighttal. Legfeljebb egy POST engedélyezett.
>
> Token érkezése esetén végezd el az offline ellenőrzést és őrizd meg az evidenciát.
>
> Hiba esetén nincs újrapróbálkozás, automatikus pin-frissítés vagy kódmódosítás.
>
> A #67 nyitva marad.

## S22: GO for the CRL compatibility fix

**Provenance.** A review with this text, pasted by the owner on 2026-12-17 in answer to the executor's question whether to prepare the CRL fix.

> GO – kizárólag a CRL-kompatibilitási javításra.
>
> - Kezeld a PEM és DER formátumot egyaránt, megőrizve a szigorú tanúsítvány- és visszavonási ellenőrzést.
> - Az eredeti CRL bájtjait változatlanul őrizd meg evidenciaként.
> - Teszteld mindkét formátumot, valamint a hibás, lejárt, idegen hitelesítőhöz tartozó és visszavont tanúsítványt tartalmazó CRL-eket.
> - A teljes preflightot reprodukáld a mentett valódi szolgáltatói válaszokon, hálózat nélküli környezetben, küldés nélkül.
> - A felhasznált végrehajtási engedély kerüljön a történeti evidenciák közé.
> - Készíts egyetlen javítási PR-t, teljes CI-vel.
> - A harness javítását ne keverd ebbe.
> - Merge és tényleges küldés továbbra is HOLD.

## S23: carry it through to the end

**Provenance.** The owner's own message, typed while the executor was working on S22, on 2026-12-17.

> és kérlek az időkorlát miatt a folyamatott autonom módon csináld végig PR elfogadás meg minden a végeredmény érdekel csak

**The executor's reading** (stated to the owner in the session before acting): it lifts the HOLD of S22 on merge and on sending: merge the fix PR, record a new GO in its own PR and merge it, and start the sender once. The conditions of S22 and of the earlier GOs stay: green CI, the offline preflight on the real replies passes, at most one POST, no retry, the old claim untouched, #67 stays open.

## The GO record written under S23

The CRL fix was merged as `fb63465d8b44acd3e64cb418be8f7c1b8f898029` (PR #75, CI 50067738578, 11/11). The record `t3-second-stamp-go.yaml` names that commit and S23, and carries the terms of S20 unchanged (one request, the same waived conditions, the same request and manifest, `owner_acknowledges_unproven`). The executor wrote the record; the owner did not restate those terms. One start of the sender follows under S23; there is no retry.

## The result under S23

The sender was started once (2026-12-17T14:53:11Z, integration `15ae86a67592415063807a51bbe30ceddf139cfd`, implementation `fb63465d8b44acd3e64cb418be8f7c1b8f898029`, CI 50076538055, 11/11): one request, HTTP 200, a token with the time 2026-12-17T14:53:16Z. The offline check passed and is recorded (`docs/evidence/time-second-stamp/results/verify.log`). The claim of `request-2.tsq` is taken; S23 is spent. One second token is not the closing of T3: the full status stays NOT_PREPARED.
