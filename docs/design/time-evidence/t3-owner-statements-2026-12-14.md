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
