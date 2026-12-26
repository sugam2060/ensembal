"""What a call costs, and how much is set aside before it."""

import random

from billing.money import Price, Usage, charge, hold_amount

SONNET = Price(input=2000, output=10000, cached_input=100, cache_write=2500)
HAIKU = Price(
    input=100,
    output=500,
    cached_input=10,
    cache_write=125,
    long_over=100_000,
    long_input=500,
    long_output=2500,
)


def test_a_plain_call() -> None:
    assert charge(SONNET, Usage(input=4000, output=500)) == 4000 * 2000 + 500 * 10000


def test_cached_and_written_tokens_are_part_of_the_input() -> None:
    usage = Usage(input=1000, output=0, cached=600, cache_write=300)

    assert charge(SONNET, usage) == 100 * 2000 + 600 * 100 + 300 * 2500


def test_a_long_prompt_reprices_the_whole_request() -> None:
    usage = Usage(input=100_001, output=10, cached=1000, cache_write=1000)

    assert charge(HAIKU, usage) == 98_001 * 500 + 1000 * 50 + 1000 * 625 + 10 * 2500


def test_markup_rounds_up() -> None:
    assert charge(Price(1, 0, 1, 1), Usage(input=1), markup_percent=150) == 2


def test_the_hold_is_never_less_than_the_charge() -> None:
    random.seed(1)
    for price in (SONNET, HAIKU):
        for _ in range(2000):
            bound = random.randint(1, 300_000)
            max_out = random.randint(0, 8192)
            used = random.randint(0, bound)
            cached = random.randint(0, used)
            written = random.randint(0, used - cached)
            usage = Usage(used, random.randint(0, max_out), cached, written)

            assert hold_amount(price, bound, max_out, 120) >= charge(price, usage, 120)
