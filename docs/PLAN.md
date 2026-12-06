# ProspectLens — Piano di lavoro (Fase 0)

Stato: **bozza da approvare**. Nessun codice viene scritto prima dell'approvazione.

Questo documento contiene le scelte tecniche, il piano per fasi, i rischi e le domande
aperte, ognuna con una proposta. Dove scrivo "da verificare", il dato non lo conosco con
certezza e non lo assumo.

---

## 1. Principi guida

1. **Prima i dati, poi i modelli.** La copertura reale di Serie C e Serie D decide quali
   lenti esistono. `coverage_check.py` gira prima di qualsiasi lavoro sull'import reale.
2. **Una sola fonte di verità per la configurazione.** Sport, ruoli, metriche, lenti,
   soglie e testi di aiuto stanno in `config/sports/football.yaml`. La pipeline li copia
   nel database (`metric_definition`, `goal_definition`) e l'API li espone al frontend.
   Nessun nome di metrica è scritto nel codice del motore.
3. **Tutto precalcolato.** L'API legge solo punteggi già pronti. La ricerca usa una vista
   materializzata con indici.
4. **Onestà sui numeri.** Ogni punteggio porta con sé affidabilità, dati usati, fonte e
   data. Se una lente non è calcolabile, l'interfaccia lo dice e non mostra un numero.
5. **Poche dipendenze.** Ogni libreria in più va giustificata. Dove una funzione si scrive
   in poche righe con numpy/scikit-learn, non aggiungo una libreria (vedi §3.4).

---

## 2. Struttura del repository

```
ProspectLens/
├── backend/                     # Python 3.12, un solo pacchetto
│   ├── pyproject.toml           # dipendenze, Ruff, mypy, pytest
│   ├── alembic/                 # migrazioni
│   └── prospectlens/
│       ├── api/                 # FastAPI: router, schemi Pydantic, auth
│       ├── db/                  # modelli SQLAlchemy, sessione, vista di ricerca
│       ├── config/              # caricamento e validazione YAML (Pydantic)
│       ├── providers/           # DataProvider, ApiFootball, CsvImport, Mock
│       ├── engine/              # motore delle metriche (funzioni pure su DataFrame)
│       ├── models/              # salto di categoria, lente C, backtest
│       ├── pipeline/            # job CLI: import, compute, refresh, alerts
│       └── reports/             # template HTML + WeasyPrint
├── web/                         # Next.js + TypeScript (strict)
│   ├── src/app/                 # App Router, pagine
│   ├── src/components/          # ui/ (shadcn), charts/, help/, lens/
│   ├── src/lib/api/             # client e tipi GENERATI da OpenAPI
│   ├── src/styles/tokens.css    # token di design (unico file)
│   └── messages/it.json         # testi next-intl
├── config/sports/football.yaml
├── scripts/coverage_check.py
├── docs/                        # PLAN, architecture, data-coverage, metrics,
│                                # model-report, privacy, deploy
├── docker-compose.yml
├── docker-compose.prod.yml      # + Caddy, HTTPS automatico
├── Makefile
├── .env.example
└── .github/                     # CI, Dependabot
```

### Comandi (Makefile)

| Comando | Effetto |
|---|---|
| `make up` | `docker compose up` (db, api, worker, web) |
| `make seed` | genera i dati mock e lancia la pipeline completa |
| `make test` | pytest + vitest |
| `make e2e` | Playwright + axe contro lo stack con dati mock |
| `make types` | rigenera `openapi.json` e i tipi TypeScript |
| `make lint` | Ruff, mypy, ESLint, Prettier |
| `make demo-reset` | ripristina i dati demo |

---

## 3. Scelte tecniche

### 3.1 Backend e pipeline

| Area | Scelta | Motivo |
|---|---|---|
| Gestione dipendenze Python | `uv` | veloce, lockfile, un solo strumento |
| Dataframe | **pandas** | compatibile senza conversioni con scikit-learn e LightGBM |
| ORM / migrazioni | SQLAlchemy 2 + Alembic | richiesti |
| Config | YAML validato con modelli Pydantic | un errore nel YAML ferma l'avvio con un messaggio chiaro |
| HTTP verso il fornitore | `httpx` + cache su disco (risposte JSON grezze) + retry con backoff | rispetto dei limiti, import incrementali, riproducibilità |
| Job | CLI unica (`prospectlens pipeline import|compute|refresh|alerts|all`) | eseguibile a mano, da cron o dal container worker |
| Pianificazione | il container worker esegue la pipeline a un orario configurato (`PIPELINE_CRON_HOUR`) con un ciclo minimo, senza scheduler esterni | nessuna dipendenza in più; in produzione si può usare il cron del server |
| Auth | sessioni in DB con cookie httpOnly, password con `argon2-cffi`, ruoli `platform_admin`, `org_admin`, `scout` | semplice, sicuro, nessun servizio esterno |
| Rate limiting | limitatore in memoria sul login e sugli inviti | basta per una sola istanza; documentato come limite |
| PDF | Jinja2 + WeasyPrint; grafici come SVG generati in Python (barre e radar sono poligoni) | nessuna libreria di grafici lato server |

**Immagini Docker:** un solo `Dockerfile` per il backend, usato da due servizi (`api` e
`worker`) con comandi diversi; uno per `web`; Postgres ufficiale. Sono container separati
come richiesto, ma senza duplicare l'immagine Python.

### 3.2 Database e ricerca

- PostgreSQL 16. Tutte le entità della specifica, con `sport_id` su `competition`,
  `player`, `metric_definition` e sulle definizioni delle lenti.
- Tabelle aggiunte rispetto alla specifica: `competition_rule` (regole under per
  competizione e stagione), `league_strength` (coefficienti stimati e di default),
  `goal_definition` (copia delle lenti dal YAML), `session`, `invite`, `feedback`,
  `attachment`, `data_source` (fonte e data di ogni import).
- **Vista materializzata `player_search`**: una riga per giocatore e stagione, con tutti
  i campi filtrabili, i punteggi delle tre lenti, affidabilità e stagioni osservate.
  Indici B-tree sui filtri principali e sulle colonne di ordinamento delle lenti.
  `REFRESH MATERIALIZED VIEW CONCURRENTLY` alla fine della pipeline.
- **Lente personalizzata:** la somma pesata dei tre punteggi si calcola in SQL al momento
  della query, sulle colonne precalcolate. Su decine di migliaia di righe resta molto
  sotto il secondo. Verifico con un test di carico sui dati mock.

### 3.3 Frontend

| Area | Scelta |
|---|---|
| Framework | Next.js (App Router, ultima versione stabile al momento della Fase 5), TypeScript `strict`, nessun file `.js` scritto a mano |
| UI | Tailwind + shadcn/ui (Radix) + Lucide, token in `src/styles/tokens.css` |
| Tabelle | TanStack Table, paginazione e ordinamento lato server |
| Grafici | Recharts |
| Testi | next-intl, `messages/it.json`. I testi di metriche e lenti arrivano dall'API (YAML) |
| Contratto | `openapi-typescript` + `openapi-fetch`. La CI rigenera i tipi e fallisce se `git diff` non è vuoto |
| Stato nei filtri | parametri dell'URL (lente, pesi, filtri), quindi link condivisibili e salvabili |
| Tour guidato | `driver.js` (libreria piccola, MIT), stato "tour visto" salvato sull'utente |
| Test | Vitest (componenti), Playwright + `@axe-core/playwright` (flusso e accessibilità) |

### 3.4 Analisi e modelli

| Componente | Scelta | Nota |
|---|---|---|
| Shrinkage, percentili, per 90 | numpy/pandas | formule della specifica, K da YAML |
| Forza delle leghe | minimi quadrati sui giocatori che cambiano competizione, con prior verso i coefficienti di default (ridge verso il prior) | ancoraggio: Serie B = 0 |
| Pendenza lente A | minimi quadrati pesati per minuti + shrinkage verso la crescita attesa per età e ruolo | |
| Ridge lente B | `sklearn.linear_model.Ridge` su segmenti di partita (stint tra un cambio e l'altro) | intervallo di incertezza con bootstrap sulle partite |
| Sopravvivenza lente C | **modello a tempo discreto con regressione logistica** (scikit-learn) | gestisce la censura in modo corretto e rende **inutile `lifelines`**: una dipendenza in meno |
| Salto di categoria | regressione logistica regolarizzata vs LightGBM, validazione temporale | |
| Spiegazioni | coefficienti standardizzati (logistica) o `pred_contrib=True` di LightGBM (valori SHAP nativi) | **niente pacchetto `shap`** |

---

## 4. Definizioni del motore (sintesi)

Le formule complete andranno in `docs/metrics.md` nella Fase 3. Qui la sintesi, per
verificare che abbiamo capito la stessa cosa.

**Livello e Indice talento.** Due grandezze distinte (deciso, domanda 9):
- **Livello**: media pesata per ruolo degli z-score delle metriche per 90 con shrinkage,
  calcolati nella stessa competizione, stagione e macro-ruolo, più l'offset di forza
  della lega. È confrontabile tra leghe e stagioni. Lo usano le lenti A e C.
- **Indice talento (0-100)**: percentile del Livello rispetto al livello atteso per età
  e ruolo. È il numero mostrato in interfaccia come "talento per la sua età".

**Lente A — Crescita rapida.** Pendenza del Livello su stagioni consecutive valide
(minuti ≥ soglia), con shrinkage verso la crescita attesa per età e ruolo. Il segnale è
il residuo (pendenza − crescita attesa). Bonus "salto di contesto" se il giocatore
sale di forza lega senza perdere livello. Con dati per partita, lo stesso calcolo gira
anche su mezze stagioni (andata e ritorno). Sotto 2 osservazioni valide: "storico
insufficiente", nessun punteggio.

**Lente B — Impatto.**
- On/off punti a partita: per ogni partita, quota di minuti giocati; punti medi pesati
  per la quota "in campo" contro la quota "fuori".
- On/off differenza reti per 90: dai minuti dei gol e dai minuti di ingresso e uscita.
- Ridge: righe = segmenti di partita, regressori = compagni in campo, controlli = forza
  dell'avversario e casa/trasferta, peso = durata del segmento. Il confronto principale
  è dentro la squadra.
- Decisività: punti che la squadra avrebbe perso togliendo quel gol (o assist, con peso
  configurabile).
- Disattivata se la competizione non ha formazioni e sostituzioni.

**Lente C — Longevità.** Stagioni consecutive sopra soglia, costanza (deviazione
standard del Livello), disponibilità (quota di partite giocate). Probabilità di restare
sopra soglia per N stagioni = prodotto delle probabilità stagione per stagione stimate
dal modello a tempo discreto. Chi esce dai dati smette di contribuire: è censurato, non
è un fallimento e non viene scartato.

**Salto di categoria.** Obiettivo: ≥ 900 minuti (configurabile) in una competizione di
livello superiore entro due stagioni. Chi sparisce dai dati conta come esito negativo,
come richiesto, e il report riporta quanti casi sono.

**Regole under.** La quota minuti di un giocatore si confronta con la mediana dei nati
nello stesso anno, nella stessa competizione e stagione. Le regole (età e obblighi per
competizione e stagione) le inserisce l'amministratore. **Non le invento:** nei dati mock
userò valori fittizi marcati come tali.

---

## 5. Dati

### 5.1 Fonti

- **ApiFootballProvider.** Il fornitore espone un endpoint `/leagues` con un oggetto
  `coverage` per stagione (formazioni, eventi, statistiche dei giocatori, infortuni,
  ecc.). `coverage_check.py` lo legge, poi verifica a campione alcune partite e
  alcune rose, perché il flag dichiarato non garantisce che i dati ci siano davvero.
  Gli ID competizione si cercano per nome e paese via API.
- **CsvImportProvider.** Mappatura delle colonne in un file YAML per formato (per
  esempio `config/csv/wyscout.yaml`). Valore di mercato e infortuni sono letti solo se
  presenti nel file.
- **MockProvider.** Generatore con seme fisso e un "talento vero" latente per ogni
  giocatore, che segue curve d'età per ruolo. Così le lenti e i backtest hanno un segnale
  da trovare.
  - 5 stagioni; Serie A (solo rose e minuti, serve a misurare il salto di categoria dalla
    B), Serie B, Serie C (3 gironi), Serie D (9 gironi).
  - Partite con risultato, formazioni, sostituzioni, eventi gol e assist.
  - Casi costruiti apposta: forte crescita, alto impatto on/off, costante per 5 stagioni,
    una sola stagione, pochi minuti, competizione senza formazioni (per vedere la lente B
    disattivata).
  - Dimensione regolabile: piccola per i test, completa per la demo.

### 5.2 Volumi della demo (stima sui dati mock)

Circa 280 squadre, circa 7.000 giocatori per stagione, circa 4.500 partite per stagione,
circa 1 milione di presenze in 5 stagioni. Postgres li gestisce senza problemi; lo
verifico in Fase 1.

---

## 6. Piano per fasi

Ogni fase si chiude con test verdi, un commit e un riepilogo (fatto, mancante, rischi).

| Fase | Contenuto | Uscita verificabile |
|---|---|---|
| 1 | Repo, Docker, Postgres, modelli e migrazioni, YAML + validazione, `DataProvider`, `MockProvider`, `make seed`, CI di base (lint + pytest) | `docker compose up` e `make seed` popolano il DB; test sul generatore |
| 2 | `coverage_check.py` → `docs/data-coverage.md` (colonna "lenti calcolabili"), `ApiFootballProvider` con cache e backoff, `CsvImportProvider` | report di copertura reale (serve la tua chiave API, anche gratuita) |
| 3 | Motore: per 90, shrinkage, percentili, forza leghe, under, età e curve, on/off, ridge, decisività, traiettoria, longevità, affidabilità; `docs/metrics.md` | unit test per ogni funzione elencata nella specifica |
| 4 | API: auth e organizzazioni, ricerca con lente e filtri, profilo, shortlist, note, confronto, config/glossario; vista `player_search`; generazione tipi TS in CI | test API; ricerca < 1 s sui dati mock completi |
| 5 | Frontend: token e componenti base, legende e tooltip dal YAML, selettore lenti, ricerca, profilo, shortlist con annulla, confronto, glossario, tour; Vitest + Playwright + axe | test E2E del flusso "terzino in crescita in Serie D → shortlist" |
| 6 | Modello salto di categoria, backtest delle tre lenti, `docs/model-report.md` | report con AUC, Brier, calibrazione, top-20, stabilità lente B |
| 7 | Ricerche salvate, avvisi in piattaforma, PDF, area amministratore | test API e E2E dedicati |
| 8 | Immagini di produzione, `docker-compose.prod.yml` con Caddy, `docs/deploy.md` (costi verificati), modalità demo, feedback in app, `docs/privacy.md`, Dependabot, protocollo del test di usabilità | stack prod avviabile su un server pulito |

**Nota sul report dei modelli (Fase 6).** Sui dati mock i backtest verificano solo che la
pipeline funzioni: il segnale l'ho messo io nel generatore. Il report lo dirà in modo
esplicito. Una validazione vera richiede dati reali di più stagioni.

### Rimandato o escluso (dichiarato)

- Email per gli avvisi: fase successiva, come da specifica.
- Foto dei giocatori: solo avatar con iniziali.
- Basket: nessun codice, solo un modello dati e una configurazione che lo permettono.
- Telefono: profilo e shortlist in sola lettura; ricerca ottimizzata per desktop e tablet.

---

## 7. Rischi principali

| Rischio | Impatto | Mitigazione |
|---|---|---|
| Copertura di Serie D (e in parte Serie C) povera: niente formazioni o statistiche avanzate | lente B assente in D; Livello basato solo su gol, assist, minuti, cartellini | Fase 2 prima di tutto; lente disattivata con messaggio; import CSV dai club |
| Limiti del piano gratuito del fornitore (ultimo limite noto: 100 richieste al giorno; da riconfermare) | import di 5 stagioni di C e D impossibile o lentissimo | cache, import incrementale; stima delle richieste nel report di copertura; **nessun piano a pagamento senza tuo ok** |
| Licenza dei dati: mostrare dati del fornitore a terzi | blocco della demo con dati reali | demo solo con dati mock finché la licenza non è verificata |
| Campioni piccoli: on/off e ridge molto rumorosi | lente B poco stabile | shrinkage forte, intervalli, affidabilità bassa dichiarata, test di stabilità nel report |
| Storico breve con tetto 25 anni | lente C poco informativa | domanda 1 |
| Regole under reali non disponibili come dato | correzione under incompleta | inserimento da area amministratore |
| WeasyPrint richiede librerie di sistema | immagine più pesante | installate solo nell'immagine backend |
| Ampiezza del progetto | tempi lunghi | fasi con uscite verificabili; priorità al flusso principale |

---

## 8. Domande aperte

Per ognuna c'è una proposta. Basta rispondere "ok" o indicare la modifica.

**1. Tetto di età per la lente C.**
Proposta: 25 anni per le lenti A e B; **28 anni** per la lente C. In ogni caso importo i
giocatori di tutte le età, perché servono per forza delle leghe, curve d'età e
regressione dei compagni. Il tetto vale solo come filtro di ricerca.

**2. Esito della crescita (lente A).**
Proposta: il punteggio si basa sulla **crescita del Livello**, perché è disponibile per
tutti. Il **salto di categoria** si usa nel backtest come seconda verifica. Il valore di
mercato resta solo un segnale opzionale, **spento di default**, attivo solo con almeno 2
rilevazioni datate da fonte lecita.

**3. Target della lente B e dati disponibili.**
Proposta: **differenza reti per 90** come target della ridge, perché i gol sono eventi
più frequenti dei punti e danno meno rumore. Punti a partita on/off come indicatore
secondario, più facile da leggere. La disponibilità di formazioni e sostituzioni per
Serie C e D la misura `coverage_check.py`: oggi non lo so e non lo assumo.

**4. Soglie della lente C.**
Proposta: medio ≥ 50° percentile, alto ≥ 70° percentile del Livello nel ruolo. Stagione
valida con almeno **900 minuti**. Orizzonte N = 3 stagioni.

**5. Lente senza dati sufficienti.**
Proposta, regola mista:
- **disattivata** se manca un tipo di dato necessario (lente B senza formazioni; lente A
  con meno di 2 stagioni valide);
- **mostrata con affidabilità bassa** se i dati ci sono ma sono pochi (minuti sotto
  soglia, pochi cambi in rosa).

**6. Hosting e budget.** ✅ **Deciso:** prima versione **gratuita**; in seguito pochi
euro al mese.
Conseguenze sul progetto:
- Stesso `docker-compose.prod.yml` per gratuito e a pagamento: si cambia solo il
  server, non il codice.
- Postgres dentro lo stack (nessun database gestito a pagamento).
- Dati demo in versione ridotta (meno gironi di Serie D), per stare nella RAM di
  un'istanza gratuita. Obiettivo: stack completo sotto 1 GB di RAM, misurato in Fase 8.
- In `docs/deploy.md` (Fase 8) confronto le opzioni gratuite: VM "always free" di un
  cloud provider, free tier di un PaaS, PC locale esposto con un tunnel gratuito.
  Limiti e condizioni dei piani gratuiti cambiano spesso: li verifico sulle pagine
  ufficiali al momento e riporto la fonte e la data. **Non attivo nulla, nemmeno
  gratis, senza tuo ok** (alcuni richiedono una carta di credito per la verifica).

**7. Dati per i tester.**
Proposta: **solo dati mock** finché non abbiamo verificato per iscritto che la licenza del
fornitore consente di mostrare i dati a terzi, e finché `docs/privacy.md` non è completo.

**8. Stile.**
Proposta: tema **chiaro di default** (proiettore in riunione), scuro disponibile. Palette
neutra grigio ardesia con un accento **verde petrolio**. Scala dei percentili su una
sola tinta (blu, dal chiaro allo scuro), leggibile anche dai daltonici. Affidabilità
sempre con icona e testo. Nessun logo: il nome "ProspectLens" in testo. Hai un marchio o
colori da usare?

**9. (nuova) Indice talento corretto per età o no?** ✅ **Deciso:** due grandezze
separate, come in §4.
La specifica chiede un Indice talento "corretto per lega ed età", ma la lente C usa i
percentili dell'Indice talento per decidere se un giocatore è "medio" o "alto". Un
indice corretto per età farebbe sembrare "alto" un diciottenne nella media della lega. Il **Livello** (corretto per lega, non per età)
serve alle soglie della lente C e alla pendenza della lente A. L'**Indice talento**
(corretto anche per età) è il numero mostrato in interfaccia.

**10. (nuova) Piano del fornitore dati.**
Proposta: eseguo `coverage_check.py` con il **piano gratuito**. Se il report mostra che
serve un piano a pagamento per importare C e D, ti porto la stima di richieste e costo
e decidi tu. Ti serve una chiave API (anche gratuita) per la Fase 2.

**11. (nuova) Competizioni da importare.**
Proposta: **Serie A e Serie B** (servono per misurare il salto di categoria e la forza
delle leghe), **Serie C e Serie D** (il bacino di scouting), **Primavera 1** solo se il
report di copertura mostra dati utilizzabili. Campionati esteri minori: dopo l'MVP.

**12. (nuova) Riferimenti all'assistente nei commit.**
Il `.gitignore` esclude `CLAUDE.md` e gli altri file degli assistenti di codice. Vuoi
anche che i messaggi di commit non contengano la riga `Co-Authored-By` che cita
l'assistente?

---

## Esito della Fase 2 (18 novembre 2026)

Dettagli in [data-coverage.md](data-coverage.md). Verifiche fatte con il piano **Free** di
API-Football (100 richieste al giorno).

- **Stagioni accessibili:** solo 2022-23, 2023-24, 2024-25. Né la stagione in corso né
  il 2025-26.
- **Serie C (3 gironi):** risultati, formazioni, cambi, eventi, statistiche base
  (minuti, presenze, gol). Nessuna statistica avanzata. Lenti A, B, C calcolabili.
  Le statistiche dei giocatori arrivano per tutta la Serie C insieme, etichettate come
  "Supercoppa Lega Finals": il provider le assegna al girone in base alla squadra.
- **Serie D (9 gironi):** solo risultati, marcatori e rose (anagrafica). **Minuti mai
  disponibili**, formazioni dichiarate solo dal 2025-26 (fuori dal piano Free).
  Con questa fonte nessuna lente è calcolabile per la Serie D.
- **Primavera 1:** come la Serie C. **Primavera 2:** senza minuti.
- **Serie A e B:** tutto, incluse statistiche avanzate.
- **Costo:** formazioni ed eventi richiedono una richiesta per partita (il piano Free
  non accetta richieste multiple): circa 1.140 richieste per una stagione di Serie C,
  cioè circa 12 giorni con il piano Free. Le statistiche stagionali costano circa 120
  richieste per stagione e per competizione.
- **Valori di mercato:** non offerti dal fornitore.

Decisione aperta: come coprire la Serie D (CSV del club, piano a pagamento, altra fonte).

**Decisione (18 novembre 2026):** opzione 1. L'MVP si concentra su Serie C e Primavera 1;
la Serie D resta con anagrafica e risultati finché un club non fornisce un export CSV.

**Decisione (18 novembre 2026):** si resta sul piano Free di API-Football. La Fase 4 parte
quando l'import automatico dei dati reali (Serie C e Serie B, stagioni 2022-2024) è
abbastanza avanzato da costruire su dati veri: completamento stimato attorno al 26 novembre.
Avanzamento: `make real-status`.

### Esito del controllo sui dati reali (26 novembre 2026)

Import completo: Serie B e i 3 gironi di Serie C, stagioni 2022-23, 2023-24 e 2024-25.
In totale 4.600 partite e 6.626 giocatori-stagione, nel database `prospectlens_real`.

**Cosa funziona**
- Serie B: il Livello usa 5-8 metriche per ruolo e la classifica è credibile. In cima ci
  sono giocatori noti, come Berardi e Laurienté del Sassuolo nel 2024-25.
- Forza delle leghe stimata da oltre 300 passaggi per lega: Serie B +0,04, gironi di
  Serie C da −0,51 a −0,68, vicina ai valori di default.

**Difetti trovati e corretti**
- Calcolo bloccato quando la lente B non è disponibile ovunque o mancano date di nascita.
  Ora un'età mancante esclude il giocatore dalle curve d'età e dalle lenti A e C.
- Minuti e partite della squadra incoerenti con le statistiche. In Serie B le partite
  includevano playoff e playout, mentre le statistiche no; in Serie C il contrario.
- Assist della Serie C: 0 per tutti tranne un caso isolato, cioè dato non rilevato.
  Ora un dato diverso da 0 in meno dell'1% delle righe è trattato come mancante.

**Limiti dei dati sul piano Free**
- Serie C: il fornitore dà solo minuti, presenze, gol e cartellini. Il Livello dei
  giocatori di movimento usa quindi solo gol e ammonizioni, e per un difensore questo non
  misura la qualità. Con la nuova regola (meno di 2 metriche di prestazione, quindi
  affidabilità bassa) tutta la Serie C ha affidabilità bassa. Un piano a pagamento non
  aggiunge statistiche per la Serie C: la copertura del fornitore è la stessa.
- Lente B non disponibile: senza dettaglio delle partite mancano formazioni e cambi.
- 14 squadre-stagione su 240 hanno più di 3 pagine di giocatori, quindi alcuni giocatori
  mancano. La copertura minuti delle squadre interessate scende fino all'84%.
- Il 4% dei giocatori non ha la data di nascita: niente Indice talento e niente lenti A e C.

**Come migliorare la Serie C:** dettaglio delle partite (una richiesta per partita; per
la Serie C 2024-25 sono 1.140 richieste, circa 12 giorni sul piano Free), oppure import
CSV dal club (es. Wyscout).

## Esito della Fase 4 (30 novembre 2026)

**Fatto**
- Login con sessione in DB (token solo come hash SHA-256) e cookie httpOnly, `SameSite=Lax`.
  Password con argon2. Dopo 10 login falliti in 15 minuti, per email o per IP, l'accesso
  si blocca. Ruoli: `org_admin` e `scout`; `create-user` da CLI per il primo amministratore.
- Ricerca su vista materializzata `player_search`, aggiornata alla fine del calcolo:
  - le tre lenti e la lente personalizzata, dove una lente senza punteggio non conta come
    0 e il suo peso va alle altre;
  - filtri per ruolo, età (default il tetto della lente), competizione, livello, minuti,
    affidabilità minima, UE, nazionalità, nome;
  - ordinamento da una lista ammessa, a pagine.
- Profilo, confronto (2-4 giocatori), shortlist con stati e ripristino, note, configurazione
  e glossario (testi nel YAML).
- Shortlist, note e utenti limitati al club: le risorse di un altro club rispondono 404,
  e ci sono test dedicati.
- `backend/openapi.json` è versionato e la CI fallisce se non è aggiornato.
- Tempi: la ricerca risponde in 9-40 ms sui dati demo (19.185 giocatori-stagione).

**Correzioni al motore emerse dai dati reali**
- Lente B: i punti on/off contano solo le partite con formazione. In Serie C circa un
  terzo delle partite non ha formazioni né eventi.
- Le lenti A e C non sono mai più affidabili del Livello su cui si calcolano.

**Mancante**
- Tipi TypeScript generati da OpenAPI: arrivano con il frontend (Fase 5), che li genererà
  da `openapi.json`.
- Inviti via email e reset password: in Fase 7 con l'area amministratore.
- Ricerche salvate e avvisi: Fase 7, come da piano.

**Rischi**
- Il limite ai login è in memoria: vale per una sola istanza dell'API.
- Dettaglio partite della Serie C 2024-25 in download, completamento previsto verso il
  12 dicembre. Circa un terzo delle partite non ha formazioni, quindi la lente B in Serie
  C avrà meno minuti osservati.

## Esito della Fase 5 (30 novembre 2026)

**Fatto**
- Stack: Next.js 16 (App Router), TypeScript strict, Tailwind 4, componenti in stile
  shadcn su Radix, icone Lucide, Recharts, next-intl (`messages/it.json`), driver.js.
- Tipi e client generati da `backend/openapi.json` con `openapi-typescript` e
  `openapi-fetch`. La CI fallisce se i tipi non sono aggiornati.
- Il frontend chiama `/api/*` sullo stesso dominio tramite una rewrite verso FastAPI: il
  cookie di sessione resta httpOnly e non servono CORS.
- Pagine:
  - login;
  - selettore delle lenti, con le schede "cosa misura, cosa non misura, quando fidarsi",
    la lente personalizzata a cursori (somma sempre 100) e le ricerche rapide;
  - ricerca: filtri base sempre visibili, filtri avanzati a scomparsa, stato nell'URL,
    ordinamento e pagine lato server, skeleton, stato vuoto con suggerimento, errori in
    italiano;
  - profilo: tre lenti affiancate con il "perché", radar contro la mediana, barre dei
    percentili, andamento con fascia di incertezza, dati usati, note;
  - shortlist con stati e annulla, confronto da 2 a 4 giocatori, glossario ricercabile.
- Aiuto e legende:
  - un "?" su ogni metrica, punteggio e lente, con testi dal YAML; si apre al tocco e da
    tastiera;
  - legenda dei percentili e dell'affidabilità vicino a ogni tabella;
  - dato mancante sempre con icona e testo, mai una cella vuota;
  - affidabilità sempre con icona e testo, non solo colore.
- Tema chiaro e scuro, densità comoda o compatta (preferenze del browser), tour di 5
  passi saltabile e rivedibile.
- Docker: servizio `web` (output standalone) in `docker-compose.yml`, porta 3000.

**Test**
- Vitest: 13 test su stato dell'URL, pesi, formattazione e componenti.
- Playwright: 10 test su desktop e tablet (820 px).
  - Il flusso "terzino in crescita in Serie D, poi shortlist" dura circa 5 secondi.
  - Rimuovere un giocatore dalla shortlist si può annullare.
  - Profilo, aiuti e glossario.
  - Accessibilità con axe (WCAG 2.1 AA) su tutte le pagine, in tema chiaro e scuro.
- In CI: job `web` (tipi, lint, typecheck, Vitest, build) e job `e2e` con API, Postgres
  e dati mock.

**Scelte diverse dal piano**
- Niente TanStack Table: ordinamento e pagine li fa il server, basta una tabella semplice.
- `eslint.config.mjs` resta il file generato da Next: è configurazione, non codice
  dell'applicazione.

**Mancante e rischi**
- Telefono: le pagine si adattano, ma la ricerca è pensata per desktop e tablet.
- Test di usabilità con 3-5 persone: previsto nella fase della demo (Fase 8).
- Le librerie del frontend sono le ultime versioni (Next 16.4, Recharts 3, Radix):
  Dependabot arriva in Fase 8.

## Esito della Fase 6 (30 novembre 2026)

**Fatto**
- Calcolo separato in una parte in memoria (`score_seasons`) e il salvataggio: il backtest
  ricalcola tutto con le sole stagioni fino a t, senza informazioni dal futuro.
- Modello di salto di categoria (`engine/promotion.py`), salvato in
  `player_score.promotion_prob`, nella vista di ricerca, nell'API (ordinamento
  `promotion`) e nell'interfaccia (colonna nei risultati e riquadro nel profilo).
- Backtest temporale e report: `make model-report` scrive
  [model-report.md](model-report.md) con soli valori aggregati.
- Dati reali nell'interfaccia: `API_DB=prospectlens_real` nel `.env`, etichetta "Dati
  reali" o "Dati demo" nell'intestazione, ruoli nei filtri e ricerche rapide adattati ai
  dati presenti. `make seed` e `make e2e` usano sempre il database demo.

**Risultati sui dati reali** (una sola stagione di prova, 2023→2024)
- Salto di categoria: funziona. AUC 0,73 contro 0,64 del solo Livello, Brier 0,081
  contro 0,088, calibrazione buona, 55% di salti tra i primi 20. Per i portieri di
  Serie C non batte il riferimento: lì la probabilità non si mostra.
- Lente C: in linea con il riferimento. AUC 0,64 contro 0,66, Brier 0,226 contro 0,240.
- Lente A: **non predittiva** con questi dati.
  - La correlazione con la variazione del Livello della stagione dopo è −0,43.
  - Sul salto di categoria fa peggio del solo Livello (AUC 0,59 contro 0,64).
  - Motivo: in Serie C il Livello si basa su gol e cartellini. Le sue variazioni tra
    stagioni sono quasi tutto rumore (correlazione tra variazioni consecutive −0,46;
    con rumore puro sarebbe −0,5).
  - L'interfaccia lo dichiara nel testo "quando fidarsi" della lente.
- Lente B: stabilità non misurabile, perché non ci sono ancora due stagioni con
  formazioni. Il piano di import ora scarica anche il dettaglio partite della Serie C
  2023-24.

**Decisione da prendere:** come ridefinire la lente A (vedi le opzioni nel riepilogo
della fase).

**Rischi**
- Una sola stagione di prova: le cifre cambieranno con altre stagioni.
- Chi esce dai dati (es. scende in Serie D) è escluso, quindi il tasso di salto può
  risultare un po' più alto di quello vero.
- I dati reali vanno usati solo internamente finché la licenza del fornitore non è
  verificata.

**Decisione sulla lente A (30 novembre 2026):** opzione 1.
- Il punteggio della lente A è il percentile, nel ruolo e nella stagione, della
  probabilità di salire di categoria **cambiando squadra**. Le promozioni con la propria
  squadra sono escluse dall'etichetta: sono 4 salti su 10 e dipendono dalla squadra, non dal
  giocatore.
- Variabili aggiunte: punti a partita e posizione in classifica della squadra.
- Sui dati reali: AUC 0,80 contro 0,64 del solo Livello, Brier 0,049 contro 0,053,
  calibrazione buona.
- Pendenza, crescita oltre l'atteso e salto di contesto restano tra i componenti, come
  descrizione del percorso.

**Serie A e Primavera 1 (2 dicembre 2026):** aggiunte al piano di import da API-Football
(ID 135 e 705, stagioni 2022-2024, circa 360 richieste, 4 giorni sul piano Free), prima del
dettaglio partite. La Primavera 1 ha livello 5, sotto la Serie D: con il livello 0 di prima
il motore l'avrebbe letta come "sopra la Serie A". Con la Serie A nei dati la lente A
diventa calcolabile anche per la Serie B. La verifica di Highlightly come seconda fonte
([highlightly-coverage.md](highlightly-coverage.md)) ha dato esito negativo: non ha la Serie C
di campionato né la Primavera 1, e i profili della Serie C sono quasi tutti vuoti.

## Fase 6b — Lente D e stagione corrente (2 dicembre 2026)

**Perché qui:** la lente D (Dopo il salto) usa Indice talento, curve d'età e il salto di
categoria della Fase 6, e verifica sul campo la lente A: chi è salito ha retto? Va prima
della Fase 7, che potrà poi avvisare quando un giocatore seguito va sotto le attese.

**Fatto**
1. API-Football:
   - attesa tra le richieste configurabile (`API_FOOTBALL_MIN_INTERVAL`), per il piano Pro;
   - gli errori di piano non si salvano più in cache, quindi dopo un cambio di piano si
     riprova;
   - una voce non accessibile (es. stagione fuori dal piano) si salta senza fermare il
     giro del worker.
2. Highlightly per la stagione corrente di Serie A e B (`HIGHLIGHTLY_IMPORT_PLAN`), poi la
   2025-26:
   - calendario, statistiche per partita (anche avanzate e gol evitati), anagrafica con
     ruolo specifico, piede, altezza e trasferimenti;
   - competizioni, squadre e giocatori si abbinano a quelli di API-Football: stessa
     competizione per nome e girone, squadra per nome normalizzato, giocatore per data di
     nascita e nome. I casi ambigui non si indovinano: si crea un record nuovo, segnalato
     nei log;
   - la Serie C si aggiunge a fine anno con una riga in `COMPETITIONS` e una voce nel piano.
3. Trasferimenti e prestiti: suffisso `:transfers` nel piano di API-Football e profili di
   Highlightly. "In prestito" è una nuova variabile del modello della lente A, da validare
   con il backtest quando i dati ci sono.
4. Piano di import con il dettaglio partite 2022-2024 di Serie B, Serie A e Primavera, e
   Serie C 2022. In `.env.example` ci sono le voci per il piano Pro (stagioni 2019-2021 e
   2025-26); sul Free vengono saltate.
5. Lente D in motore, API, ricerca, profilo (scheda e grafico "Livello contro attese") e
   shortlist.

**Da fare quando arrivano i dati**
- Rigenerare il report (`make model-report`) per misurare se "in prestito" migliora la
  lente A.
- Controllare nei log del worker le squadre e i giocatori di Highlightly rimasti senza
  abbinamento.

**Rischi**
- L'abbinamento dei giocatori dipende dalla data di nascita: senza profilo Highlightly
  (una richiesta per giocatore) il giocatore resta separato.
- Highlightly sul piano gratuito: circa 1.300 richieste per la stagione in corso di A e B
  (circa 14 giorni) e circa 1.900 per la 2025-26.
- Condizioni d'uso di Highlightly non verificate: dati solo per uso interno.

## Fase 6c — Mese di piano Pro di API-Football (dal 2 dicembre 2026 al 2 gennaio 2027)

**Fonti per stagione**
| Competizione e stagione | Fonte |
|---|---|
| Serie A e B 2026-27 (in corso) | solo Highlightly |
| Serie A e B fino al 2025-26 | API-Football |
| Serie C e Primavera 2026-27 | API-Football Pro: fotografia fino a fine mese, poi ferma |
| Tutto il resto, 2019-2025 | API-Football |

**Regola:** una sola fonte per competizione e stagione. L'importer rifiuta una seconda fonte,
che altrimenti conterebbe le partite due volte e mescolerebbe definizioni diverse delle
statistiche.

**Modifiche**
- Stagione in corso: la cache di API-Football dura un giorno.
- Pagine di giocatori per squadra configurabili (`API_FOOTBALL_MAX_PAGES`): con il Pro si
  recuperano i giocatori oltre la terza pagina.

**Impostazioni del mese:** `API_DAILY_BUDGET=7300`, `API_FOOTBALL_MIN_INTERVAL=0.3` (il
piano consente 300 richieste al minuto), `API_FOOTBALL_MAX_PAGES=10`. Il piano di import ha
67 voci, in ordine di priorità: base, stagione in corso di Serie C e Primavera, 2025-26,
trasferimenti, dettaglio partite, stagioni 2019-2021.

**A fine mese (2 gennaio 2027):** nel `.env` rimettere `API_DAILY_BUDGET=95`,
`API_FOOTBALL_MIN_INTERVAL=6.5` e `API_FOOTBALL_MAX_PAGES=3`. Le voci non più accessibili
vengono saltate. Serie C e Primavera smettono di aggiornarsi; Serie A e B continuano con
Highlightly.

**Ricostruzione dal dettaglio partite (2 dicembre 2026).** Per Serie C e Primavera 2025-26 e
2026-27, API-Football risponde vuoto all'elenco giocatori per squadra, anche se dichiara la
copertura. Per chi ha presenze ma nessuna statistica, le statistiche stagionali si
ricostruiscono da formazioni ed eventi: minuti, presenze, titolarità, gol, assist,
cartellini (le stesse statistiche base della Serie C degli anni precedenti). I giocatori
visti solo in formazione ricevono l'anagrafica con `/players?id=` (una richiesta ciascuno).
Un nuovo import non cancella più data di nascita, altezza e piede già noti.

**Correzioni dopo il primo mese di Pro (4 dicembre 2026)**
- Solo la stagione regolare: playoff, finali e supercoppe di API-Football non si importano più
  (`REGULAR_ROUND`). Nelle stagioni 2019-2021 mescolavano squadre di gironi diversi (la Serie C
  girone A arrivava a 44 squadre). Cancellate dal database 236 partite di playoff, con le loro
  presenze ed eventi.
- Anagrafica dei giocatori visti solo in formazione: `/players?id=` senza il parametro `season`
  (con la stagione il fornitore rispondeva vuoto per 4.991 chiamate su 5.888). Le risposte
  vuote restano in cache una settimana, poi si riprova.
- Cancellati 30 file di cache con errori del piano Free del 18 novembre: per quelle voci il
  worker non chiedeva più nulla.

**Correzioni del 5 dicembre 2026.** `/players?id` richiede la stagione (senza, ogni voce falliva
con "The Season field is required"): ripristinata. Un import senza dettaglio partite (voce base o
`:transfers`) non cancella più presenze ed eventi già salvati: prima li azzerava, con 30.784
presenze perse su Serie C 2019-23, Primavera 2020-25 e Serie B 2025-26. Il dettaglio è in cache:
rieseguire il piano lo ripopola senza richieste.

## Esito della Fase 7 (6 dicembre 2026)

**Fatto**
- **Ricerche salvate:** lente, pesi e filtri con un nome; si riaprono dalla pagina `/ricerche`
  e si eliminano. La ricerca vera sta in `search.py`, usata sia da `/api/search` sia dagli avvisi:
  stessi risultati per costruzione.
- **Avvisi in piattaforma:** dopo ogni calcolo, i giocatori che entrano tra i primi 50
  risultati di una ricerca salvata (ordinati per punteggio della lente) generano un avviso.
  La prima esecuzione è la base di partenza e nasce già letta; un giocatore che esce e rientra
  non genera un secondo avviso. Contatore dei non letti nel menu, pagina `/avvisi`,
  "segna come letti". Sono visibili a tutto il club, non agli altri club.
- **Report PDF** (Jinja2 e WeasyPrint): profilo del giocatore (sintesi, lenti con il perché,
  statistiche con barre e radar SVG, note del club) e shortlist. Solo valori e testi dell'app,
  con l'avviso sull'uso interno dei dati.
- **Area amministratore** (`org_admin` e `platform_admin`):
  - utenti del club con creazione, attivazione e reset password, che chiude le sessioni
    aperte;
  - forza delle leghe: si fissa un coefficiente (la pipeline non lo ricalcola più) o si torna
    alla stima; vale dal prossimo calcolo;
  - stato dei dati per competizione e stagione: fonte, data dell'import, partite, statistiche
    e presenze.
- Nessuna migrazione: le tabelle `saved_search` e `alert` esistevano già dalla Fase 1.

**Scelte e limiti**
- Niente inviti via email né invio degli avvisi per email: l'amministratore comunica la
  password di persona. Le email restano una fase successiva, come da specifica.
- La forza delle leghe è globale per installazione: un coefficiente vale per tutti i club.
- Gli avvisi seguono solo i nuovi ingressi nei primi 50 risultati, non i cambi di punteggio
  dei giocatori già presenti, né l'andamento rispetto alle attese (lente D) per i giocatori in
  shortlist: non richiesti dal piano, si possono aggiungere.
- Le regole under per competizione e stagione non si modificano ancora da qui: il motore non
  le usa nei punteggi (voce rimandata della Fase 3).

**Da verificare quando i dati della stagione corrente saranno completi**
- Che gli avvisi arrivino davvero sui dati reali dopo un aggiornamento: nei test si
  simula l'ingresso di un giocatore; con dati reali dipende dal ricalcolo del worker.
- I report PDF di giocatori con dati incompleti (nessun Livello, nessuna lente) e di
  giocatori con più stagioni, sui dati reali.
- Le modifiche alla forza delle leghe: effetto sui punteggi dopo il calcolo.
- L'immagine Docker con le librerie di sistema di WeasyPrint (vedi sotto).
