"""
Property-based tests for the CausalReportGenerator module.

Uses Hypothesis for property-based testing with minimum 100 iterations.

Property 15: Report Content Completeness
Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5
"""

from __future__ import annotations

import pytest
import numpy as np
from hypothesis import given, settings, strategies as st, assume
from typing import List, Dict, Any

from vbt_backtest.causal import (
    CausalReport,
    TradingSuggestion,
    StableCausalEdge,
    StabilityResult,
    AlphaFactorResult,
)
from vbt_backtest.causal.report import CausalReportGenerator
from vbt_backtest.causal.network import CausalNetworkBuilder


# =============================================================================
# Hypothesis Strategies for Report Testing
# =============================================================================


@st.composite
def stable_edge_strategy(
    draw,
    var_names: List[str] = None,
    max_lag: int = 5,
):
    """
    Generate a random StableCausalEdge.
    """
    if var_names is None:
        var_names = ['var_0', 'var_1', 'var_2', 'var_3', 'close_return']
    
    cause = draw(st.sampled_from(var_names))
    effect = draw(st.sampled_from(var_names))
    lag = draw(st.integers(min_value=1, max_value=max_lag))
    occurrence_freq = draw(st.floats(min_value=0.5, max_value=1.0))
    avg_strength = draw(st.floats(min_value=-0.9, max_value=0.9, allow_nan=False))
    strength_std = draw(st.floats(min_value=0.0, max_value=0.3, allow_nan=False))
    avg_p_value = draw(st.floats(min_value=0.001, max_value=0.049, allow_nan=False))
    p_value_std = draw(st.floats(min_value=0.0, max_value=0.02, allow_nan=False))
    window_count = draw(st.integers(min_value=3, max_value=20))
    
    return StableCausalEdge(
        cause=cause,
        effect=effect,
        lag=lag,
        occurrence_freq=occurrence_freq,
        avg_strength=avg_strength,
        strength_std=strength_std,
        avg_p_value=avg_p_value,
        p_value_std=p_value_std,
        window_count=window_count,
    )


@st.composite
def stable_edges_list_strategy(
    draw,
    min_edges: int = 0,
    max_edges: int = 10,
    target_variable: str = 'close_return',
    include_target_edges: bool = True,
):
    """
    Generate a list of StableCausalEdges.
    """
    var_names = ['var_0', 'var_1', 'var_2', 'var_3', target_variable]
    n_edges = draw(st.integers(min_value=min_edges, max_value=max_edges))
    
    edges = []
    for _ in range(n_edges):
        edge = draw(stable_edge_strategy(var_names=var_names))
        edges.append(edge)
    
    # Ensure at least one edge points to target if requested
    if include_target_edges and n_edges > 0:
        # Modify first edge to point to target
        first_edge = edges[0]
        edges[0] = StableCausalEdge(
            cause=first_edge.cause if first_edge.cause != target_variable else 'var_0',
            effect=target_variable,
            lag=first_edge.lag,
            occurrence_freq=first_edge.occurrence_freq,
            avg_strength=first_edge.avg_strength,
            strength_std=first_edge.strength_std,
            avg_p_value=first_edge.avg_p_value,
            p_value_std=first_edge.p_value_std,
            window_count=first_edge.window_count,
        )
    
    return edges


@st.composite
def stability_result_strategy(
    draw,
    min_edges: int = 0,
    max_edges: int = 10,
    target_variable: str = 'close_return',
):
    """
    Generate a StabilityResult.
    """
    stable_edges = draw(stable_edges_list_strategy(
        min_edges=min_edges,
        max_edges=max_edges,
        target_variable=target_variable,
    ))
    
    all_edges_count = draw(st.integers(min_value=len(stable_edges), max_value=len(stable_edges) * 3 + 10))
    stable_edges_count = len(stable_edges)
    
    # Calculate stability score
    unique_edges = len(set((e.cause, e.effect, e.lag) for e in stable_edges))
    if unique_edges > 0:
        # Assume some unstable edges exist
        total_unique = draw(st.integers(min_value=unique_edges, max_value=unique_edges + 5))
        stability_score = unique_edges / total_unique if total_unique > 0 else 0.0
    else:
        stability_score = 0.0
    
    # Build edge frequency map
    edge_frequency_map = {}
    for edge in stable_edges:
        edge_id = (edge.cause, edge.effect, edge.lag)
        edge_frequency_map[edge_id] = edge.occurrence_freq
    
    return StabilityResult(
        stable_edges=stable_edges,
        all_edges_count=all_edges_count,
        stable_edges_count=stable_edges_count,
        stability_score=stability_score,
        edge_frequency_map=edge_frequency_map,
    )


@st.composite
def alpha_factor_result_strategy(
    draw,
    n_samples: int = 100,
    target_variable: str = 'close_return',
):
    """
    Generate an AlphaFactorResult.
    """
    # Generate factor values (standardized)
    factor_values = np.random.randn(n_samples)
    factor_values = (factor_values - factor_values.mean()) / factor_values.std()
    
    # Generate weights
    n_factors = draw(st.integers(min_value=1, max_value=5))
    weights = {}
    total = 0.0
    for i in range(n_factors):
        w = draw(st.floats(min_value=0.1, max_value=1.0))
        weights[f'var_{i}'] = w
        total += w
    
    # Normalize weights
    weights = {k: v / total for k, v in weights.items()}
    
    # Generate contributing edges
    contributing_edges = []
    for cause in weights.keys():
        contributing_edges.append(StableCausalEdge(
            cause=cause,
            effect=target_variable,
            lag=draw(st.integers(min_value=1, max_value=5)),
            occurrence_freq=draw(st.floats(min_value=0.8, max_value=1.0)),
            avg_strength=draw(st.floats(min_value=0.1, max_value=0.9)),
            strength_std=0.1,
            avg_p_value=0.01,
            p_value_std=0.005,
            window_count=10,
        ))
    
    correlation = draw(st.floats(min_value=-0.5, max_value=0.5, allow_nan=False))
    
    return AlphaFactorResult(
        factor_values=factor_values,
        weights=weights,
        contributing_edges=contributing_edges,
        correlation_with_target=correlation,
    )


# =============================================================================
# Property Tests for Report Content Completeness
# =============================================================================


class TestReportContentCompletenessProperties:
    """
    Property tests for report content completeness.
    
    Property 15: Report Content Completeness
    Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5
    
    *For any* generated CausalReport, the report SHALL contain all required fields:
    causal_graph, stable_edges, stability_score, edge_count, lag_structure,
    and the Markdown export SHALL include all stable edges in tabular format.
    """

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=1, max_edges=8),
        data_period=st.sampled_from(['1min', '5min', '15min', '30min', '1h', 'daily']),
        target_variable=st.just('close_return'),
    )
    def test_report_contains_all_required_fields(
        self,
        stability_result: StabilityResult,
        data_period: str,
        target_variable: str,
    ):
        """
        Feature: futures-causal-analysis, Property 15: Report Content Completeness
        Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5
        
        *For any* generated CausalReport, the report SHALL contain all required fields.
        """
        # Build causal graph
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        # Generate report
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            data_period=data_period,
            target_variable=target_variable,
        )
        
        # Property: Report contains causal_graph (Requirement 7.2)
        assert report.causal_graph is not None, "Report must contain causal_graph"
        
        # Property: Report contains stable_edges
        assert report.stable_edges is not None, "Report must contain stable_edges"
        assert len(report.stable_edges) == len(stability_result.stable_edges), \
            "Report stable_edges count must match input"
        
        # Property: Report contains stability_score (Requirement 7.5)
        assert report.stability_score is not None, "Report must contain stability_score"
        assert 0.0 <= report.stability_score <= 1.0, \
            f"Stability score {report.stability_score} must be between 0 and 1"
        
        # Property: Report contains edge_count
        assert report.edge_count is not None, "Report must contain edge_count"
        assert report.edge_count == len(stability_result.stable_edges), \
            "Report edge_count must match stable_edges count"
        
        # Property: Report contains lag_structure (Requirement 7.4)
        assert report.lag_structure is not None, "Report must contain lag_structure"
        
        # Property: Report contains data_period
        assert report.data_period == data_period, \
            f"Report data_period {report.data_period} must match input {data_period}"
        
        # Property: Report contains target_variable
        assert report.target_variable == target_variable, \
            f"Report target_variable {report.target_variable} must match input {target_variable}"
        
        # Property: Report contains created_at timestamp
        assert report.created_at is not None, "Report must contain created_at timestamp"

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=1, max_edges=8),
        target_variable=st.just('close_return'),
    )
    def test_lag_structure_contains_target_edges(
        self,
        stability_result: StabilityResult,
        target_variable: str,
    ):
        """
        Property: lag_structure should contain entries for all edges pointing to target.
        Validates: Requirement 7.4
        """
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            target_variable=target_variable,
        )
        
        # Get edges pointing to target
        target_edges = [e for e in stability_result.stable_edges if e.effect == target_variable]
        
        # Property: Each cause variable pointing to target should be in lag_structure
        for edge in target_edges:
            assert edge.cause in report.lag_structure, \
                f"Cause {edge.cause} should be in lag_structure"
            assert edge.lag in report.lag_structure[edge.cause], \
                f"Lag {edge.lag} should be in lag_structure[{edge.cause}]"

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=1, max_edges=8),
    )
    def test_markdown_export_contains_all_stable_edges(
        self,
        stability_result: StabilityResult,
    ):
        """
        Property: Markdown export should include all stable edges in tabular format.
        Validates: Requirements 7.8, 7.9
        """
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            target_variable='close_return',
        )
        
        markdown = report.to_markdown()
        
        # Property: Markdown should contain table header for stable edges
        if stability_result.stable_edges:
            assert "| 原因变量 | 结果变量 | 滞后阶数 | 因果强度 | 出现频率 |" in markdown, \
                "Markdown should contain stable edges table header"
            
            # Property: Each stable edge should appear in the markdown
            for edge in stability_result.stable_edges:
                assert edge.cause in markdown, \
                    f"Edge cause {edge.cause} should appear in markdown"
                assert edge.effect in markdown, \
                    f"Edge effect {edge.effect} should appear in markdown"

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=1, max_edges=8),
    )
    def test_markdown_contains_stability_metrics(
        self,
        stability_result: StabilityResult,
    ):
        """
        Property: Markdown should contain stability score and edge count.
        Validates: Requirement 7.5
        """
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            target_variable='close_return',
        )
        
        markdown = report.to_markdown()
        
        # Property: Markdown should contain stability score
        assert "稳定性得分" in markdown, "Markdown should contain stability score label"
        
        # Property: Markdown should contain edge count
        assert "稳定因果边数量" in markdown, "Markdown should contain edge count label"

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=0, max_edges=0),
    )
    def test_empty_edges_handled_gracefully(
        self,
        stability_result: StabilityResult,
    ):
        """
        Property: Report generation should handle empty stable edges gracefully.
        """
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            target_variable='close_return',
        )
        
        # Property: Report should still be valid
        assert report is not None
        assert report.edge_count == 0
        assert len(report.stable_edges) == 0
        
        # Property: Markdown should indicate no stable edges
        markdown = report.to_markdown()
        assert "未发现稳定因果关系" in markdown, \
            "Markdown should indicate no stable edges found"


class TestTradingSuggestionProperties:
    """
    Property tests for trading suggestion generation.
    
    Validates: Requirements 7.6, 7.7
    """

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=1, max_edges=8),
    )
    def test_trading_suggestions_generated(
        self,
        stability_result: StabilityResult,
    ):
        """
        Property: Report should contain trading suggestions when stable edges exist.
        Validates: Requirement 7.6
        """
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            target_variable='close_return',
        )
        
        # Property: Trading suggestions should be generated
        assert report.trading_suggestions is not None, \
            "Report should contain trading_suggestions"
        assert len(report.trading_suggestions) >= 1, \
            "Report should have at least one trading suggestion"

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=1, max_edges=8),
    )
    def test_trading_suggestion_fields_valid(
        self,
        stability_result: StabilityResult,
    ):
        """
        Property: Each trading suggestion should have valid fields.
        """
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            target_variable='close_return',
        )
        
        for suggestion in report.trading_suggestions:
            # Property: signal_type should be valid
            assert suggestion.signal_type in ['long', 'short', 'neutral'], \
                f"Invalid signal_type: {suggestion.signal_type}"
            
            # Property: confidence should be between 0 and 1
            assert 0.0 <= suggestion.confidence <= 1.0, \
                f"Confidence {suggestion.confidence} out of bounds"
            
            # Property: reasoning should not be empty
            assert suggestion.reasoning, "Reasoning should not be empty"
            
            # Property: key_factors should be a list
            assert isinstance(suggestion.key_factors, list), \
                "key_factors should be a list"

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=1, max_edges=8),
    )
    def test_markdown_contains_trading_suggestions(
        self,
        stability_result: StabilityResult,
    ):
        """
        Property: Markdown should contain trading suggestions section.
        """
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            target_variable='close_return',
        )
        
        markdown = report.to_markdown()
        
        # Property: Markdown should contain trading suggestions section
        assert "## 交易建议" in markdown, \
            "Markdown should contain trading suggestions section"


class TestReportGraphIntegrationProperties:
    """
    Property tests for causal graph integration in reports.
    
    Validates: Requirement 7.2
    """

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=1, max_edges=8),
    )
    def test_graph_base64_included_when_provided(
        self,
        stability_result: StabilityResult,
    ):
        """
        Property: When graph_base64 is provided, it should be included in report.
        Validates: Requirement 7.9
        """
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        # Generate base64 image
        graph_base64 = network_builder.visualize(causal_graph)
        
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            graph_base64=graph_base64,
            target_variable='close_return',
        )
        
        # Property: graph_base64 should be in report
        if graph_base64:
            assert report.graph_base64 == graph_base64, \
                "Report should contain the provided graph_base64"
            
            # Property: Markdown should contain the base64 image
            markdown = report.to_markdown()
            assert "data:image/png;base64," in markdown, \
                "Markdown should contain base64 image"

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=1, max_edges=8),
    )
    def test_causal_graph_node_count_matches_edges(
        self,
        stability_result: StabilityResult,
    ):
        """
        Property: Causal graph should contain nodes for all variables in stable edges.
        """
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            target_variable='close_return',
        )
        
        # Get all unique variables from stable edges
        variables = set()
        for edge in stability_result.stable_edges:
            variables.add(edge.cause)
            variables.add(edge.effect)
        
        # Property: Graph should contain all variables as nodes
        if stability_result.stable_edges:
            graph_nodes = set(report.causal_graph.nodes())
            assert variables == graph_nodes, \
                f"Graph nodes {graph_nodes} should match edge variables {variables}"


class TestReportToDictProperties:
    """
    Property tests for report serialization.
    """

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=1, max_edges=8),
    )
    def test_to_dict_contains_all_fields(
        self,
        stability_result: StabilityResult,
    ):
        """
        Property: to_dict() should contain all essential fields.
        """
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            target_variable='close_return',
            data_period='5min',
        )
        
        report_dict = report.to_dict()
        
        # Property: Dict should contain all required keys
        required_keys = [
            'created_at',
            'data_period',
            'target_variable',
            'stability_score',
            'edge_count',
            'stable_edges',
            'trading_suggestions',
        ]
        
        for key in required_keys:
            assert key in report_dict, f"to_dict() should contain '{key}'"

    @settings(max_examples=100, deadline=None)
    @given(
        stability_result=stability_result_strategy(min_edges=1, max_edges=8),
    )
    def test_to_dict_stable_edges_serialized(
        self,
        stability_result: StabilityResult,
    ):
        """
        Property: stable_edges in to_dict() should be properly serialized.
        """
        network_builder = CausalNetworkBuilder()
        causal_graph = network_builder.build_graph(stability_result.stable_edges)
        
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            stability_result=stability_result,
            target_variable='close_return',
        )
        
        report_dict = report.to_dict()
        
        # Property: stable_edges should be a list of dicts
        assert isinstance(report_dict['stable_edges'], list)
        assert len(report_dict['stable_edges']) == len(stability_result.stable_edges)
        
        # Property: Each edge dict should have required fields
        for edge_dict in report_dict['stable_edges']:
            assert 'cause' in edge_dict
            assert 'effect' in edge_dict
            assert 'lag' in edge_dict
            assert 'avg_strength' in edge_dict
            assert 'occurrence_freq' in edge_dict
