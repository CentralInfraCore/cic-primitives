# The owner's statement of 2026-12-14 on the gate of the second time stamp (transcribed, verbatim)

Passed into the working session by the owner as pasted text. **Transcribed statement: not signed, and not verifiable by this repository.** It is a GO to IMPLEMENT a gate and open a PR. **It is NOT a GO to perform a time stamping.**

Earlier the same day the owner passed in a narrowed GO for one request, with the condition that the execution stays on HOLD if the exception cannot be represented in the rules then in force. Measured: it could not (the checker knew the gates `t3-execution` and `t3-first-stamp` only), so nothing was sent.

## S11: the GO to implement the gate t3-second-stamp

> **GO – T3 SECOND STAMP GATE IMPLEMENTATION**
>
> Engedélyezem a cic-primitives ellenőrzőjének bővítését önálló `t3-second-stamp` kapuval, valamint a módosítást tartalmazó PR megnyitását a `devel` ágra.
>
> **Kötelező szemantikai feltételek:**
>
> - A meglévő `t3-first-stamp` és `t3-execution` kapuk szemantikája változatlan marad.
> - Az új kapu nem módosíthatja és nem enyhítheti a teljes T3 elfogadási feltételeit.
> - A második időbélyeg kizárólag az első időbélyeghez tartozó változatlan manifest teljes digestjéhez köthető.
> - Az engedély egy konkrét hatóságra, egy konkrét kérésre és egyetlen küldési kísérletre vonatkozhat.
> - A hiányzó T3 előfeltételeket explicit módon rögzíteni kell.
> - A GO rögzítése, a végrehajtási kísérlet, a szolgáltatói válasz, a kriptográfiai ellenőrzés és a bizonyíték elfogadása elkülönített állapotok legyenek.
> - A második szolgáltató eltérő identitása önmagában nem bizonyítja a két hatóság függetlenségét.
> - Ismeretlen, hiányos vagy ellentmondásos rekord esetén fail-closed működés kötelező.
>
> **Kötelező ellenőrzések:**
>
> - Pozitív és negatív tesztek.
> - Regressziós ellenőrzés a meglévő kapukra.
> - Mutációs ellenőrzés az új döntési logikára.
> - Hibás digest, módosított manifest, hibás hatóság, hiányzó GO és ismételt végrehajtási kísérlet elutasítása.
> - Annak bizonyítása, hogy az új kapu sikeres állapota sem eredményezheti önmagában a teljes T3 elfogadását.
>
> A PR tartalmazza a szemantikai változás leírását, a teszteredményeket, a mutációs eredményeket és a fennmaradó korlátokat.
>
> **Nem engedélyezett:**
>
> - Merge.
> - Külső időbélyeg-kérés.
> - A meglévő első időbélyeg vagy GO-rekord módosítása.
> - A teljes T3 státuszának előléptetése.
> - A cic-primitives#67 lezárása.
>
> A jelenlegi végrehajtási HOLD változatlanul érvényes.
>
> A PR független review-ja és merge-je után a tényleges időbélyeg-kéréshez új, külön tulajdonosi GO szükséges.

## S12: the recovery path (request 2)

> **DÖNTÉS – B RECOVERY PATH**
>
> A B helyreállítási út előkészítését engedélyezem.
>
> A 2026-12-11-i változatlan kérés használatára vonatkozó kikötést kizárólag az új kérés előkészítésének céljára feloldom.
>
> **Kötelező feltételek:**
>
> 1. A meglévő claim változatlanul megőrzendő. Törlése, módosítása és újraaktiválása tilos.
> 2. A régi kérés, annak digestje és az incident rekord megőrzendő.
> 3. Az eredeti 92 rekordos manifest bájtszinten változatlan marad.
> 4. Az új RFC 3161 kérés új, kriptográfiailag megfelelő véletlen nonce-szal készüljön.
> 5. Az új kérés manifest-digestje egyezzen az első Stamper-bélyeg manifest-digestjével.
> 6. Az új és a régi kérés közötti helyreállítási kapcsolat explicit módon legyen dokumentálva.
> 7. A korábbi kérés nem használható fel újra.
> 8. Az incident státusza ne állítsa bizonyított tényként a külső POST elmaradását.
> 9. Az új GO egyelőre csak jóváhagyatlan tervezet lehet. A tényleges GO-nak az esetleges korábbi külső kérés fennmaradó bizonytalanságát is explicit módon kezelnie kell.
>
> **Tesztizoláció**
>
> A Factory saját megállapítása szerint a jelenlegi izoláció nem biztonsági határ.
>
> Ezért a küldő és a verifier mutációs tesztelésénél a külső hálózati elérést a tesztelt kódtól független, operációs rendszer szintű kontrollal kell megakadályozni.
>
> A tesztek kizárólag elkülönített HOME, XDG_STATE_HOME, Git repository, végrehajtási állapottér és szintetikus kérésdigest alatt futhatnak. Az éles kérés offline parser-fixture-ként vizsgálható, de küldési tesztben nem használható.

## S13: what the four earlier requests and the further GO mean

> A december 11-i négy tényleges küldési kísérletet és a december 14-i tesztfutások bizonytalanságát külön történeti evidenciaként kell megőrizni.
>
> A HTTP 500 nem bizonyítja a szolgáltatói feldolgozás elmaradását.
>
> Az új GO-tervezet egyetlen további, külön engedélyezendő kísérletre vonatkozhat, nem a teljes történeti folyamat első vagy egyetlen kísérletére.

## Provenance-megjegyzés az S12-höz és az S13-hoz (a munkamenet jegyzete, 2026-12-14; nem tulajdonosi nyilatkozat)

* **Hogyan érkezett:** mindkét szöveget a tulajdonos illesztette be a munkamenetbe.
* **Ki fogalmazta:** a beillesztett független review szerint ezek eredetileg a review döntési javaslatai, nem a tulajdonos saját szövegei.
* **Elfogadás:** a tulajdonos külön, saját szavaival történő megerősítése e jegyzet időpontjáig **nincs rögzítve**. A beillesztés ténye a fenti; hogy ez elfogadás-e, a tulajdonos döntése.
* **Publikáció:** az S12, az S13 és az incidens-összefoglaló nyilvánosságra hozatalára **kifejezett engedély nem volt**. A publikus repóba a `2c4507b` commit pusholásával kerültek; ezt a munkamenet végezte, előzetes kérdés nélkül. Utólagos jóváhagyás nincs és nem is kerül ide visszadátumozva.
* A dokumentumok nem lettek törölve, a Git-történet nem lett átírva.
* **Elfogadás (2026-12-15):** a tulajdonos a saját szavaival elfogadta, lásd `t3-owner-statements-2026-12-15.md` (S14).
