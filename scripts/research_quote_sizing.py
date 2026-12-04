"""Compare fixed quoting with an inventory-based size taper on fresh synthetic seeds."""
import json
import statistics
from dataclasses import replace
from unittest.mock import patch

from yubi_mm.engine import Engine
from yubi_mm.evaluation import metrics
from yubi_mm.model import Config, SCENARIOS
from yubi_mm.scenarios import generate
from yubi_mm.strategy import quotes


def tapered_quotes(policy, state, config):
    """Scale down only the quote which would increase absolute inventory."""
    result = []
    for side, price, quantity in quotes(policy, state, config):
        if side * state.position > 0:
            remaining = max(0, config.limit - abs(state.position))
            quantity = min(quantity, (quantity * remaining + config.limit - 1) // config.limit)
        if quantity:
            result.append((side, price, quantity))
    return result


def main():
    seeds = range(900, 912)
    output = {}
    base = Config()
    profiles = {
        "default": base,
        "higher_fees": replace(base, fee_bps=3),
        "slower_acks": replace(base, ack_latency=4, cancel_latency=6),
    }
    for label, config in profiles.items():
        output[label] = {}
        for scenario in SCENARIOS:
            pairs = []
            for seed in seeds:
                events = generate(seed, scenario)
                fixed = metrics(Engine("fixed", config).run(events))
                with patch("yubi_mm.engine.quotes", tapered_quotes):
                    taper = metrics(Engine("fixed", config).run(events))
                pairs.append((fixed, taper))
            differences = [new["net_pnl_ticks"] - old["net_pnl_ticks"] for old, new in pairs]
            output[label][scenario] = {
                "fixed_mean_pnl": statistics.mean(old["net_pnl_ticks"] for old, _ in pairs),
                "taper_mean_pnl": statistics.mean(new["net_pnl_ticks"] for _, new in pairs),
                "pnl_delta": statistics.mean(differences),
                "pnl_delta_by_seed": dict(zip(seeds, differences)),
                "pnl_wins": sum(delta > 0 for delta in differences),
                "mean_drawdown_delta": statistics.mean(new["worst_drawdown_ticks"] - old["worst_drawdown_ticks"] for old, new in pairs),
                "mean_peak_inventory_delta": statistics.mean(new["peak_inventory_lots"] - old["peak_inventory_lots"] for old, new in pairs),
                "mean_filled_lots_delta": statistics.mean(new["filled_qty"] - old["filled_qty"] for old, new in pairs),
                "risk_breaches": sum(old["risk_breaches"] + new["risk_breaches"] for old, new in pairs),
            }
    print(json.dumps(output, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
