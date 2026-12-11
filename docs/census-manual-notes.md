Pagine lette il 2026-12-10. FATTO = letto sulla pagina indicata. NON VERIFICATO = pagina non raggiunta o informazione assente. I controlli su Crossref, HAL e sul campione di licenze sono salvati in `docs/census-checks.json`.

- **Normativa UE (EUR-Lex).** NON VERIFICATO per EUR-Lex: l'avviso legale di EUR-Lex (`https://eur-lex.europa.eu/content/legal-notice/legal-notice.html`) ha risposto con una pagina vuota (protezione anti-bot). FATTO per il sito della Commissione: l'avviso legale (`https://commission.europa.eu/legal-notice_en`) dice che, salvo indicazione contraria, i contenuti di proprietà dell'UE sono sotto licenza CC BY 4.0, in applicazione della decisione della Commissione del 12 dicembre 2011 sul riuso dei documenti. Esito: `eu-reuse` resta NON ammesso, anche nel codice, finché l'avviso di EUR-Lex non viene letto da una persona.
- **OIV.** NON VERIFICATO: la pagina `https://www.oiv.int/legal-notice` tratta solo la protezione dei dati personali e non dichiara alcuna licenza di riuso per Codice delle pratiche enologiche, Codex enologico e metodi di analisi. Esito: solo riferimento (nessuna licenza esplicita trovata), come previsto dalla spec.
- **MDPI.** FATTO: `https://www.mdpi.com/openaccess` dichiara che gli articoli sono pubblicati con licenza aperta e che quelli sotto CC BY si possono riusare citando la fonte. L'anno di inizio non è indicato sulla pagina: NON VERIFICATO. La licenza si controlla comunque articolo per articolo.
- **Frontiers.** FATTO: `https://www.frontiersin.org/about/open-access` dichiara che articoli, Research Topics ed ebook sono pubblicati sotto licenza CC-BY. L'anno di inizio non è indicato: NON VERIFICATO. Frontiers non è tra le fonti contate in questo censimento.
- **Archivi di tesi (HAL).** FATTO (HAL, 2026-12-10): la query `https://api.archives-ouvertes.fr/search/?q=text:(oenologie%20OR%20vinification%20OR%20winemaking)&fq=docType_s:THESE&fq=submitType_s:file&rows=0&facet=true&facet.field=licence_s&wt=json` restituisce 194 tesi con file. Per licenza (campo `licence_s`): 1 CC BY 4.0; 4 con altre licenze Creative Commons non ammesse (1 CC BY-NC-ND 4.0, 1 CC BY-NC-SA 4.0, 1 CC BY-NC 4.0, 1 CC BY-ND 4.0); 188 con la sola autorizzazione di deposito HAL (non è una licenza aperta); 1 con copyright. Esito: fonte quasi vuota per il corpus; resta fuori. DART-Europe: NON VERIFICATO.

### Controllo a campione delle licenze

FATTO (2026-12-10): per 18 documenti contati come ammessi, 3 per fonte, la licenza dichiarata dall'API è stata confrontata con quella scritta sulla pagina o nel testo XML dell'articolo. Per 15 documenti la pagina è stata letta e la licenza coincide (CC BY 4.0); per i 3 di BIO Web of Conferences la pagina non è stata raggiunta.

Come sono stati scelti. Per le riviste (OENO One, IVES Technical Reviews, BIO Web of Conferences, Fermentation, Beverages) con un campione casuale di Crossref: `/journals/{issn}/works?sample=3&filter=has-license:true`. Per Europe PMC con i primi 3 risultati della query `(TITLE_ABS:(winemaking OR "wine yeast")) AND OPEN_ACCESS:y AND LICENSE:"cc by"`: non è un campione casuale. Su 3 documenti per fonte il controllo non dimostra che tutti i documenti di quella fonte abbiano la licenza dichiarata.

Documenti letti (15 su 15 coincidono):

- OENO One: `https://doi.org/10.20870/oeno-one.2025.59.3.9320`, `https://doi.org/10.20870/oeno-one.2023.57.1.7226`, `https://doi.org/10.20870/oeno-one.2023.57.1.5365`
- IVES Technical Reviews: `https://doi.org/10.20870/ives-tr.2022.7167`, `https://doi.org/10.20870/ives-tr.2024.8369`, `https://doi.org/10.20870/ives-tr.2026.10038`
- Fermentation (MDPI): `https://doi.org/10.3390/fermentation8080374`, `https://doi.org/10.3390/fermentation8100558`, `https://doi.org/10.3390/fermentation11030111`
- Beverages (MDPI): `https://doi.org/10.3390/beverages6030057`, `https://doi.org/10.3390/beverages12070081`, `https://doi.org/10.3390/beverages11030087`
- Europe PMC: `https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13762605/fullTextXML`, `https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13208210/fullTextXML`, `https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13515970/fullTextXML`

Le pagine MDPI contengono da qualche parte anche un link a by/3.0; la dichiarazione di licenza dell'articolo è by/4.0.

Documenti non letti, NON VERIFICATO: BIO Web of Conferences, 3 pagine su 3 hanno risposto 403 (blocco anti-bot): `https://doi.org/10.1051/bioconf/20236801030`, `https://doi.org/10.1051/bioconf/202413001001`, `https://doi.org/10.1051/bioconf/202515303016`. La licenza di questa fonte poggia solo sui metadati Crossref (CC BY 4.0).

### OENO One: articoli senza licenza nei metadati

FATTO (Crossref, 2026-12-10, per anno di pubblicazione):

- Senza licenza: 1.403 articoli (query `https://api.crossref.org/journals/2494-1271/works?rows=0&filter=has-license:false&facet=published:*`). Il più vecchio è del 1967, il più recente del 2021. Dal 2010 al 2021 sono 449 (2010: 23, 2011: 24, 2012: 27, 2013: 29, 2014: 30, 2015: 24, 2016: 23, 2017: 56, 2018: 30, 2019: 54, 2020: 81, 2021: 48); gli altri 954 sono anteriori al 2010.
- Con licenza CC BY 4.0: 564 articoli (query `https://api.crossref.org/journals/2494-1271/works?rows=0&filter=has-license:true&facet=published:*`), dal 2020 al 2026 (2020: 1, 2021: 40, 2022: 98, 2023: 101, 2024: 109, 2025: 117, 2026: 98).

La licenza degli articoli senza metadati va letta sul sito della rivista, articolo per articolo, prima di poterli ammettere: NON VERIFICATO.
