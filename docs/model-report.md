# Report dei modelli

Generato il 2026-11-30 da `prospectlens backtest` sui dati: **dati reali**.
Versione del motore: `engine-0.1`. Formule in [metrics.md](metrics.md).

Validazione temporale: per ogni stagione di prova t si ricalcola tutto con le sole
stagioni fino a t e si confronta con quello che succede in t+1. Stagioni di prova: 2023.
Il report contiene solo valori aggregati, nessun nome di giocatore.

Come leggere: **AUC** 0,5 = a caso, 1 = perfetto; si confronta con un riferimento
semplice. **Brier** più basso è meglio; si confronta con il tasso medio senza modello.

## Dati

| Stagione | Categoria (livello) | Giocatori-stagione | Stagioni valide | Fonte |
|---|---|---|---|---|
| 2022 | 2 | 554 | 347 | api-football |
| 2022 | 3 | 1627 | 1088 | api-football |
| 2023 | 2 | 543 | 347 | api-football |
| 2023 | 3 | 1682 | 1073 | api-football |
| 2024 | 2 | 544 | 331 | api-football |
| 2024 | 3 | 1676 | 1003 | api-football |

## Risultati

### Salto di categoria (modello)

| Misura | Valore |
|---|---|
| Previsioni con esito | 1098 (positivi 107, tasso 9,7%) |
| AUC | 0,727 |
| AUC del riferimento (solo Livello) | 0,644 |
| Brier | 0,081 |
| Brier del tasso medio (nessun modello) | 0,088 |
| Positivi tra i primi 20 per stagione | 55,0% |

Per ruolo (AUC solo con almeno 5 esiti di ogni tipo):

| Ruolo | Righe | Positivi | AUC | AUC riferimento |
|---|---|---|---|---|
| DF | 424 | 49 | 0,734 | 0,656 |
| FW | 292 | 20 | 0,747 | 0,625 |
| MF | 382 | 38 | 0,729 | 0,637 |

Calibrazione (fasce di probabilità prevista):

| Prevista | Osservata | Righe |
|---|---|---|
| 2,5% | 2,7% | 220 |
| 4,5% | 4,6% | 219 |
| 6,7% | 6,8% | 220 |
| 9,7% | 12,3% | 219 |
| 18,0% | 22,3% | 220 |

### Lente A: punteggio e salto di categoria

| Misura | Valore |
|---|---|
| Previsioni con esito | 590 (positivi 68, tasso 11,5%) |
| AUC | 0,588 |
| AUC del riferimento (solo Livello) | 0,638 |
| Positivi tra i primi 20 per stagione | 35,0% |

Per ruolo (AUC solo con almeno 5 esiti di ogni tipo):

| Ruolo | Righe | Positivi | AUC | AUC riferimento |
|---|---|---|---|---|
| DF | 231 | 27 | 0,556 | 0,662 |
| FW | 140 | 10 | 0,642 | 0,545 |
| GK | 33 | 6 | 0,580 | 0,722 |
| MF | 186 | 25 | 0,607 | 0,643 |

### Lente A: punteggio e variazione del Livello nella stagione dopo

Correlazione di Spearman tra punteggio e variazione del Livello: **-0,432**
su 632 giocatori con due stagioni valide consecutive. Riferimento (solo Livello
basso, per la regressione alla media): 0,498.

### Lente C: probabilità a un passo di stare sopra soglia

| Misura | Valore |
|---|---|
| Previsioni con esito | 1170 (positivi 470, tasso 40,2%) |
| AUC | 0,641 |
| AUC del riferimento (percentile) | 0,658 |
| Brier | 0,226 |
| Brier del tasso medio (nessun modello) | 0,240 |
| Positivi tra i primi 20 per stagione | 80,0% |

Per ruolo (AUC solo con almeno 5 esiti di ogni tipo):

| Ruolo | Righe | Positivi | AUC | AUC riferimento |
|---|---|---|---|---|
| DF | 438 | 189 | 0,634 | 0,648 |
| FW | 275 | 104 | 0,676 | 0,707 |
| GK | 76 | 33 | 0,684 | 0,705 |
| MF | 381 | 144 | 0,615 | 0,627 |

Calibrazione (fasce di probabilità prevista):

| Prevista | Osservata | Righe |
|---|---|---|
| 20,6% | 18,8% | 234 |
| 30,3% | 40,2% | 234 |
| 37,3% | 40,6% | 234 |
| 44,9% | 41,0% | 234 |
| 57,8% | 60,3% | 234 |

### Lente B: stabilità tra stagioni

Non misurabile: 0 coppie di stagioni consecutive con punteggio (stagioni con la lente B: 0).

