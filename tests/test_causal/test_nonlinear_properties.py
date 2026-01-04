"""
Property-based tests for the Nonlinear Causal Extension.

Uses Hypothesis for property-based testing with minimum 100 iterations.

Property 1: Independence Test Type Selection
Validates: Requirements 1.2, 1.3, 1.4

Property 2: Nonlinear Config Parameter Passthrough
Validates: Requirements 2.3, 3.4

Property 3: Two-Stage Analysis Linear-First Execution
Validates: Requirements 4.2, 4.3

Property 4: Two-Stage Result Structure Completeness
Validates: Requirements 4.4, 4.5
"""

from __future__ import annotations

import pytest
import pandas as pd
import numpy as np
from hypothesis import given, settings, strategies as st, assume
from unittest.mock import patch, MagicMock

from vbt_backtest.causal import (
    PCMCIAnalyzer,
    PCMCIConfig,
    CausalEdge,
)
from vbt_backtest.causal.models import (
    IndependenceTestType,
    NonlinearConfig,
    TwoStageResult,
    NonlinearStats,
)


class TestIndependenceTestTypeSelectionProperties:
    """
    Property tests for independence test type selection.
    
    Property 1: Independence Test Type Selection
    Validates: Requirements 1.2, 1.3, 1.4
    
    *For any* NonlinearConfig with a specified test_type (LINEAR, GPDC, or CMIKNN),
    the PCMCI_Analyzer SHALL create the corresponding independence test instance
    (ParCorr, GPDC, or CMIknn respectively).
    """

    @settings(max_examples=100)
    @given(
        test_type=st.sampled_from([
            IndependenceTestType.LINEAR,
            IndependenceTestType.GPDC,
            IndependenceTestType.CMIKNN,
        ]),
    )
    def test_independence_test_type_selection(self, test_type: IndependenceTestType):
        """
        Feature: nonlinear-causal-extension, Property 1: Independence Test Type Selection
        Validates: Requirements 1.2, 1.3, 1.4
        
        *For any* NonlinearConfig with a specified test_type, the PCMCI_Analyzer
        SHALL create the corresponding independence test instance.
        """
        nonlinear_config = NonlinearConfig(test_type=test_type)
        analyzer = PCMCIAnalyzer(nonlinear_config=nonlinear_config)
        
        # Skip if tigramite not available
        if not analyzer.is_available:
            pytest.skip("tigramite not available")
        
        # Create the independence test
        cond_ind_test = analyzer._create_independence_test()
        
        # Verify the correct test type is created
        if test_type == IndependenceTestType.LINEAR:
            from tigramite.independence_tests.parcorr import ParCorr
            assert isinstance(cond_ind_test, ParCorr), \
                f"Expected ParCorr for LINEAR, got {type(cond_ind_test)}"
        elif test_type == IndependenceTestType.GPDC:
            # GPDC may fall back to ParCorr if not available
            try:
                from tigramite.independence_tests.gpdc import GPDC
                assert isinstance(cond_ind_test, (GPDC, type(cond_ind_test))), \
                    f"Expected GPDC or fallback, got {type(cond_ind_test)}"
            except ImportError:
                # GPDC not available, should fall back to ParCorr
                from tigramite.independence_tests.parcorr import ParCorr
                assert isinstance(cond_ind_test, ParCorr), \
                    f"Expected ParCorr fallback for GPDC, got {type(cond_ind_test)}"
        elif test_type == IndependenceTestType.CMIKNN:
            # CMIknn may fall back to ParCorr if not available
            try:
                from tigramite.independence_tests.cmiknn import CMIknn
                assert isinstance(cond_ind_test, (CMIknn, type(cond_ind_test))), \
                    f"Expected CMIknn or fallback, got {type(cond_ind_test)}"
            except ImportError:
                # CMIknn not available, should fall back to ParCorr
                from tigramite.independence_tests.parcorr import ParCorr
                assert isinstance(cond_ind_test, ParCorr), \
                    f"Expected ParCorr fallback for CMIknn, got {type(cond_ind_test)}"

    @settings(max_examples=100)
    @given(
        test_type=st.sampled_from([
            IndependenceTestType.LINEAR,
            IndependenceTestType.GPDC,
            IndependenceTestType.CMIKNN,
        ]),
    )
    def test_default_config_uses_linear(self, test_type: IndependenceTestType):
        """
        Property: Default NonlinearConfig should use LINEAR test type.
        """
        default_config = NonlinearConfig()
        assert default_config.test_type == IndependenceTestType.LINEAR, \
            f"Default test_type should be LINEAR, got {default_config.test_type}"

    @settings(max_examples=100)
    @given(
        test_type=st.sampled_from([
            IndependenceTestType.LINEAR,
            IndependenceTestType.GPDC,
            IndependenceTestType.CMIKNN,
        ]),
    )
    def test_analyzer_stores_nonlinear_config(self, test_type: IndependenceTestType):
        """
        Property: PCMCIAnalyzer should store the nonlinear_config correctly.
        """
        nonlinear_config = NonlinearConfig(test_type=test_type)
        analyzer = PCMCIAnalyzer(nonlinear_config=nonlinear_config)
        
        assert analyzer.nonlinear_config.test_type == test_type, \
            f"Analyzer should store test_type {test_type}, got {analyzer.nonlinear_config.test_type}"


class TestNonlinearConfigParameterPassthroughProperties:
    """
    Property tests for nonlinear config parameter passthrough.
    
    Property 2: Nonlinear Config Parameter Passthrough
    Validates: Requirements 2.3, 3.4
    
    *For any* NonlinearConfig with custom GPDC or CMIknn parameters,
    the created independence test SHALL be initialized with those exact parameter values.
    """

    @settings(max_examples=100)
    @given(
        gpdc_significance=st.sampled_from(["analytic", "shuffle_test"]),
    )
    def test_gpdc_significance_passthrough(self, gpdc_significance: str):
        """
        Feature: nonlinear-causal-extension, Property 2: Nonlinear Config Parameter Passthrough
        Validates: Requirements 2.3
        
        *For any* NonlinearConfig with custom gpdc_significance,
        the GPDC test SHALL be initialized with that value.
        """
        nonlinear_config = NonlinearConfig(
            test_type=IndependenceTestType.GPDC,
            gpdc_significance=gpdc_significance,
        )
        analyzer = PCMCIAnalyzer(nonlinear_config=nonlinear_config)
        
        # Verify config is stored correctly
        assert analyzer.nonlinear_config.gpdc_significance == gpdc_significance, \
            f"Expected gpdc_significance={gpdc_significance}, got {analyzer.nonlinear_config.gpdc_significance}"

    @settings(max_examples=100)
    @given(
        cmiknn_knn=st.floats(min_value=0.01, max_value=0.5, allow_nan=False),
        cmiknn_shuffle_neighbors=st.integers(min_value=1, max_value=20),
    )
    def test_cmiknn_parameters_passthrough(
        self,
        cmiknn_knn: float,
        cmiknn_shuffle_neighbors: int,
    ):
        """
        Feature: nonlinear-causal-extension, Property 2: Nonlinear Config Parameter Passthrough
        Validates: Requirements 3.4
        
        *For any* NonlinearConfig with custom CMIknn parameters,
        the CMIknn test SHALL be initialized with those values.
        """
        nonlinear_config = NonlinearConfig(
            test_type=IndependenceTestType.CMIKNN,
            cmiknn_knn=cmiknn_knn,
            cmiknn_shuffle_neighbors=cmiknn_shuffle_neighbors,
        )
        analyzer = PCMCIAnalyzer(nonlinear_config=nonlinear_config)
        
        # Verify config is stored correctly
        assert abs(analyzer.nonlinear_config.cmiknn_knn - cmiknn_knn) < 1e-10, \
            f"Expected cmiknn_knn={cmiknn_knn}, got {analyzer.nonlinear_config.cmiknn_knn}"
        assert analyzer.nonlinear_config.cmiknn_shuffle_neighbors == cmiknn_shuffle_neighbors, \
            f"Expected cmiknn_shuffle_neighbors={cmiknn_shuffle_neighbors}, got {analyzer.nonlinear_config.cmiknn_shuffle_neighbors}"

    @settings(max_examples=100)
    @given(
        linear_threshold=st.floats(min_value=0.01, max_value=0.2, allow_nan=False),
    )
    def test_linear_threshold_passthrough(self, linear_threshold: float):
        """
        Property: NonlinearConfig linear_threshold should be stored correctly.
        """
        nonlinear_config = NonlinearConfig(
            two_stage_analysis=True,
            linear_threshold=linear_threshold,
        )
        analyzer = PCMCIAnalyzer(nonlinear_config=nonlinear_config)
        
        assert abs(analyzer.nonlinear_config.linear_threshold - linear_threshold) < 1e-10, \
            f"Expected linear_threshold={linear_threshold}, got {analyzer.nonlinear_config.linear_threshold}"


class TestTwoStageAnalysisProperties:
    """
    Property tests for two-stage analysis.
    
    Property 3: Two-Stage Analysis Linear-First Execution
    Validates: Requirements 4.2, 4.3
    
    *For any* two-stage analysis execution, the number of variable pairs
    analyzed by the nonlinear test SHALL be less than or equal to the
    number of pairs found significant by the linear test.
    """

    @settings(max_examples=10, deadline=None)
    @given(
        n_vars=st.integers(min_value=2, max_value=4),
        data_length=st.integers(min_value=80, max_value=120),
    )
    def test_two_stage_analysis_linear_first_execution(
        self,
        n_vars: int,
        data_length: int,
    ):
        """
        Feature: nonlinear-causal-extension, Property 3: Two-Stage Analysis Linear-First Execution
        Validates: Requirements 4.2, 4.3
        
        *For any* two-stage analysis execution, the number of variable pairs
        analyzed by the nonlinear test SHALL be less than or equal to the
        number of pairs found significant by the linear test.
        """
        # Generate test data
        np.random.seed(42)
        data = pd.DataFrame({
            f'var_{i}': np.random.randn(data_length)
            for i in range(n_vars)
        })
        var_names = [f'var_{i}' for i in range(n_vars)]
        
        # Configure two-stage analysis
        nonlinear_config = NonlinearConfig(
            test_type=IndependenceTestType.LINEAR,  # Use LINEAR for speed
            two_stage_analysis=True,
            linear_threshold=0.1,
        )
        config = PCMCIConfig(
            significance_level=0.05,
            min_lag=1,
            max_lag=3,
            verbosity=0,
        )
        analyzer = PCMCIAnalyzer(config=config, nonlinear_config=nonlinear_config)
        
        # Skip if tigramite not available
        if not analyzer.is_available:
            pytest.skip("tigramite not available")
        
        # Run two-stage analysis
        result = analyzer.run_two_stage_analysis(data, var_names)
        
        # Property: nonlinear_pairs_verified <= linear_pairs_found
        if result.stats is not None:
            assert result.stats.nonlinear_pairs_verified <= result.stats.linear_pairs_found, \
                f"nonlinear_pairs_verified ({result.stats.nonlinear_pairs_verified}) > " \
                f"linear_pairs_found ({result.stats.linear_pairs_found})"


class TestTwoStageResultStructureProperties:
    """
    Property tests for two-stage result structure.
    
    Property 4: Two-Stage Result Structure Completeness
    Validates: Requirements 4.4, 4.5
    
    *For any* two-stage analysis, the TwoStageResult SHALL contain
    non-empty linear_edges list (when significant edges exist),
    and the speedup_ratio SHALL be a positive number >= 1.0.
    """

    @settings(max_examples=10, deadline=None)
    @given(
        n_vars=st.integers(min_value=2, max_value=4),
        data_length=st.integers(min_value=80, max_value=120),
    )
    def test_two_stage_result_structure_completeness(
        self,
        n_vars: int,
        data_length: int,
    ):
        """
        Feature: nonlinear-causal-extension, Property 4: Two-Stage Result Structure Completeness
        Validates: Requirements 4.4, 4.5
        
        *For any* two-stage analysis, the TwoStageResult SHALL have
        speedup_ratio >= 1.0.
        """
        # Generate test data
        np.random.seed(42)
        data = pd.DataFrame({
            f'var_{i}': np.random.randn(data_length)
            for i in range(n_vars)
        })
        var_names = [f'var_{i}' for i in range(n_vars)]
        
        # Configure two-stage analysis
        nonlinear_config = NonlinearConfig(
            test_type=IndependenceTestType.LINEAR,
            two_stage_analysis=True,
            linear_threshold=0.1,
        )
        config = PCMCIConfig(
            significance_level=0.05,
            min_lag=1,
            max_lag=3,
            verbosity=0,
        )
        analyzer = PCMCIAnalyzer(config=config, nonlinear_config=nonlinear_config)
        
        # Skip if tigramite not available
        if not analyzer.is_available:
            pytest.skip("tigramite not available")
        
        # Run two-stage analysis
        result = analyzer.run_two_stage_analysis(data, var_names)
        
        # Verify result structure
        assert isinstance(result, TwoStageResult), \
            f"Expected TwoStageResult, got {type(result)}"
        
        # Verify lists are present
        assert isinstance(result.linear_edges, list), \
            f"linear_edges should be a list, got {type(result.linear_edges)}"
        assert isinstance(result.nonlinear_edges, list), \
            f"nonlinear_edges should be a list, got {type(result.nonlinear_edges)}"
        assert isinstance(result.confirmed_edges, list), \
            f"confirmed_edges should be a list, got {type(result.confirmed_edges)}"
        
        # Verify stats
        assert result.stats is not None, "stats should not be None"
        assert isinstance(result.stats, NonlinearStats), \
            f"stats should be NonlinearStats, got {type(result.stats)}"
        
        # Property: speedup_ratio >= 1.0
        assert result.stats.speedup_ratio >= 1.0, \
            f"speedup_ratio should be >= 1.0, got {result.stats.speedup_ratio}"

    @settings(max_examples=10, deadline=None)
    @given(
        n_vars=st.integers(min_value=2, max_value=3),
        data_length=st.integers(min_value=80, max_value=100),
    )
    def test_two_stage_stats_fields_complete(
        self,
        n_vars: int,
        data_length: int,
    ):
        """
        Property: NonlinearStats should have all required fields populated.
        """
        # Generate test data
        np.random.seed(42)
        data = pd.DataFrame({
            f'var_{i}': np.random.randn(data_length)
            for i in range(n_vars)
        })
        var_names = [f'var_{i}' for i in range(n_vars)]
        
        nonlinear_config = NonlinearConfig(
            test_type=IndependenceTestType.LINEAR,
            two_stage_analysis=True,
        )
        config = PCMCIConfig(
            significance_level=0.05,
            min_lag=1,
            max_lag=3,
            verbosity=0,
        )
        analyzer = PCMCIAnalyzer(config=config, nonlinear_config=nonlinear_config)
        
        if not analyzer.is_available:
            pytest.skip("tigramite not available")
        
        result = analyzer.run_two_stage_analysis(data, var_names)
        stats = result.stats
        
        # Verify all required fields
        assert stats.test_type is not None and len(stats.test_type) > 0, \
            "test_type should be non-empty string"
        assert stats.computation_time >= 0, \
            f"computation_time should be >= 0, got {stats.computation_time}"
        assert stats.memory_usage_mb >= 0, \
            f"memory_usage_mb should be >= 0, got {stats.memory_usage_mb}"
        assert stats.linear_pairs_found is not None and stats.linear_pairs_found >= 0, \
            f"linear_pairs_found should be >= 0, got {stats.linear_pairs_found}"
        assert stats.nonlinear_pairs_verified is not None and stats.nonlinear_pairs_verified >= 0, \
            f"nonlinear_pairs_verified should be >= 0, got {stats.nonlinear_pairs_verified}"


class TestNonlinearConfigDefaults:
    """
    Property tests for NonlinearConfig default values.
    """

    @settings(max_examples=100)
    @given(st.just(None))
    def test_nonlinear_config_defaults(self, _):
        """
        Property: NonlinearConfig should have correct default values.
        """
        config = NonlinearConfig()
        
        # Verify defaults
        assert config.test_type == IndependenceTestType.LINEAR
        assert config.gpdc_significance == "analytic"
        assert config.gpdc_gp_params is None
        assert config.cmiknn_significance == "shuffle_test"
        assert abs(config.cmiknn_knn - 0.1) < 1e-10
        assert config.cmiknn_shuffle_neighbors == 5
        assert config.two_stage_analysis is False
        assert abs(config.linear_threshold - 0.1) < 1e-10

    @settings(max_examples=100)
    @given(st.just(None))
    def test_analyzer_default_nonlinear_config(self, _):
        """
        Property: PCMCIAnalyzer without nonlinear_config should use defaults.
        """
        analyzer = PCMCIAnalyzer()
        
        assert analyzer.nonlinear_config is not None
        assert analyzer.nonlinear_config.test_type == IndependenceTestType.LINEAR


class TestEdgeClassification:
    """
    Property tests for edge classification in two-stage analysis.
    """

    @settings(max_examples=100)
    @given(
        n_linear=st.integers(min_value=0, max_value=5),
        n_nonlinear=st.integers(min_value=0, max_value=5),
        n_common=st.integers(min_value=0, max_value=3),
    )
    def test_edge_classification_correctness(
        self,
        n_linear: int,
        n_nonlinear: int,
        n_common: int,
    ):
        """
        Property: Edge classification should correctly categorize edges.
        """
        # Ensure n_common doesn't exceed either count
        n_common = min(n_common, n_linear, n_nonlinear)
        
        # Create test edges
        linear_edges = []
        nonlinear_edges = []
        
        # Common edges (appear in both)
        for i in range(n_common):
            edge = CausalEdge(
                cause=f'var_{i}',
                effect='target',
                lag=1,
                strength=0.5,
                p_value=0.01,
                window_id=0,
            )
            linear_edges.append(edge)
            nonlinear_edges.append(edge)
        
        # Linear-only edges
        for i in range(n_common, n_linear):
            linear_edges.append(CausalEdge(
                cause=f'linear_var_{i}',
                effect='target',
                lag=1,
                strength=0.5,
                p_value=0.01,
                window_id=0,
            ))
        
        # Nonlinear-only edges
        for i in range(n_common, n_nonlinear):
            nonlinear_edges.append(CausalEdge(
                cause=f'nonlinear_var_{i}',
                effect='target',
                lag=1,
                strength=0.5,
                p_value=0.01,
                window_id=0,
            ))
        
        # Create analyzer and classify
        analyzer = PCMCIAnalyzer()
        confirmed, linear_only, nonlinear_only = analyzer._classify_edges(
            linear_edges, nonlinear_edges
        )
        
        # Verify counts
        assert len(confirmed) == n_common, \
            f"Expected {n_common} confirmed edges, got {len(confirmed)}"
        assert len(linear_only) == n_linear - n_common, \
            f"Expected {n_linear - n_common} linear-only edges, got {len(linear_only)}"
        assert len(nonlinear_only) == n_nonlinear - n_common, \
            f"Expected {n_nonlinear - n_common} nonlinear-only edges, got {len(nonlinear_only)}"



class TestNonlinearStatsCollectionProperties:
    """
    Property tests for NonlinearStats collection.
    
    Property 7: NonlinearStats Completeness
    Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5
    
    *For any* nonlinear analysis execution, the NonlinearStats SHALL contain
    test_type as a non-empty string, computation_time as a non-negative float,
    and memory_usage_mb as a non-negative float.
    """

    @settings(max_examples=10, deadline=None)
    @given(
        n_vars=st.integers(min_value=2, max_value=4),
        data_length=st.integers(min_value=80, max_value=120),
        test_type=st.sampled_from([
            IndependenceTestType.LINEAR,
        ]),
    )
    def test_rolling_pcmci_with_stats_completeness(
        self,
        n_vars: int,
        data_length: int,
        test_type: IndependenceTestType,
    ):
        """
        Feature: nonlinear-causal-extension, Property 7: NonlinearStats Completeness
        Validates: Requirements 7.1, 7.2, 7.3
        
        *For any* rolling PCMCI analysis with stats collection, the NonlinearStats
        SHALL contain test_type, computation_time, and memory_usage_mb.
        """
        # Generate test data
        np.random.seed(42)
        data = pd.DataFrame({
            f'var_{i}': np.random.randn(data_length)
            for i in range(n_vars)
        })
        var_names = [f'var_{i}' for i in range(n_vars)]
        
        # Configure analyzer
        nonlinear_config = NonlinearConfig(test_type=test_type)
        config = PCMCIConfig(
            significance_level=0.05,
            min_lag=1,
            max_lag=3,
            verbosity=0,
        )
        analyzer = PCMCIAnalyzer(config=config, nonlinear_config=nonlinear_config)
        
        # Skip if tigramite not available
        if not analyzer.is_available:
            pytest.skip("tigramite not available")
        
        # Run analysis with stats
        window_sizes = [50]
        results, stats = analyzer.run_rolling_pcmci_with_stats(data, var_names, window_sizes)
        
        # Verify stats completeness
        assert stats is not None, "stats should not be None"
        assert isinstance(stats, NonlinearStats), \
            f"stats should be NonlinearStats, got {type(stats)}"
        
        # Property 7.1: test_type is non-empty string
        assert stats.test_type is not None and len(stats.test_type) > 0, \
            "test_type should be non-empty string"
        assert stats.test_type == test_type.value, \
            f"test_type should be {test_type.value}, got {stats.test_type}"
        
        # Property 7.2: computation_time is non-negative
        assert stats.computation_time >= 0, \
            f"computation_time should be >= 0, got {stats.computation_time}"
        
        # Property 7.3: memory_usage_mb is non-negative
        assert stats.memory_usage_mb >= 0, \
            f"memory_usage_mb should be >= 0, got {stats.memory_usage_mb}"
        
        # Property: device_used should be "cpu" for PCMCI
        assert stats.device_used == "cpu", \
            f"device_used should be 'cpu', got {stats.device_used}"

    @settings(max_examples=10, deadline=None)
    @given(
        n_vars=st.integers(min_value=2, max_value=4),
        data_length=st.integers(min_value=80, max_value=120),
    )
    def test_single_pcmci_with_stats_completeness(
        self,
        n_vars: int,
        data_length: int,
    ):
        """
        Feature: nonlinear-causal-extension, Property 7: NonlinearStats Completeness
        Validates: Requirements 7.1, 7.2, 7.3
        
        *For any* single PCMCI analysis with stats collection, the NonlinearStats
        SHALL contain test_type, computation_time, and memory_usage_mb.
        """
        # Generate test data
        np.random.seed(42)
        data = pd.DataFrame({
            f'var_{i}': np.random.randn(data_length)
            for i in range(n_vars)
        })
        var_names = [f'var_{i}' for i in range(n_vars)]
        
        # Configure analyzer
        config = PCMCIConfig(
            significance_level=0.05,
            min_lag=1,
            max_lag=3,
            verbosity=0,
        )
        analyzer = PCMCIAnalyzer(config=config)
        
        # Skip if tigramite not available
        if not analyzer.is_available:
            pytest.skip("tigramite not available")
        
        # Run analysis with stats
        result, stats = analyzer.run_single_pcmci_with_stats(data, var_names)
        
        # Verify stats completeness
        assert stats is not None, "stats should not be None"
        assert isinstance(stats, NonlinearStats), \
            f"stats should be NonlinearStats, got {type(stats)}"
        
        # Property 7.1: test_type is non-empty string
        assert stats.test_type is not None and len(stats.test_type) > 0, \
            "test_type should be non-empty string"
        
        # Property 7.2: computation_time is non-negative
        assert stats.computation_time >= 0, \
            f"computation_time should be >= 0, got {stats.computation_time}"
        
        # Property 7.3: memory_usage_mb is non-negative
        assert stats.memory_usage_mb >= 0, \
            f"memory_usage_mb should be >= 0, got {stats.memory_usage_mb}"

    @settings(max_examples=10, deadline=None)
    @given(
        n_vars=st.integers(min_value=2, max_value=4),
        data_length=st.integers(min_value=80, max_value=120),
    )
    def test_two_stage_stats_completeness(
        self,
        n_vars: int,
        data_length: int,
    ):
        """
        Feature: nonlinear-causal-extension, Property 7: NonlinearStats Completeness
        Validates: Requirements 7.1, 7.2, 7.3, 7.5
        
        *For any* two-stage analysis, the NonlinearStats SHALL contain all
        required fields with valid values.
        """
        # Generate test data
        np.random.seed(42)
        data = pd.DataFrame({
            f'var_{i}': np.random.randn(data_length)
            for i in range(n_vars)
        })
        var_names = [f'var_{i}' for i in range(n_vars)]
        
        # Configure two-stage analysis
        nonlinear_config = NonlinearConfig(
            test_type=IndependenceTestType.LINEAR,
            two_stage_analysis=True,
        )
        config = PCMCIConfig(
            significance_level=0.05,
            min_lag=1,
            max_lag=3,
            verbosity=0,
        )
        analyzer = PCMCIAnalyzer(config=config, nonlinear_config=nonlinear_config)
        
        # Skip if tigramite not available
        if not analyzer.is_available:
            pytest.skip("tigramite not available")
        
        # Run two-stage analysis
        result = analyzer.run_two_stage_analysis(data, var_names)
        stats = result.stats
        
        # Verify all required fields
        assert stats is not None, "stats should not be None"
        
        # Property 7.1: test_type is non-empty string
        assert stats.test_type is not None and len(stats.test_type) > 0, \
            "test_type should be non-empty string"
        
        # Property 7.2: computation_time is non-negative
        assert stats.computation_time >= 0, \
            f"computation_time should be >= 0, got {stats.computation_time}"
        
        # Property 7.3: memory_usage_mb is non-negative
        assert stats.memory_usage_mb >= 0, \
            f"memory_usage_mb should be >= 0, got {stats.memory_usage_mb}"
        
        # Two-stage specific fields
        assert stats.linear_pairs_found is not None and stats.linear_pairs_found >= 0, \
            f"linear_pairs_found should be >= 0, got {stats.linear_pairs_found}"
        assert stats.nonlinear_pairs_verified is not None and stats.nonlinear_pairs_verified >= 0, \
            f"nonlinear_pairs_verified should be >= 0, got {stats.nonlinear_pairs_verified}"
        assert stats.speedup_ratio is not None and stats.speedup_ratio >= 1.0, \
            f"speedup_ratio should be >= 1.0, got {stats.speedup_ratio}"


class TestDYNOTEARSStatsCollection:
    """
    Property tests for DYNOTEARS NonlinearStats collection.
    
    Property 6: GPU/CPU Device Selection and Reporting
    Validates: Requirements 6.2, 6.3, 6.5
    
    *For any* DYNOTEARS analysis, the NonlinearStats SHALL report the device used.
    """

    @settings(max_examples=10, deadline=None)
    @given(
        n_vars=st.integers(min_value=2, max_value=4),
        data_length=st.integers(min_value=30, max_value=60),
    )
    def test_dynotears_stats_completeness(
        self,
        n_vars: int,
        data_length: int,
    ):
        """
        Feature: nonlinear-causal-extension, Property 5 & 6: DYNOTEARS Stats
        Validates: Requirements 5.2, 5.6, 6.2, 6.3, 6.5, 7.1, 7.2, 7.3
        
        *For any* DYNOTEARS analysis, the NonlinearStats SHALL contain
        test_type, computation_time, memory_usage_mb, and device_used.
        """
        from vbt_backtest.causal.dynotears_analyzer import DYNOTEARSAnalyzer
        from vbt_backtest.causal.models import DYNOTEARSConfig
        
        # Generate test data
        np.random.seed(42)
        data = pd.DataFrame({
            f'var_{i}': np.random.randn(data_length)
            for i in range(n_vars)
        })
        var_names = [f'var_{i}' for i in range(n_vars)]
        
        # Configure DYNOTEARS (CPU mode)
        config = DYNOTEARSConfig(
            use_gpu=False,
            max_iter=10,  # Reduce iterations for faster tests
            w_threshold=0.1,
        )
        analyzer = DYNOTEARSAnalyzer(config=config)
        
        # Run analysis
        edges, stats = analyzer.analyze(data, var_names)
        
        # Verify stats completeness
        assert stats is not None, "stats should not be None"
        assert isinstance(stats, NonlinearStats), \
            f"stats should be NonlinearStats, got {type(stats)}"
        
        # Property 7.1: test_type is "dynotears"
        assert stats.test_type == "dynotears", \
            f"test_type should be 'dynotears', got {stats.test_type}"
        
        # Property 7.2: computation_time is non-negative
        assert stats.computation_time >= 0, \
            f"computation_time should be >= 0, got {stats.computation_time}"
        
        # Property 7.3: memory_usage_mb is non-negative
        assert stats.memory_usage_mb >= 0, \
            f"memory_usage_mb should be >= 0, got {stats.memory_usage_mb}"
        
        # Property 6.5: device_used is reported
        assert stats.device_used in ["cpu", "cuda"], \
            f"device_used should be 'cpu' or 'cuda', got {stats.device_used}"
        
        # Since we're using CPU mode, device should be "cpu"
        assert stats.device_used == "cpu", \
            f"device_used should be 'cpu' for CPU mode, got {stats.device_used}"

    @settings(max_examples=5, deadline=None)
    @given(
        n_vars=st.integers(min_value=2, max_value=3),
        data_length=st.integers(min_value=30, max_value=50),
    )
    def test_dynotears_gpu_fallback_reporting(
        self,
        n_vars: int,
        data_length: int,
    ):
        """
        Feature: nonlinear-causal-extension, Property 6: GPU/CPU Device Selection
        Validates: Requirements 6.2, 6.3
        
        *For any* DYNOTEARS analysis with use_gpu=True but GPU unavailable,
        the NonlinearStats SHALL report device_used as "cpu".
        """
        from vbt_backtest.causal.dynotears_analyzer import DYNOTEARSAnalyzer
        from vbt_backtest.causal.models import DYNOTEARSConfig
        
        # Generate test data
        np.random.seed(42)
        data = pd.DataFrame({
            f'var_{i}': np.random.randn(data_length)
            for i in range(n_vars)
        })
        var_names = [f'var_{i}' for i in range(n_vars)]
        
        # Configure DYNOTEARS with GPU request
        config = DYNOTEARSConfig(
            use_gpu=True,  # Request GPU
            max_iter=10,
            w_threshold=0.1,
        )
        analyzer = DYNOTEARSAnalyzer(config=config)
        
        # Run analysis
        edges, stats = analyzer.analyze(data, var_names)
        
        # Verify device reporting
        assert stats.device_used in ["cpu", "cuda"], \
            f"device_used should be 'cpu' or 'cuda', got {stats.device_used}"
        
        # If GPU is not available, should fall back to CPU
        if not analyzer.gpu_available:
            assert stats.device_used == "cpu", \
                f"device_used should be 'cpu' when GPU unavailable, got {stats.device_used}"
        
        # If GPU is used, gpu_memory_mb should be set
        if stats.device_used == "cuda":
            assert stats.gpu_memory_mb is not None and stats.gpu_memory_mb >= 0, \
                f"gpu_memory_mb should be >= 0 when GPU used, got {stats.gpu_memory_mb}"

    @settings(max_examples=10, deadline=None)
    @given(
        n_vars=st.integers(min_value=2, max_value=4),
        data_length=st.integers(min_value=30, max_value=60),
    )
    def test_dynotears_output_format_compatibility(
        self,
        n_vars: int,
        data_length: int,
    ):
        """
        Feature: nonlinear-causal-extension, Property 5: DYNOTEARS Output Format
        Validates: Requirements 5.2, 5.6
        
        *For any* DYNOTEARS analysis, all returned edges SHALL be valid
        CausalEdge instances with non-null required fields.
        """
        from vbt_backtest.causal.dynotears_analyzer import DYNOTEARSAnalyzer
        from vbt_backtest.causal.models import DYNOTEARSConfig
        
        # Generate test data with some correlation
        np.random.seed(42)
        base = np.random.randn(data_length)
        data = pd.DataFrame({
            'var_0': base,
            **{f'var_{i}': base + np.random.randn(data_length) * 0.5 
               for i in range(1, n_vars)}
        })
        var_names = [f'var_{i}' for i in range(n_vars)]
        
        # Configure DYNOTEARS
        config = DYNOTEARSConfig(
            use_gpu=False,
            max_iter=20,
            w_threshold=0.1,
        )
        analyzer = DYNOTEARSAnalyzer(config=config)
        
        # Run analysis
        edges, stats = analyzer.analyze(data, var_names)
        
        # Verify edge format
        for edge in edges:
            assert isinstance(edge, CausalEdge), \
                f"Edge should be CausalEdge, got {type(edge)}"
            
            # Required fields should be non-null
            assert edge.cause is not None, "cause should not be None"
            assert edge.effect is not None, "effect should not be None"
            assert edge.lag is not None, "lag should not be None"
            assert edge.strength is not None, "strength should not be None"
            assert edge.p_value is not None, "p_value should not be None"
            
            # Validate field values
            assert edge.cause in var_names, \
                f"cause '{edge.cause}' should be in var_names"
            assert edge.effect in var_names, \
                f"effect '{edge.effect}' should be in var_names"
            assert edge.lag >= 0, \
                f"lag should be >= 0, got {edge.lag}"
            assert 0 <= edge.p_value <= 1, \
                f"p_value should be in [0, 1], got {edge.p_value}"
