"""测试核心数据类型"""
import numpy as np
import pandas as pd
import pytest

from vbt_backtest import (
    BacktestConfig,
    BacktestResult,
    BacktestTask,
    FrameworkConfig,
    ParallelConfig,
    PriceData,
    SignalOutput,
)


class TestBacktestConfig:
    """BacktestConfig 测试"""

    def test_default_values(self):
        """测试默认值"""
        config = BacktestConfig()
        assert config.fees == 0.001
        assert config.slippage == 0.001
        assert config.init_cash == 100000.0
        assert config.direction == "both"

    def test_custom_values(self):
        """测试自定义值"""
        config = BacktestConfig(fees=0.002, slippage=0.0, init_cash=50000.0, direction="long")
        assert config.fees == 0.002
        assert config.slippage == 0.0
        assert config.init_cash == 50000.0
        assert config.direction == "long"


class TestParallelConfig:
    """ParallelConfig 测试"""

    def test_default_values(self):
        """测试默认值"""
        config = ParallelConfig()
        assert config.n_workers == 4
        assert config.show_progress is True


class TestSignalOutput:
    """SignalOutput 测试"""

    def test_creation(self):
        """测试创建"""
        entries = np.array([True, False, True])
        exits = np.array([False, True, False])
        signal = SignalOutput(entries=entries, exits=exits)
        np.testing.assert_array_equal(signal.entries, entries)
        np.testing.assert_array_equal(signal.exits, exits)


class TestPriceData:
    """PriceData 测试"""

    def test_from_dataframe(self, sample_price_data):
        """测试从DataFrame创建"""
        price_data = PriceData.from_dataframe(sample_price_data)
        assert len(price_data.close) == len(sample_price_data)
        assert price_data.open is not None
        assert price_data.high is not None
        assert price_data.low is not None
        assert price_data.volume is not None

    def test_from_dataframe_close_only(self):
        """测试只有close列的DataFrame"""
        df = pd.DataFrame(
            {"close": [100.0, 101.0, 102.0]},
            index=pd.date_range("2024-01-01", periods=3),
        )
        price_data = PriceData.from_dataframe(df)
        assert len(price_data.close) == 3
        assert price_data.open is None
        assert price_data.volume is None


class TestBacktestResult:
    """BacktestResult 测试"""

    def test_creation(self):
        """测试创建"""
        result = BacktestResult(
            params={"fast": 5, "slow": 20},
            total_return=0.15,
            sharpe_ratio=1.5,
            max_drawdown=-0.1,
            win_rate=0.6,
            trade_count=100,
        )
        assert result.params == {"fast": 5, "slow": 20}
        assert result.total_return == 0.15
        assert result.sharpe_ratio == 1.5
        assert result.rank_ic_result is None  # 默认值


class TestBacktestTask:
    """BacktestTask 测试"""

    def test_creation(self):
        """测试创建"""
        params = {"fast": 5, "slow": 20}

        task = BacktestTask(
            task_id=1,
            params=params,
        )
        assert task.task_id == 1
        assert task.params == params
        assert task.status == "pending"
