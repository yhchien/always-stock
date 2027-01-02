import pandas as pd

from tools.download_market_calendar_data import attach_source_metadata, select_finmind_front_contract
from tools.download_market_calendar_overnight import _month_ranges


def test_month_ranges_split_at_month_boundaries():
    result = list(_month_ranges(pd.Timestamp("2026-08-03").date(), pd.Timestamp("2026-10-02").date()))
    assert result == [
        (pd.Timestamp("2026-08-03").date(), pd.Timestamp("2026-08-31").date()),
        (pd.Timestamp("2026-09-01").date(), pd.Timestamp("2026-09-30").date()),
        (pd.Timestamp("2026-10-01").date(), pd.Timestamp("2026-10-02").date()),
    ]


def test_finmind_front_contract_ignores_weekly_and_spread_rows():
    frame = pd.DataFrame(
        [
            {"date": "2026-12-31", "contract_date": "202701W1", "trading_session": "after_market", "close": 1},
            {"date": "2026-12-31", "contract_date": "202701/202702", "trading_session": "after_market", "close": 2},
            {"date": "2026-12-31", "contract_date": "202701", "trading_session": "after_market", "close": 3},
        ]
    )
    result = select_finmind_front_contract(frame)
    assert result.to_dict("records") == [
        {"date": "2026-12-31", "contract_date": "202701", "trading_session": "after_market", "close": 3}
    ]


def test_source_metadata_uses_row_level_fallback_source():
    frame = pd.DataFrame(
        [{"trade_date": "2026-12-31", "value": 1.0, "value_source": "https://fallback.example/data"}]
    )
    result = attach_source_metadata(
        frame,
        {"value": {"columns": ["value"], "source": "https://primary.example/data", "source_column": "value_source"}},
    )
    assert result.iloc[0]["source_metadata"]["value"]["source"] == "https://fallback.example/data"
