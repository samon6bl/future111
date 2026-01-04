"""
Property-based tests for the Preprocessor module.

Uses Hypothesis for property-based testing with minimum 100 iterations.

Property 3: IQR Outlier Handling
Validates: Requirements 2.4

Property 4: Cointegration Test Scope
Validates: Requirements 2.2
"""

from __future__ import annotations

import pytest
import pandas as pd
import numpy as np
from hypothesis import given, settings, strategies as st, assume

from vbt_backtest.causal import Preprocessor, PreprocessorConfig
from .conftest import (
    numeric_dataframe_strategy,
    time_series_dataframe_strategy,
)


class TestIQROutlierHandlingProperties:
    """
    Property tests for IQR outlier handling.
    
    Property 3: IQR Outlier Handling
    Validates: Requirements 2.4
    
    *For any* numeric column after IQR outlier processing, all values SHALL be 
    within the range [Q1 - 1.5*IQR, Q3 + 1.5*IQR] where Q1, Q3, and IQR are 
    calculated from the original data.
    """

    @settings(max_examples=100)
    @given(
        data=numeric_dataframe_strategy(
            min_rows=50,
            max_rows=200,
            min_cols=2,
            max_cols=5,
            include_outliers=True,
            outlier_ratio=0.1,
        ),
    )
    def test_iqr_outlier_handling(self, data: pd.DataFrame):
        """
        Feature: futures-causal-analysis, Property 3: IQR Outlier Handling
        Validates: Requirements 2.4
        
        *For any* numeric column after IQR outlier processing, all values SHALL be 
        within the range [Q1 - 1.5*IQR, Q3 + 1.5*IQR].
        """
        # Configure preprocessor with IQR method
        config = PreprocessorConfig(
            outlier_method="iqr",
            iqr_multiplier=1.5,
        )
        preprocessor = Preprocessor(config)
        
        # Process outliers
        cleaned = preprocessor._handle_outliers(data)
        
        # Verify all values are within IQR bounds for each column
        for col in data.columns:
            if not np.issubdtype(data[col].dtype, np.number):
                continue
            
            # Calculate original IQR bounds
            q1 = data[col].quantile(0.25)
            q3 = data[col].quantile(0.75)
            iqr = q3 - q1
            lower_bound = q1 - 1.5 * iqr
            upper_bound = q3 + 1.5 * iqr
            
            # All cleaned values should be within bounds
            cleaned_values = cleaned[col].dropna()
            
            assert cleaned_values.min() >= lower_bound - 1e-10, \
                f"Column {col}: min value {cleaned_values.min()} < lower bound {lower_bound}"
            assert cleaned_values.max() <= upper_bound + 1e-10, \
                f"Column {col}: max value {cleaned_values.max()} > upper bound {upper_bound}"

    @settings(max_examples=100)
    @given(
        data=numeric_dataframe_strategy(
            min_rows=50,
            max_rows=200,
            min_cols=2,
            max_cols=5,
            include_outliers=False,
        ),
    )
    def test_iqr_preserves_non_outliers(self, data: pd.DataFrame):
        """
        Property: IQR processing preserves values that are not outliers.
        
        Values within the IQR bounds should remain unchanged.
        """
        config = PreprocessorConfig(
            outlier_method="iqr",
            iqr_multiplier=1.5,
        )
        preprocessor = Preprocessor(config)
        
        # Process outliers
        cleaned = preprocessor._handle_outliers(data)
        
        # For data without outliers, values should be mostly preserved
        for col in data.columns:
            if not np.issubdtype(data[col].dtype, np.number):
                continue
            
            q1 = data[col].quantile(0.25)
            q3 = data[col].quantile(0.75)
            iqr = q3 - q1
            lower_bound = q1 - 1.5 * iqr
            upper_bound = q3 + 1.5 * iqr
            
            # Values within bounds should be unchanged
            within_bounds_mask = (data[col] >= lower_bound) & (data[col] <= upper_bound)
            original_within = data[col][within_bounds_mask]
            cleaned_within = cleaned[col][within_bounds_mask]
            
            pd.testing.assert_series_equal(
                original_within.reset_index(drop=True),
                cleaned_within.reset_index(drop=True),
                check_names=False,
            )

    @settings(max_examples=100)
    @given(
        data=numeric_dataframe_strategy(
            min_rows=50,
            max_rows=200,
            min_cols=2,
            max_cols=5,
        ),
    )
    def test_outlier_method_none_preserves_data(self, data: pd.DataFrame):
        """
        Property: When outlier_method is 'none', data should be unchanged.
        """
        config = PreprocessorConfig(outlier_method="none")
        preprocessor = Preprocessor(config)
        
        cleaned = preprocessor._handle_outliers(data)
        
        pd.testing.assert_frame_equal(data, cleaned)

    @settings(max_examples=100)
    @given(
        data=numeric_dataframe_strategy(
            min_rows=50,
            max_rows=200,
            min_cols=2,
            max_cols=5,
            include_outliers=True,
        ),
    )
    def test_iqr_does_not_change_shape(self, data: pd.DataFrame):
        """
        Property: IQR processing should not change the shape of the data.
        """
        config = PreprocessorConfig(outlier_method="iqr")
        preprocessor = Preprocessor(config)
        
        cleaned = preprocessor._handle_outliers(data)
        
        assert cleaned.shape == data.shape, \
            f"Shape changed from {data.shape} to {cleaned.shape}"


class TestCointegrationTestScopeProperties:
    """
    Property tests for cointegration test scope.
    
    Property 4: Cointegration Test Scope
    Validates: Requirements 2.2
    
    *For any* dataset with non-stationary variables, the cointegration test SHALL 
    only be performed on pairs of non-stationary variables (not on stationary 
    variables or mixed pairs).
    """

    @settings(max_examples=100, deadline=None)
    @given(
        data=time_series_dataframe_strategy(
            min_rows=100,
            max_rows=200,
            n_stationary=2,
            n_non_stationary=2,
        ),
    )
    def test_cointegration_test_scope(self, data: pd.DataFrame):
        """
        Feature: futures-causal-analysis, Property 4: Cointegration Test Scope
        Validates: Requirements 2.2
        
        *For any* dataset with non-stationary variables, the cointegration test SHALL 
        only be performed on pairs of non-stationary variables.
        """
        config = PreprocessorConfig(
            adf_significance=0.05,
            coint_significance=0.05,
        )
        preprocessor = Preprocessor(config)
        
        # Run preprocessing
        result = preprocessor.preprocess(data, target_col=data.columns[0])
        
        # Verify cointegration tests were only performed on non-stationary pairs
        for coint_result in result.cointegration_results:
            var1, var2 = coint_result.var1, coint_result.var2
            
            # Both variables should be in non_stationary_vars
            assert var1 in result.non_stationary_vars, \
                f"Cointegration test performed on stationary variable: {var1}"
            assert var2 in result.non_stationary_vars, \
                f"Cointegration test performed on stationary variable: {var2}"
            
            # Neither should be in stationary_vars
            assert var1 not in result.stationary_vars, \
                f"Cointegration test performed on stationary variable: {var1}"
            assert var2 not in result.stationary_vars, \
                f"Cointegration test performed on stationary variable: {var2}"

    @settings(max_examples=100, deadline=None)
    @given(
        data=time_series_dataframe_strategy(
            min_rows=100,
            max_rows=200,
            n_stationary=3,
            n_non_stationary=0,
        ),
    )
    def test_no_cointegration_tests_for_all_stationary(self, data: pd.DataFrame):
        """
        Property: When all variables are stationary, no cointegration tests should be performed.
        """
        config = PreprocessorConfig()
        preprocessor = Preprocessor(config)
        
        result = preprocessor.preprocess(data, target_col=data.columns[0])
        
        # No cointegration tests should be performed
        assert len(result.cointegration_results) == 0, \
            f"Cointegration tests performed on all-stationary data: {len(result.cointegration_results)}"
        assert len(result.cointegrated_pairs) == 0, \
            f"Cointegrated pairs found in all-stationary data: {result.cointegrated_pairs}"

    @settings(max_examples=100, deadline=None)
    @given(
        data=time_series_dataframe_strategy(
            min_rows=100,
            max_rows=200,
            n_stationary=0,
            n_non_stationary=3,
        ),
    )
    def test_cointegration_test_count_for_non_stationary(self, data: pd.DataFrame):
        """
        Property: Number of cointegration tests should equal C(n, 2) where n is 
        the number of non-stationary variables.
        """
        config = PreprocessorConfig()
        preprocessor = Preprocessor(config)
        
        result = preprocessor.preprocess(data, target_col=data.columns[0])
        
        n_non_stationary = len(result.non_stationary_vars)
        expected_tests = n_non_stationary * (n_non_stationary - 1) // 2
        
        assert len(result.cointegration_results) == expected_tests, \
            f"Expected {expected_tests} cointegration tests, got {len(result.cointegration_results)}"


class TestPriorityPoolConstructionProperties:
    """
    Property tests for priority pool construction.
    
    Property 5: Priority Pool Construction
    Validates: Requirements 2.3
    
    *For any* dataset with cointegrated variable pairs, all variables in cointegrated 
    pairs SHALL be included in the priority pool, and the target variable SHALL 
    always be in the priority pool.
    """

    @settings(max_examples=100, deadline=None)
    @given(
        data=time_series_dataframe_strategy(
            min_rows=100,
            max_rows=200,
            n_stationary=2,
            n_non_stationary=3,
        ),
    )
    def test_target_always_in_priority_pool(self, data: pd.DataFrame):
        """
        Property: Target variable should always be in the priority pool.
        """
        config = PreprocessorConfig()
        preprocessor = Preprocessor(config)
        
        target_col = data.columns[0]
        result = preprocessor.preprocess(data, target_col=target_col)
        
        assert target_col in result.priority_vars, \
            f"Target column {target_col} not in priority pool: {result.priority_vars}"

    @settings(max_examples=100, deadline=None)
    @given(
        data=time_series_dataframe_strategy(
            min_rows=100,
            max_rows=200,
            n_stationary=2,
            n_non_stationary=3,
        ),
    )
    def test_cointegrated_vars_in_priority_pool(self, data: pd.DataFrame):
        """
        Property: All cointegrated variables should be in the priority pool.
        """
        config = PreprocessorConfig()
        preprocessor = Preprocessor(config)
        
        result = preprocessor.preprocess(data, target_col=data.columns[0])
        
        # All variables from cointegrated pairs should be in priority pool
        for var1, var2 in result.cointegrated_pairs:
            assert var1 in result.priority_vars, \
                f"Cointegrated variable {var1} not in priority pool"
            assert var2 in result.priority_vars, \
                f"Cointegrated variable {var2} not in priority pool"


class TestStationarityTestProperties:
    """
    Property tests for stationarity testing.
    """

    @settings(max_examples=100, deadline=None)
    @given(
        data=time_series_dataframe_strategy(
            min_rows=100,
            max_rows=200,
            n_stationary=2,
            n_non_stationary=2,
        ),
    )
    def test_stationarity_results_complete(self, data: pd.DataFrame):
        """
        Property: Stationarity results should be available for all numeric columns.
        """
        config = PreprocessorConfig()
        preprocessor = Preprocessor(config)
        
        result = preprocessor.preprocess(data, target_col=data.columns[0])
        
        # All columns should have stationarity results
        for col in data.columns:
            if np.issubdtype(data[col].dtype, np.number):
                assert col in result.stationarity_results, \
                    f"Missing stationarity result for column: {col}"

    @settings(max_examples=100, deadline=None)
    @given(
        data=time_series_dataframe_strategy(
            min_rows=100,
            max_rows=200,
            n_stationary=2,
            n_non_stationary=2,
        ),
    )
    def test_stationarity_classification_complete(self, data: pd.DataFrame):
        """
        Property: Every numeric column should be classified as either stationary 
        or non-stationary (not both, not neither).
        """
        config = PreprocessorConfig()
        preprocessor = Preprocessor(config)
        
        result = preprocessor.preprocess(data, target_col=data.columns[0])
        
        for col in data.columns:
            if np.issubdtype(data[col].dtype, np.number):
                in_stationary = col in result.stationary_vars
                in_non_stationary = col in result.non_stationary_vars
                
                # XOR: exactly one should be true
                assert in_stationary != in_non_stationary, \
                    f"Column {col} classification error: stationary={in_stationary}, non_stationary={in_non_stationary}"
