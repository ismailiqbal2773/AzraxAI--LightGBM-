import argparse
import sys
import logging
from pathlib import Path

# Add core to path
sys.path.append(str(Path(__file__).parent))

from core.config import Config
from core.validator import BotValidator

# Setup basic logging to console
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("AzraxPro.validate_cli")


def main():
    parser = argparse.ArgumentParser(description="AZRAX AI PRO v5.0 — Validation Runner")
    parser.add_argument("--quick", action="store_true", help="Quick validation (last 1 year, majors only)")
    parser.add_argument("--monte-carlo-only", action="store_true", help="Run only the Monte Carlo simulations")
    parser.add_argument("--iterations", type=int, default=10000, help="Number of Monte Carlo iterations")
    parser.add_argument("--mt5-login", type=int, default=0)
    parser.add_argument("--mt5-password", type=str, default="")
    parser.add_argument("--mt5-server", type=str, default="")
    parser.add_argument("--mt5-path", type=str, default="")
    parser.add_argument("--broker", choices=["exness", "icmarkets", "pepperstone"], default="exness")
    parser.add_argument("--account-type", choices=["auto", "cent", "dollar"], default="auto")
    
    args = parser.parse_args()
    
    config = Config()
    config.mt5_login = args.mt5_login
    config.mt5_password = args.mt5_password
    config.mt5_server = args.mt5_server
    config.mt5_path = args.mt5_path
    config.broker = args.broker
    config.account_type = args.account_type
    
    # Adjust config for validation if needed
    if args.quick:
        # Override default pairs to majors only for speed
        config.default_pairs = ["EURUSD", "GBPUSD", "USDJPY"]
        logger.info("Quick validation requested. Using majors only: %s", config.default_pairs)
        
    validator = BotValidator(config)
    
    if args.monte_carlo_only:
        logger.info("Running Monte Carlo simulation only (10,000 iterations)...")
        # Fetch data for base trades
        data = validator._fetch_5yr_data(config.default_pairs)
        bt = validator.backtester.run(data)
        mc = validator.monte_carlo.simulate(bt.trades, iterations=args.iterations)
        
        print("\n" + "=" * 60)
        print(f"  MONTE CARLO RESULTS ({args.iterations} Iterations)")
        print("=" * 60)
        print(f"  Median Expected Return:  {mc.median_return}%")
        print(f"  95% Confidence Interval: [{mc.ci_95_return[0]}%, {mc.ci_95_return[1]}%]")
        print(f"  Median Max Drawdown:     {mc.median_max_dd}%")
        print(f"  95% Value-at-Risk DD:    {mc.ci_95_max_dd}%")
        print(f"  Probability of Ruin:     {mc.probability_of_ruin}%")
        print(f"  Probability of Profit:   {mc.probability_of_profit}%")
        print("=" * 60 + "\n")
        
        validator.data_manager.disconnect()
        return

    logger.info("Running FULL validation suite...")
    report = validator.run_full_validation()
    print("\n" + report)


if __name__ == "__main__":
    main()
