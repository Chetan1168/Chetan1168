import csv
import unittest
from pathlib import Path

from demo_backtest import generate_synthetic_data, run_backtest, write_outputs


class DemoBacktestTest(unittest.TestCase):
    def test_backtest_generates_multi_trade_metrics(self) -> None:
        root = Path(__file__).resolve().parents[1]
        data_dir = root / "data"
        results_dir = root / "results"

        generate_synthetic_data(
            data_dir / "market_prices.csv",
            data_dir / "option_chain.csv",
            periods=120,
            seed=7,
        )

        summary = run_backtest(
            market_path=data_dir / "market_prices.csv",
            option_path=data_dir / "option_chain.csv",
            starting_equity=100000,
            risk_per_trade_pct=0.002,
        )
        output_path = write_outputs(summary, results_dir)

        self.assertGreater(summary["trade_count"], 2)
        self.assertIn("max_drawdown_pct", summary)
        self.assertIn("max_profit", summary)
        self.assertIn("max_loss", summary)
        self.assertIn("stop_loss_hits", summary)
        self.assertGreaterEqual(summary["max_drawdown_pct"], 0.0)
        self.assertGreaterEqual(summary["trade_count"], len(summary["stop_loss_hits"]))
        self.assertTrue(output_path.exists())

        with (results_dir / "trade_log.csv").open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertGreater(len(rows), 0)


if __name__ == "__main__":
    unittest.main()
