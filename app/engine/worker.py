import logging
import sys

from app.database import init_db
from app.engine.runner import StrategyRunner
from app.gateways.market_data_gateway_factory import BrokerNotAuthorizedError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

logger = logging.getLogger("worker")


def main():
    logger.info("Initializing database...")
    init_db()

    logger.info("Starting TradingBot Worker Engine...")
    try:
        runner = StrategyRunner()
        runner.run_loop()
    except BrokerNotAuthorizedError as exc:
        logger.error(
            "\n"
            + "=" * 80
            + f"\n[!] BROKER AUTHORIZATION REQUIRED:\n{exc}\n"
            + "=" * 80
            + "\n"
        )
        sys.exit(1)
    except Exception as exc:
        logger.exception("Fatal error in Worker Engine: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()

