"""Make the skill importable from the tests.

Two import surfaces are exposed: the `bibliographer` package (library —
`from bibliographer.store import BiblioStore`) lives at the skill root, and the
`bib` CLI module lives under `scripts/`. Both dirs go on `sys.path`.

Run the suite with uv. It takes the dependencies from the CLI script's own header,
so the tests run against what ``bib`` runs against:

    uv run --with-requirements skills/bibliographer/scripts/bib.py --with pytest \
        pytest skills/bibliographer/tests/ -q
"""

import sys
from pathlib import Path

_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_root / "scripts"))  # the `bib` CLI module
sys.path.insert(0, str(_root))               # the `bibliographer` package
