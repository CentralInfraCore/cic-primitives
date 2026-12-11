# The owner's statement of 2026-12-11 on T3 (transcribed, verbatim)

Passed into the working session by the owner. **Transcribed statement: not signed, and not verifiable by this repository.** It is NOT a GO to perform a time stamping.

## S4: the research use of FreeTSA and the preparation of the amendment of Q2

> GO a Q2 módosításának és az ellenőrző célzott bővítésének előkészítésére.
>
> A FreeTSA kutatási célú, dokumentált korlátozású bizalmi horgonyként elfogadható.
>
> A szigorú X.509 ellenőrzés hibáját ne általános validációs lazítással kezeld. A kivétel legyen explicit, szolgáltatóhoz és konkrét tanúsítványhoz kötött.
>
> A Stanford legyen a másodlagos, nyilvánosan ellenőrizhető időbizonyíték jelöltje. A Stamper tartalék.
>
> A Stanford által közvetített TSA-kat egyenként értékeljük, ne tekintsük automatikusan mindegyiket elfogadott bizalmi forrásnak.
>
> A nyers RFC 3161 válaszokat, tanúsítványláncokat, CRL-eket és az alkalmazott policy-verziót saját offline csomagban őrizzük meg.
>
> A DigiCert-levelezés lekerül a kritikus útról.
>
> A korábbi Q2 döntés és történeti evidenciák változatlanul megőrzendők.
>
> A tényleges digestküldés és időbélyegzés külön tulajdonosi GO-ig HOLD.

## S5: the confirmation of Q2-A1, the executor and the order of the GO

> A Q2-A1 módosítást megerősítem.
>
> GO a cic-primitives#62 merge-re, a 0eaf2a780c2517eb57d7180191316fb63965d81b headhez kötve.
>
> A FreeTSA kutatási célú használatát a dokumentált bizalmi korlátozásokkal elfogadom.
>
> A Stanford felé történő digestpublikálás egyelőre HOLD, ne blokkolja az első időbélyegzést.
>
> A végrehajtó a CIC tulajdonosa, Claude technikai közreműködésével.
>
> A tényleges bélyegzési GO-t a független offline példány visszaellenőrzése után adom meg.

Sent into the working session by the owner on 2026-12-11, as pasted text. It is NOT the GO to perform a time stamping.

## S6: the GO for the offline copy

> GO az offline evidenciacsomag másolásának és visszaellenőrzésének technikai végrehajtására.
>
> A C-FS-1 feltételt csak sikeres visszaolvasás után jelöld teljesítettnek.
>
> A tényleges időbélyegzés továbbra is külön GO-hoz kötött.

## S7: the GO of the first time stamp

> GO a cic-primitives#63 merge-re, a 63cfe30799314412a82e09b2c692c3615c245500 headhez kötve.
>
> GO az első T3 időbélyegre a FreeTSA-val, az alábbi előkészítettségi digesthez kötve:
>
> f684ee7a8c374489fb541e8b646f3a717c0cea13d30405601a18ffde8a7ee6d4
>
> Az időbélyegzendő manifest SHA-256:
>
> e8b457e62d9411fec5846215ffa91e2ea5ea5bbd7fd3540932d6180314592045
>
> Eltérés esetén állj meg.
>
> Rögzítsd a végleges GO rekordot, hajtsd végre az első időbélyegzést, majd végezd el a teljes offline kriptográfiai ellenőrzést és a helyi, illetve offline példány aktualizálását.
>
> A Stanford digestpublikálása továbbra is HOLD.
>
> Az első időbélyegzés eredményét ne minősítsd a teljes T3 lezárásának.

Sent into the working session by the owner on 2026-12-11, as pasted text.


## S8: the GO to repeat the request after the HTTP 500

> GO a FreeTSA időbélyegzési kérés megismétlésére.
>
> - Változatlan request.tsq, manifest-digest és TSA-végpont.
> - Legfeljebb három további kísérlet, közöttük legalább 15 perc.
> - Minden kísérlet teljes HTTP-válaszának és időpontjának megőrzése.
> - Az első érvényes, kriptográfiailag ellenőrzött token után állj meg.
> - Váratlan tanúsítvány-, digest- vagy policy-eltérés esetén azonnali megállás.
>
> Az ismétlési engedélyt külön, az eredeti GO megőrzésével rögzítsd.
>
> A Stanford és a Stamper továbbra is HOLD.
>
> Az M1 és M2 fejlesztési szálakat a TSA rendelkezésre állása ne blokkolja.

Sent into the working session by the owner on 2026-12-11, as pasted text.

## S9: the diagnostic probe, and Stamper as the reserve provider

> GO a diagnosztikai próbára, kizárólag véletlen tesztadatokkal.
> A: SHA-256, nonce. B: SHA-256, nonce nélkül. C: SHA-512, nonce nélkül.
> A kérések között legalább 15 másodperc legyen. Minden válasz teljes mentése szükséges.
> A valódi CIC manifest digestjét ne küldd újra.
> GO a Stamper tartalék szolgáltatóként történő előkészítésére is, hogy ne egyetlen ingyenes szolgáltató rendelkezésre állásától függjünk.
> Új általános kutatási vagy auditciklust nem kérek.

Sent into the working session by the owner on 2026-12-11, as pasted text.

## S10: Q2-A2 confirmed, Stamper, and the GO of one request

> GO a cic-primitives#64 merge-re, a 47b7afd0a8433231b89e47bb395198ba74004408 headhez kötve.
>
> A Q2-A2 módosítást és a C-SP-5 dokumentált bizalmi korlátait elfogadom.
>
> A konkrét T3 manifest digest esetleges nyilvánosságát elfogadom.
>
> GO a Stamper diagnosztikai próbájára véletlen adattal. Sikeres kriptográfiai ellenőrzés esetén GO egyetlen valódi időbélyegzési kérésre az eredeti manifest-digesttel:
>
> e8b457e62d9411fec5846215ffa91e2ea5ea5bbd7fd3540932d6180314592045
>
> Az új előkészítettségi digest változása kizárólag a dokumentált Q2-A2 módosításból és a hozzá tartozó szolgáltatói feltételekből származhat.
>
> Az új GO rekordot a tényleges kérés előtt rögzítsd.
>
> A FreeTSA korábbi rekordjai változatlanok. A Stanford továbbra is HOLD.
>
> Új TSA-kutatási ciklust nem kérek.

Sent into the working session by the owner on 2026-12-11, as pasted text (a draft of the decision with comments around it; the owner's sending it is the decision).

