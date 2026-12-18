# Hockeyhype

Tabeller, resultat och spelarstatistik för ungdomshockey i hela Sverige – region Öst, Syd, Väst och Norr samt nationella serier (U13–U20, pojkar, flickor och U19 dam), hämtat från [stats.swehockey.se](https://stats.swehockey.se).

Sidan är `index.html`. Datan ligger i `data/` och laddas av sidan när den öppnas:

- `data/index.json`: vilka säsonger och distrikt som finns, och när de uppdaterades
- `data/<säsong>/<distrikt>.json`: alla grupper (serier) i ett distrikt, t.ex. `data/2026-27/stockholm.json`

Distrikten i säsong 2026-27 är Stockholm, Uppland, Södermanland och Region Öst (U18- och U20-serierna, som spelas på regionnivå) i region Öst, och Skåne, Småland, Västergötland, Göteborg, Östergötland, Bohuslän-Dal och Region Syd i region Syd, Dalarna, Gästrikland, Värmland, Örebro och Region Väst i region Väst, och Region Norr (där U13-U16 också spelas i regionens ligor) samt Norrbotten i region Norr. Sidan laddar bara den valda regionens filer (`region` per distrikt i `data/index.json`). Säsong 2025-26 innehåller bara Stockholm och uppdateras inte längre.

## Daglig uppdatering

GitHub Actions (`.github/workflows/daglig-uppdatering.yml`) kör två gånger om dagen:

- **Morgon:** 05:00 UTC, det vill säga 06:00 vintertid och 07:00 sommartid.
- **Kväll:** 22:00 svensk tid på vardagar och 20:00 på helger, året runt. Båda UTC-timmarna schemaläggs, och steget "Kontrollera tiden" släpper bara igenom den som motsvarar rätt svensk tid.
- **Matchbevakning:** var 10:e minut (minut 5, 15, 25 ...) kl 06-22 UTC. `dagligen.py --bevaka` läser bara serier med en match som startade för 75 minuter till 6 timmar sedan och ännu saknar resultat. Kommer resultatet hämtas tabell och spelarstatistik för serien. Datan sparas och sidan publiceras bara om något ändrats. Statistik som fylls i senare fångas av kvällskörningen.
- **Live (Cloudflare Worker):** `worker/` bevakar pågående matcher varannan minut och svarar på `hockeyhype.se/api/live`. När en match blir klar väcker den det här flödet (`repository_dispatch` av typen `matchklar`), som då läser om just de serierna med `dagligen.py --bevaka --las-om ...`. Se `worker/README.md`.

Varje körning:

1. `dagligen.py` hämtar serierna i `serier.json` från swehockey, men bara det som kan ha ändrats:
   - Avslutade serier (inga kommande matcher kvar) hämtas inte.
   - Övriga serier: spelschemat hämtas. Har det kommit nya eller ändrade resultat, nu eller under gårdagen, hämtas även tabell och spelarstatistik. Annars uppdateras bara schemat.
   - Trupplistan (födelseår) hämtas bara när det finns spelare som inte känns igen.
   - U14-serierna hämtar tabell och spelschema (ingen spelarstatistik).

   **Måndagsmorgonen och körningar som startas för hand hämtar allt** (`dagligen.py --full`). Det fångar rättelser, borttagna spelare och flyttade matcher som schemat inte avslöjar. Loggen visar för varje serie hur den hämtades (full, schema, avslutad, tabell) och hur många sidor som hämtades från swehockey.
2. Varje serie kontrolleras mot förra körningen. Ser en serie trasig ut (kraschar, tom tabell, färre spelade matcher eller lag, färre än 80 % av spelarna) behålls förra körningens data för just den serien, och det skrivs en varning i loggen. Resten uppdateras som vanligt.
3. Datan sparas i `data/` och sidan publiceras på GitHub Pages.
4. Går mer än en fjärdedel av serierna inte att uppdatera avbryts körningen utan att något sparas. Den gamla sidan ligger kvar och GitHub skickar ett mejl om att körningen misslyckades.

Du kan också starta en körning för hand under **Actions → Daglig uppdatering → Run workflow**.

De statiska serie- och lagsidorna finns för sökmotorer. De visar bara tabeller och matcher, inga spelarnamn.

Sidan speglar swehockey. Spelare eller uppgifter som tas bort där försvinner också här vid nästa körning.

## Filer

| Fil | Innehåll |
|---|---|
| `index.html` | Sidan |
| `data/` | Datan per säsong och distrikt (skrivs av `dagligen.py`) |
| `manifest.webmanifest`, `sw.js`, `ikoner/` | Gör sidan installerbar på hemskärmen (webbapp). `sw.js` hämtar alltid från nätet först och använder sparad kopia bara utan nät. Ikonerna ritas från `verktyg/appikon.svg`. |
| `serier.json` | Vilka serier som hämtas, per distrikt (skapas av `hitta_serier.py`) |
| `hitta_serier.py` | Letar upp alla ungdomsserier (U14–U16 pojkar och flickor) i distriktens menyer på swehockey |
| `swehockey.py` | Hämtar och tolkar sidor från stats.swehockey.se |
| `hockeydata.py` | Läser och skriver filerna i `data/` |
| `matchdata.py` | Hämtar och tolkar matchsidorna (händelser, statistik, laguppställning) till `data/<säsong>/matcher/<id>.json`. Test: `python verktyg/test_matchdata.py` |
| `dagligen.py` | Kör hela uppdateringen med kontroller och sammanfattning |
| `favicon.svg` | Ikonen i webbläsarfliken |
| `bygg_sidor.py` | Bygger statiska sidor per serie (`/serie/<id>/`) och lag (`/lag/<namn>/`), översikten `/serier/`, `sitemap.xml` och `robots.txt` vid varje publicering |
| `om.html` | Om sidan och integritet |
| `og.png` | Bilden som visas när en länk delas, ritad från `verktyg/delningsbild.html` |
| `fonts/` | Oswald och Karla (SIL Open Font License), lokala kopior så att inget hämtas från Google |

Inga extra Python-bibliotek behövs.

## Källsidor per serie

| Data | Sida |
|---|---|
| Tabell | `/ScheduleAndResults/Standings/{id}` (bara totaltabellen) |
| Matcher | `/ScheduleAndResults/Schedule/{id}` |
| Spelare och målvakter | `/Teams/Info/PlayersByTeam/{id}` |
| Födelseår | `/Teams/Info/TeamRoster/{id}` |
| Matchsida (per match) | `/Game/Events/{match-id}` och `/Game/LineUps/{match-id}` |

## Lägga till serier, distrikt eller en ny säsong

Vilka serier som hämtas styrs av `serier.json`. Den skapas av:

```
python hitta_serier.py
```

Skriptet går igenom distriktens menyer på swehockey, plockar ut ungdomsligorna (cuper, träningsmatcher och yngre åldrar hoppas över) och listar säsongens alla grupper, inklusive DM- och kvalgrupper. Varje morgonkörning (och körningar för hand) kör `python hitta_serier.py --lagg-till` före uppdateringen: nya serier läggs till i `serier.json` av sig själva, men inga tas bort - en serie som ska bort tas bort för hand. U18-serierna på regionnivå hittas via regionens U18-ligor (`REGIONLIGOR`: U18 Div 1 och U18 Regional), som byts ut när säsongen byts. Distrikten och U18-serierna på regionnivå står i början av `hitta_serier.py` (`DISTRIKT`, `REGIONSERIER`), liksom säsongen (`SASONG`).

Kör skriptet igen när nya grupper tillkommer under säsongen (t.ex. DM eller slutspel) och inför en ny säsong. En enskild serie kan också läggas till för hand i `serier.json`. Nästa körning av `dagligen.py` hämtar sedan datan.

`endast_tabell: true` (U14) betyder att bara tabell och spelschema hämtas, ingen spelarstatistik.

## Dataformat

- `spelare`: `[namn, lag, pos, födelseår, GP, G, A, TP, PIM, tröjnummer]` (tröjnumret kan saknas i äldre data och för spelare som bara finns i truppen)
- `malvakter`: `[namn, lag, födelseår, GPT, GKD, GPI, MIP, GA, SVS, SOG, SVS%, GAA, SO, W, L]`
- `tabell`: `[placering, lag, GP, W, T, L, målskillnad, poäng]`
- `matcher.spelade`: `[datum, hemma, borta, hemmamål, bortamål, arena, match-id]`, med den senaste först. Match-id:t är swehockeys (länken i spelschemat), `null` om matchen saknar matchsida
- `data/<säsong>/matcher/<match-id>.json`: en fil per spelad match med händelser, statistik och laguppställning, se `matchdata.py`. `dagligen.py` hämtar nya matcher (högst 400 per körning, nyaste först) och hämtar om matcher tills resultatet är fastställt
- `matcher.kommande`: `["datum tid", hemma, borta, arena]`, med den närmaste först
