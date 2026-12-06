from decimal import Decimal

from backend.app.extensions.plan_actual_report import forecast_profile


def test_forecast_uses_mean_share_and_joins_actual_to_end():
    current = [Decimal(0), Decimal(255000)]
    history = {
        2023: [Decimal(0), Decimal(50), Decimal(70), Decimal(100)],
        2024: [Decimal(0), Decimal(60), Decimal(90), Decimal(100)],
    }
    forecast, series, details = forecast_profile(current, history, 5)
    assert round(forecast) == 463636
    assert details["average_share"] == "0.55"
    assert details["cohort_years"] == [2023, 2024]
    assert len(series) == 4
    assert series[0] == 255000
    assert series[-1] == forecast


def test_forecast_is_absent_for_small_share_or_one_comparable_season():
    current = [Decimal(5)]
    history = {2023: [Decimal(5), Decimal(100)]}
    assert forecast_profile(current, history, 2)[0] is None
    history[2024] = [Decimal(7), Decimal(100)]
    assert forecast_profile(current, history, 2)[0] is None
    history[2024] = [Decimal(0), Decimal(0)]
    assert forecast_profile(current, history, 2)[0] is None
