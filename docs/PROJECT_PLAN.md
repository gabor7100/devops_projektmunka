# Projektmunkaterv

Cél: kicsi, magyarázható GPX-feldolgozó, a működését bizonyító DevOps-folyamattal.
Beadási határidő a kapott követelmény szerint: **2026. december 13. 23:59**.
Naponta legfeljebb egy óra felhasználói munkával tervezünk; a hibakeresés
időigénye változó, ezért a felhasználói funkciók körét most rögzítjük.
Az alábbiak munkacsomagok, nem teljesítési vagy pontszámgaranciák.

## Első munkacsomag – a mostani csomag

Kód: feltöltés, tartós feladat, háttérszámítás, eredmény, hibás bemenet,
helyreállításra tervezett worker. Docker Compose és kezdeti CI is elkészült.
Első saját feladat: indítás WSL-ből, a két mintafájl kipróbálása, smoke-próba,
repo létrehozása és az első CI-futás ellenőrzése. Részletek a README-ben.

## Következő munkacsomagok

| Sorrend | Kézzelfogható eredmény | Megőrzött bizonyíték |
|---|---|---|
| 1 | Helyi indítás, sikeres és hibás feltöltés, Git-repo | Compose-státusz, smoke-kimenet, commit |
| 2 | Tesztek és CI tényleges futtatása; szándékosan hibás teszt mint kontroll | sikeres és megbukó workflow-link |
| 3 | Verziózott image, SBOM, sérülékenységvizsgálat, kiadási döntés | image digest, SBOM, scan, indokolt döntés |
| 4 | Helyi kind + Helm staging/production-like, elkülönített adatok | renderelt manifest, workload- és Service-próba |
| 5 | Argo CD Gitben tárolt kívánt állapottal; azonos artifact promotion | feldolgozott Git-revíziók és futó imageID-k |
| 6 | Verzióváltás, Gitből végzett rollback, drift helyreállítása | előtte/utána állapot, HTTP-válasz |
| 7 | Ismételhető környezet- és konfigurációkezelés; eszközválasztás indoklása | második futás változás nélkül; dokumentált IaC-döntés |
| 8 | Prometheus + Grafana, dashboard, konkrét SLI/SLO, terhelési minta | dashboard-export, számszerű mérés, riasztás |
| 9 | Worker-kiesés, adatbázismentés és visszaállítás külön környezetbe | azonos GPX-hash és eredmény helyreállítás után |
| 10 | Friss klónból reprodukció, dokumentáció és saját AI-ellenőrzés | végleges commit, reprodukciós napló, evidence-hivatkozások |

## Követelmény és állapot

| Értékelt terület | Most | Még szükséges |
|---|---|---|
| Érdemi rendszer, architektúra | GPX-számítás, adatbázisos feladatsor, döntésleírás | saját indoklás és futtatási ellenőrzés |
| Reprodukálható helyi környezet | Dockerfile, Compose, rögzített Python-csomagok | saját gép és friss klón igazolása, image-ek rögzítése |
| Automatizált teszt, CI | számítási és HTTP-tesztek; DB-tesztek és workflow megírva | DB- és Compose-próbák tényleges futása, workflow-linkek |
| Artifact, SBOM, scan, titkok | csak helyi tesztadatok; Git-ignore | SBOM/scan, kiadási szabály, artifactazonosítás |
| Telepítés, környezet, rollback | helyi deklaratív Compose | két környezet és kipróbált verzióváltás/rollback |
| CD/GitOps | tervezett | automatikus reconcile és bizonyítéka |
| IaC és konfigurációkezelés | indulási konfiguráció Gitben | indokolt IaC/konfigurációs megoldás, idempotencia |
| Megfigyelhetőség | strukturált napló és alapmetrikák a kódban | adatgyűjtés, dashboard, SLI/SLO és mért adatok |
| Megbízhatóság | tartós feladat és külön recovery-teszt megírva | saját kiesési, újraindítási és backup/restore bizonyíték |
| AI munkafolyamat | javaslat és ellenőrzési ötlet dokumentálva | tényleges saját ellenőrzés rögzítése |

Nem vezetünk be térképszervert, közösségi profilt, valós e-mail-küldést vagy
külön frontend keretrendszert ebben a körben. A szükséges szolgáltatási
képességekre és azok bizonyítható működésére fordítjuk az időt.

A végső beadás előtt minden fenti területet át kell nézni. Egy működő
alkalmazás önmagában még nem teljesíti a teljes DevOps-követelményt.
