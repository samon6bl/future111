"""
Property-Based Tests for Alpha Factor Generator

Tests for the AlphaFactorGenerator class, validating:
- Property 12: Alpha Factor Weight Normalization (Requirements 6.2)
- Property 13: Alpha Factor Standardization (Requirements 6.4, 6.5)
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

from vbt_backtest.causal import (
    AlphaFactorGenerator,
    StableCausalEdge,
    AlphaFactorResult,
)


# =============================================================================
# Hypothesis Strategies for Alpha Factor Testing
# =============================================================================


@st.composite
def stable_edge_for_alpha_strategy(
    draw,
    cause_names: list = None,
    target_col: str = "target",
    max_lag: int = 5,
):
    """
    Generate a StableCausalEdge pointing to target variable.
    
    Args:
        draw: Hypothesis draw function
        cause_names: List of possible cause variable names
        target_col: Target variable name
        max_lag: Maximum lag value
        
    Returns:
        StableCausalEdge: A stable causal edge pointing to target
    """
    if cause_names is None:
        cause_names = ['var_0', 'var_1', 'var_2', 'var_3']
    
    cause = draw(st.sampled_from(cause_names))
    lag = draw(st.integers(min_value=1, max_value=max_lag))
    # Use non-zero strength to ensure meaningful weights
    strength = draw(st.floats(min_value=0.1, max_value=0.9, allow_nan=False))
    # Randomly make some negative
    if draw(st.booleans()):
        strength = -strength
    occurrence_freq = draw(st.floats(min_value=0.8, max_value=1.0, allow_nan=False))
    avg_p_value = draw(st.floats(min_value=0.001, max_value=0.049, allow_nan=False))
    window_count = draw(st.integers(min_value=3, max_value=20))
    
    return StableCausalEdge(
        cause=cause,
        effect=target_col,
        lag=lag,
        occurrence_freq=occurrence_freq,
        avg_strength=strength,
        strength_std=abs(strength) * 0.1,
        avg_p_value=avg_p_value,
        p_value_std=avg_p_value * 0.1,
        window_count=window_count,
    )


@st.composite
def alpha_test_data_strategy(
    draw,
    min_rows: int = 100,
    max_rows: int = 300,
    n_cause_vars: int = 4,
    target_col: str = "target",
):
    """
    Generate test data for alpha factor generation.
    
    Args:
        draw: Hypothesis draw function
        min_rows: Minimum number of rows
        max_rows: Maximum number of rows
        n_cause_vars: Number of cause variables
        target_col: Target variable name
        
    Returns:
        Dict with 'data', 'stable_edges', 'target_col', 'cause_names'
    """
    n_rows = draw(st.integers(min_value=min_rows, max_value=max_rows))
    
    # Generate cause variable names
    cause_names = [f'var_{i}' for i in range(n_cause_vars)]
    
    # Generate data for each cause variable
    data = {}
    for name in cause_names:
        # Generate random time series
        noise_scale = draw(st.floats(min_value=0.5, max_value=2.0))
        values = [0.0]
        for _ in range(n_rows - 1):
            values.append(values[-1] * 0.9 + np.random.normal(0, noise_scale))
        data[name] = values
    
    # Generate target variable
    target_noise = draw(st.floats(min_value=0.5, max_value=2.0))
    target_values = [np.random.normal(0, target_noise) for _ in range(n_rows)]
    data[target_col] = target_values
    
    df = pd.DataFrame(data)
    
    # Generate stable edges pointing to target
    n_edges = draw(st.integers(min_value=1, max_value=min(n_cause_vars, 3)))
    selected_causes = draw(st.lists(
        st.sampled_from(cause_names),
        min_size=n_edges,
        max_size=n_edges,
        unique=True,
    ))
    
    stable_edges = []
    for cause in selected_causes:
        edge = draw(stable_edge_for_alpha_strategy(
            cause_names=[cause],
            target_col=target_col,
        ))
        stable_edges.append(edge)
    
    return {
        'data': df,
        'stable_edges': stable_edges,
        'target_col': target_col,
        'cause_names': cause_names,
    }


@st.composite
def multiple_edges_same_cause_strategy(
    draw,
    min_rows: int = 100,
    max_rows: int = 200,
    target_col: str = "target",
):
    """
    Generate test data with multiple edges from the same cause variable.
    
    This tests the edge case where one cause variable has multiple
    causal edges to the target with different lags.
    """
    n_rows = draw(st.integers(min_value=min_rows, max_value=max_rows))
    
    cause_name = 'var_0'
    
    # Generate data
    data = {}
    noise_scale = draw(st.floats(min_value=0.5, max_value=2.0))
    values = [0.0]
    for _ in range(n_rows - 1):
        values.append(values[-1] * 0.9 + np.random.normal(0, noise_scale))
    data[cause_name] = values
    
    # Generate target
    target_values = [np.random.normal(0, 1.0) for _ in range(n_rows)]
    data[target_col] = target_values
    
    df = pd.DataFrame(data)
    
    # Generate multiple edges from same cause with different lags
    n_edges = draw(st.integers(min_value=2, max_value=4))
    lags = draw(st.lists(
        st.integers(min_value=1, max_value=5),
        min_size=n_edges,
        max_size=n_edges,
        unique=True,
    ))
    
    stable_edges = []
    for lag in lags:
        strength = draw(st.floats(min_value=0.1, max_value=0.9, allow_nan=False))
        if draw(st.booleans()):
            strength = -strength
        
        stable_edges.append(StableCausalEdge(
            cause=cause_name,
            effect=target_col,
            lag=lag,
            occurrence_freq=0.9,
            avg_strength=strength,
            strength_std=0.05,
            avg_p_value=0.01,
            p_value_std=0.005,
            window_count=10,
        ))
    
    return {
        'data': df,
        'stable_edges': stable_edges,
        'target_col': target_col,
    }


# =============================================================================
# Property 12: Alpha Factor Weight Normalization
# Validates: Requirements 6.2
# =============================================================================


class TestAlphaFactorWeightNormalization:
    """
    Property 12: Alpha Factor Weight Normalization
    
    *For any* set of stable causal edges pointing to a target variable,
    the computed weights should sum to 1.0 (normalized).
    
    **Validates: Requirements 6.2**
    """
    
    @given(test_data=alpha_test_data_strategy())
    @settings(max_examples=100, deadline=None)
    def test_weights_sum_to_one(self, test_data):
        """
        Property: For any set of target edges, weights sum to 1.0
        
        **Feature: futures-causal-analysis, Property 12: Alpha Factor Weight Normalization**
        **Validates: Requirements 6.2**
        """
        data = test_data['data']
        stable_edges = test_data['stable_edges']
        target_col = test_data['target_col']
        
        # Skip if no edges
        assume(len(stable_edges) > 0)
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, target_col)
        
        # Should produce a result since we have edges pointing to target
        assert result is not None, "Should produce result when edges exist"
        
        # Weights should sum to 1.0
        weight_sum = sum(result.weights.values())
        assert abs(weight_sum - 1.0) < 1e-10, (
            f"Weights should sum to 1.0, got {weight_sum}"
        )
    
    @given(test_data=alpha_test_data_strategy())
    @settings(max_examples=100, deadline=None)
    def test_weights_are_non_negative(self, test_data):
        """
        Property: All weights should be non-negative
        
        **Feature: futures-causal-analysis, Property 12: Alpha Factor Weight Normalization**
        **Validates: Requirements 6.2**
        """
        data = test_data['data']
        stable_edges = test_data['stable_edges']
        target_col = test_data['target_col']
        
        assume(len(stable_edges) > 0)
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, target_col)
        
        assert result is not None
        
        # All weights should be non-negative (using absolute strength)
        for cause, weight in result.weights.items():
            assert weight >= 0, f"Weight for {cause} should be non-negative, got {weight}"
    
    @given(test_data=multiple_edges_same_cause_strategy())
    @settings(max_examples=100, deadline=None)
    def test_weights_sum_to_one_with_multiple_edges_same_cause(self, test_data):
        """
        Property: Weights sum to 1.0 even with multiple edges from same cause
        
        **Feature: futures-causal-analysis, Property 12: Alpha Factor Weight Normalization**
        **Validates: Requirements 6.2**
        """
        data = test_data['data']
        stable_edges = test_data['stable_edges']
        target_col = test_data['target_col']
        
        assume(len(stable_edges) > 0)
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, target_col)
        
        assert result is not None
        
        # Weights should still sum to 1.0
        weight_sum = sum(result.weights.values())
        assert abs(weight_sum - 1.0) < 1e-10, (
            f"Weights should sum to 1.0 with multiple edges from same cause, got {weight_sum}"
        )


# =============================================================================
# Property 13: Alpha Factor Standardization
# Validates: Requirements 6.4, 6.5
# =============================================================================


class TestAlphaFactorStandardization:
    """
    Property 13: Alpha Factor Standardization
    
    *For any* generated alpha factor, the factor values should be
    standardized to zero mean and unit variance.
    
    **Validates: Requirements 6.4, 6.5**
    """
    
    @given(test_data=alpha_test_data_strategy(min_rows=100, max_rows=300))
    @settings(max_examples=100, deadline=None)
    def test_alpha_factor_zero_mean(self, test_data):
        """
        Property: Alpha factor should have approximately zero mean
        
        **Feature: futures-causal-analysis, Property 13: Alpha Factor Standardization**
        **Validates: Requirements 6.4, 6.5**
        """
        data = test_data['data']
        stable_edges = test_data['stable_edges']
        target_col = test_data['target_col']
        
        assume(len(stable_edges) > 0)
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, target_col)
        
        assert result is not None
        
        # Calculate mean (ignoring NaN)
        factor_mean = np.nanmean(result.factor_values)
        
        # Mean should be approximately zero
        assert abs(factor_mean) < 1e-10, (
            f"Alpha factor mean should be ~0, got {factor_mean}"
        )
    
    @given(test_data=alpha_test_data_strategy(min_rows=100, max_rows=300))
    @settings(max_examples=100, deadline=None)
    def test_alpha_factor_unit_variance(self, test_data):
        """
        Property: Alpha factor should have approximately unit variance
        
        **Feature: futures-causal-analysis, Property 13: Alpha Factor Standardization**
        **Validates: Requirements 6.4, 6.5**
        """
        data = test_data['data']
        stable_edges = test_data['stable_edges']
        target_col = test_data['target_col']
        
        assume(len(stable_edges) > 0)
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, target_col)
        
        assert result is not None
        
        # Calculate standard deviation (ignoring NaN)
        factor_std = np.nanstd(result.factor_values)
        
        # Check if all values are the same (std would be 0)
        # In this case, the standardization returns zeros
        if np.all(result.factor_values == 0):
            # This is acceptable - when input has no variance
            return
        
        # Standard deviation should be approximately 1
        assert abs(factor_std - 1.0) < 1e-10, (
            f"Alpha factor std should be ~1, got {factor_std}"
        )
    
    @given(test_data=alpha_test_data_strategy(min_rows=100, max_rows=300))
    @settings(max_examples=100, deadline=None)
    def test_alpha_factor_length_matches_data(self, test_data):
        """
        Property: Alpha factor length should match input data length
        
        **Feature: futures-causal-analysis, Property 13: Alpha Factor Standardization**
        **Validates: Requirements 6.4, 6.5**
        """
        data = test_data['data']
        stable_edges = test_data['stable_edges']
        target_col = test_data['target_col']
        
        assume(len(stable_edges) > 0)
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, target_col)
        
        assert result is not None
        
        # Factor length should match data length
        assert len(result.factor_values) == len(data), (
            f"Factor length {len(result.factor_values)} should match data length {len(data)}"
        )
    
    @given(test_data=alpha_test_data_strategy(min_rows=100, max_rows=300))
    @settings(max_examples=100, deadline=None)
    def test_alpha_factor_no_nan_or_inf(self, test_data):
        """
        Property: Alpha factor should not contain NaN or Inf values
        
        **Feature: futures-causal-analysis, Property 13: Alpha Factor Standardization**
        **Validates: Requirements 6.4, 6.5**
        """
        data = test_data['data']
        stable_edges = test_data['stable_edges']
        target_col = test_data['target_col']
        
        assume(len(stable_edges) > 0)
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, target_col)
        
        assert result is not None
        
        # Should not contain NaN
        assert not np.any(np.isnan(result.factor_values)), (
            "Alpha factor should not contain NaN values"
        )
        
        # Should not contain Inf
        assert not np.any(np.isinf(result.factor_values)), (
            "Alpha factor should not contain Inf values"
        )


# =============================================================================
# Additional Edge Case Tests
# =============================================================================


class TestAlphaFactorEdgeCases:
    """
    Edge case tests for AlphaFactorGenerator.
    """
    
    def test_no_target_edges_returns_none(self):
        """
        When no edges point to target, should return None.
        
        **Validates: Requirements 6.6**
        """
        # Create data
        data = pd.DataFrame({
            'var_0': np.random.randn(100),
            'var_1': np.random.randn(100),
            'target': np.random.randn(100),
        })
        
        # Create edges that don't point to target
        stable_edges = [
            StableCausalEdge(
                cause='var_0',
                effect='var_1',  # Not target
                lag=1,
                occurrence_freq=0.9,
                avg_strength=0.5,
                strength_std=0.05,
                avg_p_value=0.01,
                p_value_std=0.005,
                window_count=10,
            )
        ]
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, 'target')
        
        assert result is None, "Should return None when no edges point to target"
    
    def test_empty_edges_returns_none(self):
        """
        When edge list is empty, should return None.
        """
        data = pd.DataFrame({
            'var_0': np.random.randn(100),
            'target': np.random.randn(100),
        })
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, [], 'target')
        
        assert result is None, "Should return None when edge list is empty"
    
    def test_missing_cause_column_handled(self):
        """
        When cause column is missing from data, should handle gracefully.
        """
        # Create data without var_0
        data = pd.DataFrame({
            'var_1': np.random.randn(100),
            'target': np.random.randn(100),
        })
        
        # Create edge referencing missing column
        stable_edges = [
            StableCausalEdge(
                cause='var_0',  # Missing from data
                effect='target',
                lag=1,
                occurrence_freq=0.9,
                avg_strength=0.5,
                strength_std=0.05,
                avg_p_value=0.01,
                p_value_std=0.005,
                window_count=10,
            )
        ]
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, 'target')
        
        # Should still produce a result (with zeros for missing columns)
        assert result is not None
        # All values should be zero since the only cause is missing
        assert np.allclose(result.factor_values, 0), (
            "Factor should be all zeros when cause column is missing"
        )
    
    def test_zero_strength_edges_handled(self):
        """
        When all edges have zero strength, should use uniform weights.
        """
        data = pd.DataFrame({
            'var_0': np.random.randn(100),
            'var_1': np.random.randn(100),
            'target': np.random.randn(100),
        })
        
        stable_edges = [
            StableCausalEdge(
                cause='var_0',
                effect='target',
                lag=1,
                occurrence_freq=0.9,
                avg_strength=0.0,  # Zero strength
                strength_std=0.0,
                avg_p_value=0.01,
                p_value_std=0.005,
                window_count=10,
            ),
            StableCausalEdge(
                cause='var_1',
                effect='target',
                lag=2,
                occurrence_freq=0.9,
                avg_strength=0.0,  # Zero strength
                strength_std=0.0,
                avg_p_value=0.01,
                p_value_std=0.005,
                window_count=10,
            ),
        ]
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, 'target')
        
        assert result is not None
        # With zero strengths, should use uniform weights
        assert abs(sum(result.weights.values()) - 1.0) < 1e-10
        # Each weight should be 0.5 (uniform)
        for weight in result.weights.values():
            assert abs(weight - 0.5) < 1e-10
    
    def test_contributing_edges_tracked(self):
        """
        Contributing edges should be tracked in result.
        """
        data = pd.DataFrame({
            'var_0': np.random.randn(100),
            'var_1': np.random.randn(100),
            'target': np.random.randn(100),
        })
        
        stable_edges = [
            StableCausalEdge(
                cause='var_0',
                effect='target',
                lag=1,
                occurrence_freq=0.9,
                avg_strength=0.5,
                strength_std=0.05,
                avg_p_value=0.01,
                p_value_std=0.005,
                window_count=10,
            ),
            StableCausalEdge(
                cause='var_1',
                effect='other',  # Not target
                lag=2,
                occurrence_freq=0.9,
                avg_strength=0.3,
                strength_std=0.05,
                avg_p_value=0.01,
                p_value_std=0.005,
                window_count=10,
            ),
        ]
        
        generator = AlphaFactorGenerator()
        result = generator.generate(data, stable_edges, 'target')
        
        assert result is not None
        # Only the edge pointing to target should be in contributing_edges
        assert len(result.contributing_edges) == 1
        assert result.contributing_edges[0].cause == 'var_0'
        assert result.contributing_edges[0].effect == 'target'
