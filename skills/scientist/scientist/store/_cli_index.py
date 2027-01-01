"""Indexing command handlers: ``init``, ``index``, ``reindex``, ``index-claims``
(plus the shared ``_index_experiment`` walker and the grounding-report loader).

These are the store *writers* — they walk experiment folders, embed/catalogue files,
upsert experiment + claim documents, and prune stale claims. Structured metadata
comes only from the schema'd ``experiment.yml`` sidecar via :mod:`provenance`.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from .. import provenance
from ..cli_utils import die, emit_json
from . import _files, _meta
from ._store import STORE_DIRNAME, Store
from ._cli_common import MAX_EMBED_BYTES, _find_experiment_dir

# The tree folder that owns cross-experiment claims, and its exp_id in claim ids.
PROGRAM = "program"


async def cmd_init(store: Store, _args: argparse.Namespace) -> None:
    # opening already created the store; ensure a .gitignore covers it.
    gi = store.home / ".gitignore"
    needed = [f"{STORE_DIRNAME}/", ".DS_Store"]
    existing = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    add = [ln for ln in needed if ln not in existing]
    if add:
        with gi.open("a", encoding="utf-8") as fh:
            if existing and existing[-1].strip():
                fh.write("\n")
            fh.write("\n".join(add) + "\n")
    print(f"initialized scientist store at {store.home / store._store_dirname}")
    if add:
        print(f"  added to .gitignore: {', '.join(add)}")


async def cmd_index(store: Store, args: argparse.Namespace) -> None:
    found = _find_experiment_dir(store.home, args.experiment)
    if not found:
        die(f"no experiment matching {args.experiment!r} under {store.home}")
    exp_dir, parsed = found
    result = await _index_experiment(store, exp_dir, parsed, verbose=not args.json)
    if args.json:
        emit_json(result)
    else:
        print(f"indexed {result['exp_id']}: {result['files_indexed']} files "
              f"({result['narrative']} narrative, {result['tabular']} tabular, "
              f"{result['binary']} binary)")


async def cmd_reindex(store: Store, args: argparse.Namespace) -> None:
    results = []
    exp_dirs = [(c, p) for c in sorted(store.home.iterdir())
                if c.is_dir() and (p := _meta.parse_experiment_dirname(c.name))]
    for i, (child, parsed) in enumerate(exp_dirs, 1):
        r = await _index_experiment(store, child.resolve(), parsed, verbose=not args.json)
        results.append(r)
        if not args.json:
            print(f"  [{i}/{len(exp_dirs)}] {r['exp_id']}: {r['files_indexed']} files "
                  f"({r['narrative']}n/{r['tabular']}t/{r['binary']}b)", flush=True)
    if args.json:
        emit_json(results)
    else:
        total = sum(r["files_indexed"] for r in results)
        print(f"indexed {len(results)} experiments, {total} files total")


async def _index_experiment(store: Store, exp_dir: Path,
                            parsed: dict[str, Any], *, verbose: bool) -> dict[str, Any]:
    counts = {"narrative": 0, "tabular": 0, "binary": 0, "files_indexed": 0}
    for f in _files.iter_experiment_files(exp_dir):
        abs_path: Path = f["abs_path"]
        rel = store.relpath(abs_path)
        size = abs_path.stat().st_size
        rec: dict[str, Any] = {
            "exp_id": parsed["exp_id"],
            "path": rel,
            "filename": f["filename"],
            "role": f["role"],
            "file_type": f["ext"].lstrip("."),
            "size": size,
            "sha256": _files.sha256_file(abs_path),
        }
        cls = f["classification"]
        try:
            if cls == "narrative" and size <= MAX_EMBED_BYTES:
                try:
                    rec["indexed_as"] = _meta.INDEXED_CONTENT
                    await store.add_file(rec, ingest_path=abs_path)
                except Exception as e:
                    # Parse/loader failure: don't drop the file — catalogue it as a
                    # descriptor so it's still discoverable, and note why.
                    if verbose:
                        print(f"  ! {rel}: {type(e).__name__}: {e} (catalogued as descriptor)",
                              file=sys.stderr)
                    rec["indexed_as"] = _meta.INDEXED_DESCRIPTOR
                    rec["note"] = f"content not embedded ({type(e).__name__}); catalogued only"
                    await store.add_file(rec, card_markdown=_meta.file_card_markdown(rec))
            elif cls == "tabular":
                schema, preview = _files.schema_and_preview(abs_path)
                rec["indexed_as"] = _meta.INDEXED_SCHEMA
                if schema:
                    rec["schema"] = schema
                card = _meta.file_card_markdown(rec, schema=schema, preview=preview)
                await store.add_file(rec, card_markdown=card)
            else:
                rec["indexed_as"] = _meta.INDEXED_DESCRIPTOR
                if cls == "narrative":
                    rec["note"] = "narrative file too large to embed; catalogued only"
                card = _meta.file_card_markdown(rec)
                await store.add_file(rec, card_markdown=card)
        except Exception as e:  # one bad file shouldn't abort the experiment
            if verbose:
                print(f"  ! {rel}: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        counts[cls] += 1
        counts["files_indexed"] += 1

    exp_rec: dict[str, Any] = {
        "exp_id": parsed["exp_id"],
        "name": parsed["name"],
        "title": parsed["name"],
        "folder": store.relpath(exp_dir),
        "file_counts": counts,
    }
    # Structured metadata comes ONLY from the schema'd experiment.yml sidecar — never
    # scraped from README prose. A missing/invalid sidecar leaves metadata minimal
    # (and `check`/`audit` flag it); a bad sidecar surfaces a clear error, not silence.
    sidecar = exp_dir / provenance.SIDECAR_NAME
    if sidecar.is_file():
        try:
            meta = provenance.read_sidecar(exp_dir)
            meta.pop("exp_id", None)        # folder is authoritative for the id
            meta.pop("provenance", None)    # the ledger isn't experiment-card metadata
            exp_rec.update(meta)
            exp_rec.setdefault("name", parsed["name"])
        except provenance.SidecarError as e:
            print(f"  ! {parsed['exp_id']}: {e}", file=sys.stderr)
            exp_rec["metadata_error"] = str(e)
    await store.upsert_experiment(exp_rec)
    summary = {"exp_id": parsed["exp_id"], **counts}
    if not verbose:
        summary["metadata"] = {k: exp_rec.get(k) for k in
                               ("cro", "cro_study_ids", "assays", "asos", "model", "status")}
    return summary


def _load_grounding_report(exp_dir: Path, override: str | None) -> tuple[Path, list[dict[str, Any]]]:
    """Locate + parse the grounding_report.json for an experiment.

    Search order: ``--report PATH`` if given, else ``<exp>/analysis/grounding_report.json``,
    ``<exp>/grounding_report.json``, then ``<exp>/analysis/claims/grounding_report.json``
    (the shared :mod:`provenance` locate ladder).
    Returns the resolved path + the claims list. Dies with a clear, actionable error if no
    report is found or it's malformed.
    """
    report_path = provenance.find_report(exp_dir, override or None)
    if report_path is None:
        candidates = [Path(override)] if override else provenance.report_candidates(exp_dir)
        looked = ", ".join(str(p) for p in candidates)
        claims_dir = exp_dir / ("claims" if exp_dir.name == PROGRAM else "analysis/claims")
        die(f"no grounding report found (looked: {looked}). Run the claims first, e.g.\n"
            f"  uv run --with-editable skills/scientist pytest "
            f"\"{claims_dir}\" --grounding-out \"{exp_dir / 'analysis'}\"")
    try:
        data = provenance.load_report(report_path)
    except (OSError, ValueError) as e:
        die(f"could not read grounding report {report_path}: {e}")
    claims = provenance.claims_of(data)
    if claims is None:
        die(f"grounding report {report_path} has no 'claims' list")
    return report_path, claims


def _find_claim_unit(home: Path, ident: str) -> tuple[Path, str] | None:
    """``(folder, exp_id)`` for something that can own claims: an experiment, or the
    tree's ``program/`` folder (claims that belong to no single experiment)."""
    program = (home / PROGRAM).resolve()
    if program.is_dir() and (ident == PROGRAM or Path(ident).resolve() == program):
        return program, PROGRAM
    found = _find_experiment_dir(home, ident)
    return (found[0], found[1]["exp_id"]) if found else None


async def _index_report_claims(store: Store, exp_id: str,
                               claims: list[dict[str, Any]]) -> tuple[int, int]:
    """Upsert one report's claims under ``exp_id`` and prune those no longer in it.
    Returns ``(indexed, pruned)``."""
    import json

    indexed_ids: list[str] = []
    for claim in claims:
        nodeid = claim.get("id") or ""
        claim_id = _meta.claim_id_for(exp_id, nodeid)
        rec: dict[str, Any] = {
            "exp_id": exp_id,
            "claim_id": claim_id,
            "statement": claim.get("statement") or "",
            "outcome": claim.get("outcome"),
            "strength": claim.get("strength"),
            "claim_kind": claim.get("kind"),
            "caveats": claim.get("caveats"),
            "evidence_json": json.dumps(claim.get("evidence") or {},
                                        ensure_ascii=False, sort_keys=True, default=str),
            "inputs": [{"path": i.get("path"), "sha256": i.get("sha256")}
                       for i in (claim.get("inputs") or [])],
            "source": nodeid,
        }
        await store.upsert_claim(rec)
        indexed_ids.append(claim_id)

    return len(indexed_ids), await store.replace_experiment_claims(exp_id, indexed_ids)


async def cmd_index_claims(store: Store, args: argparse.Namespace) -> None:
    """Index grounded claims from ``grounding_report.json`` into the libkit store as
    ``kind=claim`` documents, then prune any claims that have been removed from the
    report (rebuildable store). One experiment, ``program``, or ``--all``."""
    if bool(args.experiment) == bool(args.all):
        die("give one of: an experiment, `program`, or --all")
    if args.all:
        if args.report:
            die("--report names one report; it cannot be combined with --all")
        await _index_all_claims(store, args)
        return

    found = _find_claim_unit(store.home, args.experiment)
    if not found:
        die(f"no experiment matching {args.experiment!r} under {store.home}")
    exp_dir, exp_id = found
    report_path, claims = _load_grounding_report(exp_dir, args.report)
    stale = provenance.stale_reasons(exp_dir, report_path, claims)
    if stale:
        what = f"{store.relpath(report_path)} looks stale: {'; '.join(stale)}"
        if not getattr(args, "allow_stale", False):
            die(f"{what}.\nNothing was indexed. {_STALE_HINT}")
        print(f"warning: {what}. Indexing it anyway (--allow-stale).", file=sys.stderr)
    indexed, pruned = await _index_report_claims(store, exp_id, claims)
    if args.json:
        emit_json({"exp_id": exp_id, "report": store.relpath(report_path),
                   "indexed": indexed, "pruned": pruned, "stale": stale})
    else:
        print(f"indexed {indexed} claims for {exp_id} "
              f"(from {store.relpath(report_path)}); pruned {pruned} stale")


_STALE_HINT = ("Re-run the claims with --grounding-out to refresh the report, "
               "or pass --allow-stale to index it as it is.")


async def _index_all_claims(store: Store, args: argparse.Namespace) -> None:
    """``index-claims --all``: every experiment plus ``program/``, from the default report
    locations. Names what it could not index (no report, unreadable, or stale), and exits 1
    if claims were left out."""
    units: list[tuple[Path, str]] = []
    for child in sorted(store.home.iterdir()):
        if not child.is_dir():
            continue
        if child.name == PROGRAM:
            units.append((child.resolve(), PROGRAM))
        elif parsed := _meta.parse_experiment_dirname(child.name):
            units.append((child.resolve(), parsed["exp_id"]))

    done: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    used: set[Path] = set()
    for folder, exp_id in units:
        report_path = provenance.find_report(folder)
        if report_path is None:
            if any(any((folder / d).rglob("test_*.py")) for d in ("analysis/claims", "claims")):
                failed.append({"exp_id": exp_id, "reason": "has claim tests but no "
                               "grounding_report.json in analysis/, the folder itself "
                               "or analysis/claims/"})
            continue
        used.add(report_path.resolve())
        try:
            claims = provenance.claims_of(provenance.load_report(report_path))
        except (OSError, ValueError) as e:
            failed.append({"exp_id": exp_id,
                           "reason": f"could not read {store.relpath(report_path)}: {e}"})
            continue
        if claims is None:
            failed.append({"exp_id": exp_id,
                           "reason": f"{store.relpath(report_path)} has no 'claims' list"})
            continue
        stale = provenance.stale_reasons(folder, report_path, claims)
        if stale:
            what = f"{store.relpath(report_path)} looks stale: {'; '.join(stale)}"
            if not getattr(args, "allow_stale", False):
                failed.append({"exp_id": exp_id, "reason": what})
                continue
            print(f"warning: {what}. Indexing it anyway (--allow-stale).", file=sys.stderr)
        indexed, pruned = await _index_report_claims(store, exp_id, claims)
        done.append({"exp_id": exp_id, "report": store.relpath(report_path),
                     "indexed": indexed, "pruned": pruned, "stale": stale})
        if not args.json:
            print(f"  {exp_id}: {indexed} claims, pruned {pruned} stale "
                  f"(from {store.relpath(report_path)})", flush=True)

    # Reports elsewhere in the tree (the tree root, a second report in one experiment, …)
    # are not guessed at: they may be stale or combine several experiments.
    other = sorted(
        store.relpath(p) for p in store.home.rglob("grounding_report.json")
        if p.resolve() not in used
        and not {".git", STORE_DIRNAME} & set(p.relative_to(store.home).parts)
    )
    if args.json:
        emit_json({"indexed": done, "failed": failed, "other_reports": other})
    else:
        print(f"indexed {sum(d['indexed'] for d in done)} claims from {len(done)} reports")
        for f in failed:
            print(f"  NOT INDEXED {f['exp_id']}: {f['reason']}")
        if any("looks stale" in f["reason"] for f in failed):
            print(f"  {_STALE_HINT}")
        for path in other:
            print(f"  ignored report outside the default locations: {path}")
    if failed:
        raise SystemExit(1)
