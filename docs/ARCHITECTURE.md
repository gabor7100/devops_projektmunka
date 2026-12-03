# Architektúra és döntések

## Rendszer

```mermaid
flowchart TD
  U["Böngésző / API-kliens"] --> W["Flask web / API"]
  W --> D[("PostgreSQL: GPX, feladat, eredmény")]
  P["Python worker"] -->|"Feladat lefoglalása és feldolgozása"| D
  D -->|"Mentett eredmény"| W
```

Egy kódbázis és egy alkalmazásimage, két futási szereppel. A web kezeli a
bevitelt, a worker végzi a számítást. PostgreSQL tárolja az eredeti fájlt,
a feladatot és az eredményt. Ez több egyszerű CRUD-nál: aszinkron numerikus
feldolgozás, validáció, hibakimenet és újraindítás utáni folytatás tartozik hozzá.

## ADR-001 – PostgreSQL-alapú feladatsor

Az elfogadott feltöltés egyetlen tranzakcióban kerül a `tracks` táblába.
Így nincs külön fájltároló és üzenetsor közötti kettős írás. A legfeljebb
2 MiB-os tanulmányi fájlokhoz nem vezetünk be külön Redis-szolgáltatást.

A worker `FOR UPDATE SKIP LOCKED` segítségével foglal egy sort, számol,
majd ugyanabban a tranzakcióban menti az eredményt. Több worker nem dolgozik
egyszerre ugyanazon a zárolt soron. A folyamat megszakadásakor a kapcsolat
záródása visszagörgeti a tranzakciót; a `queued` feladat újra felvehető.

A számítás megismétlődhet, ezért nem állítunk „exactly once” feldolgozást.
A számításnak nincs külső mellékhatása, a befejezett eredmény atomikusan
látható. A sorzár és kapcsolat a számítás végéig él; ez rövid, korlátozott
feladatokhoz vállalt egyszerűsítés. Nagy fájlokhoz külön tároló és bérletidős
feladatsor kellene. Egy nem várt programhiba ismétlődő újrapróbálkozáshoz
vezethet; ez naplózott, de jelenleg nincs próbálkozási korlát/elkülönített hibasor.

A webes `queued` a még nem végleges feladatot jelenti, számítás közben is
ezt mutatja. Nincs bizonytalan, összeomláskor beragadó `processing` állapot.

## ADR-002 – Mérési jelentés

A GPX koordinátáiból számolt gömbi távolság kilométerben jelenik meg;
a magasság, emelkedés és csökkenés méterben. Egy track több szakaszát külön
kezeljük, a szakaszok közötti hézag nem hozzáadandó túratáv. Ha track és
route is szerepel, a tracket választjuk, ezt az eredmény jelzi.

A magasságkülönbségek összege nyers becslés. Az adatokat nem simítjuk, és
nem javítjuk külső térképes szolgáltatással. Hiányos magasságadat esetén
a teljes szintösszeg ismeretlen, ezt `null` és szöveges figyelmeztetés jelzi.
Külön mérjük az ismert magasságú pontok számát. Az eredményben nincs
NaN/Infinity. A fájlkorlát és pontkorlát határt szab a számításnak.

## ADR-003 – Egyszerű, helyben futó felület

A Flask ugyanabból a folyamatból szolgálja ki a HTML-t és az API-t; nem
szükséges külön frontend buildrendszer. A GPX fájlneve tisztított, a
megjelenített nevek HTML-escape-et kapnak. A defusedxml tiltja a DTD-ket
és entitásokat. Az image nem root felhasználóval fut, a Compose csak `/tmp`
írást enged az alkalmazáskonténerekben. Az adatokat a PostgreSQL írja.

A health/liveness az élő webfolyamatot, a readiness az elérhető adatbázist
jelzi. A teljes folyamat sikeréhez a worker is szükséges, ezért külön
végponttól végpontig tartó üzleti próba van. A metrikák útvonalsablont
használnak; egyedi GPX-, kérés- vagy feladatazonosító nem lesz metrikacímke.

## További kiadási döntések

A v1 séma induláskor idempotens DDL-lel készül, a párhuzamos indulást
adatbáziszár rendezi sorba. Sémaváltozáshoz később verziózott migráció kell.
A mostani tag-alapú alapimage-eket és GitHub Action-hivatkozásokat a
kiadásbiztonsági lépésben ellenőrizzük és rögzítjük digestre/commit SHA-ra.
Staging és production-like külön adatbázist/volume-ot kap majd, ugyanazzal
a már elkészült alkalmazásimage-digesttel.

## Elsődleges műszaki források

- GPX 1.1 séma és elemek: https://www.topografix.com/GPX/1/1/
- PostgreSQL 16 SELECT, SKIP LOCKED: https://www.postgresql.org/docs/16/sql-select.html
- Psycopg tranzakciók: https://www.psycopg.org/psycopg3/docs/basic/transactions.html
- Flask fájlfeltöltés és korlát: https://flask.palletsprojects.com/en/stable/patterns/fileuploads/
- defusedxml: https://pypi.org/project/defusedxml/
