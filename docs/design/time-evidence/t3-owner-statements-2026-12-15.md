# The owner's statement of 2026-12-15 on the one further attempt (transcribed, verbatim)

Passed into the working session by the owner as pasted text, followed by the owner's own confirmation. **Transcribed statement: not signed, and not verifiable by this repository.** It is a GO to PREPARE and integrate a GO record. **It is NOT the execution confirmation: the owner confirms the sending separately, after the record is integrated and checked.**

## S14: the decision on the second time stamp

**Provenance (stated plainly).** The text below was drafted by the independent review, not by the owner, and was offered to the owner to send back "if they agree". The owner adopted it in the working session on 2026-12-15 with their own words:

> egyetértek a javaslattal GO

The adoption covers what the text says: S12 and S13 (which are the review's decision proposals, see the provenance note in `t3-owner-statements-2026-12-14.md`), the continued public availability of the incident summary and the related statements, the integrated implementation, and the one further attempt with its risks. The publication decision is **present tense**; it is not a retroactive permission for the push of 2026-12-14.

> **TULAJDONOSI DÖNTÉS – T3 SECOND STAMP**
>
> Az S12 és S13 döntési javaslatok tartalmát elfogadom.
>
> Az incidens-összefoglaló és a kapcsolódó nyilatkozatok további nyilvános elérhetőségét jóváhagyom. Ez jelen idejű döntés, nem visszamenőleges publikációs engedély.
>
> A `c13113460fcbcdec93ba08643789a0b46377097a` integrált implementációt elfogadom.
>
> Tudomásul veszem és elfogadom:
>
> 1. A december 11-i négy korábbi FreeTSA-kérés HTTP 500 eredményét és a szolgáltatói feldolgozás bizonytalanságát.
> 2. A december 14-i incidens fennmaradó bizonytalanságát.
> 3. A valódi FreeTSA-integráció teljes körű végponttól végpontig tartó tesztelésének hiányát.
> 4. Annak lehetőségét, hogy az egyetlen további kísérlet elfogadható token nélkül fogy el.
> 5. Sikertelenség esetén nincs újrapróbálkozás és nincs automatikus implementációmódosítás.
>
> Engedélyezem az ezeknek megfelelő, egyetlen további kísérletre vonatkozó GO rekord elkészítését és nyilvános PR-ban történő integrációs előkészítését.
>
> A GO az eredeti, változatlan 92 rekordos manifestre, a request-2.tsq kérésre és a fenti integrációs commitra vonatkozzon.
>
> A PR elkészülte után kérem a pontos HEAD-et, a GO rekord teljes tartalmát, digestjét és a gate eredményét.
>
> A tényleges küldéshez a GO rekord integrációja és ellenőrzése után külön végrehajtási megerősítést adok.
>
> A régi claim, a korábbi kérés, a manifest és az incident evidencia változatlanul megőrzendő.
>
> A teljes T3 továbbra is NOT_PREPARED. A #67 nyitva marad.

## S15: EXECUTION GO for the one further attempt (transcribed, verbatim; the attempt was REFUSED by the sender's preflight)

**Provenance.** Passed into the working session by the owner as pasted text on 2026-12-15, after the pull request that integrated the GO record (#70) had been merged and its post-merge CI (49587225523) had succeeded. It is the separate execution confirmation that S14 announced. **Transcribed: not signed, and not verifiable by this repository.** Result: the sender was started once and refused in its preflight (`docs/evidence/time-second-stamp-policy-2026-12-15/`); no request was made. This statement authorised that one run and the preflight; **it does not authorise a run under a changed implementation or a changed pin, and it is spent: it is not used for another start, from an old checkout either (a procedural rule, see `docs/evidence/time-second-stamp-policy-2026-12-15/README.md`).**

> **EXECUTION GO – T3 SECOND TIMESTAMP**
>
> Tulajdonosként engedélyezem az egyetlen további FreeTSA-időbélyegzési kísérlet tényleges végrehajtását.
>
> **Kötelező kötések:**
>
> - Integrációs commit: `9d42c613ba5fad52eddddacb8b16b597926ab28a`
> - Implementáció: `c13113460fcbcdec93ba08643789a0b46377097a`
> - GO SHA-256: `d6af9a32d7f9ebe63f1c4d82b3c92b863f97744b07da799b703d1cc4d5c2281a`
> - Request SHA-256: `6542cf10ed3900facbee609124977729c3522ff0d20165fc6723868a67948410`
> - Manifest SHA-256: `e8b457e62d9411fec5846215ffa91e2ea5ea5bbd7fd3540932d6180314592045`
> - CI: `49587225523`, 11/11 PASS.
>
> A korábban rögzített kockázatokat elfogadom.
>
> **Végrehajtási sorrend:** 1. A végrehajtási környezet és a fenti kötések utolsó ellenőrzése. 2. A gépi kapu ellenőrzése. 3. A jóváhagyott sender egyszeri indítása, a beépített preflighttal. 4. Sikeres preflight esetén egyetlen időbélyeg-kérés. 5. A teljes válasz és a végrehajtási evidencia megőrzése. 6. Token esetén a jóváhagyott offline verifier futtatása és az eredmény rögzítése.
>
> Bármely előfeltétel eltérése esetén HOLD.
>
> Sikertelen preflight, HTTP-hiba, bizonytalan transporteredmény vagy sikertelen kriptográfiai ellenőrzés esetén nincs automatikus újrapróbálkozás, nincs claim-törlés és nincs implementációmódosítás.
>
> A régi claim, a korábbi kérés, az eredeti manifest és az incident evidencia változatlanul megőrzendő.
>
> A végrehajtás után teljes, tényszerű evidenciacsomagot és zárójelentést kérek.
>
> A token végleges elfogadása külön döntés.
>
> A teljes T3 továbbra is NOT_PREPARED, a #67 nyitva marad.

## S16: GO to prepare the controlled policy-pin update (transcribed, verbatim)

**Provenance.** Passed into the working session by the owner as pasted text on 2026-12-15, after the refusal above. **Transcribed: not signed, and not verifiable by this repository.** It is a GO to PREPARE a pull request. It is **not** a GO to merge, to send, or to run the sender, and no GO record for the new implementation exists: `drafts/t3-second-stamp-go-pin-update-DRAFT.yaml` is an unapproved draft and lies where the gate does not read it.

> **GO – CONTROLLED POLICY UPDATE PREPARATION**
>
> A pin-frissítés előkészítését engedélyezem. Nem várunk a szolgáltatói oldal stabilizálódására.
>
> Ez előkészítési GO, nem küldési GO.
>
> **1. Evidencia**
>
> - Őrizd meg a sikertelen preflight teljes evidenciáját.
> - Rögzítsd a régi és az új policy teljes digestjét.
> - Ha elérhető hiteles korábbi példány, végezz tartalmi összehasonlítást.
> - Ha nincs korábbi példány, ezt dokumentáld. Ne állítsd, hogy minden változás ismert.
> - Ellenőrizd a CPS PDF-et, a tanúsítványokat és a CRL-t. Ehhez a szükséges read-only letöltések engedélyezettek. Időbélyeg-kérés nem.
>
> **2. Kompatibilitás**
>
> A meglévő verifierrel végezz célzott, szintetikus vizsgálatot:
>
> - Ezredmásodperces genTime.
> - Aláírt accuracy mező, ±500 ms.
> - A két mező együttes jelenléte.
> - Időablak határértékei.
> - Változatlan nonce-, digest-, aláíró-, trust-chain- és CRL-ellenőrzés.
>
> Az accuracy szolgáltatói állítását ne keverd össze a tényleges időpontosság független bizonyításával.
>
> Ha a meglévő verifier megfelelően működik, ne módosítsd az alkalmazáskódot. Ha nem, először findingot kérek.
>
> **3. Integráció**
>
> Készíts külön PR-t az ellenőrzött policy-pin frissítésére, a kapcsolódó evidenciákkal és tesztekkel.
>
> A korábbi GO rekordot történeti evidenciaként őrizd meg. Az új implementációhoz ne maradjon érvényes régi végrehajtási engedély.
>
> Az új GO egyelőre csak jóváhagyatlan tervezet legyen.
>
> Az eredeti manifest és a request-2.tsq változatlan marad. Új nonce vagy új kérés jelenleg nem szükséges, mert a korábbi preflight nem fogyasztotta el a küldési jogot.
>
> Teljes CI és mutációs ellenőrzés szükséges.
>
> **4. Változatlan tiltások**
>
> - Nincs merge.
> - Nincs időbélyeg-kérés.
> - Nincs sender-újraindítás.
> - Nincs claim-módosítás.
> - Nincs automatikus GO-aktiválás.
> - Nincs ellenőrzési követelmény gyengítése.
>
> A PR elkészülte után független review következik.
>
> Teljes T3: NOT_PREPARED.
> A #67 nyitva marad.
