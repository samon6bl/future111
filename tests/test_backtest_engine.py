"""
Tests for BacktestEngine module.

测试回测引擎的核心功能：执行回测、手续费/滑点配置、方向配置等。
"""

import pytest
import pandas as pd
import numpy as np

from vbt_backtest import BacktestEngine, BacktestConfig, BacktestResult


class TestBacktestEngine:
    """BacktestEngine单元测试"""
    
    def test_basic_backtest(self, sample_close_series):
        """测试基本回测流程"""
        engine = BacktestEngine()
        close = sample_close_series
        
        # 创建简单的买入持有信号
        entries = np.zeros(len(close), dtype=bool)
        exits = np.zeros(len(close), dtype=bool)
        entries[10] = True  # 第10天买入
        exits[50] = True    # 第50天卖出
        
        result = engine.run(
            close=close,
            entries=entries,
            exits=exits,
            params={"strategy": "buy_hold"}
        )
        
        assert isinstance(result, BacktestResult)
        assert result.params == {"strategy": "buy_hold"}
        assert result.trade_count >= 0
        assert result.portfolio is not None
        assert result.returns is not None
    
    def test_custom_fees_and_slippage(self, sample_close_series):
        """测试自定义手续费和滑点"""
        config = BacktestConfig(
            fees=0.002,      # 0.2% 手续费
            slippage=0.001,  # 0.1% 滑点
        )
        engine = BacktestEngine(config=config)
        close = sample_close_series
        
        # 创建多次交易信号
        entries = np.zeros(len(close), dtype=bool)
        exits = np.zeros(len(close), dtype=bool)
        entries[10] = True
        exits[20] = True
        entries[30] = True
        exits[40] = True
        
        result = engine.run(
            close=close,
            entries=entries,
            exits=exits,
            params={"fees": 0.002, "slippage": 0.001}
        )
        
        assert isinstance(result, BacktestResult)
        # 手续费和滑点会影响收益
        assert result.total_return is not None
    
    def test_direction_longonly(self, sample_close_series):
        """测试只做多方向"""
        config = BacktestConfig(direction="longonly")
        engine = BacktestEngine(config=config)
        close = sample_close_series
        
        entries = np.zeros(len(close), dtype=bool)
        exits = np.zeros(len(close), dtype=bool)
        entries[10] = True
        exits[30] = True
        
        result = engine.run(
            close=close,
            entries=entries,
            exits=exits,
            params={"direction": "longonly"}
        )
        
        assert isinstance(result, BacktestResult)
    
    def test_with_short_signals(self, sample_close_series):
        """测试带做空信号的回测"""
        engine = BacktestEngine()
        close = sample_close_series
        
        # 做多信号
        entries = np.zeros(len(close), dtype=bool)
        exits = np.zeros(len(close), dtype=bool)
        entries[10] = True
        exits[20] = True
        
        # 做空信号
        short_entries = np.zeros(len(close), dtype=bool)
        short_exits = np.zeros(len(close), dtype=bool)
        short_entries[25] = True
        short_exits[35] = True
        
        result = engine.run(
            close=close,
            entries=entries,
            exits=exits,
            params={"strategy": "long_short"},
            short_entries=short_entries,
            short_exits=short_exits,
        )
        
        assert isinstance(result, BacktestResult)
    
    def test_with_factor_values(self, sample_close_series):
        """测试带因子值的回测"""
        engine = BacktestEngine()
        close = sample_close_series
        
        entries = np.zeros(len(close), dtype=bool)
        exits = np.zeros(len(close), dtype=bool)
        entries[10] = True
        exits[30] = True
        
        # 模拟因子值
        factor_values = np.random.randn(len(close))
        
        result = engine.run(
            close=close,
            entries=entries,
            exits=exits,
            params={"strategy": "factor"},
            factor_values=factor_values,
        )
        
        assert isinstance(result, BacktestResult)
        assert result.factor_values is not None
        assert len(result.factor_values) == len(close)
    
    def test_no_trades(self, sample_close_series):
        """测试无交易情况"""
        engine = BacktestEngine()
        close = sample_close_series
        
        # 没有任何信号
        entries = np.zeros(len(close), dtype=bool)
        exits = np.zeros(len(close), dtype=bool)
        
        result = engine.run(
            close=close,
            entries=entries,
            exits=exits,
            params={"strategy": "no_trade"}
        )
        
        assert isinstance(result, BacktestResult)
        assert result.trade_count == 0
    
    def test_result_statistics(self, sample_close_series):
        """测试回测结果统计指标"""
        engine = BacktestEngine()
        close = sample_close_series
        
        entries = np.zeros(len(close), dtype=bool)
        exits = np.zeros(len(close), dtype=bool)
        entries[10] = True
        exits[50] = True
        
        result = engine.run(
            close=close,
            entries=entries,
            exits=exits,
            params={"strategy": "test"}
        )
        
        # 验证所有统计指标都存在
        assert hasattr(result, 'total_return')
        assert hasattr(result, 'sharpe_ratio')
        assert hasattr(result, 'max_drawdown')
        assert hasattr(result, 'win_rate')
        assert hasattr(result, 'trade_count')
        
        # 验证指标类型
        assert isinstance(result.total_return, float)
        assert isinstance(result.sharpe_ratio, float)
        assert isinstance(result.max_drawdown, float)
        assert isinstance(result.win_rate, float)
        assert isinstance(result.trade_count, int)
    
    def test_init_cash_config(self, sample_close_series):
        """测试初始资金配置"""
        config = BacktestConfig(init_cash=50000.0)
        engine = BacktestEngine(config=config)
        close = sample_close_series
        
        entries = np.zeros(len(close), dtype=bool)
        exits = np.zeros(len(close), dtype=bool)
        entries[10] = True
        exits[30] = True
        
        result = engine.run(
            close=close,
            entries=entries,
            exits=exits,
            params={"init_cash": 50000}
        )
        
        assert isinstance(result, BacktestResult)
