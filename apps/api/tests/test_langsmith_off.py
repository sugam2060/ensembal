"""Nothing may reach LangSmith, whatever the shell has set."""

import os
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).parent.parent / "src"


def test_importing_llm_switches_langsmith_tracing_off() -> None:
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    env |= {"LANGSMITH_TRACING": "true", "LANGCHAIN_TRACING_V2": "true", "LANGSMITH_API_KEY": "x"}
    code = "import llm; from langsmith.utils import tracing_is_enabled; print(tracing_is_enabled())"

    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)

    assert done.stdout.strip() == "False", done.stderr
