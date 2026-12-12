# oenology-corpus: raccolta del corpus (Fase 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Scaricare e convertire nel corpus il testo completo dei documenti aperti e pertinenti di cinque fonti, con registro, esclusi, discordanze di licenza e un rapporto (`docs/collection.md`) i cui numeri vengono tutti da file del repo.

**Architecture:** Nuovo sottopacchetto `oenocorpus.collect` in due tempi. `fetch` (con rete, ripartibile) elenca i documenti di una fonte da Crossref o Europe PMC, applica i filtri decidibili sui metadati e scarica il JATS da canali ufficiali in `raw/` (ignorato da git), più, per i soli documenti del canale `crossref-xml` il cui JATS non ha alcun elemento `license`, la pagina dell'articolo da cui si legge la licenza (`DC.Rights`), annotando ogni esito in un registro di stato su disco. `build` (senza rete, deterministico) rilegge `raw/` e rigenera registro, corpus a frammenti da al massimo 50 MB, esclusi e discordanze; `report` scrive il rapporto dai soli file versionati. Lo strato HTTP resta quello del censimento (`oenocorpus.census.http`), irrobustito nel Task 1.

**Tech Stack:** Python >= 3.11, `uv`, `jsonschema`, `httpx`, `defusedxml` (nuova dipendenza: lettura sicura dell'XML remoto), `pytest`, `respx`, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-10-oenology-corpus-design.md`

**Piano precedente:** `docs/superpowers/plans/2026-12-10-fondamenta-e-censimento.md` (Fase 0, eseguito).

**Decisioni di Ale del 2026-12-12 (vincolanti):** fonti della raccolta OENO One, IVES Technical Reviews, Fermentation (MDPI), Beverages (MDPI), Europe PMC open access con la query del censimento; BIO Web of Conferences fuori. NC e ND fuori dal corpus, registrati con `in_corpus` falso. Testi nel repo, JSONL sotto `corpus/`, file di al massimo 50 MB, niente Hugging Face. `eu-reuse` resta non ammesso. Tutto su `develop`.

**Fuori da questo piano:** Fase 2 e 3 (fatti); conversione da HTML o PDF (vedi Task 12: le fonti che offrono solo HTML o PDF restano "testo non raccolto" con il motivo); rigenerazione di `docs/census.md`, che resta com'e'.

## Global Constraints

- Commit con l'identità impostata nel config locale del repo (nome dell'autore e indirizzo noreply di GitHub). `scripts/guard.sh` rifiuta ogni altra firma.
- Tutto il lavoro va su `develop`, con push su `develop` a ogni task concluso. Mai push o merge su `main`: lo fa Ale dopo la revisione.
- `scripts/guard.sh` deve passare prima di ogni commit e push (gli hook in `.githooks/` lo eseguono da soli; mai `--no-verify`).
- Licenze ammesse nel corpus (codice attuale, `ADMISSIBLE` in `src/oenocorpus/licenses.py`): `CC-BY-4.0`, `CC-BY-3.0`, `CC-BY-SA-4.0`, `CC0-1.0`, `public-domain`. `eu-reuse` è un valore valido ma NON ammesso. Tutte le altre: solo riferimento.
- Elenco chiuso completo dei valori di `license`: i cinque ammessi più `eu-reuse`, `CC-BY-NC-4.0`, `CC-BY-NC-SA-4.0`, `CC-BY-NC-ND-4.0`, `CC-BY-ND-4.0`, `all-rights-reserved`, `unknown`. Nessun valore nuovo in questa fase.
- Raccolta solo da canali ufficiali (API REST di Crossref ed Europe PMC; link dichiarati nei metadati Crossref, con rispetto di `robots.txt`; per la sola licenza, la pagina dell'articolo indicata da `resource.primary.URL` del record Crossref, con rispetto di `robots.txt`), massimo 5 richieste al secondo per servizio (per host), `User-Agent: oenocorpus-collect (mailto:$OENOCORPUS_MAILTO)` per la raccolta e `oenocorpus-census (mailto:$OENOCORPUS_MAILTO)` per il censimento. L'indirizzo sta solo nella variabile d'ambiente e solo nell'intestazione `User-Agent`: mai nei parametri delle URL, nei log, nei file scritti.
- Nessun aggiramento di blocchi: una risposta 401 o 403 da un sito di rivista chiude quel canale per quel documento; non si cambia `User-Agent`, non si riprova da altri indirizzi, non si leggono pagine HTML al posto dell'API per il TESTO.
- Unica lettura di pagina ammessa, solo per la licenza (prove sui canali del 12/12/2026, `.superpowers/sdd/2026-12-12-raccolta-corpus/prove-canali.md`): per un documento preso dal canale `crossref-xml` il cui JATS non ha alcun elemento `license` in `article-meta/permissions`, si legge una volta la pagina dell'articolo (`resource.primary.URL` di Crossref) e se ne prendono i soli `<meta name="DC.Rights">` il cui valore è un URL di licenza. Una sola richiesta per documento, `robots.txt` rispettato, pagina salvata in `raw/pages/` con la sua impronta. Pagina non leggibile (401/403, robots, nessun `DC.Rights` con URL di licenza): licenza del documento `unknown`, documento fuori. La sola licenza dichiarata da Crossref o da Europe PMC non basta mai ad ammettere un testo.
- Il JATS si legge confrontando il nome locale degli elementi (con e senza namespace predefinito, come in IVES `xmlns="http://jats.nlm.nih.gov"`); gli attributi `xlink:href` si cercano per namespace (`{http://www.w3.org/1999/xlink}href`), mai per prefisso (IVES usa `ns2`); `language` viene da `xml:lang` della radice quando c'è.
- Nessun file sopra 50 MB (`MAX_BYTES = 50 * 1024 * 1024` in `src/oenocorpus/validate.py`).
- Nessun numero nel rapporto che non venga da un file del repo: registro, corpus, esclusi, discordanze, `sources/listings.json`, `docs/probes/*.json`.
- Nessuna chiamata di rete nei test: `respx` e file in `tests/fixtures/`. Gli XML JATS di prova sono scritti a mano, brevi, senza testo copiato da articoli reali.
- Nel repo nessun indirizzo mail reale (nei test solo `@example.com`), nessun percorso assoluto personale, nessun nome di azienda o di repo privato.
- Codice MIT (`LICENSE`), dati CC BY 4.0 (`LICENSE-DATA`); ogni documento del corpus conserva la propria licenza.

## File nuovi e loro ruolo

| File | Ruolo |
|---|---|
| `src/oenocorpus/xmlsafe.py` | Lettura sicura e limitata dell'XML (Task 1) |
| `src/oenocorpus/census/candidates.py` | Lettura controllata di `sources/candidates.json` (Task 2) |
| `src/oenocorpus/collect/config.py` | Fonti della raccolta (`sources/collection.json`) (Task 7) |
| `src/oenocorpus/collect/relevance.py` | Filtro di pertinenza, avvisi editoriali, preprint (Task 7) |
| `src/oenocorpus/collect/doclicense.py` | Licenza letta dal documento (JATS o `DC.Rights` della pagina) e decisione documento/API (Task 6) |
| `src/oenocorpus/collect/tables.py` | Tabella JATS → Markdown (Task 8) |
| `src/oenocorpus/collect/jats.py` | JATS → titolo, abstract, sezioni (Task 9) |
| `src/oenocorpus/collect/listing.py` | Elenchi dei documenti da Crossref ed Europe PMC (Task 10) |
| `src/oenocorpus/collect/store.py` | File grezzi, scrittura atomica, stato su disco (Task 11) |
| `src/oenocorpus/collect/fetch.py` | Reperimento del testo completo per canale (Task 12) |
| `src/oenocorpus/collect/build.py`, `shards.py` | Registro, corpus a frammenti, esclusi, discordanze (Task 13) |
| `src/oenocorpus/collect/report.py` | `docs/collection.md` (Task 14) |
| `src/oenocorpus/collect/__main__.py` | CLI `probe`, `fetch`, `build`, `report`, `sample` (Task 15) |
| `src/oenocorpus/collect/oai.py` | Canale OAI-PMH, solo se una prova lo trova (Task 22, condizionale) |
| `sources/dropped.json`, `sources/held.json` | Documenti tolti a mano e fonti sospese, letti da `build` (Task 13) |
| `sources/collection.json`, `sources/enology-terms.txt` | Fonti e termini (Task 7) |
| `sources/excluded.jsonl`, `sources/license-mismatches.jsonl`, `sources/listings.json` | Prodotti da `build` (Task 13) |
| `docs/probes/<collection>.json`, `docs/collection-checks.md`, `docs/collection.md` | Prove, controlli a campione, rapporto (Task 14-21) |

Struttura di `raw/` (ignorata da git, già in `.gitignore`): `raw/listing/<collection>.json` (elenco completo), `raw/docs/<chiave>.xml` (file originali), `raw/pages/<chiave>.html` (pagine dell'articolo lette per la sola licenza, Task 12), `raw/state/<collection>.jsonl` (esiti), `raw/logs/<collection>.log` (esecuzioni in background).

## Dove finisce ogni documento

Ogni documento elencato da una fonte finisce in esattamente uno di questi posti, così le colonne del rapporto si sommano:

| Esito | Dove | `in_corpus` | `text_status` |
|---|---|---|---|
| Testo raccolto, licenza ammessa | registro + `corpus/<collection>/` | vero | `collected` |
| Licenza non ammessa (NC, ND, ignota, pagina dell'articolo non leggibile quando serve, discordanza che porta a una non ammessa) | registro | falso | `license` |
| Nessun canale ufficiale con testo leggibile da macchina (solo HTML, solo PDF, 403, assente) | registro | falso | `no-channel` |
| JATS senza corpo | registro | falso | `no-body` |
| Errore (rete esaurita, XML malformato o troppo grande, record oltre 50 MB) | registro | falso | `failed` |
| Non pertinente, preprint, avviso editoriale, tipo non articolo | `sources/excluded.jsonl` | — | — |
| Stesso DOI o PMCID già presente da una fonte precedente | `sources/excluded.jsonl` (codice `duplicate`) | — | — |

I non pertinenti NON entrano nel registro: il registro è di enologia, e un articolo sul kimchi non è una fonte, nemmeno "solo riferimento". `elencati = registro + esclusi + non ancora tentati`; a raccolta finita "non ancora tentati" deve essere 0.

## Review Focus

1. **Licenza discordante.** Europe PMC dice `cc by` (senza versione), il JATS dice `by/3.0`: vale il documento, nessuna discordanza. Crossref dice `by/4.0`, il JATS dice `by-nc/4.0`: vale `CC-BY-NC-4.0`, riga in `sources/license-mismatches.jsonl`, `in_corpus` falso. JATS di Europe PMC con un `license` in prosa senza versione e Crossref `by/4.0`: `unknown`, fuori, con discordanza. JATS da `crossref-xml` senza alcun elemento `license` (tutti gli XML di OENO One e IVES visti nelle prove): la licenza del documento si legge dai `DC.Rights` della pagina dell'articolo; Crossref tace (1.403 articoli di OENO One) e la pagina dice `by/4.0`: decide la pagina, nessuna discordanza; Crossref `by/4.0` e pagina `by/4.0`: `CC-BY-4.0`, nel corpus, `license_evidence` che comincia con "pagina dell'articolo (DC.Rights)"; Crossref `by/4.0` e pagina 403, vietata da `robots.txt` o senza `DC.Rights` con URL di licenza: `unknown`, fuori, con discordanza (la sola licenza Crossref non ammette mai un testo). JATS di Europe PMC senza `license`: nessuna lettura di pagina, `unknown`. Test in Task 6, Task 12 e Task 13.
2. **Documento duplicato tra fonti.** Lo stesso DOI elencato da Fermentation e da Europe PMC, oppure un record Europe PMC senza DOI ma con il PMCID trovato per un articolo di OENO One: un solo record nel registro, assegnato alla fonte che viene prima in `sources/collection.json` (le riviste prima di Europe PMC), qualunque sia l'ordine in cui le raccolte sono state eseguite. Test in Task 13.
3. **Ripresa dopo interruzione.** Raccolta interrotta a metà (anche con l'ultima riga di `raw/state/*.jsonl` troncata): alla ripartenza nessun documento già scaricato con `sha256` coincidente viene richiesto di nuovo, la riga troncata viene ignorata, i `failed` si ritentano solo con `--retry-failed`. Test in Task 11 e Task 12.
4. **XML malformato, enorme o ostile.** Un XML rotto, uno sopra 20 MB e uno con entità annidate ("billion laughs"): il documento finisce `failed` con il motivo, la raccolta continua. Test in Task 1 e Task 12.
5. **Tabella che rompe il Markdown.** Celle con `|` e a-capo, `colspan`, `rowspan`, tabella senza `thead`, tabella fatta solo di un'immagine: ogni riga Markdown ha lo stesso numero di colonne e nessuna cella spezza la riga. Test in Task 8.
6. **File che supera 50 MB.** I frammenti `part-NNNN.jsonl` passano al successivo prima di superare `MAX_BYTES`; un record che da solo supera il limite non viene scritto e il documento diventa `failed`. Test in Task 13 con un limite piccolo iniettato.
7. **Articolo senza corpo.** JATS con solo `front` (o `body` vuoto, o solo abstract): `no-body`, niente record nel corpus, nessun record con `sections` vuote. Test in Task 9 e Task 13.

---

### Task 1: Irrobustimento della rete e dell'XML

**Files:**
- Create: `src/oenocorpus/xmlsafe.py`
- Modify: `src/oenocorpus/census/http.py`, `src/oenocorpus/census/europepmc.py`, `pyproject.toml` (dipendenza `defusedxml`), `uv.lock`
- Test: `tests/conftest.py` (nuovo: vi si spostano da `tests/test_census_clients.py` la fixture `autouse` `_reset_throttle` e la fixture `client`, così le usano anche `tests/test_http.py`, `tests/test_listing.py`, `tests/test_fetch.py` e `tests/test_oai.py`), `tests/test_http.py`, `tests/test_xmlsafe.py`, `tests/fixtures/xml/doctype.xml`, `tests/fixtures/xml/malformed.xml`, `tests/fixtures/xml/entities.xml`; aggiunte in `tests/test_census_clients.py`

**Interfaces:**
- Consumes: `get_json`, `get_text`, `_get`, `make_client`, `CensusError`, `_last_call` (esistenti in `census/http.py`).
- Produces:
  - `class HttpStatusError(CensusError)` con attributo `status: int`: sollevata per ogni 4xx diverso da 404 (e da 429, che si riprova). Essendo sottoclasse, il codice esistente che cattura `CensusError` non cambia.
  - `MAX_RETRY_AFTER = 120` (secondi). `parse_retry_after(value: str | None, now: datetime) -> float | None`: secondi interi o data HTTP (`email.utils.parsedate_to_datetime`); `None` se assente o illeggibile; mai negativo.
  - In `_get`: su 429 e 5xx con `Retry-After`, l'attesa è `max(RETRY_WAITS[attempt], retry_after)`; se `retry_after > MAX_RETRY_AFTER`, `CensusError` subito con il valore nel messaggio (la raccolta segna il documento `failed` e si ritenta con `--retry-failed`).
  - `get_bytes(client, url, params=None, *, max_bytes: int, sleep=time.sleep, clock=time.monotonic) -> bytes | None`: GET in streaming (`client.stream("GET", ...)`, `iter_bytes()`), stessi throttle e tentativi di `_get`; `None` su 404; `CensusError("... oltre N byte")` appena il corpo supera `max_bytes`, senza leggere il resto; `HttpStatusError` sugli altri 4xx.
  - `make_client(mailto: str | None = None, agent: str = "oenocorpus-census") -> httpx.Client`: `User-Agent: f"{agent} (mailto:{mailto})"`. Valore predefinito invariato per il censimento.
  - `class RobotsCache: __init__(self, client: httpx.Client, agent: str, *, sleep=time.sleep, clock=time.monotonic)`; `allowed(self, url: str) -> bool`. Un `robots.txt` per host, letto una volta (`get_bytes`, max 512 KB) e passato a `urllib.robotparser.RobotFileParser.parse`. Secondo RFC 9309: 404 e altri 4xx → tutto permesso; 5xx o errore di rete dopo i tentativi → tutto vietato per quell'host.
  - In `xmlsafe.py`: `MAX_XML_BYTES = 20 * 1024 * 1024`; `class XmlError(Exception)`; `parse_xml(data: bytes, max_bytes: int = MAX_XML_BYTES) -> xml.etree.ElementTree.Element`: rifiuta (con `XmlError`, messaggio che dice il motivo) dati sopra `max_bytes`, XML malformato, dichiarazioni di entità ed entità esterne (via `defusedxml.ElementTree.fromstring(data, forbid_dtd=False, forbid_entities=True, forbid_external=True)`).

- [ ] **Step 1: Test che falliscono.** Prima si spostano `_reset_throttle` e `client` in `tests/conftest.py` (identiche, tolte da `tests/test_census_clients.py`). In `tests/test_http.py` (fixture di `tests/conftest.py`; `sleep` registra le attese in una lista):

```python
def test_retry_after_seconds_is_respected(client): ...      # 429 con "Retry-After: 7", poi 200 → attese registrate [7] (non [2])
def test_retry_after_shorter_than_backoff_keeps_backoff(client): ...  # 503 con "Retry-After: 1", poi 200 → [2]
def test_retry_after_http_date(): ...                        # parse_retry_after("Wed, 21 Oct 2026 07:28:30 GMT", now=07:28:00 UTC) == 30
def test_retry_after_in_the_past_is_zero(): ...              # data passata → 0
def test_retry_after_garbage_is_none(): ...                  # "domani" → None
def test_retry_after_too_long_raises_at_once(client): ...    # 429 con "Retry-After: 3600" → CensusError con "3600", 1 sola chiamata
def test_403_raises_http_status_error_with_status(client): ...  # HttpStatusError, .status == 403, isinstance CensusError
def test_get_bytes_stops_over_limit(client): ...             # corpo di 2.000 byte, max_bytes=1.000 → CensusError con "oltre 1000 byte"
def test_get_bytes_404_is_none(client): ...
def test_user_agent_agent_name(): ...                         # make_client("tester@example.com", agent="oenocorpus-collect") → UA "oenocorpus-collect (mailto:tester@example.com)"
def test_robots_disallow(client): ...                         # robots "User-agent: *\nDisallow: /article/" → allowed(".../article/1") False, allowed(".../about") True
def test_robots_404_allows_all(client): ...
def test_robots_5xx_disallows_all(client): ...                # 4 risposte 503 → False
def test_robots_read_once_per_host(client): ...               # due allowed() sullo stesso host → 1 chiamata a /robots.txt
```

In `tests/test_xmlsafe.py`:

```python
def test_parses_jats_with_doctype(): ...       # tests/fixtures/xml/doctype.xml (DOCTYPE JATS con identificatore pubblico e DTD esterna, nessuna entità) → radice "article"
def test_malformed_raises_xml_error(): ...     # tag non chiuso → XmlError
def test_entity_declarations_rejected(): ...   # entities.xml: DTD interna con <!ENTITY a "aaaa"> e &a; annidate → XmlError, senza espandere
def test_oversized_rejected_before_parsing(): ...  # b"<a>" + b"x" * 100 + b"</a>", max_bytes=50 → XmlError con "oltre"
```

In `tests/test_census_clients.py`: `test_europepmc_malformed_fulltext_is_skipped` (un fullTextXML rotto e uno valido da 100 parole → `words_sampled` 100, `sample_size` 1, nessuna eccezione) e `test_europepmc_oversized_fulltext_is_skipped` (corpo oltre `MAX_XML_BYTES` iniettato piccolo con `monkeypatch.setattr(europepmc, "MAX_XML_BYTES", 50)`).

- [ ] **Step 2:** Run `uv run pytest tests/test_http.py tests/test_xmlsafe.py tests/test_census_clients.py -v` → FAIL (`ImportError` su `HttpStatusError`, `xmlsafe` inesistente).
- [ ] **Step 3: Implementazione.** `uv add defusedxml`. In `europepmc.py` sostituire `get_text` + `ET.fromstring` con `get_bytes(..., max_bytes=MAX_XML_BYTES)` + `parse_xml`; `_body_words` restituisce `None` su `XmlError`; un `CensusError` "oltre N byte" su un singolo testo salta quel documento del campione (si cattura solo quel caso, distinguendolo dal messaggio; gli altri errori di rete continuano a far fallire il conteggio come oggi). **Se `test_parses_jats_with_doctype` fallisce** perché `defusedxml` rifiuta la dichiarazione DOCTYPE con DTD esterna: `parse_xml` toglie la sola dichiarazione con `re.sub(rb"<!DOCTYPE[^\[>]*>", b"", data, count=1)` prima del parsing (una DOCTYPE con sottoinsieme interno `[...]` non viene toccata e resta soggetta al divieto di entità); **se passa**, nessuna rimozione.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS (anche i 93 test della Fase 0).
- [ ] **Step 5:** Commit `fix: Retry-After, lettura XML limitata e sicura, robots.txt`.

### Task 2: Censimento, fallimenti salvati e voci malformate

**Files:**
- Create: `src/oenocorpus/census/candidates.py`
- Modify: `src/oenocorpus/census/__main__.py`, `src/oenocorpus/census/report.py`
- Test: aggiunte in `tests/test_census_report.py`; `tests/test_census_candidates.py`

**Interfaces:**
- Consumes: `render_report`, `main(argv, root)`, fixture `root` e `CANDIDATES` di `tests/test_census_report.py`.
- Produces:
  - `load_candidates(path: Path) -> list[dict]`: solleva `CensusError` che nomina il file, la posizione (da 1) e il `source_id` della voce, oppure "senza source_id". Controlli: la voce è un oggetto; `source_id`, `label`, `via` stringhe non vuote; `via` in `{"crossref", "europepmc"}`; per `crossref` `issn` ed `expected_title`; per `europepmc` `query`; `source_id` non ripetuti. JSON non valido → `CensusError` con il numero di riga di `json.JSONDecodeError`.
  - `render_report(counts, failures: dict[str, str] | None, manual_notes, warnings=None) -> str`: con `failures is None` la sezione "Fonti fallite" dice esattamente `Non registrate nei dati salvati: per saperlo va rieseguito il censimento.`; con `{}` resta `Nessuna.`.
  - Il censimento con rete scrive anche `docs/census-failures.json` (oggetto `{source_id: errore}`, anche vuoto). `census-data.json` resta un elenco (formato invariato, i test esistenti restano validi). `--from-data` legge `census-failures.json` se esiste, altrimenti passa `failures=None`.
  - CLI: una voce malformata → messaggio su una riga in stderr, exit 2, nessun file scritto.

`docs/census.md` e `docs/census-data.json` NON si rigenerano in questa fase: il repo non ha `census-failures.json`, quindi un `--from-data` oggi scriverebbe la frase "Non registrate", che è vera, ma la consegna di Ale vuole `census.md` invariato.

- [ ] **Step 1: Test che falliscono.**

```python
def test_from_data_without_failures_file_does_not_claim_none(root, monkeypatch): ...
    # census-data.json presente, census-failures.json assente → sezione "Fonti fallite" contiene "Non registrate nei dati salvati" e NON "Nessuna."
def test_from_data_with_failures_file_lists_them(root, monkeypatch): ...  # {"journal-a": "HTTP 503"} → riga "- `journal-a`: HTTP 503"
def test_network_run_writes_failures_file(root, monkeypatch): ...          # count_journal che fallisce → census-failures.json == {"journal-a": "..."}
def test_render_report_none_failures(): ...
def test_cli_malformed_candidate_exits_two_naming_it(root, capsys): ...    # seconda voce senza "query" → exit 2, stderr contiene "voce 2", "epmc", "query", una sola riga
```

In `tests/test_census_candidates.py`, parametrizzato: voce non oggetto (`["x"]` → "voce 1"), `via` sconosciuto (`"ftp"` → nomina "ftp"), crossref senza `issn`, `source_id` mancante ("senza source_id"), `source_id` ripetuto, JSON rotto (→ "riga"). Più `test_real_candidates_file_loads`: `load_candidates(Path("sources/candidates.json"))` restituisce 6 voci.

- [ ] **Step 2:** Run `uv run pytest tests/test_census_report.py tests/test_census_candidates.py -v` → FAIL.
- [ ] **Step 3:** Implementare; in `__main__.py` `load_candidates` sostituisce il `json.loads` diretto ed è chiamata prima di `make_client`.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS. Run `git diff --stat docs/` → nessuna modifica.
- [ ] **Step 5:** Commit `fix: censimento, fallimenti salvati e voci malformate nominate`.

### Task 3: Registro e corpus più stretti

**Files:**
- Modify: `schemas/source.schema.json`, `src/oenocorpus/validate.py`
- Test: aggiunte in `tests/test_validate.py` (stessi helper `ok_repo`, `edit`, `write`, `read`, `assert_error`)

**Interfaces:**
- Consumes: `validate_repo(root) -> list[str]`, `normalize_doi`.
- Produces: nuovi campi facoltativi del registro, che `build` (Task 13) scrive sempre:
  - `collection`: stringa (il `collection` di `sources/collection.json`);
  - `pmcid`: stringa con pattern `^PMC[0-9]+$`;
  - `text_status`: uno tra `collected`, `license`, `no-channel`, `no-body`, `failed`;
  - `text_note`: stringa, il motivo in italiano.
  Nello schema: `if {"properties": {"in_corpus": {"const": true}}, "required": ["in_corpus"]} then {"required": ["retrieved", "sha256", "license_evidence"]}`.

Nuovi controlli in `validate_repo`, ognuno con messaggio `path:riga [source_id] ...`:
1. `in_corpus` vero senza `retrieved` o `sha256` (oltre allo schema, messaggio esplicito "in_corpus vero senza retrieved/sha256").
2. Licenza del record del corpus diversa da quella del registro per lo stesso `source_id`: "licenza del corpus X diversa dal registro Y".
3. `in_corpus` vero senza alcun record nel corpus: "in_corpus vero ma documento assente dal corpus".
4. Lo stesso `source_id` in due record del corpus: "documento duplicato nel corpus (gia' in <file>:<riga>)".
5. Se `text_status` c'è: `in_corpus` vero se e solo se `text_status == "collected"`; se `text_status != "collected"`, `text_note` non vuota.
6. PMCID ripetuto nel registro: "PMCID duplicato".

- [ ] **Step 1: Test che falliscono.**

```python
def test_in_corpus_requires_retrieved(ok_repo): ...        # edit(REGISTRY, 0, retrieved=None) → errore con "retrieved" e "10.1234/ab.1"
def test_in_corpus_requires_sha256(ok_repo): ...
def test_reference_only_needs_no_retrieved(ok_repo): ...   # riga 1 (ref-only-1) senza retrieved/sha256 → nessun errore
def test_corpus_license_must_equal_registry(ok_repo): ...  # registro CC-BY-4.0, corpus CC-BY-3.0 → errore con entrambe
def test_in_corpus_without_document(ok_repo): ...          # cancellare il file del corpus → errore "assente dal corpus"
def test_document_twice_in_corpus(ok_repo): ...            # stesso record in due file → errore con entrambi i file
def test_text_status_collected_requires_in_corpus(ok_repo): ...  # in_corpus false + text_status collected → errore
def test_text_status_other_requires_note(ok_repo): ...     # ref-only-1 con text_status "license" e senza text_note → errore
def test_duplicate_pmcid(ok_repo): ...
def test_new_fields_accepted(ok_repo): ...                 # collection, pmcid "PMC123", text_status, text_note validi → []
```

- [ ] **Step 2:** Run `uv run pytest tests/test_validate.py -v` → FAIL.
- [ ] **Step 3:** Implementare. Il controllo 3 si fa dopo aver letto tutto il corpus.
- [ ] **Step 4:** Run `uv run pytest -v && uv run python -m oenocorpus.validate .` → PASS ed exit 0.
- [ ] **Step 5:** Commit `feat: registro e corpus, campi di raccolta e controlli incrociati`.

### Task 4: Citazioni senza numeri troncati e senza scavalcare le parti

**Files:**
- Modify: `src/oenocorpus/validate.py`
- Test: aggiunte in `tests/test_validate.py`

**Interfaces:**
- Produces: `quote_found(quote: str, parts: list[str]) -> bool` (pubblica, la usa anche la Fase 2). Ogni parte è il testo di UNA sezione o di UNA tabella, normalizzato come oggi (NFC, spazi ridotti). La citazione normalizzata deve stare tutta dentro una parte. Per ogni occorrenza (si provano tutte, con `str.find` in ciclo): se la citazione comincia con una cifra, il carattere prima non è una cifra e non è `.` o `,` preceduto da una cifra; se finisce con una cifra, il carattere dopo non è una cifra e non è `.` o `,` seguito da una cifra. Basta un'occorrenza valida.
- `validate_repo` tiene `doc_parts: dict[str, list[str]]` al posto della stringa concatenata.

- [ ] **Step 1: Test che falliscono** (diretti su `quote_found`, più uno attraverso `validate_repo`):

```python
@pytest.mark.parametrize("quote,parts,ok", [
    ("added 12", ["we added 120 mg"], False),             # numero troncato a destra
    ("added 12", ["we added 12.5 mg"], False),            # decimale troncato
    ("12 mg", ["at 0.12 mg"], False),                     # troncato a sinistra dopo il punto decimale
    ("12 mg", ["at 112 mg"], False),
    ("added 12", ["we added 12, then"], True),            # virgola seguita da spazio: confine valido
    ("added 12", ["added 120 and later added 12 g"], True),  # la seconda occorrenza è valida
    ("end of A. Start of B", ["end of A.", "Start of B here"], False),  # a cavallo tra due sezioni
    ("Results 25 g/hL", ["Results", "| 25 g/hL | ok |"], False),       # a cavallo tra sezione e tabella
    ("25 g/hL | complete", ["| dose |\n|---|\n| 25 g/hL | complete |"], True),
    ("DAP  at\nthe start", ["DAP at the start"], True),  # spazi e a-capo come oggi
])
def test_quote_found(quote, parts, ok): assert quote_found(quote, parts) is ok

def test_quote_across_section_and_table_fails_in_repo(ok_repo): ...
    # fatto con quote "stuck fermentations. | dose" → errore "quote non trovata"
```

- [ ] **Step 2:** Run `uv run pytest tests/test_validate.py -v` → FAIL.
- [ ] **Step 3:** Implementare.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS (`test_quote_matches_ignoring_whitespace` e `test_quote_with_changed_digit_fails` restano verdi).
- [ ] **Step 5:** Commit `fix: citazioni, confini dei numeri e una sola parte del documento`.

### Task 5: Guardia sul testo del corpus

Il testo degli articoli passa da `scripts/guard.sh` a ogni commit. Il pattern `sk-[A-Za-z0-9_-]{20,}` non ha confine a sinistra e scatta su parole composte con trattini che contengono "sk-" (per esempio "ri" + "sk-" seguito da altre parole unite da trattini, oltre 20 caratteri: qui non la si scrive intera perché la guardia di oggi la bloccherebbe); gitleaks può segnalare stringhe ad alta entropia (sequenze, formule).

**Files:**
- Modify: `scripts/guard.sh`
- Create: `tests/test_guard.py`

**Interfaces:**
- Produces: in `SECRET_RE` la forma `(^|[^A-Za-z0-9_-])sk-[A-Za-z0-9_-]{20,}` al posto di `sk-[A-Za-z0-9_-]{20,}`; nessun altro pattern cambia. Procedura per i falsi positivi di gitleaks sul corpus (scritta in testa a `scripts/guard.sh` come commento e nel README del Task 21): si legge il passo segnalato con `gitleaks detect --redact -v`; se è testo dell'articolo, si aggiunge la sua impronta (`Fingerprint`) a `.gitleaksignore`, una riga per volta, con il commit che dice quale documento e perché; mai una regola che esclude tutto `corpus/`. Se è un segreto vero (improbabile ma possibile in un articolo), il documento si toglie dal corpus scrivendo il suo `source_id` in `sources/dropped.json` con il motivo; `build` (Task 13) lo registra con `text_status: failed` e `text_note` uguale a quel motivo.

- [ ] **Step 1: Test che falliscono.** `tests/test_guard.py` crea in `tmp_path` un repo git (`git init`, `user.email` `tester@users.noreply.github.com`), copia `scripts/guard.sh`, aggiunge un file e lancia `GUARD_SKIP_GITLEAKS=1 bash scripts/guard.sh --staged`:

```python
def test_hyphenated_word_is_not_a_key(tmp_git): ...   # corpus/x/part-0001.jsonl con la parola costruita nel test come "ri" + "sk-" + "assessment-of-wine-yeasts" → exit 0 (stringa composta a runtime, mai scritta intera nel sorgente)
def test_real_looking_key_still_caught(tmp_git): ...  # file con "token sk-" + "A"*24 → exit 1, output contiene "possibile chiave"
def test_key_at_line_start_caught(tmp_git): ...       # "sk-" + "B"*24 a inizio riga → exit 1
```

- [ ] **Step 2:** Run `uv run pytest tests/test_guard.py -v` → FAIL sul primo test.
- [ ] **Step 3:** Modificare il pattern e scrivere il commento con la procedura.
- [ ] **Step 4:** Run `uv run pytest -v && scripts/guard.sh` → PASS e "GUARD: pulito".
- [ ] **Step 5:** Commit `fix: guardia, confine sinistro del pattern sk- e procedura per i falsi positivi`.

### Task 6: Licenza letta dal documento e decisione documento/API

**Files:**
- Modify: `src/oenocorpus/licenses.py`
- Create: `src/oenocorpus/collect/__init__.py`, `src/oenocorpus/collect/doclicense.py`
- Test: aggiunte in `tests/test_licenses.py`; `tests/test_doclicense.py`; `tests/fixtures/jats/license_variants.xml`, `tests/fixtures/jats/license_namespaced.xml`, `tests/fixtures/html/article_page.html`, `tests/fixtures/html/page_no_rights.html`, `tests/fixtures/html/page_nc.html`

**Interfaces:**
- Consumes: `normalize_license`, `is_admissible`, `LICENSES`; `parse_xml` (Task 1, nei test).
- Produces:
  - In `licenses.py`: `RESTRICTIVENESS: tuple[str, ...]`, ordine totale dalla meno alla più restrittiva: `CC0-1.0`, `public-domain`, `CC-BY-4.0`, `CC-BY-3.0`, `CC-BY-SA-4.0`, `eu-reuse`, `CC-BY-NC-4.0`, `CC-BY-NC-SA-4.0`, `CC-BY-ND-4.0`, `CC-BY-NC-ND-4.0`, `all-rights-reserved`, `unknown`. `most_restrictive(*licenses: str) -> str` (nessun argomento → `unknown`). `has_version(raw: str | None) -> bool` (vero se nella stringa c'è `\d\.\d`).
  - In `normalize_license`, forma in prosa: `creative commons attribution <versione>` (es. "Creative Commons Attribution 4.0 International License") → `CC-BY-<versione>` se la versione è nell'elenco chiuso e nella stringa non ci sono parole di restrizione (`_RESTRICTION` già esistente, che copre "noncommercial", "noderivatives", "sharealike"). Senza versione → `unknown` (gli articoli PMC più vecchi scrivono così anche per CC BY 2.0, che non è nell'elenco).
  - In `doclicense.py`:
    - `XLINK_HREF = "{http://www.w3.org/1999/xlink}href"`. Gli elementi si riconoscono per nome locale (`tag.rsplit("}", 1)[-1]`), così il JATS con namespace predefinito (IVES: `xmlns="http://jats.nlm.nih.gov"`) si legge come quello senza; `xlink:href` si cerca solo come `XLINK_HREF`, qualunque sia il prefisso nel file (IVES usa `ns2`).
    - `read_license_element(license: Element) -> str`: il valore grezzo di un elemento `license`, il primo presente tra: testo di `license_ref` (nome locale; in pratica `ali:license_ref`, namespace `http://www.niso.org/schemas/ali/1.0/`), attributo `XLINK_HREF`, `XLINK_HREF` di un `ext-link` dentro `license-p`, testo di `license-p` (spazi ridotti). Nessuno dei quattro → `""` (che `normalize_license` rende `unknown`). La usa anche il Task 9 per le licenze proprie di figure e tabelle.
    - `read_jats_licenses(article: Element) -> list[str]`: `read_license_element` di ogni `license` figlio di `permissions` figlio di `article-meta` (non dei `permissions` di figure e tabelle), nell'ordine. `[]` se e solo se `article-meta/permissions` non ha alcun elemento `license`: è il caso in cui il Task 12 legge la pagina dell'articolo. Un `license` presente ma illeggibile dà `""`, non `[]`, e la pagina non si legge.
    - `PAGE_SOURCE = "pagina dell'articolo (DC.Rights)"`.
    - `read_page_licenses(html: bytes) -> list[str]`: legge la pagina dell'articolo con `html.parser.HTMLParser` della libreria standard (non con `parse_xml`: l'HTML non è XML ben formato), decodificata `utf-8` con `errors="replace"`. Prende il `content` (spazi tolti ai lati) dei soli `<meta>` con `name` uguale a `DC.Rights` senza badare alle maiuscole, e di questi solo quelli che sono URL di licenza: `re.match(r"https?://(www\.)?creativecommons\.org/(licenses|publicdomain)/", value, re.I)`. Nell'ordine della pagina, senza ripetizioni. Il `DC.Rights` con il copyright degli autori, i link `<a>` e ogni altro elemento sono ignorati. Nessun valore → `[]`.
    - `@dataclass(frozen=True) class LicenseDecision: license: str; evidence: str; mismatch: dict | None`
    - `decide_license(api_raw: str | None, api_source: str, doc_raws: list[str], doc_source: str) -> LicenseDecision`

Regole di `decide_license`, nell'ordine:
1. `doc = most_restrictive(*(normalize_license(r) for r in doc_raws))`; nessun valore → `unknown`.
2. `api_raw` assente o vuoto (l'API tace): vale `doc`, nessuna discordanza.
3. `api = normalize_license(api_raw)`. Se `api == doc`: vale `doc`.
4. Se `api_raw` non ha versione (`has_version` falso) e `api` e `doc` differiscono solo per la versione (stessa parte prima dell'ultimo `-`): vale `doc`, nessuna discordanza. Così `cc by` di Europe PMC contro `by/3.0` del JATS non riempie il file delle discordanze.
5. Altrimenti vale `most_restrictive(api, doc)` e `mismatch = {"api_license": api, "api_raw": api_raw, "api_source": api_source, "document_license": doc, "document_raw": doc_raws, "document_source": doc_source, "chosen": <valore>}`.
`evidence`: `f"{doc_source}: {doc_raws[0]}"` se ci sono valori del documento, altrimenti `f"{api_source}: {api_raw}"`, altrimenti `"nessuna licenza dichiarata"`.

`decide_license` non sa da dove vengono i valori del documento: il chiamante (Task 12, `license_for_event`) passa o i valori del JATS (`doc_source` `f"JATS da {channel} ({url})"`) o quelli della pagina (`doc_source` `f"{PAGE_SOURCE} ({page_url})"`, che comincia con la dicitura stabilita dalle prove e porta l'URL della pagina, perché `license_evidence` dica dove la licenza è dichiarata). Pagina non letta o senza URL di licenza → `doc_raws` vuoto → `unknown` (regola 1), e se l'API dichiara una licenza la discordanza si registra (regola 5): la sola licenza dell'API non ammette mai un testo.

Scelta contestabile (da riportare ad Ale): quando l'API tace e il documento (JATS o `DC.Rights` della pagina) dichiara CC BY, decide il documento. La spec chiede la licenza "verificata sul documento stesso"; un campo assente nei metadati non è una licenza diversa.

`tests/fixtures/jats/license_variants.xml`: un `article` con tre `license` in `article-meta/permissions` (uno con `ali:license_ref` by/4.0, uno con solo `xlink:href` by-nc/4.0, uno con solo prosa "Creative Commons Attribution 4.0 International") e una `fig` con `permissions/license` `xlink:href` all-rights (deve essere ignorata).

`tests/fixtures/jats/license_namespaced.xml`: radice `<article dtd-version="1.1" xml:lang="fr" xmlns="http://jats.nlm.nih.gov" xmlns:ns2="http://www.w3.org/1999/xlink">`, un solo `license` in `front/article-meta/permissions` con solo `ns2:href="https://creativecommons.org/licenses/by/4.0/"`.

`tests/fixtures/html/` (scritte a mano, testo inventato): `article_page.html` con, nell'`head`, `<meta name="DC.Rights" content="https://creativecommons.org/licenses/by/4.0"/>` e `<meta name="DC.Rights" content="Copyright (c) 2022 Test Authors"/>`, e nel corpo un `<a href="https://creativecommons.org/licenses/by/3.0/">` estraneo; `page_no_rights.html` senza `DC.Rights` ma con lo stesso link `<a>` by/3.0; `page_nc.html` con `<meta name="dc.rights" content="https://creativecommons.org/licenses/by-nc/4.0/">` (nome minuscolo, tag non chiuso).

- [ ] **Step 1: Test che falliscono.**

```python
# tests/test_licenses.py
def test_restrictiveness_covers_closed_list(): assert set(RESTRICTIVENESS) == LICENSES and len(RESTRICTIVENESS) == len(LICENSES)
def test_most_restrictive():
    assert most_restrictive("CC-BY-4.0", "CC-BY-NC-4.0") == "CC-BY-NC-4.0"
    assert most_restrictive("CC-BY-4.0", "unknown") == "unknown"
    assert most_restrictive() == "unknown"
@pytest.mark.parametrize("raw,expected", [
    ("Creative Commons Attribution 4.0 International License", "CC-BY-4.0"),
    ("Creative Commons Attribution 3.0 Unported", "CC-BY-3.0"),
    ("Creative Commons Attribution License", "unknown"),
    ("Creative Commons Attribution-NonCommercial 4.0 International", "unknown"),
    ("Creative Commons Attribution 2.0", "unknown"),
])
def test_prose(raw, expected): assert normalize_license(raw) == expected

# tests/test_doclicense.py
def test_reads_article_licenses_in_order_ignoring_figures(): ...
    # license_variants.xml → ["https://creativecommons.org/licenses/by/4.0/", "https://creativecommons.org/licenses/by-nc/4.0/", "Creative Commons Attribution 4.0 International"]
def test_no_license_element_gives_empty_list(): ...
def test_default_namespace_and_ns2_prefix(): ...       # license_namespaced.xml → ["https://creativecommons.org/licenses/by/4.0/"] (fallisce se si cerca "article-meta" senza nome locale o "xlink:href" per prefisso)
def test_unreadable_license_element_is_empty_string(): ...  # <license><license-p/></license> in article-meta/permissions → [""], non []
def test_figure_license_read_by_element(): ...          # read_license_element sulla license della fig di license_variants.xml → l'URL all-rights
def test_page_takes_only_licence_url_dc_rights(): ...   # article_page.html → ["https://creativecommons.org/licenses/by/4.0"] (copyright e link <a> by/3.0 ignorati)
def test_page_without_dc_rights_is_empty(): ...         # page_no_rights.html → []
def test_page_nc_lowercase_name_unclosed_tag(): ...     # page_nc.html → ["https://creativecommons.org/licenses/by-nc/4.0/"]; normalize → CC-BY-NC-4.0
def test_page_garbage_does_not_raise(): ...             # b"\xff<html><meta name=DC.Rights content=https://creativecommons.org/licenses/by/4.0><p>" → un valore, nessuna eccezione
def test_page_licence_decides_with_crossref(): ...      # decide_license(by/4.0 URL, "Crossref", read_page_licenses(article_page), f"{PAGE_SOURCE} (https://example.org/article/view/1)") → CC-BY-4.0, mismatch None, evidence comincia con PAGE_SOURCE e contiene l'URL della pagina
def test_api_silent_document_decides(): ...            # decide_license(None, "Crossref", [BY4], "JATS") → CC-BY-4.0, mismatch None
def test_api_silent_page_decides(): ...                # decide_license(None, "Crossref", read_page_licenses(article_page), f"{PAGE_SOURCE} (...)") → CC-BY-4.0, mismatch None (1.403 articoli di OENO One senza licenza in Crossref)
def test_versionless_api_same_family_document_wins(): ...  # ("cc by", "Europe PMC", [by/3.0]) → CC-BY-3.0, mismatch None
def test_api_nc_document_by_most_restrictive(): ...    # (by-nc/4.0, [by/4.0]) → CC-BY-NC-4.0, mismatch con i due valori e chosen
def test_document_nc_api_by(): ...                     # (by/4.0, [by-nc/4.0]) → CC-BY-NC-4.0, mismatch
def test_document_unreadable_api_by(): ...             # (by/4.0, []) → unknown, mismatch (documento "unknown"): vale anche per la pagina non letta
def test_versioned_api_different_version_is_mismatch(): ...  # (by/4.0, [by/3.0]) → CC-BY-3.0 (più restrittiva nell'ordine), mismatch
def test_two_document_licenses_take_most_restrictive(): ...  # doc_raws [by/4.0, by-nc/4.0], api None → CC-BY-NC-4.0
def test_evidence_prefers_document(): ...
```

- [ ] **Step 2:** Run `uv run pytest tests/test_licenses.py tests/test_doclicense.py -v` → FAIL.
- [ ] **Step 3:** Implementare.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: licenza per documento e ordine di restrittivita'`.

### Task 7: Fonti della raccolta e filtro di pertinenza

**Files:**
- Create: `sources/collection.json`, `sources/enology-terms.txt`
- Create: `src/oenocorpus/collect/config.py`, `src/oenocorpus/collect/relevance.py`
- Test: `tests/test_collect_config.py`, `tests/test_relevance.py`

**Interfaces:**
- Consumes: `ENOLOGY_QUERY` da `oenocorpus.census.europepmc`.
- Produces:
  - `class ConfigError(Exception)`.
  - `@dataclass(frozen=True) class CollectionConfig: collection: str; label: str; via: str; relevance: str; issn: str | None = None; expected_title: str | None = None; query: str | None = None`. `via` in `{"crossref", "europepmc"}`; `relevance` in `{"enology-terms", "not-viticulture-only", "query"}`.
  - `EXCLUDED_COLLECTIONS = frozenset({"bio-web-of-conferences"})`.
  - `load_collection_config(path: Path) -> list[CollectionConfig]`: l'ordine del file è l'ordine di precedenza per i duplicati. `ConfigError` che nomina posizione e `collection` per: campo mancante, `via` o `relevance` sconosciuti, `collection` ripetuto, `collection` in `EXCLUDED_COLLECTIONS`, voce `europepmc` non ultima.
  - `get_config(configs: list[CollectionConfig], collection: str) -> CollectionConfig` (`ConfigError` se assente).
  - `load_terms(path: Path) -> tuple[str, ...]`: una voce per riga, minuscolo, righe vuote e `#` ignorate; `ConfigError` se una riga ha maiuscole o se l'elenco è vuoto.
  - `find_terms(text: str, terms: Sequence[str]) -> list[str]`: confronto senza maiuscole, con trattini e spazi multipli resi uno spazio su entrambi i lati, e confine di parola (`(?<![a-z0-9])termine(?![a-z0-9])`). Restituisce i termini trovati nell'ordine dell'elenco.
  - `is_editorial_notice(title: str) -> bool`: titolo che comincia (senza maiuscole, dopo spazi) con `correction`, `erratum`, `corrigendum`, `retraction`, `retracted`, `expression of concern`, `editorial`, `reviewer acknowledgment`, `acknowledgment to reviewers`, `acknowledgement to reviewers`.
  - `@dataclass(frozen=True) class Verdict: keep: bool; code: str; reason: str; matched: tuple[str, ...]`. Codici: `keep`, `keep-non-english`, `relevance`, `preprint`, `notice`, `type`.
  - `judge(cfg: CollectionConfig, *, title: str, abstract: str, keywords: Sequence[str], language: str | None, is_preprint: bool, work_type: str, terms: Sequence[str]) -> Verdict`
  - `decidable_before_fetch(cfg: CollectionConfig, abstract: str) -> bool`: vero se `cfg.relevance == "query"`, oppure se `cfg.relevance == "enology-terms"` e l'abstract non è vuoto. Per `not-viticulture-only` è sempre falso: il criterio usa anche le parole chiave, che stanno solo nel JATS, quindi si decide in `build`.

`sources/collection.json` (l'ordine conta: riviste prima, Europe PMC ultima):

```json
[
  {"collection": "oeno-one", "label": "OENO One", "via": "crossref", "issn": "2494-1271", "expected_title": "OENO One", "relevance": "not-viticulture-only"},
  {"collection": "ives-technical-reviews", "label": "IVES Technical Reviews, vine and wine", "via": "crossref", "issn": "2680-4905", "expected_title": "IVES Technical Reviews", "relevance": "not-viticulture-only"},
  {"collection": "mdpi-fermentation", "label": "Fermentation (MDPI)", "via": "crossref", "issn": "2311-5637", "expected_title": "Fermentation", "relevance": "enology-terms"},
  {"collection": "mdpi-beverages", "label": "Beverages (MDPI)", "via": "crossref", "issn": "2306-5710", "expected_title": "Beverages", "relevance": "enology-terms"},
  {"collection": "europepmc-oa-enology", "label": "Europe PMC open access, enology", "via": "europepmc", "query": "(TITLE_ABS:(winemaking OR oenology OR enology OR \"wine fermentation\" OR \"grape must\" OR \"malolactic fermentation\" OR \"wine yeast\" OR \"wine stabilization\" OR \"wine fining\")) AND OPEN_ACCESS:y", "relevance": "query"}
]
```

`sources/enology-terms.txt` (elenco chiuso, in inglese):

```
# Termini di enologia per il filtro di pertinenza (Fase 1). Uno per riga, minuscolo.
# Base: i termini della query Europe PMC del censimento (docs/census.md).
winemaking
oenology
enology
wine fermentation
grape must
malolactic fermentation
wine yeast
wine stabilization
wine fining
# Aggiunte della Fase 1: varianti di grafia e termini generali del vino.
wine stabilisation
oenological
enological
vinification
winery
wineries
wine
wines
```

Regole di `judge`, nell'ordine:
1. `is_preprint` → `preprint` ("preprint: c'e' o ci sara' la versione pubblicata").
2. `cfg.via == "crossref"` e `work_type != "journal-article"` → `type` (motivo con il tipo).
3. `is_editorial_notice(title)` → `notice`.
4. `relevance == "query"` → `keep` (la query Europe PMC è già il filtro).
5. `relevance == "enology-terms"` (Fermentation, Beverages): `find_terms(title + " " + abstract)`; vuoto → `relevance` ("nessun termine di enologia in titolo o abstract"); altrimenti `keep` con i termini trovati.
6. `relevance == "not-viticulture-only"` (OENO One, IVES): se `language` c'è e non comincia con `en` → `keep-non-english` (l'elenco è in inglese e non può giudicare un titolo francese: entra, e il rapporto lo conta). Altrimenti `find_terms(" ".join([title, abstract, *keywords]))` (separati da spazi, così una parola chiave non si incolla alla fine dell'abstract); vuoto → `relevance` ("sola viticoltura: nessun termine di vino o di cantina in titolo, abstract o parole chiave"); altrimenti `keep`.

Criterio per OENO One e IVES (scelta contestabile, dichiarata qui e nel rapporto): in una rivista di vite e vino, un articolo che in titolo, abstract e parole chiave non nomina mai il vino né una lavorazione di cantina è di sola viticoltura. Il criterio è largo: un articolo di viticoltura che parla di "wine quality" nell'abstract entra. Lo si accetta perché un articolo in più nel corpus si toglie dopo, uno perso non si vede. Il controllo a campione dei Task 16 e 17 legge 10 esclusi e 10 ammessi per misurare quanto sbaglia. Per Fermentation e Beverages vale lo stesso elenco su titolo e abstract; contiene `wine`, quindi entrano anche vini di frutta e di riso (seconda scelta contestabile: precisione bassa, richiamo alto).

- [ ] **Step 1: Test che falliscono.**

```python
# tests/test_collect_config.py
def test_real_config_loads_in_order(): ...       # 5 voci: oeno-one, ives-technical-reviews, mdpi-fermentation, mdpi-beverages, europepmc-oa-enology
def test_bio_web_is_never_collected(tmp_path): ...  # file con una voce "bio-web-of-conferences" → ConfigError che la nomina
def test_real_config_has_no_bio_web(): ...
def test_europepmc_query_equals_census_query(): ...  # == europepmc.ENOLOGY_QUERY
def test_europepmc_must_be_last(tmp_path): ...
def test_missing_issn_named(tmp_path): ...       # ConfigError con "voce 1" e "issn"
def test_unknown_relevance_named(tmp_path): ...
def test_real_terms_file(): ...                  # contiene i 9 termini della query del censimento e "wine"

# tests/test_relevance.py
TERMS = load_terms(Path("sources/enology-terms.txt"))
def test_word_boundary_phenology_is_not_enology(): assert find_terms("Grapevine phenology under drought", TERMS) == []
def test_winemaking_does_not_count_as_wine(): assert find_terms("winemaking", ["wine"]) == []
def test_hyphen_and_spaces(): assert find_terms("malolactic-fermentation  of musts", TERMS) == ["malolactic fermentation"]
def test_case_insensitive(): assert "oenology" in find_terms("OENOLOGY today", TERMS)
def test_fermentation_kimchi_excluded(): ...     # enology-terms, titolo "Lactic bacteria in kimchi", abstract senza termini → relevance
def test_fermentation_wine_kept(): ...
def test_oeno_one_viticulture_only_excluded(): ...  # not-viticulture-only, "Leaf removal and berry sunburn", abstract senza vino → relevance, motivo con "sola viticoltura"
def test_oeno_one_keyword_saves_it(): ...        # stesso, keywords ["vinification"] → keep
def test_oeno_one_french_title_kept(): ...       # language "fr" → keep-non-english
def test_preprint_excluded_first(): ...
def test_editorial_notice(): ...                 # "Correction: Wine yeast ..." → notice
def test_crossref_non_article_type(): ...        # work_type "book-chapter" → type
def test_query_rule_keeps(): ...
def test_decidable_before_fetch(): ...           # enology-terms con abstract "" → False; con abstract → True; query → True; not-viticulture-only con abstract → False
```

- [ ] **Step 2:** Run `uv run pytest tests/test_collect_config.py tests/test_relevance.py -v` → FAIL.
- [ ] **Step 3:** Implementare e scrivere i due file in `sources/`.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: fonti della raccolta e filtro di pertinenza`.

### Task 8: Tabelle JATS in Markdown

**Files:**
- Create: `src/oenocorpus/collect/tables.py`
- Test: `tests/test_tables.py`, `tests/fixtures/jats/tables.xml`

**Interfaces:**
- Consumes: `parse_xml` (Task 1).
- Produces: `table_to_markdown(table_wrap: Element) -> str | None`. Nomi degli elementi confrontati senza namespace (`tag.rsplit("}", 1)[-1]`).

Formato:
1. Riga di didascalia `"{label}. {caption}"` (solo la parte presente; nessuna riga se mancano entrambe), poi una riga vuota. La didascalia non si scappa: sta fuori dalla tabella.
2. Righe: ogni `tr` sotto `table` (in `thead`, `tbody`, `tfoot` o diretto), in ordine di documento. `th` e `td` trattati allo stesso modo.
3. Testo di una cella: `itertext()` con spazi e a-capo ridotti a uno spazio, `|` sostituito da `\|`.
4. `colspan="n"`: la cella seguita da n-1 celle vuote. `rowspan="n"`: nelle n-1 righe successive, alla stessa colonna, una cella vuota. Valori non interi o minori di 1 valgono 1.
5. Tutte le righe portate alla larghezza massima con celle vuote in coda.
6. Intestazione: la prima riga di `thead` se c'è (le altre righe di `thead` diventano righe normali); altrimenti una riga di intestazione di celle vuote, così nessun dato viene promosso a intestazione.
7. Riga: `"| " + " | ".join(celle) + " |"`; separatore: `"|" + "|".join("---" for _ in celle) + "|"`.
8. Note di `table-wrap-foot`: dopo la tabella, una riga vuota e il loro testo ridotto a una riga per nota.
9. Nessuna `tr` con almeno una cella (tabella fatta solo di `graphic`) → `None`.

`tests/fixtures/jats/tables.xml` contiene tre `table-wrap` (testo inventato): `t1` con `thead` e due righe; `t2` senza `thead` con le celle `a|b`, una cella su due righe, un `colspan="2"` e un `rowspan="2"`; `t3` con solo `<graphic xlink:href="t3.png"/>`.

- [ ] **Step 1: Test che falliscono.**

```python
def test_simple_table_with_header(): ...
    # t1 → "Table 1. Doses tested.\n\n| Dose | Outcome |\n|---|---|\n| 25 g/hL | complete |\n| 40 g/hL | complete |"
def test_tricky_table_exact_markdown():
    assert table_to_markdown(wrap("t2")) == (
        "Table 2. Tricky | table\n\n"
        "|  |  |  |\n"
        "|---|---|---|\n"
        "| a\\|b | line one line two | x |\n"
        "| wide |  | y |\n"
        "| tall | p | q |\n"
        "|  | r | s |"
    )
def test_every_row_has_same_column_count(): ...   # per t1 e t2: ogni riga che comincia con "|" ha lo stesso numero di "|" non preceduti da "\"
def test_image_only_table_is_none(): ...          # t3 → None
def test_footnotes_after_table(): ...
def test_bad_span_values_count_as_one(): ...      # colspan="x" e rowspan="0"
```

- [ ] **Step 2:** Run `uv run pytest tests/test_tables.py -v` → FAIL.
- [ ] **Step 3:** Implementare.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: tabelle JATS in Markdown`.

### Task 9: Conversione da JATS al record del corpus

**Files:**
- Create: `src/oenocorpus/collect/jats.py`
- Test: `tests/test_jats.py`, `tests/fixtures/jats/article.xml`, `tests/fixtures/jats/no_body.xml`, `tests/fixtures/jats/abstract_only.xml`, `tests/fixtures/jats/namespaced.xml`

**Interfaces:**
- Consumes: `parse_xml`, `XmlError` (Task 1); `read_jats_licenses`, `read_license_element`, `XLINK_HREF` (Task 6); `table_to_markdown` (Task 8); `is_admissible`, `normalize_license`.
- Produces:
  - `@dataclass class JatsDocument: title: str; language: str | None; article_type: str | None; abstract: str; keywords: list[str]; license_raws: list[str]; sections: list[dict]; tables: list[str]; dropped: list[str]; has_body: bool`
  - `XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"` (così ElementTree espone `xml:lang`).
  - `parse_jats(data: bytes) -> JatsDocument`: solleva `XmlError` se l'XML non si legge o se la radice non è `article` ("XML non JATS: radice <x>", con il nome locale).

Regole:
1. Nomi degli elementi confrontati sul nome locale (`tag.rsplit("}", 1)[-1]`), mai con percorsi come `"front/article-meta"` che in ElementTree non trovano gli elementi in un namespace predefinito: vale per il JATS senza namespace (OENO One) e per quello con `xmlns="http://jats.nlm.nih.gov"` (IVES, `namespaced.xml`). Gli attributi `xlink:href` si leggono solo come `XLINK_HREF`, qualunque sia il prefisso (IVES usa `ns2`). La radice si riconosce allo stesso modo (nome locale `article`).
2. `title`: testo di `article-meta/title-group/article-title`, spazi ridotti. `language`: `article.get(XML_LANG)` (la radice), `None` se manca; nessun valore predefinito qui (lo mette `build`). `article_type`: `@article-type`. `license_raws`: `read_jats_licenses(article)` (`[]` se `article-meta/permissions` non ha alcun `license`: caso OENO One e IVES, la licenza si legge dalla pagina nel Task 12).
3. `abstract`: testo di tutti gli `abstract` di `article-meta` (non `trans-abstract`), paragrafi uniti con `"\n\n"`. `keywords`: testo dei `kwd`.
4. `sections`: prima `{"heading": "Abstract", "text": abstract}` se l'abstract non è vuoto; poi i blocchi del `body`. Il testo nel `body` prima della prima `sec` va in una sezione con `heading` `""`. Ogni `sec` dà una sezione con `heading` uguale ai titoli dalla radice uniti con `" > "` (es. `"Results > Kinetics"`) e `text` uguale ai suoi blocchi diretti, uniti con `"\n\n"`; le `sec` annidate seguono in ordine come sezioni proprie. Una sezione senza testo proprio non si emette.
5. Blocchi: `p`, `list-item` (ogni voce un blocco), `disp-quote`, `def-item`, `statement`, `boxed-text` (i suoi `p`), didascalie di `fig` (`"{label}. {caption}"`). Dentro un blocco: `itertext()` con spazi ridotti; `xref` resta come testo (es. "[1]"); per `inline-formula` e `disp-formula` si usa il testo di `tex-math` se c'è, altrimenti `itertext()`.
6. Tolti: `table-wrap` (vanno in `tables` con `table_to_markdown`; `None` → voce in `dropped`: "tabella solo immagine: <id>"), `back` intero (bibliografia, ringraziamenti, note), `ref-list` ovunque, `supplementary-material`, `front` tranne titolo, abstract, parole chiave e licenze, `fn-group`, `ack`. Una `fig` o `table-wrap` con proprio `permissions/license` la cui licenza normalizzata (`normalize_license(read_license_element(license))`) non è ammessa viene tolta e annotata in `dropped` ("figura con licenza propria CC-BY-NC-4.0: f2"): figure di terzi.
7. Il testo non si riformula: nessun cambio oltre alla riduzione degli spazi.
8. `has_body`: vero se `body` esiste e almeno una sezione non-abstract ha testo o c'è almeno una tabella.

Contenuto di `tests/fixtures/jats/article.xml` (testo inventato):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE article PUBLIC "-//NLM//DTD JATS (Z39.96) Journal Archiving and Interchange DTD v1.2 20190208//EN" "JATS-archivearticle1.dtd">
<article xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:ali="http://www.niso.org/schemas/ali/1.0/" article-type="research-article" xml:lang="en">
 <front><article-meta>
  <title-group><article-title>Test article on must nitrogen</article-title></title-group>
  <permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"><ali:license_ref>https://creativecommons.org/licenses/by/4.0/</ali:license_ref><license-p>Open access.</license-p></license></permissions>
  <abstract><p>Short   abstract about
   yeast assimilable nitrogen.</p></abstract>
  <kwd-group><kwd>winemaking</kwd><kwd>nitrogen</kwd></kwd-group>
 </article-meta></front>
 <body>
  <p>Opening paragraph without a section.</p>
  <sec><title>Introduction</title><p>First paragraph with a citation <xref ref-type="bibr" rid="r1">[1]</xref>.</p></sec>
  <sec><title>Results</title>
   <sec><title>Kinetics</title>
    <p>Fermentation ended after 12 d at 18 °C.</p>
    <fig id="f1"><label>Figure 1</label><caption><p>CO2 release over time.</p></caption></fig>
    <fig id="f2"><label>Figure 2</label><caption><p>Borrowed picture.</p></caption><permissions><license xlink:href="https://creativecommons.org/licenses/by-nc/4.0/"/></permissions></fig>
    <table-wrap id="t1"><label>Table 1</label><caption><p>Doses tested.</p></caption>
     <table><thead><tr><th>Dose</th><th>Outcome</th></tr></thead><tbody><tr><td>25 g/hL</td><td>complete</td></tr></tbody></table></table-wrap>
   </sec>
  </sec>
 </body>
 <back><ack><p>Acknowledgements that must not appear.</p></ack>
  <ref-list><ref id="r1"><mixed-citation>Reference that must not appear.</mixed-citation></ref></ref-list></back>
</article>
```

Contenuto di `tests/fixtures/jats/namespaced.xml` (forma di IVES vista nelle prove: namespace predefinito, prefisso `ns2` per xlink, francese, nessun `license`; testo inventato):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<article xmlns="http://jats.nlm.nih.gov" xmlns:ns2="http://www.w3.org/1999/xlink" dtd-version="1.1" xml:lang="fr" article-type="research-article">
 <front><article-meta>
  <title-group><article-title>Essai sur l'azote des mouts</article-title></title-group>
  <abstract><p>Court resume.</p></abstract>
  <kwd-group><kwd>vinification</kwd></kwd-group>
 </article-meta></front>
 <body>
  <sec><title>Introduction</title><p>Premier paragraphe.</p></sec>
  <sec><title>Resultats</title><p>Deuxieme paragraphe.</p>
   <fig id="f9"><label>Figure 1</label><caption><p>Image empruntee.</p></caption><permissions><license ns2:href="https://creativecommons.org/licenses/by-nc/4.0/"/></permissions></fig>
  </sec>
 </body>
 <back><ref-list><ref id="r1"><mixed-citation>Reference qui ne doit pas apparaitre.</mixed-citation></ref></ref-list></back>
</article>
```

- [ ] **Step 1: Test che falliscono.**

```python
def test_sections_in_order():
    doc = parse_jats(read("article.xml"))
    assert [s["heading"] for s in doc.sections] == ["Abstract", "", "Introduction", "Results > Kinetics"]
    assert doc.sections[0]["text"] == "Short abstract about yeast assimilable nitrogen."
    assert doc.sections[2]["text"] == "First paragraph with a citation [1]."
    assert doc.sections[3]["text"] == "Fermentation ended after 12 d at 18 °C.\n\nFigure 1. CO2 release over time."
def test_bibliography_and_back_removed(): ...    # nessuna sezione o tabella contiene "must not appear"
def test_table_extracted(): ...                  # doc.tables == ["Table 1. Doses tested.\n\n| Dose | Outcome |\n|---|---|\n| 25 g/hL | complete |"]
def test_third_party_figure_dropped(): ...       # "Borrowed picture" assente; dropped contiene "f2" e "CC-BY-NC-4.0"
def test_metadata(): ...                         # title, language "en", article_type, keywords ["winemaking", "nitrogen"], license_raws == ["https://creativecommons.org/licenses/by/4.0/"]
def test_no_body(): ...                          # no_body.xml (solo front) → has_body False, sections == [Abstract]
def test_abstract_only_body_empty(): ...         # abstract_only.xml (<body/>) → has_body False
def test_default_namespace():                    # namespaced.xml: fallisce se si cercano gli elementi per percorso senza nome locale
    doc = parse_jats(read("namespaced.xml"))
    assert doc.title == "Essai sur l'azote des mouts"
    assert [s["heading"] for s in doc.sections] == ["Abstract", "Introduction", "Resultats"]
    assert doc.keywords == ["vinification"] and doc.has_body is True
    assert not any("ne doit pas" in s["text"] for s in doc.sections)
def test_language_from_root_xml_lang(): ...      # namespaced.xml → language "fr"; un article senza xml:lang → None
def test_no_license_element_gives_empty_raws(): ...  # namespaced.xml → license_raws == [] (è il caso che fa leggere la pagina nel Task 12)
def test_figure_license_via_ns2_prefix(): ...    # namespaced.xml → "Image empruntee" assente, dropped contiene "f9" e "CC-BY-NC-4.0" (fallisce se si cerca "xlink:href" per prefisso)
def test_not_jats_root(): ...                    # b"<html/>" → XmlError con "non JATS"
def test_text_not_rewritten(): ...               # ogni parola del <p> di partenza compare, nello stesso ordine, nel testo della sezione
```

- [ ] **Step 2:** Run `uv run pytest tests/test_jats.py -v` → FAIL.
- [ ] **Step 3:** Implementare.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: conversione da JATS a sezioni e tabelle`.

### Task 10: Elenchi dei documenti da Crossref ed Europe PMC

**Files:**
- Create: `src/oenocorpus/collect/listing.py`
- Modify: `src/oenocorpus/census/crossref.py` (estrazione del controllo del titolo, senza cambiare il comportamento)
- Test: `tests/test_listing.py`

**Interfaces:**
- Consumes: `get_json`, `CensusError` (`census/http.py`); `normalize_doi` (`validate.py`); `normalize_license`; `CollectionConfig` (Task 7).
- Produces:
  - In `crossref.py`: `check_journal_title(client, issn: str, expected_title: str, *, sleep, clock) -> str` (titolo trovato; `CensusError` se non coincide, come oggi). `count_journal` la usa; i test esistenti restano verdi.
  - `@dataclass class Candidate: collection: str; source_id: str; doi: str | None; pmcid: str | None; title: str; abstract: str; year: int | None; authors: list[str]; venue: str; language: str | None; api_license_raw: str | None; api_license_source: str; links: list[dict]; work_type: str; is_preprint: bool; page_url: str | None = None` con `to_dict(self) -> dict` e `Candidate.from_dict(d: dict) -> Candidate`. `page_url` è la pagina dell'articolo da cui il Task 12 legge `DC.Rights` (solo Crossref; `None` per Europe PMC); `from_dict` accetta un dict senza `page_url` (elenchi grezzi salvati prima di questa modifica).
  - `source_id`: `normalize_doi(doi)` se c'è il DOI, altrimenti il PMCID in minuscolo (`"pmc1234567"`), altrimenti l'id Europe PMC con la sorgente (`"med-12345678"`).
  - `@dataclass class Listing: collection: str; query: str; retrieved: str; candidates: list[Candidate]` con `to_dict` e `from_dict`.
  - `list_crossref(client, cfg, *, retrieved: str | None = None, sleep=time.sleep, clock=time.monotonic) -> Listing`
  - `list_europepmc(client, cfg, *, retrieved=None, sleep=..., clock=...) -> Listing`
  - `list_candidates(client, cfg, **kw) -> Listing` (sceglie per `cfg.via`).
  - `strip_markup(text: str | None) -> str`: toglie i tag (anche `<jats:p>`) e riduce gli spazi.

Crossref: `check_journal_title`, poi `GET /journals/{issn}/works` con `rows=1000`, `cursor=*`, `select=DOI,title,abstract,author,issued,language,license,link,type,container-title,resource`; stesso controllo del censimento tra conteggio raccolto e `total-results` (diverso → `CensusError`, nessun elenco parziale). Per ogni item: `doi = item["DOI"]`; `pmcid = None`; `title` = primo elemento di `title` senza markup (`""` se manca); `venue` = primo elemento di `container-title` (`""` se manca); `language = item.get("language")`; `page_url = item.get("resource", {}).get("primary", {}).get("URL")` (`None` se manca); `api_license_raw` = URL della licenza `vor` se c'è, altrimenti della prima, `None` se il campo manca; `api_license_source = "Crossref"`; `links` = `[{"url", "content_type", "intended_application"}]` dal campo `link` (`content-type` e `intended-application`); `abstract = strip_markup(item.get("abstract"))`; autori `"{given} {family}"` (solo `family` se manca `given`, `name` per gli autori collettivi); `year` dal primo elemento di `issued.date-parts`; `work_type = item["type"]`; `is_preprint = False`; `query = f"issn:{issn}"`.

Europe PMC: `GET /search` con `query=cfg.query`, `format=json`, `resultType=core`, `pageSize=1000`, `cursorMark`, stesso controllo con `hitCount`. Per ogni record: `doi`, `pmcid`, `title` (senza markup), `abstract = strip_markup(abstractText)`, `authors` dai `fullName` di `authorList.author`, `year = int(pubYear)`, `venue` = `journalInfo.journal.title`, `language` da `language` con `eng→en`, `fre`/`fra→fr`, `spa→es`, `ita→it`, `ger`/`deu→de`, `por→pt` (altri codici restano come sono), `api_license_raw = record.get("license")`, `api_license_source = "Europe PMC"`, `links = []`, `work_type` = valori di `pubTypeList.pubType` uniti con `"; "`, `is_preprint = record.get("source") == "PPR"`.

Se un'API rifiuta un campo di `select` (HTTP 400): `HttpStatusError` con lo stato, la raccolta di quella fonte si ferma e il controller toglie il campo da `select` (con il test aggiornato) prima di ripartire. Senza `abstract` il filtro si decide dopo lo scaricamento (Task 12 e 13). Eccezione: `resource` non si toglie da solo, perché senza `page_url` OENO One e IVES resterebbero tutti `unknown` (Task 12); se è `resource` a essere rifiutato si toglie l'intero parametro `select` (Crossref restituisce allora tutti i campi), con il test aggiornato.

- [ ] **Step 1: Test che falliscono** (`respx`, risposte scritte a mano):

```python
def test_crossref_listing_fields(): ...           # 1 item con DOI maiuscolo, abstract "<jats:p>Wine  yeast</jats:p>", license vor, 2 link → Candidate con source_id minuscolo, abstract "Wine yeast", links con content_type
def test_crossref_listing_no_license_is_none(): ...   # api_license_raw None (non "unknown")
def test_crossref_listing_page_url(): ...         # item con resource.primary.URL "https://journal.example.org/article/view/1" → page_url uguale; item senza resource → None; la richiesta a /works ha "resource" in select
def test_crossref_listing_title_venue_language(): ...  # title ["<i>Wine</i> test"] → "Wine test"; container-title ["OENO One"] → venue; language "fr"; pmcid None
def test_crossref_title_mismatch_raises(): ...
def test_crossref_total_mismatch_raises_no_partial(): ...
def test_crossref_select_rejected_raises_status(): ...   # 400 → HttpStatusError, status 400
def test_europepmc_listing_fields(): ...          # record con pmcid e senza DOI → source_id "pmc123"; language "eng" → "en"
def test_europepmc_preprint_flag(): ...           # source "PPR" → is_preprint True
def test_candidate_roundtrip(): ...               # Candidate.from_dict(c.to_dict()) == c (con e senza page_url); un dict senza la chiave page_url → page_url None; idem Listing
def test_count_journal_unchanged(): ...           # count_journal con le stesse risposte di test_crossref_counts_by_license → stesso SourceCount
```

- [ ] **Step 2:** Run `uv run pytest tests/test_listing.py -v` → FAIL.
- [ ] **Step 3:** Implementare.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: elenchi dei documenti da Crossref ed Europe PMC`.

### Task 11: File grezzi e stato su disco

**Files:**
- Create: `src/oenocorpus/collect/store.py`
- Test: `tests/test_store.py`

**Interfaces:**
- Consumes: `Listing` (Task 10).
- Produces:
  - `raw_path(raw_dir: Path, source_id: str) -> Path`: `raw_dir / "docs" / (urllib.parse.quote(source_id, safe="") + ".xml")`.
  - `page_path(raw_dir: Path, source_id: str) -> Path`: `raw_dir / "pages" / (urllib.parse.quote(source_id, safe="") + ".html")`: la pagina dell'articolo letta per la sola licenza (Task 12).
  - `sha256_hex(data: bytes) -> str`.
  - `write_atomic(path: Path, data: bytes) -> None`: crea le cartelle, scrive in un file temporaneo nella stessa cartella, `fsync`, `os.replace`.
  - `class StateLog: __init__(self, path: Path)`; `append(self, event: dict) -> None` (una riga JSON con `"\n"`, `flush` e `fsync`; se il file esiste e non finisce con `"\n"` scrive prima un `"\n"`, così una riga troncata da un'interruzione non si incolla alla successiva); `latest(self) -> dict[str, dict]` (ultimo evento per `source_id`; righe non JSON ignorate e contate in `self.skipped_lines`).
  - `DONE_STATUSES = frozenset({"no-channel", "skipped-license"})`; `is_done(event: dict | None, raw_dir: Path) -> bool`: vero se lo stato è in `DONE_STATUSES`, oppure se è `ok` e il file grezzo esiste e il suo `sha256` coincide con quello dell'evento e, quando l'evento ha `page_sha256` non nullo, anche `page_path(...)` esiste con quell'impronta. `failed` non è mai "fatto".
  - `save_listing(raw_dir: Path, listing: Listing) -> None` (in `raw/listing/<collection>.json`, atomico); `load_listing(raw_dir: Path, collection: str) -> Listing | None`.

Forma di un evento (scritto da Task 12, letto da Task 13): `{"source_id", "status": "ok" | "no-channel" | "failed" | "skipped-license", "channel": "europepmc" | "crossref-xml" | null, "url", "pmcid", "sha256", "retrieved": "YYYY-MM-DD", "note", "attempts": [{"channel", "url", "outcome"}], "page_url", "page_sha256", "page_note"}`. I tre campi `page_*` riguardano la pagina dell'articolo letta per la licenza: `page_url` è l'URL richiesto (o `null` se la pagina non serviva), `page_sha256` l'impronta del file in `raw/pages/` (`null` se la pagina non è stata salvata), `page_note` l'esito in italiano ("letta", "vietata da robots.txt", "accesso negato (403)", "pagina assente (404)", "nessun URL della pagina nei metadati Crossref"; `null` se la pagina non serviva). Un evento senza queste chiavi vale come se fossero `null`.

- [ ] **Step 1: Test che falliscono.**

```python
def test_raw_path_is_safe_for_doi(tmp_path): ...       # "10.1/a/b" → file in raw/docs senza "/" nel nome, sotto tmp_path
def test_page_path_in_pages_dir(tmp_path): ...          # "10.1/a/b" → raw/pages/<nome senza "/">.html, sotto tmp_path
def test_is_done_ok_with_page_requires_page(tmp_path): ...  # ok con page_sha256: XML e pagina giusti → True; pagina cancellata → False; pagina cambiata → False; ok con page_sha256 null → la pagina non conta
def test_write_atomic_leaves_no_temp(tmp_path): ...
def test_latest_wins(tmp_path): ...                     # failed poi ok per lo stesso id → ok
def test_truncated_last_line_ignored(tmp_path): ...     # file che finisce con '{"source_id": "x", "sta' → latest senza x, skipped_lines 1
def test_append_after_truncated_line_is_readable(tmp_path): ...  # append dopo la riga troncata → il nuovo evento si legge
def test_is_done_ok_requires_matching_raw(tmp_path): ...  # ok con sha giusto → True; file cancellato → False; file cambiato → False
def test_failed_is_never_done(tmp_path): ...
def test_listing_roundtrip(tmp_path): ...
```

- [ ] **Step 2:** Run `uv run pytest tests/test_store.py -v` → FAIL.
- [ ] **Step 3:** Implementare.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: file grezzi e stato della raccolta su disco`.

### Task 12: Reperimento del testo completo

**Files:**
- Create: `src/oenocorpus/collect/fetch.py`
- Test: `tests/test_fetch.py` (usa `tests/fixtures/jats/article.xml`, `tests/fixtures/jats/namespaced.xml`, `tests/fixtures/xml/malformed.xml`, `tests/fixtures/html/article_page.html`, `tests/fixtures/html/page_no_rights.html`, `tests/fixtures/html/page_nc.html`)

**Interfaces:**
- Consumes: `get_json`, `get_bytes`, `HttpStatusError`, `CensusError`, `RobotsCache` (Task 1); `parse_xml`, `XmlError`, `MAX_XML_BYTES` (Task 1); `parse_jats`, `JatsDocument` (Task 9); `decide_license`, `LicenseDecision`, `read_page_licenses`, `PAGE_SOURCE` (Task 6); `judge`, `decidable_before_fetch`, `Verdict` (Task 7); `Candidate`, `Listing`, `list_candidates` (Task 10); `StateLog`, `raw_path`, `page_path`, `write_atomic`, `sha256_hex`, `is_done`, `save_listing`, `load_listing` (Task 11); `is_admissible`, `normalize_license`.
- Produces:
  - `EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"`.
  - `MAX_PAGE_BYTES = 5 * 1024 * 1024` (pagina dell'articolo letta per la licenza).
  - `needs_page(channel: str | None, doc: JatsDocument) -> bool`: vero se e solo se `channel == "crossref-xml"` e `doc.license_raws == []` (nessun elemento `license` in `article-meta/permissions`). Mai per `europepmc`; mai se c'è un `license` illeggibile (`[""]`).
  - `@dataclass class PageResult: data: bytes | None; url: str | None; note: str`
  - `fetch_page(client, cand: Candidate, robots: RobotsCache, *, sleep=time.sleep, clock=time.monotonic) -> PageResult`: una sola richiesta `get_bytes(cand.page_url, max_bytes=MAX_PAGE_BYTES)` (i tentativi su 429/5xx di `get_bytes` sono la stessa richiesta ripetuta, non altre pagine). `cand.page_url` assente → nessuna richiesta, nota "nessun URL della pagina nei metadati Crossref"; `robots.allowed` falso → nessuna richiesta, "vietata da robots.txt"; `HttpStatusError` 401/403 → "accesso negato (403)", nessun altro tentativo; 404 → "pagina assente (404)"; 200 → `data`, nota "letta". Un `CensusError` di rete (tentativi esauriti, oltre `MAX_PAGE_BYTES`) si propaga.
  - `license_for_event(cand: Candidate, event: dict, doc: JatsDocument, page: bytes | None) -> LicenseDecision`: la sola funzione che decide la licenza di un documento scaricato, usata da `probe_collection` e da `build` (Task 13), senza rete. Se `doc.license_raws` non è vuota: `decide_license(cand.api_license_raw, cand.api_license_source, doc.license_raws, f"JATS da {event['channel']} ({event['url']})")`. Se è vuota e `needs_page(event["channel"], doc)`: `decide_license(cand.api_license_raw, cand.api_license_source, read_page_licenses(page) if page is not None else [], f"{PAGE_SOURCE} ({event.get('page_url') or cand.page_url}){'' if page is not None else ': ' + (event.get('page_note') or 'non letta')}")`. Altrimenti (JATS di Europe PMC senza `license`): `decide_license(..., [], f"JATS da {event['channel']} ({event['url']})")`, cioè `unknown`. Pagina senza `DC.Rights` con URL di licenza → `doc_raws` vuoto → `unknown`: la sola licenza dell'API non ammette mai un testo.
  - `@dataclass class Attempt: channel: str; url: str; outcome: str`
  - `@dataclass class TextResult: status: str; data: bytes | None; channel: str | None; url: str | None; pmcid: str | None; note: str; attempts: list[Attempt]`
  - `fetch_text(client, cand: Candidate, robots: RobotsCache, *, sleep=time.sleep, clock=time.monotonic) -> TextResult`
  - `pre_exclusion(cfg, cand: Candidate, terms) -> Verdict | None`: il verdetto di `judge` con `keywords=[]` e `language=cand.language` se esclude E la decisione è possibile prima dello scaricamento (codice `preprint`, `notice`, `type`; oppure codice `relevance` con `decidable_before_fetch` vero, cioè solo per `enology-terms` con abstract); altrimenti `None`. Per OENO One e IVES nessuna esclusione per pertinenza prima dello scaricamento.
  - `process_candidate(client, cfg, cand, raw_dir: Path, state: StateLog, robots, *, today: str, sleep=..., clock=...) -> dict` (l'evento scritto).
  - `AGENT = "oenocorpus-collect"` (lo stesso nome passato a `make_client` e a `RobotsCache`).
  - `fetch_collection(client, cfg, raw_dir: Path, terms, *, limit: int | None = None, retry_failed: bool = False, retry_no_channel: bool = False, relist: bool = False, today: str | None = None, progress: Callable[[Counter], None] | None = None, agent: str = AGENT, sleep=..., clock=...) -> Counter`: crea un solo `RobotsCache(client, agent, sleep=sleep, clock=clock)` per l'esecuzione. Con `retry_no_channel` i documenti `no-channel` si ritentano (serve dopo il Task 22).
  - `PROBE_SEED = 20261212`; `select_probe(listing: Listing, cfg, terms, n: int = 5, seed: int = PROBE_SEED) -> list[Candidate]`: tra i candidati senza `pre_exclusion`, ordinati per `source_id`, `random.Random(seed).sample` di `min(n, len)` elementi.
  - `probe_collection(client, cfg, raw_dir, terms, *, n=5, seed=PROBE_SEED, today=None, agent: str = AGENT, sleep=..., clock=...) -> dict` (stesso `RobotsCache` costruito come sopra).

Canali di `fetch_text`, nell'ordine; ogni prova va in `attempts` con l'esito ("200", "404", "403", "robots: vietato", "non JATS", "oltre N byte", ...):
1. **Europe PMC.** Se il candidato non ha `pmcid`, `GET {EPMC}/search` con `query=DOI:"<doi>"`, `format=json`, `resultType=lite`; si prende il primo risultato con `pmcid` e `inEPMC == "Y"`. Con il `pmcid`, `get_bytes({EPMC}/{pmcid}/fullTextXML, max_bytes=MAX_XML_BYTES)`. Corpo presente → `status "ok"`, `channel "europepmc"`. 404 → si passa al canale 2.
2. **XML dichiarato in Crossref.** Per ogni `link` con `content_type` `application/xml` o `text/xml`: se `robots.allowed(url)` è falso → prova annotata, canale chiuso; altrimenti `get_bytes`. 200: `parse_xml`; radice con nome locale `article` (con o senza namespace predefinito) → `ok`, `channel "crossref-xml"`; radice diversa → prova "non JATS", nota "XML dichiarato in Crossref ma non JATS"; `XmlError` → `status "failed"` con "XML illeggibile: <motivo>" (come nel passo 2 di `process_candidate`). `HttpStatusError` 401 o 403 → prova "403: non si aggira", canale chiuso (nessun nuovo tentativo con altri mezzi).
3. **Nient'altro.** Se nessun canale ha dato JATS: `status "no-channel"` con `note` che dice cosa c'era. Testi fissi: "solo HTML dichiarato in Crossref: conversione non prevista in Fase 1"; "solo PDF dichiarato in Crossref: i PDF non si raccolgono"; "link Crossref di tipo non dichiarato: non seguito"; "accesso negato (403) dal sito della rivista"; "vietato da robots.txt"; "nessun canale ufficiale con testo completo (non in Europe PMC, nessun link in Crossref)". Se ci sono più motivi, uniti con `"; "`.
4. Un `CensusError` di rete (tentativi esauriti, `Retry-After` troppo lungo, oltre 20 MB) su un canale → `status "failed"` con il messaggio; gli altri canali non si provano (si ritenta con `--retry-failed`).

`process_candidate`:
1. Licenza API presente (`api_license_raw` non vuoto) e non ammessa → evento `skipped-license`, nessuno scaricamento (il documento è fuori comunque: vale la più restrittiva).
2. `fetch_text`; se `ok`, `parse_jats(data)`: `XmlError` → evento `failed` con "XML illeggibile: <motivo>" e nessun file grezzo; altrimenti `write_atomic(raw_path(...), data)` ed evento `ok` con `sha256` e `retrieved`.
2b. Se l'evento è `ok` e `needs_page(channel, doc)`: `fetch_page`. Con `data`: `write_atomic(page_path(raw_dir, source_id), data)`, `page_sha256 = sha256_hex(data)`. In ogni caso l'evento resta `ok` e porta `page_url`, `page_sha256` (o `null`) e `page_note`: la licenza la decide `license_for_event` (in `build` e nella prova), e una pagina non letta dà `unknown`. Un `CensusError` di rete sulla pagina → evento `failed` con "pagina dell'articolo: <messaggio>" (il JATS già salvato resta in `raw/docs/`; con `--retry-failed` si ripete il documento), così un guasto passeggero non lascia il documento `unknown` per sempre.
3. L'evento si scrive sempre con `state.append` prima di passare al documento successivo.

`fetch_collection`: carica l'elenco con `load_listing` (o lo rifà con `list_candidates` e `save_listing` se manca o se `relist`); per ogni candidato in ordine di `source_id`: salta se `pre_exclusion` lo esclude (nessun evento: l'esclusione la scrive `build`), salta se `is_done(state.latest().get(id), raw_dir)`, salta se l'ultimo evento è `failed` e `retry_failed` è falso; altrimenti `process_candidate`. `limit` conta solo i candidati effettivamente lavorati. Restituisce i contatori per stato (più `skipped-done`, `skipped-excluded`, `skipped-failed`). `progress` è chiamata ogni 25 documenti lavorati. Lo stato si rilegge una volta all'avvio, poi si aggiorna in memoria.

`probe_collection`: elenco come sopra, `select_probe`, `process_candidate` su ognuno (anche se già fatto: la prova vuole l'esito vero), poi per gli `ok` `parse_jats` + `license_for_event` (con la pagina letta da `raw/pages/` se l'evento ha `page_sha256`) per avere licenza del documento, da dove viene, numero di sezioni, parole e `has_body`. Restituisce `{"collection", "date", "seed", "n", "listed", "documents": [{"source_id", "doi", "pmcid", "status", "channel", "url", "note", "attempts", "page_url", "page_note", "api_license", "document_license", "license_chosen", "license_evidence", "has_body", "sections", "words"}], "summary": {stato: conteggio}}`.

- [ ] **Step 1: Test che falliscono** (`respx`; `robots.txt` finti; `sleep` nullo):

```python
def test_europepmc_candidate_uses_pmcid(): ...          # Candidate con pmcid → una chiamata a fullTextXML, status ok, channel europepmc
def test_journal_doc_found_in_europepmc_by_doi(): ...   # search lite con pmcid e inEPMC Y → fullTextXML → ok, pmcid valorizzato
def test_not_in_epmc_then_crossref_xml(): ...           # search vuota, link application/xml → 200 article.xml → ok, channel crossref-xml
def test_crossref_xml_403_is_no_channel_not_retried(): ...  # 403 → no-channel, note con "403", una sola chiamata a quell'URL
def test_robots_forbids_link(): ...                     # robots Disallow → no-channel "robots.txt", nessuna chiamata all'articolo
def test_html_only_is_no_channel(): ...                 # solo link text/html → note "solo HTML"
def test_pdf_only_is_no_channel(): ...
def test_xml_not_jats(): ...                            # 200 con <html/> → no-channel, attempts con "non JATS"
def test_network_exhausted_is_failed(): ...             # fullTextXML sempre 503 → failed
def test_malformed_xml_is_failed_and_not_saved(tmp_path): ...  # malformed.xml → evento failed "XML illeggibile", nessun file in raw/docs
def test_oversized_xml_is_failed(tmp_path, monkeypatch): ...   # MAX_XML_BYTES ridotto → failed "oltre"
def test_nc_api_license_skips_download(tmp_path): ...   # api "cc by-nc" → skipped-license, zero chiamate
def test_resume_does_not_redownload(tmp_path): ...      # primo giro: 3 candidati ok; secondo giro: 0 chiamate a fullTextXML, Counter skipped-done 3
def test_resume_after_interruption(tmp_path): ...       # primo giro interrotto (eccezione al 2° documento, simulata con side_effect KeyboardInterrupt); secondo giro scarica solo il 2° e il 3°
def test_failed_retried_only_with_flag(tmp_path): ...
def test_pre_exclusion_skips_irrelevant_with_abstract(tmp_path): ...   # Fermentation, abstract sul kimchi → nessuna chiamata, skipped-excluded 1
def test_no_abstract_is_fetched_anyway(tmp_path): ...  # abstract "" → scaricato, decide build
def test_oeno_one_never_pre_excluded(tmp_path): ...     # not-viticulture-only, abstract senza termini → scaricato lo stesso
def test_retry_no_channel_flag(tmp_path): ...           # no-channel saltato di norma, ritentato con retry_no_channel
def test_robots_cache_uses_agent(tmp_path): ...         # robots "User-agent: oenocorpus-collect\nDisallow: /" → no-channel "robots.txt"
def test_limit_counts_worked_documents(tmp_path): ...
def test_probe_is_deterministic(): ...                  # select_probe con lo stesso seed → stessa lista; n più grande dei candidati → tutti
def test_probe_report_fields(tmp_path): ...             # chiavi di "documents" come sopra, summary coerente
def test_probe_uses_page_licence(tmp_path): ...         # crossref-xml con namespaced.xml + pagina article_page.html → document_license "CC-BY-4.0", license_evidence comincia con PAGE_SOURCE

# Pagina dell'articolo, letta per la sola licenza
def test_crossref_xml_without_license_reads_page_once(tmp_path): ...  # namespaced.xml dal link Crossref, page_url con article_page.html → 1 sola chiamata alla pagina, file in raw/pages/ con sha256 = page_sha256 dell'evento, page_note "letta", evento ok
def test_page_not_read_when_jats_has_license(tmp_path): ...  # article.xml (ha un license) dal link Crossref → 0 chiamate alla pagina, page_url null
def test_page_not_read_for_unreadable_license_element(tmp_path): ...  # JATS con <license><license-p/></license> → license_raws [""] → 0 chiamate alla pagina
def test_page_not_read_for_europepmc_channel(tmp_path): ...  # namespaced.xml da fullTextXML di Europe PMC (senza license) → 0 chiamate alla pagina
def test_page_forbidden_by_robots_not_requested(tmp_path): ...  # robots "Disallow: /article/" sull'host della pagina, XML su un altro percorso permesso → 0 chiamate alla pagina, evento ok, page_note "vietata da robots.txt", nessun file in raw/pages/
def test_page_403_not_retried(tmp_path): ...            # pagina 403 → 1 sola chiamata, evento ok, page_note con "403", page_sha256 null
def test_page_missing_url(tmp_path): ...                # page_url None → 0 chiamate, page_note "nessun URL della pagina nei metadati Crossref"
def test_page_network_failure_is_failed(tmp_path): ...  # pagina sempre 503 → evento failed con "pagina dell'articolo"; con retry_failed e pagina 200 → ok con page_sha256
def test_resume_does_not_rerequest_page(tmp_path): ...  # secondo giro: 0 chiamate né all'XML né alla pagina; cancellato il file in raw/pages/ → il documento si rifà
def test_licence_for_event_page_by_crossref_by(): ...   # namespaced.xml, page article_page.html, api by/4.0 → CC-BY-4.0, mismatch None, evidence comincia con "pagina dell'articolo (DC.Rights) (https://"
def test_licence_for_event_page_by_crossref_silent(): ...  # api None → CC-BY-4.0, mismatch None
def test_licence_for_event_page_unread_crossref_by(): ...  # page None, page_note "accesso negato (403)" → unknown, mismatch con api CC-BY-4.0 e document_source che contiene "accesso negato (403)"; evidence "Crossref: <URL>" (regola di evidence del Task 6: nessun valore del documento)
def test_licence_for_event_page_without_dc_rights(): ...   # page_no_rights.html (solo il link <a> by/3.0) → unknown
def test_licence_for_event_page_nc(): ...               # page_nc.html, api by/4.0 → CC-BY-NC-4.0, mismatch
def test_licence_for_event_jats_wins_over_page(): ...   # article.xml (license by/4.0) con page_nc.html passata → CC-BY-4.0, evidence comincia con "JATS da crossref-xml": la pagina non conta se il JATS ha un license
def test_licence_for_event_europepmc_without_license(): ... # channel europepmc, namespaced.xml, api "cc by" → unknown, la pagina (anche se passata) ignorata
```

- [ ] **Step 2:** Run `uv run pytest tests/test_fetch.py -v` → FAIL.
- [ ] **Step 3:** Implementare.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: reperimento del testo da Europe PMC e canali dichiarati in Crossref`.

### Task 13: Costruzione di registro, corpus, esclusi e discordanze

**Files:**
- Create: `src/oenocorpus/collect/shards.py`, `src/oenocorpus/collect/build.py`
- Test: `tests/test_shards.py`, `tests/test_build.py`

**Interfaces:**
- Consumes: `MAX_BYTES`, `normalize_doi`, `validate_repo` (validate); `CollectionConfig`, `judge`, `load_terms` (Task 7); `parse_jats`, `JatsDocument` (Task 9); `PAGE_SOURCE` (Task 6); `is_admissible`, `normalize_license`; `Listing`, `Candidate` (Task 10); `StateLog`, `load_listing`, `raw_path`, `page_path`, `sha256_hex`, `write_atomic` (Task 11); `license_for_event`, `pre_exclusion` (Task 12).
- Produces:
  - `write_shards(directory: Path, records: list[dict], max_bytes: int = MAX_BYTES) -> tuple[list[Path], list[str]]`: cancella i `part-*.jsonl` esistenti della cartella, scrive `part-0001.jsonl`, `part-0002.jsonl`, ... (una riga per record, `json.dumps(record, ensure_ascii=False) + "\n"`, misurata in byte UTF-8); passa al frammento successivo quando la riga farebbe superare `max_bytes`; un record la cui riga da sola supera `max_bytes` non si scrive e il suo `source_id` torna nella seconda lista. Nessun frammento vuoto.
  - `class BuildError(Exception)`.
  - `build(root: Path, raw_dir: Path, configs: list[CollectionConfig], terms: Sequence[str], *, max_bytes: int = MAX_BYTES) -> dict[str, Counter]` (contatori per fonte e per esito).
  - File scritti: `sources/registry.jsonl`, `corpus/<collection>/part-NNNN.jsonl`, `sources/excluded.jsonl`, `sources/license-mismatches.jsonl`, `sources/listings.json`. Letti se esistono: `sources/dropped.json` (`{source_id: motivo}`) e `sources/held.json` (`{collection: motivo}`, fonti sospese in attesa di Ale).

Regole di `build`:
1. Le voci del registro senza `collection` (scritte a mano) restano com'erano, in testa e nello stesso ordine. Se una di loro ha lo stesso DOI o PMCID di un documento raccolto → `BuildError` che nomina entrambe; niente viene scritto.
1b. Una fonte in `sources/held.json` è sospesa: nessuna sua voce nel registro, negli esclusi o nelle discordanze, i suoi `corpus/<collection>/part-*.jsonl` cancellati, e in `sources/listings.json` la voce `{"held": motivo}` al posto dei conteggi. I suoi documenti non occupano chiavi in `seen` (rientreranno quando la sospensione si toglie). Serve a tenere fuori dal repo una fonte con un problema aperto senza perdere `raw/`.
2. Una fonte senza `raw/listing/<collection>.json` viene saltata se non ha voci nel registro né cartella in `corpus/`; se le ha → `BuildError` ("manca l'elenco grezzo di <collection>: i dati versionati non si toccano"), niente viene scritto. Così un `build` su una macchina senza `raw/` non cancella il corpus.
3. Le fonti si lavorano nell'ordine di `configs`; dentro una fonte i candidati in ordine di `source_id`. Un insieme `seen` di chiavi `doi:<doi>` e `pmcid:<PMC...>` dice chi possiede un documento: il primo che entra nel registro (con qualunque `text_status`). Il PMCID trovato in Europe PMC per un articolo di rivista (campo `pmcid` dell'evento) entra in `seen` come quello dell'elenco. Un candidato con una chiave già vista → `excluded` con `code "duplicate"` e `duplicate_of`. Gli esclusi per pertinenza non occupano chiavi.
4. Per ogni candidato non duplicato, con l'ultimo evento di `raw/state/<collection>.jsonl`:
   - se c'è un evento `ok`: il file grezzo deve esistere con lo stesso `sha256`, altrimenti `BuildError` ("file grezzo mancante o cambiato: rieseguire fetch"); se l'evento ha `page_sha256`, lo stesso vale per `page_path(...)` ("pagina dell'articolo mancante o cambiata: rieseguire fetch"); `parse_jats`; titolo, abstract (quello del JATS, o dell'elenco se il JATS non ne ha), parole chiave e lingua vengono dal JATS;
   - esclusione: con un evento `ok`, `judge` con i dati del JATS (e dell'elenco dove il JATS tace); in ogni altro caso (nessun evento, `skipped-license`, `no-channel`, `failed`) solo `pre_exclusion(cfg, cand, terms)` del Task 12, lo stesso giudizio che ha usato `fetch`: così un documento di OENO One o IVES senza JATS non viene escluso per "sola viticoltura" senza le parole chiave. Se esclude → `sources/excluded.jsonl` con `code`, `reason`, `matched`, e si passa al successivo;
   - nessun evento (e nessuna esclusione) → "non ancora tentato": né registro né esclusi (lo conta il rapporto come differenza);
   - `skipped-license` → registro, `text_status "license"`, `license = normalize_license(api_license_raw)`, `license_evidence = "<api_license_source>: <api_license_raw>"`, `text_note "licenza dichiarata dall'API: <valore>; testo non scaricato"`;
   - `no-channel` → registro, `text_status "no-channel"`, `text_note` = `note` dell'evento, licenza dall'API (`normalize_license(api_license_raw)`, `unknown` se assente) con `license_evidence` `"<api_license_source>: <api_license_raw>"` se l'API la dichiara;
   - `failed` → registro, `text_status "failed"`, `text_note` = `note`, licenza e `license_evidence` come per `no-channel`;
   - `ok` → `license_for_event(cand, event, doc, page)` (Task 12), con `page` = i byte di `page_path(...)` se l'evento ha `page_sha256`, altrimenti `None`: nessuna rete in `build`; `license` e `license_evidence` dalla decisione (per OENO One e IVES `license_evidence` comincia con "pagina dell'articolo (DC.Rights)" e porta l'URL della pagina); se `mismatch` → riga in `sources/license-mismatches.jsonl` con `collection` e `source_id`; poi `has_body` falso → `no-body` ("il JATS non contiene il corpo dell'articolo"); licenza non ammessa → `license` ("licenza del documento: <valore>"); `source_id` in `dropped.json` → `failed` con quel motivo; altrimenti `collected`, `in_corpus` vero, `retrieved` e `sha256` dall'evento, e record del corpus `{source_id, title, license, sections, tables, language}`.
5. Campi del registro: `source_id`, `title` (JATS, poi elenco, poi `"(senza titolo)"`), `authors`, `year`, `venue`, `language` (JATS, poi elenco, poi `"und"`), `doi`, `url` (`https://doi.org/<doi>`, oppure `https://europepmc.org/article/PMC/<pmcid>`, oppure per un record Europe PMC con solo l'id `med-12345678` `https://europepmc.org/article/MED/12345678`, sorgente in maiuscolo: lo schema vuole `doi` o `url`), `kind` (`review` se `article_type == "review-article"` o se `work_type` contiene "review", altrimenti `paper`), `license`, `license_evidence`, `in_corpus`, `retrieved`, `sha256`, `collection`, `pmcid`, `text_status`, `text_note`. I campi senza valore si omettono.
6. Il corpus si scrive con `write_shards(root / "corpus" / collection, records, max_bytes)`, record in ordine di `source_id`. Gli id troppo grandi tornano indietro: la loro voce del registro diventa `failed`, `in_corpus` falso, `text_note "record del corpus oltre 50 MB"`.
7. Registro, esclusi e discordanze si scrivono alla fine, in modo atomico (`write_atomic`), in ordine di fonte e poi di `source_id`. `sources/listings.json`: `{collection: {"query", "retrieved", "listed"}}`.
8. A fine `build`, `validate_repo(root)` deve restituire `[]`; altrimenti `BuildError` con i primi 20 errori (i file sono già scritti: si vede il problema con `python -m oenocorpus.validate .` e `git diff`).

- [ ] **Step 1: Test che falliscono.** `tests/test_build.py` costruisce in `tmp_path` un repo (copia di `schemas/` non serve: il validatore li legge dal pacchetto) con `raw/listing`, `raw/state`, `raw/docs` e `raw/pages` scritti dagli helper del test usando `article.xml` (titolo e licenza modificati via `bytes.replace`), `namespaced.xml` e le pagine di `tests/fixtures/html/`.

```python
# tests/test_shards.py
def test_rollover_before_limit(tmp_path): ...       # 10 record da ~100 byte, max_bytes 350 → 4 frammenti, nessuno sopra 350
def test_oversized_record_returned(tmp_path): ...   # un record da 1.000 byte con max_bytes 500 → non scritto, id restituito
def test_old_parts_removed(tmp_path): ...
def test_no_empty_part(tmp_path): ...

# tests/test_build.py
def test_collected_document_valid_repo(tmp_path): ...       # 1 ok CC BY → registro in_corpus true con retrieved/sha256, corpus/part-0001.jsonl, validate_repo == []
def test_same_doi_two_sources_one_record(tmp_path): ...     # stesso DOI in mdpi-fermentation ed europepmc → registro 1 riga (collection mdpi-fermentation), excluded 1 con duplicate_of
def test_owner_independent_of_run_order(tmp_path): ...      # eventi di europepmc scritti PRIMA di quelli della rivista → stesso risultato
def test_pmcid_duplicate_without_doi(tmp_path): ...         # record Europe PMC senza DOI con il pmcid trovato per un articolo di OENO One → duplicate
def test_api_nc_document_by_goes_out_with_mismatch(tmp_path): ...  # registro license CC-BY-NC-4.0, text_status license, riga in license-mismatches
def test_api_silent_document_by_enters(tmp_path): ...       # api_license_raw None → in corpus, nessuna discordanza
def test_page_licence_enters(tmp_path): ...                 # crossref-xml, namespaced.xml (senza license), raw/pages/ con article_page.html, api by/4.0 → in_corpus true, CC-BY-4.0, license_evidence comincia con "pagina dell'articolo (DC.Rights)", nessuna discordanza, language "fr"
def test_page_licence_crossref_silent_enters(tmp_path): ... # come sopra con api None → in corpus, nessuna discordanza
def test_page_unread_crossref_by_goes_out(tmp_path): ...    # evento ok senza page_sha256, page_note "accesso negato (403)", api by/4.0 → license unknown, text_status license, in_corpus false, riga in license-mismatches
def test_page_nc_goes_out(tmp_path): ...                    # raw/pages/ con page_nc.html, api by/4.0 → CC-BY-NC-4.0, fuori, discordanza
def test_europepmc_jats_without_license_is_unknown(tmp_path): ...  # channel europepmc, namespaced.xml, file in raw/pages/ presente per errore → ignorato, license unknown, fuori
def test_missing_page_file_raises(tmp_path): ...            # evento con page_sha256, file in raw/pages/ cancellato → BuildError "pagina dell'articolo", nulla scritto
def test_pre_excluded_without_event_goes_to_excluded(tmp_path): ...  # Fermentation, abstract sul kimchi, nessun evento → excluded relevance, non "non ancora tentato"
def test_oeno_one_no_channel_not_judged_on_relevance(tmp_path): ...  # not-viticulture-only, evento no-channel, abstract senza termini → registro no-channel, non excluded
def test_med_only_record_has_url(tmp_path): ...             # Europe PMC senza DOI né PMCID, id "med-123", evento no-channel → url "https://europepmc.org/article/MED/123", validate_repo == []
def test_no_body(tmp_path): ...                             # no_body.xml → no-body, niente corpus
def test_irrelevant_after_fulltext(tmp_path): ...           # abstract vuoto nell'elenco, JATS senza termini → excluded relevance, niente registro
def test_not_attempted_is_nowhere(tmp_path): ...            # candidato senza eventi → né registro né excluded; listings.json listed 2
def test_oversized_record_becomes_failed(tmp_path): ...     # max_bytes piccolo → failed "oltre 50 MB", in_corpus false, validate_repo == []
def test_manual_entries_preserved(tmp_path): ...            # voce a mano senza collection resta in testa
def test_manual_entry_same_doi_raises(tmp_path): ...        # BuildError, registro invariato
def test_missing_listing_with_existing_data_raises(tmp_path): ...  # corpus/oeno-one esiste, raw/listing/oeno-one.json no → BuildError, nulla cambiato
def test_missing_raw_file_raises(tmp_path): ...
def test_dropped_document(tmp_path): ...                    # dropped.json {id: "testo contiene una credenziale: escluso"} → failed con quel motivo
def test_build_is_deterministic(tmp_path): ...              # due build di fila → file identici byte per byte
def test_held_collection_left_out(tmp_path): ...            # held.json {"mdpi-fermentation": "licenza da chiarire"} → nessuna riga di quella fonte, corpus/mdpi-fermentation senza frammenti, listings.json con "held"; il suo DOI condiviso va a europepmc
def test_held_removed_restores(tmp_path): ...               # tolta la sospensione, il build torna identico a prima
```

- [ ] **Step 2:** Run `uv run pytest tests/test_shards.py tests/test_build.py -v` → FAIL.
- [ ] **Step 3:** Implementare.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: costruzione di registro, corpus a frammenti, esclusi e discordanze`.

### Task 14: Rapporto della raccolta

**Files:**
- Create: `src/oenocorpus/collect/report.py`
- Test: `tests/test_collect_report.py`

**Interfaces:**
- Consumes: `load_collection_config` (Task 7); `PAGE_SOURCE` (Task 6); i file scritti da `build` (Task 13); i file `docs/probes/<collection>.json` nel formato di `probe_collection` (Task 12).
- Produces:
  - `@dataclass class CollectionStats: collection: str; label: str; listed: int; query: str; listed_on: str; registry: int; corpus: int; license: int; no_channel: int; no_body: int; failed: int; relevance: int; duplicates: int; other_excluded: int; not_attempted: int; non_english_kept: int; mismatches: int; license_from_page: int; license_from_jats: int; words: int; bytes: int`
  - `collect_stats(root: Path) -> list[CollectionStats]` (una per voce di `sources/collection.json`, anche se a zero).
  - `render_collection_report(stats: list[CollectionStats], probes: dict[str, dict], checks: str | None) -> str`
  - `write_report(root: Path) -> int`: scrive `docs/collection.md`; restituisce 1 se c'è un'incoerenza (vedi sotto), altrimenti 0.

Da dove viene ogni numero:
- `listed`, `query`, `listed_on`: `sources/listings.json`. Una fonte con `{"held": motivo}` ha una riga che dice "sospesa: <motivo>" al posto dei numeri e non entra nei totali.
- `registry`, `license`, `no_channel`, `no_body`, `failed`, `non_english_kept` (lingua non `en` nelle fonti con regola `not-viticulture-only`): righe di `sources/registry.jsonl` con quel `collection`.
- `corpus`: record in `corpus/<collection>/*.jsonl`.
- `relevance`, `duplicates`, `other_excluded` (`preprint`, `notice`, `type`): `sources/excluded.jsonl`.
- `mismatches`: `sources/license-mismatches.jsonl`.
- `license_from_page`, `license_from_jats`: righe del registro con quel `collection` e `in_corpus` vero il cui `license_evidence` comincia rispettivamente con `PAGE_SOURCE` ("pagina dell'articolo (DC.Rights)") o con `"JATS da "` (`raw/` non è versionato: si contano dal registro).
- `not_attempted = listed - registry - relevance - duplicates - other_excluded`.
- `words`: somma di `len(text.split())` sui `text` delle sezioni e sulle tabelle dei record del corpus. `bytes`: somma delle dimensioni dei file `corpus/<collection>/*.jsonl`. MB = `bytes / 1048576`, una cifra decimale con la virgola (stessa unità di `MAX_BYTES`).

Contenuto di `docs/collection.md`, in italiano:
1. Titolo, data di generazione presa da `listings.json` (la più recente), e una riga: "Ogni numero viene dai file del repo; il rapporto si rigenera con `uv run python -m oenocorpus.collect report`."
2. Se ci sono incoerenze, una sezione "Incoerenze" in testa: `registry != corpus + license + no_channel + no_body + failed`, `not_attempted < 0`, `corpus` diverso dalle voci `collected` del registro, `license_from_page + license_from_jats != corpus`. `write_report` restituisce 1.
3. Tabella per fonte: Elencati, Nel registro, Nel corpus, Licenza dalla pagina, Licenza dal JATS, Esclusi per licenza, Senza testo (nessun canale), Senza corpo, Falliti, Esclusi per pertinenza, Duplicati, Altri esclusi, Non ancora tentati, Parole, MB, Data elenco; riga dei totali. Numeri con il punto delle migliaia come nel censimento.
4. Discordanze di licenza per fonte e rimando a `sources/license-mismatches.jsonl`.
5. "Criteri e scelte" (testo fisso): filtro per Fermentation e Beverages; criterio "sola viticoltura" per OENO One e IVES, con il numero `non_english_kept`; precedenza delle fonti nei duplicati; API muta contro documento; licenza letta dai `DC.Rights` della pagina dell'articolo quando il JATS di `crossref-xml` non ha alcun `license` (unica pagina letta, solo per la licenza; pagina non letta = `unknown`), con i totali delle colonne "Licenza dalla pagina" e "Licenza dal JATS"; HTML e PDF non convertiti.
6. "Prove su 5 documenti": per ogni `docs/probes/<collection>.json`, data, seed, e una riga per documento (stato, canale, nota).
7. "Controlli a campione": il contenuto di `docs/collection-checks.md` se esiste, altrimenti "Non ancora eseguiti."

- [ ] **Step 1: Test che falliscono.**

```python
def test_stats_from_repo_files(tmp_path): ...       # registro/corpus/esclusi/listings scritti a mano → ogni campo di CollectionStats atteso
def test_licence_source_counts(tmp_path): ...       # 3 voci in_corpus: 2 con license_evidence "pagina dell'articolo (DC.Rights) (https://...)", 1 con "JATS da europepmc (...)", più 1 voce fuori con evidence di pagina → license_from_page 2, license_from_jats 1; le due colonne nella tabella
def test_licence_source_incoherence(tmp_path): ...  # voce in_corpus con license_evidence "Crossref: ..." → non contata in nessuna delle due, sezione "Incoerenze", write_report == 1
def test_words_and_bytes_measured(tmp_path): ...    # 2 record da 3 e 5 parole + tabella da 4 → words 12; bytes = somma reale dei file
def test_not_attempted(tmp_path): ...               # listed 10, registro 4, esclusi 3 → 3
def test_incoherence_flagged(tmp_path): ...         # voce collected senza record nel corpus → sezione "Incoerenze", write_report == 1
def test_zero_sources_listed(tmp_path): ...         # fonte senza dati → riga a zero, non manca
def test_probes_section(tmp_path): ...
def test_checks_included_or_placeholder(tmp_path): ...
def test_mb_italian_format(): ...                   # 1.572.864 byte → "1,5"
def test_held_source_row(tmp_path): ...             # listings.json {"mdpi-beverages": {"held": "licenza da chiarire"}} → riga "sospesa: licenza da chiarire", totali senza quella fonte
```

- [ ] **Step 2:** Run `uv run pytest tests/test_collect_report.py -v` → FAIL.
- [ ] **Step 3:** Implementare.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: rapporto della raccolta dai file del repo`.

### Task 15: Riga di comando, prova su 5 documenti e campione

**Files:**
- Create: `src/oenocorpus/collect/__main__.py`
- Test: `tests/test_collect_cli.py`

**Interfaces:**
- Consumes: `make_client`, `CensusError`, `HttpStatusError` (Task 1); `load_collection_config`, `get_config`, `load_terms`, `ConfigError` (Task 7); `fetch_collection`, `probe_collection`, `AGENT` (Task 12); `build`, `BuildError` (Task 13); `write_report` (Task 14).
- Produces: `main(argv: list[str] | None = None, root: Path = Path(".")) -> int` con sottocomandi:
  - `probe <collection> [--n 5]`: `make_client(agent=AGENT)`, `probe_collection`, scrive `docs/probes/<collection>.json` (indentato, `ensure_ascii=False`), stampa una riga per documento (`source_id`, stato, canale, nota).
  - `fetch <collection> [--limit N] [--retry-failed] [--retry-no-channel] [--relist]`: `fetch_collection`, una riga di avanzamento ogni 25 documenti su stderr, riepilogo finale.
  - `build`: `build(root, root / "raw", configs, terms)`, stampa i contatori per fonte.
  - `report`: `write_report(root)`; exit uguale al valore restituito.
  - `sample <collection> [--n 5] [--seed 20261212] [--status STATO]`: senza rete. Senza `--status` sceglie `n` record di `corpus/<collection>/` con `random.Random(seed)` sugli `source_id` ordinati e stampa per ognuno `source_id`, `url` e `license_evidence` dal registro, licenza, e i primi 400 caratteri della prima sezione con `heading` diverso da `"Abstract"`. Con `--status no-channel` (o un altro `text_status`) sceglie tra le voci del registro di quella fonte con quello stato e stampa `source_id`, `url`, `text_note`. Con `--status excluded` sceglie tra le righe di `sources/excluded.jsonl` con `code relevance` di quella fonte e stampa `source_id`, titolo e motivo.
  - Exit: 0 riuscito; 2 per `ConfigError`, `OENOCORPUS_MAILTO` assente, collezione sconosciuta; 1 per `CensusError` sull'elenco, `BuildError` o rapporto incoerente. Messaggi d'errore su una riga. L'indirizzo di contatto non viene mai stampato.

- [ ] **Step 1: Test che falliscono.** Con `monkeypatch` su `fetch_collection`, `probe_collection`, `build`, `make_client`:

```python
def test_unknown_collection_exits_two(root, capsys): ...      # "bio-web-of-conferences" → 2, messaggio la nomina
def test_missing_mailto_exits_two(root, monkeypatch, capsys): ...
def test_probe_writes_file(root, monkeypatch): ...            # docs/probes/oeno-one.json con il dict finto
def test_fetch_passes_flags(root, monkeypatch): ...           # --limit 5 --retry-failed --retry-no-channel → argomenti ricevuti
def test_build_error_exits_one(root, monkeypatch, capsys): ...
def test_listing_error_exits_one(root, monkeypatch): ...
def test_report_subcommand(root): ...                          # scrive docs/collection.md, exit 0
def test_sample_prints_first_paragraph(root, capsys): ...     # corpus e registro scritti a mano → stampa source_id, licenza, testo della prima sezione non-abstract
def test_sample_by_status(root, capsys): ...                  # --status no-channel → solo voci no-channel, con text_note
def test_sample_excluded(root, capsys): ...                   # --status excluded → titoli e motivi degli esclusi per pertinenza
def test_sample_empty_says_so(root, capsys): ...              # nessun record → "nessun documento", exit 0
def test_mailto_never_printed(root, monkeypatch, capsys): ... # OENOCORPUS_MAILTO="tester@example.com", fetch che fallisce → stdout+stderr senza "tester@example.com"
```

- [ ] **Step 2:** Run `uv run pytest tests/test_collect_cli.py -v` → FAIL.
- [ ] **Step 3:** Implementare.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: riga di comando della raccolta`.

---

## Esecuzioni reali (Task 16-20)

Questi task li esegue il **controller**, non l'agente che scrive il codice: ogni passo è marcato `(controller)`. Partono solo dopo che i Task 1-15 sono chiusi e `uv run pytest && uv run python -m oenocorpus.validate .` esce con 0. Le fonti si eseguono una alla volta, nell'ordine dei task (riviste prima, Europe PMC per ultima): un solo registro, nessuna raccolta in parallelo. L'assegnazione dei duplicati non dipende da quest'ordine (Task 13), ma l'ordine riduce i cambiamenti del registro tra un commit e l'altro.

Esiti della prova su 5 documenti e cosa fa il controller in ciascun caso (vale per tutti i Task 16-20):

| Esito della prova | Azione |
|---|---|
| A. Almeno 1 documento su 5 `ok`, con `has_body` vero e licenza scelta ammessa | Raccolta intera. |
| B. 0 su 5 `ok`, tutti `no-channel` (solo HTML, solo PDF, 403, nessun link) | Raccolta intera lo stesso: costa poco, registra per ogni documento il motivo e trova quelli che Europe PMC ha. La fonte resta nel registro come "testo non raccolto"; il motivo va in `docs/collection-checks.md`. Nessun ripiego su pagine HTML o PDF. |
| C. `failed` per rete (tentativi esauriti, `Retry-After` oltre 120 s) | Si riprova la prova dopo un'ora. Se fallisce ancora: stop, si scrive l'errore in `docs/collection-checks.md` e si avvisa Ale; si passa alla fonte successiva. |
| D. Errore sull'elenco (titolo della rivista diverso, HTTP 400 su `select`) | Correzione come nel Task 10 (ISSN o campo di `select`, con test), commit, nuova prova. |
| E. `ok` ma con licenza del documento diversa dall'API su 2 o più documenti | Raccolta intera; il caso va in evidenza nei controlli a campione e nel messaggio ad Ale. |

Regole comuni, richiamate dai passi dei Task 16-20:

- **R1, OAI-PMH (solo riviste).** Dopo la prova, il controller cerca se la rivista dichiara un endpoint OAI-PMH: nella documentazione del sito della rivista o dell'editore (pagine "About", "For librarians", "Open access") o nel registro OpenDOAR. Non si indovinano URL. Se lo trova: `?verb=Identify` e `?verb=ListMetadataFormats`; poi, per un formato che non sia `oai_dc`, `?verb=GetRecord` su uno dei 5 documenti della prova. Annotare in `docs/collection-checks.md` endpoint, formati e se il record contiene il testo completo in JATS (`<body>` con paragrafi). Due casi: (a) testo completo JATS via OAI-PMH e la prova ha dato `no-channel` per almeno un documento → eseguire il **Task 22** prima della raccolta intera; (b) solo metadati, nessun endpoint o richieste rifiutate → annotarlo e procedere senza OAI-PMH.
- **R2, sospensione.** Se un controllo a campione trova una licenza sulla pagina diversa da quella del registro, o se la regola R4 boccia il filtro: scrivere la fonte in `sources/held.json` (`{"<collection>": "<motivo>"}`), rifare `build` e `report` (la fonte esce da registro, corpus, esclusi e discordanze; `raw/` resta), fare commit della sospensione con `git add -A sources corpus docs && git commit -m "data: <fonte> sospesa"`, avvisare Ale con il motivo e passare alla fonte successiva. La sospensione si toglie solo con la risposta di Ale.
- **R3, esito B (nessun testo).** Il corpus della fonte è vuoto: `sample` senza `--status` non stampa nulla. Al posto del controllo su licenza e paragrafo, `sample <collection> --n 5 --status no-channel`; per ognuno aprire `https://doi.org/<doi>` e confermare il motivo scritto in `text_note` (per esempio che non c'è un XML dichiarato, o che la pagina risponde 403), annotato FATTO/NON VERIFICATO.
- **R4, soglia del filtro.** Con `sample <collection> --n 10 --status excluded` e `sample <collection> --n 10`: se tra i 10 ammessi 3 o più NON sono di enologia (per OENO One e IVES: sono di sola viticoltura; per Fermentation e Beverages: non parlano di vino d'uva), oppure tra i 10 esclusi 2 o più SONO di enologia, il filtro è bocciato per quella fonte: regola R2 con motivo "criterio di pertinenza da rivedere" e, nel messaggio ad Ale, i conteggi e le due alternative (togliere `wine` e `wines` dall'elenco per quella fonte; oppure chiedere un termine nel titolo). Sotto soglia si procede e i conteggi restano nei controlli.
- **R5, commit tollerante.** Il commit di una fonte si fa con `git add -A sources docs corpus` (funziona anche se `corpus/<collection>/` non esiste, nell'esito B), poi `git status --short` per verificare che non sia entrato nulla di `raw/`, poi `git commit`. Se `scripts/guard.sh` blocca per un falso positivo nel testo di un articolo: procedura del Task 5 (`.gitleaksignore` con l'impronta per gitleaks; per gli altri pattern, togliere il documento con `sources/dropped.json` e rifare `build`); mai `--no-verify`. Push su `develop`.

### Task 16: Esecuzione reale, OENO One (controller)

**Files:**
- Create: `docs/probes/oeno-one.json`, `corpus/oeno-one/part-*.jsonl`, `sources/excluded.jsonl`, `sources/license-mismatches.jsonl`, `sources/listings.json`, `docs/collection-checks.md`, `docs/collection.md`
- Modify: `sources/registry.jsonl`

Cosa aspettarsi dal censimento: 1.967 articoli, 564 con CC BY 4.0 nei metadati Crossref (2020-2026), 1.403 senza licenza nei metadati. Dalle prove sui canali (`prove-canali.md`): Crossref dichiara per articolo un link `application/xml` (JATS senza namespace) che NON contiene alcun elemento `license`; la pagina dell'articolo (`resource.primary.URL`, `/article/view/<id>`) ha `<meta name="DC.Rights">` con l'URL by/4.0; `robots.txt` vieta solo `/cache/`. Quindi per tutti, con o senza licenza Crossref, la licenza si legge dalla pagina (Task 12, `license_for_event`): esito atteso A, con "Licenza dalla pagina" uguale a "Nel corpus" nel rapporto. Senza un JATS leggibile restano `no-channel` con licenza dall'API o `unknown`; con la pagina non letta restano `license` con `unknown`.

- [ ] **Step 1: Prova (controller).** `OENOCORPUS_MAILTO=<indirizzo, solo in variabile d'ambiente> uv run python -m oenocorpus.collect probe oeno-one`. Leggere `docs/probes/oeno-one.json`: per ogni documento canale, prove, nota. Annotare in `docs/collection-checks.md`, sezione "OENO One", l'esito (A-E della tabella sopra) con data e i 5 `source_id`, e per ciascuno `page_note` e `license_evidence` (atteso: pagina "letta", evidenza "pagina dell'articolo (DC.Rights)"). Se l'esito è B, annotare quale canale c'era (HTML, PDF, 403, niente) per ciascuno. Se i documenti sono `ok` ma la licenza scelta è `unknown` perché la pagina non si legge (403, robots) o non ha `DC.Rights` con URL di licenza: stop, annotarlo e avvisare Ale prima della raccolta intera (la fonte uscirebbe per intero). Poi regola R1 (OAI-PMH).
- [ ] **Step 2: Raccolta intera in background (controller).** `mkdir -p raw/logs && OENOCORPUS_MAILTO=... uv run python -m oenocorpus.collect fetch oeno-one > raw/logs/oeno-one.log 2>&1`, lanciato in background. Attendere la fine; poi `tail -n 5 raw/logs/oeno-one.log`. Se il riepilogo ha `failed` > 0, rilanciare una volta con `--retry-failed`. Se il processo si interrompe (macchina spenta, errore), rilanciare lo stesso comando: riparte da dove era (Task 11-12).
- [ ] **Step 3: Costruzione e controlli (controller).** `uv run python -m oenocorpus.collect build && uv run python -m oenocorpus.validate . && uv run python -m oenocorpus.collect report`. Tutti exit 0. Se `report` esce con 1, leggere la sezione "Incoerenze" e correggere la causa (bug → task di correzione con test) prima di andare avanti.
- [ ] **Step 4: Controllo a campione (controller).** `uv run python -m oenocorpus.collect sample oeno-one --n 5`. Per ognuno dei 5 documenti aprire la pagina dell'articolo (`https://doi.org/<doi>`) e confrontare: (a) licenza dichiarata sulla pagina (il `DC.Rights` nel sorgente e la dicitura visibile) contro `license` del registro, e l'URL in `license_evidence` contro la pagina aperta; (b) primo paragrafo stampato contro il primo paragrafo della pagina. Annotare per ognuno FATTO con l'URL e l'esito, o NON VERIFICATO con il motivo (es. pagina 403). Nell'esito B: regola R3 al posto di questo controllo. Poi il filtro: `sample oeno-one --n 10 --status excluded` e `sample oeno-one --n 10`; per ognuno giudicare dal titolo (e dall'abstract sulla pagina, se serve) se è di sola viticoltura; annotare i due conteggi e applicare la regola R4. Se la licenza non coincide anche per un solo documento: regola R2. Se il paragrafo non coincide (errore di conversione): task di correzione in `jats.py` con un nuovo file di prova scritto a mano che riproduce la struttura, poi di nuovo Step 3-4.
- [ ] **Step 5: Commit (controller).** `uv run python -m oenocorpus.collect report`, poi regola R5 con `git commit -m "data: raccolta OENO One"`.

### Task 17: Esecuzione reale, IVES Technical Reviews (controller)

**Files:**
- Create: `docs/probes/ives-technical-reviews.json`, `corpus/ives-technical-reviews/part-*.jsonl`
- Modify: `sources/registry.jsonl`, `sources/excluded.jsonl`, `sources/license-mismatches.jsonl`, `sources/listings.json`, `docs/collection-checks.md`, `docs/collection.md`

Cosa aspettarsi dal censimento: 211 documenti, 156 con CC BY 4.0 nei metadati, 55 senza. Rivista sulla stessa piattaforma di OENO One: l'esito della prova di OENO One è un'indicazione, non una prova; la prova si fa comunque. Dalle prove sui canali: link Crossref `text/xml` con JATS in namespace predefinito (`xmlns="http://jats.nlm.nih.gov"`, xlink con prefisso `ns2`), `xml:lang="fr"`, nessun `license`; la pagina `/article/view/<id>` ha `DC.Rights` by/4.0; `robots.txt` vieta solo `/cache/`. Esito atteso A con licenza dalla pagina; molti articoli in francese entrano come `keep-non-english` (Task 7) e il rapporto li conta.

- [ ] **Step 1: Prova (controller).** `OENOCORPUS_MAILTO=... uv run python -m oenocorpus.collect probe ives-technical-reviews`. Annotare in `docs/collection-checks.md`, sezione "IVES Technical Reviews", esito (A-E), data, i 5 `source_id`, i canali trovati, `page_note` e `license_evidence` di ciascuno. Se i documenti `ok` hanno sezioni vuote o `has_body` falso pur avendo un `body` (segno che il namespace predefinito non è letto) o licenza `unknown` per la pagina non letta: stop, correzione con test o avviso ad Ale come nel Task 16 Step 1. Poi regola R1 (OAI-PMH).
- [ ] **Step 2: Raccolta intera in background (controller).** `OENOCORPUS_MAILTO=... uv run python -m oenocorpus.collect fetch ives-technical-reviews > raw/logs/ives-technical-reviews.log 2>&1` in background; alla fine `tail -n 5` del log; con `failed` > 0 un secondo giro con `--retry-failed`; dopo un'interruzione stesso comando.
- [ ] **Step 3: Costruzione e controlli (controller).** `uv run python -m oenocorpus.collect build && uv run python -m oenocorpus.validate . && uv run python -m oenocorpus.collect report` → tutti exit 0; incoerenze come nel Task 16 Step 3 (correzione con test prima di proseguire).
- [ ] **Step 4: Controllo a campione (controller).** `uv run python -m oenocorpus.collect sample ives-technical-reviews --n 5`; per i 5 documenti licenza (`DC.Rights` della pagina e URL in `license_evidence`) e primo paragrafo contro `https://doi.org/<doi>`, annotati FATTO/NON VERIFICATO (esito B: regola R3). Filtro: `sample ives-technical-reviews --n 10 --status excluded` e `sample ives-technical-reviews --n 10`, giudizio sola viticoltura sì/no, conteggi e regola R4. Licenza discordante anche su un solo documento: regola R2. Paragrafo sbagliato: correzione in `jats.py` con nuovo file di prova e ripetizione di Step 3-4.
- [ ] **Step 5: Commit (controller).** `report`, poi regola R5 con `git commit -m "data: raccolta IVES Technical Reviews"`.

### Task 18: Esecuzione reale, Fermentation (MDPI) (controller)

**Files:**
- Create: `docs/probes/mdpi-fermentation.json`, `corpus/mdpi-fermentation/part-*.jsonl`
- Modify: `sources/registry.jsonl`, `sources/excluded.jsonl`, `sources/license-mismatches.jsonl`, `sources/listings.json`, `docs/collection-checks.md`, `docs/collection.md`

Cosa aspettarsi dal censimento: 4.483 articoli, tutti CC BY 4.0 nei metadati; la maggior parte non è di vino e deve finire in `excluded` con `code relevance`. Dalle prove sui canali (punto 4 delle conseguenze, `prove-canali.md`): Crossref dichiara solo il PDF, l'indirizzo `/xml` dà 403 o una pagina HTML, OAI-PMH offre solo metadati, e la rivista non è in Europe PMC con testo completo. Esito atteso B: la fonte resta nel registro come riferimento (`in_corpus` falso, `text_status no-channel`, nota "solo PDF dichiarato in Crossref: i PDF non si raccolgono"), salvo che la prova trovi un canale; questo task resta come prova che lo documenta. Gli articoli MDPI di enologia presenti in PMC entrano dalla fonte Europe PMC. La pagina dell'articolo non si legge (si legge solo per un JATS di `crossref-xml`); e anche quando si legge contano solo i `meta name="DC.Rights"`, mai i link `<a>` come il by/3.0 estraneo delle pagine MDPI (test in Task 6).

- [ ] **Step 1: Prova (controller).** `OENOCORPUS_MAILTO=... uv run python -m oenocorpus.collect probe mdpi-fermentation`. Annotare in `docs/collection-checks.md`, sezione "Fermentation (MDPI)", esito (A-E), data, i 5 `source_id`, i canali (Europe PMC, XML dichiarato in Crossref, solo HTML o PDF) e quanti dei candidati dell'elenco hanno un abstract (dal campo `listed` e dal file grezzo: `uv run python -c "import json; d=json.load(open('raw/listing/mdpi-fermentation.json')); print(sum(1 for c in d['candidates'] if c['abstract']), len(d['candidates']))"`). Poi regola R1 (OAI-PMH).
- [ ] **Step 2: Raccolta intera in background (controller).** `OENOCORPUS_MAILTO=... uv run python -m oenocorpus.collect fetch mdpi-fermentation > raw/logs/mdpi-fermentation.log 2>&1` in background; alla fine `tail -n 5`; `--retry-failed` una volta se `failed` > 0; dopo un'interruzione stesso comando.
- [ ] **Step 3: Costruzione e controlli (controller).** `build`, `validate`, `report` → exit 0; incoerenze corrette con test prima di proseguire.
- [ ] **Step 4: Controllo a campione (controller).** `sample mdpi-fermentation --n 5`: licenza e primo paragrafo contro `https://doi.org/<doi>`, FATTO/NON VERIFICATO (esito B: regola R3). Filtro: `sample mdpi-fermentation --n 10 --status excluded` e `sample mdpi-fermentation --n 10`, giudicati dal titolo (vino d'uva sì/no, annotando a parte i vini di frutta o di riso), conteggi e regola R4. Licenza discordante: regola R2. Paragrafo sbagliato: correzione con test e ripetizione.
- [ ] **Step 5: Commit (controller).** `report`, poi regola R5 con `git commit -m "data: raccolta Fermentation (MDPI)"`.

### Task 19: Esecuzione reale, Beverages (MDPI) (controller)

**Files:**
- Create: `docs/probes/mdpi-beverages.json`, `corpus/mdpi-beverages/part-*.jsonl`
- Modify: `sources/registry.jsonl`, `sources/excluded.jsonl`, `sources/license-mismatches.jsonl`, `sources/listings.json`, `docs/collection-checks.md`, `docs/collection.md`

Cosa aspettarsi dal censimento: 1.099 articoli (1.098 CC BY 4.0, 1 CC BY 3.0 nei metadati); rivista di bevande in generale, filtro attivo. Come per Fermentation (Task 18): le prove sui canali non trovano un canale ufficiale leggibile da macchina (solo PDF in Crossref; in Europe PMC con testo completo 1 solo record); esito atteso B, fonte nel registro come riferimento, salvo che la prova trovi un canale.

- [ ] **Step 1: Prova (controller).** `OENOCORPUS_MAILTO=... uv run python -m oenocorpus.collect probe mdpi-beverages`. Annotare in `docs/collection-checks.md`, sezione "Beverages (MDPI)", esito (A-E), data, i 5 `source_id`, i canali e la quota di candidati con abstract (`uv run python -c "import json; d=json.load(open('raw/listing/mdpi-beverages.json')); print(sum(1 for c in d['candidates'] if c['abstract']), len(d['candidates']))"`). Poi regola R1 (OAI-PMH).
- [ ] **Step 2: Raccolta intera in background (controller).** `OENOCORPUS_MAILTO=... uv run python -m oenocorpus.collect fetch mdpi-beverages > raw/logs/mdpi-beverages.log 2>&1` in background; `tail -n 5` alla fine; `--retry-failed` una volta se serve; dopo un'interruzione stesso comando.
- [ ] **Step 3: Costruzione e controlli (controller).** `build`, `validate`, `report` → exit 0; incoerenze corrette con test.
- [ ] **Step 4: Controllo a campione (controller).** `sample mdpi-beverages --n 5`: licenza e primo paragrafo contro `https://doi.org/<doi>`. Esito B: regola R3. Filtro: `sample mdpi-beverages --n 10 --status excluded` e `sample mdpi-beverages --n 10`, giudicati dal titolo (vino d'uva sì/no), conteggi e regola R4. Licenza discordante: regola R2. Paragrafo sbagliato: correzione con test.
- [ ] **Step 5: Commit (controller).** `report`, poi regola R5 con `git commit -m "data: raccolta Beverages (MDPI)"`.

### Task 20: Esecuzione reale, Europe PMC open access (controller)

**Files:**
- Create: `docs/probes/europepmc-oa-enology.json`, `corpus/europepmc-oa-enology/part-*.jsonl`
- Modify: `sources/registry.jsonl`, `sources/excluded.jsonl`, `sources/license-mismatches.jsonl`, `sources/listings.json`, `docs/collection-checks.md`, `docs/collection.md`

Cosa aspettarsi dal censimento: 1.438 record (1.282 ammessi per l'API, 47 NC, 101 ND, 8 altro); media misurata su 30 testi: 7.812 parole. Una parte dei record sono articoli di Fermentation, Beverages o OENO One già raccolti: devono finire in `excluded` con `code duplicate`. I 148 NC e ND finiscono nel registro come `license` senza scaricare il testo.

- [ ] **Step 1: Prova (controller).** `OENOCORPUS_MAILTO=... uv run python -m oenocorpus.collect probe europepmc-oa-enology`. Annotare in `docs/collection-checks.md`, sezione "Europe PMC", esito (A-E), data, i 5 `source_id`.
- [ ] **Step 2: Raccolta intera in background (controller).** `OENOCORPUS_MAILTO=... uv run python -m oenocorpus.collect fetch europepmc-oa-enology > raw/logs/europepmc-oa-enology.log 2>&1` in background; `tail -n 5` alla fine; `--retry-failed` una volta se serve; dopo un'interruzione stesso comando.
- [ ] **Step 3: Costruzione e controlli (controller).** `build`, `validate`, `report` → exit 0; incoerenze corrette con test.
- [ ] **Step 4: Controllo a campione (controller).** `sample europepmc-oa-enology --n 5`: licenza e primo paragrafo contro la pagina `https://europepmc.org/article/PMC/<pmcid>` (e la pagina dell'editore se il DOI c'è). Duplicati: prendere 5 righe di `sources/excluded.jsonl` con `code duplicate` e `collection` `europepmc-oa-enology` e verificare che `duplicate_of` sia nel registro con un'altra `collection` e lo stesso DOI o PMCID. Discordanze: leggere `sources/license-mismatches.jsonl` e annotare quante sono e di che tipo (le coppie `api_license`/`document_license` più frequenti). Licenza discordante col sito su un documento del corpus: regola R2. Paragrafo sbagliato: correzione con test. (Nessun filtro locale per questa fonte: la regola R4 non si applica.)
- [ ] **Step 5: Commit (controller).** `report`, poi regola R5 con `git commit -m "data: raccolta Europe PMC open access"`.

### Task 21: Rapporto finale, README e punto di controllo

**Files:**
- Modify: `README.md`, `docs/collection.md`, `docs/collection-checks.md`

- [ ] **Step 1: Ricostruzione da zero (controller).** `uv run python -m oenocorpus.collect build && uv run python -m oenocorpus.collect report && git status --short`. Atteso: nessuna modifica rispetto all'ultimo commit (il `build` è deterministico). Una modifica vuol dire che un'esecuzione precedente non era stata ricostruita: si guarda il diff e si fa commit con il motivo.
- [ ] **Step 2: Verifiche (controller).** Tutti con exit 0 e l'esito annotato in fondo a `docs/collection-checks.md`, sezione "Chiusura":
  - `uv run pytest -v`;
  - `uv run python -m oenocorpus.validate .`;
  - `scripts/guard.sh` (storia intera, gitleaks compreso);
  - `find corpus -name '*.jsonl' -size +50M` → nessun risultato;
  - `du -sh corpus .git` (annotare i due valori: dimensione del corpus e del repo);
  - `git diff --stat eb3cf7e -- docs/census.md docs/census-data.json` → vuoto (il censimento non è stato toccato);
  - nel rapporto "Non ancora tentati" a 0 per ogni fonte; se non lo è, si rilancia `fetch` per quella fonte e si rifanno build e rapporto.
- [ ] **Step 3: README.** Sostituire la riga "Status: early." con una sezione "Stato" in inglese: Fase 0 (censimento) chiusa; Fase 1 (raccolta) chiusa in attesa di revisione, con documenti nel corpus, parole e MB copiati da `docs/collection.md` e il rimando a quel file; come rigenerare (`build`, `report`); dove stanno registro, esclusi e discordanze; che `raw/` non è versionato e serve a ricostruire; la procedura per i falsi positivi della guardia (Task 5). Nessun indirizzo, nessun percorso assoluto.
- [ ] **Step 4: Commit.** `git add README.md docs/collection.md docs/collection-checks.md && git commit -m "docs: raccolta del corpus, rapporto e stato"`. Push su `develop`.
- [ ] **Step 5: Punto di controllo.** Fermarsi e consegnare ad Ale quanto elencato sotto. Nessuna estrazione di fatti (Fase 2) parte prima della sua risposta.

### Task 22 (condizionale): Canale OAI-PMH con testo JATS

Si esegue solo se la regola R1 trova, per una rivista, un endpoint OAI-PMH con un formato di metadati che contiene il testo completo in JATS, e solo per quella rivista. Si esegue tra lo Step 1 e lo Step 2 del suo task di esecuzione reale (lo implementa l'agente che scrive il codice; il controller gli passa endpoint e formato annotati in `docs/collection-checks.md`). Se nessuna rivista ha un endpoint del genere, il task non si esegue e `docs/collection-checks.md` lo dice nella sezione "Chiusura".

**Files:**
- Create: `src/oenocorpus/collect/oai.py`
- Modify: `src/oenocorpus/collect/config.py`, `src/oenocorpus/collect/fetch.py`, `src/oenocorpus/collect/__main__.py`, `sources/collection.json`
- Test: `tests/test_oai.py`, `tests/fixtures/oai/listrecords_page1.xml`, `tests/fixtures/oai/listrecords_page2.xml`, `tests/fixtures/oai/error.xml`

**Interfaces:**
- Consumes: `get_bytes`, `RobotsCache`, `CensusError` (Task 1); `parse_xml` (Task 1); `normalize_doi`; `write_atomic` (Task 11); `fetch_text` (Task 12).
- Produces:
  - `CollectionConfig` con due campi facoltativi in più: `oai_base_url: str | None = None`, `oai_metadata_prefix: str | None = None` (entrambi o nessuno, altrimenti `ConfigError`).
  - `harvest_oai(client, base_url: str, metadata_prefix: str, *, sleep=time.sleep, clock=time.monotonic) -> Iterator[tuple[str | None, bytes]]`: `ListRecords` con `resumptionToken` fino all'ultimo; per ogni record non cancellato (`header/@status != "deleted"`) restituisce il DOI (`article-id[@pub-id-type="doi"]`, normalizzato, o `None`) e l'elemento `article` serializzato. Risposta `<error code="noRecordsMatch">` → nessun record; altri `<error>` → `CensusError` con codice e testo.
  - `oai_dir(raw_dir: Path, collection: str) -> Path` (`raw/oai/<collection>/`); `harvest_to_raw(client, cfg, raw_dir, robots: RobotsCache, *, sleep, clock) -> int`: se `robots.allowed(base_url)` è falso → `CensusError("vietato da robots.txt")`; altrimenti salva ogni `article` con DOI in `oai_dir/<quote(doi)>.xml` (atomico) e restituisce quanti.
  - `fetch_text(..., oai_dir: Path | None = None)`: nuovo canale `oai-jats` tra Europe PMC e i link Crossref: se `oai_dir/<quote(doi)>.xml` esiste, il suo contenuto è il testo (`url` = `base_url` con `verb=ListRecords&metadataPrefix=<prefix>`).
  - CLI: `oai <collection>` → `harvest_to_raw`, stampa quanti record; exit 2 se la fonte non ha `oai_base_url`.

- [ ] **Step 1: Test che falliscono** (`respx`, file OAI scritti a mano con due record JATS inventati per pagina, un record `deleted` e un `resumptionToken` sulla prima pagina):

```python
def test_harvest_follows_resumption_token(): ...   # 2 pagine → 3 record (il deleted escluso), DOI normalizzati
def test_no_records_match_is_empty(): ...
def test_other_oai_error_raises(): ...             # code "badArgument" → CensusError con "badArgument"
def test_robots_blocks_harvest(tmp_path): ...
def test_fetch_uses_oai_channel(tmp_path): ...     # Europe PMC 404, file in oai_dir → status ok, channel "oai-jats"
def test_config_oai_fields_both_or_none(tmp_path): ...
```

- [ ] **Step 2:** Run `uv run pytest tests/test_oai.py -v` → FAIL.
- [ ] **Step 3:** Implementare; aggiungere `oai_base_url` e `oai_metadata_prefix` alla voce della rivista in `sources/collection.json` con i valori annotati da R1.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: canale OAI-PMH con JATS per <rivista>`.
- [ ] **Step 6 (controller).** `OENOCORPUS_MAILTO=... uv run python -m oenocorpus.collect oai <collection>`, poi `probe <collection>` di nuovo (l'esito va aggiornato in `docs/collection-checks.md`), poi si riprende lo Step 2 del task della rivista; se la raccolta era già stata fatta, `fetch <collection> --retry-no-channel`.

## Punto di controllo

A raccolta finita Ale deve vedere, tutto su `develop`:

1. `docs/collection.md`: per ogni fonte elencati, nel registro, nel corpus, esclusi per licenza, senza testo (nessun canale, senza corpo), falliti, esclusi per pertinenza, duplicati, non ancora tentati (a 0), parole e MB misurati; totali; nessuna sezione "Incoerenze".
2. Per ogni fonte l'esito della prova su 5 documenti (`docs/probes/*.json`) e quali fonti sono rimaste "testo non raccolto" e perché (solo HTML, solo PDF, 403, nessun canale). Se una fonte è tutta `no-channel`, la decisione da prendere: lasciarla come solo riferimento o pianificare un convertitore HTML in una fase a parte.
3. `docs/collection-checks.md`: i 25 controlli a campione (5 per fonte) con licenza e primo paragrafo, FATTO o NON VERIFICATO; per OENO One e IVES il conteggio degli errori del criterio "sola viticoltura" su 10 + 10; per Fermentation e Beverages quello del filtro (vini non d'uva compresi).
4. `sources/license-mismatches.jsonl`: quante discordanze e di che tipo, con la regola applicata; e nel rapporto, per fonte, quanti documenti del corpus hanno la licenza letta dalla pagina dell'articolo (`DC.Rights`) e quanti dal JATS.
5. Dimensione del corpus e del repo (`du -sh corpus .git`): con i testi nel repo, è il numero su cui decidere se la scelta "niente Hugging Face" regge.
6. Le scelte contestabili di questo piano (sotto), ognuna da confermare o cambiare.

### Scelte contestabili

- Nuova dipendenza `defusedxml` per leggere l'XML remoto.
- OENO One e IVES: "sola viticoltura" = nessun termine dell'elenco (che contiene `wine`) in titolo, abstract e parole chiave; criterio largo.
- Fermentation e Beverages: l'elenco contiene `wine` e `wines`, quindi entrano anche vini di frutta e di riso.
- Articoli non in inglese di OENO One e IVES entrano senza filtro.
- Se l'API non dichiara la licenza, decide il documento; se l'API la dichiara senza versione, conta il documento per la versione.
- Per i JATS di `crossref-xml` senza alcun elemento `license` (tutti quelli di OENO One e IVES visti nelle prove) la licenza del documento si legge dai `meta name="DC.Rights"` della pagina dell'articolo dell'editore (`resource.primary.URL`), contando solo i valori che sono URL di licenza Creative Commons: la si considera "verificata sul documento stesso" come chiede la spec. È l'unica pagina HTML letta, una per documento, salvata in `raw/pages/`; se non si legge, il documento resta fuori (`unknown`), anche con Crossref CC BY. Per un JATS di Europe PMC senza `license` la pagina non si legge: `unknown`.
- Licenza in prosa senza versione ("Creative Commons Attribution License") = `unknown`, fuori.
- HTML e PDF non si convertono in questa fase: quelle fonti restano "testo non raccolto".
- `robots.txt` si applica ai siti delle riviste (link XML e pagina dell'articolo letta per la licenza), non alle API documentate di Crossref ed Europe PMC.
- Preprint di Europe PMC esclusi (c'è o ci sarà la versione pubblicata).
- Figure con licenza propria non ammessa tolte dal testo.
- Nei duplicati vince la rivista sull'aggregatore (ordine di `sources/collection.json`).
- `Retry-After` oltre 120 s: il documento fallisce e si ritenta dopo, invece di aspettare.
- L'irrobustimento rimandato dalla Fase 0 è diviso in cinque task (1-5) invece di uno, perché un revisore possa approvarne uno e respingerne un altro; tutti precedono ogni raccolta.
- I documenti che l'API dichiara NC o ND non si scaricano: la loro licenza non viene letta dal documento (la più restrittiva li terrebbe fuori comunque).
- Soglia del controllo sul filtro (R4): 3 ammessi sbagliati o 2 esclusi sbagliati su 10 sospendono la fonte.
