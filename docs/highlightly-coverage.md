# Verifica di Highlightly (passo 0)

Generato il 2026-12-02 14:22 UTC da `scripts/highlightly_check.py`. Richieste reali usate: 0.
Solo valori aggregati, nessun nome di giocatore. Endpoint e campi da `docs.json`.

Piano rilevato dalla risposta dell'API: All data available with current plan.

## Campionati italiani trovati e corrispondenza con le nostre competizioni

| Nostra competizione | Campionati Highlightly (ID) |
|---|---|
| Serie A | Serie A (115669) |
| Serie B | Serie B (116520) |
| Serie C | Serie C - Promotion - Play-offs (831360) |
| Primavera | Super Cup Primavera (696051) |

Tutti i campionati italiani restituiti da `/leagues?countryCode=IT`:

| ID | Nome | Stagioni |
|---|---|---|
| 117371 | Coppa Italia | 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026 |
| 997305 | Coppa Italia Women | 2024, 2025 |
| 115669 | Serie A | 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026 |
| 1020282 | Serie A Cup Women | 2025, 2026 |
| 119073 | Serie A Women | 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026 |
| 116520 | Serie B | 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026 |
| 831360 | Serie C - Promotion - Play-offs | 2022, 2023, 2024, 2025 |
| 466281 | Super Cup | 2020, 2021, 2022, 2023, 2024, 2025, 2026 |
| 696051 | Super Cup Primavera | 2020, 2021, 2022, 2023, 2024, 2025 |

## Accesso alle partite 2022-2024 (una pagina da 100)

| Campionato | Stagione | In elenco | Partite totali | Concluse (1a pagina) | Messaggio del piano |
|---|---|---|---|---|---|
| Serie A | 2022 | sì | 381 | 100 | All data available with current plan. |
| Serie A | 2023 | sì | 380 | 100 | All data available with current plan. |
| Serie A | 2024 | sì | 380 | 100 | All data available with current plan. |
| Serie B | 2022 | sì | 390 | 100 | All data available with current plan. |
| Serie B | 2023 | sì | 390 | 99 | All data available with current plan. |
| Serie B | 2024 | sì | 390 | 99 | All data available with current plan. |
| Serie C - Promotion - Play-offs | 2022 | sì | 39 | 38 | All data available with current plan. |
| Serie C - Promotion - Play-offs | 2023 | sì | 39 | 39 | All data available with current plan. |
| Serie C - Promotion - Play-offs | 2024 | sì | 39 | 38 | All data available with current plan. |
| Super Cup Primavera | 2022 | sì | 1 | 1 | All data available with current plan. |
| Super Cup Primavera | 2023 | sì | 1 | 1 | All data available with current plan. |
| Super Cup Primavera | 2024 | sì | 1 | 1 | All data available with current plan. |

## Statistiche per partita e giocatore, stagione 2024 (2 partite per campionato)

| Campionato | In distinta | Hanno giocato | Avanzate presenti | Con almeno una avanzata > 0 | Con xG | Partite con formazione |
|---|---|---|---|---|---|---|
| Serie A | 88 | 61 | 100% (61/61) | 90% (55/61) | 39% (24/61) | 2/2 |
| Serie B | 46 | 32 | 100% (32/32) | 94% (30/32) | 0% (0/32) | 1/2 |
| Serie C | 0 | 0 | — | — | — | 0/2 |
| Primavera | 0 | 0 | — | — | — | 0/1 |

## Giocatori di Serie C 2024-25 (da API-Football): ricerca per nome (campione di 8)

| Dato | Giocatori |
|---|---|
| Trovati per nome | 88% (7/8) |
| Profilo con dati (non vuoto) | 14% (1/7) |
| Data di nascita uguale a quella di API-Football | 14% (1/7) |
| Piede | 14% (1/7) |
| Altezza | 14% (1/7) |
| Scadenza contratto | 14% (1/7) |
| Statistiche Serie C 2024/25 | 14% (1/7) |
| Minuti in Serie C 2024/25 | 14% (1/7) |
| Gol subiti presenti (per i portieri) | 14% (1/7) |
| Valori di mercato (almeno 1) | 14% (1/7) |
| Infortuni (almeno 1) | 14% (1/7) |
| Trasferimenti (almeno 1) | 14% (1/7) |

## Limiti di questa verifica

- Campione piccolo: serve a decidere se andare avanti, non a misurare la copertura.
- `docs.json` è la documentazione tecnica dell'API: **non contiene termini d'uso né licenza**. La licenza sul riuso dei dati va letta sul sito di Highlightly prima di mostrare i dati a terzi.
