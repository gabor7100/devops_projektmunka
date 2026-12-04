# Image-azonossági javítás

## Megfigyelés és ok

A felhasználó által bemásolt Release candidate naplóban a Docker azonosítója
`sha256:7bcd9abff2cd5995654d747f80cb51c13d8223533765ebfce9a2d0f9a87d0680`,
a Trivy `Metadata.ImageID` értéke
`sha256:da6bf58f2709cd42ba464f2f1edb6ee970408a7c2c9d354d04578c658f97a32a`.
Az azonossági kapu ezek közvetlen összehasonlításánál leállt. Ez a kimenet
önmagában nem sérülékenységi lelet és nem sikeres kiadási döntés.

Az eredeti ellenőrző azt feltételezte, hogy a Docker `.Id` mindig az image
konfigurációjának digestje. A containerd image store esetén a Docker
manifest/index digestet is visszaadhat, míg a Trivy konfiguráció-digestet
használ. Az eltérő azonosítótípus ismert ok az ilyen összehasonlítási hibára.
A korábbi image-archívum itt nem állt rendelkezésre; a konkrét digestláncot
a javított pipeline új, archivált kimenete igazolhatja.

## Javítás

A `scripts/image_identity.py` a `docker save` archívum `manifest.json`
bejegyzéséből olvassa ki a konfigurációfájlt, és a nyers bájtjaira számol
SHA-256-ot. Ez független a scan által közölt azonosítótól. A kiadás
`image_id` mezője ezt jelenti; a Docker saját azonosítója külön mező marad.
A gate az archívum hash-ét, tagjét, platformját és forráscímkéit is ellenőrzi.
Eltérő scan, hibás archívum vagy többértelmű image-választás továbbra is leállítja.

A Kubernetes-import és telepítés ugyanezt a konfiguráció-digestet ellenőrzi
a helyi image exportjából, a futó Podok ellenőrzése pedig ehhez kapcsolja a
CRI image ID-t. A HIGH/CRITICAL és titokvizsgálati szabály nem változik.
A javítás nem módosítja a függőségeket, az alkalmazást vagy az adatbázist.

## Alkalmazás

1. A frissítő ZIP tartalmát másold a meglévő projekt gyökerébe, a könyvtárakat
   egyesítve és a mellékelt fájlokat felülírva.
2. Nézd át a `git diff --stat` és `git diff` eredményét, majd commit/push.
3. Az új commit Tests futása után indíts új **Release candidate** futást:
   **Actions → Release candidate → Run workflow → main**, verzió: `0.1.0`.
   A régi futás **Re-run jobs** gombja a régi commitot használná.
4. A gate naplójában a `Verified archive config ID` a scan `Metadata.ImageID`
   értékével kell egyezzen. Az új build új forráscommitot kap, ezért nem kell
   a korábbi, fent bemásolt konkrét hash-eket előállítania.
5. Sikeres kiadási kapu után ugyanazon futás két artifactját töltsd le.
   `BLOCKED` esetén a `decision.md`/`decision.json` tényleges leleteit kell
   értékelni, mielőtt továbblépünk a telepítésre.

## Ellenőrzés és korlát

A helyi, asszisztens által futtatott tesztek klasszikus és containerd
formájú szintetikus archívumokat, tömörített/nem tömörített bemenetet,
téves tagot, módosult konfigurációt, hiányzó réteget, több image-et és
eltérő scan-azonosítót is vizsgálnak. A részletes kimenet:
`evidence/release-identity-fix/`. A helyi ellenőrzés nem Docker-/Trivy-/
Kubernetes-integrációs futás; ezeket a GitHub és a saját gép próbái igazolják.

Az ellenőrző a projekt egyplatformos, egy image-et tartalmazó docker-save
artifactjára készült. A hash-egyezés tartalmi azonosságot ellenőriz, és
nem helyettesít digitális aláírást vagy megbízható CI-forrást.
A helyi exporthoz átmenetileg az image méretének megfelelő szabad lemezterület kell.

## Források

- Docker/containerd eltérő azonosítói: https://github.com/moby/moby/discussions/53307
- kind/CRI azonossági probléma: https://github.com/kubernetes-sigs/kind/issues/4236
- Trivy 0.77.0 `ID` függvénye a `ConfigName` értékét használja:
  https://github.com/aquasecurity/trivy/blob/v0.77.0/pkg/fanal/image/image.go
- Az image konfigurációjának azonosítója:
  https://github.com/opencontainers/image-spec/blob/main/config.md#imageid
