# Telepítési csomag – asszisztensi ellenőrzés

Hely: az asszisztens Linux/amd64 munkakörnyezete, 2026-12-03.
Ez a fájl statikus és unit ellenőrzések bizonyítéka, nem a felhasználó gépén futó telepítésé.

## unit

Kilépési kód: 0

```text
....................................................                     [100%]
52 passed, 7 deselected in 0.40s
```

## helm

Kilépési kód: 0

```text
==> Linting /workspace/scratch/d0292dad46a9/turanyom/deploy/chart
[INFO] Chart.yaml: icon is recommended

1 chart(s) linted, 0 chart(s) failed
==> Linting /workspace/scratch/d0292dad46a9/turanyom/deploy/chart
[INFO] Chart.yaml: icon is recommended

1 chart(s) linted, 0 chart(s) failed
PASS Helm render: staging - kornyezet, artifact, Service, probe, PVC, secretRef
PASS Helm render: production-like - kornyezet, artifact, Service, probe, PVC, secretRef
PASS negative control: release nelkul a render megbukik
```

## workflow

Kilépési kód: 0

```text
(nincs hibakimenet)
```

## tools

Kilépési kód: 0

```text
kind v0.33.0 go1.26.7 linux/amd64
{
  "clientVersion": {
    "major": "1",
    "minor": "34",
    "gitVersion": "v1.34.11",
    "gitCommit": "3a634765b787dd069f7f714fa77d767cb7d43795",
    "gitTreeState": "clean",
    "buildDate": "2026-08-20T15:18:33Z",
    "goVersion": "go1.26.5",
    "compiler": "gc",
    "platform": "linux/amd64"
  },
  "kustomizeVersion": "v5.7.1"
}
v4.3.0+gbec5b06
```

## Korlátok

Docker CLI és futó Kubernetes klaszter itt nem áll rendelkezésre. A bootstrap,
az image import, a valós deploy/compare és rollback nem lett élő klaszteren
lefuttatva. A hét PostgreSQL-integrációs teszt nincs a fenti 52 teszt között.
A Helm-próba szintetikus image-azonosítókat használ; a csomag nem tartalmaz
kitalált sikeres telepítési naplót. A saját runtime-bizonyítékot a dokumentált
parancsok az evidence/k8s/ és evidence/releases/ alá mentik.
