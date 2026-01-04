"""
Backtest engine module for the VectorBT Backtest Framework.

基于vectorbt的回测引擎，使用vbt.Portfolio.from_signals()执行回测。
"""

from dataclasses import dataclass, field
from typing import Dict, Any, Optional, Union, List
import pandas as pd
import numpy as np
import vectorbt as vbt

from .config import BacktestConfig
from .data import BacktestResult


@dataclass
class BacktestEngine:
    """vectorbt回测引擎
    
    基于vectorbt.Portfolio执行回测计算，支持手续费、滑点和方向配置。
    
    Attributes:
        config: 回测配置，包含初始资金、手续费、滑点等参数
    """
    config: BacktestConfig = field(default_factory=BacktestConfig)
    
    def run(
        self,
        close: Union[pd.Series, pd.DataFrame],
        entries: np.ndarray,
        exits: np.ndarray,
        params: Dict[str, Any],
        factor_values: Optional[np.ndarray] = None,
        short_entries: Optional[np.ndarray] = None,
        short_exits: Optional[np.ndarray] = None,
    ) -> BacktestResult:
        """
        执行单次回测
        
        使用vectorbt.Portfolio.from_signals()执行回测，返回标准的回测统计指标。
        
        Args:
            close: 收盘价序列 (pd.Series或pd.DataFrame)
            entries: 入场信号 (bool数组)
            exits: 出场信号 (bool数组)
            params: 策略参数
            factor_values: 因子值（用于RankIC计算）
            short_entries: 做空入场信号（可选）
            short_exits: 做空出场信号（可选）
            
        Returns:
            BacktestResult: 包含回测统计指标的结果对象
        """
        # 构建Portfolio参数
        pf_kwargs = {
            'close': close,
            'entries': entries,
            'exits': exits,
            'init_cash': self.config.init_cash,
            'fees': self.config.fees,
            'slippage': self.config.slippage,
            'freq': self.config.freq,
        }
        
        # 如果提供了做空信号，使用方向感知模式
        if short_entries is not None and short_exits is not None:
            pf_kwargs['short_entries'] = short_entries
            pf_kwargs['short_exits'] = short_exits
        else:
            # 没有做空信号时，使用direction参数
            pf_kwargs['direction'] = self.config.direction
        
        # 使用vectorbt执行回测
        portfolio = vbt.Portfolio.from_signals(**pf_kwargs)
        
        # 获取统计指标
        stats = portfolio.stats()
        
        # 提取关键指标，处理可能的缺失值
        total_return = self._get_stat(stats, 'Total Return [%]', 0) / 100
        sharpe_ratio = self._get_stat(stats, 'Sharpe Ratio', 0)
        max_drawdown = self._get_stat(stats, 'Max Drawdown [%]', 0) / 100
        win_rate = self._get_stat(stats, 'Win Rate [%]', 0) / 100
        trade_count = int(self._get_stat(stats, 'Total Trades', 0))
        
        return BacktestResult(
            params=params,
            total_return=total_return,
            sharpe_ratio=sharpe_ratio,
            max_drawdown=max_drawdown,
            win_rate=win_rate,
            trade_count=trade_count,
            factor_values=factor_values,
            returns=portfolio.returns(),
            portfolio=portfolio
        )
    
    def _get_stat(self, stats: pd.Series, key: str, default: float = 0.0) -> float:
        """安全获取统计指标值
        
        Args:
            stats: vectorbt统计指标Series
            key: 指标名称
            default: 默认值
            
        Returns:
            指标值，如果不存在或为NaN则返回默认值
        """
        value = stats.get(key, default)
        if pd.isna(value):
            return default
        return float(value)
    
    def run_vectorized(
        self,
        close: pd.Series,
        entries_matrix: np.ndarray,
        exits_matrix: np.ndarray,
        param_list: List[Dict[str, Any]],
        factor_matrix: Optional[np.ndarray] = None,
        short_entries_matrix: Optional[np.ndarray] = None,
        short_exits_matrix: Optional[np.ndarray] = None,
    ) -> List[BacktestResult]:
        """
        向量化批量回测
        
        利用 vectorbt 的广播特性，一次性回测所有参数组合。
        当 entries/exits 是 2D 数组时，vectorbt 会自动广播价格数据，
        同时回测所有参数组合。
        
        Args:
            close: 收盘价序列 (pd.Series)
            entries_matrix: 入场信号矩阵 (n_timestamps, n_params)
            exits_matrix: 出场信号矩阵 (n_timestamps, n_params)
            param_list: 参数列表，长度等于 n_params
            factor_matrix: 因子值矩阵（可选），用于 RankIC 计算
            short_entries_matrix: 做空入场信号矩阵（可选）
            short_exits_matrix: 做空出场信号矩阵（可选）
            
        Returns:
            List[BacktestResult]: 回测结果列表，与 param_list 一一对应
        """
        # 构建 Portfolio 参数
        pf_kwargs = {
            'close': close,
            'entries': entries_matrix,
            'exits': exits_matrix,
            'init_cash': self.config.init_cash,
            'fees': self.config.fees,
            'slippage': self.config.slippage,
            'freq': self.config.freq,
        }
        
        # 如果提供了做空信号，使用方向感知模式
        if short_entries_matrix is not None and short_exits_matrix is not None:
            pf_kwargs['short_entries'] = short_entries_matrix
            pf_kwargs['short_exits'] = short_exits_matrix
        else:
            # 没有做空信号时，使用 direction 参数
            pf_kwargs['direction'] = self.config.direction
        
        # 使用 vectorbt 执行向量化回测
        portfolio = vbt.Portfolio.from_signals(**pf_kwargs)
        
        # 获取所有列的收益率序列
        returns_df = portfolio.returns()
        
        # 提取每列的统计指标
        results = []
        n_params = len(param_list)
        
        for i, params in enumerate(param_list):
            # 获取第 i 列的统计指标
            # 使用 column 参数获取特定列的统计，与 run() 方法保持一致
            if n_params > 1:
                stats = portfolio.stats(column=i)
            else:
                stats = portfolio.stats()
            
            # 提取关键指标，与 run() 方法保持一致
            total_return = self._get_stat(stats, 'Total Return [%]', 0) / 100
            sharpe_ratio = self._get_stat(stats, 'Sharpe Ratio', 0)
            max_drawdown = self._get_stat(stats, 'Max Drawdown [%]', 0) / 100
            win_rate = self._get_stat(stats, 'Win Rate [%]', 0) / 100
            trade_count = int(self._get_stat(stats, 'Total Trades', 0))
            
            # 获取收益率序列
            if n_params > 1 and returns_df.ndim > 1:
                returns = returns_df.iloc[:, i]
            else:
                returns = returns_df
            
            # 获取因子值
            factor_values = None
            if factor_matrix is not None:
                factor_values = factor_matrix[:, i]
            
            results.append(BacktestResult(
                params=params,
                total_return=total_return,
                sharpe_ratio=sharpe_ratio,
                max_drawdown=max_drawdown,
                win_rate=win_rate,
                trade_count=trade_count,
                factor_values=factor_values,
                returns=returns,
            ))
        
        return results
    
    def run_batch(
        self,
        close: pd.DataFrame,
        entries_matrix: np.ndarray,
        exits_matrix: np.ndarray,
        param_list: List[Dict[str, Any]],
    ) -> List[BacktestResult]:
        """
        批量回测（利用vectorbt的向量化特性）
        
        vectorbt支持2D数组广播，可以同时回测多组参数。
        entries_matrix/exits_matrix: shape = (n_timestamps, n_params)
        
        注意：此方法已被 run_vectorized() 取代，保留用于向后兼容。
        
        Args:
            close: 收盘价DataFrame
            entries_matrix: 入场信号矩阵，shape=(n_timestamps, n_params)
            exits_matrix: 出场信号矩阵，shape=(n_timestamps, n_params)
            param_list: 参数列表，长度等于n_params
            
        Returns:
            BacktestResult列表
        """
        portfolio = vbt.Portfolio.from_signals(
            close=close,
            entries=entries_matrix,
            exits=exits_matrix,
            init_cash=self.config.init_cash,
            fees=self.config.fees,
            slippage=self.config.slippage,
            freq=self.config.freq,
        )
        
        # 提取每列的统计指标
        results = []
        for i, params in enumerate(param_list):
            # 获取第i列的Portfolio
            if hasattr(portfolio, '__getitem__'):
                col_pf = portfolio[i]
            else:
                col_pf = portfolio
            
            # 获取统计指标
            if hasattr(col_pf, 'stats'):
                stats = col_pf.stats()
            else:
                stats = portfolio.stats()
            
            # 提取关键指标
            total_return = self._get_stat(stats, 'Total Return [%]', 0) / 100
            sharpe_ratio = self._get_stat(stats, 'Sharpe Ratio', 0)
            max_drawdown = self._get_stat(stats, 'Max Drawdown [%]', 0) / 100
            win_rate = self._get_stat(stats, 'Win Rate [%]', 0) / 100
            trade_count = int(self._get_stat(stats, 'Total Trades', 0))
            
            # 获取收益率序列
            returns = None
            if hasattr(col_pf, 'returns'):
                returns = col_pf.returns()
            
            results.append(BacktestResult(
                params=params,
                total_return=total_return,
                sharpe_ratio=sharpe_ratio,
                max_drawdown=max_drawdown,
                win_rate=win_rate,
                trade_count=trade_count,
                returns=returns,
            ))
        
        return results
