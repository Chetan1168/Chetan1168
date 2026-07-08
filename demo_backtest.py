from __future__ import annotations

import csv
import math
import random
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"


def generate_synthetic_data(market_path: Path, option_path: Path, periods: int = 180, seed: int = 42) -> None:
    rng = random.Random(seed)
    prices: List[Dict[str, str]] = []
    option_rows: List[Dict[str, str]] = []

    price = 100.0
    for idx in range(periods):
        trend = math.sin(idx / 8.0) * 1.2
        shock = (rng.random() - 0.5) * 3.5
        price = max(70.0, price + trend + shock)
        close = round(price, 2)
        volume = 1200 + int(rng.random() * 600)
        date = f"2026-01-{(idx % 28) + 1:02d}"
        if idx >= 28:
            date = f"2026-02-{(idx % 28) + 1:02d}"
        if idx >= 56:
            date = f"2026-03-{(idx % 28) + 1:02d}"
        if idx >= 84:
            date = f"2026-04-{(idx % 28) + 1:02d}"
        if idx >= 112:
            date = f"2026-05-{(idx % 28) + 1:02d}"
        if idx >= 140:
            date = f"2026-06-{(idx % 28) + 1:02d}"
        prices.append({"date": date, "close": str(close), "volume": str(volume)})

        premium = round(max(0.6, close / 55 + math.sin(idx / 5.0) * 0.9 + (rng.random() - 0.5) * 1.1), 2)
        delta = round(min(0.95, max(0.25, 0.45 + (close - 100) / 1000 + rng.random() * 0.08)), 2)
        strike = 100 + ((idx % 5) * 5)
        expiry = "2026-06-20"
        option_rows.append(
            {
                "date": date,
                "option_type": "CALL",
                "strike": str(strike),
                "expiry": expiry,
                "premium": str(premium),
                "delta": str(delta),
            }
        )

    market_path.parent.mkdir(parents=True, exist_ok=True)
    option_path.parent.mkdir(parents=True, exist_ok=True)

    with market_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["date", "close", "volume"])
        writer.writeheader()
        writer.writerows(prices)

    with option_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["date", "option_type", "strike", "expiry", "premium", "delta"])
        writer.writeheader()
        writer.writerows(option_rows)


def load_prices(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_options(path: Path) -> Dict[str, Dict[str, str]]:
    rows = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows[row["date"]] = row
    return rows


def run_backtest(
    market_path: Path | None = None,
    option_path: Path | None = None,
    starting_equity: float = 100_000.0,
    risk_per_trade_pct: float = 0.002,
) -> Dict[str, object]:
    market_path = market_path or DATA_DIR / "market_prices.csv"
    option_path = option_path or DATA_DIR / "option_chain.csv"

    prices = load_prices(market_path)
    options = load_options(option_path)

    trades: List[Dict[str, str]] = []
    equity = starting_equity
    peak_equity = equity
    max_drawdown_pct = 0.0
    max_profit = 0.0
    max_loss = 0.0
    stop_loss_hits: List[Dict[str, str]] = []
    open_position: Dict[str, object] | None = None
    prev_ema: float | None = None
    trade_count = 0

    for row in prices:
        date = row["date"]
        close = float(row["close"])
        option = options[date]

        if prev_ema is None:
            ema = close
        else:
            ema = (close * 0.3) + (prev_ema * 0.7)

        if open_position is None:
            if close > ema and equity > 0:
                premium = float(option["premium"])
                stop_loss_pct = 0.25
                size = max(1, int((equity * risk_per_trade_pct) / max(premium, 1.0)))
                open_position = {
                    "date": date,
                    "entry_price": premium,
                    "entry_close": close,
                    "stop_loss_pct": stop_loss_pct,
                    "size": size,
                    "strike": option["strike"],
                    "expiry": option["expiry"],
                    "symbol": f"CALL {option['strike']} {option['expiry']}",
                    "entry_ema": ema,
                }
                trades.append(
                    {
                        "date": date,
                        "action": "BUY",
                        "symbol": open_position["symbol"],
                        "quantity": str(size),
                        "price": f"{premium:.2f}",
                        "pnl": "",
                        "reason": f"close {close:.2f} above EMA {ema:.2f}",
                    }
                )
                trade_count += 1
        else:
            premium = float(option["premium"])
            stop_loss_price = float(open_position["entry_price"]) * (1 - float(open_position["stop_loss_pct"]))
            pnl = (premium - float(open_position["entry_price"])) * int(open_position["size"])
            if premium <= stop_loss_price:
                equity += pnl
                stop_loss_hits.append(
                    {
                        "date": date,
                        "price": f"{premium:.2f}",
                        "entry_price": f"{float(open_position['entry_price']):.2f}",
                        "pnl": f"{pnl:.2f}",
                    }
                )
                trades.append(
                    {
                        "date": date,
                        "action": "SELL",
                        "symbol": open_position["symbol"],
                        "quantity": str(open_position["size"]),
                        "price": f"{premium:.2f}",
                        "pnl": f"{pnl:.2f}",
                        "reason": "stop-loss",
                    }
                )
                max_loss = min(max_loss, pnl)
                open_position = None
            elif close < ema:
                equity += pnl
                trades.append(
                    {
                        "date": date,
                        "action": "SELL",
                        "symbol": open_position["symbol"],
                        "quantity": str(open_position["size"]),
                        "price": f"{premium:.2f}",
                        "pnl": f"{pnl:.2f}",
                        "reason": f"close {close:.2f} below EMA {ema:.2f}",
                    }
                )
                max_profit = max(max_profit, pnl)
                open_position = None

        if equity > peak_equity:
            peak_equity = equity
        drawdown_pct = ((peak_equity - equity) / peak_equity) * 100 if peak_equity else 0.0
        max_drawdown_pct = max(max_drawdown_pct, drawdown_pct)

        prev_ema = ema

    if open_position is not None:
        final_premium = float(options[prices[-1]["date"]]["premium"])
        pnl = (final_premium - float(open_position["entry_price"])) * int(open_position["size"])
        equity += pnl
        trades.append(
            {
                "date": prices[-1]["date"],
                "action": "SELL",
                "symbol": open_position["symbol"],
                "quantity": str(open_position["size"]),
                "price": f"{final_premium:.2f}",
                "pnl": f"{pnl:.2f}",
                "reason": "end-of-period",
            }
        )

    return {
        "trades": trades,
        "trade_count": trade_count,
        "equity": round(equity, 2),
        "starting_equity": round(starting_equity, 2),
        "pnl": round(equity - starting_equity, 2),
        "max_drawdown_pct": round(max_drawdown_pct, 2),
        "max_profit": round(max_profit, 2),
        "max_loss": round(max_loss, 2),
        "stop_loss_hits": stop_loss_hits,
        "peak_equity": round(peak_equity, 2),
    }


def write_outputs(summary: Dict[str, object], results_dir: Path | None = None) -> Path:
    results_dir = results_dir or RESULTS_DIR
    results_dir.mkdir(parents=True, exist_ok=True)

    trade_log_path = results_dir / "trade_log.csv"
    with trade_log_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["date", "action", "symbol", "quantity", "price", "pnl", "reason"])
        writer.writeheader()
        writer.writerows(summary["trades"])

    summary_path = results_dir / "summary.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["metric", "value"])
        writer.writeheader()
        writer.writerow({"metric": "trade_count", "value": summary["trade_count"]})
        writer.writerow({"metric": "equity", "value": summary["equity"]})
        writer.writerow({"metric": "pnl", "value": summary["pnl"]})
        writer.writerow({"metric": "max_drawdown_pct", "value": summary["max_drawdown_pct"]})
        writer.writerow({"metric": "max_profit", "value": summary["max_profit"]})
        writer.writerow({"metric": "max_loss", "value": summary["max_loss"]})
        writer.writerow({"metric": "peak_equity", "value": summary["peak_equity"]})
        writer.writerow({"metric": "stop_loss_hits", "value": len(summary["stop_loss_hits"])})

    stop_loss_path = results_dir / "stop_losses.csv"
    with stop_loss_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["date", "price", "entry_price", "pnl"])
        writer.writeheader()
        writer.writerows(summary["stop_loss_hits"])

    return trade_log_path


if __name__ == "__main__":
    generate_synthetic_data(DATA_DIR / "market_prices.csv", DATA_DIR / "option_chain.csv", periods=180, seed=7)
    summary = run_backtest(
        market_path=DATA_DIR / "market_prices.csv",
        option_path=DATA_DIR / "option_chain.csv",
        starting_equity=100_000.0,
        risk_per_trade_pct=0.002,
    )
    output_path = write_outputs(summary)
    print(f"Generated {summary['trade_count']} trades and wrote {output_path}")
    print(f"Final equity: {summary['equity']} | PnL: {summary['pnl']}")
    print(f"Max drawdown: {summary['max_drawdown_pct']}% | Max profit: {summary['max_profit']} | Max loss: {summary['max_loss']}")
    print(f"Stop-loss hits: {len(summary['stop_loss_hits'])}")
