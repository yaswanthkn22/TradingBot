import logging
import sys

from app.database import init_db
from app.engine.runner import StrategyRunner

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
    runner = StrategyRunner()
    runner.run_loop()


if __name__ == "__main__":
    main()

