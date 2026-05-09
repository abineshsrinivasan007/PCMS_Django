"""Cost calculation service using real Anthropic published pricing (May 2026)."""
from decimal import Decimal, ROUND_HALF_UP


# ─── Published Anthropic pricing (May 2026) ───────────────────────────────────
# Keys: lowercase fragments that appear in real model name strings from API.
# Matched in priority order: opus → sonnet → haiku → default (sonnet rates)

PRICING_TABLE = {
    "opus": {
        "input":       Decimal("15.000000"),
        "output":      Decimal("75.000000"),
        "cache_write": Decimal("18.750000"),
        "cache_read":  Decimal("1.500000"),
        "web_search":  Decimal("0.010000"),
    },
    "sonnet": {
        "input":       Decimal("3.000000"),
        "output":      Decimal("15.000000"),
        "cache_write": Decimal("3.750000"),
        "cache_read":  Decimal("0.300000"),
        "web_search":  Decimal("0.010000"),
    },
    "haiku": {
        "input":       Decimal("0.800000"),
        "output":      Decimal("4.000000"),
        "cache_write": Decimal("1.000000"),
        "cache_read":  Decimal("0.080000"),
        "web_search":  Decimal("0.010000"),
    },
}

DEFAULT_PRICING = PRICING_TABLE["sonnet"]


def get_pricing_for_model(model_name: str) -> dict:
    """Return the correct pricing dict for a model name string from the API."""
    if not model_name:
        return DEFAULT_PRICING
    lower = model_name.lower()
    for family in ("opus", "sonnet", "haiku"):
        if family in lower:
            return PRICING_TABLE[family]
    return DEFAULT_PRICING


def _tokens_to_cost(tokens: int, price_per_million: Decimal) -> Decimal:
    """Convert token count to USD cost using Decimal precision."""
    if not tokens:
        return Decimal("0")
    return (Decimal(str(tokens)) * price_per_million / Decimal("1000000")).quantize(
        Decimal("0.000001"), rounding=ROUND_HALF_UP
    )


def calculate_cost(
    model_name: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    web_searches: int = 0,
) -> dict:
    """
    Calculate full cost breakdown for a usage record.

    Returns a dict:
      {
        'input_cost':       Decimal,
        'output_cost':      Decimal,
        'cache_read_cost':  Decimal,
        'cache_write_cost': Decimal,
        'web_search_cost':  Decimal,
        'total_cost':       Decimal,
        'pricing_family':   str,
      }
    """
    pricing = get_pricing_for_model(model_name)

    input_cost = _tokens_to_cost(input_tokens, pricing["input"])
    output_cost = _tokens_to_cost(output_tokens, pricing["output"])
    cache_read_cost = _tokens_to_cost(cache_read_tokens, pricing["cache_read"])
    cache_write_cost = _tokens_to_cost(cache_write_tokens, pricing["cache_write"])
    web_search_cost = (
        Decimal(str(web_searches)) * pricing["web_search"]
        if web_searches
        else Decimal("0")
    )

    total_cost = (
        input_cost + output_cost + cache_read_cost + cache_write_cost + web_search_cost
    ).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)

    # Determine which family was matched
    lower = (model_name or "").lower()
    family = next(
        (f for f in ("opus", "sonnet", "haiku") if f in lower), "sonnet"
    )

    return {
        "input_cost": input_cost,
        "output_cost": output_cost,
        "cache_read_cost": cache_read_cost,
        "cache_write_cost": cache_write_cost,
        "web_search_cost": web_search_cost,
        "total_cost": total_cost,
        "pricing_family": family,
    }


def seed_model_pricing():
    """
    Idempotently seed ModelPricing table from PRICING_TABLE.
    Call once after migrations: python manage.py seed_pricing
    """
    from dashboard.models import ModelPricing

    for family, p in PRICING_TABLE.items():
        ModelPricing.objects.update_or_create(
            model_family=f"claude-{family}-4",
            defaults={
                "input_per_million": p["input"],
                "output_per_million": p["output"],
                "cache_write_per_million": p["cache_write"],
                "cache_read_per_million": p["cache_read"],
                "web_search_per_request": p["web_search"],
            },
        )
    print("[*] ModelPricing seeded: opus, sonnet, haiku (May 2026 rates).")
