# AI-használat és saját ellenőrzés

AI-t nemcsak kódváz és dokumentáció készítéséhez használtam, hanem a
technológiai döntések átgondolásához és a hibakereséshez is. Az AI javaslatokat
és alternatívákat adott, viszont a végső választásokat én hoztam meg a projekt
mérete, a kurzuskövetelmények és a saját futtatási eredmények alapján.

Például a feladatok tárolásához felmerült külön üzenetsor használata is. A
PostgreSQL mellett döntöttem, mert a GPX-fájl és a feladatállapot már eleve
ott van, így egy kis laborprojekthez nem kell még egy szolgáltatást
üzemeltetni. A worker zárolt adatbázissorokkal veszi fel a feladatokat és a
Compose-, integrációs és Kubernetes-próbák igazolták, hogy a folyamat működik.

Egy konkrét algoritmikus javaslat az volt, hogy a GPX különálló szakaszai
közötti hézag ne növelje az össztávot. Ezt elfogadtam, mert a szakaszhatár
megszakított útvonalat jelezhet. A `test_multiple_segments_are_not_bridged`
teszt két, az Egyenlítőn egyenként egy fokos szakaszt vizsgál nagy hézaggal:
az elvárt össztáv körülbelül 222,390 km, a hézag hozzáadása nélkül. A teszt
a GitHub Actions futásban is sikeres volt.

AI-javaslatokat nem vettem át automatikusan. Például a Grafana első
telepítésénél a dashboard fájlok provisioning útvonalát és a podok
újraindulását a Kubernetes állapotával, eseményeivel és a konténerben
elérhető fájlokkal ellenőriztem. A végleges beállítás után a deployment
stabil lett, a dashboard megjelent, és a Grafana-ellenőrzések is zöldek
lettek. A projektben felhasznált AI-javaslatokat a saját tesztek,
CI-futások és klaszterpróbák alapján fogadtam el vagy módosítottam.
