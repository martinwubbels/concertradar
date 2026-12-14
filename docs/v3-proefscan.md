# Proefscan van 14 december 2026

De nulmeting gebruikt de code van 35ba592 en dezelfde 239 catalogusrecords als de nieuwe scan. Beide metingen gebruiken openbare pagina’s van 14 december. De oude parser is op de opgehaalde pagina’s uitgevoerd. De nieuwe versie is ook rechtstreeks tegen de websites gedraaid. De vergelijkingsperiode loopt tot en met 15 december 2027.

Een evenement telt per bron één keer per combinatie van titel en datum, met een bruikbare podiumnaam. De scan telt ook bijvoorbeeld theater en sport. De telling betreft gevonden kandidaten buiten de reeds bekende directe links. Bij meerdere shows op één dag met dezelfde titel telt er één. Het is geen handmatige bevestiging van elke uitvoering. Bij VERA, Nijend24 en Klein Paradiso kan het jaartal afgeleid zijn. Bij DNK en Zuidhaege kan het podium uit de bron komen. Beide blijven onbevestigd.

| Bron | Voor | Na | Verschil | Pagina’s na | Zonder bruikbaar resultaat |
|---|---:|---:|---:|---:|---:|
| SPOT Groningen | 394 | 394 | +0 | 422 | 16 |
| VERA Groningen | 0 | 20 | +20 | 20 | 0 |
| Simplon Groningen | 55 | 55 | +0 | 55 | 0 |
| Hedon Zwolle | 66 | 66 | +0 | 78 | 12 |
| Metropool | 84 | 84 | +0 | 84 | 0 |
| De Amer | 52 | 52 | +0 | 59 | 0 |
| d'Rentmeester | 13 | 13 | +0 | 13 | 0 |
| De Vegafabriek | 0 | 5 | +5 | 1 | 0 |
| Podium34 | 5 | 5 | +0 | 6 | 1 |
| Klein Paradiso | 0 | 2 | +2 | 1 | 0 |
| Nijend24 | 0 | 8 | +8 | 9 | 1 |
| Podium Zuidhaege | 0 | 12 | +12 | 14 | 2 |
| De Tamboer | 13 | 13 | +0 | 10 | 0 |
| ATLAS Theater | 0 | 7 | +7 | 7 | 0 |
| DNK Assen | 0 | 37 | +37 | 33 | 0 |
| Alte Weberei Nordhorn | 0 | 27 | +27 | 28 | 1 |
| EmslandArena Lingen | 0 | 16 | +16 | 16 | 0 |
| Theater Meppen | 27 | 27 | +0 | 29 | 2 |
| Het Podium Hoogeveen | 5 | 5 | +0 | 4 | 0 |
| Poppunt Drenthe | 0 | 0 | +0 | 0 | 0 |
| **Totaal** | **714** | **848** | **+134** | **889** | **35** |

## Hercontrole

- De eerste liveproef verwerkte 896 pagina’s. Daarna zijn zeven bestellinks van De Tamboer uitgesloten. De Tamboer en Podium Zuidhaege zijn opnieuw opgevraagd. De overige resultaten komen uit dezelfde liveproef. Twee tijdelijke HTTP 503-fouten verdwenen. De doorverwijzing van Drukwerk naar Het Podium blijft een kandidaat.
- Geen HTTP-fouten in de uiteindelijke extractiestap. Een pagina kan nog steeds onbruikbaar zijn door een ontbrekend veld, een onduidelijke datum of een datum buiten de periode. Per bron staan de ontbrekende maanden in [het dekkingsrapport](../data/coverage.json).
- Poppunt Drenthe toont partnerinformatie en een ingesloten Jamr-agenda. Die agenda gaf HTTP 404. De partnerlinks gelden niet als evenementen. De bron houdt een waarschuwing.
- De Vegafabriek en Klein Paradiso delen meerdere optredens op één pagina. Het aantal links is daarom lager dan het aantal gevonden evenementen.
- [Controle van de 61 toevoegingen](v3-muziekcontrole.csv) bevat de officiële URL per ID. De artiest, datum, locatie en het muziekkarakter zijn gecontroleerd. De 22 Hedon-concerten, 36 Metropool-concerten, twee dagen van het Booster Showcasefestival en één TivoliVredenburg-concert bleven behouden. De controle zegt niets over actuele ticketbeschikbaarheid.
- Er zijn geen extra vermeldingen automatisch toegelaten. De proefscan draaide in een aparte kopie. Alleen de gemarkeerde cover- en tributekandidaten zijn vanuit de proef aan de bestaande ontdekkingen toegevoegd. De reguliere workflow bouwt het volledige overzicht bij de volgende scan.
