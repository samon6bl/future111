"""
Tests for RankICCalculator.
"""

import pytest
import numpy as np
import pandas as pd
from scipy import stats

from vbt_backtest.rank_ic import RankICCalculator, RankICResult


class TestRankICCalculator:
    """Unit tests for RankICCalculator."""
    
    def test_calculate_with_perfect_positive_correlation(self):
        """Test RankIC calculation with perfectly correlated data."""
        np.random.seed(42)
        n = 50
        factor = np.arange(n, dtype=float)
        returns = pd.Series(np.arange(n, dtype=float))
        
        calculator = RankICCalculator(forward_periods=0, rolling_window=10)
        result = calculator.calculate(factor, returns)
        
        assert isinstance(result, RankICResult)
        assert result.rank_ic_mean > 0.9  # Should be close to 1
        assert result.positive_ratio > 0.9  # Most should be positive
    
    def test_calculate_with_perfect_negative_correlation(self):
        """Test RankIC calculation with perfectly negatively correlated data."""
        np.random.seed(42)
        n = 50
        factor = np.arange(n, dtype=float)
        returns = pd.Series(np.arange(n, 0, -1, dtype=float))
        
        calculator = RankICCalculator(forward_periods=0, rolling_window=10)
        result = calculator.calculate(factor, returns)
        
        assert result.rank_ic_mean < -0.9  # Should be close to -1
        assert result.positive_ratio < 0.1  # Most should be negative
    
    def test_calculate_with_nan_values(self):
        """Test RankIC calculation handles NaN values correctly."""
        n = 50
        factor = np.arange(n, dtype=float)
        factor[10:15] = np.nan  # Add some NaN values
        returns = pd.Series(np.arange(n, dtype=float))
        returns.iloc[20:25] = np.nan
        
        calculator = RankICCalculator(forward_periods=0, rolling_window=10)
        result = calculator.calculate(factor, returns)
        
        # Should still produce valid results
        assert isinstance(result, RankICResult)
        assert not np.isnan(result.rank_ic_mean)
    
    def test_calculate_with_insufficient_data(self):
        """Test RankIC calculation with insufficient data points."""
        factor = np.array([1.0])
        returns = pd.Series([1.0])
        
        calculator = RankICCalculator(forward_periods=0)
        result = calculator.calculate(factor, returns)
        
        # Should return zero values
        assert result.rank_ic_mean == 0.0
        assert result.rank_ic_std == 0.0
        assert result.rank_ic_ir == 0.0
        assert result.positive_ratio == 0.0
        assert len(result.rank_ic_series) == 0
    
    def test_calculate_with_all_nan(self):
        """Test RankIC calculation with all NaN values."""
        factor = np.array([np.nan, np.nan, np.nan])
        returns = pd.Series([1.0, 2.0, 3.0])
        
        calculator = RankICCalculator(forward_periods=0)
        result = calculator.calculate(factor, returns)
        
        assert result.rank_ic_mean == 0.0
        assert result.rank_ic_std == 0.0
    
    def test_calculate_ir_formula(self):
        """Test that IR is correctly calculated as mean/std."""
        np.random.seed(42)
        n = 100
        factor = np.random.randn(n)
        returns = pd.Series(factor + np.random.randn(n) * 0.5)
        
        calculator = RankICCalculator(forward_periods=0, rolling_window=20)
        result = calculator.calculate(factor, returns)
        
        if result.rank_ic_std > 0:
            expected_ir = result.rank_ic_mean / result.rank_ic_std
            assert abs(result.rank_ic_ir - expected_ir) < 1e-10
        else:
            assert result.rank_ic_ir == 0.0
    
    def test_rolling_rank_ic_window_size(self):
        """Test that rolling window size is respected."""
        np.random.seed(42)
        n = 50
        factor = np.random.randn(n)
        returns = pd.Series(np.random.randn(n))
        
        calculator = RankICCalculator(forward_periods=0, rolling_window=10)
        result = calculator.calculate(factor, returns)
        
        # Rolling series should have n - window elements
        expected_length = n - 10
        assert len(result.rank_ic_series) == expected_length
    
    def test_forward_periods(self):
        """Test that forward_periods shifts returns correctly."""
        n = 30
        factor = np.arange(n, dtype=float)
        returns = pd.Series(np.arange(n, dtype=float))
        
        # With forward_periods=0, factor and returns are aligned
        calc0 = RankICCalculator(forward_periods=0, rolling_window=10)
        result0 = calc0.calculate(factor, returns)
        
        # With forward_periods=1, returns are shifted
        calc1 = RankICCalculator(forward_periods=1, rolling_window=10)
        result1 = calc1.calculate(factor, returns)
        
        # Both should produce valid results
        assert isinstance(result0, RankICResult)
        assert isinstance(result1, RankICResult)
    
    def test_calculate_single_ic(self):
        """Test single IC calculation without forward shift."""
        np.random.seed(42)
        n = 50
        factor = np.arange(n, dtype=float)
        returns = np.arange(n, dtype=float)
        
        calculator = RankICCalculator()
        ic = calculator.calculate_single_ic(factor, returns)
        
        # Perfect positive correlation (allow floating point tolerance)
        assert abs(ic - 1.0) < 1e-10
    
    def test_calculate_single_ic_with_nan(self):
        """Test single IC calculation handles NaN."""
        factor = np.array([1.0, 2.0, np.nan, 4.0, 5.0])
        returns = np.array([1.0, 2.0, 3.0, np.nan, 5.0])
        
        calculator = RankICCalculator()
        ic = calculator.calculate_single_ic(factor, returns)
        
        # Should compute IC on valid pairs only
        assert not np.isnan(ic)
    
    def test_calculate_single_ic_insufficient_data(self):
        """Test single IC with insufficient data returns 0."""
        factor = np.array([1.0])
        returns = np.array([1.0])
        
        calculator = RankICCalculator()
        ic = calculator.calculate_single_ic(factor, returns)
        
        assert ic == 0.0
    
    def test_positive_ratio_calculation(self):
        """Test positive ratio is correctly calculated."""
        np.random.seed(42)
        n = 100
        # Create data where IC should be mostly positive
        factor = np.arange(n, dtype=float)
        returns = pd.Series(factor + np.random.randn(n) * 0.1)
        
        calculator = RankICCalculator(forward_periods=0, rolling_window=20)
        result = calculator.calculate(factor, returns)
        
        # Manually verify positive ratio
        if len(result.rank_ic_series) > 0:
            expected_ratio = (result.rank_ic_series > 0).mean()
            assert abs(result.positive_ratio - expected_ratio) < 1e-10
    
    def test_timestamps_parameter(self):
        """Test that custom timestamps are used correctly."""
        np.random.seed(42)
        n = 50
        factor = np.random.randn(n)
        
        custom_dates = pd.date_range("2020-01-01", periods=n, freq="D")
        returns = pd.Series(np.random.randn(n), index=custom_dates)
        
        calculator = RankICCalculator(forward_periods=0, rolling_window=10)
        result = calculator.calculate(factor, returns, timestamps=custom_dates)
        
        # Result series should use the custom timestamps
        if len(result.rank_ic_series) > 0:
            assert result.rank_ic_series.index[0] in custom_dates
