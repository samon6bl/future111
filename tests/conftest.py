"""
Pytest fixtures for vbt_backtest tests.
"""

import pytest
import pandas as pd
import numpy as np


@pytest.fixture
def sample_price_data():
    """Generate sample price data for testing."""
    np.random.seed(42)
    dates = pd.date_range(start="2020-01-01", periods=100, freq="D")
    close = 100 + np.cumsum(np.random.randn(100) * 2)
    return pd.DataFrame({
        "open": close * (1 + np.random.randn(100) * 0.01),
        "high": close * (1 + np.abs(np.random.randn(100)) * 0.02),
        "low": close * (1 - np.abs(np.random.randn(100)) * 0.02),
        "close": close,
        "volume": np.random.randint(1000, 10000, 100),
    }, index=dates)


@pytest.fixture
def sample_close_series(sample_price_data):
    """Extract close series from sample price data."""
    return sample_price_data["close"]
