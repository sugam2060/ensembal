"""A rough cost before anything is spent. Token counts are guesses, prices are not.

The real cost is what each call is charged, and is shown beside this.
"""

from billing.money import Price, Usage, charge

# (calls, input tokens, output tokens) for each thing that is paid for
ANSWERING = (2, 4000, 600)  # the agent, per case
JUDGING_AGENT = (4, 2000, 600)  # faithfulness and goal accuracy, two calls each
JUDGING_RAG_OVERHEAD = 1  # context recall, on top of one precision call per passage
JUDGING_PASSAGE = (1500, 300)
GENERATING = (1, 2500, 400)  # per case
RERANKED_TOKENS = 500  # per candidate


def cost(price: Price, calls: int, input: int, output: int, markup: int) -> int:
    return calls * charge(price, Usage(input=input, output=output), markup)


def run_estimate(
    suite: str,
    cases: int,
    *,
    answer: Price,
    judge: Price,
    rerank: Price,
    top_k: int,
    top_n: int,
    markup: int,
) -> int:
    search = cost(rerank, 1, top_k * RERANKED_TOKENS, 0, markup)
    if suite == "agent":
        per_case = cost(answer, *ANSWERING, markup) + cost(judge, *JUDGING_AGENT, markup)
    else:
        calls = top_n + JUDGING_RAG_OVERHEAD
        per_case = cost(judge, calls, *JUDGING_PASSAGE, markup)
    return cases * (search + per_case)


def generation_estimate(price: Price, cases: int, markup: int) -> int:
    return cases * cost(price, *GENERATING, markup)
