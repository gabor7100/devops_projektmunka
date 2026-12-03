# AI-használat és saját ellenőrzés

Az első kódváz és dokumentáció AI-segítséggel készült. A csomag nem állítja,
hogy a hallgató már elvégezte a benne leírt ellenőrzéseket.

**Javaslat:** a GPX különálló szakaszai közötti hézag ne növelje az össztávot.
**Indok:** a szakaszhatár megszakadt nyomvonalat is jelölhet; a hézag összekötése
nem bizonyítottan megtett út. **Elkészített ellenőrzés:** a
`test_multiple_segments_are_not_bridged` teszt két, az Egyenlítőn egyenként
1 fokos szakaszt vizsgál, nagy hézaggal. A várt össztáv kb. 222,390 km,
nem a hézaggal megnövelt érték.

Saját ellenőrzésként ezt a tesztet futtasd le, nézd át a bemenetét, majd
rögzítsd a parancsot, kimenetet és commitot az `evidence/local/` alatt.
A végleges jelentésbe csak a ténylegesen végrehajtott saját próbát írd be.
