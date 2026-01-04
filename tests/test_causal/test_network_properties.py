"""
Property-based tests for the CausalNetworkBuilder module.

Uses Hypothesis for property-based testing with minimum 100 iterations.

Property 11: Causal Graph Consistency
Validates: Requirements 5.1

*For any* list of stable causal edges, the built NetworkX graph SHALL contain
exactly one directed edge for each unique (cause, effect) pair, with correct
lag, strength, and freq attributes.
"""

from __future__ import annotations

import pytest
import numpy as np
from hypothesis import given, settings, strategies as st, assume

from vbt_backtest.causal import (
    CausalNetworkBuilder,
    CausalNetworkConfig,
    StableCausalEdge,
)


# =============================================================================
# Hypothesis Strategies for Network Testing
# =============================================================================


@st.composite
def stable_edge_strategy(
    draw,
    var_names: list = None,
    max_lag: int = 5,
):
    """
    Generate a random StableCausalEdge.
    
    Args:
        draw: Hypothesis draw function
        var_names: List of variable names to use
        max_lag: Maximum lag value
        
    Returns:
        StableCausalEdge: A random stable causal edge
    """
    if var_names is None:
        var_names = ['var_0', 'var_1', 'var_2', 'var_3', 'var_4']
    
    cause = draw(st.sampled_from(var_names))
    effect = draw(st.sampled_from(var_names))
    lag = draw(st.integers(min_value=1, max_value=max_lag))
    occurrence_freq = draw(st.floats(min_value=0.8, max_value=1.0))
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
    min_edges: int = 1,
    max_edges: int = 10,
    var_names: list = None,
    max_lag: int = 5,
):
    """
    Generate a list of StableCausalEdge objects.
    
    Args:
        draw: Hypothesis draw function
        min_edges: Minimum number of edges
        max_edges: Maximum number of edges
        var_names: List of variable names
        max_lag: Maximum lag value
        
    Returns:
        List[StableCausalEdge]: List of stable causal edges
    """
    if var_names is None:
        var_names = ['var_0', 'var_1', 'var_2', 'var_3', 'var_4']
    
    n_edges = draw(st.integers(min_value=min_edges, max_value=max_edges))
    
    edges = []
    for _ in range(n_edges):
        edge = draw(stable_edge_strategy(var_names=var_names, max_lag=max_lag))
        edges.append(edge)
    
    return edges


class TestCausalGraphConsistencyProperties:
    """
    Property tests for causal graph consistency.
    
    Property 11: Causal Graph Consistency
    Validates: Requirements 5.1
    
    *For any* list of stable causal edges, the built NetworkX graph SHALL contain
    exactly one directed edge for each unique (cause, effect) pair, with correct
    lag, strength, and freq attributes.
    """

    @settings(max_examples=100, deadline=None)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_graph_contains_all_edges(self, stable_edges: list):
        """
        Feature: futures-causal-analysis, Property 11: Causal Graph Consistency
        Validates: Requirements 5.1
        
        *For any* list of stable causal edges, the built graph SHALL contain
        an edge for each (cause, effect) pair in the input.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        # Property: Each edge in input should exist in graph
        for edge in stable_edges:
            assert graph.has_edge(edge.cause, edge.effect), \
                f"Graph missing edge {edge.cause} -> {edge.effect}"

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_edge_attributes_correct(self, stable_edges: list):
        """
        Property: Edge attributes (lag, strength, freq) should match the last
        edge added for each (cause, effect) pair.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        # Build expected attributes (last edge wins for duplicates)
        expected_attrs = {}
        for edge in stable_edges:
            key = (edge.cause, edge.effect)
            expected_attrs[key] = {
                'lag': edge.lag,
                'strength': edge.avg_strength,
                'freq': edge.occurrence_freq,
            }
        
        # Verify attributes
        for (cause, effect), attrs in expected_attrs.items():
            edge_data = graph.get_edge_data(cause, effect)
            assert edge_data is not None, f"Edge {cause} -> {effect} not found"
            assert edge_data['lag'] == attrs['lag'], \
                f"Edge {cause} -> {effect} lag mismatch: {edge_data['lag']} != {attrs['lag']}"
            assert abs(edge_data['strength'] - attrs['strength']) < 1e-10, \
                f"Edge {cause} -> {effect} strength mismatch"
            assert abs(edge_data['freq'] - attrs['freq']) < 1e-10, \
                f"Edge {cause} -> {effect} freq mismatch"

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_node_count_correct(self, stable_edges: list):
        """
        Property: Graph should contain exactly the unique nodes from all edges.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        # Collect unique nodes
        expected_nodes = set()
        for edge in stable_edges:
            expected_nodes.add(edge.cause)
            expected_nodes.add(edge.effect)
        
        assert set(graph.nodes) == expected_nodes, \
            f"Node mismatch: {set(graph.nodes)} != {expected_nodes}"

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_edge_count_matches_unique_pairs(self, stable_edges: list):
        """
        Property: Graph edge count should equal unique (cause, effect) pairs.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        # Count unique (cause, effect) pairs
        unique_pairs = set((e.cause, e.effect) for e in stable_edges)
        
        assert len(graph.edges) == len(unique_pairs), \
            f"Edge count {len(graph.edges)} != unique pairs {len(unique_pairs)}"

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=0, max_edges=0),
    )
    def test_empty_edges_produces_empty_graph(self, stable_edges: list):
        """
        Property: Empty edge list should produce empty graph.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph([])
        
        assert len(graph.nodes) == 0, "Empty edges should produce empty graph"
        assert len(graph.edges) == 0, "Empty edges should produce no edges"

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_graph_is_directed(self, stable_edges: list):
        """
        Property: Built graph should be a directed graph (DiGraph).
        """
        import networkx as nx
        
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        assert isinstance(graph, nx.DiGraph), "Graph should be a DiGraph"


class TestVisualizationProperties:
    """
    Property tests for visualization functionality.
    """

    @settings(max_examples=50, deadline=None)  # Disable deadline for matplotlib
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=5),
    )
    def test_visualize_returns_base64_for_non_empty_graph(self, stable_edges: list):
        """
        Property: Visualize should return Base64 string for non-empty graph.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        result = builder.visualize(graph)
        
        # Should return a non-empty Base64 string
        assert result is not None, "Visualize should return Base64 for non-empty graph"
        assert isinstance(result, str), "Result should be a string"
        assert len(result) > 0, "Base64 string should not be empty"
        
        # Verify it's valid Base64
        import base64
        try:
            decoded = base64.b64decode(result)
            assert len(decoded) > 0, "Decoded content should not be empty"
        except Exception as e:
            pytest.fail(f"Invalid Base64 encoding: {e}")

    def test_visualize_returns_none_for_empty_graph(self):
        """
        Property: Visualize should return None for empty graph.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph([])
        
        result = builder.visualize(graph)
        
        assert result is None, "Visualize should return None for empty graph"

    def test_visualize_returns_none_for_none_graph(self):
        """
        Property: Visualize should return None when graph is None.
        """
        builder = CausalNetworkBuilder()
        
        result = builder.visualize(None)
        
        assert result is None, "Visualize should return None for None graph"


class TestGraphStatisticsProperties:
    """
    Property tests for graph statistics calculation.
    """

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_statistics_node_count_correct(self, stable_edges: list):
        """
        Property: Statistics node_count should match graph node count.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        stats = builder.get_graph_statistics(graph)
        
        assert stats['node_count'] == len(graph.nodes), \
            f"Stats node_count {stats['node_count']} != graph nodes {len(graph.nodes)}"

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_statistics_edge_count_correct(self, stable_edges: list):
        """
        Property: Statistics edge_count should match graph edge count.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        stats = builder.get_graph_statistics(graph)
        
        assert stats['edge_count'] == len(graph.edges), \
            f"Stats edge_count {stats['edge_count']} != graph edges {len(graph.edges)}"

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_statistics_avg_strength_in_range(self, stable_edges: list):
        """
        Property: Average strength should be between 0 and 1 (absolute value).
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        stats = builder.get_graph_statistics(graph)
        
        assert 0.0 <= stats['avg_strength'] <= 1.0, \
            f"Average strength {stats['avg_strength']} out of range [0, 1]"

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_statistics_density_non_negative(self, stable_edges: list):
        """
        Property: Graph density should be non-negative.
        Note: For directed graphs with self-loops, density can exceed 1.0
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        stats = builder.get_graph_statistics(graph)
        
        assert stats['density'] >= 0.0, \
            f"Density {stats['density']} should be non-negative"

    def test_statistics_for_empty_graph(self):
        """
        Property: Statistics for empty graph should have zero values.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph([])
        
        stats = builder.get_graph_statistics(graph)
        
        assert stats['node_count'] == 0
        assert stats['edge_count'] == 0
        assert stats['avg_strength'] == 0.0
        assert stats['avg_lag'] == 0.0
        assert stats['density'] == 0.0


class TestEdgeFilteringProperties:
    """
    Property tests for edge filtering functionality.
    """

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
        min_strength=st.floats(min_value=0.0, max_value=0.5),
    )
    def test_filtered_edges_meet_threshold(
        self,
        stable_edges: list,
        min_strength: float,
    ):
        """
        Property: All filtered edges should have |strength| >= min_strength.
        """
        builder = CausalNetworkBuilder()
        
        filtered = builder.filter_edges_by_strength(stable_edges, min_strength)
        
        for edge in filtered:
            assert abs(edge.avg_strength) >= min_strength, \
                f"Edge strength {edge.avg_strength} < threshold {min_strength}"

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
        min_strength=st.floats(min_value=0.0, max_value=0.5),
    )
    def test_filtered_edges_subset_of_original(
        self,
        stable_edges: list,
        min_strength: float,
    ):
        """
        Property: Filtered edges should be a subset of original edges.
        """
        builder = CausalNetworkBuilder()
        
        filtered = builder.filter_edges_by_strength(stable_edges, min_strength)
        
        # All filtered edges should be in original
        for edge in filtered:
            assert edge in stable_edges, "Filtered edge not in original list"

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_zero_threshold_returns_all_edges(self, stable_edges: list):
        """
        Property: Zero threshold should return all edges.
        """
        builder = CausalNetworkBuilder()
        
        filtered = builder.filter_edges_by_strength(stable_edges, 0.0)
        
        assert len(filtered) == len(stable_edges), \
            "Zero threshold should return all edges"


class TestTargetEdgesProperties:
    """
    Property tests for getting edges to target node.
    """

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_edges_to_target_have_correct_target(self, stable_edges: list):
        """
        Property: All edges returned should have the specified target.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        # Pick a target from the edges
        if stable_edges:
            target = stable_edges[0].effect
            
            edges_to_target = builder.get_edges_to_target(graph, target)
            
            for (u, v, d) in edges_to_target:
                assert v == target, f"Edge target {v} != expected {target}"

    @settings(max_examples=100)
    @given(
        stable_edges=stable_edges_list_strategy(min_edges=1, max_edges=10),
    )
    def test_edges_to_nonexistent_target_empty(self, stable_edges: list):
        """
        Property: Edges to non-existent target should be empty.
        """
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        
        edges_to_target = builder.get_edges_to_target(graph, "nonexistent_var")
        
        assert len(edges_to_target) == 0, \
            "Edges to non-existent target should be empty"
