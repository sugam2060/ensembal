"""PostToolUse hook: format and lint a Python file in apps/api after Claude edits it."""

import json
import subprocess
import sys
from pathlib import Path

API = Path(__file__).resolve().parents[2] / "apps" / "api"


def main() -> int:
    file_path = json.load(sys.stdin).get("tool_input", {}).get("file_path", "")
    path = Path(file_path).resolve()
    if path.suffix != ".py" or not path.is_relative_to(API) or not path.exists():
        return 0

    ruff = [sys.executable, "-m", "ruff"]
    subprocess.run([*ruff, "format", str(path)], cwd=API, capture_output=True)
    # F401 (unused import) is ignored here: an import is often added one edit before its use.
    lint = subprocess.run(
        [*ruff, "check", "--fix", "--ignore", "F401", str(path)],
        cwd=API,
        capture_output=True,
        text=True,
    )
    if lint.returncode != 0:
        print(lint.stdout or lint.stderr, file=sys.stderr)
        return 2  # Exit code 2 sends stderr back to Claude.
    return 0


if __name__ == "__main__":
    sys.exit(main())
