"""USD per 1M tokens: (input, output, cache_read, cache_write_5m). Check against the current Anthropic price list."""

PRICES: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}


def cost(model: str, *, input_tokens: int, output_tokens: int, cache_read_tokens: int = 0,
         cache_write_tokens: int = 0) -> float:
    p_in, p_out, p_cr, p_cw = PRICES.get(model, PRICES["claude-opus-5-5"])
    return (input_tokens * p_in + output_tokens * p_out + cache_read_tokens * p_cr + cache_write_tokens * p_cw) / 1e6
