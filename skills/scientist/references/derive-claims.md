# Derive & claims — `data/` → `analysis/` → grounded claims

Adds (1) **re-derivable analysis** of each experiment (EC50 fits, stats, summaries, figures) traced
to `data/`, and (2) **grounded claims** — every scientific assertion linked to the exact evidence
that justifies it, re-runnable for audit, with non-binary support (strength) and a git-based
temporal history. Closes the pipeline `raw → data → analysis → claims`.

> The machinery lives in the `scientist` package as the top-level `grounding` + `experiments`
> packages plus the pytest plugin. Run claims zero-install with
> `uv run skills/scientist/scripts/claims.py <exp>/analysis/claims --grounding-out <exp>/analysis`.
> Full design: [SPEC.md](../SPEC.md). Step-by-step authoring: [references/playbook.md](playbook.md).

## Two packages (the generic machinery)

- **`experiments`** — typed, tracked data access. `from scientist.experiments import k1_000000 as k` resolves
  the `K1-000000 *` folder under `$SCIENTIST_HOME` and returns a `Study`. Tidy `data/` tables are
  attributes (`02_assay_summary.csv` → `k.assay_summary`, drop the `NN_`). Lazy, cached,
  **sha-pinned**, recorded as provenance on every read. `k.meta` = `experiment.yml`; `k.analysis.<name>`
  = a derived table; `k.derive` = the experiment's `analysis/derive.py`. DataFrames carry
  `.attrs["source"]`/`["sha256"]`.
- **`grounding`** — the harness + pytest plugin: `load()/data()` (tracked loader), `doc()` (record a CRO
  report PDF/docx **or a .pptx deck**; `DocRef.text()`/`.contains()` extract + quote-match it),
  `evidence(**kv)`, `uses(claim_id)` (compose, transitive provenance),
  `derivation(study, __file__)`, and the `@strength`/`@caveats`/`@kind` markers. The plugin captures
  provenance per claim, **bypass-guards** untracked reads, and emits the **grounding report**.

### Cross-experiment: the `program` accessor & canonical ids

`from scientist.experiments import program` exposes **cross-experimental reference facts** under
`$SCIENTIST_HOME/program/` (entity registries, naming conventions, constants) the same tracked way:
`program.table(name)` / `program.conventions`, and `canonical(name)` resolves an entity alias (e.g. a
CRO-client-prefixed label) to its canonical id via the documented convention — a value that doesn't
match (a control, a free-text label) resolves to `None`, **not** a wrong id. `program/claims/test_*.py`
is the home for grounded **cross-cutting** claims (collected by the same plugin; `rollup.py` includes them).

**Canonical ids at the read boundary (not in `data/`).** An experiment can declare its id columns in
`experiment.yml` (`id_columns: [...]`); the accessor then adds an in-memory **`canonical_id`** column
whenever it loads a table containing one — the original column is preserved and `data/` on disk stays
faithful (the canonical value derives from the program convention, so it's an analysis-layer value, not
a raw cell). Claims/derivations read `canonical_id` to join across experiments; messy cases (a compound
key, a free-text label) instead apply `canonical()` in `derive.py`. The resolution rule (the regex +
overrides) lives in the program's `conventions.yml`, not in the skill.

**Work in an isolated worktree, never the Drive checkout** — the Drive checkout is one shared
working tree/HEAD that GitSync owns; concurrent fan-out racing it corrupts commits. Provision an
off-Drive worktree: `eval "$(skills/scientist/scripts/new-unit.sh k1-000000)"`.

## Per-experiment layout

```
<exp>/analysis/
  derive.py            # derivation CODE: summary tables, stats, EC50/Hill fits, figures
  tables/*.csv         # derivation OUTPUTS (artifacts, analysis-provenance-tracked)
  fig/*.png            # figures (artifacts; a claim may cite one)
  claims/test_*.py     # grounding specs: each test IS a claim
```

`extract.py` stays under `data/` and is **faithful only** (SKILL.md §Core invariants — *Faithful
vs. derived*). If a derived value (mean/SEM/KD%/fit) crept into it, **de-overload**: move that
computation to `derive.py`, delete the computed `data/` file + its provenance, re-run `audit.py` +
`cellcov.py` to confirm CLEAN.

### derive.py — re-derivable products

Plain importable functions (no decorators) that read via `experiments` (provenance auto-captured).
A `main()` writes artifacts through a `derivation` context (records analysis provenance into
`experiment.yml`: artifact + sha, inputs = data files read + this recipe):

```python
def ec50_table(k):
    dr = k.dose_response                  # tracked read; scipy Hill fit; document exclusions in comments
    return df

def main():
    from scientist import grounding
    from scientist.experiments import k1_000000 as k
    with grounding.derivation(k, __file__) as d:
        d.write_table("ec50_summary.csv", ec50_table(k))
        d.write_fig("dose_response_fits.png", plot_fits(k))
```

### claims/test_*.py — a claim IS a pytest test

Request the `experiment` fixture (ships with the plugin; resolves the Study from the test file path):

```python
import pytest
from grounding import statement, strength, caveats, kind, evidence, uses, doc  # the grounding core
# literature helpers (paper/source/converge) live in the research skill: from research import source

@kind("result")                                   # result | design | external | interpretive
@strength("strong")                               # strong | moderate | weak | unverifiable | ...
@caveats("single positive-control series; n=2 wells at the top dose")
def test_pos_ctrl_below_criterion(experiment):
    """ctrl-1 positive control vs the >60% knockdown criterion at the 100 nM top dose.
    Reviewer note: n=2 wells; the criterion is the assay's prespecified acceptance bar."""
    q = experiment.assay_summary                   # tracked read (captured as provenance)
    kd = q[(q["guide_id"]=="ctrl-1") & (q["conc_nm"]==100)]["pct_kd"].mean()
    statement(f"Positive-control guide ctrl-1 reached ~{kd:.0f}% knockdown at the 100 nM "
              f"top dose — below the >60% criterion.")
    evidence(kd_pct=round(kd,1), criterion_pct=60)
    assert kd == pytest.approx(45, abs=3) and kd < 60
```

- **`statement(...)`** = the proposition — record it explicitly, ideally **computed from the data**
  (as above) so the claim can't state a number its data doesn't produce. **docstring** = reviewer
  notes (method/scope/gotchas) · **node id** = stable id · **`experiment` (+ reads)** = inputs ·
  **body** = justification · **assert** = grounding/drift check · **markers** = the non-binary
  judgment (kept *out* of the assert). A claim with no `statement()` is flagged advisory.
- **bulk** via `@pytest.mark.parametrize`. **compose** via `uses("other_claim_id")`. **cross-experiment**:
  `from scientist.experiments import k1_000000; other = k1_000000` (reads captured, sha-pinned).
- **lifecycle** = pytest states: `@pytest.mark.xfail(strict=True)` = contradicted but on record;
  `pytest.skip(reason=…)` = unverifiable.
- **identifiers**: id columns that only look numeric (leading zeros) are preserved as **strings** —
  compare `row["guide_id"] == "73"`, not `== 73`. Measurement columns stay numeric.
- **fit determinism**: pin versions; compare derived floats with `pytest.approx` / log-tolerance.

### External claims — quoting a report or deck

`doc(path)` sha-pins the cited bytes and returns a `DocRef`. Don't hand-roll extraction: call
`ref.text()` (`.pdf`/`.docx`/`.pptx`, offline + deterministic) or `ref.contains("verbatim phrase")`
(whitespace-normalized substring — robust to prose split across lines/runs/cells).

```python
@kind("external")
@strength("strong")                                    # signed report → strong is OK
def test_report_no_mortality(experiment):
    """Quote from the signed CRL report (mortality section)."""   # docstring = reviewer note
    ref = doc(os.path.join(experiment.path, REPORT))
    statement("The signed CRL report states that no mortality was observed.")
    assert ref.contains("no mortality was observed")
```

- **Decks are weaker evidence.** A TC `.pptx` is a summary, not a signed deliverable. Cap deck-grounded
  external claims at `@strength("moderate")`, note the source in `@caveats`, and match **short** verbatim
  phrases (`ref.is_presentation` flags the deck for reviewers). Legacy `.doc`/`.ppt` aren't supported —
  re-save as `.docx`/`.pptx`/PDF.

### Literature claims live in the `research` skill

Grounding a *third-party* fact on a published paper — `@kind("literature")` +
`source(citekey, quote=…, paraphrase=…)`, the machine support judge (`res judge`), the locator-ladder
strength ceiling, **bibliometric** claims, **paper-claims**, and **litreviews** — is **no longer part
of scientist.** It split out into the separate **[research](../../research/SKILL.md)** skill; the full
authoring rubric is [research/references/lit-claims.md](../../research/references/lit-claims.md). A
`[lit:]` claim module still lives in the data tree (`program/claims/test_literature.py`) and a
`sci report` can *cite* it, but author and re-judge it with `res` and `from research import source` —
not from here. This section of scientist is about its own **data-grounded** `[claim:]`s (above).

## Run it

Run claims zero-install with `scripts/claims.py`. It passes every argument to pytest, carries the
pinned pandas / numpy / scipy / matplotlib runtime in its header, and puts the package on the path
instead of installing it, so it writes nothing into the skills folder and works where that folder is
read-only (a sandboxed agent). If the sibling `research` skill is present its plugin is loaded too,
so `program/claims` with `[lit:]` claims runs in the same session:

```
uv run skills/scientist/scripts/claims.py "<exp>/analysis/claims" --grounding-out "<exp>/analysis"   # one experiment
uv run skills/scientist/scripts/claims.py program/claims --grounding-out program/analysis           # program-level claims
uv run skills/scientist/scripts/claims.py <exp1>/analysis/claims <exp2>/... --grounding-out DIR   # combined
```

Where the skills folder is writable, `uv run --with-editable skills/scientist pytest …` is the
same run with the package installed (the plugin then loads through its `pytest11` entry point); it
builds `scientist.egg-info` in the checkout, which is why it fails on a read-only one.

Program-wide rollup: `SCIENTIST_HOME=… uv run --with-editable skills/scientist python skills/scientist/scripts/rollup.py`.

Emits `grounding_report.md` + `.json` (per claim: `{id, statement, outcome, kind, strength, caveats,
evidence, inputs+shas, reconcile, drift?}`). **Pass `--grounding-out` for any report you mean to keep:**
without it the report lands in pytest's rootdir (often the tree root), where `sci index-claims` does not
look. A combined multi-folder run is for reading, not indexing.

### Claims feed the store

The grounding report is the source for indexing claims into libkit as searchable `kind=claim` cards.
Run the claims, then index them:

```bash
uv run skills/scientist/scripts/claims.py "<exp>/analysis/claims" --grounding-out "<exp>/analysis"
sci index-claims "<exp>"      # index one experiment's claims into the store
sci index-claims program      # the program-level claims (program/analysis/grounding_report.json)
sci index-claims --all        # every experiment plus program/
```

`sci index-claims` reads the first report it finds at `<exp>/analysis/grounding_report.json` (where the
documented `--grounding-out` puts it), `<exp>/grounding_report.json`, or
`<exp>/analysis/claims/grounding_report.json` — or `--report PATH` — and upserts each claim as a `kind=claim` document — embedded on its **statement**,
carrying its **outcome + strength + claim kind** — keyed by a stable `claim_id`
(`<exp_id>::<test-file>::<node>`, reproducible across runs/machines). It then prunes any claims dropped
from the report, so the store mirrors the latest run.

**A stale report is refused.** Before indexing, the report is checked against the claim modules beside
it (`<exp>/analysis/claims/`, or `program/claims/`). It is stale if a claim module was modified after the
report was written, or if a claim in it comes from a module that no longer exists. `sci index-claims`
then indexes nothing for that folder, says why, and exits 1: re-run the claims to refresh the report.
`--allow-stale` indexes it anyway with a warning (the modification-time check also trips on a no-op
edit or a fresh checkout). The JSON output carries the reasons under `stale`.

`--all` reads only those default locations in each experiment folder and `program/`. It names each
folder it left out — claim tests but no report, an unreadable report, or a stale one — and exits 1, and
lists reports it ignored elsewhere in the tree (including a second report in one experiment); re-run
those claims with `--grounding-out`, or index one with `--report`.

Search them with `sci query "…" --kind claim`. **Pass `--kind claim` whenever you want claims:** without
it, claims are ranked together with file text, and a few long files can fill every result. The flag also
surfaces the outcome + strength so a contradicted (`xfail`) or weak claim is never shown as plain
positive evidence. See [search-index.md](search-index.md) and [review-audit.md](review-audit.md).

Program-wide rollup, drift, and the traceability story live in [review-audit.md](review-audit.md).
