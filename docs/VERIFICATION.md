# Az induló csomag ellenőrzése

Ezek az AI-asszisztens fejlesztési környezetében elvégzett ellenőrzések.
Nem helyettesítik a hallgató saját WSL/Docker-próbáját és a későbbi
GitHub Actions futási hivatkozásokat.

| Ellenőrzés | Tényleges eredmény | Bizonyíték / korlát |
|---|---|---|
| `python -m pytest -v` | **27 passed, 7 skipped**, exit 0 | `evidence/starter-validation/pytest.txt` |
| `python -m pip check` | No broken requirements found, exit 0 | `evidence/starter-validation/pip-check.txt` |
| GPX mintafájl számítása | 1,208 km, 6 pont, +50 m / −50 m | a minta szintadatait unit teszt ellenőrzi |
| Compose és workflow YAML | sikeres szintaktikai beolvasás | nem Docker-/Actions-futtatás |
| PostgreSQL-integráció | **nem futott** | nincs beállított tesztadatbázis; a környezet tiltja a szerver socketjének létrehozását |
| Docker build és Compose | **nem futott** | ebben a környezetben nincs Docker |
| Élő HTTP smoke és worker-kiesés | **nem futott** | a felhasználó Docker-környezetében és CI-ben ellenőrizendő |
| GitHub Actions | **nem futott** | még nincs létrehozva/pusholva a projekt repója |

A futtatási idő és környezet: `evidence/starter-validation/environment.json`.
Az ellenőrzéshez használt extra fejlesztői csomagok nem részei az alkalmazásimage-nek.

## Mit fed le a 27 sikeres teszt?

- Ismert gömbi távolság, szakaszhatárok, emelkedés és csökkenés.
- Hiányzó magasságadat, GPX 1.0/1.1 route, track/route kettős számlálás elkerülése.
- Hibás/hiányzó koordináta, túl nagy bemenet, pontkorlát, nem véges számok.
- DTD és XML-entitás tiltása.
- HTTP feltöltési korlát, aszinkron 202-es válasz, tisztított fájlnév,
  HTML-escape és az adatbázistól független liveness.

A webes unit tesztek az adatbázishívást szükség szerint helyettesítik;
ezért ezek nem bizonyítják a PostgreSQL tranzakciók és a worker együttműködését.

## Következő saját ellenőrzés

A README alapján indítsd a Compose-környezetet, futtasd a `scripts/smoke.py`
ellenőrzést a webkonténerben, és próbáld ki a leállított workerrel történő
feltöltést. Az eredményeket az `evidence/local/` alatt őrizd meg. A végleges
jelentésbe az ellenőrzött saját futás parancsa, kilépési kódja és commitja kerüljön.
