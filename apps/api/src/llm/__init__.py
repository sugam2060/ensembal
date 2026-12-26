"""Everything that talks to a model provider."""

import os

# LangChain sends every prompt and retrieved passage to LangSmith if the shell happens
# to have these set, for another project say. Our tracing is Langfuse, without content.
for _name in (
    "LANGSMITH_TRACING",
    "LANGSMITH_TRACING_V2",
    "LANGCHAIN_TRACING_V2",
    "LANGCHAIN_TRACING",
):
    os.environ[_name] = "false"

# RAGAS and the dataset library it pulls in both report usage unless told not to.
os.environ["RAGAS_DO_NOT_TRACK"] = "true"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
