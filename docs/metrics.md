# Motore delle metriche

Come ProspectLens trasforma le statistiche grezze in Livello, Indice talento e punteggi
delle tre lenti. Codice in `backend/prospectlens/engine/`, parametri in
`config/sports/football.yaml` (sezioni `metrics`, `thresholds`, `age_curves`,
`league_strength_defaults`, `goals`, `engine`). Nessun nome di metrica è scritto nel
codice: per un altro sport basta un altro file YAML.

Notazione: una *riga* è un giocatore in una squadra, competizione (girone) e stagione.
Un *gruppo* è l'insieme delle righe con stessa competizione, stagione e macro-ruolo.
La *popolazione di riferimento* di un gruppo sono le righe con almeno
`min_minutes_sample` minuti (default 450).

## 1. Per 90 minuti e shrinkage

Per ogni metrica `per90` applicabile al ruolo e disponibile nella competizione:

```
grezzo  = totale / (minuti / 90)
media   = Σ totale / Σ (minuti / 90)            sulla popolazione di riferimento
stima   = (totale + K × media) / (minuti / 90 + K)
```

K è `shrinkage_k` della metrica (default `default_shrinkage_k` = 10, in partite intere).
Con pochi minuti la stima resta vicina alla media del ruolo nella lega; con molti minuti
coincide quasi con il dato grezzo. Si mostrano sempre entrambi.

Per le metriche `ratio` (es. precisione passaggi) K è in tentativi:
`stima = (riusciti + K × media) / (tentati + K)`.

Sotto `min_minutes_sample` il giocatore resta visibile ma l'affidabilità è bassa.

Un dato diverso da 0 in meno dell'1% delle righe di una competizione e stagione (con
almeno 30 righe) è considerato non rilevato dal fornitore e trattato come mancante.
Esempio: gli assist della Serie C su API-Football, 0 per tutti tranne un caso isolato.

**Minuti e partite della squadra** si contano sulla sola stagione regolare (partite con
giornata). Se le statistiche dei giocatori includono i playoff, il totale della squadra
sale fino a quanto giocato dai suoi giocatori, così quote minuti e presenze non superano 1.

## 2. Percentili e Livello nella lega

- **Percentile** di una metrica: posizione della stima nel gruppo (0-100, ranghi medi per
  i pareggi), con il segno della metrica (per le ammonizioni, meno è meglio).
- **z-score** della metrica nel gruppo (media 0, deviazione standard 1 sulla popolazione di
  riferimento).
- **Livello nella lega** (`z_within`): media pesata (`weight` della metrica) degli z-score
  disponibili, poi ristandardizzata nel gruppo. Se le metriche disponibili sono meno di
  `min_metrics_for_level` (default 2) il Livello non viene calcolato. Esempio: un
  portiere con le sole statistiche base ha una sola metrica, le ammonizioni.

### Portieri

Nelle serie minori il fornitore non dà parate, tiri subiti o gol subiti dei portieri:
solo minuti, presenze e cartellini (verificato sulla Serie C, novembre 2026). Per i
portieri il motore usa:

| Metrica | Da dove | Tipo di segnale |
|---|---|---|
| Gol subiti in campo per 90 | formazioni, cambi ed eventi: gol avversari tra ingresso e uscita | prestazione (dipende molto dalla difesa) |
| Titolarità | minuti / minuti della squadra (dai risultati) | uso da parte dell'allenatore |
| Gol evitati per 90 | solo da CSV (es. Wyscout, gol attesi contro − gol subiti) | prestazione |
| Parate per 90 | statistiche avanzate (Serie A e B) | prestazione |
| Ammonizioni | statistiche base | disciplina |

Ogni metrica ha un tipo di segnale (`signal` nel YAML). **Se il Livello di un giocatore
contiene meno di `min_performance_metrics` metriche di prestazione (default 2),
l'affidabilità è bassa.** Due casi tipici: un portiere di Serie C senza dettaglio delle
partite (nessuna metrica di prestazione) e un giocatore di movimento di Serie C sul piano
Free, che ha solo i gol. `data_used` elenca le metriche usate (`level_metrics`). Per valutare davvero un portiere di serie
minore servono il dettaglio delle partite (gol subiti in campo) o un export CSV con i
gol evitati.

## 3. Forza delle competizioni

Ogni competizione/girone ha un coefficiente `off` in unità di Livello. Per ogni giocatore
che passa dalla competizione c0 (stagione t) alla c1 (stagione t+1):

```
off[c1] − off[c0] ≈ z_within(t) − z_within(t+1) + crescita_attesa(età, ruolo)
```

Si risolve ai minimi quadrati pesati (peso = minuti minimi tra le due stagioni / 900),
aggiungendo per ogni competizione un'equazione-prior `off[c] = default(livello)` con
peso `league_strength_prior_weight`. Il prior fissa la scala (Serie B = 0) e copre i
gironi senza passaggi. I coefficienti fissati dall'amministratore (`source = admin`)
non vengono ricalcolati.

**Livello** = `z_within + off[competizione]`, confrontabile tra leghe e stagioni. Se un
giocatore gioca in più competizioni nella stessa stagione, conta la media pesata per i
minuti.

*Limite noto:* chi sale di categoria spesso ha avuto una stagione sopra il suo vero
valore (regressione verso la media). Così il divario tra leghe può risultare un po'
sovrastimato.

## 4. Età, curve d'età, regole under

- **Curva d'età** per macro-ruolo: quadratica `Livello ~ età + età²` pesata per minuti
  sulle stagioni valide. Sotto `age_curve_min_rows` (default 100) si usa la curva di
  default del YAML (`age_curves`), centrata sulla media del ruolo. Ne derivano il
  *livello atteso* e la *crescita attesa* (derivata) per età e ruolo.
- **Indice talento** (0-100): percentile, tra le stagioni valide dello stesso macro-ruolo
  e stagione, del residuo `Livello − livello atteso per l'età`. Indica il talento per
  l'età. Il **Livello** resta separato (decisione della domanda 9 del piano).
- **Età relativa**: età meno età media del macro-ruolo nella competizione e stagione.
- **Quota minuti rispetto ai coetanei** (regole under): `quota = minuti / minuti della
  squadra`; `quota / mediana delle quote dei nati nello stesso anno, nella stessa
  competizione e stagione`. Un under che gioca perché il regolamento lo impone viene
  confrontato con gli altri under, non con tutta la rosa.
- **Precocità** (18-21 anni): percentile della quota minuti tra i nati nello stesso anno
  in tutte le competizioni della stagione.

## 5. Lente A — Crescita rapida (salto di categoria)

**Punteggio** = percentile, nel ruolo e nella stagione, della probabilità che la stagione
dopo il giocatore giochi in una categoria superiore **con un'altra squadra** (modello nella
sezione 9). Intervallo 5-95% dal bootstrap sui giocatori, convertito con la stessa scala.
Si usa il percentile perché i salti sono rari (circa il 5% dei giocatori): una
probabilità del 15% è già tra le più alte. La probabilità resta tra i componenti
(`promotion_prob`).

Perché non la pendenza del Livello (definizione della Fase 3). Sui dati reali 2022-2025:

- la pendenza ha correlazione −0,43 con la variazione del Livello della stagione dopo;
- in Serie C le variazioni del Livello tra stagioni sono quasi tutto rumore (correlazione
  tra variazioni consecutive −0,46; con rumore puro sarebbe −0,5);
- chi è "salito" di recente tende a tornare indietro.

Dettagli in [model-report.md](model-report.md). La pendenza, la crescita oltre l'atteso e
il salto di contesto restano tra i componenti come descrizione del percorso:

1. pendenza del Livello sugli anni (minimi quadrati pesati per minuti, almeno
   `min_valid_seasons` stagioni valide), con shrinkage verso la crescita attesa per età e
   ruolo;
2. **crescita oltre l'atteso** = pendenza stimata − crescita attesa;
3. **salto di contesto**: aumenti del coefficiente di lega tra stagioni in cui il Livello
   non cala.

Stato *non disponibile* quando:
- la categoria superiore non è nei dati;
- il Livello non ha metriche di prestazione;
- i dati non bastano per stimare il modello.

Affidabilità: media con una stagione valida, bassa sotto. Non dipende dall'affidabilità del
Livello: è un modello verificato dal backtest, che usa il Livello come una variabile tra
le altre.

## 6. Lente B — Impatto sui risultati

Disponibile solo se la competizione ha formazioni, cambi ed eventi; altrimenti *non
disponibile*. Ogni partita è divisa in **segmenti** tra un cambio e l'altro.

- **On/off differenza reti per 90** = (gol fatti − subiti per 90 con il giocatore in
  campo) − (lo stesso senza di lui, nelle partite della sua squadra).
- **On/off punti a partita**: punti pesati per la quota di minuti giocata in ogni
  partita, contro quelli pesati per la quota non giocata.
- **Shrinkage** degli on/off verso 0: `× h / (h + K)`, con `h = n_on·n_off / (n_on + n_off)`
  in partite intere e K = `onoff_shrinkage_k`.
- **Impatto corretto (ridge)**, per squadra e stagione: per ogni segmento,
  `differenza reti per 90 ~ Σ compagni in campo + forza avversario + casa`, pesato per la
  durata, con penalità `ridge_alpha`. Il coefficiente del giocatore è il suo effetto al
  netto dei compagni. La forza dell'avversario è la sua differenza reti media nella
  stagione. Intervallo 5-95% con `bootstrap` ricampionamenti delle partite.
- **Decisività**: per ogni gol, punti che la squadra avrebbe perso senza quel gol (1-0 → 2,
  2-2 → 1, 3-0 → 0); l'assist vale `assist_weight` volte tanto.
- **Punteggio**: percentile dell'impatto corretto (macro-ruolo, stagione). Accanto si
  mostra la posizione dentro la squadra (`rank_in_team`), che è il confronto più affidabile.

Affidabilità: bassa sotto `valid_season_minutes` in campo o `min_off_minutes` fuori;
media sopra; alta con il doppio dei minuti in campo e il triplo di quelli fuori. È la
lente più rumorosa: la stabilità tra stagioni sarà misurata nella Fase 6.

## 7. Lente C — Longevità

Soglie dal YAML: medio = 50° percentile del Livello nel macro-ruolo e stagione (tutte le
leghe), alto = 70°. Una stagione conta "sopra soglia" se è valida e sopra il 50°.

- **Stagioni consecutive sopra soglia** (anche sopra il 70°); una stagione mancante
  interrompe la serie.
- **Costanza**: deviazione standard del Livello tra le stagioni valide.
- **Disponibilità**: media di presenze / partite della squadra (proxy degli infortuni).
- **Probabilità di restare sopra soglia** nelle prossime N stagioni (`horizon_seasons`,
  default 3): regressione logistica a tempo discreto. Ogni riga (giocatore, stagione t)
  predice se in t+1 sarà sopra soglia, da età, età², percentile, sopra soglia ora,
  serie, costanza, disponibilità, ruolo. La probabilità su N stagioni è il prodotto dei
  passi, aggiornando età e serie. **Censura:** se il giocatore non compare in t+1 la riga
  è esclusa dall'addestramento, non conta né come successo né come fallimento. Lo stesso
  vale per l'ultima stagione disponibile. Se invece compare con pochi minuti, conta come
  "non sopra soglia".
- **Punteggio** = 100 × probabilità; intervallo 5-95% con bootstrap sui giocatori.

Affidabilità: bassa con meno di 3 stagioni osservate, media con 3, alta con 4 o più e
disponibilità ≥ 70%. Accanto al punteggio si mostra sempre il numero di stagioni osservate.

*Limiti noti:* chi esce dai dati spesso è sceso di categoria, quindi l'esclusione può
gonfiare le probabilità. In questa fase il modello si addestra su tutte le stagioni
disponibili; la validazione temporale (addestra sul passato, verifica sul futuro)
arriva nella Fase 6.

## 7b. Lente D — Dopo il salto

Giocatori acquistati da una squadra di categoria superiore: dalla Serie C alla B o alla A, o
dalla B alla A (`engine.jump.eligible_from_levels`). C'è un salto tra due stagioni
consecutive t e t+1 quando la competizione principale sale di categoria e **la squadra è
diversa**. Chi sale con la propria squadra promossa non conta. Codice in `engine/jump.py`.

- **Attesa**: mantenere l'Indice talento, cioè lo scarto tra Livello e Livello atteso per
  l'età (`talent_resid`) della stagione prima del salto. Il Livello è già corretto per la
  forza della lega, quindi il confronto vale anche dopo il cambio di categoria.
- **Scarto** per ogni stagione dopo il salto, fino al salto successivo:
  `scarto = talent_resid(stagione) − talent_resid(t)`. Positivo = meglio delle attese.
- **Verdetto**: "sopra le attese" (scarto ≥ `tolerance`, default 0,5), "sotto le attese"
  (≤ −0,5), "in linea", oppure "minuti insufficienti" (sotto 450 minuti). Anche quest'ultimo
  è un segnale: acquistato ma poco usato.
- **Punteggio** (0-100): percentile dello scarto tra i giocatori con un salto, stesso ruolo
  e stagione.
- **Andamento**: per ogni stagione dal salto in poi, il Livello e il Livello atteso
  (atteso per l'età + scarto di prima del salto). Nel profilo è un grafico.
- **Tipo di trasferimento** (prestito, acquisto, svincolato), se nei dati: dai trasferimenti
  di API-Football (`:transfers` nel piano) e dai profili di Highlightly.

Affidabilità: media con una stagione valida nella nuova categoria, bassa sotto; mai sopra
quella del Livello della stessa stagione.

## 8. Affidabilità e dati usati

L'affidabilità della lente C non supera mai quella del Livello della stessa stagione,
perché si calcola sul Livello. Le lenti A (modello verificato dal backtest) e B (risultati
della squadra) hanno regole proprie.

Ogni punteggio salva `reliability` (alta, media, bassa) e `data_used`: tipi di dato della
competizione, numero di metriche nel Livello, fonte, data dell'import, minuti. L'interfaccia
mostra sempre entrambi.

## 9. Salto di categoria

Probabilità che la stagione dopo il giocatore giochi, come competizione principale, in
una categoria superiore con un'altra squadra. È il punteggio della lente A. Codice in
`engine/promotion.py`, parametri in `engine.promotion`.

- **Etichetta** della riga (giocatore, stagione t): 1 se in t+1 la competizione principale
  è di categoria superiore e la squadra è diversa, 0 se è la stessa categoria o inferiore.
  La riga è esclusa:
  - se il giocatore sale con la propria squadra promossa (nei dati reali sono 4 salti su
    10, e dipendono dalla squadra);
  - se in t+1 il giocatore non compare nei dati;
  - se nei dati di t+1 non c'è una categoria superiore alla sua.
- **Modello**: regressione logistica (L2, `regularization_c`, variabili standardizzate,
  valori mancanti sostituiti dalla mediana). Variabili:
  - età ed età²;
  - Livello, percentile e Indice talento;
  - quota minuti e stagione valida;
  - categoria e ruolo;
  - punti a partita e posizione in classifica della squadra;
  - in prestito (ultimo trasferimento prima di fine gennaio della stagione). Vuoto se non
    abbiamo trasferimenti per il giocatore: si sostituisce con la mediana, non con 0.

  Servono almeno `min_train_rows` righe e `min_positives` salti. Un gradient boosting
  provato sugli stessi dati non ha fatto meglio.
- **Dove si mostra**: solo dove la categoria superiore è nei dati e il Livello contiene
  almeno una metrica di prestazione. Ai portieri di Serie C, che hanno solo minuti e
  cartellini, non si mostra: il backtest dice che lì il modello non batte il solo Livello.

*Limite noto:* chi esce dai dati (es. scende in Serie D, non importata) è escluso; così il
tasso di salto osservato può risultare un po' più alto di quello vero.

## 10. Backtest

`prospectlens backtest` (o `make model-report` sui dati reali) esegue una validazione
temporale. Per ogni stagione t che ha una stagione successiva ricalcola tutto con le sole
stagioni fino a t e confronta le previsioni con quello che è successo in t+1:

- salto di categoria e lente A: AUC rispetto al solo Livello; per il modello anche Brier e
  calibrazione;
- lente A: correlazione di Spearman con la variazione del Livello;
- lente C: probabilità a un passo di stare sopra soglia, rispetto al percentile attuale;
- lente B: correlazione dei punteggi tra stagioni consecutive (stabilità).

Il risultato è in [model-report.md](model-report.md), con soli valori aggregati.

## Esecuzione

```sh
docker compose exec api prospectlens compute   # manuale
```

Il calcolo parte anche alla fine di `seed`, `import-api` e `import-csv`. Il container
`worker` lo esegue ogni giorno all'ora `PIPELINE_HOUR` (UTC, default 5). Sui dati demo
(5 stagioni, circa 19.000 giocatori-stagione) richiede circa 2 minuti.
