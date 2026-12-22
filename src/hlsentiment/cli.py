"""Run the whole analysis and write tables, figures and a summary."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd

from hlsentiment import analysis, backtest, plots
from hlsentiment.data import DataError, build_dataset, load_sentiment, load_trades
from hlsentiment.synthetic import write_raw_data


def _markdown(table: pd.DataFrame, formats: dict[str, str]) -> str:
    lines = [
        f"| {table.index.name or ''} | " + " | ".join(formats) + " |",
        "|---" * (len(formats) + 1) + "|",
    ]
    for name, row in table.iterrows():
        cells = [f"{row[c]:{spec}}" if pd.notna(row[c]) else "n/a" for c, spec in formats.items()]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _summary(metrics: dict, by_regime: pd.DataFrame, bt: pd.DataFrame, synthetic: bool) -> str:
    tests = metrics["tests"]
    parts = ["# Results", ""]
    if synthetic:
        parts += ["> **SYNTHETIC DATA.** Random numbers that say nothing about markets.", ""]
    parts += [
        f"{metrics['sample']['fills']:,} fills by {metrics['sample']['accounts']} accounts over "
        f"{metrics['sample']['days']} days, {metrics['sample']['start']} to "
        f"{metrics['sample']['end']} (UTC).",
        "",
        "## Performance by regime",
        "",
        _markdown(by_regime, {
            "days": ".0f", "closing_fills": ",.0f", "win_rate": ".1%", "net_pnl": ",.0f",
            "net_bps": ".2f", "low": ".2f", "high": ".2f",
        }),
        "",
        "`net_bps` is net PnL over volume; `low` and `high` bound its 95% day-bootstrap interval.",
        "",
        "## Tests",
        "",
        "| Statistic | Value |",
        "|---|---|",
        *[f"| {name} | {value:.4g} |" for name, value in tests.items()],
        "",
        f"## Backtest ({metrics['backtest']['coin']})",
        "",
        _markdown(bt, {
            "total_return": ".1%", "sharpe": ".2f", "max_drawdown": ".1%",
            "time_in_market": ".0%", "annual_excess": ".1%", "annual_excess_low": ".1%",
            "annual_excess_high": ".1%",
        }),
        "",
        "`annual_excess` is the arithmetic annual return over buy and hold, with its 95% interval.",
        "",
    ]
    return "\n".join(parts)


def run(
    trades_path: Path, sentiment_path: Path, out: Path, coin: str = "BTC",
    cost_bps: float = 4.5, synthetic: bool = False,
) -> dict:
    """Run every step and return the metrics that are also written to metrics.json."""
    trades, quality = load_trades(trades_path)
    sentiment = load_sentiment(sentiment_path)
    fills = build_dataset(trades, sentiment)
    quality["dropped_no_sentiment"] = len(trades) - len(fills)

    daily = analysis.daily_performance(fills)
    intervals = analysis.regime_intervals(daily)
    by_regime = analysis.summarise(fills, "regime").join(intervals[["low", "high"]])
    tests = analysis.sentiment_tests(fills)
    concentration = analysis.account_concentration(fills)
    result = backtest.run_backtest(backtest.daily_closes(trades, coin), sentiment, cost_bps)

    metrics = {
        "synthetic": synthetic,
        "sample": {
            "fills": len(fills), "accounts": int(fills["account"].nunique()), "days": len(daily),
            "start": str(daily.index.min().date()), "end": str(daily.index.max().date()),
            "gross_pnl": float(fills["closed_pnl"].sum()), "fees": float(fills["fee"].sum()),
            "closing_win_rate": float(fills.loc[fills["is_close"], "is_win"].mean()),
        },
        "data_quality": quality,
        "tests": tests,
        "accounts": {
            "profitable": int((concentration["net_pnl"] > 0).sum()),
            "top_3_net_pnl": float(concentration["net_pnl"].head(3).sum()),
            "total_net_pnl": float(concentration["net_pnl"].sum()),
        },
        "backtest": {"coin": coin, "cost_bps": cost_bps, **result.metrics.attrs},
    }

    figures = out / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    for name, figure in {
        "regime_performance": plots.regime_performance(intervals, by_regime),
        "daily_scatter": plots.daily_scatter(
            daily, tests["daily_spearman"], tests["daily_spearman_p"]
        ),
        "segments": plots.segment_heatmaps(fills),
        "account_pnl": plots.account_pnl(concentration),
        "equity_curves": plots.equity_curves(result.equity, coin),
    }.items():
        if synthetic:
            figure.text(0.5, 0.5, "SYNTHETIC DATA", fontsize=44, color="#000000", alpha=0.12,
                        ha="center", va="center", rotation=20)
        figure.savefig(figures / f"{name}.png", dpi=150)
        plt.close(figure)

    by_regime.to_csv(out / "by_regime.csv")
    for segment in ("session", "size_tier", "account_type"):
        analysis.summarise(fills, [segment, "regime"]).to_csv(out / f"by_{segment}.csv")
    result.metrics.to_csv(out / "backtest.csv", index_label="strategy")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    (out / "summary.md").write_text(_summary(metrics, by_regime, result.metrics, synthetic))
    return metrics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hlsentiment", description=__doc__)
    parser.add_argument("--trades", type=Path, default=Path("data/raw/historical_data.csv"))
    parser.add_argument("--sentiment", type=Path, default=Path("data/raw/fear_greed_index.csv"))
    parser.add_argument("--out", type=Path, help="default: results, or results/synthetic")
    parser.add_argument("--coin", default="BTC", help="coin to backtest (default: BTC)")
    parser.add_argument("--cost-bps", type=float, default=4.5, help="trading cost per side")
    parser.add_argument("--synthetic", action="store_true", help="use generated random data")
    args = parser.parse_args(argv)
    out = args.out or Path("results/synthetic" if args.synthetic else "results")
    try:
        if args.synthetic:
            with tempfile.TemporaryDirectory() as folder:
                paths = write_raw_data(folder)
                run(*paths, out, args.coin, args.cost_bps, synthetic=True)
        else:
            run(args.trades, args.sentiment, out, args.coin, args.cost_bps)
    except (DataError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print((out / "summary.md").read_text())
    print(f"Tables and figures written to {out}/")
    return 0
