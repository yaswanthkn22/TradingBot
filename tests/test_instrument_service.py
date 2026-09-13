from datetime import date
import os
from pathlib import Path

from app.domain.enums import OptionType
from app.services.instrument_service import InstrumentService


def test_instrument_service_synthetic_fallback(tmp_path):
    svc = InstrumentService(cache_dir=tmp_path)

    # Tuesday following reference date Wednesday 2026-09-09:
    # 2026-09-09 is Wednesday (weekday 2).
    # Next Tuesday is 2026-09-15.
    # Following Tuesday is 2026-09-22.
    ref_date = date(2026, 9, 9)
    following_tuesday = svc.get_following_tuesday_expiry(reference_date=ref_date)
    assert following_tuesday == date(2026, 9, 22)
    assert following_tuesday.weekday() == 1  # 1 = Tuesday

    # Test ±40 strikes window around ATM 25000:
    chain = svc.get_option_chain_instruments(
        expiry=following_tuesday,
        spot=25000.0,
        window_size=40,
    )
    # 40 strikes down, 40 strikes up, plus ATM = 81 strikes.
    # Each strike has 1 CE and 1 PE -> 162 total option instruments
    assert len(chain) == 162

    # Verify CE and PE structure
    ce_strikes = [item["strike"] for item in chain if item["option_type"] == OptionType.CE]
    pe_strikes = [item["strike"] for item in chain if item["option_type"] == OptionType.PE]
    assert len(ce_strikes) == 81
    assert len(pe_strikes) == 81
    assert min(ce_strikes) == 23000.0  # 25000 - 40*50
    assert max(ce_strikes) == 27000.0  # 25000 + 40*50

    # Verify valid instrument tokens and tradingsymbols
    atm_ce = next((item for item in chain if item["strike"] == 25000.0 and item["option_type"] == OptionType.CE), None)
    assert atm_ce is not None
    assert "NIFTY" in atm_ce["tradingsymbol"]
    assert atm_ce["instrument_token"].isdigit()


def test_get_live_market_context_with_mock_kite(tmp_path, monkeypatch):
    from unittest.mock import MagicMock
    from app.domain.enums import TokenStatus
    from app.models.broker_connection import BrokerConnection
    from app.security import encrypt_credential

    svc = InstrumentService(cache_dir=tmp_path)

    # 1. Invalid / empty connection returns None
    assert svc.get_live_market_context(None) is None

    # 2. Mock KiteConnect
    mock_kite = MagicMock()
    mock_kite.quote.side_effect = lambda symbols: {
        "NSE:NIFTY 50": {"last_price": 25120.0},
        **{
            s: {"last_price": 75.0, "average_price": 70.0, "oi": 50000.0}
            for s in symbols if s != "NSE:NIFTY 50"
        },
    }

    monkeypatch.setattr("kiteconnect.KiteConnect", lambda api_key: mock_kite)

    conn = MagicMock(spec=BrokerConnection)
    conn.token_status = TokenStatus.VALID
    conn.encrypted_api_key_ref = encrypt_credential("test_api_key")
    conn.encrypted_access_token_ref = encrypt_credential("test_access_token")

    ctx = svc.get_live_market_context(conn, window_size=5)
    assert ctx is not None
    assert ctx["spot"] == 25120.0
    assert ctx["straddle_lower"] < 25120.0
    assert ctx["straddle_upper"] > 25120.0
    assert len(ctx["ce_candidates"]) > 0
    assert len(ctx["pe_candidates"]) > 0
    assert ctx["ce_candidates"][0].ltp == 75.0


