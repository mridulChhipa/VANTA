"""Put a scenario on screen.

    python -m vanta_demo.lab.setup youtube     # agent-profile Comet with 3 tabs; then click a video
    python -m vanta_demo.lab.setup explorer    # File Explorer at Documents
    python -m vanta_demo.lab.setup vscode      # prints what to do
"""
from __future__ import annotations

import subprocess
import sys

from ..browser import cdp
from .run import load_scenarios


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    name = sys.argv[1]
    scn = load_scenarios()[name]
    if scn.get("setup_urls"):
        cdp.launch(scn["setup_urls"])
        print(f"Agent-profile Comet is up on port {cdp.port()} (separate profile, not your main one).")
    if scn.get("setup_cmd"):
        subprocess.Popen(scn["setup_cmd"])
    if scn.get("setup_note"):
        print(scn["setup_note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
