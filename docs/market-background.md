# How the German power market sets prices

Background for the price forecast. Figures checked in December 2026; sources at the end.

## The auction in one paragraph

For every quarter-hour of the next day, power sources are lined up from cheapest to dearest to run. The last one needed to meet demand sets a single price, and everyone who sold earns it. This is the **merit order**.

| Step, cheapest first | Running cost depends on |
|---|---|
| Wind, solar | Almost nothing |
| Lignite | CO2 price |
| Hard coal | Coal and CO2 price |
| Gas | Gas and CO2 price |
| Oil and other peak plants | Fuel price; rarely needed |

The order of coal and gas can swap when fuel or CO2 prices move.

## What moves the price

- **Wind and sun** push dearer plants out of the line-up.
- **Demand** peaks on working mornings and evenings, and drops at weekends and holidays.
- **Gas, coal and CO2 prices** set the height of the expensive steps.
- **Neighbouring countries:** one shared algorithm prices most of Europe together, limited by cross-border grid capacity.

**Residual load** (demand minus wind and solar) combines the first two. It shows roughly which step sets the price.

## Extremes

| Day-ahead price, Germany/Luxembourg | 2024 | 2025 |
|---|---|---|
| Hours below zero | 457 | 573 |
| Hours above 300 EUR/MWh | 41 | 40 |
| Average, EUR/MWh | | 89.32 (up 13.8%) |
| Highest hour, EUR/MWh | | 583.40 (20 January) |

Prices go negative because some plants are costly to stop, and some renewables earn support payments even when power is worthless. The lowest price the European auction allows was moved from -500 to -600 EUR/MWh from 28 May 2026.

## The markets, in time order

```mermaid
flowchart LR
    F[Futures<br/>years to days ahead] --> D[Day-ahead auction<br/>closes 12:00 on D-1]
    D --> I[Intraday<br/>from 15:00 on D-1]
    I --> B[Balancing<br/>real time]
    classDef ours fill:#EEEDFE,stroke:#534AB7,color:#26215C
    class D ours
```

This project forecasts the highlighted step. D-1 is the day before delivery.

## Who earns what

- **Generators:** the gap between the price and their running cost.
- **Batteries:** the spread between cheap and dear hours, not the average price.
- **Traders:** the value of forecasting better than the market.
- **Suppliers:** they buy ahead to protect customers from spikes.

## One price, but not one grid

Germany and Luxembourg share one price, even when wind power in the north cannot reach the south. Grid operators then pay plants to turn down in the north and up in the south (**redispatch**). That cost is not in the day-ahead price.

## What this means for the model

1. **Residual load is probably the most valuable input**, but SMARD's wind and solar forecasts can arrive as late as 18:00 on D-1, after our 11:00 cutoff. See #52 and #54.
2. **Errors grow at the steep end.** On a tight evening, a small demand error can become a large price error. Report the error for expensive hours separately.
3. **Tree models cannot predict prices beyond those they were trained on.** That is an argument for the backfill from 2019 (#15).
4. **The calendar is not enough.** Cold weather held prices up over Christmas 2025, when demand would normally be low.
5. **Quarter-hours matter.** The auction has used 15-minute steps since 1 October 2025; this project still uses hourly values.

## An idea to build: battery scheduling

Given tomorrow's prices, when should a battery charge and discharge, and what would it earn? It extends `best_hours` (proposed in [adk-patterns.md](adk-patterns.md)) and gives a score in euros: earnings using the forecast, compared with earnings if tomorrow's prices were known.

## Sources

- [Bundesnetzagentur: electricity market data 2025](https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20260105_Smard.html) (hours below zero and above 300)
- [Stromvermittlung](https://www.stromvermittlung.de/meldungen/strompreise-2025-mehr-solarstrom-hoeherer-grosshandelsstrompreis) and [ZfK](https://www.zfk.de/energie/strom/2025-strom-war-im-einkauf-teuer-dabei-gab-es-mehr-negative-preisstunden), both citing SMARD (average and highest price)
- [NEMO Committee: minimum price change, May 2026](https://www.nemo-committee.eu/assets/files/harmonised-minimum-clearing-price-for-sdac-to-be-set-to-600-eur-per-mwh-starting-from-the-28th-may-2026-%28trading-date%29.pdf)
- [Nord Pool: 15-minute auction](https://support.nordpoolgroup.com/support/solutions/articles/8000121859-about-sdac-15-minute-member-test) (gate closure and start date)
- [ENTSO-E: single day-ahead coupling](https://www.entsoe.eu/network_codes/cacm/implementation/sdac/)
- [BDEW: merit order](https://www.bdew.de/energie/strompreise-dossier/merit-order-strom/)
- [N-SIDE: EU market sequence](https://www.esig.energy/attachment/serve/esig-presentation-n-side-sdac-15min-mtu) (intraday times)
- [top agrar: December 2025 power market](https://www.topagrar.com/markt/news/minusgrade-statt-minuspreise-strommarkt-im-dezember-in-festem-preisumfeld-20022319.html) (Christmas prices)
- [SMARD user manual, April 2026](https://www.smard.de/resource/blob/220052/9d526adf4b948599da4a956dfae6dab9/smard-benutzerhandbuch-04-2026-data.pdf) (forecast publication times)

Merit order steps, market roles and redispatch are general background, not taken from a single source.
