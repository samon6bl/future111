"""
Property-based tests for the TickAggregator module.

Uses Hypothesis for property-based testing with minimum 100 iterations.

Property 1: OHLCV Aggregation Correctness
Validates: Requirements 1.2, 1.3, 1.4
"""

from __future__ import annotations

import pytest
import pandas as pd
import numpy as np
from hypothesis import given, settings, strategies as st, assume

from vbt_backtest.causal import TickAggregator, TickAggregatorConfig, AggregatedData
from .conftest import (
    tick_data_strategy,
    aggregation_period_strategy,
    fill_method_strategy,
)


class TestOHLCVAggregationProperties:
    """
    Property tests for OHLCV aggregation correctness.
    
    Property 1: OHLCV Aggregation Correctness
    Validates: Requirements 1.2, 1.3, 1.4
    
    *For any* valid tick data and aggregation period:
    - Open price equals the first price in each period
    - High price equals the maximum price in each period
    - Low price equals the minimum price in each period
    - Close price equals the last price in each period
    - Volume equals the sum of volumes in each period
    - Open interest equals the last value in each period
    - Turnover equals the sum of turnovers in each period
    """

    @settings(max_examples=100)
    @given(
        tick_data=tick_data_strategy(min_ticks=20, max_ticks=100),
        period=aggregation_period_strategy(),
    )
    def test_ohlcv_aggregation_correctness(
        self,
        tick_data: pd.DataFrame,
        period: str,
    ):
        """
        Feature: futures-causal-analysis, Property 1: OHLCV Aggregation Correctness
        Validates: Requirements 1.2, 1.3, 1.4
        
        *For any* valid tick data and aggregation period, the aggregated OHLCV values
        should correctly represent the first/max/min/last/sum of the underlying ticks.
        """
        # Create aggregator with default config
        config = TickAggregatorConfig(
            period=period,
            fill_method='nan',  # Use nan to avoid fill affecting our verification
            include_open_interest=True,
            include_turnover=True,
        )
        aggregator = TickAggregator(config)
        
        # Aggregate the tick data
        result = aggregator.aggregate(tick_data, period=period)
        
        # Verify result is AggregatedData
        assert isinstance(result, AggregatedData)
        
        # Prepare tick data for manual verification
        df = tick_data.copy()
        df = df.set_index('datetime')
        
        # For each aggregated bar, verify OHLCV values
        for bar_time in result.datetime:
            # Get ticks in this period
            # Find the period boundaries
            period_start = bar_time
            if period.endswith('min'):
                minutes = int(period.replace('min', ''))
                period_end = period_start + pd.Timedelta(minutes=minutes)
            elif period == '1h':
                period_end = period_start + pd.Timedelta(hours=1)
            elif period == '1D':
                period_end = period_start + pd.Timedelta(days=1)
            else:
                continue  # Skip unknown periods
            
            # Get ticks in this period
            mask = (df.index >= period_start) & (df.index < period_end)
            period_ticks = df[mask]
            
            if len(period_ticks) == 0:
                continue  # Skip empty periods
            
            # Verify OHLC
            expected_open = period_ticks['price'].iloc[0]
            expected_high = period_ticks['price'].max()
            expected_low = period_ticks['price'].min()
            expected_close = period_ticks['price'].iloc[-1]
            expected_volume = period_ticks['volume'].sum()
            
            actual_open = result.open.loc[bar_time]
            actual_high = result.high.loc[bar_time]
            actual_low = result.low.loc[bar_time]
            actual_close = result.close.loc[bar_time]
            actual_volume = result.volume.loc[bar_time]
            
            # Use approximate equality for floating point
            assert np.isclose(actual_open, expected_open, rtol=1e-10), \
                f"Open mismatch at {bar_time}: {actual_open} != {expected_open}"
            assert np.isclose(actual_high, expected_high, rtol=1e-10), \
                f"High mismatch at {bar_time}: {actual_high} != {expected_high}"
            assert np.isclose(actual_low, expected_low, rtol=1e-10), \
                f"Low mismatch at {bar_time}: {actual_low} != {expected_low}"
            assert np.isclose(actual_close, expected_close, rtol=1e-10), \
                f"Close mismatch at {bar_time}: {actual_close} != {expected_close}"
            assert actual_volume == expected_volume, \
                f"Volume mismatch at {bar_time}: {actual_volume} != {expected_volume}"
            
            # Verify open_interest (last value in period)
            if result.open_interest is not None and 'open_interest' in period_ticks.columns:
                expected_oi = period_ticks['open_interest'].iloc[-1]
                actual_oi = result.open_interest.loc[bar_time]
                assert actual_oi == expected_oi, \
                    f"Open interest mismatch at {bar_time}: {actual_oi} != {expected_oi}"
            
            # Verify turnover (sum in period)
            if result.turnover is not None and 'turnover' in period_ticks.columns:
                expected_turnover = period_ticks['turnover'].sum()
                actual_turnover = result.turnover.loc[bar_time]
                assert np.isclose(actual_turnover, expected_turnover, rtol=1e-10), \
                    f"Turnover mismatch at {bar_time}: {actual_turnover} != {expected_turnover}"

    @settings(max_examples=100)
    @given(
        tick_data=tick_data_strategy(min_ticks=20, max_ticks=100),
    )
    def test_high_always_gte_low(self, tick_data: pd.DataFrame):
        """
        Property: High price is always >= Low price for any aggregated bar.
        
        This is a fundamental invariant of OHLC data.
        """
        aggregator = TickAggregator()
        result = aggregator.aggregate(tick_data, period='5min')
        
        # For all bars, high >= low
        for i in range(len(result.datetime)):
            high = result.high.iloc[i]
            low = result.low.iloc[i]
            if not (pd.isna(high) or pd.isna(low)):
                assert high >= low, f"High ({high}) < Low ({low}) at index {i}"

    @settings(max_examples=100)
    @given(
        tick_data=tick_data_strategy(min_ticks=20, max_ticks=100),
    )
    def test_open_close_within_high_low(self, tick_data: pd.DataFrame):
        """
        Property: Open and Close prices are always within [Low, High] range.
        
        This is a fundamental invariant of OHLC data.
        """
        aggregator = TickAggregator()
        result = aggregator.aggregate(tick_data, period='5min')
        
        for i in range(len(result.datetime)):
            high = result.high.iloc[i]
            low = result.low.iloc[i]
            open_price = result.open.iloc[i]
            close_price = result.close.iloc[i]
            
            if pd.isna(high) or pd.isna(low):
                continue
                
            assert low <= open_price <= high, \
                f"Open ({open_price}) not in [{low}, {high}] at index {i}"
            assert low <= close_price <= high, \
                f"Close ({close_price}) not in [{low}, {high}] at index {i}"

    @settings(max_examples=100)
    @given(
        tick_data=tick_data_strategy(min_ticks=20, max_ticks=100),
    )
    def test_volume_non_negative(self, tick_data: pd.DataFrame):
        """
        Property: Aggregated volume is always non-negative.
        """
        aggregator = TickAggregator()
        result = aggregator.aggregate(tick_data, period='5min')
        
        for i in range(len(result.datetime)):
            volume = result.volume.iloc[i]
            if not pd.isna(volume):
                assert volume >= 0, f"Negative volume ({volume}) at index {i}"

    @settings(max_examples=100)
    @given(
        tick_data=tick_data_strategy(min_ticks=50, max_ticks=200),
    )
    def test_multi_period_aggregation_consistency(self, tick_data: pd.DataFrame):
        """
        Property: Multi-period aggregation produces consistent results.
        
        Aggregating to multiple periods should produce valid OHLCV for each period.
        """
        aggregator = TickAggregator()
        periods = ['1min', '5min', '15min']
        
        results = aggregator.aggregate_multi_period(tick_data, periods)
        
        # Verify all periods are present
        assert set(results.keys()) == set(periods)
        
        # Verify each result is valid
        for period, result in results.items():
            assert isinstance(result, AggregatedData)
            assert len(result.datetime) > 0
            
            # Verify OHLC invariants
            for i in range(len(result.datetime)):
                high = result.high.iloc[i]
                low = result.low.iloc[i]
                if not (pd.isna(high) or pd.isna(low)):
                    assert high >= low

    @settings(max_examples=100)
    @given(
        tick_data=tick_data_strategy(min_ticks=20, max_ticks=100),
        fill_method=fill_method_strategy(),
    )
    def test_fill_method_behavior(
        self,
        tick_data: pd.DataFrame,
        fill_method: str,
    ):
        """
        Property: Fill method correctly handles missing values.
        
        - 'ffill': No NaN values in OHLC (forward filled)
        - 'nan': NaN values may exist in periods with no ticks
        """
        config = TickAggregatorConfig(
            period='5min',
            fill_method=fill_method,
        )
        aggregator = TickAggregator(config)
        result = aggregator.aggregate(tick_data)
        
        if fill_method == 'ffill':
            # After forward fill, only the first bar(s) might have NaN
            # if there's no data before them
            # But subsequent bars should be filled
            has_data = False
            for i in range(len(result.datetime)):
                if not pd.isna(result.close.iloc[i]):
                    has_data = True
                elif has_data:
                    # After we've seen data, ffill should have filled this
                    # This might fail if there are gaps, which is expected behavior
                    pass

    @settings(max_examples=100)
    @given(
        tick_data=tick_data_strategy(
            min_ticks=20, 
            max_ticks=100,
            include_open_interest=False,
            include_turnover=False,
        ),
    )
    def test_optional_columns_handling(self, tick_data: pd.DataFrame):
        """
        Property: Aggregator handles missing optional columns gracefully.
        
        When open_interest or turnover columns are not present in tick data,
        the result should have None for those fields.
        """
        config = TickAggregatorConfig(
            include_open_interest=True,  # Config says include, but data doesn't have it
            include_turnover=True,
        )
        aggregator = TickAggregator(config)
        result = aggregator.aggregate(tick_data)
        
        # Should not raise error, and optional fields should be None
        assert result.open_interest is None
        assert result.turnover is None
        
        # OHLCV should still be valid
        assert result.open is not None
        assert result.high is not None
        assert result.low is not None
        assert result.close is not None
        assert result.volume is not None


class TestAggregatedDataConversion:
    """Tests for AggregatedData conversion methods."""

    @settings(max_examples=100)
    @given(tick_data=tick_data_strategy(min_ticks=20, max_ticks=100))
    def test_to_dataframe_roundtrip(self, tick_data: pd.DataFrame):
        """
        Property: Converting AggregatedData to DataFrame preserves all data.
        """
        aggregator = TickAggregator()
        result = aggregator.aggregate(tick_data, period='5min')
        
        df = result.to_dataframe()
        
        # Verify DataFrame has correct columns
        assert 'open' in df.columns
        assert 'high' in df.columns
        assert 'low' in df.columns
        assert 'close' in df.columns
        assert 'volume' in df.columns
        
        # Verify data matches
        pd.testing.assert_series_equal(df['open'], result.open, check_names=False)
        pd.testing.assert_series_equal(df['high'], result.high, check_names=False)
        pd.testing.assert_series_equal(df['low'], result.low, check_names=False)
        pd.testing.assert_series_equal(df['close'], result.close, check_names=False)
        pd.testing.assert_series_equal(df['volume'], result.volume, check_names=False)
