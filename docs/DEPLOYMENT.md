# 3. mérföldkő – helyi Kubernetes, két környezet és visszaállítás

Egy külön `turanyom-devops` kind klaszteren telepítjük a már megvizsgált
alkalmazásimage-et. A staging és production-like ugyanazt az artifactot használja,
külön PostgreSQL-adatbázissal, PVC-vel és helyben generált jelszóval.
Ez helyi tanulmányi környezet, nem internetre publikált szolgáltatás.

| Környezet | Namespace | Web / worker példány | Böngésző |
|---|---|---|---|
| staging | `turanyom-staging` | 1 / 1 | http://127.0.0.1:18087 |
| production-like | `turanyom-production-like` | 2 / 1 | http://127.0.0.1:18088 |

A korábbi Compose környezet külön marad a 18086-os porton. A két új adatbázis
kezdetben üres; a Compose-ban feltöltött GPX-ek nem kerülnek át automatikusan.
A kettőzés egy gépen nem jelent géphiba elleni magas rendelkezésre állást.

## 1. Fájlok és előfeltételek

A frissítőcsomag tartalmát egyesítsd a meglévő repository könyvtáraival.
Ez a csomag új fájlokat ad hozzá, a működő alkalmazáskódot és CI-t nem cseréli le.
A parancsokat **WSL/Ubuntu terminálban, a projekt gyökeréből** futtasd.
Python 3.10+ és működő Docker Desktop WSL-integráció szükséges. A Dockernek
legyen néhány GB szabad memóriája és lemezterülete a kind node-hoz és két DB-hez.

Az eszközök a projekthez tartozó `.local/bin/` alá kerülnek; nincs `sudo`, és
nem szükséges globális kind, kubectl vagy Helm telepítés. A verziók a
`deploy/tools.json` fájlban rögzítettek. A telepítő a hivatalos HTTPS-forrásból
letöltött ellenőrzőösszeggel vizsgálja a binárist, majd megőrzi a hash-t.
A korábbi tool változat helyes hash esetén ismételt futáskor újrahasználható.

```bash
python3 scripts/install_tools.py
python3 scripts/k8s.py bootstrap
```

Elvárt végső sor: `READY turanyom-devops`. A bootstrap a projekt saját
`.local/k8s/kubeconfig` fájlját használja. Az azonos nevű, más munkapéldányhoz
tartozó klasztert nem veszi át. A második bootstrap a saját klasztert használja újra.

## 2. A sikeres kiadás letöltése és importja

A GitHub **Release candidate** sikeres futásából töltsd le mindkét artifactot:
`turanyom-reports-...` és `turanyom-image-...`. A két ZIP tartalmát egyazon
könyvtárba bontsd ki: `.local/release-input/0.1.0/`.

Ebben a könyvtárban közvetlenül legyen a `metadata.json`, `vulnerabilities.json`,
`sbom.cdx.json`, `secrets-summary.json`, a többi reportfájl és a
`turanyom-image.tar.gz`. A `.tar.gz` fájlt hagyd tömörítve.
Ha más verziószámot adtál meg, a könyvtárnév szabadon megválasztható;
a hiteles adatot a `metadata.json` tartalmazza.

A kiadási jelentést a `docs/RELEASE.md` alapján értékeld. Az automatikus PASS
nem helyettesíti a saját kiadási döntést. Ezt helyi staging próbának tekintjük;
valós éles kiadási engedélyezést a program nem végez.

```bash
python3 scripts/k8s.py import .local/release-input/0.1.0
```

Az import újraellenőrzi az archívum és a jelentések hash-ét, a jelenlegi
kiadási szabályt, a platformot és a betöltött image konfiguráció-digestjét. Módosult archívum
esetén még a `docker load` előtt leáll. Nincs új build és registry-be történő push.
Azonos image-tag más tartalommal nem írható felül ezzel a folyamattal.

A helyi image tartalmát ideiglenes `docker save` exporttal ellenőrzi.
Így a klasszikus és a containerd Docker-tároló eltérő `.Id` jelentése sem
okoz téves összehasonlítást. Az export ellenőrzés után törlődik; nincs új build.

Az `IMPORTED ...` sor a release-kulcsot írja ki:
`VERZIO-FORRAS_SHA_12-IMAGE_ID_12`. Ezt őrizd meg a későbbi visszaállításhoz.
A jelentések az `evidence/releases/`, a kiválasztható release-adatok a
`deploy/releases/` alá kerülnek. A nagy image-archívum `.local/` alatt marad.

## 3. Staging telepítés és próba

```bash
python3 scripts/k8s.py deploy staging
```

Release-kulcs nélkül a legutoljára importált jelöltet választja. Betölti az
image-et a kind node-ba, létrehozza a namespace-t és szükség esetén a DB Secretet,
majd Helm segítségével telepít. A kiválasztott image-adatok bekerülnek a Gitbe
szánt `deploy/environments/staging.json` fájlba.

A parancs megvárja a telepítést, és automatikusan ellenőrzi:

- az elvárt replika-, image-, forráscommit- és Service-port mezőket;
- a Podok Ready állapotát és a futó imageID kapcsolatát az artifact image ID-jával;
- a Service-en keresztüli sikeres és hibás GPX-feldolgozást, valamint a letöltést;
- a PVC Bound állapotát; elsőre megőriz egy próbarekordot, később ellenőrzi
  annak azonosítóját, GPX-hash-ét, eredményét és a tároló azonosságát.

Elvárt összesítés: `PASS staging : image azonossag, Service, GPX, tartos adat`.
A böngészős felület: http://127.0.0.1:18087.

## 4. Ugyanazon artifact továbbvitele

```bash
python3 scripts/k8s.py deploy production-like
python3 scripts/k8s.py compare
```

A production-like telepítés előtt a program friss staging próbát végez, és
megköveteli a kiválasztott release és az image ID egyezését. A `compare`
ellenőrzi az azonos alkalmazásimage-et, az eltérő PVC/PV-ket, és azt, hogy az
egyik környezet GPX-azonosítója a másik API-jában 404-et ad.
Elvárt végső összesítés: `PASS promotion: azonos image, kulon adatbazisok; masik kornyezet GPX-e 404`.

A két namespace adatainak elkülönítése nem hálózati biztonsági határ:
jelenleg nincs külön NetworkPolicy. A hoston a webportok loopbackre kötöttek,
az alkalmazás továbbra is bejelentkezés nélküli helyi bemutatórendszer.

## 5. Verzióváltás és rollback – a két környezet sikeres próbája után

1. Commitold/pushold a telepítési konfigurációt. A **Tests** és
   **Deployment configuration** workflow legyen sikeres.
2. Indíts egy új **Release candidate** futást `0.1.1` verzióval. Ez új,
   külön megvizsgált artifact; az alkalmazás üzleti funkcióit itt nem kell módosítani.
3. Az új artifactpárt bontsd `.local/release-input/0.1.1/` alá, majd:

```bash
python3 scripts/k8s.py import .local/release-input/0.1.1
python3 scripts/k8s.py deploy staging
python3 scripts/k8s.py deploy production-like
python3 scripts/k8s.py compare
```

A `/healthz` már `0.1.1` verziót mutat; a korábbi GPX próbarekordnak meg kell
maradnia. A `verification.json` ekkor `persistent_record_check: preserved`
eredményt tartalmaz. Az első mérés `initialized` értéke csak a kontrollrekord
létrehozását jelenti, még nem bizonyít verzióváltás utáni adatmegőrzést.

Rollbackhez az első import során kiírt **régi release-kulcsot** add meg mindkét
parancs végén, az alábbi helyőrző helyett:

```bash
python3 scripts/k8s.py deploy staging REGI_RELEASE_KULCS
python3 scripts/k8s.py deploy production-like REGI_RELEASE_KULCS
python3 scripts/k8s.py compare
```

Ez a korábbi alkalmazásimage-et írja vissza a deklaratív kívánt állapotba,
és új Helm-revízióval telepíti. Utána commitold a megváltozott environment JSON-okat
egy külön rollback committal. A régi image-et ne építsd újra.

A PostgreSQL image az adott környezet első kiválasztásakor rögzül; az
alkalmazásváltás nem frissíti/downgradeli automatikusan. A DB-séma most változatlan.
Egy későbbi, nem kompatibilis sémamigrációt az alkalmazásrollback nem von vissza:
ahhoz külön migrációs és mentési terv szükséges. A teljes kind klaszter elvesztése
ellen a PVC nem mentés; a backup/restore próba későbbi munkacsomag.

## Hiba esetén

```bash
python3 scripts/k8s.py status
```

A `deploy` nem végez automatikus visszaállítást. Hiba esetén részlegesen alkalmazott
állapot maradhat; őrizd meg a hibás futás bizonyítékait, nézd meg a Pod-eseményeket,
és szükség esetén válaszd vissza az előző, kipróbált release-kulcsot.
Ha a DB Secret hiányzik, de a PVC megvan, a program megáll: nem generál hozzá
új, az adatbázissal már nem egyező jelszót.

## Bizonyítékok és Git

Minden k8s parancs külön, UTC-időbélyeges könyvtárat kap az `evidence/k8s/` alatt.
A `run.json` tartalmazza a parancsot, forráscommitot és tényleges kilépési kódot.
A `commands.txt` a parancskimeneteket rögzíti; a Secret létrehozásának stdinje
nem kerül bele. A bizonyítékok között szerepel a render, az effektív values,
Pod/imageID/PVC állapot, Service-próba és a megőrzött rekord. A kezdeti
forrás-hash-ek és diff a még nem commitolt telepítőkód beazonosítását segítik;
a deploy által kiválasztott values külön is megmarad.

A `.local/` eszközöket, kubeconfigot és image-archívumot tartalmaz, ez Git-ignore
alatt marad. A DB-jelszavak Kubernetes Secretben vannak, nem a chartban vagy
Helm values-ban. A Kubernetes Secret önmagában nem titkosított páncélszekrény;
a klaszter adminisztrátora olvashatja. Titokértéket/kubeconfigot ne tegyél
bizonyítékba és ne küldj az AI-nak.

Az első sikeres compare után:

```bash
git status --short
git add deploy scripts/k8s.py scripts/install_tools.py scripts/check_chart.py tests/test_deployment.py requirements-deploy.txt .github/workflows/deployment.yml docs/DEPLOYMENT.md evidence/k8s evidence/releases evidence/deployment-setup
git commit -m "Add verified Helm deployments and environment promotion"
git push
```

Az új **Deployment configuration** workflow valódi Helm lint/render ellenőrzést
végez szintetikus image-azonosítókkal. Ez nem klasztertelepítési bizonyíték;
azt az előbbi saját `deploy`/`compare` futások szolgáltatják.

## Döntések és korlátok

A kind konfiguráció és a Helm chart írja le a helyi infrastruktúrát és
alkalmazáskonfigurációt. Ehhez a kis, helyi rendszerhez nem adunk külön felhő-IaC
providert vagy gépenként futó Ansible-réteget. A `bootstrap` a saját klasztert
újrahasználja, a Helm ugyanazokat az erőforrásokat kezeli. Az ismételt Helm upgrade
új release-revíziót létrehozhat akkor is, ha a workload kívánt állapota azonos;
nem állítunk minden rétegre szó szerinti `changed=0` eredményt.

A Gitbe kerülő kívánt állapotot most kézi parancs alkalmazza. **Ez még nem
automatikus GitOps/CD**, és egy kézi Deployment-módosítást egyelőre nem korrigál
magától Argo CD. Ezt külön, következő munkacsomagban valósítjuk meg.

AI-javaslat: a kipróbált image továbbvitele új build nélkül. Ellenőrzési alap:
archívumhash, node image ID, futó Pod imageID, Service-próba és elkülönített adatok.
A saját auditba a tényleges parancsok, a megfigyelt PASS/FAIL és az evidence-útvonal
kerüljön. A mostani csomag önmagában még nem bizonyít a felhasználó gépén futó telepítést.

## Takarítás – csak a bizonyítékok megőrzése és a következő próbák után

```bash
python3 scripts/k8s.py cleanup --confirm turanyom-devops
```

Ez törli a saját kind klasztert és **annak adatbázisadatait is**, valamint a helyi
kubeconfig/tulajdonosi/próbarekord-állapotot. Az evidence, release JSON-ok,
letöltött archívumok és az eredeti Compose környezet megmaradnak.
A GitOps és helyreállítási munkacsomag előtt még ne futtasd.

## Elsődleges műszaki források

- kind és a használt node digest: https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0
- Helm: https://github.com/helm/helm/releases/tag/v4.3.0
- Deklaratív frissítés: https://helm.sh/docs/helm/helm_upgrade/
- kubectl telepítés és checksum: https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/
- Tartós kötetek: https://kubernetes.io/docs/concepts/storage/persistent-volumes/
- Secret korlátai: https://kubernetes.io/docs/concepts/configuration/secret/
