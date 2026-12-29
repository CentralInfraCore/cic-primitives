# Release 0.2.2 — a v0.2.1 változatlan tartalma a 2027-es lánccal (KIADÁSJELÖLT, aláíratlan)

Állapot: **jelölt.** Ez az ág nem tartalmaz aláírt kiadást; a kiadás (pledge, `make release`, ellenjegyzés, tag) külön, kimondott GO-t kér.

## Miért
A `primitives/@v0.2.1` rekord szerzői tanúsítványa 2026-12-31 13:22:59 UTC-kor, a CIC Source CA tanúsítványa 13:22:39-kor lejár; a rekord `Current` módban utána nem ellenőrizhető. A kiadás tartalma nem hibás: a 2027-es lánccal kell ugyanazt kiadni, hogy egy tanúsítvány lejárata ne szabja meg a valódi (OCI) demonstráció időpontját. Új PKI-funkció nincs: a meglévő `pledge` / `release` / ellenjegyzési mechanizmus fut, 2027-es kulccsal és tanúsítvánnyal.

## Mi marad változatlan
- A forrás: ez az ág a `106965b` commitról indul, azon, amelyből a v0.2.1 készült (`provenance.source_commit`). **Nem a `devel`-ről:** a `devel` három nyilvántartott artifactban eltér a v0.2.1 rekordtól (`proposals/atom-grammar/P0-4-MIGRATION.md`, `release.schema.yaml`, a `docs/en/RELEASE-RECORD-CONTRACT.md` hiányzik), tehát onnan más tartalom jönne ki.
- Mért (2026-12-29, a v0.2.1 rekord alapján, `git show 5e8c321:release/cic-primitives-v0.2.1.yaml`): ezen az ágon a 13 spec `meta_hash`-e és a 30 deklarált artifact digestje **mind egyezik** a rekordéval (0 eltérés); a `devel`-en 3 eltérés van.

## Ami szükségszerűen más
- A verzió (`0.2.2`; a kiadási ág neve szabja meg, és a fordító szigorú +1 lépést vár a `primitives/@v0.2.1` tag után). A `_inject_version` a specek `v0.x.dev` helyőrzőit az új verzióra cseréli: a speckek `spec` tartalmában a verzió-sztring változik, a forrásfájlok bájtjai (és a `meta_hash`) nem.
- `timestamp`, `createdBy`, `release.createdBy`, `cic_countersign`, `build_hash`, aláírás: a 2027-es lánc.
- A `commitment.yaml` pledge: a `106965b`-ban lévő pledge szerzői tanúsítványa 2026-12-31-ig él, a kiadás előtt új pledge kell (`make pledge`, Vault, 2027-es szerzői tanúsítvány). Ez forrásfájl-változás (`commitment.yaml`), nem séma-változás.

## Teendők (mindegyik külön GO-t kér: aláírás, Vault, tag, push)
1. `make pledge` a 2027-es szerzői tanúsítvánnyal; pledge-commit az ágon.
2. `make release` (az ágnév `primitives/releases/v0.2.2`), `release/cic-primitives-v0.2.2.yaml`.
3. CICSourceCA ellenjegyzés (a 2026-12-28-án a sémákra használt módszerrel).
4. Offline ellenőrzés: a 13 `meta_hash` és a 30 artifact digest egyezik a v0.2.1 rekordéval; `verify-release --strict`.
5. Relay-oldal: a valódi lánc `REAL_PRIMITIVE_RECORD` pinje és a primitives-policy a v0.2.2 rekordra; az egyesített policy befogadja-e, **mérendő** (a hat 2027-es elem befogadása mért, a v0.2.2 rekordé még nem).
6. Tag `primitives/@v0.2.2`, PR.
