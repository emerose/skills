#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = [
#   "openpyxl>=3.1.5",
#   "pyyaml>=6.0.5",
#   "xlrd>=2.0.2",
#   "python-docx>=1.2",
#   "pdfplumber>=0.11.11",
#   "python-pptx>=1.0.2",
#   "libkit>=0.6.0",
#   "platformdirs>=4.16",
#   "pandas==3.1.2",
#   "numpy==2.6.0",
#   "scipy==1.18.1",
#   "matplotlib==3.11.2",
#   "pytest>=9.2",
#   "pytest-grounding>=0.0.4",
# ]
# ///
"""Run a claims suite zero-install, writing nothing into the skills folder.

    uv run skills/scientist/scripts/claims.py "<exp>/analysis/claims" --grounding-out "<exp>/analysis"
    uv run skills/scientist/scripts/claims.py program/claims --grounding-out program/analysis

Every argument is passed to pytest unchanged. This is the same run as
``uv run --with-editable skills/scientist pytest …`` with one difference: the package is
put on ``sys.path`` (as ``sci.py`` does) rather than installed, so no ``*.egg-info`` is
built in the checkout. That makes it work where the skills folder is read-only, e.g. for a
sandboxed agent. Python's own ``__pycache__`` writes are switched off for the same reason.

The header carries the same pinned runtime as ``pyproject.toml`` (pandas / numpy / scipy /
matplotlib), because a claim's derived floats are only reproducible on a fixed library set.
``tests/test_claims_script.py`` fails if the two lists drift apart.

Plugins: ``pytest-grounding`` loads itself through its entry point. scientist's companion
(``scientist.grounding.plugin``) is loaded here with ``-p`` since an uninstalled package
has no entry point. If the sibling ``research`` skill is present its package and companion
plugin are loaded too, so a suite that mixes data claims with ``[lit:]`` claims (typically
``program/claims``) runs in one session.
"""
from __future__ import annotations

import sys
from importlib import metadata
from pathlib import Path

sys.dont_write_bytecode = True

SKILL_ROOT = Path(__file__).resolve().parent.parent          # skills/scientist
# (package root to put on sys.path, companion plugin module, required?)
_PACKAGES = (
    (SKILL_ROOT, "scientist.grounding.plugin", True),
    (SKILL_ROOT.parent / "research", "research.plugin", False),
)


def _registered_plugins() -> set[str]:
    """Plugin modules pytest will load by itself through a ``pytest11`` entry point.
    Loading one of those again with ``-p`` would make pluggy refuse the duplicate.

    Call this AFTER the package roots are on ``sys.path``: a leftover ``*.egg-info`` beside
    a package (from an earlier editable install) is found through ``sys.path`` and counts
    as an entry point."""
    return {ep.value for ep in metadata.entry_points(group="pytest11")}


def plugin_args() -> list[str]:
    """Put the in-repo packages on ``sys.path`` and return the ``-p`` arguments that load
    their companion plugins."""
    plugins: list[str] = []
    for root, plugin, required in _PACKAGES:
        package = root / plugin.split(".")[0]
        if not package.is_dir():
            if required:
                raise SystemExit(f"error: package not found at {package}")
            continue
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        plugins.append(plugin)
    registered = _registered_plugins()
    return [arg for plugin in plugins if plugin not in registered for arg in ("-p", plugin)]


def main(argv: list[str] | None = None) -> int:
    import pytest

    argv = list(sys.argv[1:] if argv is None else argv)
    # -p no:cacheprovider is NOT passed: pytest's cache goes to the rootdir of the data
    # tree (not the skills folder), and pytest only warns if that cannot be written.
    return int(pytest.main([*plugin_args(), *argv]))


if __name__ == "__main__":
    raise SystemExit(main())
