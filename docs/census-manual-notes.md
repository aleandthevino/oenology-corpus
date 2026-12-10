Pagine lette il 2026-12-10. FATTO = letto sulla pagina indicata. NON VERIFICATO = pagina non raggiunta o informazione assente.

- **Normativa UE (EUR-Lex).** NON VERIFICATO per EUR-Lex: l'avviso legale di EUR-Lex (`https://eur-lex.europa.eu/content/legal-notice/legal-notice.html`) ha risposto con una pagina vuota (protezione anti-bot). FATTO per il sito della Commissione: l'avviso legale (`https://commission.europa.eu/legal-notice_en`) dice che, salvo indicazione contraria, i contenuti di proprietà dell'UE sono sotto licenza CC BY 4.0, in applicazione della decisione della Commissione del 12 dicembre 2011 sul riuso dei documenti. Esito: `eu-reuse` resta NON ammesso finché l'avviso di EUR-Lex non viene letto da una persona.
- **OIV.** NON VERIFICATO: la pagina `https://www.oiv.int/legal-notice` tratta solo la protezione dei dati personali e non dichiara alcuna licenza di riuso per Codice delle pratiche enologiche, Codex enologico e metodi di analisi. Esito: solo riferimento (nessuna licenza esplicita trovata), come previsto dalla spec.
- **MDPI.** FATTO: `https://www.mdpi.com/openaccess` dichiara che gli articoli sono pubblicati con licenza aperta e che quelli sotto CC BY si possono riusare citando la fonte. L'anno di inizio non è indicato sulla pagina: NON VERIFICATO. La licenza si controlla comunque articolo per articolo.
- **Frontiers.** FATTO: `https://www.frontiersin.org/about/open-access` dichiara che articoli, Research Topics ed ebook sono pubblicati sotto licenza CC-BY. L'anno di inizio non è indicato: NON VERIFICATO. Frontiers non è tra le fonti contate in questo censimento.
- **Archivi di tesi (HAL).** FATTO: l'API di HAL (`https://api.archives-ouvertes.fr/search/`) ha un campo `licence_s` filtrabile. Interrogazione di prova (tesi con file, testo che contiene oenologie, vinification o winemaking): 194 tesi, di cui 1 CC BY 4.0, 4 con altre licenze Creative Commons (NC o ND), 188 con la sola autorizzazione di deposito HAL (non è una licenza aperta) e 1 con copyright. Esito: fonte quasi vuota per il corpus; resta fuori. DART-Europe: NON VERIFICATO.

### Controllo a campione delle licenze

Per ogni fonte, 3 documenti contati come ammessi, scelti a caso; licenza dichiarata dall'API confrontata con quella scritta sulla pagina o nel testo dell'articolo.

- **OENO One, IVES Technical Reviews, Fermentation, Beverages, Europe PMC:** FATTO, 15 documenti su 15 coincidono (CC BY 4.0).
- **BIO Web of Conferences:** NON VERIFICATO, 3 pagine su 3 hanno risposto 403 (blocco anti-bot). La licenza di questa fonte poggia solo sui metadati Crossref.

### OENO One: articoli senza licenza nei metadati

FATTO (Crossref, 2026-12-10): i 1.403 articoli contati come "ignoto" non hanno alcuna licenza nei metadati e sono quasi tutti pubblicati tra il 1967 e il 2021; i 564 con licenza CC BY 4.0 sono dal 2020 in poi. La licenza degli articoli più vecchi va letta sul sito della rivista, articolo per articolo, prima di poterli ammettere: NON VERIFICATO.
