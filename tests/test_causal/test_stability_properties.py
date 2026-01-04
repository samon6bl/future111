"""
Property-based tests for the StabilityAnalyzer module.

Uses Hypothesis for property-based testing with minimum 100 iterations.

Property 9: Stability Threshold Filtering
Validates: Requirements 4.4

Property 10: Stability Score Calculation
Validates: Requirements 4.7
"""

from __future__ import annotations

import pytest
import numpy as np
from hypothesis import given, settings, strategies as st, assume

from vbt_backtest.causal import (
    StabilityAnalyzer,
    StabilityConfig,
    StabilityResult,
    StableCausalEdge,
    WindowResult,
    CausalEdge,
)
from .conftest import (
    window_results_dict_strategy,
    stable_edge_scenario_strategy,
)


class TestStabilityThresholdFilteringProperties:
    """
    Property tests for stability threshold filtering.
    
    Property 9: Stability Threshold Filtering
    Validates: Requirements 4.4
    
    *For any* set of window results and frequency threshold, all stable edges
    SHALL have occurrence_freq >= frequency_threshold, and all edges with
    occurrence_freq < frequency_threshold SHALL NOT be in stable_edges.
    """

    @settings(max_examples=100)
    @given(
        window_results=window_results_dict_strategy(
            min_window_sizes=1,
            max_window_sizes=2,
            min_windows_per_size=5,
            max_windows_per_size=15,
            min_edges_per_window=1,
            max_edges_per_window=4,
        ),
        frequency_threshold=st.floats(min_value=0.3, max_value=0.9),
    )
    def test_stable_edges_meet_frequency_threshold(
        self,
        window_results: dict,
        frequency_threshold: float,
    ):
        """
        Feature: futures-causal-analysis, Property 9: Stability Threshold Filtering
        Validates: Requirements 4.4
        
        *For any* set of window results, all stable edges SHALL have
        occurrence_freq >= frequency_threshold.
        """
        # Skip if no windows
        total_windows = sum(len(results) for results in window_results.values())
        assume(total_windows >= 3)
        
        config = StabilityConfig(
            frequency_threshold=frequency_threshold,
            min_window_count=1,  # Set low to focus on frequency threshold
        )
        analyzer = StabilityAnalyzer(config)
        
        result = analyzer.identify_stable_causality(window_results)
        
        # Property: All stable edges have frequency >= threshold
        for edge in result.stable_edges:
            assert edge.occurrence_freq >= frequency_threshold, \
                f"Stable edge {edge.cause}->{edge.effect} has freq {edge.occurrence_freq} < threshold {frequency_threshold}"

    @settings(max_examples=100)
    @given(
        window_results=window_results_dict_strategy(
            min_window_sizes=1,
            max_window_sizes=2,
            min_windows_per_size=5,
            max_windows_per_size=15,
            min_edges_per_window=1,
            max_edges_per_window=4,
        ),
        frequency_threshold=st.floats(min_value=0.3, max_value=0.9),
    )
    def test_unstable_edges_excluded(
        self,
        window_results: dict,
        frequency_threshold: float,
    ):
        """
        Property: Edges with frequency < threshold should NOT be in stable_edges.
        """
        total_windows = sum(len(results) for results in window_results.values())
        assume(total_windows >= 3)
        
        config = StabilityConfig(
            frequency_threshold=frequency_threshold,
            min_window_count=1,
        )
        analyzer = StabilityAnalyzer(config)
        
        result = analyzer.identify_stable_causality(window_results)
        
        # Get all edge IDs from stable edges
        stable_edge_ids = {
            (e.cause, e.effect, e.lag) for e in result.stable_edges
        }
        
        # Check that no edge with freq < threshold is in stable_edges
        for edge_id, freq in result.edge_frequency_map.items():
            if freq < frequency_threshold:
                assert edge_id not in stable_edge_ids, \
                    f"Edge {edge_id} with freq {freq} < threshold {frequency_threshold} should not be stable"

    @settings(max_examples=100)
    @given(
        window_results=window_results_dict_strategy(
            min_window_sizes=1,
            max_window_sizes=2,
            min_windows_per_size=5,
            max_windows_per_size=15,
            min_edges_per_window=1,
            max_edges_per_window=4,
        ),
        min_window_count=st.integers(min_value=2, max_value=5),
    )
    def test_min_window_count_respected(
        self,
        window_results: dict,
        min_window_count: int,
    ):
        """
        Property: Stable edges must appear in at least min_window_count windows.
        """
        total_windows = sum(len(results) for results in window_results.values())
        assume(total_windows >= min_window_count)
        
        config = StabilityConfig(
            frequency_threshold=0.0,  # Set low to focus on min_window_count
            min_window_count=min_window_count,
        )
        analyzer = StabilityAnalyzer(config)
        
        result = analyzer.identify_stable_causality(window_results)
        
        # Property: All stable edges appear in at least min_window_count windows
        for edge in result.stable_edges:
            assert edge.window_count >= min_window_count, \
                f"Stable edge {edge.cause}->{edge.effect} appears in {edge.window_count} windows < min {min_window_count}"

    @settings(max_examples=100)
    @given(
        frequency_threshold=st.floats(min_value=0.5, max_value=0.95),
    )
    def test_empty_results_when_no_edges(self, frequency_threshold: float):
        """
        Property: When there are no edges, stable_edges should be empty.
        """
        # Create window results with no edges
        window_results = {
            50: [
                WindowResult(
                    window_id=i,
                    start_idx=i * 10,
                    end_idx=i * 10 + 50,
                    edges=[],
                    val_matrix=np.zeros((6, 3, 3)),
                    p_matrix=np.ones((6, 3, 3)),
                )
                for i in range(5)
            ]
        }
        
        config = StabilityConfig(frequency_threshold=frequency_threshold)
        analyzer = StabilityAnalyzer(config)
        
        result = analyzer.identify_stable_causality(window_results)
        
        assert len(result.stable_edges) == 0
        assert result.all_edges_count == 0
        assert result.stable_edges_count == 0
        assert result.stability_score == 0.0

    @settings(max_examples=100)
    @given(
        window_results=window_results_dict_strategy(
            min_window_sizes=1,
            max_window_sizes=2,
            min_windows_per_size=5,
            max_windows_per_size=15,
            min_edges_per_window=1,
            max_edges_per_window=4,
        ),
    )
    def test_edge_frequency_calculation_correct(self, window_results: dict):
        """
        Property: Edge frequency should equal edge_count / total_windows.
        """
        total_windows = sum(len(results) for results in window_results.values())
        assume(total_windows >= 3)
        
        analyzer = StabilityAnalyzer()
        result = analyzer.identify_stable_causality(window_results)
        
        # Count edges manually
        edge_counts = {}
        for window_size, results in window_results.items():
            for window_result in results:
                for edge in window_result.edges:
                    edge_id = (edge.cause, edge.effect, edge.lag)
                    edge_counts[edge_id] = edge_counts.get(edge_id, 0) + 1
        
        # Verify frequencies
        for edge_id, freq in result.edge_frequency_map.items():
            expected_freq = edge_counts.get(edge_id, 0) / total_windows
            assert abs(freq - expected_freq) < 1e-10, \
                f"Edge {edge_id} freq {freq} != expected {expected_freq}"


class TestStabilityScoreCalculationProperties:
    """
    Property tests for stability score calculation.
    
    Property 10: Stability Score Calculation
    Validates: Requirements 4.7
    
    *For any* set of window results, stability_score SHALL equal
    stable_edges_count / unique_edges_count, where unique_edges_count
    is the number of distinct (cause, effect, lag) combinations.
    """

    @settings(max_examples=100)
    @given(
        window_results=window_results_dict_strategy(
            min_window_sizes=1,
            max_window_sizes=2,
            min_windows_per_size=5,
            max_windows_per_size=15,
            min_edges_per_window=1,
            max_edges_per_window=4,
        ),
        frequency_threshold=st.floats(min_value=0.3, max_value=0.9),
    )
    def test_stability_score_formula(
        self,
        window_results: dict,
        frequency_threshold: float,
    ):
        """
        Feature: futures-causal-analysis, Property 10: Stability Score Calculation
        Validates: Requirements 4.7
        
        *For any* set of window results, stability_score SHALL equal
        stable_edges_count / unique_edges_count.
        """
        total_windows = sum(len(results) for results in window_results.values())
        assume(total_windows >= 3)
        
        config = StabilityConfig(
            frequency_threshold=frequency_threshold,
            min_window_count=1,
        )
        analyzer = StabilityAnalyzer(config)
        
        result = analyzer.identify_stable_causality(window_results)
        
        # Calculate expected stability score
        unique_edges_count = len(result.edge_frequency_map)
        if unique_edges_count > 0:
            expected_score = result.stable_edges_count / unique_edges_count
        else:
            expected_score = 0.0
        
        assert abs(result.stability_score - expected_score) < 1e-10, \
            f"Stability score {result.stability_score} != expected {expected_score}"

    @settings(max_examples=100)
    @given(
        window_results=window_results_dict_strategy(
            min_window_sizes=1,
            max_window_sizes=2,
            min_windows_per_size=5,
            max_windows_per_size=15,
            min_edges_per_window=1,
            max_edges_per_window=4,
        ),
    )
    def test_stability_score_bounds(self, window_results: dict):
        """
        Property: Stability score should be between 0 and 1 (inclusive).
        """
        total_windows = sum(len(results) for results in window_results.values())
        assume(total_windows >= 3)
        
        analyzer = StabilityAnalyzer()
        result = analyzer.identify_stable_causality(window_results)
        
        assert 0.0 <= result.stability_score <= 1.0, \
            f"Stability score {result.stability_score} out of bounds [0, 1]"

    @settings(max_examples=100)
    @given(
        window_results=window_results_dict_strategy(
            min_window_sizes=1,
            max_window_sizes=2,
            min_windows_per_size=5,
            max_windows_per_size=15,
            min_edges_per_window=1,
            max_edges_per_window=4,
        ),
    )
    def test_stable_edges_count_matches_list_length(self, window_results: dict):
        """
        Property: stable_edges_count should equal len(stable_edges).
        """
        total_windows = sum(len(results) for results in window_results.values())
        assume(total_windows >= 3)
        
        analyzer = StabilityAnalyzer()
        result = analyzer.identify_stable_causality(window_results)
        
        assert result.stable_edges_count == len(result.stable_edges), \
            f"stable_edges_count {result.stable_edges_count} != len(stable_edges) {len(result.stable_edges)}"

    @settings(max_examples=100)
    @given(
        window_results=window_results_dict_strategy(
            min_window_sizes=1,
            max_window_sizes=2,
            min_windows_per_size=5,
            max_windows_per_size=15,
            min_edges_per_window=1,
            max_edges_per_window=4,
        ),
    )
    def test_all_edges_count_correct(self, window_results: dict):
        """
        Property: all_edges_count should equal total number of edges across all windows.
        """
        total_windows = sum(len(results) for results in window_results.values())
        assume(total_windows >= 3)
        
        analyzer = StabilityAnalyzer()
        result = analyzer.identify_stable_causality(window_results)
        
        # Count all edges manually
        expected_count = 0
        for window_size, results in window_results.items():
            for window_result in results:
                expected_count += len(window_result.edges)
        
        assert result.all_edges_count == expected_count, \
            f"all_edges_count {result.all_edges_count} != expected {expected_count}"

    @settings(max_examples=50)
    @given(
        frequency_threshold=st.floats(min_value=0.5, max_value=0.9),
    )
    def test_perfect_stability_when_all_edges_stable(self, frequency_threshold: float):
        """
        Property: When all edges appear in all windows, stability_score should be 1.0.
        """
        n_windows = 10
        
        # Create edges that appear in every window
        edges = [
            CausalEdge(
                cause='var_0',
                effect='var_1',
                lag=1,
                strength=0.5,
                p_value=0.01,
                window_id=None,
            ),
            CausalEdge(
                cause='var_1',
                effect='var_2',
                lag=2,
                strength=0.3,
                p_value=0.02,
                window_id=None,
            ),
        ]
        
        window_results = {
            50: [
                WindowResult(
                    window_id=i,
                    start_idx=i * 10,
                    end_idx=i * 10 + 50,
                    edges=[
                        CausalEdge(
                            cause=e.cause,
                            effect=e.effect,
                            lag=e.lag,
                            strength=e.strength + np.random.randn() * 0.1,
                            p_value=e.p_value,
                            window_id=i,
                        )
                        for e in edges
                    ],
                    val_matrix=np.zeros((6, 3, 3)),
                    p_matrix=np.ones((6, 3, 3)),
                )
                for i in range(n_windows)
            ]
        }
        
        config = StabilityConfig(
            frequency_threshold=frequency_threshold,
            min_window_count=1,
        )
        analyzer = StabilityAnalyzer(config)
        
        result = analyzer.identify_stable_causality(window_results)
        
        # All edges appear in all windows, so all should be stable
        assert result.stability_score == 1.0, \
            f"Expected stability_score 1.0 when all edges stable, got {result.stability_score}"

    @settings(max_examples=50)
    @given(
        frequency_threshold=st.floats(min_value=0.8, max_value=0.95),
    )
    def test_zero_stability_when_no_edges_stable(self, frequency_threshold: float):
        """
        Property: When no edges meet threshold, stability_score should be 0.0.
        """
        n_windows = 10
        
        # Create edges that only appear once each
        window_results = {
            50: [
                WindowResult(
                    window_id=i,
                    start_idx=i * 10,
                    end_idx=i * 10 + 50,
                    edges=[
                        CausalEdge(
                            cause=f'var_{i}',  # Different cause each window
                            effect='var_target',
                            lag=1,
                            strength=0.5,
                            p_value=0.01,
                            window_id=i,
                        )
                    ],
                    val_matrix=np.zeros((6, 11, 11)),
                    p_matrix=np.ones((6, 11, 11)),
                )
                for i in range(n_windows)
            ]
        }
        
        config = StabilityConfig(
            frequency_threshold=frequency_threshold,
            min_window_count=1,
        )
        analyzer = StabilityAnalyzer(config)
        
        result = analyzer.identify_stable_causality(window_results)
        
        # Each edge only appears once (freq = 0.1), so none should be stable
        assert result.stability_score == 0.0, \
            f"Expected stability_score 0.0 when no edges stable, got {result.stability_score}"


class TestStableEdgeStatisticsProperties:
    """
    Property tests for stable edge statistics calculation.
    """

    @settings(max_examples=100)
    @given(
        window_results=window_results_dict_strategy(
            min_window_sizes=1,
            max_window_sizes=2,
            min_windows_per_size=5,
            max_windows_per_size=15,
            min_edges_per_window=1,
            max_edges_per_window=4,
        ),
    )
    def test_avg_strength_is_mean_of_strengths(self, window_results: dict):
        """
        Property: avg_strength should be the mean of all strength values for that edge.
        """
        total_windows = sum(len(results) for results in window_results.values())
        assume(total_windows >= 3)
        
        config = StabilityConfig(
            frequency_threshold=0.0,  # Accept all edges
            min_window_count=1,
        )
        analyzer = StabilityAnalyzer(config)
        
        result = analyzer.identify_stable_causality(window_results)
        
        # Collect strengths for each edge
        edge_strengths = {}
        for window_size, results in window_results.items():
            for window_result in results:
                for edge in window_result.edges:
                    edge_id = (edge.cause, edge.effect, edge.lag)
                    if edge_id not in edge_strengths:
                        edge_strengths[edge_id] = []
                    edge_strengths[edge_id].append(edge.strength)
        
        # Verify avg_strength for each stable edge
        for stable_edge in result.stable_edges:
            edge_id = (stable_edge.cause, stable_edge.effect, stable_edge.lag)
            if edge_id in edge_strengths:
                expected_avg = np.mean(edge_strengths[edge_id])
                assert abs(stable_edge.avg_strength - expected_avg) < 1e-10, \
                    f"Edge {edge_id} avg_strength {stable_edge.avg_strength} != expected {expected_avg}"

    @settings(max_examples=100)
    @given(
        window_results=window_results_dict_strategy(
            min_window_sizes=1,
            max_window_sizes=2,
            min_windows_per_size=5,
            max_windows_per_size=15,
            min_edges_per_window=1,
            max_edges_per_window=4,
        ),
    )
    def test_avg_p_value_is_mean_of_p_values(self, window_results: dict):
        """
        Property: avg_p_value should be the mean of all p_values for that edge.
        """
        total_windows = sum(len(results) for results in window_results.values())
        assume(total_windows >= 3)
        
        config = StabilityConfig(
            frequency_threshold=0.0,
            min_window_count=1,
        )
        analyzer = StabilityAnalyzer(config)
        
        result = analyzer.identify_stable_causality(window_results)
        
        # Collect p_values for each edge
        edge_p_values = {}
        for window_size, results in window_results.items():
            for window_result in results:
                for edge in window_result.edges:
                    edge_id = (edge.cause, edge.effect, edge.lag)
                    if edge_id not in edge_p_values:
                        edge_p_values[edge_id] = []
                    edge_p_values[edge_id].append(edge.p_value)
        
        # Verify avg_p_value for each stable edge
        for stable_edge in result.stable_edges:
            edge_id = (stable_edge.cause, stable_edge.effect, stable_edge.lag)
            if edge_id in edge_p_values:
                expected_avg = np.mean(edge_p_values[edge_id])
                assert abs(stable_edge.avg_p_value - expected_avg) < 1e-10, \
                    f"Edge {edge_id} avg_p_value {stable_edge.avg_p_value} != expected {expected_avg}"

    @settings(max_examples=100)
    @given(
        window_results=window_results_dict_strategy(
            min_window_sizes=1,
            max_window_sizes=2,
            min_windows_per_size=5,
            max_windows_per_size=15,
            min_edges_per_window=1,
            max_edges_per_window=4,
        ),
    )
    def test_window_count_matches_edge_occurrences(self, window_results: dict):
        """
        Property: window_count should equal the number of windows the edge appears in.
        """
        total_windows = sum(len(results) for results in window_results.values())
        assume(total_windows >= 3)
        
        config = StabilityConfig(
            frequency_threshold=0.0,
            min_window_count=1,
        )
        analyzer = StabilityAnalyzer(config)
        
        result = analyzer.identify_stable_causality(window_results)
        
        # Count occurrences for each edge
        edge_counts = {}
        for window_size, results in window_results.items():
            for window_result in results:
                for edge in window_result.edges:
                    edge_id = (edge.cause, edge.effect, edge.lag)
                    edge_counts[edge_id] = edge_counts.get(edge_id, 0) + 1
        
        # Verify window_count for each stable edge
        for stable_edge in result.stable_edges:
            edge_id = (stable_edge.cause, stable_edge.effect, stable_edge.lag)
            expected_count = edge_counts.get(edge_id, 0)
            assert stable_edge.window_count == expected_count, \
                f"Edge {edge_id} window_count {stable_edge.window_count} != expected {expected_count}"
