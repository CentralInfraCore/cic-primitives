# T3 időbélyeg-szolgáltatók: a DigiCert és a GlobalSign csak olvasási kutatása (2026-11-23)

Az angol változat (`docs/en/T3-TSA-PROVIDER-RESEARCH.md`) a normatív; ez az összefoglaló. **A tulajdonos 2026-11-23-i nyilatkozatának egyetlen engedélye alapján, csak olvasással történt: semmit nem kértünk a szolgáltatóktól** (nincs időbélyegkérés, fiók, vásárlás, kapcsolatfelvétel, kulcs). **Az eredmény nem automatikus feltételteljesülés:** ahol hiányzik a bizonyíték, a feltétel `open` marad.

1. **Hét feltételből kettő záródik, öt nyitott marad.** `C-Q2-1` (DigiCert RFC 3161-kompatibilitás): **támogatott, a készenléti rekordban `verified`** (DigiCert saját oldala dokumentálja a szervert; a 2026-11-03-i három token mutatja, hogy a kérésalakunkat elfogadja). `C-Q2-2` (a **publikált** lánc, a független horgony és a megnevezett, tesztelt ellenőrzési eljárás): **`verified`** (**T3-F7:** a pre-feltétel már nem kéri a később készülő tokenek láncát, az `C-CAP-1`, `needs_tokens`, capture fázis). Nyitott: C-Q2-3 (a DigiCert forrásai **hallgatnak** a használati feltételekről: a hallgatás nem engedély és nem tilalom), C-Q2-4..6 (GlobalSign: marketingoldal és egy viszonteladó által idézett közlemény; lánc nincs beszerezve; a feltételek nem találhatók, kereskedelmi fiók-folyamat), C-Q2-7 (függetlenség: csak nevek és hierarchiák).
2. **A DigiCert-lánc helyben ellenőrizve:** a három responder `timestampsign` célra a CA-n át az **önaláírt DigiCert Trusted Root G4-hez** ellenőrződik, ez a 2026-11-03-án őrzött horgony (rögzített ujjlenyomattal). **Csapda:** az oldal `DigiCertTrustedRootG4.cer` fájlja a **keresztaláírt** gyökér (más ujjlenyomat, 2031-11-09-ig érvényes), nem a horgony. **Mért gyengeség:** az OpenSSL 3.5 nem önaláírt CA-t is elfogad horgonynak, ezért az ujjlenyomat-rögzítés tesz a lánccal véget a gyökérben; az önteszt pontosan ezt a cserét ülteti be.
3. **A GlobalSign:** az RFC 3161 URL (`…/tsa/r45standard`) csak **másodlagos forrásból** (viszonteladó) ismert; a GlobalSign TimeStamping előfizetői szerződése **tanúsítványokról** szól, nem a szolgáltatás használatáról; egy keresőtalálat egy japán akkreditált termék feltételeiről **nem olvasott, nem támaszkodunk rá** (keresőtalálat soha nem támogathat megállapítást).
4. **Ellenőrzés:** `docs/evidence/time-tsa-research/check_tsa_research.py` (önteszt 18 ellenőrzés: beültetett hibák a megállapításokban, feltételekben, a készenléti rekord kapcsolatában, a láncban; infrastruktúra-hiba 2-es kilépés). Egy feltétel csak akkor `supported`, ha **minden** megállapítása támogat, **egy döntő** és **elsődleges forrásból** való; a készenléti rekord egy C-Q2-* feltételt csak akkor jelölhet `verified`-nek, ha a kutatás `supported`.
5. **Nem mutatja:** egyik szolgáltató engedélye, költsége, korlátja; a vizsgált oldalak nincsenek archiválva (csak a digestjük), a tanúsítványok igen; a nyitottak lezárása tulajdonosi lépést kíván (kapcsolatfelvétel vagy az engedély nélküli használat elfogadása, GlobalSign-lánc a saját tárolójukból), ez **nincs elindítva**. Az S3/S10 tárolódöntés külön előkészítés, semmi nincs felállítva.

## 6. FreeTSA, javasolt második szolgáltató (2026-12-11)

A tulajdonos 2026-12-11-i GO-ja alapján. Csak olvasás: időbélyeg-kérés nem ment. A megerősített Q2 határozat a DigiCertet és a GlobalSignt nevezi meg; **a FreeTSA felvétele ennek módosítása, tulajdonosi döntés**. Leletek: R-FT-01..07, feltételek: C-FT-1..4.

| Feltétel | Eredmény |
|---|---|
| C-FT-1 RFC 3161 kompatibilitás | alátámasztott (dokumentáció; a kérésforma nem próbált) |
| C-FT-2 publikált lánc és CRL | alátámasztott; **`-x509_strict` alatt elbukik** (a gyökér basicConstraints mezője nem kritikus) |
| C-FT-3 független forrású bizalmi horgony | **nyitott**: a gyökér saját közzététel, operációs rendszer tárában nincs; az archív pillanatképek szerint 2016 óta változatlan |
| C-FT-4 feltételek és engedély | alátámasztott: nyilvános, IP-nként 1 kérés/s, kereskedelmi használat engedett, SLA nincs |

Token nélkül nem ismert: a TSA policy OID és a token pontossági mezője (a tanúsítvány 1.3.5.8 tanúsítvány-policyt hordoz, ez nem a token policyja). A szolgáltató nem nyilatkozik a kulcsvédelemről, az időforrásról, a kulcskompromittálódás és a megszűnés kezeléséről, a megőrzésről. Az üzemeltető jogi személy nélküli nonprofit projekt. **Értékelés:** ugyanazon digest második, kiegészítő bélyegzőjének alkalmas; egyedüli bizalmi alapnak nem. Offline ellenőrzéshez minden token mellé: `tsa.crt`, `cacert.pem`, a rögzítés napi CRL, a feltételek és a CPS bájtjai; a kérésben a tanúsítványt is kérni kell (`-cert`).

A készültségi ellenőrző csak a DigiCertet és a GlobalSignt számolja (`FIRST_AUTHORITIES`); ez a rekord azon nem változtat.

## 7. Stamper és a Stanford szolgáltatás (2026-12-11)

Csak olvasás; digest nem ment ki. Leletek: R-SP-01..04 és R-SU-01..04.

| | Stamper (I. T. Consultancy Ltd, Jersey) | Stanford Trusted Timestamping |
|---|---|---|
| Mi ez | saját RFC 3161 TSA, 1995 óta PGP-lánccal | nem TSA: egy digestet a DigiCert, IdenTrust, GlobalSign, Sectigo, Microsoft, Apple bélyegzi |
| Horgony | saját közzététel, nincs CRL/OCSP, 2025-12-es kulcsok (**nyitott**) | a hatból négy az operációs rendszer tárához ellenőrződik |
| Feltételek | ingyenes, kimondott, „as is”, értesítés nélkül megvonható | ingyenes; **a hat szolgáltató engedélye nincs kimondva** |
| Nyilvánosság | az aláírások nyilvánosak | **a digest és a bélyegek nyilvánosak**, IP-napló 400 napig |
| Hosszú táv | napi és heti aláíráslánc | napi bélyeg SHA-1 git fejen, nem evidenciarekord |

**Értékelés:** a Stanford válaszai adják költség nélkül a legerősebb horgonyokat, ha a manifest-digest nyilvánossága elfogadható; a letöltött válaszokat, tanúsítványokat és CRL-eket magunknál kell őrizni, a tárhelyükre nem szabad hagyatkozni. A FreeTSA marad a közvetlen, független bélyeg. A Stamper tartalék.
