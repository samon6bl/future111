"""
Tests for SignalGenerator module.
"""

import pytest
import pandas as pd
import numpy as np

from vbt_backtest import SignalGenerator, SignalOutput, ma_crossover_signal


class TestSignalGenerator:
    """SignalGenerator单元测试"""
    
    def test_generate_with_valid_signal_func(self, sample_close_series):
        """测试使用有效信号函数生成信号"""
        generator = SignalGenerator(signal_func=ma_crossover_signal)
        params = {"fast_period": 5, "slow_period": 10}
        
        result = generator.generate(sample_close_series, params)
        
        assert isinstance(result, SignalOutput)
        assert result.entries.dtype == bool
        assert result.exits.dtype == bool
        assert len(result.entries) == len(sample_close_series)
        assert len(result.exits) == len(sample_close_series)
    
    def test_generate_returns_bool_arrays(self, sample_close_series):
        """测试输出为布尔数组格式"""
        # 创建一个返回整数数组的信号函数
        def int_signal_func(close, **params):
            n = len(close)
            entries = np.zeros(n, dtype=int)
            exits = np.zeros(n, dtype=int)
            entries[10] = 1
            exits[20] = 1
            return SignalOutput(entries=entries, exits=exits)
        
        generator = SignalGenerator(signal_func=int_signal_func)
        result = generator.generate(sample_close_series, {})
        
        # 确保转换为布尔数组
        assert result.entries.dtype == bool
        assert result.exits.dtype == bool
        assert result.entries[10] == True
        assert result.exits[20] == True
    
    def test_generate_with_factor_values(self, sample_close_series):
        """测试包含因子值的信号输出"""
        generator = SignalGenerator(signal_func=ma_crossover_signal)
        params = {"fast_period": 5, "slow_period": 10}
        
        result = generator.generate(sample_close_series, params)
        
        assert result.factor_values is not None
        assert len(result.factor_values) == len(sample_close_series)
    
    def test_generate_with_short_signals(self, sample_close_series):
        """测试包含做空信号的输出"""
        def short_signal_func(close, **params):
            n = len(close)
            entries = np.zeros(n, dtype=bool)
            exits = np.zeros(n, dtype=bool)
            short_entries = np.zeros(n, dtype=int)  # 使用int测试转换
            short_exits = np.zeros(n, dtype=int)
            
            entries[5] = True
            exits[15] = True
            short_entries[20] = 1
            short_exits[30] = 1
            
            return SignalOutput(
                entries=entries,
                exits=exits,
                short_entries=short_entries,
                short_exits=short_exits,
            )
        
        generator = SignalGenerator(signal_func=short_signal_func)
        result = generator.generate(sample_close_series, {})
        
        assert result.short_entries is not None
        assert result.short_exits is not None
        assert result.short_entries.dtype == bool
        assert result.short_exits.dtype == bool
        assert result.short_entries[20] == True
        assert result.short_exits[30] == True
    
    def test_generate_with_none_optional_fields(self, sample_close_series):
        """测试可选字段为None的情况"""
        def simple_signal_func(close, **params):
            n = len(close)
            entries = np.zeros(n, dtype=bool)
            exits = np.zeros(n, dtype=bool)
            entries[0] = True
            exits[-1] = True
            return SignalOutput(entries=entries, exits=exits)
        
        generator = SignalGenerator(signal_func=simple_signal_func)
        result = generator.generate(sample_close_series, {})
        
        assert result.factor_values is None
        assert result.short_entries is None
        assert result.short_exits is None


class TestMaCrossoverSignal:
    """均线交叉策略示例测试"""
    
    def test_ma_crossover_returns_signal_output(self, sample_close_series):
        """测试均线交叉策略返回SignalOutput"""
        result = ma_crossover_signal(sample_close_series, fast_period=5, slow_period=10)
        
        assert isinstance(result, SignalOutput)
        assert result.entries.dtype == bool
        assert result.exits.dtype == bool
    
    def test_ma_crossover_no_nan_in_signals(self, sample_close_series):
        """测试信号中不包含NaN"""
        result = ma_crossover_signal(sample_close_series, fast_period=5, slow_period=10)
        
        assert not np.any(np.isnan(result.entries.astype(float)))
        assert not np.any(np.isnan(result.exits.astype(float)))
    
    def test_ma_crossover_factor_values_length(self, sample_close_series):
        """测试因子值长度与输入一致"""
        result = ma_crossover_signal(sample_close_series, fast_period=5, slow_period=10)
        
        assert len(result.factor_values) == len(sample_close_series)
