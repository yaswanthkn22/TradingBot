from app.domain.strategies.base import Strategy
from app.domain.strategies.positional_strangle import PositionalStrangleStrategy


class StrategyFactory:
    _strategies: dict[str, type[Strategy]] = {
        PositionalStrangleStrategy.CODE: PositionalStrangleStrategy,
    }

    @classmethod
    def register(cls, code: str, strategy_class: type[Strategy]) -> None:
        cls._strategies[code] = strategy_class

    @classmethod
    def get(cls, strategy_code: str) -> Strategy:
        strat_cls = cls._strategies.get(strategy_code)
        if not strat_cls:
            raise ValueError(f"Unknown strategy code: {strategy_code}")
        return strat_cls()

    @classmethod
    def list_available_codes(cls) -> list[str]:
        return list(cls._strategies.keys())

