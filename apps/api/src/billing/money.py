"""The cost model. Pure arithmetic in integer nano-USD: no database, no provider.

charge = markup x (uncached x p_in + cache_write x p_write + cached x p_cached + out x p_out)
hold   = markup x (input_bound x max(p_in, p_write) + max_out x p_out)

`input` counts every prompt token, cached and written ones included, which is how
LangChain reports it for both providers. A prompt over `long_over` tokens moves the
whole request to the long rates; cache rates grow by the same factor as input.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    """Nano-USD per token: $1 per million tokens is 1000."""

    input: int
    output: int
    cached_input: int
    cache_write: int
    long_over: int | None = None
    long_input: int | None = None
    long_output: int | None = None

    def rates(self, prompt_tokens: int) -> "Price":
        if (
            self.long_over is None
            or self.long_input is None
            or self.long_output is None
            or prompt_tokens <= self.long_over
        ):
            return self
        return Price(
            input=self.long_input,
            output=self.long_output,
            cached_input=self.cached_input * self.long_input // self.input,
            cache_write=self.cache_write * self.long_input // self.input,
        )


@dataclass(frozen=True)
class Usage:
    """Token counts as the provider reports them. `output` includes thinking."""

    input: int
    output: int = 0
    cached: int = 0
    cache_write: int = 0


def with_markup(nanos: int, markup_percent: int) -> int:
    return -(-nanos * markup_percent // 100)  # rounded up, without floats


def charge(price: Price, usage: Usage, markup_percent: int = 100) -> int:
    rates = price.rates(usage.input)
    uncached = max(usage.input - usage.cached - usage.cache_write, 0)
    raw = (
        uncached * rates.input
        + usage.cached * rates.cached_input
        + usage.cache_write * rates.cache_write
        + usage.output * rates.output
    )
    return with_markup(raw, markup_percent)


def hold_amount(price: Price, input_bound: int, max_output: int, markup_percent: int = 100) -> int:
    """The most a call can cost, given no more than these token counts."""
    rates = price.rates(input_bound)
    raw = input_bound * max(rates.input, rates.cache_write) + max_output * rates.output
    return max(with_markup(raw, markup_percent), 1)
