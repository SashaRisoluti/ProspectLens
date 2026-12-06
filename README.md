# ProspectLens

Piattaforma di scouting data-driven per club italiani di fascia medio-bassa: trova
giovani talenti in Serie C, Serie D e categorie inferiori con tre "lenti" di ricerca
(crescita rapida, impatto sui risultati, longevità).

Stato: **Fase 3** (motore delle metriche e tre lenti). Formule: [docs/metrics.md](docs/metrics.md). Piano completo: [docs/PLAN.md](docs/PLAN.md).

## Avvio rapido

Requisiti: Docker, [uv](https://docs.astral.sh/uv/) (solo per test e lint locali), `make`.

```sh
make up                 # crea .env da .env.example, avvia db, api, worker e web
make seed               # dati mock + calcolo dei punteggi (SCALE=tiny|demo|full, default demo)
docker compose exec api prospectlens create-user --org "Il mio club" --email io@example.com --name "Nome Cognome"
```

Poi apri <http://localhost:3000> e accedi con l'utente appena creato.

Altri comandi:

| Comando | Effetto |
|---|---|
| `make test` | test Python (usa il database `<POSTGRES_DB>_test` del container) |
| `make lint` | Ruff, formattazione, mypy |
| `make fmt` | corregge formattazione e import |
| `make migration MSG="..."` | genera una migrazione Alembic dai modelli |
| `make down` | ferma lo stack |
| `make coverage` | verifica la copertura di API-Football e scrive [docs/data-coverage.md](docs/data-coverage.md) (consuma richieste; `ARGS="--budget 50"`) |
| `make openapi` | rigenera `backend/openapi.json`, il contratto dell'API (la CI fallisce se non è aggiornato) |
| `make web-check` | frontend: tipi da `openapi.json`, lint, typecheck, test Vitest |
| `make e2e` | test end-to-end e accessibilità (Playwright + axe) sui dati mock; crea l'utente `e2e@example.com` |

**Sviluppo del frontend:** `cd web && npm install && npm run dev` (porta 3000; le chiamate
`/api/*` vanno all'API su `localhost:8000`, configurabile con `API_URL`).

## API

Documentazione interattiva su <http://localhost:8000/docs>. Tutte le rotte tranne
`/healthz` e il login richiedono una sessione. Primo accesso: crea il club e il suo
amministratore, poi gli altri utenti si creano dall'API (`POST /api/org/users`).

```sh
docker compose exec api prospectlens create-user --org "US Esempio" \
    --email ds@example.com --name "Mario Rossi"        # chiede la password (almeno 12 caratteri)
```

| Rotta | Contenuto |
|---|---|
| `POST /api/auth/login`, `/logout`, `GET /api/auth/me` | sessione con cookie httpOnly (14 giorni) |
| `GET /api/search` | ricerca con lente (`goal=growth\|impact\|longevity\|custom` e pesi), filtri, ordinamento, pagine |
| `GET /api/players/{id}` | profilo: stagioni, metriche per 90 con percentili, componenti delle lenti, dati usati |
| `GET /api/compare?ids=..` | confronto da 2 a 4 giocatori |
| `/api/shortlists...` | shortlist del club, voci con stato; riaggiungere una voce rimossa la ripristina |
| `/api/players/{id}/notes`, `/api/notes/{id}` | note del club; modifica l'autore o l'amministratore |
| `GET /api/config` | lenti, metriche, ruoli, legende e glossario dal YAML; competizioni e stagioni |
| `/api/saved-searches`, `/api/alerts...` | ricerche salvate; avvisi sui nuovi ingressi nei primi 50 risultati, con contatore dei non letti |
| `GET /api/players/{id}/report.pdf`, `/api/shortlists/{id}/report.pdf` | report PDF del profilo e della shortlist |
| `/api/admin/league-strength`, `/api/admin/data-status`, `POST /api/org/users/{id}/password` | amministratore: forza delle leghe, stato dei dati, reset password |

Shortlist e note sono visibili solo al club che le ha create. `COOKIE_SECURE=true` in
produzione (HTTPS).

## Dati reali

La chiave va in `.env` (`API_FOOTBALL_KEY`). Le risposte del fornitore sono salvate in
`data/cache/` (non versionata): ripetere un comando non consuma richieste.

```sh
# una o più competizioni (ID da docs/data-coverage.md), stagione = anno di inizio
docker compose exec api prospectlens import-api --league 426 --season 2024 --budget 90

# file CSV del club (mappatura colonne in config/csv/wyscout.yaml)
docker compose exec api prospectlens import-csv /app/data/export.csv \
    --competition "Serie D" --level 4 --group A --season 2024-25
```

**Dati reali in automatico.** I dati reali stanno in un database separato
(`<POSTGRES_DB>_real`), così non si mescolano con quelli mock. Il container `worker` esegue
ogni giorno (e all'avvio) il piano `API_IMPORT_PLAN` del `.env` con al massimo
`API_DAILY_BUDGET` richieste, poi ricalcola. `make import-real` lo esegue subito.
Con il piano Free il piano predefinito (Serie C e Serie B, 3 stagioni) richiede circa
8 giorni.

Se il budget di richieste finisce a metà, il comando si ferma senza importare la
competizione incompleta: rilancialo il giorno dopo e riparte dalla cache.

**Vedere i dati reali nell'interfaccia.** Nel `.env` imposta `API_DB=prospectlens_real` e
riavvia con `make up`. Utenti e shortlist del database reale sono separati da quelli demo:
crea il tuo utente con `create-user`. In alto a destra un'etichetta dice sempre se stai
guardando dati demo o reali. `make seed` e `make e2e` usano comunque il database demo. I dati
reali sono solo per uso interno: non mostrarli a terzi senza verificare la licenza del
fornitore.

**Seconda fonte: Highlightly** (stagione corrente di Serie A e B). Nel `.env`:
`API_HIGHLIGHTLY_KEY`, `HIGHLIGHTLY_IMPORT_PLAN` (es. `115669:2026;116520:2026`) e
`HIGHLIGHTLY_DAILY_BUDGET`. Il worker la esegue dopo il piano di API-Football. Giocatori,
squadre e competizioni si abbinano a quelli già presenti; i mancati abbinamenti sono nei log.

Il suffisso `:transfers` scarica trasferimenti e prestiti (una richiesta per squadra).

Il suffisso `:details` (es. `138,942,943:2024:details`) scarica anche formazioni, cambi ed
eventi, una richiesta per partita: servono per la lente B e per i gol subiti in campo dei
portieri. Per i 3 gironi di Serie C di una stagione sono 1.140 richieste, circa 12 giorni
sul piano Free. Mettilo in fondo al piano, così le voci già scaricate si rileggono prima
dalla cache.

## Struttura

```
backend/prospectlens/
  config.py         validazione di config/sports/*.yaml
  db/models.py      modello dati (SQLAlchemy), migrazioni in backend/alembic
  providers/        DataProvider: Mock, ApiFootball (+ client con cache), CsvImport
  engine/           motore: per 90, shrinkage, percentili, forza leghe, età, lenti A B C
  pipeline/         import, sincronizzazione configurazione, calcolo (compute)
  api/              FastAPI: auth, ricerca (vista player_search), profilo, shortlist, note, config
config/sports/football.yaml   ruoli, metriche, soglie, curve d'età, lenti
config/csv/                   mappature delle colonne dei file CSV
scripts/coverage_check.py     verifica della copertura dei dati
web/                          frontend Next.js (TypeScript)
  src/app/                    pagine: login, lenti, cerca, giocatori/[id], shortlist, confronto, glossario
  src/components/             componenti; ui/ per i mattoni di base (aiuto ?, affidabilità, percentili)
  src/styles/tokens.css       token di design (colori, densità), tema chiaro e scuro
  src/lib/api-types.ts        tipi generati da backend/openapi.json (npm run gen:api)
  messages/it.json            testi dell'interfaccia (next-intl)
  e2e/                        test Playwright + axe
```

## Dati mock

`MockProvider` genera 5 stagioni (2021-22 → 2025-26) di Serie A, B, C a gironi e D a
gironi, con risultati, formazioni, sostituzioni, gol, assist, cartellini, statistiche
avanzate (solo A, B, C), valori di mercato e infortuni (solo A e B). Un girone di Serie
D non ha formazioni, per verificare che la lente B si disattivi. Squadre, giocatori e
regole under sono **inventati**.

Casi costruiti per le lenti (`ext_id`): `case-growth`, `case-impact`, `case-steady`,
`case-oneseason`, `case-lowminutes`, `case-nolineup`.
