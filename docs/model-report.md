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

### Lente A: salto di categoria cambiando squadra

| Misura | Valore |
|---|---|
| Previsioni con esito | 1050 (positivi 59, tasso 5,6%) |
| AUC | 0,799 |
| AUC del riferimento (solo Livello) | 0,635 |
| Brier | 0,049 |
| Brier del tasso medio (nessun modello) | 0,053 |
| Positivi tra i primi 20 per stagione | 25,0% |

Per ruolo (AUC solo con almeno 5 esiti di ogni tipo):

| Ruolo | Righe | Positivi | AUC | AUC riferimento |
|---|---|---|---|---|
| DF | 405 | 30 | 0,814 | 0,660 |
| FW | 282 | 10 | 0,842 | 0,628 |
| MF | 363 | 19 | 0,777 | 0,598 |

Calibrazione (fasce di probabilità prevista):

| Prevista | Osservata | Righe |
|---|---|---|
| 0,4% | 0,5% | 210 |
| 1,4% | 1,0% | 210 |
| 3,2% | 3,3% | 210 |
| 6,3% | 8,6% | 210 |
| 15,0% | 14,8% | 210 |

Salti di categoria osservati: 127 cambiando squadra, 90 con la propria squadra promossa (esclusi:
dipendono dalla squadra, non dal giocatore).

### Pendenza del Livello (solo descrittiva)

Perché la lente A non usa la pendenza del Livello: correlazione tra pendenza fino a t
e variazione del Livello da t a t+1.

Correlazione di Spearman tra pendenza e variazione del Livello: **-0,432**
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

