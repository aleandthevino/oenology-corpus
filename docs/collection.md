# Rapporto della raccolta

Generato il 2026-12-13 (data dell'elenco più recente).

Ogni numero viene dai file del repo; il rapporto si rigenera con `uv run python -m oenocorpus.collect report`.

## Fonti

| Fonte | Elencati | Nel registro | Nel corpus | Licenza dalla pagina | Licenza dal JATS | Esclusi per licenza | Senza testo (nessun canale) | Senza corpo | Falliti | Esclusi per pertinenza | Duplicati | Altri esclusi | Non ancora tentati | Parole | MB | Data elenco |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| OENO One | 1.967 | 1.757 | 342 | 339 | 3 | 131 | 1.266 | 1 | 17 | 210 | 0 | 0 | 0 | 2.593.019 | 15,8 | 2026-12-13 |
| IVES Technical Reviews, vine and wine | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0,0 |  |
| Fermentation (MDPI) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0,0 |  |
| Beverages (MDPI) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0,0 |  |
| Europe PMC open access, enology | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0,0 |  |
| **Totale** | 1.967 | 1.757 | 342 | 339 | 3 | 131 | 1.266 | 1 | 17 | 210 | 0 | 0 | 0 | 2.593.019 | 15,8 |  |

Query di elenco:

- OENO One: `issn:2494-1271`

## Discordanze di licenza

Casi in cui la licenza del documento e quella dell'API divergono; il dettaglio è in `sources/license-mismatches.jsonl`.

- OENO One: 0
- IVES Technical Reviews, vine and wine: 0
- Fermentation (MDPI): 0
- Beverages (MDPI): 0
- Europe PMC open access, enology: 0

## Criteri e scelte

- **Filtro per Fermentation e Beverages**: entrano solo gli articoli con termini di enologia nel titolo o nell'abstract (elenco in `sources/enology-terms.txt`).
- **Criterio «sola viticoltura» per OENO One e IVES**: restano tutti gli articoli tranne quelli di sola viticoltura. Documenti in lingua diversa dall'inglese rimasti: 169.
- **Duplicati**: vale l'ordine delle fonti in `sources/collection.json`; lo stesso documento resta nella prima fonte che lo ha e nelle altre è escluso come duplicato.
- **API muta contro documento**: la licenza dichiarata da un'API non basta mai; conta quella letta dal documento (JATS) o dalla pagina dell'articolo, e se le due divergono il documento prevale (la divergenza finisce nelle discordanze).
- **Licenza dalla pagina**: quando il JATS di `crossref-xml` non ha alcun `license`, la licenza si legge dai `DC.Rights` della pagina dell'articolo. È l'unica pagina letta, e solo per la licenza; una pagina non letta lascia la licenza `unknown`. Documenti nel corpus con licenza dalla pagina: 339; dal JATS: 3.
- **HTML e PDF non convertiti**: se un canale risponde con HTML o PDF il documento non entra nel corpus.

## Prove su 5 documenti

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

Tre per l'elenco locale di parole riservate: una di queste compare dentro un'altra parola nel testo (un cognome citato in bibliografia in due casi, il nome di un fornitore di reagenti nel terzo).

- 10.20870/oeno-one.2021.55.4.4805
- 10.20870/oeno-one.2022.56.3.4834
- 10.20870/oeno-one.2025.59.3.7824

Uno per gitleaks, regola `generic-api-key`: segnala come possibile chiave il nome di uno zucchero, "2-O-methyl-fucose", in un articolo sui polisaccaridi del vino.

- 10.20870/oeno-one.2025.59.1.8452

Il corpus di OENO One conta quindi 342 documenti, non 346.
