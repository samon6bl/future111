"""
Tests for VectorizedSignalGenerator and vectorized backtest engine.

Property-based tests for signal matrix shape correctness and
vectorized vs sequential backtest consistency.
"""

import pytest
import pandas as pd
import numpy as np
from hypothesis import given, settings, strategies as st

from vbt_backtest import (
    VectorizedSignalGenerator,
    SignalOutput,
    SignalMatrixOutput,
    ma_crossover_signal,
    BacktestEngine,
    BacktestConfig,
    VectorBTBacktester,
    ParameterGrid,
    FrameworkConfig,
    VectorizedConfig,
)


# Strategies for generating test data
@st.composite
def price_series_strategy(draw):
    """Generate random price series with valid length and positive prices."""
    n_timestamps = draw(st.integers(min_value=50, max_value=500))
    np.random.seed(draw(st.integers(min_value=0, max_value=10000)))
    dates = pd.date_range(start="2020-01-01", periods=n_timestamps, freq="D")
    # Use geometric random walk to ensure positive prices
    # Start at 100, multiply by random factors between 0.95 and 1.05
    returns = np.random.uniform(0.97, 1.03, n_timestamps)
    close = 100 * np.cumprod(returns)
    return pd.Series(close, index=dates, name="close")


@st.composite
def param_list_strategy(draw):
    """Generate random parameter list for MA crossover strategy."""
    n_params = draw(st.integers(min_value=1, max_value=20))
    param_list = []
    for _ in range(n_params):
        fast = draw(st.integers(min_value=2, max_value=20))
        slow = draw(st.integers(min_value=fast + 1, max_value=50))
        param_list.append({"fast_period": fast, "slow_period": slow})
    return param_list


class TestVectorizedSignalGeneratorProperties:
    """Property-based tests for VectorizedSignalGenerator.
    
    Feature: vectorized-backtest, Property 1: Signal Matrix Shape Correctness
    Validates: Requirements 1.1, 1.3
    """
    
    @settings(max_examples=100)
    @given(
        close=price_series_strategy(),
        param_list=param_list_strategy(),
    )
    def test_signal_matrix_shape_correctness(self, close, param_list):
        """
        Property 1: Signal Matrix Shape Correctness
        
        For any valid price series of length N and parameter list of length M,
        the generated signal matrix SHALL have shape (N, M), and if factor values
        are returned, the factor matrix SHALL also have shape (N, M).
        
        Feature: vectorized-backtest, Property 1: Signal Matrix Shape Correctness
        Validates: Requirements 1.1, 1.3
        """
        n_timestamps = len(close)
        n_params = len(param_list)
        
        generator = VectorizedSignalGenerator(signal_func=ma_crossover_signal)
        result = generator.generate_matrix(close, param_list)
        
        # Verify entries matrix shape
        assert result.entries.shape == (n_timestamps, n_params), \
            f"entries shape {result.entries.shape} != expected ({n_timestamps}, {n_params})"
        
        # Verify exits matrix shape
        assert result.exits.shape == (n_timestamps, n_params), \
            f"exits shape {result.exits.shape} != expected ({n_timestamps}, {n_params})"
        
        # Verify factor_values matrix shape (if present)
        if result.factor_values is not None:
            assert result.factor_values.shape == (n_timestamps, n_params), \
                f"factor_values shape {result.factor_values.shape} != expected ({n_timestamps}, {n_params})"
        
        # Verify n_timestamps and n_params properties
        assert result.n_timestamps == n_timestamps
        assert result.n_params == n_params
        
        # Verify param_list is preserved
        assert result.param_list == param_list


class TestVectorizedSignalGeneratorUnit:
    """Unit tests for VectorizedSignalGenerator."""
    
    def test_generate_matrix_basic(self, sample_close_series):
        """Test basic signal matrix generation."""
        param_list = [
            {"fast_period": 5, "slow_period": 10},
            {"fast_period": 10, "slow_period": 20},
        ]
        
        generator = VectorizedSignalGenerator(signal_func=ma_crossover_signal)
        result = generator.generate_matrix(sample_close_series, param_list)
        
        assert isinstance(result, SignalMatrixOutput)
        assert result.entries.dtype == bool
        assert result.exits.dtype == bool
        assert result.n_timestamps == len(sample_close_series)
        assert result.n_params == len(param_list)
    
    def test_generate_matrix_error_handling(self, sample_close_series):
        """Test error handling for invalid parameters."""
        def failing_signal_func(close, **params):
            if params.get("fail", False):
                raise ValueError("Intentional failure")
            n = len(close)
            return SignalOutput(
                entries=np.zeros(n, dtype=bool),
                exits=np.zeros(n, dtype=bool),
            )
        
        param_list = [
            {"fail": False},
            {"fail": True},  # This will fail
            {"fail": False},
        ]
        
        generator = VectorizedSignalGenerator(signal_func=failing_signal_func)
        result = generator.generate_matrix(sample_close_series, param_list)
        
        # Should have one error
        assert result.has_errors
        assert len(result.errors) == 1
        assert result.errors[0][0] == 1  # Index of failed param
        assert result.errors[0][1] == {"fail": True}  # Failed params
        
        # Matrix should still have correct shape
        assert result.n_params == 3
        
        # Failed column should be all False
        assert not np.any(result.entries[:, 1])
        assert not np.any(result.exits[:, 1])
    
    def test_generate_matrix_with_factor_values(self, sample_close_series):
        """Test signal matrix generation with factor values."""
        param_list = [
            {"fast_period": 5, "slow_period": 10},
            {"fast_period": 10, "slow_period": 20},
        ]
        
        generator = VectorizedSignalGenerator(signal_func=ma_crossover_signal)
        result = generator.generate_matrix(sample_close_series, param_list)
        
        assert result.factor_values is not None
        assert result.factor_values.shape == (len(sample_close_series), len(param_list))
    
    def test_generate_matrix_column_param_correspondence(self, sample_close_series):
        """Test that each column corresponds to correct parameter combination."""
        param_list = [
            {"fast_period": 3, "slow_period": 5},
            {"fast_period": 5, "slow_period": 10},
            {"fast_period": 10, "slow_period": 20},
        ]
        
        generator = VectorizedSignalGenerator(signal_func=ma_crossover_signal)
        result = generator.generate_matrix(sample_close_series, param_list)
        
        # Verify each column matches individual generation
        single_generator = VectorizedSignalGenerator(signal_func=ma_crossover_signal)
        for i, params in enumerate(param_list):
            single_result = single_generator.generate_matrix(sample_close_series, [params])
            np.testing.assert_array_equal(
                result.entries[:, i],
                single_result.entries[:, 0],
                err_msg=f"Column {i} entries mismatch"
            )
            np.testing.assert_array_equal(
                result.exits[:, i],
                single_result.exits[:, 0],
                err_msg=f"Column {i} exits mismatch"
            )


class TestVectorizedBacktestProperties:
    """Property-based tests for vectorized backtest engine.
    
    Feature: vectorized-backtest, Property 2: Vectorized vs Sequential Consistency
    Validates: Requirements 1.2, 2.2, 2.3, 2.4, 6.4
    """
    
    @settings(max_examples=100, deadline=None)
    @given(
        close=price_series_strategy(),
        param_list=param_list_strategy(),
    )
    def test_vectorized_vs_sequential_consistency(self, close, param_list):
        """
        Property 2: Vectorized vs Sequential Consistency
        
        For any valid price series and parameter combinations, the vectorized
        backtest results SHALL be numerically equivalent (within floating-point
        precision) to running individual backtests for each parameter combination
        sequentially.
        
        Feature: vectorized-backtest, Property 2: Vectorized vs Sequential Consistency
        Validates: Requirements 1.2, 2.2, 2.3, 2.4, 6.4
        """
        # Generate signal matrix using vectorized generator
        vec_generator = VectorizedSignalGenerator(signal_func=ma_crossover_signal)
        signal_output = vec_generator.generate_matrix(close, param_list)
        
        # Skip if there are errors in signal generation
        if signal_output.has_errors:
            return
        
        # Create backtest engine
        config = BacktestConfig(
            init_cash=100000.0,
            fees=0.001,
            slippage=0.001,
            freq="1D",
            direction="longonly",
        )
        engine = BacktestEngine(config=config)
        
        # Run vectorized backtest
        vec_results = engine.run_vectorized(
            close=close,
            entries_matrix=signal_output.entries,
            exits_matrix=signal_output.exits,
            param_list=param_list,
            factor_matrix=signal_output.factor_values,
        )
        
        # Run sequential backtests for each parameter combination
        seq_results = []
        for i, params in enumerate(param_list):
            # Get single column signals
            entries = signal_output.entries[:, i]
            exits = signal_output.exits[:, i]
            factor_values = None
            if signal_output.factor_values is not None:
                factor_values = signal_output.factor_values[:, i]
            
            # Run single backtest
            result = engine.run(
                close=close,
                entries=entries,
                exits=exits,
                params=params,
                factor_values=factor_values,
            )
            seq_results.append(result)
        
        # Compare results
        assert len(vec_results) == len(seq_results), \
            f"Result count mismatch: {len(vec_results)} vs {len(seq_results)}"
        
        for i, (vec_r, seq_r) in enumerate(zip(vec_results, seq_results)):
            # Compare total return (within floating-point precision)
            np.testing.assert_almost_equal(
                vec_r.total_return, seq_r.total_return, decimal=6,
                err_msg=f"total_return mismatch at index {i}: {vec_r.total_return} vs {seq_r.total_return}"
            )
            
            # Compare sharpe ratio
            np.testing.assert_almost_equal(
                vec_r.sharpe_ratio, seq_r.sharpe_ratio, decimal=6,
                err_msg=f"sharpe_ratio mismatch at index {i}: {vec_r.sharpe_ratio} vs {seq_r.sharpe_ratio}"
            )
            
            # Compare max drawdown
            np.testing.assert_almost_equal(
                vec_r.max_drawdown, seq_r.max_drawdown, decimal=6,
                err_msg=f"max_drawdown mismatch at index {i}: {vec_r.max_drawdown} vs {seq_r.max_drawdown}"
            )
            
            # Compare win rate
            np.testing.assert_almost_equal(
                vec_r.win_rate, seq_r.win_rate, decimal=6,
                err_msg=f"win_rate mismatch at index {i}: {vec_r.win_rate} vs {seq_r.win_rate}"
            )
            
            # Compare trade count
            assert vec_r.trade_count == seq_r.trade_count, \
                f"trade_count mismatch at index {i}: {vec_r.trade_count} vs {seq_r.trade_count}"
            
            # Compare params
            assert vec_r.params == seq_r.params, \
                f"params mismatch at index {i}: {vec_r.params} vs {seq_r.params}"


class TestVectorizedBacktestUnit:
    """Unit tests for vectorized backtest engine."""
    
    def test_run_vectorized_basic(self, sample_close_series):
        """Test basic vectorized backtest execution."""
        param_list = [
            {"fast_period": 5, "slow_period": 10},
            {"fast_period": 10, "slow_period": 20},
        ]
        
        # Generate signals
        generator = VectorizedSignalGenerator(signal_func=ma_crossover_signal)
        signal_output = generator.generate_matrix(sample_close_series, param_list)
        
        # Run vectorized backtest
        engine = BacktestEngine()
        results = engine.run_vectorized(
            close=sample_close_series,
            entries_matrix=signal_output.entries,
            exits_matrix=signal_output.exits,
            param_list=param_list,
            factor_matrix=signal_output.factor_values,
        )
        
        assert len(results) == len(param_list)
        for i, result in enumerate(results):
            assert result.params == param_list[i]
            assert isinstance(result.total_return, float)
            assert isinstance(result.sharpe_ratio, float)
            assert isinstance(result.max_drawdown, float)
            assert isinstance(result.win_rate, float)
            assert isinstance(result.trade_count, int)
    
    def test_run_vectorized_single_param(self, sample_close_series):
        """Test vectorized backtest with single parameter combination."""
        param_list = [{"fast_period": 5, "slow_period": 10}]
        
        # Generate signals
        generator = VectorizedSignalGenerator(signal_func=ma_crossover_signal)
        signal_output = generator.generate_matrix(sample_close_series, param_list)
        
        # Run vectorized backtest
        engine = BacktestEngine()
        results = engine.run_vectorized(
            close=sample_close_series,
            entries_matrix=signal_output.entries,
            exits_matrix=signal_output.exits,
            param_list=param_list,
        )
        
        assert len(results) == 1
        assert results[0].params == param_list[0]
    
    def test_run_vectorized_with_factor_values(self, sample_close_series):
        """Test vectorized backtest preserves factor values."""
        param_list = [
            {"fast_period": 5, "slow_period": 10},
            {"fast_period": 10, "slow_period": 20},
        ]
        
        # Generate signals
        generator = VectorizedSignalGenerator(signal_func=ma_crossover_signal)
        signal_output = generator.generate_matrix(sample_close_series, param_list)
        
        # Run vectorized backtest
        engine = BacktestEngine()
        results = engine.run_vectorized(
            close=sample_close_series,
            entries_matrix=signal_output.entries,
            exits_matrix=signal_output.exits,
            param_list=param_list,
            factor_matrix=signal_output.factor_values,
        )
        
        for i, result in enumerate(results):
            assert result.factor_values is not None
            np.testing.assert_array_equal(
                result.factor_values,
                signal_output.factor_values[:, i]
            )


class TestBatchMergeProperties:
    """Property-based tests for batch merge correctness.
    
    Feature: vectorized-backtest, Property 3: Batch Merge Correctness
    Validates: Requirements 3.3, 4.1, 4.2
    """
    
    @settings(max_examples=100, deadline=None)
    @given(
        close=price_series_strategy(),
        param_list=param_list_strategy(),
        batch_size=st.integers(min_value=1, max_value=10),
    )
    def test_batch_merge_correctness(self, close, param_list, batch_size):
        """
        Property 3: Batch Merge Correctness
        
        For any parameter grid that requires batching, the merged results from
        batched execution SHALL be identical to results from single-batch
        execution (if memory allowed).
        
        Feature: vectorized-backtest, Property 3: Batch Merge Correctness
        Validates: Requirements 3.3, 4.1, 4.2
        """
        from vbt_backtest import (
            VectorBTBacktester,
            ParameterGrid,
            FrameworkConfig,
            VectorizedConfig,
        )
        
        # Create parameter grid from param_list
        # Extract unique fast_period and slow_period values
        fast_periods = sorted(set(p["fast_period"] for p in param_list))
        slow_periods = sorted(set(p["slow_period"] for p in param_list))
        
        # Create a valid parameter grid (fast < slow)
        param_grid = ParameterGrid({
            "fast_period": fast_periods,
            "slow_period": slow_periods,
        })
        
        # Filter to only valid combinations (fast < slow)
        valid_params = [
            p for p in param_grid
            if p["fast_period"] < p["slow_period"]
        ]
        
        if len(valid_params) == 0:
            return  # Skip if no valid combinations
        
        # Create backtester with small batch size (forces batching)
        config_batched = FrameworkConfig(
            vectorized_config=VectorizedConfig(
                enabled=True,
                batch_size=batch_size,
            )
        )
        backtester_batched = VectorBTBacktester(config=config_batched)
        
        # Create backtester with large batch size (single batch)
        config_single = FrameworkConfig(
            vectorized_config=VectorizedConfig(
                enabled=True,
                batch_size=10000,  # Large enough for all params
            )
        )
        backtester_single = VectorBTBacktester(config=config_single)
        
        # Run with batching
        results_batched = backtester_batched.run_grid_search(
            close=close,
            signal_func=ma_crossover_signal,
            param_grid=param_grid,
            calculate_rank_ic=False,
            use_vectorized=True,
        )
        
        # Run without batching (single batch)
        results_single = backtester_single.run_grid_search(
            close=close,
            signal_func=ma_crossover_signal,
            param_grid=param_grid,
            calculate_rank_ic=False,
            use_vectorized=True,
        )
        
        # Both should have the same number of results
        assert len(results_batched) == len(results_single), \
            f"Result count mismatch: {len(results_batched)} vs {len(results_single)}"
        
        # Sort both DataFrames by parameters for comparison
        param_cols = ["fast_period", "slow_period"]
        results_batched_sorted = results_batched.sort_values(param_cols).reset_index(drop=True)
        results_single_sorted = results_single.sort_values(param_cols).reset_index(drop=True)
        
        # Compare all numeric columns
        numeric_cols = ["total_return", "sharpe_ratio", "max_drawdown", "win_rate", "trade_count"]
        for col in numeric_cols:
            if col in results_batched_sorted.columns and col in results_single_sorted.columns:
                np.testing.assert_array_almost_equal(
                    results_batched_sorted[col].values,
                    results_single_sorted[col].values,
                    decimal=6,
                    err_msg=f"Column {col} mismatch between batched and single-batch results"
                )
        
        # Compare parameter columns
        for col in param_cols:
            np.testing.assert_array_equal(
                results_batched_sorted[col].values,
                results_single_sorted[col].values,
                err_msg=f"Parameter column {col} mismatch"
            )


class TestBatchMergeUnit:
    """Unit tests for batch merge functionality."""
    
    def test_batched_vs_single_batch_results(self, sample_close_series):
        """Test that batched execution produces same results as single batch."""
        from vbt_backtest import (
            VectorBTBacktester,
            ParameterGrid,
            FrameworkConfig,
            VectorizedConfig,
        )
        
        param_grid = ParameterGrid({
            "fast_period": [3, 5, 7],
            "slow_period": [10, 15, 20],
        })
        
        # Run with small batch size (forces multiple batches)
        config_batched = FrameworkConfig(
            vectorized_config=VectorizedConfig(
                enabled=True,
                batch_size=2,  # Very small to force batching
            )
        )
        backtester_batched = VectorBTBacktester(config=config_batched)
        
        # Run with large batch size (single batch)
        config_single = FrameworkConfig(
            vectorized_config=VectorizedConfig(
                enabled=True,
                batch_size=100,
            )
        )
        backtester_single = VectorBTBacktester(config=config_single)
        
        results_batched = backtester_batched.run_grid_search(
            close=sample_close_series,
            signal_func=ma_crossover_signal,
            param_grid=param_grid,
            calculate_rank_ic=False,
            use_vectorized=True,
        )
        
        results_single = backtester_single.run_grid_search(
            close=sample_close_series,
            signal_func=ma_crossover_signal,
            param_grid=param_grid,
            calculate_rank_ic=False,
            use_vectorized=True,
        )
        
        # Sort and compare
        param_cols = ["fast_period", "slow_period"]
        results_batched_sorted = results_batched.sort_values(param_cols).reset_index(drop=True)
        results_single_sorted = results_single.sort_values(param_cols).reset_index(drop=True)
        
        pd.testing.assert_frame_equal(
            results_batched_sorted,
            results_single_sorted,
            check_exact=False,
            atol=1e-6,
        )
    
    def test_vectorized_vs_sequential_mode(self, sample_close_series):
        """Test that vectorized mode produces same results as sequential mode."""
        from vbt_backtest import (
            VectorBTBacktester,
            ParameterGrid,
            FrameworkConfig,
            VectorizedConfig,
        )
        
        param_grid = ParameterGrid({
            "fast_period": [3, 5],
            "slow_period": [10, 15],
        })
        
        # Run with vectorized mode
        config_vec = FrameworkConfig(
            vectorized_config=VectorizedConfig(enabled=True)
        )
        backtester_vec = VectorBTBacktester(config=config_vec)
        
        # Run with sequential mode
        config_seq = FrameworkConfig(
            vectorized_config=VectorizedConfig(enabled=False)
        )
        backtester_seq = VectorBTBacktester(config=config_seq)
        
        results_vec = backtester_vec.run_grid_search(
            close=sample_close_series,
            signal_func=ma_crossover_signal,
            param_grid=param_grid,
            calculate_rank_ic=False,
            use_vectorized=True,
        )
        
        results_seq = backtester_seq.run_grid_search(
            close=sample_close_series,
            signal_func=ma_crossover_signal,
            param_grid=param_grid,
            calculate_rank_ic=False,
            use_vectorized=False,
            use_parallel=False,
        )
        
        # Sort and compare
        param_cols = ["fast_period", "slow_period"]
        results_vec_sorted = results_vec.sort_values(param_cols).reset_index(drop=True)
        results_seq_sorted = results_seq.sort_values(param_cols).reset_index(drop=True)
        
        # Compare numeric columns
        numeric_cols = ["total_return", "sharpe_ratio", "max_drawdown", "win_rate", "trade_count"]
        for col in numeric_cols:
            np.testing.assert_array_almost_equal(
                results_vec_sorted[col].values,
                results_seq_sorted[col].values,
                decimal=5,
                err_msg=f"Column {col} mismatch between vectorized and sequential modes"
            )


class TestRankICVectorizedProperties:
    """Property-based tests for RankIC vectorized calculation correctness.
    
    Feature: vectorized-backtest, Property 4: RankIC Vectorized Calculation Correctness
    Validates: Requirements 5.1, 5.2
    """
    
    @settings(max_examples=100, deadline=None)
    @given(
        close=price_series_strategy(),
        param_list=param_list_strategy(),
    )
    def test_rank_ic_vectorized_calculation_correctness(self, close, param_list):
        """
        Property 4: RankIC Vectorized Calculation Correctness
        
        For any backtest with factor values, the RankIC calculated in vectorized
        mode SHALL equal the RankIC calculated using the same factor values and
        returns in sequential mode.
        
        Feature: vectorized-backtest, Property 4: RankIC Vectorized Calculation Correctness
        Validates: Requirements 5.1, 5.2
        """
        from vbt_backtest import (
            VectorBTBacktester,
            ParameterGrid,
            FrameworkConfig,
            VectorizedConfig,
            RankICCalculator,
        )
        
        # Extract unique fast_period and slow_period values
        fast_periods = sorted(set(p["fast_period"] for p in param_list))
        slow_periods = sorted(set(p["slow_period"] for p in param_list))
        
        # Create a valid parameter grid (fast < slow)
        param_grid = ParameterGrid({
            "fast_period": fast_periods,
            "slow_period": slow_periods,
        })
        
        # Filter to only valid combinations (fast < slow)
        valid_params = [
            p for p in param_grid
            if p["fast_period"] < p["slow_period"]
        ]
        
        if len(valid_params) == 0:
            return  # Skip if no valid combinations
        
        # Generate signal matrix using vectorized generator
        vec_generator = VectorizedSignalGenerator(signal_func=ma_crossover_signal)
        signal_output = vec_generator.generate_matrix(close, valid_params)
        
        # Skip if there are errors in signal generation
        if signal_output.has_errors:
            return
        
        # Skip if no factor values
        if signal_output.factor_values is None:
            return
        
        # Create backtest engine
        config = BacktestConfig(
            init_cash=100000.0,
            fees=0.001,
            slippage=0.001,
            freq="1D",
            direction="longonly",
        )
        engine = BacktestEngine(config=config)
        
        # Run vectorized backtest
        vec_results = engine.run_vectorized(
            close=close,
            entries_matrix=signal_output.entries,
            exits_matrix=signal_output.exits,
            param_list=valid_params,
            factor_matrix=signal_output.factor_values,
        )
        
        # Calculate RankIC for vectorized results
        ic_calc = RankICCalculator(forward_periods=1, rolling_window=20)
        vec_rank_ics = []
        for i, result in enumerate(vec_results):
            if result.returns is not None and result.factor_values is not None:
                # Check if factor values are not all NaN
                if not all(pd.isna(result.factor_values)):
                    ic_result = ic_calc.calculate(
                        result.factor_values,
                        result.returns,
                        close.index
                    )
                    vec_rank_ics.append(ic_result)
                else:
                    vec_rank_ics.append(None)
            else:
                vec_rank_ics.append(None)
        
        # Run sequential backtests and calculate RankIC
        seq_rank_ics = []
        for i, params in enumerate(valid_params):
            # Get single column signals
            entries = signal_output.entries[:, i]
            exits = signal_output.exits[:, i]
            factor_values = signal_output.factor_values[:, i]
            
            # Run single backtest
            result = engine.run(
                close=close,
                entries=entries,
                exits=exits,
                params=params,
                factor_values=factor_values,
            )
            
            # Calculate RankIC
            if result.returns is not None and result.factor_values is not None:
                if not all(pd.isna(result.factor_values)):
                    ic_result = ic_calc.calculate(
                        result.factor_values,
                        result.returns,
                        close.index
                    )
                    seq_rank_ics.append(ic_result)
                else:
                    seq_rank_ics.append(None)
            else:
                seq_rank_ics.append(None)
        
        # Compare RankIC results
        assert len(vec_rank_ics) == len(seq_rank_ics), \
            f"RankIC result count mismatch: {len(vec_rank_ics)} vs {len(seq_rank_ics)}"
        
        for i, (vec_ic, seq_ic) in enumerate(zip(vec_rank_ics, seq_rank_ics)):
            if vec_ic is None and seq_ic is None:
                continue  # Both None is OK
            
            if vec_ic is None or seq_ic is None:
                # One is None but not the other - this is a mismatch
                assert False, f"RankIC None mismatch at index {i}: vec={vec_ic}, seq={seq_ic}"
            
            # Compare RankIC mean
            np.testing.assert_almost_equal(
                vec_ic.rank_ic_mean, seq_ic.rank_ic_mean, decimal=6,
                err_msg=f"rank_ic_mean mismatch at index {i}: {vec_ic.rank_ic_mean} vs {seq_ic.rank_ic_mean}"
            )
            
            # Compare RankIC std
            np.testing.assert_almost_equal(
                vec_ic.rank_ic_std, seq_ic.rank_ic_std, decimal=6,
                err_msg=f"rank_ic_std mismatch at index {i}: {vec_ic.rank_ic_std} vs {seq_ic.rank_ic_std}"
            )
            
            # Compare RankIC IR
            np.testing.assert_almost_equal(
                vec_ic.rank_ic_ir, seq_ic.rank_ic_ir, decimal=6,
                err_msg=f"rank_ic_ir mismatch at index {i}: {vec_ic.rank_ic_ir} vs {seq_ic.rank_ic_ir}"
            )
            
            # Compare positive ratio
            np.testing.assert_almost_equal(
                vec_ic.positive_ratio, seq_ic.positive_ratio, decimal=6,
                err_msg=f"positive_ratio mismatch at index {i}: {vec_ic.positive_ratio} vs {seq_ic.positive_ratio}"
            )


class TestRankICVectorizedUnit:
    """Unit tests for RankIC vectorized calculation."""
    
    def test_rank_ic_calculated_in_vectorized_mode(self, sample_close_series):
        """Test that RankIC is calculated correctly in vectorized mode."""
        from vbt_backtest import (
            VectorBTBacktester,
            ParameterGrid,
            FrameworkConfig,
            VectorizedConfig,
        )
        
        param_grid = ParameterGrid({
            "fast_period": [3, 5],
            "slow_period": [10, 15],
        })
        
        # Run with vectorized mode and RankIC calculation
        config = FrameworkConfig(
            vectorized_config=VectorizedConfig(enabled=True)
        )
        backtester = VectorBTBacktester(config=config)
        
        results = backtester.run_grid_search(
            close=sample_close_series,
            signal_func=ma_crossover_signal,
            param_grid=param_grid,
            calculate_rank_ic=True,
            use_vectorized=True,
        )
        
        # Check that RankIC columns are present
        assert "rank_ic_mean" in results.columns
        assert "rank_ic_std" in results.columns
        assert "rank_ic_ir" in results.columns
        assert "rank_ic_positive_ratio" in results.columns
    
    def test_rank_ic_vectorized_vs_sequential_single_param(self, sample_close_series):
        """Test RankIC consistency between vectorized and sequential for single param."""
        from vbt_backtest import RankICCalculator
        
        param_list = [{"fast_period": 5, "slow_period": 10}]
        
        # Generate signals
        generator = VectorizedSignalGenerator(signal_func=ma_crossover_signal)
        signal_output = generator.generate_matrix(sample_close_series, param_list)
        
        # Run vectorized backtest
        engine = BacktestEngine()
        vec_results = engine.run_vectorized(
            close=sample_close_series,
            entries_matrix=signal_output.entries,
            exits_matrix=signal_output.exits,
            param_list=param_list,
            factor_matrix=signal_output.factor_values,
        )
        
        # Run sequential backtest
        seq_result = engine.run(
            close=sample_close_series,
            entries=signal_output.entries[:, 0],
            exits=signal_output.exits[:, 0],
            params=param_list[0],
            factor_values=signal_output.factor_values[:, 0],
        )
        
        # Calculate RankIC for both
        ic_calc = RankICCalculator(forward_periods=1, rolling_window=20)
        
        # Handle returns - ensure it's a Series
        vec_returns = vec_results[0].returns
        if isinstance(vec_returns, pd.DataFrame):
            vec_returns = vec_returns.iloc[:, 0]
        
        seq_returns = seq_result.returns
        if isinstance(seq_returns, pd.DataFrame):
            seq_returns = seq_returns.iloc[:, 0]
        
        vec_ic = ic_calc.calculate(
            vec_results[0].factor_values,
            vec_returns,
            sample_close_series.index
        )
        
        seq_ic = ic_calc.calculate(
            seq_result.factor_values,
            seq_returns,
            sample_close_series.index
        )
        
        # Compare
        np.testing.assert_almost_equal(vec_ic.rank_ic_mean, seq_ic.rank_ic_mean, decimal=6)
        np.testing.assert_almost_equal(vec_ic.rank_ic_std, seq_ic.rank_ic_std, decimal=6)
        np.testing.assert_almost_equal(vec_ic.rank_ic_ir, seq_ic.rank_ic_ir, decimal=6)
    
    def test_rank_ic_with_nan_factor_values(self, sample_close_series):
        """Test RankIC handling when factor values contain NaN."""
        from vbt_backtest import RankICCalculator
        
        # Create a signal function that returns NaN factor values for some params
        def signal_with_nan_factors(close, **params):
            n = len(close)
            fast = params.get("fast_period", 5)
            slow = params.get("slow_period", 10)
            
            fast_ma = close.rolling(fast).mean()
            slow_ma = close.rolling(slow).mean()
            
            entries = (fast_ma > slow_ma) & (fast_ma.shift(1) <= slow_ma.shift(1))
            exits = (fast_ma < slow_ma) & (fast_ma.shift(1) >= slow_ma.shift(1))
            
            # Return NaN factor values for specific params
            if fast == 3:
                factor_values = np.full(n, np.nan)
            else:
                factor_values = (fast_ma - slow_ma).values
            
            return SignalOutput(
                entries=np.asarray(entries.fillna(False), dtype=bool),
                exits=np.asarray(exits.fillna(False), dtype=bool),
                factor_values=factor_values,
            )
        
        param_list = [
            {"fast_period": 3, "slow_period": 10},  # Will have NaN factors
            {"fast_period": 5, "slow_period": 10},  # Will have valid factors
        ]
        
        # Generate signals
        generator = VectorizedSignalGenerator(signal_func=signal_with_nan_factors)
        signal_output = generator.generate_matrix(sample_close_series, param_list)
        
        # Run vectorized backtest
        engine = BacktestEngine()
        results = engine.run_vectorized(
            close=sample_close_series,
            entries_matrix=signal_output.entries,
            exits_matrix=signal_output.exits,
            param_list=param_list,
            factor_matrix=signal_output.factor_values,
        )
        
        # First result should have all NaN factor values
        assert all(pd.isna(results[0].factor_values))
        
        # Second result should have valid factor values
        assert not all(pd.isna(results[1].factor_values))
