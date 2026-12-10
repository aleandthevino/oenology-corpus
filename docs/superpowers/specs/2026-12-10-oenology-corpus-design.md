# oenology-corpus: base di conoscenza aperta sull'enologia (design)

Data: 2026-12-10. Autore: Alessandro Zanette. Stato: in attesa di revisione di Ale.

## Intento

Una base di conoscenza pubblica sull'enologia, fatta solo di materiale con licenza aperta, con due usi:

1. Alimentare l'app dei protocolli di vinificazione (progetto separato, spec a parte): ogni regola dell'app punta a uno o più fatti di questa base, e ogni fatto punta al passo esatto della sua fonte.
2. Essere un corpus riusabile per specializzare un modello linguistico sull'enologia (fine-tuning o consultazione), non per addestrarne uno da zero.

Successo significa: chiunque apra un fatto può risalire in un clic al documento e al punto da cui viene, e nessun testo nel repo è lì senza una licenza che ne permette la ridistribuzione.

## Cosa ha deciso Ale

- Repo pubblico fin da subito, su `aleandthevino/oenology-corpus`, separato da eno.news.
- Solo materiale con licenza aperta come testo completo.
- Prima raccolta: solo enologia, dalla ricezione uve all'imbottigliamento (microbiologia, chimica, pratiche, coadiuvanti, norme). La viticoltura entra con lo step 2 dell'app.
- Contenuti divisi per fase, perché l'app ha moduli indipendenti (vinificazione, pre-imbottigliamento) e ognuno deve pescare solo dal suo.

## Ambito

Dentro: registro delle fonti, corpus dei testi aperti, fatti estratti e citati, script di raccolta e controllo.

Fuori: l'app dei protocolli e le sue regole, la viticoltura, l'addestramento di un modello, i PDF delle schede tecniche dei produttori (non si ridistribuiscono), i testi completi di manuali e riviste a pagamento.

## Licenze

Nel corpus entra il testo completo solo di documenti con una di queste licenze, verificata sul documento stesso e non dedotta dalla rivista: CC BY, CC BY-SA, CC0, pubblico dominio. La normativa UE entra se la verifica delle condizioni di riuso di EUR-Lex lo conferma.

Restano fuori dal corpus, ma si registrano nel registro come "solo riferimento":

- licenze NC (non commerciale), perché la base deve restare riusabile anche per usi commerciali;
- licenze ND (nessuna opera derivata), perché la conversione di formato e l'estrazione sono discutibili;
- tutto ciò che è gratis da scaricare ma senza licenza esplicita (caso probabile: documenti OIV, da verificare);
- manuali, riviste a pagamento, schede tecniche dei produttori.

Il censimento conta anche il materiale NC e ND, così Ale può rivedere questa scelta con i numeri davanti.

Licenze del repo: codice MIT; registro e fatti CC BY 4.0; ogni documento del corpus conserva la propria licenza, scritta nel suo record.

## Struttura: tre livelli

### 1. Registro fonti (`sources/registry.jsonl`)

Una riga per documento, anche per quelli "solo riferimento". Campi:

- `source_id`: identificatore stabile (DOI normalizzato se esiste, altrimenti slug).
- `title`, `authors`, `year`, `venue`, `language`.
- `doi`, `url`: almeno uno dei due obbligatorio.
- `kind`: `paper`, `review`, `proceedings`, `regulation`, `standard`, `manufacturer_tds`, `textbook`, `thesis`.
- `license`: valore di un elenco chiuso (`CC-BY-4.0`, `CC-BY-SA-4.0`, `CC0-1.0`, `public-domain`, `eu-reuse`, `CC-BY-NC-*`, `CC-BY-ND-*`, `all-rights-reserved`, `unknown`).
- `license_evidence`: URL o passo del documento dove la licenza è dichiarata.
- `in_corpus`: vero solo se la licenza è tra quelle ammesse.
- `retrieved`: data di scaricamento.
- `sha256`: impronta del file originale scaricato.

### 2. Corpus (`corpus/`)

Il testo completo dei soli documenti con `in_corpus` vero. Un record JSON per documento, raccolti in file JSONL di al massimo 50 MB, divisi per fonte. Campi: `source_id`, `title`, `license`, `sections` (elenco ordinato di `{heading, text}`), `tables` (in Markdown), `language`. Si tolgono bibliografie, intestazioni di pagina e numeri di riga; il testo non si riformula né si riassume.

Fonti candidate, ognuna da confermare nel censimento: OENO One, IVES Technical Reviews, atti dei congressi OIV su BIO Web of Conferences, sottoinsieme open access di Europe PMC filtrato per enologia, riviste MDPI e Frontiers (Fermentation, Beverages, Foods, Frontiers in Microbiology), tesi di dottorato in archivi aperti, regolamenti UE sulle pratiche enologiche (es. 2019/934).

Raccolta: solo canali ufficiali (API di Europe PMC, OAI-PMH delle riviste, Crossref, EUR-Lex), rispetto di robots.txt, richieste limitate in frequenza. Nessun aggiramento di paywall o blocchi.

### 3. Fatti (`facts/<fase>.jsonl`)

Affermazioni singole e verificabili. Campi:

- `fact_id`.
- `statement_en`, `statement_it`: la stessa affermazione, riformulata, nelle due lingue.
- `phase`: una o più tra `grape-reception`, `pre-fermentation`, `alcoholic-fermentation`, `maceration`, `pressing`, `malolactic`, `aging`, `fining-stabilisation`, `filtration`, `bottling`.
- `wine_types`: uno o più tra `red`, `white`, `rose`, `sparkling-base`, `all`.
- `topic`: es. `nitrogen-nutrition`, `temperature`, `so2`, `yeast`, `enzymes`, `tannins`, `oxygen`, `acidity`, `protein-stability`, `tartaric-stability`, `regulation-limit`.
- `quantity` (facoltativo): `{parameter, value | min/max, unit}`.
- `conditions`: quando vale (varietà, pH, temperatura, scala della prova).
- `evidence_type`: `experimental`, `review`, `regulation`, `manufacturer_tds`, `textbook`.
- `source_id`, `locator` (sezione, tabella o pagina).
- `quote`: il passo originale, massimo 300 caratteri, solo per fonti nel corpus.
- `conflicts_with`: altri `fact_id` che dicono una cosa diversa. I fatti in conflitto si tengono entrambi; sceglie la regola dell'app, con l'approvazione di Ale.
- `verification`: `unverified`, `verified`, `rejected`.

Regole di estrazione:

- Un fatto si scrive solo leggendo la fonte. Mai a memoria.
- Da fonti protette si estrae solo il dato (valore, unità, condizioni), riformulato, con `locator` e senza `quote`, e solo se la fonte è stata letta davvero (abstract pubblico, scheda tecnica pubblicata dal produttore).
- Ogni fatto passa una seconda lettura indipendente che riapre la fonte e conferma valore, unità e condizioni. Se non coincide, il fatto diventa `rejected` e non è usabile dall'app.
- L'app può usare solo fatti `verified`.

## Controlli automatici

Girano a ogni modifica, e bloccano se falliscono:

- Ogni record rispetta lo schema.
- Nessun documento nel corpus ha una licenza fuori dall'elenco ammesso o è privo di `license_evidence`.
- Nessun DOI duplicato nel registro.
- Ogni fatto punta a un `source_id` esistente.
- Per i fatti da fonti nel corpus, la `quote` si ritrova alla lettera nel testo del documento.
- Ogni `quantity` ha un'unità di un elenco chiuso.
- Nessun file supera 50 MB.

## Fasi di lavoro e punti di controllo

**Fase 0, censimento.** Per ogni fonte candidata: quanti documenti pertinenti, con quale licenza, quante parole stimate. Risultato: un report in `docs/census.md`. Punto di controllo: Ale vede i numeri e conferma l'elenco delle fonti e la scelta su NC e ND. Qui si decide anche dove stanno i testi: se il corpus supera 1 GB, i testi vanno pubblicati come dataset su Hugging Face (serve un account di Ale) e il repo tiene registro, fatti e script.

**Fase 1, raccolta.** Scaricamento e conversione delle fonti confermate, con i controlli automatici attivi.

**Fase 2, fatti per il modulo vinificazione.** Temi, in ordine: nutrizione azotata e APA, temperature di fermentazione, SO2 alla ricezione, scelta e dose del lievito, enzimi e macerazione, rimontaggi e ossigeno, tannini, svinatura e pressatura, limiti di legge UE delle pratiche. Per rossi, bianchi, rosati e basi spumante.

**Fase 3, fatti per il modulo pre-imbottigliamento.** SO2 libera e molecolare in funzione del pH, chiarifica, stabilità proteica e tartarica, filtrazione, limiti di legge.

Le fasi 2 e 3 chiudono quando ogni tema dell'elenco ha fatti `verified` per ciascuna tipologia di vino, oppure una nota esplicita "nessuna fonte aperta trovata".

## Pubblicazione

Repo pubblico `aleandthevino/oenology-corpus`. Tutto il lavoro va su `develop`; `main` si aggiorna solo con un merge fatto dopo la revisione di Ale.

Controllo continuo su ciò che va online, a tre livelli:

- in locale, a ogni commit e a ogni push: `scripts/guard.sh` (segreti con gitleaks, indirizzi mail, percorsi personali, file `.env`, chiavi, PDF, file sopra 50 MB, firma dei commit);
- su GitHub, a ogni push e a ogni pull request: lo stesso controllo, più la scansione dei segreti e la protezione dei push di GitHub;
- prima di ogni merge in `main`: revisione di sicurezza completa.

I commit sono firmati con l'indirizzo noreply di GitHub, così nessun indirizzo personale finisce nella storia pubblica.

## Rischi

- Il materiale aperto potrebbe coprire male alcuni temi pratici (dosi d'uso, gestione di cantina), che stanno soprattutto in manuali e schede dei produttori. In quel caso i fatti vengono da fonti "solo riferimento" e il corpus resta più sottile su quei temi.
- La licenza dichiarata dalla rivista può non valere per ogni articolo (figure di terzi, articoli vecchi). Per questo la verifica è per documento.
- L'estrazione automatica può leggere male tabelle e unità. Per questo c'è la seconda lettura e il controllo della citazione alla lettera.
