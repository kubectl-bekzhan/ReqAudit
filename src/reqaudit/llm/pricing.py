"""USD per 1M tokens: (input, output, cache_read, cache_write_5m). Check against the current Anthropic price list."""

PRICES: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}


LONG_CONTEXT = {"claude-haiku-5-5": (100_000, 5.0)}  # above this prompt size Haiku 5.5 costs 5x ($0.50/$2.50)


def cost(model: str, *, input_tokens: int, output_tokens: int, cache_read_tokens: int = 0,
         cache_write_tokens: int = 0) -> float:
    p_in, p_out, p_cr, p_cw = PRICES.get(model, PRICES["claude-opus-5-5"])
    threshold, mult = LONG_CONTEXT.get(model, (None, 1.0))
    if threshold is not None and input_tokens + cache_read_tokens + cache_write_tokens > threshold:
        p_in, p_out, p_cr, p_cw = (p * mult for p in (p_in, p_out, p_cr, p_cw))
    return (input_tokens * p_in + output_tokens * p_out + cache_read_tokens * p_cr + cache_write_tokens * p_cw) / 1e6
