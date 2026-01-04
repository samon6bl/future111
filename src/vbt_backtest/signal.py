"""
Signal generation module for the VectorBT Backtest Framework.

提供策略信号生成接口，将用户定义的信号函数输出标准化为vectorbt所需的布尔数组格式。
"""

from dataclasses import dataclass
from typing import Dict, Any, Protocol, runtime_checkable
import pandas as pd
import numpy as np

from .data import SignalOutput, SignalMatrixOutput


@runtime_checkable
class SignalFunction(Protocol):
    """信号生成函数协议
    
    用户自定义的信号生成函数必须遵循此协议。
    """
    def __call__(
        self, 
        close: pd.Series,
        **params
    ) -> SignalOutput:
        """
        生成交易信号
        
        Args:
            close: 收盘价序列
            **params: 策略参数
            
        Returns:
            SignalOutput: 包含entries, exits等布尔数组
        """
        ...


@dataclass
class SignalGenerator:
    """信号生成器
    
    封装用户定义的信号生成函数，确保输出为标准化的布尔数组格式。
    
    Attributes:
        signal_func: 用户定义的信号生成函数，必须符合SignalFunction协议
    """
    signal_func: SignalFunction
    
    def generate(
        self, 
        close: pd.Series, 
        params: Dict[str, Any]
    ) -> SignalOutput:
        """生成交易信号
        
        调用用户定义的信号函数，并确保输出为布尔数组格式。
        
        Args:
            close: 收盘价序列
            params: 策略参数字典
            
        Returns:
            SignalOutput: 标准化的信号输出，entries和exits为布尔数组
        """
        # 调用用户定义的信号函数
        output = self.signal_func(close, **params)
        
        # 确保entries和exits是布尔数组
        entries = np.asarray(output.entries, dtype=bool)
        exits = np.asarray(output.exits, dtype=bool)
        
        # 处理可选的做空信号
        short_entries = None
        short_exits = None
        
        if output.short_entries is not None:
            short_entries = np.asarray(output.short_entries, dtype=bool)
        
        if output.short_exits is not None:
            short_exits = np.asarray(output.short_exits, dtype=bool)
        
        # 处理因子值（保持原始类型，用于RankIC计算）
        factor_values = output.factor_values
        if factor_values is not None:
            factor_values = np.asarray(factor_values)
        
        return SignalOutput(
            entries=entries,
            exits=exits,
            factor_values=factor_values,
            short_entries=short_entries,
            short_exits=short_exits,
        )


@dataclass
class VectorizedSignalGenerator:
    """向量化信号生成器
    
    一次性生成所有参数组合的信号矩阵，用于向量化回测。
    
    Attributes:
        signal_func: 用户定义的信号生成函数，必须符合SignalFunction协议
    """
    signal_func: SignalFunction
    
    def generate_matrix(
        self,
        close: pd.Series,
        param_list: list,
    ) -> SignalMatrixOutput:
        """
        生成所有参数组合的信号矩阵
        
        遍历参数列表，为每组参数调用信号函数，将结果组装成矩阵。
        单个参数组合的错误不会影响其他参数，失败的列用空信号填充。
        
        Args:
            close: 收盘价序列
            param_list: 参数组合列表，每个元素是一个参数字典
            
        Returns:
            SignalMatrixOutput: 包含信号矩阵、参数列表和错误记录
        """
        n_timestamps = len(close)
        n_params = len(param_list)
        
        # 初始化矩阵 - 默认为空信号（全False）
        entries_matrix = np.zeros((n_timestamps, n_params), dtype=bool)
        exits_matrix = np.zeros((n_timestamps, n_params), dtype=bool)
        factor_matrix = np.full((n_timestamps, n_params), np.nan)
        short_entries_matrix = np.zeros((n_timestamps, n_params), dtype=bool)
        short_exits_matrix = np.zeros((n_timestamps, n_params), dtype=bool)
        
        errors: list = []
        has_factor_values = False
        has_short_signals = False
        
        for i, params in enumerate(param_list):
            try:
                # 调用信号函数
                output = self.signal_func(close, **params)
                
                # 填充入场/出场信号
                entries_matrix[:, i] = np.asarray(output.entries, dtype=bool)
                exits_matrix[:, i] = np.asarray(output.exits, dtype=bool)
                
                # 填充因子值（如果存在）
                if output.factor_values is not None:
                    factor_matrix[:, i] = np.asarray(output.factor_values)
                    has_factor_values = True
                
                # 填充做空信号（如果存在）
                if output.short_entries is not None:
                    short_entries_matrix[:, i] = np.asarray(output.short_entries, dtype=bool)
                    has_short_signals = True
                
                if output.short_exits is not None:
                    short_exits_matrix[:, i] = np.asarray(output.short_exits, dtype=bool)
                    has_short_signals = True
                    
            except Exception as e:
                # 记录错误，该列保持为空信号
                errors.append((i, params, str(e)))
        
        return SignalMatrixOutput(
            entries=entries_matrix,
            exits=exits_matrix,
            factor_values=factor_matrix if has_factor_values else None,
            short_entries=short_entries_matrix if has_short_signals else None,
            short_exits=short_exits_matrix if has_short_signals else None,
            param_list=param_list,
            errors=errors,
        )


# 示例：简单均线交叉策略
def ma_crossover_signal(
    close: pd.Series, 
    fast_period: int, 
    slow_period: int
) -> SignalOutput:
    """均线交叉策略示例
    
    金叉（快线上穿慢线）入场，死叉（快线下穿慢线）出场。
    
    Args:
        close: 收盘价序列
        fast_period: 快速均线周期
        slow_period: 慢速均线周期
        
    Returns:
        SignalOutput: 包含入场、出场信号和因子值
    """
    fast_ma = close.rolling(fast_period).mean()
    slow_ma = close.rolling(slow_period).mean()
    
    # 金叉入场：快线从下方穿越慢线
    entries = (fast_ma > slow_ma) & (fast_ma.shift(1) <= slow_ma.shift(1))
    # 死叉出场：快线从上方穿越慢线
    exits = (fast_ma < slow_ma) & (fast_ma.shift(1) >= slow_ma.shift(1))
    
    # 因子值：快慢均线差（用于RankIC计算）
    factor_values = (fast_ma - slow_ma).values
    
    return SignalOutput(
        entries=entries.fillna(False).values,
        exits=exits.fillna(False).values,
        factor_values=factor_values,
    )
