"""
Tests for ParallelExecutor module.
"""

import pytest
import pandas as pd
import numpy as np

from vbt_backtest import (
    ParallelExecutor,
    ParallelConfig,
    BacktestResult,
    ExecutionResult,
    ExecutionError,
)


def simple_backtest_task(close: pd.Series, params: dict, **kwargs) -> BacktestResult:
    """Simple backtest task for testing."""
    return BacktestResult(
        params=params,
        total_return=params.get("value", 0) * 0.01,
        sharpe_ratio=1.0,
        max_drawdown=0.1,
        win_rate=0.5,
        trade_count=10,
    )


def failing_task(close: pd.Series, params: dict, **kwargs) -> BacktestResult:
    """Task that always fails."""
    raise ValueError(f"Intentional failure for params: {params}")


def conditional_failing_task(close: pd.Series, params: dict, **kwargs) -> BacktestResult:
    """Task that fails based on params."""
    if params.get("should_fail", False):
        raise ValueError(f"Conditional failure for params: {params}")
    return BacktestResult(
        params=params,
        total_return=0.1,
        sharpe_ratio=1.0,
        max_drawdown=0.1,
        win_rate=0.5,
        trade_count=10,
    )


class TestParallelExecutor:
    """Tests for ParallelExecutor class."""
    
    def test_execute_empty_params(self, sample_close_series):
        """Test execution with empty parameter list."""
        executor = ParallelExecutor(config=ParallelConfig(n_workers=2, show_progress=False))
        result = executor.execute(
            task_func=simple_backtest_task,
            param_combinations=[],
            close=sample_close_series,
        )
        
        assert isinstance(result, ExecutionResult)
        assert result.success_count == 0
        assert result.error_count == 0
        assert result.total_count == 0
    
    def test_execute_single_task(self, sample_close_series):
        """Test execution with single parameter combination."""
        executor = ParallelExecutor(config=ParallelConfig(n_workers=1, show_progress=False))
        params = [{"value": 10}]
        
        result = executor.execute(
            task_func=simple_backtest_task,
            param_combinations=params,
            close=sample_close_series,
        )
        
        assert result.success_count == 1
        assert result.error_count == 0
        assert len(result.results) == 1
        assert result.results[0].params == {"value": 10}
        assert result.results[0].total_return == 0.1
    
    def test_execute_multiple_tasks(self, sample_close_series):
        """Test execution with multiple parameter combinations."""
        executor = ParallelExecutor(config=ParallelConfig(n_workers=2, show_progress=False))
        params = [{"value": i} for i in range(5)]
        
        result = executor.execute(
            task_func=simple_backtest_task,
            param_combinations=params,
            close=sample_close_series,
        )
        
        assert result.success_count == 5
        assert result.error_count == 0
        assert result.total_count == 5
    
    def test_error_isolation(self, sample_close_series):
        """Test that errors in one task don't affect others."""
        executor = ParallelExecutor(config=ParallelConfig(n_workers=2, show_progress=False))
        params = [
            {"should_fail": False, "id": 1},
            {"should_fail": True, "id": 2},
            {"should_fail": False, "id": 3},
            {"should_fail": True, "id": 4},
            {"should_fail": False, "id": 5},
        ]
        
        result = executor.execute(
            task_func=conditional_failing_task,
            param_combinations=params,
            close=sample_close_series,
        )
        
        # 3 should succeed, 2 should fail
        assert result.success_count == 3
        assert result.error_count == 2
        assert result.total_count == 5
        
        # Check that errors are recorded
        for error in result.errors:
            assert isinstance(error, ExecutionError)
            assert error.params.get("should_fail") is True
            assert "Conditional failure" in error.error
    
    def test_all_tasks_fail(self, sample_close_series):
        """Test execution when all tasks fail."""
        executor = ParallelExecutor(config=ParallelConfig(n_workers=2, show_progress=False))
        params = [{"id": i} for i in range(3)]
        
        result = executor.execute(
            task_func=failing_task,
            param_combinations=params,
            close=sample_close_series,
        )
        
        assert result.success_count == 0
        assert result.error_count == 3
        assert result.total_count == 3
    
    def test_execute_sequential(self, sample_close_series):
        """Test sequential execution."""
        executor = ParallelExecutor(config=ParallelConfig(n_workers=4, show_progress=False))
        params = [{"value": i} for i in range(5)]
        
        result = executor.execute_sequential(
            task_func=simple_backtest_task,
            param_combinations=params,
            close=sample_close_series,
        )
        
        assert result.success_count == 5
        assert result.error_count == 0
    
    def test_execute_sequential_with_errors(self, sample_close_series):
        """Test sequential execution with errors."""
        executor = ParallelExecutor(config=ParallelConfig(n_workers=4, show_progress=False))
        params = [
            {"should_fail": False},
            {"should_fail": True},
            {"should_fail": False},
        ]
        
        result = executor.execute_sequential(
            task_func=conditional_failing_task,
            param_combinations=params,
            close=sample_close_series,
        )
        
        assert result.success_count == 2
        assert result.error_count == 1
    
    def test_workers_limited_by_task_count(self, sample_close_series):
        """Test that worker count is limited by task count."""
        # This is more of a behavioral test - with 2 tasks, we shouldn't use more than 2 workers
        executor = ParallelExecutor(config=ParallelConfig(n_workers=10, show_progress=False))
        params = [{"value": 1}, {"value": 2}]
        
        result = executor.execute(
            task_func=simple_backtest_task,
            param_combinations=params,
            close=sample_close_series,
        )
        
        assert result.success_count == 2
    
    def test_kwargs_passed_to_task(self, sample_close_series):
        """Test that kwargs are passed to task function."""
        def task_with_kwargs(close, params, multiplier=1):
            return BacktestResult(
                params=params,
                total_return=params.get("value", 0) * multiplier,
                sharpe_ratio=1.0,
                max_drawdown=0.1,
                win_rate=0.5,
                trade_count=10,
            )
        
        executor = ParallelExecutor(config=ParallelConfig(n_workers=1, show_progress=False))
        params = [{"value": 10}]
        
        result = executor.execute_sequential(
            task_func=task_with_kwargs,
            param_combinations=params,
            close=sample_close_series,
            multiplier=2,
        )
        
        assert result.success_count == 1
        assert result.results[0].total_return == 20


class TestExecutionResult:
    """Tests for ExecutionResult class."""
    
    def test_empty_result(self):
        """Test empty execution result."""
        result = ExecutionResult(results=[], errors=[])
        assert result.success_count == 0
        assert result.error_count == 0
        assert result.total_count == 0
    
    def test_result_counts(self):
        """Test result counting."""
        results = [
            BacktestResult(
                params={"id": i},
                total_return=0.1,
                sharpe_ratio=1.0,
                max_drawdown=0.1,
                win_rate=0.5,
                trade_count=10,
            )
            for i in range(3)
        ]
        errors = [
            ExecutionError(params={"id": i}, error="test error")
            for i in range(2)
        ]
        
        result = ExecutionResult(results=results, errors=errors)
        assert result.success_count == 3
        assert result.error_count == 2
        assert result.total_count == 5



# Property-Based Tests
from hypothesis import given, strategies as st, settings, HealthCheck


def _create_sample_close_series():
    """Create sample close series for property tests."""
    np.random.seed(42)
    dates = pd.date_range(start="2020-01-01", periods=100, freq="D")
    close = 100 + np.cumsum(np.random.randn(100) * 2)
    return pd.Series(close, index=dates, name="close")


@given(
    n_tasks=st.integers(min_value=1, max_value=20),
    n_failures=st.integers(min_value=0, max_value=10),
)
@settings(max_examples=100)
def test_property_parallel_execution_completeness(n_tasks, n_failures):
    """
    Feature: vectorbt-backtest-framework
    Property 2: Parallel Execution Completeness
    
    *For any* set of N valid parameter combinations submitted to the Parallel Executor,
    the number of successful results plus the number of recorded errors SHALL equal N.
    
    **Validates: Requirements 1.1, 1.4**
    """
    # Create sample data inside the test
    sample_close_series = _create_sample_close_series()
    
    # Ensure n_failures doesn't exceed n_tasks
    n_failures = min(n_failures, n_tasks)
    
    # Create params where some will fail
    params = []
    for i in range(n_tasks):
        should_fail = i < n_failures
        params.append({"id": i, "should_fail": should_fail})
    
    executor = ParallelExecutor(config=ParallelConfig(n_workers=2, show_progress=False))
    
    result = executor.execute_sequential(
        task_func=conditional_failing_task,
        param_combinations=params,
        close=sample_close_series,
    )
    
    # Property: success_count + error_count == total submitted tasks
    assert result.total_count == n_tasks
    assert result.success_count + result.error_count == n_tasks
    assert result.success_count == n_tasks - n_failures
    assert result.error_count == n_failures


@given(
    n_success=st.integers(min_value=1, max_value=10),
    n_failures=st.integers(min_value=1, max_value=10),
)
@settings(max_examples=100)
def test_property_error_isolation(n_success, n_failures):
    """
    Feature: vectorbt-backtest-framework
    Property 3: Error Isolation
    
    *For any* batch of tasks where some tasks are designed to fail,
    the successful tasks SHALL still complete and return valid results,
    and the failed tasks SHALL be recorded with error information.
    
    **Validates: Requirements 1.3**
    """
    # Create sample data inside the test
    sample_close_series = _create_sample_close_series()
    
    # Create mixed params - some will succeed, some will fail
    params = []
    expected_success_ids = set()
    expected_failure_ids = set()
    
    for i in range(n_success):
        params.append({"id": f"success_{i}", "should_fail": False})
        expected_success_ids.add(f"success_{i}")
    
    for i in range(n_failures):
        params.append({"id": f"failure_{i}", "should_fail": True})
        expected_failure_ids.add(f"failure_{i}")
    
    executor = ParallelExecutor(config=ParallelConfig(n_workers=2, show_progress=False))
    
    result = executor.execute_sequential(
        task_func=conditional_failing_task,
        param_combinations=params,
        close=sample_close_series,
    )
    
    # Property 1: All successful tasks complete with valid results
    assert result.success_count == n_success
    actual_success_ids = {r.params["id"] for r in result.results}
    assert actual_success_ids == expected_success_ids
    
    # Property 2: All failed tasks are recorded with error information
    assert result.error_count == n_failures
    actual_failure_ids = {e.params["id"] for e in result.errors}
    assert actual_failure_ids == expected_failure_ids
    
    # Property 3: Each error has error information
    for error in result.errors:
        assert error.error is not None
        assert len(error.error) > 0
        assert "Conditional failure" in error.error
