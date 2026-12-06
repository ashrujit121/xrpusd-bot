"""CLI entrypoint for the Delta Exchange India XRPUSD Trading Bot."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace
from pathlib import Path

from src.backtester import run_backtest
from src.bot import XRPTradingBot, create_broker
from src.config import ALLOWED_SYMBOL, MAX_LEVERAGE_CAP, BotConfig
from src.delta_client import DeltaIndiaClient
from src.risk_manager import RiskManager
from src.sentiment import GlobalSentimentAnalyzer


def _setup_logging(config: BotConfig) -> None:
    config.log_dir.mkdir(parents=True, exist_ok=True)
    log_file = config.log_dir / f"bot_{config.trading_mode}.log"
    fmt = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
    handlers: list[logging.Handler] = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(log_file, encoding="utf-8"),
    ]
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format=fmt,
        handlers=handlers,
        force=True,
    )


def cmd_run(args: argparse.Namespace) -> int:
    config = BotConfig.from_env(mode_override=args.mode)
    if args.leverage is not None:
        config = replace(config, leverage=args.leverage)
    _setup_logging(config)

    bot = XRPTradingBot(config)
    if args.once:
        bot.initialize()
        status = bot.run_cycle()
        print(f"Cycle completed: {status}")
        return 0

    try:
        bot.run_forever()
    except KeyboardInterrupt:
        print("\nBot stopped gracefully by user.")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    config = BotConfig.from_env(mode_override=args.mode)
    _setup_logging(config)

    broker = create_broker(config)
    spec = broker.get_xrpusd_product()
    xrp_ticker = broker.get_ticker(ALLOWED_SYMBOL)
    btc_ticker = broker.get_ticker("BTCUSD")

    analyzer = GlobalSentimentAnalyzer(config)
    sentiment = analyzer.analyze(
        xrp_ticker=xrp_ticker,
        btc_ticker=btc_ticker,
        force_refresh=True,
    )

    print("=" * 72)
    print(f"Delta Exchange India Bot Status | Mode: {config.trading_mode.upper()}")
    print(f"Contract: {spec.symbol} (product_id={spec.product_id}) | Leverage Cap: {config.leverage}x (max {MAX_LEVERAGE_CAP}x)")
    print(f"XRPUSD Mark: ${xrp_ticker.mark_price:.4f} | Bid/Ask: {xrp_ticker.best_bid:.4f}/{xrp_ticker.best_ask:.4f} | 24h: {xrp_ticker.mark_change_24h:+.2f}%")
    print(f"BTCUSD Mark: ${btc_ticker.mark_price:.2f} | 24h: {btc_ticker.mark_change_24h:+.2f}%")
    print("-" * 72)
    print(sentiment.summary)
    if sentiment.top_headlines:
        print("Top Global Headlines:")
        for h in sentiment.top_headlines:
            print(f"  [{h.score:+.2f} | {h.source} | {h.age_hours:.1f}h] {h.title}")
    print("-" * 72)

    try:
        avail = broker.get_available_balance_usd()
        positions = broker.get_all_open_positions()
        orders = broker.get_open_orders(product_id=spec.product_id)
        print(f"Available Margin: ${avail:.2f} USD (~Rs {avail * config.inr_per_usd:.2f})")
        print(f"Open Positions ({len(positions)}): {positions if positions else 'None'}")
        print(f"Open/Pending Orders ({len(orders)}): {len(orders)}")
    except Exception as exc:
        print(f"Account status unavailable ({exc})")

    stats = RiskManager(config).get_stats()
    print("-" * 72)
    print(
        f"Local Trade Journal: Trades={stats.total_trades} | Wins={stats.wins} | "
        f"Losses={stats.losses} | WinRate={stats.win_rate_pct:.2f}% | "
        f"NetPnL=${stats.total_pnl_usd:.2f} | AvgR={stats.avg_r_multiple:.2f} | PF={stats.profit_factor:.2f}"
    )
    print("=" * 72)
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    config = BotConfig.from_env(mode_override="paper")
    if args.leverage is not None:
        config = replace(config, leverage=args.leverage)
    if args.balance is not None:
        config = replace(config, paper_initial_balance_usd=args.balance)

    print(
        f"Running {args.days}-day causal backtest on Delta India XRPUSD "
        f"(Leverage={config.leverage}x, Balance=${config.paper_initial_balance_usd:.2f})..."
    )
    res = run_backtest(config, days=args.days)

    print("=" * 72)
    print(f"XRPUSD {res.days}-Day Backtest Results (Delta Exchange India Data)")
    print("-" * 72)
    print(f"Initial Balance : ${res.initial_balance_usd:.2f} USD")
    print(f"Final Balance   : ${res.final_balance_usd:.2f} USD ({res.total_return_pct:+.2f}%)")
    print(f"Max Drawdown    : {res.max_drawdown_pct:.2f}%")
    print(f"Total Trades    : {res.total_trades} (Long={res.long_trades}, Short={res.short_trades})")
    print(f"Wins / Losses   : {res.wins} / {res.losses}")
    print(f"Win Rate        : {res.win_rate_pct:.2f}%")
    print(f"Profit Factor   : {res.profit_factor:.3f}")
    print(f"Expectancy (R)  : {res.avg_r_multiple:+.3f}R")
    if res.by_setup:
        print("-" * 72)
        print("Breakdown by Strategy Setup:")
        for setup, stats in res.by_setup.items():
            print(
                f"  {setup:<20} Trades={int(stats['trades']):<3} "
                f"WinRate={stats['win_rate_pct']:.1f}% PnL=${stats['pnl']:+.2f}"
            )
    print("=" * 72)
    return 0


def cmd_close(args: argparse.Namespace) -> int:
    config = BotConfig.from_env(mode_override=args.mode)
    _setup_logging(config)
    broker = create_broker(config)
    res = broker.close_xrpusd_position()
    RiskManager(config).clear_active_trade()
    if res is None:
        print("No open XRPUSD position found; any orphan reduce-only orders were cleared.")
    else:
        print(f"Closed XRPUSD position via order #{res.order_id} (side={res.side}, size={res.size}).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Delta Exchange India XRPUSD Sentiment & Multi-Timeframe Trading Bot"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Start the XRPUSD trading bot")
    p_run.add_argument("--mode", choices=["paper", "testnet", "live"], default=None)
    p_run.add_argument("--leverage", type=int, default=None, help="Leverage 1..10 (capped at 10)")
    p_run.add_argument("--once", action="store_true", help="Run a single analysis/execution cycle and exit")
    p_run.set_defaults(func=cmd_run)

    p_status = sub.add_parser("status", help="Show live XRPUSD market, global sentiment, and positions")
    p_status.add_argument("--mode", choices=["paper", "testnet", "live"], default=None)
    p_status.set_defaults(func=cmd_status)

    p_bt = sub.add_parser("backtest", help="Backtest strategy on historical Delta India XRPUSD candles")
    p_bt.add_argument("--days", type=int, default=30, help="Lookback days (e.g. 14, 30, 60)")
    p_bt.add_argument("--leverage", type=int, default=None, help="Leverage 1..10")
    p_bt.add_argument("--balance", type=float, default=None, help="Starting capital in USD")
    p_bt.set_defaults(func=cmd_backtest)

    p_close = sub.add_parser("close", help="Close active XRPUSD position and cancel exit orders")
    p_close.add_argument("--mode", choices=["paper", "testnet", "live"], default=None)
    p_close.set_defaults(func=cmd_close)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
