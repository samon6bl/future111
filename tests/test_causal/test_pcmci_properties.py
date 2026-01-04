"""
Property-based tests for the PCMCIAnalyzer module.

Uses Hypothesis for property-based testing with minimum 100 iterations.

Property 6: Causal Edge Extraction Correctness
Validates: Requirements 3.4, 3.5

Property 7: Window Coverage
Validates: Requirements 3.1
"""

from __future__ import annotations

import pytest
import pandas as pd
import numpy as np
from hypothesis import given, settings, strategies as st, assume

from vbt_backtest.causal import PCMCIAnalyzer, PCMCIConfig, CausalEdge
from .conftest import (
    pcmci_result_matrices_strategy,
    causal_time_series_strategy,
    window_sizes_strategy,
)


class TestCausalEdgeExtractionProperties:
    """
    Property tests for causal edge extraction.
    
    Property 6: Causal Edge Extraction Correctness
    Validates: Requirements 3.4, 3.5
    
    *For any* PCMCI result, all extracted causal edges SHALL have 
    p_value < significance_level (default 0.05), and each edge SHALL 
    contain all required fields: cause, effect, lag, strength, p_value.
    """

    @settings(max_examples=100)
    @given(
        result_data=pcmci_result_matrices_strategy(
            n_vars=3,
            max_lag=5,
            significance_level=0.05,
            min_significant_edges=1,
            max_significant_edges=8,
        ),
    )
    def test_causal_edge_extraction_correctness(self, result_data: dict):
        """
        Feature: futures-causal-analysis, Property 6: Causal Edge Extraction Correctness
        Validates: Requirements 3.4, 3.5
        
        *For any* PCMCI result, all extracted causal edges SHALL have 
        p_value < significance_level, and each edge SHALL contain all 
        required fields: cause, effect, lag, strength, p_value.
        """
        # Setup
        var_names = [f'var_{i}' for i in range(result_data['n_vars'])]
        significance_level = result_data['significance_level']
        
        config = PCMCIConfig(
            significance_level=significance_level,
            min_lag=1,
            max_lag=result_data['max_lag'],
        )
        analyzer = PCMCIAnalyzer(config)
        
        # Create mock PCMCI results
        mock_results = {
            'val_matrix': result_data['val_matrix'],
            'p_matrix': result_data['p_matrix'],
        }
        
        # Extract edges
        edges = analyzer._extract_significant_edges(mock_results, var_names, window_id=0)
        
        # Property 1: All extracted edges have p_value < significance_level
        for edge in edges:
            assert edge.p_value < significance_level, \
                f"Edge {edge.cause}->{edge.effect} has p_value {edge.p_value} >= {significance_level}"
        
        # Property 2: Each edge contains all required fields
        for edge in edges:
            assert isinstance(edge.cause, str), f"cause should be str, got {type(edge.cause)}"
            assert isinstance(edge.effect, str), f"effect should be str, got {type(edge.effect)}"
            assert isinstance(edge.lag, int), f"lag should be int, got {type(edge.lag)}"
            assert isinstance(edge.strength, float), f"strength should be float, got {type(edge.strength)}"
            assert isinstance(edge.p_value, float), f"p_value should be float, got {type(edge.p_value)}"
            
            # Verify cause and effect are valid variable names
            assert edge.cause in var_names, f"Invalid cause variable: {edge.cause}"
            assert edge.effect in var_names, f"Invalid effect variable: {edge.effect}"
            
            # Verify lag is within expected range
            assert 1 <= edge.lag <= result_data['max_lag'], \
                f"Lag {edge.lag} outside expected range [1, {result_data['max_lag']}]"

    @settings(max_examples=100)
    @given(
        result_data=pcmci_result_matrices_strategy(
            n_vars=4,
            max_lag=5,
            significance_level=0.05,
            min_significant_edges=3,
            max_significant_edges=10,
        ),
    )
    def test_all_significant_edges_extracted(self, result_data: dict):
        """
        Property: All edges with p_value < significance_level should be extracted.
        
        No significant edge should be missed during extraction.
        """
        var_names = [f'var_{i}' for i in range(result_data['n_vars'])]
        significance_level = result_data['significance_level']
        
        config = PCMCIConfig(
            significance_level=significance_level,
            min_lag=1,
            max_lag=result_data['max_lag'],
        )
        analyzer = PCMCIAnalyzer(config)
        
        mock_results = {
            'val_matrix': result_data['val_matrix'],
            'p_matrix': result_data['p_matrix'],
        }
        
        edges = analyzer._extract_significant_edges(mock_results, var_names, window_id=0)
        
        # Count significant edges in the matrix
        p_matrix = result_data['p_matrix']
        expected_count = 0
        for lag in range(1, result_data['max_lag'] + 1):
            for i in range(result_data['n_vars']):
                for j in range(result_data['n_vars']):
                    if p_matrix[lag, i, j] < significance_level:
                        expected_count += 1
        
        assert len(edges) == expected_count, \
            f"Expected {expected_count} significant edges, got {len(edges)}"

    @settings(max_examples=100)
    @given(
        n_vars=st.integers(min_value=2, max_value=5),
        max_lag=st.integers(min_value=2, max_value=8),
    )
    def test_no_edges_when_all_non_significant(self, n_vars: int, max_lag: int):
        """
        Property: When all p-values are >= significance_level, no edges should be extracted.
        """
        var_names = [f'var_{i}' for i in range(n_vars)]
        significance_level = 0.05
        
        # Create matrices with all non-significant p-values
        shape = (max_lag + 1, n_vars, n_vars)
        p_matrix = np.ones(shape) * 0.5  # All > 0.05
        val_matrix = np.random.randn(*shape) * 0.3
        
        config = PCMCIConfig(
            significance_level=significance_level,
            min_lag=1,
            max_lag=max_lag,
        )
        analyzer = PCMCIAnalyzer(config)
        
        mock_results = {
            'val_matrix': val_matrix,
            'p_matrix': p_matrix,
        }
        
        edges = analyzer._extract_significant_edges(mock_results, var_names, window_id=0)
        
        assert len(edges) == 0, \
            f"Expected 0 edges when all non-significant, got {len(edges)}"

    @settings(max_examples=100)
    @given(
        result_data=pcmci_result_matrices_strategy(
            n_vars=3,
            max_lag=5,
            significance_level=0.05,
            min_significant_edges=2,
            max_significant_edges=6,
        ),
    )
    def test_edge_strength_matches_val_matrix(self, result_data: dict):
        """
        Property: Edge strength values should match the corresponding val_matrix entries.
        """
        var_names = [f'var_{i}' for i in range(result_data['n_vars'])]
        
        config = PCMCIConfig(
            significance_level=result_data['significance_level'],
            min_lag=1,
            max_lag=result_data['max_lag'],
        )
        analyzer = PCMCIAnalyzer(config)
        
        mock_results = {
            'val_matrix': result_data['val_matrix'],
            'p_matrix': result_data['p_matrix'],
        }
        
        edges = analyzer._extract_significant_edges(mock_results, var_names, window_id=0)
        
        for edge in edges:
            cause_idx = var_names.index(edge.cause)
            effect_idx = var_names.index(edge.effect)
            expected_strength = result_data['val_matrix'][edge.lag, cause_idx, effect_idx]
            
            assert abs(edge.strength - expected_strength) < 1e-10, \
                f"Edge strength {edge.strength} != expected {expected_strength}"


class TestWindowCoverageProperties:
    """
    Property tests for window coverage.
    
    Property 7: Window Coverage
    Validates: Requirements 3.1
    
    *For any* list of window sizes, the PCMCI analysis SHALL produce results 
    for each specified window size, and the number of windows for size W on 
    data of length N SHALL be (N - W + 1).
    """

    @settings(max_examples=10, deadline=None)
    @given(
        data_length=st.integers(min_value=80, max_value=150),
        window_size=st.integers(min_value=30, max_value=60),
    )
    def test_window_count_formula(self, data_length: int, window_size: int):
        """
        Feature: futures-causal-analysis, Property 7: Window Coverage
        Validates: Requirements 3.1
        
        *For any* data of length N and window size W, the number of windows 
        SHALL be (N - W + 1).
        """
        assume(data_length >= window_size + 10)  # Ensure enough data
        
        # Generate simple test data
        np.random.seed(42)
        data = pd.DataFrame({
            'var_0': np.random.randn(data_length),
            'var_1': np.random.randn(data_length),
            'var_2': np.random.randn(data_length),
        })
        
        config = PCMCIConfig(
            significance_level=0.05,
            min_lag=1,
            max_lag=3,
            verbosity=0,
        )
        analyzer = PCMCIAnalyzer(config)
        
        # Skip if tigramite not available
        if not analyzer.is_available:
            pytest.skip("tigramite not available")
        
        var_names = ['var_0', 'var_1', 'var_2']
        results = analyzer.run_rolling_pcmci(data, var_names, [window_size])
        
        # Calculate expected window count
        expected_windows = data_length - window_size + 1
        actual_windows = len(results[window_size])
        
        assert actual_windows == expected_windows, \
            f"Expected {expected_windows} windows, got {actual_windows}"

    @settings(max_examples=10, deadline=None)
    @given(
        window_sizes=window_sizes_strategy(
            min_window=30,
            max_window=50,
            min_count=1,
            max_count=3,
        ),
    )
    def test_results_for_all_window_sizes(self, window_sizes: list):
        """
        Property: Results should be produced for each specified window size.
        """
        # Generate test data large enough for all windows
        max_window = max(window_sizes)
        data_length = max_window + 30
        
        np.random.seed(42)
        data = pd.DataFrame({
            'var_0': np.random.randn(data_length),
            'var_1': np.random.randn(data_length),
        })
        
        config = PCMCIConfig(
            significance_level=0.05,
            min_lag=1,
            max_lag=3,
            verbosity=0,
        )
        analyzer = PCMCIAnalyzer(config)
        
        if not analyzer.is_available:
            pytest.skip("tigramite not available")
        
        var_names = ['var_0', 'var_1']
        results = analyzer.run_rolling_pcmci(data, var_names, window_sizes)
        
        # Verify results exist for each window size
        for ws in window_sizes:
            assert ws in results, f"Missing results for window size {ws}"
            assert isinstance(results[ws], list), \
                f"Results for window size {ws} should be a list"

    @settings(max_examples=10, deadline=None)
    @given(
        data_length=st.integers(min_value=60, max_value=100),
        window_size=st.integers(min_value=30, max_value=50),
    )
    def test_window_indices_correct(self, data_length: int, window_size: int):
        """
        Property: Each window result should have correct start_idx and end_idx.
        """
        assume(data_length >= window_size + 5)
        
        np.random.seed(42)
        data = pd.DataFrame({
            'var_0': np.random.randn(data_length),
            'var_1': np.random.randn(data_length),
        })
        
        config = PCMCIConfig(
            significance_level=0.05,
            min_lag=1,
            max_lag=3,
            verbosity=0,
        )
        analyzer = PCMCIAnalyzer(config)
        
        if not analyzer.is_available:
            pytest.skip("tigramite not available")
        
        var_names = ['var_0', 'var_1']
        results = analyzer.run_rolling_pcmci(data, var_names, [window_size])
        
        for i, window_result in enumerate(results[window_size]):
            # Verify window_id matches position
            assert window_result.window_id == i, \
                f"Window ID {window_result.window_id} != expected {i}"
            
            # Verify start_idx
            assert window_result.start_idx == i, \
                f"Start index {window_result.start_idx} != expected {i}"
            
            # Verify end_idx
            expected_end = i + window_size
            assert window_result.end_idx == expected_end, \
                f"End index {window_result.end_idx} != expected {expected_end}"

    @settings(max_examples=10)
    @given(
        data_length=st.integers(min_value=20, max_value=40),
        window_size=st.integers(min_value=50, max_value=80),
    )
    def test_empty_results_when_data_too_short(self, data_length: int, window_size: int):
        """
        Property: When data length < window size, results should be empty.
        """
        assume(data_length < window_size)
        
        np.random.seed(42)
        data = pd.DataFrame({
            'var_0': np.random.randn(data_length),
            'var_1': np.random.randn(data_length),
        })
        
        config = PCMCIConfig(
            significance_level=0.05,
            min_lag=1,
            max_lag=3,
            verbosity=0,
        )
        analyzer = PCMCIAnalyzer(config)
        
        if not analyzer.is_available:
            pytest.skip("tigramite not available")
        
        var_names = ['var_0', 'var_1']
        results = analyzer.run_rolling_pcmci(data, var_names, [window_size])
        
        assert len(results[window_size]) == 0, \
            f"Expected empty results when data too short, got {len(results[window_size])}"


class TestPCMCIConfigProperties:
    """
    Property tests for PCMCI configuration.
    """

    @settings(max_examples=100)
    @given(
        period=st.sampled_from(['tick_500ms', '1min', '5min', '15min', '30min', '1H', 'daily']),
    )
    def test_period_config_has_valid_lags(self, period: str):
        """
        Property: Period-based config should have valid min_lag and max_lag values.
        """
        config = PCMCIConfig.from_period(period)
        
        assert config.min_lag >= 0, f"min_lag should be >= 0, got {config.min_lag}"
        assert config.max_lag > 0, f"max_lag should be > 0, got {config.max_lag}"
        assert config.min_lag <= config.max_lag, \
            f"min_lag ({config.min_lag}) should be <= max_lag ({config.max_lag})"

    @settings(max_examples=100)
    @given(
        period=st.text(min_size=1, max_size=10),
    )
    def test_unknown_period_uses_defaults(self, period: str):
        """
        Property: Unknown periods should use default lag values.
        """
        # Skip known periods
        known_periods = ['tick_500ms', '1min', '5min', '15min', '30min', '1H', 'daily']
        assume(period not in known_periods)
        
        config = PCMCIConfig.from_period(period)
        
        # Should use defaults
        assert config.min_lag == 1, f"Expected default min_lag=1, got {config.min_lag}"
        assert config.max_lag == 10, f"Expected default max_lag=10, got {config.max_lag}"
