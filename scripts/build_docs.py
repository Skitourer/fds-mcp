"""Build the documentation site: English at ``site/``, French at ``site/fr/``.

Zensical builds one language per configuration file (ADR 0009); the English build
comes first because it owns ``site/``, the French one is written inside it.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIGS = ("zensical.toml", "zensical.fr.toml")
SITE = ROOT / "site"


def build() -> int:
    """Build every language in strict mode; return the first failing exit code."""
    shutil.rmtree(SITE, ignore_errors=True)
    for config in CONFIGS:
        command = [sys.executable, "-m", "zensical", "build", "--strict", "-f", config]
        result = subprocess.run(command, cwd=ROOT, check=False)  # noqa: S603 - fixed arguments
        if result.returncode != 0:
            print(f"build_docs: {config} failed", file=sys.stderr)
            return result.returncode
    print(
        f"build_docs: site written to {SITE.relative_to(ROOT)}/ (English) and site/fr/"
    )
    return 0


if __name__ == "__main__":
    sys.exit(build())
