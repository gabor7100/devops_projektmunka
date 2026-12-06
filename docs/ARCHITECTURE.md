# Architektúra és döntések

## Felépítés

```mermaid
flowchart LR
  U["Böngésző / API-kliens"] --> W["Flask web és API"]
  W --> D[("PostgreSQL")]
  R["Háttér-worker"] <--> D
  P["Prometheus"] --> W
  P --> R
  G["Grafana"] --> P
```

A webfolyamat fogadja a GPX-fájlt, a worker végzi a számítást. Mindkettő
ugyanazt az alkalmazásimage-et használja. A PostgreSQL tárolja a feltöltést,
a feldolgozási állapotot és az eredményt. A Prometheus a web és a worker
metrikáit gyűjti, a Grafana ezeket jeleníti meg.

## Fő döntések

**A feladatsor is PostgreSQL-ben van.** Külön Redis-szolgáltatás helyett a
feltöltés és a `queued` feladat ugyanabban az adatbázisban tárolható. Így a
fájl átvétele és a feladat létrehozása nem igényel két külön rendszer közötti
összehangolást. A worker zárolással vesz fel egy feladatot; a tranzakció
lezárása után az eredmény vagy teljesen mentődik, vagy a feladat újra
feldolgozható marad. Ez a megoldás a jelenlegi, kis méretű laborprojekthez
elegendő, nagy terhelésre nem méretezett.

**A GPX-szakaszok között nem számolunk távolságot.** A szakaszhatár
megszakított nyomvonalat is jelenthet, ezért az összekötő egyenes nem
feltétlenül megtett út. A távolság gömbi közelítés, a szintadat nyers GPS-
magasságkülönbségek összege. Hiányos magasságadatnál az összesített szint
`null`, nem nulla. Külső térképes vagy magassági szolgáltatást nem használunk.

**A web és a worker külön folyamat.** A web gyorsan vissza tudja jelezni a
feltöltést, a számítás pedig a háttérben futhat. Ha a worker leáll, a feladat
`queued` állapotban marad, és a worker visszatérése után feldolgozható.
Nincs külön frontend buildrendszer: a Flask szolgálja ki a HTML-t és az API-t.

## Telepítés és korlátok

Helm írja le a staging és production-like környezetet. Mindkettő ugyanazt a
kiadási image-et futtatja, külön adatbázissal. Az Argo CD a Gitben tárolt
kívánt állapotot szinkronizálja. A verziózott kiadási image előléptethető és
visszaállítható; a folyamatot a staging és production-like környezetben
ellenőriztük.

Helyi Compose-ban és Kubernetesben is tartós köteten van az adatbázis. A
staging adatbázis podjának újraindítása után a korábbi rekord megmaradt és új
feldolgozás is sikerült. Biztonsági mentésből történő visszaállítást nem
teszteltünk. A projekt nem biztosít bejelentkezést vagy felhasználónkénti
adatelválasztást, ezért a bemutató egyfelhasználós laboralkalmazás.

## Források

- [GPX 1.1 formátum](https://www.topografix.com/GPX/1/1/)
- [PostgreSQL sorzárolás és `SKIP LOCKED`](https://www.postgresql.org/docs/16/sql-select.html)
