# Bizonyítékok

- `starter-validation/`: az AI-asszisztens fejlesztési környezetében ténylegesen
  elvégzett, korlátozott ellenőrzések; a kihagyott próbák is szerepelnek bennük.
- `local/`: ide mentsd a saját Docker/WSL-futtatások kimenetét; induláskor még üres/nem létezik.
- Később külön mappa készül a CI-, kiadási, telepítési és helyreállítási bizonyítékoknak.

Ne írj felül egy hibás kiinduló kimenetet a javítás utáni kimenettel: ezek
külön fájlok legyenek. A riport minden állítása visszakereshető fájlra vagy
elérhető workflow/artifact hivatkozásra mutasson.

Valódi hozzáférési adat, eredeti személyes GPX és adatbázismentés ne kerüljön
ebbe a mappába. A csomag mesterséges GPX-mintái elegendők a reprodukcióhoz.
