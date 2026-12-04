# 2. mérföldkő – kiadási artifact, SBOM és biztonsági vizsgálat

## Első használat

1. A frissítőcsomag fájljait másold a meglévő projekt gyökerébe, a könyvtárakat
   egyesítve. Három meglévő fájl frissül: `.github/workflows/ci.yml`, `Dockerfile`
   és `.dockerignore`. Az előző healthcheck-idézőjelezési javítás megmarad.
   A saját `evidence/local/` és `evidence/ci/` tartalmához nem kell hozzányúlni.
2. Nézd át a `git diff` és `git status --short` kimenetét, majd commit/push.
3. Az új commit rendes **Tests** futásának sikerét ellenőrizd az Actions fülön.
4. Válaszd az **Actions → Release candidate → Run workflow** lehetőséget.
   Az ág `main`, a verzió első alkalommal `0.1.0`. Indítsd el a workflow-t.
5. A futás végén a **Summary** oldalon és az **Artifacts** résznél találod az
   eredményeket. A `verify` job a már ismert CI-t hívja ugyanarra a forrásállapotra;
   a `package` job ezután a kiadási image-et készíti és ellenőrzi.

A futás időigénye a letöltésektől és a GitHub runner várakozásától is függ.
Új GitHub token, Docker Hub-fiók vagy fizetős felhőszolgáltatás nem szükséges.
Ez a workflow nem telepít és nem hoz létre nyilvános GitHub Release-t.

## Mit csinál a folyamat?

1. Lefuttatja a forráshoz tartozó unit, PostgreSQL integration és Compose próbákat.
2. A kiválasztott alap-, adatbázis- és scanner-image tagjét digestre oldja fel,
   majd a futáson belül ezeket a rögzített digesteket használja.
3. Titokmintákat keres a jelenlegi forrásfájlokban. Találat esetén leáll.
4. Elkészíti a `turanyom:v0.1.0-<teljes-commit-SHA>` alakú image-et.
5. Külön `turanyom-release` Compose-projektben elindítja ezt az image-et,
   összehasonlítja a web és a worker image ID-ját, majd futtatja a smoke-próbát.
   A `--no-build --pull never` kizárja, hogy a próba egy másik alkalmazásimage-et építsen/húzzon le.
6. A kipróbált image-et `docker save` archívumba menti. Trivy ezt az archívumot vizsgálja.
7. Elmenti az összes súlyossági szintet tartalmazó JSON-jelentést, és ugyanebből
   CycloneDX SBOM-ot és olvasható táblázatos jelentést készít.
8. Rögzíti az azonosítókat, a scanner/adatbázis verzióadatait és a hash-eket,
   majd alkalmazza a Gitben tárolt `policy/release.json` szabályt.

A web és worker ugyanazt az alkalmazásimage-et használja. Az eredményül kapott
archívumot később új build nélkül lehet betölteni és másik környezetbe továbbvinni.
Az image SHA-val kiegészített tagje emberileg olvasható jelölés; a tényleges
azonosság ellenőrzésére a nyers image-konfiguráció SHA-256 digestje és az
archívumhash szolgál. A `metadata.json` `image_id` mezője a konfiguráció digestje;
a Docker által kiírt `.Id` külön, `docker_image_id` néven szerepel. A containerd
image store mellett utóbbi manifest/index digest is lehet, ezért a kettő
közvetlen összehasonlítása hibás lehet.

## Kiadási szabály

Az első szabály szándékosan egyszerű: **bármely HIGH vagy CRITICAL sérülékenység
blokkolja az image artifact feltöltését**, attól függetlenül, hogy van-e már javított
csomagverzió. Az alacsonyabb szintek is megmaradnak a teljes jelentésben.
A forrásban talált titokminta szintén blokkol. Nincs automatikus kivétellista.

Az ellenőrző ezenfelül a kipróbált image mentett archívumából önállóan
kiszámítja a konfiguráció digestjét, és megköveteli ennek egyezését a scan
`Metadata.ImageID` értékével. Ellenőrzi az archívum hash-ét, tagjét, platformját
és OCI forráscommit-/verziócímkéjét. Továbbra is megköveteli
az OS-csomaglistát és az alkalmazás négy alapcsomagjának jelenlétét a Python-scanben
és az SBOM-ban. Üres vagy hibás jelentés nem számít sikernek.

- `PASS_AUTOMATED`: az automatikus feltételek teljesültek; a teljes jelentés
  szakmai értékelése még szükséges. Ez nem sérülékenység-mentességi garancia.
- `BLOCKED`: megőrzött lelet alapján megállt a folyamat. A javítási döntéshez
  nézd meg az advisory-t, a telepített/javított verziót és az érintett használatot.
- `Release evidence check failed`: a jelentések teljessége vagy azonossága
  nem igazolható. Ez mérési/pipeline-hiba, nem nulla sérülékenység.

Ha elsőre piros a **Release candidate**, először a hibázó lépést nézd meg.
Az **Enforce release policy** lépés `BLOCKED` eredménye tényleges leletre utalhat;
a Docker-pull, scanner- vagy hálózati hiba külön eset. A tesztworkflow és a
kiadási ellenőrzés eltérő feltételeket vizsgál.

## Letölthető bizonyítékok

| Artifact / fájl | Tartalom |
|---|---|
| `turanyom-reports-<SHA>-<run>-<attempt>` | jelentéscsomag, a sikertelen futás meglévő eredményeit is feltölti |
| `metadata.json` | forráscommit, verzió, image ID, platform, alapimage- és scanner-digest, archívum/report hash-ek, workflow-link |
| `image-identity.json` | az archívumból számított konfiguráció-digest és a külön rögzített Docker-azonosító |
| `docker-version.json`, `docker-storage.json` | a buildkörnyezet Docker-verziója és tárolóadatai |
| `vulnerabilities.json` | teljes sérülékenységi jelentés és csomaglista |
| `vulnerabilities.txt` | olvasható változat |
| `sbom.cdx.json` | CycloneDX komponensjegyzék |
| `scanner-version.json` | Trivy és a használt sérülékenységi adatbázis metaadatai |
| `secrets-summary.json` | titokminták darabszáma, fájl és szabály; a talált érték nélkül |
| `decision.json`, `decision.md` | automatikus döntés és blokkoló leletek |
| `smoke.txt`, `compose.log` | a kiadási image üzleti próbája és naplói |
| `image.sha256` | a tömörített image-archívum ellenőrzőösszege |
| `turanyom-image-<SHA>-<run>-<attempt>` | a `turanyom-image.tar.gz`, kizárólag sikeres automatikus ellenőrzés után |

A jelentésartifact 90, az image artifact 30 napos megőrzést kér. Ezek a
repository/szervezeti korlátokhoz igazítandók. A beadáshoz szükséges jelentéseket
töltsd le, és a kijelölt példányokat őrizd meg `evidence/release/` alatt is.
A nagy image-archívumot ne commitold Gitbe; a workflow-linket, azonosítókat és
hash-t dokumentáld. A nyers titokvizsgálati eredmény nem része a feltöltött csomagnak.

## Az archívum betöltése – a kiadási döntés után

A két artifactot csomagold ki; a `turanyom-image.tar.gz` és `image.sha256`
kerüljön egy közös könyvtárba. WSL-ben, ebből a könyvtárból:

```bash
sha256sum -c image.sha256
docker load -i turanyom-image.tar.gz
```

A projekt gyökeréből, a `metadata.json` `image_ref` értékét behelyettesítve:

```bash
python3 scripts/image_identity.py docker "IDE_AZ_IMAGE_REF"
```

A kimenet `image_id` mezője egyezzen a `metadata.json` `image_id` értékével.
Az ellenőrző ideiglenesen exportálja a helyi image-et, meghatározza a
konfiguráció digestjét, majd törli az ideiglenes exportot; nincs új build.
A `docker image inspect .Id` értékét ne hasonlítsd közvetlenül ehhez a mezőhöz.
A konfiguráció digestje nem azonos a tömörített archívum SHA-256-ával vagy egy
registry-manifest digestjével. Ebben a lépésben nincs registry-feltöltés és digitális aláírás.

## A saját kiadási döntés rövid mintája

Ezt csak tényleges futás és értékelés után töltsd ki, például
`evidence/release/decision-review.md` néven:

```markdown
# Kiadási döntés
- Forráscommit és workflow-link:
- Image ID és archívum SHA-256:
- Scanner és adatbázis időpontja:
- HIGH / CRITICAL darabszám:
- Egy kiválasztott lelet vagy alapkomponens, advisory és értelmezés:
- Döntés: elfogadva helyi staging próbára / elutasítva
- Indok és fennmaradó korlátok:
```

A scanner rögzített verziójú, de az adatbázisa frissül. Az alapimage tagje egy
későbbi futáskor más digestre oldódhat fel; ezért egy új build új jelölt, amelyet
újra ellenőrizni kell. Az elkészült archívum továbbadásakor nem építünk újra.
A jelenlegi tag→digest feloldás rögzíti, de nem hitelesíti aláírással a külső image-et.
A scan ismert sérülékenységeket és titokmintákat keres, teljes biztonságot nem bizonyít;
a titokvizsgálat a jelenlegi fájlokra, nem a teljes Git-előzményre terjed ki.
A PostgreSQL a tesztkörnyezet része; ebben a lépésben a saját alkalmazásimage kap teljes scan/SBOM-ot.

## Ellenőrzési állapot

Az image-azonossági javítással az asszisztens környezetében 68 adatbázis nélküli
teszt sikeres. A hét PostgreSQL-integrációs teszt itt nem futtatható.
Az actionlint és a hozzá kapcsolt ShellCheck a három workflow-n hiba nélkül
lefutott. A részletes helyi eredmény az `evidence/release-identity-fix/` alatt
található. A javított kiadási workflow valós Docker-/Trivy-futását az új
GitHub Actions futásnak kell igazolnia. A szintetikus archívumokkal és
jelentésekkel végzett teszt nem helyettesíti a saját image vizsgálatát.

## Források

- Trivy image-archívum vizsgálata: https://trivy.dev/docs/latest/guide/target/container_image/
- JSON-jelentésből további formátumok: https://trivy.dev/docs/latest/guide/configuration/reporting/
- SBOM: https://trivy.dev/docs/latest/supply-chain/sbom/
- Scanner verzió: https://github.com/aquasecurity/trivy/releases/tag/v0.77.0
- GitHub Actions artifactkezelés: https://docs.github.com/en/actions/tutorials/store-and-share-data
