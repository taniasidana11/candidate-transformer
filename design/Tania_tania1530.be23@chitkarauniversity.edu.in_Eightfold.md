# Multi-Source Candidate Data Transformer — Technical Design

**Tania**

**tania1530.be23@chitkarauniversity.edu.in**

**Eightfold Engineering Intern Assignment – Stage 1 Technical Design**


## Goal & principle
Turn messy, overlapping candidate sources into **one canonical profile per person**, with every value traceable to a source + method and scored by confidence. Guiding rule: **honestly-empty beats wrong-but-confident** — unknown values become `null`, never invented.

## Pipeline
```
detect → extract → normalize → match → merge(+confidence/provenance) → project → validate
```
1. **Detect** — infer each source's type from filename + content sniffing (CSV / ATS JSON / GitHub / LinkedIn / resume / notes).
2. **Extract** — each source emits raw *observations* `(field, value, source, method, confidence)`. Extractors never raise; a bad source yields zero observations.
3. **Normalize** — canonicalize values: phones→E.164, dates→`YYYY-MM`, country→ISO-3166 alpha-2, skills→canonical names, locations parsed to `{city, region, country}`. Un-normalizable → dropped (honestly-empty).
4. **Match** — union-find clustering on identity keys (email → phone → github/linkedin URL → loose name key) groups records describing the same person. Near-linear → scales to thousands.
5. **Merge** — collapse each cluster into one canonical record, assign confidence, record provenance.
6. **Project** — apply the runtime config to reshape the canonical record into the requested output (separate projection layer).
7. **Validate** — check required-ness and declared types before returning.

## Canonical schema (internal source of truth)
`candidate_id, full_name, emails[], phones[] (E.164), location{city,region,country(ISO-2)}, links{linkedin,github,portfolio,other[]}, headline, years_experience, skills[{name,confidence,sources[]}], experience[{company,title,start,end (YYYY-MM)}], education[{institution,degree,field,end_year}], provenance[{field,source,method}], overall_confidence`.

## Merge & conflict-resolution policy
- **Match keys**, strongest first: shared email > phone > profile URL. A loose name key (de-accented, order-insensitive) is used **only** to merge records that *both* lack any strong identifier — so a shared name can never merge two distinct, separately-contactable people (preventing one candidate's PII leaking into another's profile).
- **Source trust ranking**: `recruiter_csv 0.90 > ats_json 0.85 ≈ github 0.85 > linkedin 0.80 > resume 0.70 > recruiter_notes 0.55`. Method modifiers lower regex/inferred values.
- **Scalar winner** = highest `support score = max(confidence) + agreement_bonus`, where the bonus (≤0.15) rewards independent sources agreeing. Ties break by source trust, then lexically → **order-independent / deterministic**.
- **List fields** (emails, phones) are unioned + deduped. **Skills** group by canonical name, union sources, confidence = best single + agreement bonus. **Experience/education** dedup by (company,title)/(institution,degree).
- **Confidence**: each field carries the winning observation's confidence; `overall_confidence` = mean across populated fields.

## Runtime configurable output (the twist)
A config reshapes output with **no engine changes**: select a field subset, **rename/remap** via a `from` path (`emails[0]`, `skills[].name`, `location.city`), set **per-field normalization** (`E164`, `canonical`), **toggle** provenance/confidence, and choose **on_missing** = `null | omit | error`. The projector resolves `from` paths against the canonical dict; the validator enforces `type`/`required` against the requested schema. Internal record and projection stay strictly separate.

## Edge cases handled
1. **Conflicting names** (`Jane Doe` ×3 vs `Jane A. Doe` ×1) → agreement wins `Jane Doe`.
2. **Same phone, different formats** (`(415) 555-0142` vs `+1 415 555 0142`) → both → `+14155550142`, deduped.
3. **Foreign ATS field names** (`work_history`, `skill_tags`) → mapped to canonical.
4. **Garbage / missing source** (invalid JSON, absent file) → logged, skipped, run continues.
5. **Vague free-text note** ("currently at Acme") → subsumed by the precise role, not a duplicate.

## Deliberately descoped (time pressure)
Live GitHub/LinkedIn scraping at scale (fixtures used; live GitHub fetch is best-effort), ML-based entity resolution / skill ontologies, fuzzy company-name clustering, and a polished UI — a clean CLI is sufficient per the brief.
