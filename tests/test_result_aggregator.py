"""测试结果聚合模块"""
import pytest
import tempfile
from pathlib import Path
import pandas as pd
import numpy as np
from hypothesis import given, strategies as st, settings

from vbt_backtest import ResultAggregator, BacktestResult
from vbt_backtest.rank_ic import RankICResult


class TestResultAggregator:
    """ResultAggregator 单元测试"""

    def test_aggregate_empty_results(self):
        """测试空结果聚合"""
        aggregator = ResultAggregator()
        df = aggregator.aggregate([])
        assert df.empty

    def test_aggregate_single_result(self):
        """测试单个结果聚合"""
        aggregator = ResultAggregator()
        result = BacktestResult(
            params={"fast": 5, "slow": 20},
            total_return=0.15,
            sharpe_ratio=1.5,
            max_drawdown=0.1,
            win_rate=0.6,
            trade_count=50,
        )
        df = aggregator.aggregate([result])
        
        assert len(df) == 1
        assert df.iloc[0]["fast"] == 5
        assert df.iloc[0]["slow"] == 20
        assert df.iloc[0]["total_return"] == 0.15
        assert df.iloc[0]["sharpe_ratio"] == 1.5
        assert df.iloc[0]["max_drawdown"] == 0.1
        assert df.iloc[0]["win_rate"] == 0.6
        assert df.iloc[0]["trade_count"] == 50

    def test_aggregate_with_rank_ic(self):
        """测试包含RankIC结果的聚合"""
        aggregator = ResultAggregator()
        rank_ic_result = RankICResult(
            rank_ic_mean=0.05,
            rank_ic_std=0.02,
            rank_ic_ir=2.5,
            rank_ic_series=pd.Series([0.04, 0.05, 0.06]),
            positive_ratio=0.8,
        )
        result = BacktestResult(
            params={"period": 10},
            total_return=0.2,
            sharpe_ratio=2.0,
            max_drawdown=0.05,
            win_rate=0.7,
            trade_count=30,
            rank_ic_result=rank_ic_result,
        )
        df = aggregator.aggregate([result])
        
        assert len(df) == 1
        assert df.iloc[0]["rank_ic_mean"] == 0.05
        assert df.iloc[0]["rank_ic_std"] == 0.02
        assert df.iloc[0]["rank_ic_ir"] == 2.5
        assert df.iloc[0]["rank_ic_positive_ratio"] == 0.8

    def test_filter_top_descending(self):
        """测试降序筛选Top N"""
        aggregator = ResultAggregator()
        results = [
            BacktestResult(params={"p": i}, total_return=0.1*i, sharpe_ratio=i,
                          max_drawdown=0.1, win_rate=0.5, trade_count=10)
            for i in range(1, 6)
        ]
        df = aggregator.aggregate(results)
        top3 = aggregator.filter_top(df, by="sharpe_ratio", n=3, ascending=False)
        
        assert len(top3) == 3
        assert list(top3["sharpe_ratio"]) == [5, 4, 3]

    def test_filter_top_ascending(self):
        """测试升序筛选Top N"""
        aggregator = ResultAggregator()
        results = [
            BacktestResult(params={"p": i}, total_return=0.1*i, sharpe_ratio=i,
                          max_drawdown=0.1*i, win_rate=0.5, trade_count=10)
            for i in range(1, 6)
        ]
        df = aggregator.aggregate(results)
        bottom3 = aggregator.filter_top(df, by="max_drawdown", n=3, ascending=True)
        
        assert len(bottom3) == 3
        np.testing.assert_allclose(list(bottom3["max_drawdown"]), [0.1, 0.2, 0.3], rtol=1e-10)

    def test_filter_top_empty_df(self):
        """测试空DataFrame筛选"""
        aggregator = ResultAggregator()
        df = pd.DataFrame()
        result = aggregator.filter_top(df, by="sharpe_ratio", n=5)
        assert result.empty

    def test_filter_top_invalid_column(self):
        """测试无效列名筛选"""
        aggregator = ResultAggregator()
        results = [
            BacktestResult(params={"p": 1}, total_return=0.1, sharpe_ratio=1.0,
                          max_drawdown=0.1, win_rate=0.5, trade_count=10)
        ]
        df = aggregator.aggregate(results)
        
        with pytest.raises(ValueError, match="not found"):
            aggregator.filter_top(df, by="nonexistent_column", n=5)

    def test_export_csv(self):
        """测试CSV导出"""
        aggregator = ResultAggregator()
        results = [
            BacktestResult(params={"p": i}, total_return=0.1*i, sharpe_ratio=float(i),
                          max_drawdown=0.1, win_rate=0.5, trade_count=10)
            for i in range(1, 4)
        ]
        df = aggregator.aggregate(results)
        
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "results.csv"
            aggregator.export(df, path, format="csv")
            
            assert path.exists()
            loaded = pd.read_csv(path)
            assert len(loaded) == 3

    def test_export_parquet(self):
        """测试Parquet导出"""
        pytest.importorskip("pyarrow", reason="pyarrow required for parquet tests")
        
        aggregator = ResultAggregator()
        results = [
            BacktestResult(params={"p": i}, total_return=0.1*i, sharpe_ratio=float(i),
                          max_drawdown=0.1, win_rate=0.5, trade_count=10)
            for i in range(1, 4)
        ]
        df = aggregator.aggregate(results)
        
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "results.parquet"
            aggregator.export(df, path, format="parquet")
            
            assert path.exists()
            loaded = pd.read_parquet(path)
            assert len(loaded) == 3

    def test_export_invalid_format(self):
        """测试无效格式导出"""
        aggregator = ResultAggregator()
        df = pd.DataFrame({"a": [1, 2, 3]})
        
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "results.json"
            with pytest.raises(ValueError, match="Unsupported format"):
                aggregator.export(df, path, format="json")



# Property-Based Tests

@st.composite
def backtest_result_strategy(draw):
    """Generate random BacktestResult objects."""
    # Generate random params
    n_params = draw(st.integers(min_value=1, max_value=5))
    params = {
        f"param_{i}": draw(st.one_of(
            st.integers(min_value=1, max_value=100),
            st.floats(min_value=0.01, max_value=1.0, allow_nan=False, allow_infinity=False),
        ))
        for i in range(n_params)
    }
    
    return BacktestResult(
        params=params,
        total_return=draw(st.floats(min_value=-1.0, max_value=10.0, allow_nan=False, allow_infinity=False)),
        sharpe_ratio=draw(st.floats(min_value=-5.0, max_value=5.0, allow_nan=False, allow_infinity=False)),
        max_drawdown=draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)),
        win_rate=draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)),
        trade_count=draw(st.integers(min_value=0, max_value=1000)),
    )


@given(n_results=st.integers(min_value=1, max_value=50))
@settings(max_examples=100)
def test_property_result_aggregation_completeness(n_results):
    """
    Feature: vectorbt-backtest-framework
    Property 6: Result Aggregation Completeness
    Validates: Requirements 5.1, 5.4
    
    *For any* list of N BacktestResult objects, the aggregated DataFrame SHALL have 
    exactly N rows, and each row SHALL contain all required fields: params, total_return, 
    sharpe_ratio, max_drawdown, win_rate, trade_count.
    """
    # Generate N results with consistent params structure
    results = [
        BacktestResult(
            params={"p": i},
            total_return=0.1 * i,
            sharpe_ratio=float(i),
            max_drawdown=0.05 * i,
            win_rate=0.5,
            trade_count=10 * i,
        )
        for i in range(n_results)
    ]
    
    aggregator = ResultAggregator()
    df = aggregator.aggregate(results)
    
    # Property: DataFrame has exactly N rows
    assert len(df) == n_results, f"Expected {n_results} rows, got {len(df)}"
    
    # Property: All required fields are present
    required_cols = ['total_return', 'sharpe_ratio', 'max_drawdown', 'win_rate', 'trade_count']
    for col in required_cols:
        assert col in df.columns, f"Required column '{col}' not found in DataFrame"


@given(n_results=st.integers(min_value=1, max_value=30))
@settings(max_examples=100)
def test_property_result_export_round_trip_csv(n_results):
    """
    Feature: vectorbt-backtest-framework
    Property 7: Result Export Round-Trip (CSV)
    Validates: Requirements 5.3
    
    *For any* valid results DataFrame, exporting to CSV and then reading back SHALL 
    produce a DataFrame with equivalent data (same columns, same values within 
    floating-point tolerance).
    """
    # Generate results
    results = [
        BacktestResult(
            params={"p": i},
            total_return=0.1 * i,
            sharpe_ratio=float(i),
            max_drawdown=0.05 * i,
            win_rate=0.5 + 0.01 * i,
            trade_count=10 * i,
        )
        for i in range(n_results)
    ]
    
    aggregator = ResultAggregator()
    df_original = aggregator.aggregate(results)
    
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "test_results.csv"
        aggregator.export(df_original, path, format="csv")
        
        # Read back
        df_loaded = pd.read_csv(path)
        
        # Property: Same number of rows
        assert len(df_loaded) == len(df_original), "Row count mismatch after round-trip"
        
        # Property: Same columns
        assert set(df_loaded.columns) == set(df_original.columns), "Column mismatch after round-trip"
        
        # Property: Same values (within floating-point tolerance)
        for col in df_original.columns:
            if df_original[col].dtype in [np.float64, np.float32]:
                np.testing.assert_allclose(
                    df_loaded[col].values, 
                    df_original[col].values, 
                    rtol=1e-5,
                    err_msg=f"Value mismatch in column '{col}'"
                )
            else:
                assert list(df_loaded[col]) == list(df_original[col]), f"Value mismatch in column '{col}'"


@given(n_results=st.integers(min_value=1, max_value=30))
@settings(max_examples=100)
def test_property_result_export_round_trip_parquet(n_results):
    """
    Feature: vectorbt-backtest-framework
    Property 7: Result Export Round-Trip (Parquet)
    Validates: Requirements 5.3
    
    *For any* valid results DataFrame, exporting to Parquet and then reading back SHALL 
    produce a DataFrame with equivalent data (same columns, same values within 
    floating-point tolerance).
    """
    pytest.importorskip("pyarrow", reason="pyarrow required for parquet tests")
    
    # Generate results
    results = [
        BacktestResult(
            params={"p": i},
            total_return=0.1 * i,
            sharpe_ratio=float(i),
            max_drawdown=0.05 * i,
            win_rate=0.5 + 0.01 * i,
            trade_count=10 * i,
        )
        for i in range(n_results)
    ]
    
    aggregator = ResultAggregator()
    df_original = aggregator.aggregate(results)
    
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "test_results.parquet"
        aggregator.export(df_original, path, format="parquet")
        
        # Read back
        df_loaded = pd.read_parquet(path)
        
        # Property: Same number of rows
        assert len(df_loaded) == len(df_original), "Row count mismatch after round-trip"
        
        # Property: Same columns
        assert set(df_loaded.columns) == set(df_original.columns), "Column mismatch after round-trip"
        
        # Property: Same values (within floating-point tolerance)
        for col in df_original.columns:
            if df_original[col].dtype in [np.float64, np.float32]:
                np.testing.assert_allclose(
                    df_loaded[col].values, 
                    df_original[col].values, 
                    rtol=1e-5,
                    err_msg=f"Value mismatch in column '{col}'"
                )
            else:
                assert list(df_loaded[col]) == list(df_original[col]), f"Value mismatch in column '{col}'"
