"""Fall Seat Forecast: reference implementation in plain Python (no dependencies).

    from seat_forecast import forecast
    result = forecast(terms, sections, settings, fill=0.85, growth=0.0)

See README.md and docs/METHOD.md.
"""

from .api import forecast, load_csv, load_settings, write_forecast_csv  # noqa: F401

__all__ = ["forecast", "load_csv", "load_settings", "write_forecast_csv"]
