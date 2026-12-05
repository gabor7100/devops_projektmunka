# Beolvasott kiadasjeloltek

A `python3 scripts/k8s.py import KONYVTAR` ide menti az ellenorzott image
azonositoit Helm values JSON alakban. Az image-archivum a `.local/` alatt marad;
a forrascommit, workflow-link, SBOM, scan es hash az `evidence/releases/` ala kerul.
Ezek a JSON-ok nem tartalmaznak jelszot. A tenylegesen hasznalt valtozatot
a `deploy/environments/` fajlok rogzitik; ezeket is commitolni kell.
