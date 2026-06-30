# Multi-Source Candidate Data Transformer

Turns messy, overlapping candidate data (recruiter CSVs, ATS JSON, GitHub
profiles, resumes, recruiter notes) into **one clean canonical profile per
person** — normalized, deduplicated, and annotated with **provenance** (where
each value came from) and **confidence**. On top of that, a runtime **config**
reshapes the output without touching the engine.

> Guiding principle: **honestly-empty beats wrong-but-confident.** Anything we
> can't verify becomes `null` — never invented.

This repo is the Stage 2 implementation of the Eightfold assignment. The Stage 1
one-page design lives in `design/Tania_tania1530.be23@chitkarauniversity.edu.in_Eightfold.pdf`.

---

## Quick start

No dependencies required for the core engine (Python ≥ 3.8, standard library only).

```bash
# from the repo root — run the default canonical schema on all sample inputs
PYTHONPATH=src python3 -m candidate_transformer.cli \
  --inputs samples/inputs/*.csv samples/inputs/*.json samples/inputs/*.txt \
  --pretty
```

Or install it as a CLI:

```bash
pip install -e .
candidate-transformer --inputs samples/inputs/recruiter_export.csv \
  samples/inputs/ats_blob.json samples/inputs/github_janedoe.json \
  samples/inputs/resume_janedoe.txt samples/inputs/recruiter_notes.txt --pretty
```

### Run with a custom output config (the configurable-output twist)

```bash
# compact projection: rename emails[0] -> primary_email, normalize phone to E.164
candidate-transformer --inputs samples/inputs/*.csv samples/inputs/*.json samples/inputs/*.txt \
  --config samples/configs/compact.json --pretty

# a "contact card" projection: subset + nested output + on_missing=omit
candidate-transformer --inputs samples/inputs/*.csv samples/inputs/*.json samples/inputs/*.txt \
  --config samples/configs/contact_card.json --pretty
```

> Note: globs (`*.json`) are expanded by the tool itself, so they work even in
> shells that don't expand them.

### CLI options

| Flag | Description |
|------|-------------|
| `--inputs, -i` | Input files (`.csv .json .txt .pdf .docx`); globs allowed. **Required.** |
| `--config, -c` | Output config JSON. Omit for the full canonical schema. |
| `--region, -r` | Default region (ISO alpha-2) for phone normalization. Default `US`. |
| `--out, -o`    | Write JSON to a file instead of stdout. |
| `--pretty`     | Pretty-print JSON. |
| `--quiet, -q`  | Suppress the stderr detect/merge/validate summary. |

Exit code is `0` when every profile is schema-valid, `1` otherwise.

---

## What the inputs look like

The transformer covers **two structured** and **three unstructured** source
types (the brief requires ≥1 of each); see [`samples/inputs/`](samples/inputs/):

| Source | Group | File | Notes |
|--------|-------|------|-------|
| Recruiter CSV | structured | `recruiter_export.csv` | name/email/phone/company/title (+ a deliberately malformed row) |
| ATS JSON | structured | `ats_blob.json` | foreign field names (`work_history`, `skill_tags`, …), two candidates |
| GitHub profile | unstructured | `github_janedoe.json` | saved REST API response; skills inferred from repo languages |
| Resume (prose) | unstructured | `resume_janedoe.txt` | section-based heuristic parsing |
| Recruiter notes | unstructured | `recruiter_notes.txt` | low-trust free text |
| Broken source | — | `broken_ats.json` | invalid JSON, used to prove graceful degradation |

The sample set describes **two real people** (Jane Doe across 5 sources, John
Smith across 2) so you can see both *merge/dedup within a person* and
*separation between people*.

## Produced output

Committed under [`samples/outputs/`](samples/outputs/):

- `default_output.json` — full canonical schema.
- `compact_output.json` — `samples/configs/compact.json` (the assignment's example config).
- `contact_card_output.json` — `samples/configs/contact_card.json`.

Jane's profile demonstrates the interesting behaviour:
- name resolved by **agreement** (`Jane Doe` ×3 beats `Jane A. Doe` ×1),
- two phone formats → one deduped `+14155550142`,
- emails **unioned** across sources,
- `js`→`JavaScript`, `k8s`→`Kubernetes`, `golang`→`Go` **canonicalized**, with
  GitHub-inferred languages merged in at lower confidence,
- ATS `headline` (trusted) beats the CSV-inferred title,
- dates normalized to `YYYY-MM`, country to ISO `US`,
- full **provenance** + **confidence** populated.

---

## How it works

```
detect → extract → normalize → match → merge(+confidence/provenance) → project → validate
```

A **clean separation** is kept between the internal **canonical record** (the
source of truth, [`models.py`](src/candidate_transformer/models.py)) and the
**projection layer** that renders the requested output shape. See the design
doc for the merge/conflict-resolution policy and confidence model.

### Project layout

```
src/candidate_transformer/
├── cli.py                # thin CLI surface
├── pipeline.py           # orchestrates the 7 stages; robust + deterministic
├── models.py             # Observation / SourceRecord (evidence) + CanonicalProfile
├── config.py             # runtime output config (FieldSpec / OutputConfig)
├── extractors/           # one module per source type (detect + parse)
│   ├── base.py           #   detection, dispatch, source-trust table
│   ├── recruiter_csv.py  #   structured
│   ├── ats_json.py       #   structured, foreign field names
│   ├── github.py         #   unstructured (fixture or live REST)
│   ├── linkedin.py       #   unstructured
│   ├── resume.py         #   unstructured (txt; pdf/docx if extras installed)
│   └── recruiter_notes.py#   unstructured free text
├── normalize/            # phones (E.164), dates (YYYY-MM), location, skills, names
│   └── stage.py          #   the normalize pipeline stage
├── merge/
│   ├── matcher.py        # union-find identity clustering
│   └── resolver.py       # conflict resolution, confidence, provenance
└── projection/
    ├── paths.py          # "emails[0]" / "skills[].name" path resolver
    ├── projector.py      # apply config -> output shape
    └── validator.py      # type + required validation
samples/   inputs · configs · committed outputs
tests/     normalize · merge · projection · end-to-end (gold profile)
design/    Stage 1 one-page design
```

---

## Configurable output reference

```jsonc
{
  "fields": [
    { "path": "full_name", "type": "string", "required": true },
    { "path": "primary_email", "from": "emails[0]", "type": "string", "required": true },
    { "path": "phone", "from": "phones[0]", "type": "string", "normalize": "E164" },
    { "path": "skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical" }
  ],
  "include_confidence": true,    // emit overall_confidence + per-skill confidence
  "include_provenance": false,   // emit the provenance array + skill sources
  "on_missing": "null"           // "null" | "omit" | "error"
}
```

- **`from`** remaps a canonical path: `emails[0]`, `phones[0]`, `location.city`,
  `links.github`, `skills[].name`. A dotted **`path`** nests the output.
- **`normalize`** re-applies a per-field normalizer (`E164`, `canonical`).
- **`type` / `required`** are enforced by the validator before returning.
- **`on_missing`** controls absent values: write `null`, `omit` the key, or
  raise an `error`.

---

## Tests

```bash
pip install -e ".[dev]"   # installs pytest
pytest -q
```

44 tests cover normalization, identity matching, conflict resolution + agreement
boosting, the projection/validation layer (rename, subset, `on_missing`,
per-field normalize, type/required checks), an end-to-end **gold-profile**
comparison, **determinism**, and a dedicated **edge-case + security** suite:
identity collisions (two people who share a name never merge), malformed/empty
sources, **ReDoS** resistance on pathological text, config-path injection, and
the SSRF surface of the live GitHub fetch.

## Notes / assumptions

- **Core is dependency-free.** Real PDF/DOCX resumes need optional extras
  (`pip install -e ".[resume]"`); plain-text resumes need nothing. GitHub uses a
  saved API response by default and can fetch live (best-effort) from a URL.
- **Deterministic**: same inputs + config → identical output (no randomness, no
  wall-clock). **Robust**: a malformed/missing source is logged and skipped.
  **Scales**: union-find matching is near-linear in the number of records.
- **Descoped** (per the brief): live scraping at scale, ML entity resolution /
  skill ontologies, fuzzy company clustering, and UI polish.
