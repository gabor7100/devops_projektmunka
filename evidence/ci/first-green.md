# Első sikeres CI-futás

- Tesztelt commit: IDE_A_COMMITAZONOSÍTÓ
- Korábbi sikertelen futás: IDE_A_GITHUB_ACTIONS_LINK
- Javítás utáni sikeres futás: IDE_A_GITHUB_ACTIONS_LINK

Eredmények:
- unit: sikeres
- integration: sikeres
- compose: sikeres

A korábbi hibát a PostgreSQL healthcheck parancsának egyszeres
idézőjelezése okozta. Kettős idézőjelre cserélve a szolgáltatás
elindult, és minden ellenőrzés sikeresen lefutott.