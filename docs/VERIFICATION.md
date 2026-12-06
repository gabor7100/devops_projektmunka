# Ellenőrzési jegyzőkönyv

Az ellenőrzések a helyi WSL/Docker környezetben, a `turanyom-devops` kind
klaszteren és a GitHub Actions futásokban történtek. A részletes parancsok
kimenetei az `evidence/` alatt vannak.

## Eredmények

| Terület | Eredmény | Bizonyíték |
|---|---|---|
| Build és függőségek | Az image buildje sikeres, a csomagellenőrzés nem talált hibás függőséget. | `evidence/releases/` |
| Release-ellenőrzés | A javított image automatikus kapuja PASS_AUTOMATED eredményt adott, 53 SBOM-komponenssel és 0 blokkoló lelettel. | `evidence/releases/` |
| GitHub Actions | A beadási változtatásokhoz tartozó workflow-k zölden lefutottak. | GitHub Actions, `evidence/ci/` |
| Kubernetes | A staging és production-like környezet ugyanazt az image-et használta; mindkettőn lefutott a GPX smoke próba. Az adatbázisok külön környezetben maradtak. | `evidence/k8s/` |
| GitOps | Az Argo CD alkalmazások szinkronizált és egészséges állapotba kerültek. A staging replikaszámának kézi módosítását az automatikus szinkron visszaállította. | `evidence/gitops/drift-recovery.txt` |
| Megfigyelhetőség | Mind a négy web/worker célpont `up=1` állapotban volt. A mintaterhelés után az elérhetőségi lekérdezés mindkét környezetre 1-et, a worker p95 mérés 0,048 másodpercet adott. | `evidence/observability/` |
| Adatmegőrzés és helyreállás | A staging DB pod újraindult, egy korábbi feldolgozott GPX rekord visszakereshető maradt, majd új smoke próba is sikerült. | `evidence/recovery/` |

## Helyi tesztparancsok

Compose-környezet indítása és üzleti smoke próba:

```bash
docker compose up --build -d --wait --wait-timeout 120
docker compose exec -T web python scripts/smoke.py \
  --base http://127.0.0.1:8080
```

Unit tesztek:

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m pytest -m 'not integration' -v
```

A GitHub Actions futtatja a PostgreSQL-integrációs és Compose-alapú
ellenőrzéseket is. A `python3 scripts/k8s.py import` parancshoz a release
workflow által előállított és a `.local/release-input/0.1.0/` alá
kicsomagolt release-csomag szükséges. A csomag importálása után a
`python3 scripts/k8s.py deploy staging`, majd a
`python3 scripts/k8s.py deploy production-like` parancs telepíti a két
környezetet. A `.local/` tartalmát a repository nem tárolja.

## Korlátok

A staging DB pod újraindítása adatmegőrzési és pod-helyreállási próba volt,
nem adatbázis-backup visszaállítása. A Prometheus értékek rövid,
mintaterheléses laborfutásból származnak; nem hosszú távú SLO-mérések.
Éles felhőkörnyezetben vagy valós felhasználói terhelés mellett nem történt
ellenőrzés.
