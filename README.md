# TúraNyom

A TúraNyom GPX-fájlokat fogad, PostgreSQL-ben megőrzi őket, majd egy külön
worker kiszámítja az útvonal távolságát és szintadatait. Az eredmény a webes
felületen megtekinthető és JSON-ként letölthető.

## Helyi indítás

Szükséges a Git, a Docker Engine és a Docker Compose plugin. Windows alatt
WSL-ből, lehetőleg a WSL saját fájlrendszeréből futtasd.

```bash
docker compose up --build -d --wait --wait-timeout 120
docker compose ps
```

A felület címe: <http://localhost:18086>. A mesterséges `samples/tura.gpx`
minta eredménye 1,208 km, 6 pont, 50 m emelkedés és 50 m csökkenés.

A feltöltést, a háttérfeldolgozást, a JSON-letöltést és a hibás GPX kezelését
ellenőrző HTTP-próba:

```bash
docker compose exec -T web python scripts/smoke.py \
  --base http://127.0.0.1:8080
```

## Kipróbálható folyamatok

- **Sikeres feldolgozás:** töltsd fel a `tura.gpx` fájlt, nézd meg az
  eredményt, majd töltsd le JSON-ként.
- **Hibás fájl:** töltsd fel a `hibas.gpx` fájlt. A rendszer hibát jelez,
  és a feltöltés állapotát is megőrzi.
- **Worker leállása:** futtasd a `docker compose stop worker` parancsot,
  tölts fel egy fájlt, majd indítsd újra a workert a
  `docker compose start worker` paranccsal. A várakozó feladat ezután
  feldolgozódik.

## Tesztek és telepítés

A tesztek a `tests/` alatt találhatók. A GitHub Actions unit teszteket,
PostgreSQL-integrációt és Compose-alapú smoke próbát futtat. A fejlesztői
tesztek helyi futtatása:

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m pytest -m 'not integration' -v
```

A `deploy/chart` Helm chart írja le a staging és a production-like
környezetet. Mindkettő ugyanazt a kiadási image-et használja, külön
adatbázissal. Az Argo CD Gitből szinkronizálja a kívánt állapotot. A
Prometheus gyűjti az alkalmazás és a worker metrikáit, a Grafana pedig
környezetenként jeleníti meg őket.

A kiadás, Kubernetes-telepítés és ellenőrzés lépéseit a
[`docs/VERIFICATION.md`](docs/VERIFICATION.md) írja le. Az architektúra és
a döntések a [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) fájlban, az
AI-használat dokumentációja a [`docs/AI_AUDIT.md`](docs/AI_AUDIT.md)
fájlban található. A futások kimeneteit az `evidence/` mappa őrzi.

## Adatok és korlátok

A GPX-fájlok, a feldolgozási állapotok és az eredmények PostgreSQL-ben
maradnak meg. A staging adatbázis podjának újraindítása után a korábbi
rekord megmaradt, és új feldolgozás is sikerült. Ez a próba az adatmegőrzést
és a pod helyreállását ellenőrzi; biztonsági mentésből történő
visszaállítást nem.

A távolság gömbi közelítés, a szintadat simítás nélküli GPS-adatokból
készül. Nincs útra illesztés, felhasználói fiók vagy felhasználónkénti
adatelkülönítés. A mintafájlok mesterségesek; valódi GPX-fájlokat és
hozzáférési titkokat ne tegyél a repositoryba. A `docker compose down -v`
parancs törli a helyi adatbázis-kötetet is.
