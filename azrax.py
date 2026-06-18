"""
╔════════════════════════════════════════════════════════════════╗
║   AZRAX AI PRO v4.0 — World-Class Forex Trading Bot          ║
║   by ISAAM INTERNATIONAL                                      ║
║                                                               ║
║   ONE COMMAND: python azrax.py                                ║
║   Dashboard: http://localhost:8080                            ║
║                                                               ║
║   Max Profit / Min DD • All Market Conditions • Cost-Aware   ║
╚════════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations
import sys, os, time, signal, json, logging, threading, traceback
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Optional

# Add project root to path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.config import Config, PRESETS, MODERATE, CONSERVATIVE, AGGRESSIVE
from core.data import DataManager
from core.regime import RegimeDetector, RegimeResult
from core.engine import TradingEngine, Signal, Position, TradeResult
from core.broker import Broker
from core.dashboard import Dashboard
from license import LicenseManager
from core.ml_engine import AdaptiveMLEngine
from core.news_filter import NewsFilter
from core.recovery import RecoverySystem

# ─── Logging Setup ───

def setup_logging(level: str = "INFO"):
    log_dir = PROJECT_ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    fmt = '%(asctime)s | %(levelname)-8s | %(message)s'
    datefmt = '%H:%M:%S'

    logging.basicConfig(level=getattr(logging, level.upper()), format=fmt, datefmt=datefmt)

    fh = logging.FileHandler(log_dir / f"azrax_{datetime.now().strftime('%Y%m%d')}.log")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter('%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s'))
    logging.getLogger().addHandler(fh)

logger = logging.getLogger("AzraxPro")


# ═══════════════════════════════════════════════════════════
#  MAIN BOT CLASS
# ═══════════════════════════════════════════════════════════

class AzraxPro:
    """World-Class Forex Trading Bot — Max Profit, Min DD."""

    def __init__(self, config: Config = None):
        self.config = config or MODERATE
        self._running = False
        self._paused = False
        self._stop_event = threading.Event()

        # Modules
        self.data = DataManager(self.config)
        self.broker = Broker(self.config)
        self.engine = TradingEngine(self.config)
        self.regime_detector = RegimeDetector()
        self.license = LicenseManager()
        self.ml = AdaptiveMLEngine()
        self.news_filter = NewsFilter()
        self.recovery = RecoverySystem(self.config)
        self.dashboard = Dashboard(bot=self, port=self.config.dashboard_port)

        # State
        self._current_regime = RegimeResult("RANGE", 0.5, 0, 50, 0)
        self._symbol_data: Dict[str, Dict[str, object]] = {}
        self._cycle = 0
        self._start_time: Optional[datetime] = None
        self._closed_trades: List[TradeResult] = []
        self.active_pairs = self.config.default_pairs
        self.active_strategies = ["trend", "reversion", "breakout", "momentum", "scalper", "multi_tf", "smart_money", "session_mom"]

        logger.info("=" * 55)
        logger.info("  AZRAX AI PRO v5.0 — World-Class Forex Bot")
        logger.info("=" * 55)

    # ─── Initialization ────────────────────────────────────

    def initialize(self) -> bool:
        """Full initialization. Returns True if ready."""
        try:
            logger.info("[SETUP] Initializing AZRAX AI PRO v5.0...")

            # License Check and Feature Gating
            lic_key = os.environ.get("AZRAX_LICENSE_KEY", "")
            lic = self.license.check(lic_key if lic_key else None)
            
            if lic.valid:
                logger.info("  [OK] License Valid: Tier = %s | Expiry = %d days left", lic.tier, lic.days_left)
                # Gate active pairs and strategies
                self.active_pairs = self.config.default_pairs[:lic.max_pairs]
                
                if lic.tier == "DEMO":
                    self.active_strategies = ["trend", "reversion"]
                elif lic.tier == "BASIC":
                    self.active_strategies = ["trend", "reversion", "breakout", "momentum", "scalper"]
                elif lic.tier == "PRO":
                    self.active_strategies = ["trend", "reversion", "breakout", "momentum", "scalper", "multi_tf", "session_mom"]
                else:  # ELITE & LIFETIME
                    self.active_strategies = ["trend", "reversion", "breakout", "momentum", "scalper", "multi_tf", "smart_money", "session_mom"]
            else:
                logger.warning("  [WARN] License Invalid: %s", lic.message)
                logger.info("  [INFO] Defaulting to DEMO limitations: 2 pairs only, 0.01 lot size cap")
                self.active_pairs = ["EURUSD", "GBPUSD"]
                self.active_strategies = ["trend", "reversion"]

            # Broker MT5 Connection
            self.broker.connect()
            if not self.broker.is_simulation():
                self.data._mt5_connected = True
                logger.info("  [OK] Data Manager MT5 connection synchronized")
            else:
                if not self.config.simulate_mode:
                    logger.error("  [FAIL] MetaTrader 5 not found or could not connect!")
                    logger.error("  [FAIL] Make sure MT5 is open, logged in, and 'Allow Algorithmic Trading' is enabled.")
                    logger.error("  [FAIL] To run in fake paper-trading mode, pass --simulate")
                    return False
                
            mode = "SIMULATION" if self.broker.is_simulation() else "MT5"
            logger.info("  [OK] Broker Connection Mode: %s", mode)
            
            # Apply Dynamic Balance Profile for simulation mode too
            if self.broker.is_simulation():
                from core.config import BalanceProfile
                profile = BalanceProfile.from_equity(
                    self.config.balance, 
                    self.broker.account_type, 
                    "prop-firm" if self.config.prop_firm_mode else "normal"
                )
                self.config.apply_profile(profile)

            # Warm-up / Fetch Data for active pairs
            ok_pairs = []
            for pair in self.active_pairs:
                try:
                    df = self.data.fetch(pair, "H1", 200)
                    if df is not None and len(df) > 20:
                        ok_pairs.append(pair)
                        logger.info("  [OK] %s: %d bars warmed up", pair, len(df))
                    else:
                        logger.warning("  [WARN] %s: warm up failed (no data)", pair)
                except Exception:
                    logger.warning("  [WARN] %s: fetch error", pair)

            if not ok_pairs:
                logger.error("  [FAIL] No historical data available for active trading universe!")
                return False

            # Dashboard Launch
            self.dashboard.start()
            logger.info("  [OK] Dashboard Running: http://localhost:%d", self.config.dashboard_port)

            self._start_time = datetime.now(timezone.utc)
            logger.info("[OK] AZRAX AI PRO v5.0 Initialized! Active Pairs: %s", ok_pairs)
            return True

        except Exception as e:
            logger.error("[FAIL] Initialization error: %s", e)
            logger.error(traceback.format_exc())
            return False

    # ─── Main Trading Loop ─────────────────────────────────

    def run(self):
        """Main trading loop — runs until stopped."""
        if not self._start_time:
            logger.error("Call initialize() first!")
            return

        self._running = True
        self._consecutive_errors = 0
        logger.info("[START] AZRAX AI PRO is LIVE!")

        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        while self._running and not self._stop_event.is_set():
            try:
                if self._paused:
                    time.sleep(1)
                    continue

                self._cycle += 1
                cycle_start = time.time()

                # Step 1: Update market data
                self._update_data()

                # Step 2: Detect regime
                self._detect_regime()

                # Step 3: Generate signals
                signals = self._generate_signals()

                # Step 4: Execute trades
                self._execute_signals(signals)

                # Step 5: Manage positions (exits)
                self._manage_positions()

                # Step 6: Daily reset check
                self._check_daily_reset()



                # Reset error counter on success
                self._consecutive_errors = 0

                # Log cycle summary
                if self._cycle % 10 == 0:
                    self._log_status(cycle_start)

                # Sleep
                elapsed = time.time() - cycle_start
                time.sleep(max(1.0, self.config.cycle_interval - elapsed))

            except KeyboardInterrupt:
                break
            except Exception as e:
                self._consecutive_errors += 1
                backoff = min(60, 5 * self._consecutive_errors)
                logger.error("Loop error (#%d): %s — retrying in %ds",
                             self._consecutive_errors, e, backoff)
                # Try to re-sync MT5 connection if it dropped
                if self._consecutive_errors % 5 == 0:
                    try:
                        self.broker.connect()
                        if not self.broker.is_simulation():
                            self.data._mt5_connected = True
                        logger.info("[RECONNECT] Broker reconnected after %d errors", self._consecutive_errors)
                    except Exception:
                        pass
                time.sleep(backoff)

        self._shutdown()

    # ─── Step 1: Data Update ───────────────────────────────

    def _update_data(self):
        """Fetch latest data for active pairs."""
        for pair in self.active_pairs:
            try:
                for tf in self.config.timeframes:
                    key = f"{pair}_{tf}"
                    df = self.data.fetch_with_indicators(pair, tf, 500)
                    if df is not None and len(df) > 20:
                        self._symbol_data[key] = df
                        # Update broker prices
                        self.broker.update_prices(pair, float(df["close"].iloc[-1]))
            except Exception:
                pass

    # ─── Step 2: Regime Detection ──────────────────────────

    def _detect_regime(self):
        """Classify current market regime."""
        # Use H1 data from first available active pair
        for pair in self.active_pairs:
            key = f"{pair}_H1"
            if key in self._symbol_data:
                df = self._symbol_data[key]
                if df is not None and len(df) > 50:
                    self._current_regime = self.regime_detector.classify(df)
                    return

    # ─── Step 3: Signal Generation ─────────────────────────

    def _generate_signals(self) -> List[Signal]:
        """Generate signals from strategy engine filtered by license gates, news filter, and ML Scorer."""
        signal_data = {}
        for pair in self.active_pairs:
            key = f"{pair}_H1"
            if key in self._symbol_data:
                df = self._symbol_data[key]
                if df is not None and len(df) > 50:
                    signal_data[pair] = df

        if not signal_data:
            return []

        # Generate raw signals from engine
        raw_signals = self.engine.generate_signals(signal_data, self._current_regime)
        
        filtered = []
        for sig in raw_signals:
            # 1. License strategies gate check
            if sig.strategy not in self.active_strategies:
                continue
                
            # 2. News Filter Check
            is_safe, reason = self.news_filter.is_safe_to_trade(sig.symbol, datetime.now(timezone.utc))
            if not is_safe:
                logger.info("News Filter BLOCKED signal for %s: %s", sig.symbol, reason)
                continue
                
            # 3. ML Scorer check
            df = signal_data[sig.symbol]
            ml_score = self.ml.score_signal(df, sig.direction, self._current_regime.regime)
            logger.info("ML Scorer evaluation for %s %s: %.2f", sig.symbol, sig.direction, ml_score)
            
            # Hybrid AI filtering: skip if ML is highly confident it's a loss
            if ml_score < 0.40:
                logger.info("ML Scorer REJECTED signal for %s %s (score %.2f < 0.40)", sig.symbol, sig.direction, ml_score)
                continue
                
            # Enhance strength using ML prediction
            sig.strength = min(1.0, sig.strength * (0.8 + 0.4 * ml_score))
            filtered.append(sig)
            
        return filtered

    # ─── Step 4: Trade Execution ───────────────────────────

    def _execute_signals(self, signals: List[Signal]):
        """Execute validated signals."""
        account = self.broker.get_account_info()
        equity = account.get("equity", self.config.balance)
        open_positions = self.broker.get_open_positions()

        for sig in signals[:2]:  # Max 2 new trades per cycle
            try:
                # Risk check
                can_trade, reason = self.engine.risk.can_trade(sig, open_positions, equity)
                if not can_trade:
                    logger.debug("Signal rejected: %s — %s", sig.symbol, reason)
                    continue

                # Calculate lot size
                lot = self.engine.risk.calculate_lot_size(sig, equity, self._current_regime)
                if lot < 0.01:
                    continue

                # License lot size check
                lic = self.license.info
                if lot > lic.max_lot:
                    lot = lic.max_lot

                # Open position
                pos = self.broker.open_position(sig, lot)
                if pos:
                    open_positions.append(pos)

            except Exception as e:
                logger.error("Execution error: %s", e)

    # ─── Step 5: Position Management ───────────────────────

    def _manage_positions(self):
        """Check all exit conditions for open positions."""
        positions = self.broker.get_open_positions()
        if not positions:
            return

        for pos in positions:
            try:
                bid, ask = self.broker.get_price(pos.symbol)
                current_price = bid if pos.direction == "BUY" else ask

                # Get current ATR
                key = f"{pos.symbol}_H1"
                df = self._symbol_data.get(key)
                current_atr = float(df["atr_14"].iloc[-1]) if df is not None and "atr_14" in df.columns else pos.atr_at_open

                hours_open = (datetime.now(timezone.utc) - pos.open_time).total_seconds() / 3600
                equity = self.broker.get_account_info().get("equity", self.config.balance)

                # 1. Recovery System Evaluation
                recovery_action = self.recovery.evaluate(
                    pos, current_price, current_atr, self._current_regime, equity
                )
                
                if recovery_action:
                    if recovery_action in ["EMERGENCY_EXIT", "MANAGED_EXIT"]:
                        result = self.broker.close_position(pos.ticket, recovery_action)
                        if result:
                            if df is not None:
                                self.ml.record_outcome(df, pos.direction, self._current_regime.regime, False)
                            self.engine.risk.record_trade(result.net_pnl, pos.strategy)
                            self._closed_trades.append(result)
                        continue

                    elif recovery_action == "EMERGENCY_EXIT_WITH_HEDGE":
                        hedge_ticket = self.recovery.hedge_tracker.get_hedge_ticket(pos.ticket)
                        # Close original position
                        res_orig = self.broker.close_position(pos.ticket, "EMERGENCY_EXIT")
                        if res_orig:
                            if df is not None:
                                self.ml.record_outcome(df, pos.direction, self._current_regime.regime, False)
                            self.engine.risk.record_trade(res_orig.net_pnl, pos.strategy)
                            self._closed_trades.append(res_orig)
                        
                        # Close hedge position
                        if hedge_ticket:
                            res_hedge = self.broker.close_position(hedge_ticket, "EMERGENCY_EXIT")
                            if res_hedge:
                                self.engine.risk.record_trade(res_hedge.net_pnl, "hedge_recovery")
                                self._closed_trades.append(res_hedge)
                        
                        self.recovery.hedge_tracker.remove(pos.ticket)
                        continue

                    elif recovery_action == "CLOSE_HEDGE_BASKET":
                        hedge_ticket = self.recovery.hedge_tracker.get_hedge_ticket(pos.ticket)
                        # Close original position
                        res_orig = self.broker.close_position(pos.ticket, "HEDGE_BASKET_CLOSE")
                        if res_orig:
                            if df is not None:
                                self.ml.record_outcome(df, pos.direction, self._current_regime.regime, res_orig.net_pnl > 0)
                            self.engine.risk.record_trade(res_orig.net_pnl, pos.strategy)
                            self._closed_trades.append(res_orig)
                        
                        # Close hedge position
                        if hedge_ticket:
                            res_hedge = self.broker.close_position(hedge_ticket, "HEDGE_BASKET_CLOSE")
                            if res_hedge:
                                self.engine.risk.record_trade(res_hedge.net_pnl, "hedge_recovery")
                                self._closed_trades.append(res_hedge)
                        
                        self.recovery.hedge_tracker.remove(pos.ticket)
                        continue

                    elif recovery_action == "HEDGE":
                        hedge_sig = self.recovery.build_hedge_signal(pos, current_price, current_atr)
                        if hedge_sig:
                            new_vol = round(pos.volume * 0.5, 2)
                            if new_vol >= 0.01:
                                hedge_pos = self.broker.open_position(hedge_sig, new_vol)
                                if hedge_pos:
                                    self.recovery.hedge_tracker.register_hedge(pos.ticket, hedge_pos.ticket, hedge_pos.entry_price)
                                    logger.info("[RECOVERY] Successfully opened hedge position ticket %d for original ticket %d", hedge_pos.ticket, pos.ticket)
                        continue
                        
                    elif recovery_action == "TIGHTEN":
                        if pos.direction == "BUY":
                            pos.sl = current_price - 0.5 * current_atr
                            pos.tp = current_price + 2.0 * current_atr
                        else:
                            pos.sl = current_price + 0.5 * current_atr
                            pos.tp = current_price - 2.0 * current_atr
                        pos.tightened = True
                        logger.info("[RECOVERY] Tightened parameters for ticket %d due to low activity", pos.ticket)
                        
                    elif recovery_action == "SCALE_IN":
                        new_vol = round(pos.volume * 0.3, 2)
                        if new_vol >= 0.01:
                            scale_sig = Signal(pos.symbol, pos.direction, "recovery_scale", 1.0, current_price, pos.sl, pos.tp, current_atr, 2.0, "Scale In")
                            scale_pos = self.broker.open_position(scale_sig, new_vol)
                            if scale_pos:
                                pos.scaled_in = True
                                logger.info("[RECOVERY] Scaled in ticket %d at better price", pos.ticket)

                # Skip standard exits if this is a hedge position or is already hedged
                if self.recovery.hedge_tracker.is_hedge(pos.ticket) or self.recovery.hedge_tracker.has_hedge(pos.ticket):
                    continue

                # 2. Standard Exit Check
                actions = self.engine.exits.check_exits(
                    pos, current_price, current_atr, self._current_regime.regime, hours_open
                )

                for action in actions:
                    if action == "CLOSE_SL":
                        result = self.broker.close_position(pos.ticket, "SL_HIT")
                        if result:
                            if df is not None:
                                self.ml.record_outcome(df, pos.direction, self._current_regime.regime, False)
                            self.engine.risk.record_trade(result.net_pnl, pos.strategy)
                            self._closed_trades.append(result)
                        break

                    elif action == "CLOSE_TP":
                        result = self.broker.close_position(pos.ticket, "TP_HIT")
                        if result:
                            if df is not None:
                                self.ml.record_outcome(df, pos.direction, self._current_regime.regime, True)
                            self.engine.risk.record_trade(result.net_pnl, pos.strategy)
                            self._closed_trades.append(result)
                        break

                    elif action == "CLOSE_TIME":
                        result = self.broker.close_position(pos.ticket, "TIME_EXIT")
                        if result:
                            if df is not None:
                                self.ml.record_outcome(df, pos.direction, self._current_regime.regime, False)
                            self.engine.risk.record_trade(result.net_pnl, pos.strategy)
                            self._closed_trades.append(result)
                        break

                    elif action == "CLOSE_REGIME":
                        result = self.broker.close_position(pos.ticket, "REGIME_EXIT")
                        if result:
                            if df is not None:
                                self.ml.record_outcome(df, pos.direction, self._current_regime.regime, result.net_pnl > 0)
                            self.engine.risk.record_trade(result.net_pnl, pos.strategy)
                            self._closed_trades.append(result)
                        break

                    elif action == "MOVE_BE":
                        # Move SL to entry price
                        if pos.direction == "BUY":
                            pos.sl = pos.entry_price + self.config.get_pip_size(pos.symbol)  # +1 pip buffer
                        else:
                            pos.sl = pos.entry_price - self.config.get_pip_size(pos.symbol)
                        logger.info("[BE] %s SL moved to breakeven", pos.symbol)

                    elif action.startswith("TRAIL_SL:"):
                        new_sl = float(action.split(":")[1])
                        pos.sl = new_sl
                        logger.debug("[TRAIL] %s SL trailed to %.5f", pos.symbol, new_sl)

                    elif action == "PARTIAL_CLOSE":
                        pos.partial_closed = True
                        logger.info("[PARTIAL] %s 50%% closed at profit", pos.symbol)

            except Exception as e:
                logger.error("Error in manage positions loop: %s", e)

    # ─── Utility ───────────────────────────────────────────

    def _check_daily_reset(self):
        """Reset daily counters at midnight UTC."""
        now = datetime.now(timezone.utc)
        if now.hour == 0 and now.minute < 1:
            self.engine.risk.reset_daily()

    def _log_status(self, cycle_start: float):
        """Log cycle summary."""
        account = self.broker.get_account_info()
        eq = account.get("equity", 0)
        bal = account.get("balance", 0)
        dd = (self.config.balance - eq) / self.config.balance * 100 if self.config.balance > 0 else 0
        elapsed = time.time() - cycle_start

        logger.info(
            "Cycle #%d | %s | P/L: $%.2f | DD: %.1f%% | Trades: %d | WR: %.0f%% | %.2fs",
            self._cycle, self._current_regime.regime,
            self.engine.risk.total_pnl, dd,
            self.engine.risk._total_trades, self.engine.risk.win_rate * 100,
            elapsed
        )

    def get_dashboard_data(self) -> dict:
        """Get status for dashboard."""
        account = self.broker.get_account_info()
        eq = account.get("equity", 0)
        dd = (self.config.balance - eq) / self.config.balance * 100 if self.config.balance > 0 else 0
        if dd < 0:
            dd = 0.0

        positions = []
        for pos in self.broker.get_open_positions():
            bid, ask = self.broker.get_price(pos.symbol)
            pip = self.config.get_pip_size(pos.symbol)
            current_price = bid if pos.direction == "BUY" else ask
            
            if pos.direction == "BUY":
                pnl = (current_price - pos.entry_price) / pip * pip * pos.volume * 100000
            else:
                pnl = (pos.entry_price - current_price) / pip * pip * pos.volume * 100000
                
            positions.append({
                "symbol": pos.symbol, "dir": pos.direction, "lot": pos.volume,
                "entry": round(pos.entry_price, 5), "sl": round(pos.sl, 5),
                "tp": round(pos.tp, 5), "pnl": round(pnl, 2)
            })

        history = [{
            "time": t.open_time.isoformat() if hasattr(t, 'open_time') and isinstance(t.open_time, datetime) else t.time if hasattr(t, 'time') else "",
            "symbol": t.symbol, "dir": t.direction,
            "pips": t.pnl_pips, "net": t.net_pnl, "reason": t.reason
        } for t in self._closed_trades[-20:]]

        strategy_perf = getattr(self.engine.risk, "strategy_performance", {})

        # Resolve actual broker server name for dashboard display
        actual_broker = self.config.broker
        if not self.broker.is_simulation():
            try:
                import MetaTrader5 as mt5
                mt5_acc = mt5.account_info()
                if mt5_acc:
                    actual_broker = getattr(mt5_acc, "server", getattr(mt5_acc, "company", self.config.broker))
            except Exception:
                pass

        return {
            "state": "PAUSED" if self._paused else "RUNNING" if self._running else "STOPPED",
            "net_pnl": round(self.engine.risk.total_pnl, 2),
            "win_rate": self.engine.risk.win_rate,
            "profit_factor": self.engine.risk.profit_factor,
            "total_trades": self.engine.risk._total_trades,
            "drawdown": round(dd, 1),
            "portfolio_heat": round(self.engine.risk.portfolio_heat(self.broker.get_open_positions(), eq), 2),
            "regime": self._current_regime.regime,
            "commission": account.get("total_commission", 0),
            "mode": "SIM" if self.broker.is_simulation() else "MT5",
            "account_type": self.broker.account_type.type,
            "broker": actual_broker,
            "recovery_mode": self.engine.risk.is_recovery_mode(eq),
            "positions": positions,
            "history": history,
            "equity_history": self.engine.risk._trade_pnls,
            "strategy_performance": strategy_perf
        }

    # ─── Controls ──────────────────────────────────────────

    def pause(self):
        self._paused = True
        logger.info("[PAUSE] Bot paused")

    def resume(self):
        self._paused = False
        logger.info("[RESUME] Bot resumed")

    def stop(self):
        self._running = False
        self._stop_event.set()

    def _signal_handler(self, signum, frame):
        self.stop()

    def _shutdown(self):
        logger.info("[STOP] Shutting down...")
        # Close all positions
        for pos in self.broker.get_open_positions():
            self.broker.close_position(pos.ticket, "SHUTDOWN")
        self.data.disconnect()
        self.broker.disconnect()
        logger.info("[OK] Shutdown complete. P/L: $%.2f | Trades: %d | WR: %.0f%%",
                    self.engine.risk.total_pnl, self.engine.risk._total_trades,
                    self.engine.risk.win_rate * 100)


# ═══════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════

def main():
    import argparse
    parser = argparse.ArgumentParser(description="AZRAX AI PRO v5.0")
    parser.add_argument("--risk", choices=["conservative", "moderate", "aggressive"], default="moderate")
    parser.add_argument("--balance", type=float, default=10000)
    parser.add_argument("--license", type=str, default="")
    parser.add_argument("--prop-firm", action="store_true", help="Enforce prop firm rules")
    parser.add_argument("--broker", choices=["exness", "icmarkets", "pepperstone"], default="exness")
    parser.add_argument("--account-type", choices=["auto", "cent", "dollar"], default="auto")
    parser.add_argument("--mt5-login", type=int, default=0)
    parser.add_argument("--mt5-password", type=str, default="")
    parser.add_argument("--mt5-server", type=str, default="")
    parser.add_argument("--simulate", action="store_true", help="Allow running in Simulation (Paper Trading) mode without MT5")
    args = parser.parse_args()

    setup_logging()

    config = PRESETS.get(args.risk, MODERATE)
    
    # Load from config.json if exists
    config_path = Path("config.json")
    if config_path.exists():
        try:
            with open(config_path, "r") as f:
                user_conf = json.load(f)
                if "risk" in user_conf and user_conf["risk"] in PRESETS:
                    config = PRESETS[user_conf["risk"]]
                if "balance" in user_conf: config.balance = float(user_conf["balance"])
                if "broker" in user_conf: config.broker = user_conf["broker"]
                if "mt5_login" in user_conf: config.mt5_login = int(user_conf["mt5_login"])
                if "mt5_password" in user_conf: config.mt5_password = str(user_conf["mt5_password"])
                if "mt5_server" in user_conf: config.mt5_server = str(user_conf["mt5_server"])
                if "license" in user_conf: args.license = str(user_conf["license"])
        except Exception as e:
            print(f"[WARN] Failed to parse config.json: {e}")

    # Override with CLI args if provided
    if args.balance != 10000: config.balance = args.balance
    config.prop_firm_mode = args.prop_firm
    if args.broker != "exness": config.broker = args.broker
    if args.account_type != "auto": config.account_type = args.account_type
    
    if args.mt5_login != 0: config.mt5_login = args.mt5_login
    if args.mt5_password: config.mt5_password = args.mt5_password
    if args.mt5_server: config.mt5_server = args.mt5_server
    config.simulate_mode = args.simulate

    # License override via CLI
    if args.license:
        os.environ["AZRAX_LICENSE_KEY"] = args.license

    # Create & start bot
    bot = AzraxPro(config=config)

    if not bot.initialize():
        print("[FAIL] Initialization failed!")
        sys.exit(1)

    # Fetch actual account info and broker details after initialization
    acc_info = bot.broker.get_account_info()
    actual_balance = acc_info.get("balance", config.balance)
    
    # Identify actual broker/server name for console
    actual_broker = config.broker.upper()
    if not bot.broker.is_simulation():
        try:
            import MetaTrader5 as mt5
            mt5_acc = mt5.account_info()
            if mt5_acc:
                actual_broker = getattr(mt5_acc, "server", getattr(mt5_acc, "company", config.broker)).upper()
        except Exception:
            pass
            
    # Format account type
    acc_type_str = bot.broker.account_type.type.upper()
    if bot.broker.is_simulation():
        acc_type_str += " (SIM)"

    print(f"\n  AZRAX AI PRO v5.0 — {args.risk.upper()} Preset Active")
    print(f"  Balance: ${actual_balance:,.2f} | Broker: {actual_broker} | Type: {acc_type_str}")
    print(f"  Dashboard: http://localhost:{config.dashboard_port}")
    print(f"  Press Ctrl+C to stop trading\n")

    bot.run()


if __name__ == "__main__":
    main()
