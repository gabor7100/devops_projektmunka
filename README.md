# TúraNyom – GPX-útvonalak feldolgozása

Egyéni DevOps-projekt kezdőváltozata. GPX-fájlt fogad, PostgreSQL-ben megőrzi,
és külön háttérfolyamattal kiszámítja az útvonal távolságát, szintadatait és
pontszámát. Az eredmény weboldalon megtekinthető és JSON-ként letölthető.

**Állapot:** az első alkalmazásmérföldkő. A teljes kurzusprojekt további
kiadási, telepítési, megfigyelhetőségi és helyreállítási feladatai a
[munkatervben](docs/PROJECT_PLAN.md) szerepelnek. Ez a csomag még nem végleges beadás.

## Első indítás – WSL terminálban

Szükséges: működő Docker Engine és Docker Compose plugin, Git. Helyi Python
telepítése az alkalmazás futtatásához nem kell. A korábbi `/mnt/c` és CRLF
hibák elkerülésére a projektet a WSL saját fájlrendszerében érdemes kibontani,
például `~/projektek/turanyom` alá. VS Code indítása innen: `code .`.

A parancsokat abból a mappából futtasd, amelyben a `compose.yaml` található:

```bash
mkdir -p evidence/local
set -o pipefail
docker compose up --build -d --wait --wait-timeout 120 2>&1 | tee evidence/local/start.txt
docker compose ps | tee evidence/local/containers.txt
```

Weboldal: **http://localhost:18086**. Válaszd a `samples/tura.gpx` fájlt,
majd kattints az „Útvonal feldolgozása” gombra. A minta mesterséges, nem
valós túra rögzítése. Eredménye 1,208 km, 6 pont, 50 m emelkedés és 50 m csökkenés.

Az alapellenőrzés valódi HTTP-kérésekkel járja be a feltöltés, feldolgozás,
letöltés és hibás fájl kezelésének útját:

```bash
docker compose exec -T web python scripts/smoke.py --base http://127.0.0.1:8080 \
  2>&1 | tee evidence/local/smoke.txt
echo "Kilépési kód: ${PIPESTATUS[0]}"
```

Elvárt utolsó sor: `PASS HTTP feltoltes, hatterfeldolgozas, letoltes es hibas fajl kezelese`.
Hiba esetén: `docker compose logs --no-color --tail=80 web worker db`.
Az első image-letöltés és build néhány percet is igénybe vehet.

## Három bemutatható felhasználói folyamat

| Folyamat | Lépések | Ellenőrzés |
|---|---|---|
| Sikeres útvonal | `tura.gpx` feltöltése, eredmény megtekintése, JSON letöltése | `done`, 6 pont, +50 m / −50 m |
| Hibás bemenet javítása | `hibas.gpx` feltöltése, hibaüzenet, javított fájl új feltöltése | az első `failed`, az új `done`; a hibás feltöltés is megmarad |
| Feldolgozó kiesése | worker leállítása, új feltöltés, worker elindítása | ugyanaz a feltöltés `queued` → `done`, nem kell újra feltölteni |

A harmadik folyamat helyi kipróbálása:

```bash
docker compose stop worker
```

Ezután töltsd fel a mintát a böngészőben: az oldal várakozó állapotban marad.
Jegyezd fel az oldal URL-jében szereplő azonosítót, majd:

```bash
docker compose start worker
```

Az oldal frissül, és ugyanahhoz az azonosítóhoz megjelenik az eredmény.
Ez a próba a leállított worker miatti várakozást mutatja. A számítás közbeni
folyamatkilövést külön integrációs teszt vizsgálja; ezek nem azonos kísérletek.

## Fő fájlok

| Fájl/mappa | Feladat |
|---|---|
| `turanyom/gpx.py` | GPX-beolvasás és számítás |
| `turanyom/web.py` | Flask webfelület és HTTP API |
| `turanyom/worker.py` | PostgreSQL-ből felvett feladatok feldolgozása |
| `turanyom/db.py` | Adattárolás és az első séma létrehozása |
| `compose.yaml`, `Dockerfile` | Három helyi szolgáltatás, közös web/worker image |
| `tests/`, `scripts/smoke.py` | Számítási, HTTP-, adatbázisos és végponttól végpontig tartó próbák |
| `.github/workflows/ci.yml` | Unit → PostgreSQL integration → Compose smoke ellenőrzés |
| `docs/` | Döntések, munkaterv, AI-audit és ellenőrzési korlátok |

## API

| Művelet | Cím | Eredmény |
|---|---|---|
| GPX feltöltése | `POST /api/tracks`, multipart `file` mező | HTTP 202 és feltöltésazonosító |
| Legutóbbi 50 feltöltés | `GET /api/tracks` | állapotok és eredmények |
| Egy feltöltés | `GET /api/tracks/{id}` | `queued`, `done` vagy `failed` |
| JSON letöltése | `GET /api/tracks/{id}/result` | HTTP 200; elkészülés előtt 409 |
| Folyamat él | `GET /healthz` | az adatbázistól független liveness |
| Adatbázis elérhető | `GET /readyz` | 200 vagy 503 |
| Metrikák | `GET /metrics` | HTTP-számlálók és időtartam |

Egy 202-es válasz a fájl tartós átvételét jelenti. A GPX szerkezeti és
számítási ellenőrzése ezután a workerben történik. A `/readyz` önmagában
nem bizonyítja, hogy a worker halad; ezt üzleti próbával is mérjük.

## Tesztek helyi Pythonból – opcionális

Az alkalmazás futtatásához erre nincs szükség. Fejlesztéshez Python 3.12-t használunk.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -m 'not integration' -v
```

Az integrációs tesztekhez külön PostgreSQL-adatbázis szükséges. A neve `_test`
végű legyen, az URL-jét a `TEST_DATABASE_URL` változóban kell megadni.
A tesztek a saját `tracks` táblájukat minden eset előtt kiürítik.
Az alkalmazás adatbázisát ne használd erre. A GitHub Actions külön
`turanyom_test` adatbázist hoz létre; ott ez automatikus.

Beállított tesztadatbázissal: `python -m pytest -m integration -v`.
Hiányzó `TEST_DATABASE_URL` esetén ezek a tesztek **SKIPPED**, nem sikeresen
ellenőrzött adatbázisos működést jelentenek.

## Adatok és leállítás

A feltöltött GPX, SHA-256, állapot és eredmény a `turanyom_database` Docker
volume-ban élő PostgreSQL-ben van. A web és worker nem írja a saját
konténerfájlrendszerét. A `docker compose down` megőrzi a volume-ot;
újraindítás: `docker compose up -d --wait`.

**A `docker compose down -v` a helyi adatokat is törli.** Ez csak a saját,
eldobható tesztkörnyezet végleges takarításához használható, adatmegőrzési
próbához nem. A backup/restore eljárás kidolgozása külön projektlépés.

A `local-dev-only` jelszó nyilvános, kizárólag helyi tesztérték, nem valódi
hozzáférés. A DB nincs hostportra kitéve; a web csak `127.0.0.1`-en érhető el.
Ez helyi, egyfelhasználós demonstráció: még nincs bejelentkezés vagy
felhasználónkénti adat-elválasztás. A `.env`, valódi GPX-ek és valódi titkok
nem részei a beadandó bizonyítékainak; a mintákat használd.

## Mérés és ismert korlátok

GPX 1.0/1.1 track és route támogatott, kötelező névtérrel. A track előnyt
élvez, ha mindkettő szerepel a fájlban. Több track összesített eredményt ad.
A távolság haversine-közelítés, nincs útra illesztés vagy szintből származó
távkorrekció. A szintadat nyers, simítás nélküli összeg. Hiányos magasságadatnál
a teljes emelkedés/csökkenés `null`, nem hamis nulla. Teljes XSD-validálás,
térkép, időalapú sebességszámítás és felhasználói fiókok még nincsenek.

A csomaghoz tartozó tényleges ellenőrzések és a még nem futott ellenőrzések:
[docs/VERIFICATION.md](docs/VERIFICATION.md).
