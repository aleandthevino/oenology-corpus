# oenology-corpus: fondamenta e censimento (Fase 0) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mettere in piedi gli schemi e i controlli automatici del repo e produrre il censimento delle fonti aperte (`docs/census.md`), su cui Ale decide l'elenco delle fonti.

**Architecture:** Pacchetto Python `oenocorpus` con tre parti: licenze (elenco chiuso e normalizzazione), validatore (schemi JSON + controlli incrociati su registro, corpus e fatti), censimento (client Crossref ed Europe PMC che contano documenti per licenza, più generatore del report). I dati stanno in file JSONL versionati; nessun database.

**Tech Stack:** Python >= 3.11 , `uv` per ambiente e dipendenze, `jsonschema`, `httpx`, `pytest`, `respx` (finte risposte HTTP nei test), GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-10-oenology-corpus-design.md`

**Fuori da questo piano:** Fase 1 (raccolta), Fase 2 e 3 (fatti). Dipendono dall'elenco fonti che Ale conferma dopo il censimento, quindi avranno un piano loro.

## Global Constraints

- Commit con l'identità impostata nel config locale del repo (nome dell'autore e indirizzo noreply di GitHub). `scripts/guard.sh` rifiuta ogni altra firma.
- Tutto il lavoro va su `develop`, con push a ogni task concluso. Mai push o merge su `main`: lo fa Ale dopo la revisione.
- `scripts/guard.sh` deve passare prima di ogni commit e push (gli hook in `.githooks/` lo eseguono da soli; mai `--no-verify`).
- Licenze ammesse nel corpus: `CC-BY-4.0`, `CC-BY-SA-4.0`, `CC0-1.0`, `public-domain`, `eu-reuse`. Tutte le altre: solo riferimento.
- Elenco chiuso completo dei valori di `license`: i cinque sopra più `CC-BY-3.0`, `CC-BY-NC-4.0`, `CC-BY-NC-SA-4.0`, `CC-BY-NC-ND-4.0`, `CC-BY-ND-4.0`, `all-rights-reserved`, `unknown`. `CC-BY-3.0` è ammessa (stessa famiglia, aggiunta rispetto alla spec perché molti articoli vecchi la usano).
- Raccolta solo da API ufficiali, massimo 5 richieste al secondo per servizio, `User-Agent: oenology-corpus/0.1 (mailto:$OENOCORPUS_MAILTO)`. L'indirizzo sta nella variabile d'ambiente, mai nel codice.
- Nessun file sopra 50 MB.
- Nessun numero nel report che non venga da una risposta API salvata: ogni conteggio ha accanto la data e la query che lo ha prodotto.
- Codice MIT (`LICENSE`), dati CC BY 4.0 (`LICENSE-DATA`).

## Review Focus

1. Licenza scritta in forme diverse (`http://creativecommons.org/licenses/by/4.0`, `https://.../by/4.0/legalcode`, `cc by`, `CC BY 4.0`): deve normalizzarsi allo stesso valore; una forma non riconosciuta diventa `unknown`, mai ammessa. Test in Task 1.
2. Stesso DOI scritto con prefisso `https://doi.org/`, maiuscole o spazi: deve contare come duplicato. Test in Task 2.
3. Citazione (`quote`) che differisce dal testo solo per a-capo e spazi multipli: deve passare; se differisce per una cifra o una parola: deve fallire. Test in Task 2.
4. API che risponde 429 o 5xx a metà paginazione: il censimento riprova 3 volte e poi fallisce con errore; non scrive mai un report con conteggi parziali. Test in Task 4.
5. Record Crossref senza campo `license`, o ISSN che punta a una rivista diversa da quella attesa: il primo conta come `unknown`; il secondo ferma il censimento per quella fonte con un errore che nomina titolo atteso e titolo trovato. Test in Task 4.

---

### Task 1: Scaffold e modulo licenze

**Files:**
- Create: `pyproject.toml`, `LICENSE`, `LICENSE-DATA`, `README.md`, `.gitignore`
- Create: `src/oenocorpus/__init__.py`, `src/oenocorpus/licenses.py`
- Test: `tests/test_licenses.py`

**Interfaces:**
- Produces: `LICENSES: frozenset[str]` (i 12 valori dell'elenco chiuso), `ADMISSIBLE: frozenset[str]` (i 5 ammessi più `CC-BY-3.0`), `normalize_license(raw: str | None) -> str`, `is_admissible(license: str) -> bool`.

- [ ] **Step 1: Scaffold.** `pyproject.toml` con pacchetto `oenocorpus` in `src/`, `requires-python = ">=3.11"`, dipendenze `jsonschema`, `httpx`; gruppo dev `pytest`, `respx`. `.gitignore`: `.venv/`, `__pycache__/`, `raw/`, `.env`. `README.md`: tre righe su cosa è il repo e le due licenze. `git config user.name` e `user.email` locali come da Global Constraints. Run: `uv sync` → termina senza errori.

- [ ] **Step 2: Test che fallisce.**

```python
import pytest
from oenocorpus.licenses import normalize_license, is_admissible, LICENSES

@pytest.mark.parametrize("raw,expected", [
    ("http://creativecommons.org/licenses/by/4.0", "CC-BY-4.0"),
    ("https://creativecommons.org/licenses/by/4.0/legalcode", "CC-BY-4.0"),
    ("CC BY 4.0", "CC-BY-4.0"),
    ("cc by", "CC-BY-4.0"),
    ("https://creativecommons.org/licenses/by/3.0/", "CC-BY-3.0"),
    ("https://creativecommons.org/licenses/by-nc-nd/4.0/", "CC-BY-NC-ND-4.0"),
    ("cc by-nc", "CC-BY-NC-4.0"),
    ("https://creativecommons.org/publicdomain/zero/1.0/", "CC0-1.0"),
    ("https://www.elsevier.com/tdm/userlicense/1.0/", "unknown"),
    ("", "unknown"),
    (None, "unknown"),
])
def test_normalize(raw, expected):
    assert normalize_license(raw) == expected

def test_admissible():
    assert is_admissible("CC-BY-4.0") and is_admissible("CC-BY-3.0") and is_admissible("eu-reuse")
    assert not is_admissible("CC-BY-NC-4.0")
    assert not is_admissible("CC-BY-ND-4.0")
    assert not is_admissible("unknown")

def test_normalize_always_in_closed_list():
    assert normalize_license("qualunque cosa") in LICENSES
```

- [ ] **Step 3:** Run `uv run pytest tests/test_licenses.py -v` → FAIL (modulo inesistente).
- [ ] **Step 4:** Implementare `licenses.py`. Una forma senza numero di versione vale 4.0. `all-rights-reserved`, `public-domain` ed `eu-reuse` non si deducono mai da una stringa: si assegnano solo a mano nel registro.
- [ ] **Step 5:** Run `uv run pytest tests/test_licenses.py -v` → PASS.
- [ ] **Step 6:** Commit `feat: scaffold e modulo licenze`.

### Task 2: Schemi e validatore

**Files:**
- Create: `schemas/source.schema.json`, `schemas/document.schema.json`, `schemas/fact.schema.json`
- Create: `src/oenocorpus/validate.py`, `src/oenocorpus/units.py`
- Create: `sources/registry.jsonl`, `corpus/.gitkeep`, `facts/.gitkeep` (registro vuoto)
- Test: `tests/test_validate.py`, `tests/fixtures/` (un repo finto valido in `ok/`, costruito dai test per i casi rotti)

**Interfaces:**
- Consumes: `LICENSES`, `is_admissible` da Task 1.
- Produces: `validate_repo(root: Path) -> list[str]` (elenco di errori leggibili, vuoto se tutto a posto); `normalize_doi(raw: str) -> str`; `UNITS: frozenset[str]`; CLI `python -m oenocorpus.validate [root]` con exit code 1 se ci sono errori, stampandoli uno per riga.

Campi degli schemi: esattamente quelli della spec, sezioni "Registro fonti", "Corpus" e "Fatti", con gli enum scritti lì per `kind`, `phase`, `wine_types`, `evidence_type`, `verification`. `additionalProperties: false`. In `source`: almeno uno tra `doi` e `url`. In `fact`: `quote` con `maxLength: 300`.

`UNITS` = `g/hL`, `mg/L`, `g/L`, `mL/hL`, `g/100kg`, `mL/100kg`, `mg/kg`, `°C`, `%vol`, `pH`, `NTU`, `meq/L`, `bar`, `min`, `h`, `d`, `CFU/mL`, `cells/mL`, `°Brix`, `°Babo`, `ratio`.

- [ ] **Step 1: Test che falliscono.** Una funzione di test per controllo; ognuna parte dal repo finto valido, rompe una cosa sola e verifica che `validate_repo` restituisca un errore che nomina il file e il record:

```python
def test_valid_repo_has_no_errors(ok_repo): assert validate_repo(ok_repo) == []
def test_schema_violation(ok_repo): ...            # source senza title
def test_in_corpus_requires_admissible_license(ok_repo): ...  # CC-BY-NC-4.0 con in_corpus true
def test_in_corpus_requires_license_evidence(ok_repo): ...
def test_corpus_doc_must_be_in_registry_with_in_corpus_true(ok_repo): ...
def test_duplicate_doi(ok_repo):                   # "10.1234/AB.1" e "https://doi.org/10.1234/ab.1 "
def test_fact_points_to_missing_source(ok_repo): ...
def test_quote_matches_ignoring_whitespace(ok_repo):  # testo "25 g/hL\n  of DAP", quote "25 g/hL of DAP" → nessun errore
def test_quote_with_changed_digit_fails(ok_repo):     # quote "35 g/hL of DAP" → errore
def test_quote_forbidden_for_reference_only_source(ok_repo): ...
def test_unit_not_in_closed_list(ok_repo): ...     # "gr/q.le"
def test_file_over_50mb(ok_repo): ...
def test_blank_lines_and_trailing_newline_are_ignored(ok_repo): ...
def test_invalid_json_line_reports_line_number(ok_repo): ...
```

- [ ] **Step 2:** Run `uv run pytest tests/test_validate.py -v` → FAIL.
- [ ] **Step 3:** Implementare. Confronto della citazione: su entrambi i lati normalizzazione Unicode NFC e riduzione di ogni sequenza di spazi e a-capo a uno spazio, poi ricerca come sottostringa nel testo concatenato di `sections` e `tables` del documento. `normalize_doi`: toglie spazi, prefissi `https://doi.org/`, `http://dx.doi.org/`, `doi:`, e mette in minuscolo.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS. Run `uv run python -m oenocorpus.validate .` → exit 0 sul repo vero (registro vuoto).
- [ ] **Step 5:** Commit `feat: schemi e validatore`.

### Task 3: CI

**Files:**
- Create: `.github/workflows/ci.yml`

- [ ] **Step 1:** Workflow su `push` e `pull_request`: checkout, `astral-sh/setup-uv`, `uv sync`, `uv run pytest`, `uv run python -m oenocorpus.validate .`. Nessun segreto, nessuna chiamata di rete nei test. Action fissate per SHA, `permissions: contents: read`.
- [ ] **Step 2:** Verifica locale: `uv run pytest && uv run python -m oenocorpus.validate .` → entrambi exit 0. Dopo il push su `develop`: `gh run list --branch develop --limit 1` → conclusione `success`.
- [ ] **Step 3:** Commit `ci: test e validazione a ogni modifica`.

### Task 4: Client del censimento

**Files:**
- Create: `src/oenocorpus/census/__init__.py`, `src/oenocorpus/census/http.py`, `src/oenocorpus/census/crossref.py`, `src/oenocorpus/census/europepmc.py`
- Create: `sources/candidates.json`
- Test: `tests/test_census_clients.py`

**Interfaces:**
- Consumes: `normalize_license` da Task 1.
- Produces:
  - `get_json(client: httpx.Client, url: str, params: dict) -> dict`: limita a 5 richieste/s, su 429 e 5xx riprova 3 volte con attesa 2, 4, 8 s, poi solleva `CensusError`.
  - `@dataclass SourceCount: source_id: str; label: str; query: str; retrieved: str; total: int; by_license: dict[str, int]; words_sampled: int | None; sample_size: int`
  - `crossref.count_journal(client, issn: str, expected_title: str, from_year: int | None = None) -> SourceCount`
  - `europepmc.count_query(client, source_id: str, label: str, query: str, sample_size: int = 30) -> SourceCount`
  - `CensusError(Exception)`

`sources/candidates.json`: elenco di voci `{source_id, label, via: "crossref"|"europepmc", issn?, expected_title?, query?}`. Voci iniziali:

| source_id | via | ISSN (da verificare) | expected_title |
|---|---|---|---|
| `oeno-one` | crossref | 2494-1271 | OENO One |
| `ives-technical-reviews` | crossref | 2680-4905 | IVES Technical Reviews, vine and wine |
| `bio-web-of-conferences` | crossref | 2117-4458 | BIO Web of Conferences |
| `mdpi-fermentation` | crossref | 2311-5637 | Fermentation |
| `mdpi-beverages` | crossref | 2306-5710 | Beverages |
| `europepmc-oa-enology` | europepmc | | |

Gli ISSN vengono dalla memoria di chi ha scritto il piano e non sono verificati: per questo `count_journal` chiama prima `https://api.crossref.org/journals/{issn}` e confronta il titolo. Se non coincide (confronto senza maiuscole, per inclusione), `CensusError` con titolo atteso e trovato; l'ISSN giusto si cerca allora su `https://api.crossref.org/journals?query=<titolo>` e si corregge il file.

Query Europe PMC: `(TITLE_ABS:(winemaking OR oenology OR enology OR "wine fermentation" OR "grape must" OR "malolactic fermentation" OR "wine yeast" OR "wine stabilization" OR "wine fining")) AND OPEN_ACCESS:y`. Endpoint `https://www.ebi.ac.uk/europepmc/webservices/rest/search` con `format=json`, `resultType=core`, `pageSize=1000`, paginazione con `cursorMark`. Licenza dal campo `license` del record. Stima parole: per i primi `sample_size` record con `pmcid`, scarica `/{pmcid}/fullTextXML`, conta le parole del corpo; `words_sampled` è la media. Se nessun record ha testo scaricabile, `words_sampled = None`.

Crossref: `https://api.crossref.org/journals/{issn}/works` con `rows=1000`, `cursor=*`, `select=DOI,license,title,issued`. Licenza: tra gli elementi di `license`, quello con `content-version` `vor` se c'è, altrimenti il primo; URL passato a `normalize_license`. Campo assente → `unknown`. `words_sampled = None` (Crossref non dà il testo). Per `bio-web-of-conferences` il conteggio è dell'intera rivista: la quota enologica (atti dei congressi OIV) non si separa qui e il report lo dichiara.

- [ ] **Step 1: Test che falliscono**, con `respx` e risposte finte:

```python
def test_crossref_counts_by_license(): ...          # 3 record: by/4.0, by-nc/4.0, senza license → {"CC-BY-4.0":1,"CC-BY-NC-4.0":1,"unknown":1}, total 3
def test_crossref_follows_cursor_until_empty_page(): ...
def test_crossref_title_mismatch_raises(): ...      # atteso "OENO One", trovato "Journal of Dairy Science" → CensusError con entrambi i titoli nel messaggio
def test_crossref_prefers_vor_license(): ...
def test_europepmc_counts_and_samples_words(): ...  # 2 record con fullTextXML di 100 e 300 parole → words_sampled 200, sample_size 2
def test_europepmc_no_fulltext_gives_none(): ...
def test_retry_then_success(): ...                  # 429, 503, poi 200 → risultato corretto, 3 chiamate
def test_retry_exhausted_raises(): ...              # quattro 503 → CensusError
def test_failure_mid_pagination_raises_not_partial(): ...  # pagina 1 ok, pagina 2 sempre 500 → CensusError, nessun SourceCount restituito
def test_user_agent_uses_env_mailto(monkeypatch): ...
def test_missing_mailto_env_raises(monkeypatch): ...
```

Nei test l'attesa tra i tentativi è azzerata tramite un parametro `sleep` iniettabile in `get_json`.

- [ ] **Step 2:** Run `uv run pytest tests/test_census_clients.py -v` → FAIL.
- [ ] **Step 3:** Implementare i tre moduli e scrivere `sources/candidates.json`.
- [ ] **Step 4:** Run `uv run pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: client censimento Crossref ed Europe PMC`.

### Task 5: Report del censimento ed esecuzione reale

**Files:**
- Create: `src/oenocorpus/census/report.py`, `src/oenocorpus/census/__main__.py`
- Create: `docs/census.md`, `docs/census-data.json`
- Test: `tests/test_census_report.py`

**Interfaces:**
- Consumes: `SourceCount`, `count_journal`, `count_query`, `CensusError` da Task 4; `is_admissible` da Task 1.
- Produces: `render_report(counts: list[SourceCount], failures: dict[str, str], manual_notes: str) -> str`; CLI `python -m oenocorpus.census` che legge `sources/candidates.json`, scrive `docs/census-data.json` (i `SourceCount` grezzi) e `docs/census.md`.

Contenuto di `docs/census.md`, in italiano:

1. Tabella per fonte: documenti totali, ammessi nel corpus, NC, ND, altro o ignoto, parole medie per documento (o "non misurato"), parole stimate ammesse (solo se misurate), data e query.
2. Riga dei totali, con accanto la frase fissa: "I conteggi per rivista includono tutti gli articoli, non solo quelli di enologia; la query Europe PMC è per parole chiave e può sovrapporsi alle riviste elencate. I totali sono un limite superiore."
3. Fonti fallite, con l'errore.
4. Sezione "Verifiche manuali" (Step 4 sotto).
5. Sezione "Decisioni per Ale": elenco fonti da confermare, NC e ND dentro o fuori, dove pubblicare i testi se la stima supera 1 GB.

Se una fonte fallisce, le altre vengono comunque riportate e la fallita compare al punto 3; il comando esce con codice 1.

- [ ] **Step 1: Test che falliscono.**

```python
def test_report_splits_admissible_nc_nd_other(): ...   # by_license {"CC-BY-4.0":10,"CC-BY-NC-4.0":3,"CC-BY-NC-ND-4.0":2,"unknown":1} → colonne 10, 3, 2, 1
def test_words_not_measured_is_written_not_estimated(): ...  # words_sampled None → "non misurato", e nessuna stima parole in riga
def test_estimated_words_only_from_measured(): ...     # 10 ammessi × 5000 → "50.000"
def test_failures_listed(): ...
def test_upper_bound_sentence_present(): ...
def test_every_row_shows_query_and_date(): ...
```

- [ ] **Step 2:** Run → FAIL. Implementare. Run `uv run pytest -v` → PASS. Commit `feat: report censimento`.
- [ ] **Step 3: Esecuzione reale.** `OENOCORPUS_MAILTO=<indirizzo di contatto, solo in variabile d'ambiente> uv run python -m oenocorpus.census`. Se un ISSN risulta sbagliato, correggerlo come descritto in Task 4 e rieseguire. Controllo a campione: per ogni fonte aprire 3 DOI contati come ammessi e verificare sulla pagina dell'articolo che la licenza dichiarata coincida; annotare l'esito nel report. Se anche uno solo non coincide, scriverlo in evidenza in testa al report.
- [ ] **Step 4: Verifiche manuali**, scritte nella sezione 4 del report, ognuna marcata FATTO (con URL della pagina letta) o NON VERIFICATO:
  - EUR-Lex: condizioni di riuso dei testi normativi (avviso legale del sito e decisione della Commissione sul riuso dei documenti). Esito: `eu-reuse` ammesso sì o no.
  - OIV: licenza del Codice internazionale delle pratiche enologiche, del Codex enologico e della raccolta dei metodi di analisi. Esito: nel corpus o solo riferimento.
  - Frontiers e MDPI: conferma che la licenza predefinita è CC BY e da che anno.
  - Archivi di tesi (es. HAL, DART-Europe): esiste un modo per filtrare per licenza via API? Se sì, quale; se no, la fonte resta fuori dal censimento e lo si dichiara.
- [ ] **Step 5:** Run `uv run pytest && uv run python -m oenocorpus.validate .` → exit 0. Commit `docs: censimento fonti aperte`.
- [ ] **Step 6: Punto di controllo.** Fermarsi. Consegnare ad Ale `docs/census.md` con le tre decisioni della sezione 5. Nessuna raccolta parte prima della sua risposta.
