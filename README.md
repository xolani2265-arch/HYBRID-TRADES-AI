# HYBRID TRADES AI

Deriv-focused hybrid scalping research and execution system using Python for analysis and MQL5 for MetaTrader 5 execution.

> **Safety status: DEMO ONLY.** Live order execution is not part of the initial release. No strategy is considered profitable until independently validated.

## Architecture

- **Python brain:** market data processing, feature engineering, research, strategy evaluation, probability estimation, logging and model validation.
- **MQL5 Expert Advisor:** broker-facing execution, position management and independent risk enforcement.
- **Bridge:** local, authenticated, schema-validated communication between Python and the EA. The bridge protocol will be selected and tested before execution integration.
- **Research and validation:** reproducible backtests, chronological validation, walk-forward tests and demo forward testing.

## Primary trading style: scalping

Scalping is the primary style. The system uses tick-level execution awareness, M1 triggers and M5/M15 context where validated. It remains selective: no-trade is preferred when the estimated edge does not cover transaction costs.

Strategy research is organized into:
- [Scalping specification](docs/SCALPING_SPEC.md)
- [714 time-window method](docs/714_METHOD_SPEC.md)
- [Price Action, ICT, SMC and other strategy research framework](docs/STRATEGY_RESEARCH_FRAMEWORK.md)
- [Strategy video and PDF research library](docs/STRATEGY_VIDEO_PDF_LIBRARY.md)
- [Price Action Engine V1 implementation contract](docs/PRICE_ACTION_ENGINE_V1.md)
- [Price Action Engine V2 implementation contract](docs/PRICE_ACTION_ENGINE_V2.md)
- [Price Action Engine V3 implementation contract](docs/PRICE_ACTION_ENGINE_V3.md)
- [Unified Decision Scoring V4 contract](docs/DECISION_SCORING_V4.md)
- [Strategy Evaluation and Routing V5 contract](docs/STRATEGY_ROUTER_V5.md)
- [ICT/SMC-inspired Structure Engine V6 contract](docs/ICT_SMC_ENGINE_V6.md)
- [Unified Market-Quality Decision Engine V7 contract](docs/DECISION_ENGINE_V7.md)
- [Deriv MT5 read-only data connector V8](docs/MT5_READ_ONLY_V8.md)
- [V9 causal Price Action backtest](docs/PRICE_ACTION_BACKTEST_V9.md)
- [V10 Deriv historical data export](docs/HISTORICAL_DATA_EXPORT_V10.md)

## Initial market scope

Deriv MT5 instruments: Synthetic Indices, Forex and Metals. Instruments are discovered from the connected terminal. A symbol is eligible for automated trading only after its specifications and strategy applicability have been validated.

## Non-negotiable safeguards

1. Demo-only operation by default.
2. The EA independently enforces all risk limits.
3. Python cannot disable or override EA safety controls.
4. No martingale, grid recovery or loss-chasing.
5. No assumption that random-looking synthetic prices are predictable.
6. No model promotion without out-of-sample and forward validation.
7. Missing data, stale signals, bridge failures or invalid specifications mean **NO TRADE**.
8. Credentials and account secrets must never be committed to Git.

## Development status

**Phase 0 — Foundation:** project structure, configuration contract, architecture and test conventions.

**Phase 1 — Connectivity:** V8 read-only Deriv MT5 connector implemented and locally smoke-tested on BTCUSD, Volatility 75 Index and Volatility 100 (1s) Index. Live ticks and 200 completed M1/M5/M15/H1 candles were retrieved and OHLC validation passed. V10 adds a demo-only CSV exporter and metadata manifest; local export validation is pending.

**Phase 2 — Research:** V9 causal breakout/retest detector and OHLC backtest implemented as research-only baseline. V10 historical data export supports repeatable offline datasets; instrument-specific execution-cost calibration and strategy validation remain pending.

**Phase 3 — Decision engine:** V4 heuristic evidence scoring, V5 research-only strategy-family routing, V6 ICT/SMC-inspired structure primitives and V7 market-quality decision gating are implemented; calibrated probability estimation, portfolio-level risk checks and empirical validation remain pending.

**Phase 4 — Demo execution:** MQL5 EA, bridge, order lifecycle and fault recovery.

**Phase 5 — Validation:** walk-forward, stress tests and sustained demo forward testing.

## Time convention

All internal timestamps are timezone-aware UTC. User-facing logs and reports use South African Standard Time (Africa/Johannesburg, UTC+2). Broker server time must be explicitly converted; it must never be assumed to equal local time.

## Local setup

Use a supported 64-bit Python version compatible with the official MetaTrader5 package and the installed Windows/MT5 environment. Create a virtual environment, install the project in editable mode, then run the test suite. Detailed setup instructions will be added after the connectivity phase is verified.

## Disclaimer

This is experimental software for research and demo testing. It does not guarantee returns and is not authorized for live trading.
