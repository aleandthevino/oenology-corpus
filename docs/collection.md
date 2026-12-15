# Rapporto della raccolta

Generato il 2026-12-13 (data dell'elenco più recente).

Ogni numero viene dai file del repo; il rapporto si rigenera con `uv run python -m oenocorpus.collect report`.

## Fonti

| Fonte | Elencati | Nel registro | Nel corpus | Licenza dalla pagina | Licenza dal JATS | Esclusi per licenza | Senza testo (nessun canale) | Senza corpo | Falliti | Esclusi per pertinenza | Duplicati | Altri esclusi | Non ancora tentati | Parole | MB | Data elenco |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| OENO One | 1.967 | 1.760 | 345 | 342 | 3 | 131 | 1.266 | 1 | 17 | 207 | 0 | 0 | 0 | 2.606.669 | 15,9 | 2026-12-13 |
| IVES Technical Reviews, vine and wine | sospesa: criterio di pertinenza da rivedere e metadati JATS inaffidabili (titolo e lingua), vedi docs/collection-checks.md | | | | | | | | | | | | | | | |
| Fermentation (MDPI) | 4.487 | 487 | 0 | 0 | 0 | 0 | 487 | 0 | 0 | 3.986 | 0 | 14 | 0 | 0 | 0,0 | 2026-12-13 |
| Beverages (MDPI) | 1.099 | 370 | 0 | 0 | 0 | 0 | 370 | 0 | 0 | 728 | 0 | 1 | 0 | 0 | 0,0 | 2026-12-13 |
| Europe PMC open access, enology | 1.440 | 1.431 | 1.219 | 0 | 1.219 | 203 | 0 | 4 | 5 | 0 | 0 | 9 | 0 | 8.354.675 | 53,6 | 2026-12-13 |
| **Totale** | 8.993 | 4.048 | 1.564 | 342 | 1.222 | 334 | 2.123 | 5 | 22 | 4.921 | 0 | 24 | 0 | 10.961.344 | 69,5 |  |

Query di elenco:

- OENO One: `issn:2494-1271`
- Fermentation (MDPI): `issn:2311-5637`
- Beverages (MDPI): `issn:2306-5710`
- Europe PMC open access, enology: `(TITLE_ABS:(winemaking OR oenology OR enology OR "wine fermentation" OR "grape must" OR "malolactic fermentation" OR "wine yeast" OR "wine stabilization" OR "wine fining")) AND OPEN_ACCESS:y`

## Discordanze di licenza

Casi in cui la licenza del documento e quella dell'API divergono; il dettaglio è in `sources/license-mismatches.jsonl`.

- OENO One: 0
- Fermentation (MDPI): 0
- Beverages (MDPI): 0
- Europe PMC open access, enology: 51

## Criteri e scelte

- **Filtro per Fermentation e Beverages**: entrano solo gli articoli con termini di enologia nel titolo o nell'abstract (elenco in `sources/enology-terms.txt`).
- **Criterio «sola viticoltura» per OENO One e IVES**: restano tutti gli articoli tranne quelli di sola viticoltura. Documenti in lingua diversa dall'inglese rimasti: 171.
- **Duplicati**: vale l'ordine delle fonti in `sources/collection.json`; lo stesso documento resta nella prima fonte che lo ha e nelle altre è escluso come duplicato.
- **API muta contro documento**: la licenza dichiarata da un'API non basta mai; conta quella letta dal documento (JATS) o dalla pagina dell'articolo, e se le due divergono il documento prevale (la divergenza finisce nelle discordanze).
- **Licenza dalla pagina**: quando il JATS di `crossref-xml` non ha alcun `license`, la licenza si legge dai `DC.Rights` della pagina dell'articolo. È l'unica pagina letta, e solo per la licenza; una pagina non letta lascia la licenza `unknown`. Documenti nel corpus con licenza dalla pagina: 342; dal JATS: 1.222.
- **HTML e PDF non convertiti**: se un canale risponde con HTML o PDF il documento non entra nel corpus.

## Prove su 5 documenti

### `europepmc-oa-enology`

Data 2026-12-13, seed 20261212.

| Documento | Stato | Canale | Nota |
|---|---|---|---|
| 10.3389/fmicb.2016.00215 | ok | europepmc |  |
| 10.3389/fmicb.2019.01115 | ok | europepmc |  |
| 10.3389/fmicb.2017.00995 | ok | europepmc |  |
| 10.1038/s41598-025-32560-3 | ok | europepmc |  |
| 10.1128/mra.00582-20 | ok | europepmc |  |

### `ives-technical-reviews`

Data 2026-12-13, seed 20261212.

| Documento | Stato | Canale | Nota |
|---|---|---|---|
| 10.20870/ives-tr.2022.4938 | no-channel |  | solo PDF dichiarato in Crossref: i PDF non si raccolgono; solo HTML dichiarato in Crossref: conversione non prevista in Fase 1; link Crossref di tipo non dichiarato: non seguito |
| 10.20870/ives-tr.2022.5504 | ok | crossref-xml |  |
| 10.20870/ives-tr.2022.5384 | no-channel |  | solo PDF dichiarato in Crossref: i PDF non si raccolgono; solo HTML dichiarato in Crossref: conversione non prevista in Fase 1; link Crossref di tipo non dichiarato: non seguito |
| 10.20870/ives-tr.2020.3960 | no-channel |  | solo HTML dichiarato in Crossref: conversione non prevista in Fase 1; solo PDF dichiarato in Crossref: i PDF non si raccolgono; link Crossref di tipo non dichiarato: non seguito |
| 10.20870/ives-tr.2021.4554 | no-channel |  | solo HTML dichiarato in Crossref: conversione non prevista in Fase 1; solo PDF dichiarato in Crossref: i PDF non si raccolgono; link Crossref di tipo non dichiarato: non seguito |

### `mdpi-beverages`

Data 2026-12-13, seed 20261212.

| Documento | Stato | Canale | Nota |
|---|---|---|---|
| 10.3390/beverages12080088 | no-channel |  | link Crossref di tipo non dichiarato: non seguito |
| 10.3390/beverages12110128 | no-channel |  | link Crossref di tipo non dichiarato: non seguito |
| 10.3390/beverages12090106 | no-channel |  | link Crossref di tipo non dichiarato: non seguito |
| 10.3390/beverages10040122 | no-channel |  | link Crossref di tipo non dichiarato: non seguito |
| 10.3390/beverages11030078 | no-channel |  | link Crossref di tipo non dichiarato: non seguito |

### `mdpi-fermentation`

Data 2026-12-13, seed 20261212.

| Documento | Stato | Canale | Nota |
|---|---|---|---|
| 10.3390/fermentation12050227 | no-channel |  | link Crossref di tipo non dichiarato: non seguito |
| 10.3390/fermentation12090407 | no-channel |  | link Crossref di tipo non dichiarato: non seguito |
| 10.3390/fermentation12070313 | no-channel |  | link Crossref di tipo non dichiarato: non seguito |
| 10.3390/fermentation10110570 | no-channel |  | link Crossref di tipo non dichiarato: non seguito |
| 10.3390/fermentation9080700 | no-channel |  | link Crossref di tipo non dichiarato: non seguito |

### `oeno-one`

Data 2026-12-13, seed 20261212.

| Documento | Stato | Canale | Nota |
|---|---|---|---|
| 10.20870/oeno-one.1993.27.1.1180 | no-channel |  | solo PDF dichiarato in Crossref: i PDF non si raccolgono; link Crossref di tipo non dichiarato: non seguito |
| 10.20870/oeno-one.1995.29.4.1122 | no-channel |  | solo PDF dichiarato in Crossref: i PDF non si raccolgono; link Crossref di tipo non dichiarato: non seguito |
| 10.20870/oeno-one.1994.28.2.1148 | no-channel |  | solo PDF dichiarato in Crossref: i PDF non si raccolgono; link Crossref di tipo non dichiarato: non seguito |
| 10.20870/oeno-one.1976.10.2.1641 | no-channel |  | link Crossref di tipo non dichiarato: non seguito |
| 10.20870/oeno-one.2025.59.3.9310 | ok | crossref-xml |  |

## Controlli a campione

# Controlli della raccolta

Prove e controlli a campione fatti a mano dal controller su ogni fonte. Ogni voce è marcata FATTO (con l'indirizzo aperto e l'esito) o NON VERIFICATO (con il motivo).

## OENO One

### Prova su 5 documenti (13/12/2026)

Esito A: 1 documento su 5 scaricato, con corpo e licenza ammessa. Seme 20261212, dettaglio in `docs/probes/oeno-one.json`.

| Documento | Esito | Canale | Pagina | Licenza scelta |
|---|---|---|---|---|
| 10.20870/oeno-one.1993.27.1.1180 | no-channel | nessuno (Crossref dichiara solo PDF e un link di tipo non dichiarato) | non letta | nessuna |
| 10.20870/oeno-one.1995.29.4.1122 | no-channel | nessuno (come sopra) | non letta | nessuna |
| 10.20870/oeno-one.1994.28.2.1148 | no-channel | nessuno (come sopra) | non letta | nessuna |
| 10.20870/oeno-one.1976.10.2.1641 | no-channel | nessuno (solo un link di tipo non dichiarato) | non letta | nessuna |
| 10.20870/oeno-one.2025.59.3.9310 | ok | crossref-xml | letta | CC-BY-4.0, da `DC.Rights` della pagina `https://oeno-one.eu/article/view/9310` |

Prima di questa prova due tentativi sono falliti per difetti del programma, corretti con test: Crossref rifiuta `language` nel parametro `select` (HTTP 400), e le risposte compresse lette con un limite di dimensione mandavano in errore la lettura di `robots.txt`.

### OAI-PMH (regola R1)

FATTO, 13/12/2026: lette `https://oeno-one.eu/` e `https://oeno-one.eu/about`. Nessuna delle due nomina un endpoint OAI-PMH. Nessun indirizzo è stato indovinato. Si procede senza OAI-PMH.

### Europe PMC

FATTO, 13/12/2026: la ricerca `ISSN:"2494-1271" AND IN_EPMC:y` su Europe PMC dà 0 record. Nessun articolo della rivista ha il testo completo lì sotto questo ISSN.

Ogni ricerca su Europe PMC da questa rete impiega da 23 a 61 secondi. Per questo le riviste vengono interrogate una volta per ISSN al momento dell'elenco, non una volta per documento. Limite noto: un articolo indicizzato in Europe PMC sotto un altro ISSN non viene trovato dalla sua rivista, ed entra solo dalla raccolta Europe PMC.

### Raccolta intera (13/12/2026)

1.967 articoli elencati da Crossref.

| Esito | Documenti | Nota |
|---|---:|---|
| Nel corpus | 342 | tutti CC BY 4.0; 339 con licenza letta dalla pagina dell'articolo, 3 dal JATS; altri 4 scaricati e poi tolti, vedi sotto |
| Esclusi per pertinenza | 210 | sola viticoltura; testo scaricato, non entra |
| Licenza sconosciuta | 131 | anni 2017-2021: la pagina è stata letta, ma `DC.Rights` porta solo "Copyright (c) anno autori" e nessun indirizzo di licenza |
| Senza canale | 1.266 | 1.139 senza link XML in Crossref; 93 con link XML che risponde 404; 33 con link XML su `http://`, dove `robots.txt` non è raggiungibile e quindi tutto resta vietato; 1 con soli link HTML o di tipo non dichiarato |
| Falliti | 17 | di cui 4 tolti per la guardia di pubblicazione (vedi sotto) e 13 con XML malformato alla fonte (anni 2024-2026); stesso esito dopo un secondo tentativo |
| Senza corpo | 1 | |

Un difetto emerso dai dati veri e corretto con test: 104 articoli del 2025-2026 hanno nel JATS un elemento `license` vuoto. Il programma lo contava come licenza dichiarata e non leggeva la pagina. Ora un elemento vuoto vale come nessuna licenza, e la pagina viene letta. Dopo la correzione 68 di questi sono entrati nel corpus.

I 131 con licenza sconosciuta restano fuori: nessuna licenza viene presunta dall'anno o dalla rivista.

### Controllo a campione: licenza e testo (13/12/2026)

Cinque documenti del corpus (`sample oeno-one --n 5`). Per ognuno è stata aperta la pagina dell'articolo e confrontati `DC.Rights`, il link alla licenza nel corpo della pagina e il primo paragrafo.

| Documento | Pagina aperta | Licenza sulla pagina | Primo paragrafo |
|---|---|---|---|
| 10.20870/oeno-one.2024.58.1.7148 | `https://oeno-one.eu/article/view/7148` | FATTO: by/4.0, uguale al registro | FATTO: coincide |
| 10.20870/oeno-one.2024.58.1.7827 | `https://oeno-one.eu/article/view/7827` | FATTO: by/4.0, uguale al registro | FATTO: coincide |
| 10.20870/oeno-one.2024.58.1.7700 | `https://oeno-one.eu/article/view/7700` | FATTO: by/4.0, uguale al registro | FATTO: coincide |
| 10.20870/oeno-one.2022.56.2.4908 | `https://oeno-one.eu/article/view/4908` | FATTO: by/4.0, uguale al registro | FATTO: coincide |
| 10.20870/oeno-one.2022.56.4.4898 | `https://oeno-one.eu/article/view/4898` | FATTO: by/4.0, uguale al registro | FATTO: coincide |

Il confronto del paragrafo è stato fatto cercando le prime parole del testo del corpus dentro il testo della pagina, non rileggendo il paragrafo intero.

Un difetto di conversione visto nel campione, non corretto: nel documento 4908 manca lo spazio dopo un corsivo ("Saccharomycetaceae.S. cerevisiae").

### Controllo a campione: filtro di pertinenza (regola R4, 13/12/2026)

Giudicati dal titolo, e dall'abstract per i casi dubbi.

Dieci esclusi (`sample oeno-one --n 10 --status excluded`): 0 su 10 sono di enologia. Sono tutti di viticoltura: innesti, potatura, fisiologia della vite, suolo, nematodi, uva da tavola.

Dieci ammessi (`sample oeno-one --n 10`): 2 su 10 sono di sola viticoltura, più 1 caso dubbio.

- 10.20870/oeno-one.2024.58.1.7827, sesto d'impianto dello Shiraz e radici: sola viticoltura. "Wine" compare una volta nell'abstract.
- 10.20870/oeno-one.2026.60.3.9882, zonazione termica con sensori in Borgogna: sola viticoltura. "Wine" compare due volte, in "wine industry" e "wine-growing area".
- 10.20870/oeno-one.2026.60.2.9756, comunità di batteri e funghi sull'uva nel deserto di Atacama: caso dubbio. Il campionamento è in vigneto, ma i generi descritti (Hanseniaspora, Starmerella) sono quelli della fermentazione spontanea. Contato come pertinente.

La soglia della regola R4 è 3 su 10. Con il caso dubbio contato come pertinente il filtro passa con 2 su 10; contato come viticoltura, sarebbe bocciato con 3 su 10. La decisione sul caso dubbio è del controller ed è segnalata ad Ale.

Il motivo del limite è noto: per questa rivista basta la parola "wine" una volta nell'abstract per far entrare un articolo. Due modi per stringere il filtro, da decidere: togliere `wine` e `wines` dall'elenco dei termini per OENO One e IVES, oppure chiedere un termine di enologia nel titolo.

### Documenti tolti per la guardia di pubblicazione (13/12/2026)

Quattro documenti sono stati tolti dal corpus con `sources/dropped.json`, tutti per falsi positivi della guardia di pubblicazione. La guardia non è stata né aggirata né modificata, e nessuna eccezione è stata aggiunta a `.gitleaksignore`: i quattro documenti restano nel registro come non raccolti, in attesa di una decisione di Ale.

Tre per l'elenco locale di parole riservate: una di queste compare dentro un'altra parola nel testo dell'articolo.

- 10.20870/oeno-one.2021.55.4.4805
- 10.20870/oeno-one.2022.56.3.4834
- 10.20870/oeno-one.2025.59.3.7824

Uno per gitleaks, regola `generic-api-key`: segnala come possibile chiave il nome di uno zucchero, "2-O-methyl-fucose", in un articolo sui polisaccaridi del vino.

- 10.20870/oeno-one.2025.59.1.8452

Il corpus di OENO One conta quindi 342 documenti, non 346.

### Correzione dei titoli e secondo campione del filtro (13/12/2026)

Difetto trovato sui dati veri: in 25 documenti su 342 il titolo letto dal JATS era diverso da quello di Crossref (in alcuni era la parola "Abstract", in altri aveva "OENO One" davanti), e il filtro di pertinenza giudicava su quel titolo. Corretto con test: titolo e pertinenza vengono ora dai metadati di Crossref. Dopo la ricostruzione, senza riscaricare nulla: 345 documenti nel corpus, 207 esclusi per pertinenza. Nessun titolo del corpus è più "Abstract".

Secondo campione di 10 ammessi dopo la correzione (`sample oeno-one --n 10 --seed 7`), giudicati dal solo titolo: 4 su 10 sono di sola viticoltura (10.20870/oeno-one.2024.58.2.7818, esca e clima; 2022.56.1.4727, maturità del Grenache in mezzo secolo; 2025.59.4.8350, restrizione idrica in campo; 2024.58.3.8031, scelta delle aree viticole). La soglia della regola R4 è 3: su questo campione il filtro è bocciato. Il primo campione era passato al limite.

La fonte NON è stata sospesa: la decisione è rimessa ad Ale, perché il difetto è rumore (articoli di viticoltura in più), non un problema di licenza. Misura sull'intero corpus della rivista: su 345 documenti, 211 hanno un termine di enologia nel titolo; 123 hanno, tra titolo e abstract, un termine diverso da `wine` e `wines`.

## IVES Technical Reviews

Fonte sospesa il 13/12/2026 (regola R2): è scritta in `sources/held.json` e non compare in registro, corpus ed esclusi. I file scaricati restano in locale. La sospensione si toglie solo con la risposta di Ale.

### Prova su 5 documenti (13/12/2026)

Esito A: 1 documento su 5 scaricato, con corpo e licenza ammessa. Dettaglio in `docs/probes/ives-technical-reviews.json`.

| Documento | Esito | Canale | Pagina | Licenza scelta |
|---|---|---|---|---|
| 10.20870/ives-tr.2022.4938 | no-channel | nessuno | non letta | nessuna |
| 10.20870/ives-tr.2022.5504 | ok | crossref-xml | letta | CC-BY-4.0, da `DC.Rights` della pagina dell'articolo |
| 10.20870/ives-tr.2022.5384 | no-channel | nessuno | non letta | nessuna |
| 10.20870/ives-tr.2020.3960 | no-channel | nessuno | non letta | nessuna |
| 10.20870/ives-tr.2021.4554 | no-channel | nessuno | non letta | nessuna |

OAI-PMH (regola R1): NON VERIFICATO. Il sito della rivista non è stato letto per cercare un endpoint.

### Raccolta intera (13/12/2026)

211 articoli elencati da Crossref, 136 con almeno un link XML dichiarato. Esito dello scaricamento: 118 scaricati, 90 senza canale, 3 falliti per XML malformato alla fonte. Alla costruzione: 70 nel corpus (tutti CC BY 4.0 letta dalla pagina, circa 90.000 parole), 48 esclusi per pertinenza.

### Perché è sospesa

Tre difetti, visti dal controller sui dati veri.

1. Il filtro di pertinenza è bocciato (regola R4). Tra 10 esclusi a campione almeno 3 sono di enologia o di vino: "Quantification et identification des phénomènes de transfert d'oxygène au-travers des barriques" (10.20870/ives-tr.2022.5449), "Wine labelling with the list of ingredients" (10.20870/ives-tr.2022.7160), "Varietal Distinctiveness of World's Wine Regions" (10.20870/ives-tr.2024.8055). La soglia è 2. Tra 10 ammessi a campione almeno 5 sono di sola viticoltura (cimatura, potatura, sfogliatura, gemme invernali, uso di fungicidi con NDVI). La soglia è 3.
2. La causa del punto 1 è un difetto del programma: il giudizio di pertinenza usa il titolo e l'abstract letti dal JATS al posto di quelli di Crossref, e per questa rivista il JATS è spesso sbagliato. In 7 documenti su 70 il titolo nel JATS è la parola "Abstract" (in 1 "Resumo"); nel file letto a mano, 10.20870/ives-tr.2022.5504, il campo degli autori contiene pezzi dell'abstract.
3. La lingua non è affidabile. Crossref dichiara fino a 6 link XML per articolo, uno per traduzione, senza dire la lingua; il programma prende il primo che risponde. Nel registro 26 documenti su 70 hanno lingua "und". Stimata dal testo: 39 in inglese, 16 in francese, 6 in portoghese, 5 in tedesco, 3 in spagnolo, 1 in italiano. Per alcuni articoli il titolo del registro è in una lingua e il testo in un'altra.

Il controllo a campione su licenza e primo paragrafo contro le pagine vere NON è stato fatto: la fonte è sospesa prima.

Per riaprirla servono: il giudizio di pertinenza sul titolo e sull'abstract di Crossref, la scelta della lingua (una versione per articolo, quale), e un controllo sui titoli presi dal JATS.

## Fermentation (MDPI)

### Prova su 5 documenti (13/12/2026)

Esito B: 0 documenti su 5 scaricati, tutti senza canale. Per tutti Crossref dichiara un solo link, di tipo non dichiarato, che non viene seguito. Dettaglio in `docs/probes/mdpi-fermentation.json`.

OAI-PMH (regola R1): NON VERIFICATO in questa esecuzione. La prova sui canali del 12/12 aveva trovato solo metadati.

### Raccolta intera (13/12/2026)

4.487 articoli elencati da Crossref, 4.486 con abstract. Europe PMC per ISSN: 0 con testo completo.

| Esito | Documenti |
|---|---:|
| Esclusi per pertinenza (nessun termine di enologia in titolo o abstract) | 3.986 |
| Esclusi come avvisi editoriali | 14 |
| Nel registro come solo riferimento (nessun canale ufficiale con testo) | 487 |
| Nel corpus | 0 |

### Controllo a campione (regole R3 e R4, 13/12/2026)

Dieci esclusi (`sample mdpi-fermentation --n 10 --status excluded`), giudicati dal titolo: 0 su 10 parlano di vino. Sono bioetanolo, biogas, burro, salsicce, salsa di soia, biomassa lignocellulosica.

Dodici ammessi estratti a caso dal registro, giudicati dal titolo: 10 su 12 parlano di vino d'uva; 1 di vino di mirtillo; 1 di batteri isolati da sottoprodotti di cantina, studiati per altro. Sotto la soglia di R4: il filtro passa.

Conferma del motivo "nessun canale" contro le pagine vere (regola R3): NON VERIFICATO. Le pagine degli articoli non sono state aperte in questa esecuzione; il motivo scritto viene dai metadati di Crossref (un solo link, di tipo non dichiarato).

## Beverages (MDPI)

### Prova su 5 documenti (13/12/2026)

Esito B: 0 documenti su 5 scaricati, tutti senza canale (un solo link in Crossref, di tipo non dichiarato). Dettaglio in `docs/probes/mdpi-beverages.json`.

OAI-PMH (regola R1): NON VERIFICATO in questa esecuzione.

### Raccolta intera (13/12/2026)

1.099 articoli elencati da Crossref, 1.098 con abstract. Europe PMC per ISSN: 1 articolo con testo completo (10.3390/beverages10020033, sul consumo di bevande e la salute), escluso dal filtro perché non parla di vino.

| Esito | Documenti |
|---|---:|
| Esclusi per pertinenza | 728 |
| Esclusi come avvisi editoriali | 1 |
| Nel registro come solo riferimento (nessun canale ufficiale con testo) | 370 |
| Nel corpus | 0 |

### Controllo a campione (regole R3 e R4, 13/12/2026)

Dieci esclusi (`sample mdpi-beverages --n 10 --status excluded`), giudicati dal titolo: 0 su 10 parlano di vino. Sono kombucha, succhi, kefir, dolcificanti, distillati.

Dodici ammessi estratti a caso dal registro, giudicati dal titolo: 10 su 12 parlano di vino d'uva; 2 no (mosto di platano, bevande tradizionali nigeriane). Sotto la soglia di R4: il filtro passa.

Conferma del motivo "nessun canale" contro le pagine vere (regola R3): NON VERIFICATO in questa esecuzione.

## Europe PMC

### Prova su 5 documenti (13/12/2026)

Esito A: 5 documenti su 5 `ok`, licenza CC BY 4.0 dichiarata sia dall'API sia dal JATS. Dettaglio in `docs/probes/europepmc-oa-enology.json`.

### Raccolta intera (13-15/12/2026)

- Elenco: 1.440 voci. Nel registro 1.431; 9 escluse (6 avvisi editoriali, 3 preprint).
- Il primo giro ha avuto 318 fallimenti per caduta del DNS del computer e una sospensione della macchina; i giri di ripresa del 14 e del 15 dicembre li hanno recuperati tutti. Stato finale: 1.286 testi scaricati, 145 non scaricati perché l'API dichiara una licenza NC o ND, 0 falliti.
- Nel corpus: 1.219 documenti (CC BY 4.0: 1.196; CC BY 3.0: 22; CC0: 1). 8.354.675 parole. 53.6 MB.
- Fuori dal corpus per licenza: 203 (98 CC BY-NC-ND, 48 CC BY-NC, 57 senza licenza leggibile nel documento). Senza corpo: 4.
- Duplicati con le altre fonti: 0, perché le fonti MDPI non hanno testi nel corpus e OENO One non è in Europe PMC.

### Discordanze di licenza

51, tutte dello stesso tipo: l'API dichiara CC BY 4.0, il documento non dichiara una licenza leggibile. Regola applicata: prevale il documento, quindi i 51 restano fuori dal corpus.

### Controllo a campione: licenza e testo (15/12/2026)

`sample europepmc-oa-enology --n 5`. Per ognuno, pagina dell'editore aperta da `https://doi.org/<doi>`; licenza e primo paragrafo confrontati con il registro e con il corpus.

| Documento | Licenza sulla pagina | Primo paragrafo | Esito |
|---|---|---|---|
| 10.3390/antiox15111436 | CC BY 4.0 | coincide | FATTO |
| 10.3390/foods10112815 | CC BY 4.0 | coincide | FATTO |
| 10.3390/foods10010013 | CC BY 4.0 | coincide | FATTO |
| 10.17113/ftb.60.01.22.7080 | CC BY 4.0 | coincide | FATTO |
| 10.1128/spectrum.00901-22 | pagina dell'editore 403 | coincide con il testo di Europe PMC (PMC9603993, CC BY 4.0) | FATTO su Europe PMC, NON VERIFICATO sul sito dell'editore |

Le pagine MDPI contengono anche un link a by/3.0 estraneo all'articolo; la dichiarazione di licenza dell'articolo è by/4.0.

### Pertinenza (15/12/2026)

Questa fonte non ha un filtro locale: entra tutto ciò che la ricerca di Europe PMC restituisce. Conteggio sui titoli dei 1.219 documenti nel corpus:

- 822 hanno nel titolo vino o enologia (wine, winemaking, vinification, oenolog-, enolog-, grape must, malolactic);
- 292 hanno solo lievito, fermentazione o uva;
- 105 non hanno nessuno di questi termini.

Il conteggio è sui titoli, non è un giudizio di pertinenza. Due dei 5 documenti del campione non sono di enologia (uno di cardiologia, uno su rimedi erboristici): la ricerca li prende perché citano il vino nell'abstract. INFERENZA: una parte dei 397 documenti senza vino nel titolo è rumore; quanti, non è misurato.

### Documenti tolti per la guardia di pubblicazione (15/12/2026)

La guardia ha bloccato 5 documenti, tutti falsi positivi: 4 per una parola dell'elenco locale riservato contenuta dentro un'altra parola del testo, 1 perché gitleaks legge un nome chimico come possibile chiave. Come per OENO One, nessuna eccezione aggiunta e guardia non toccata: i 5 documenti sono tolti con `sources/dropped.json`, in attesa di decisione.

- `10.3390/microorganisms13091972`
- `10.3390/molecules27196409`
- `10.3390/molecules26102837`
- `10.3390/molecules31010179`
- `10.3390/foods12050972`
