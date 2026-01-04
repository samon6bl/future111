"""
Backtest Service Module

回测服务模块，封装 vbt_backtest 模块调用，提供：
- BacktestProgress: 回测进度数据类
- BacktestServiceResult: 回测服务结果数据类
- BacktestService: 回测服务类
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from vbt_backtest import (
    BacktestConfig,
    BacktestResult,
    FrameworkConfig,
    ParameterGrid,
    RankICResult,
    SignalOutput,
    VectorBTBacktester,
    ma_crossover_signal,
)
from vbt_backtest.signal import SignalFunction

from ..components.parameter_form import (
    ParamConfig,
    ParamType,
    StrategyConfig,
    generate_param_grid,
)


# ============================================================================
# 内置策略信号函数
# ============================================================================

def rsi_signal(
    close: pd.Series,
    period: int = 14,
    oversold: float = 30.0,
    overbought: float = 70.0,
) -> SignalOutput:
    """RSI 超买超卖策略
    
    RSI 低于超卖线时买入，高于超买线时卖出。
    
    Args:
        close: 收盘价序列
        period: RSI 计算周期
        oversold: 超卖阈值
        overbought: 超买阈值
        
    Returns:
        SignalOutput: 包含入场、出场信号和因子值
    """
    # 计算价格变化
    delta = close.diff()
    
    # 分离涨跌
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    
    # 计算平均涨跌
    avg_gain = gain.rolling(window=period).mean()
    avg_loss = loss.rolling(window=period).mean()
    
    # 计算 RS 和 RSI
    rs = avg_gain / avg_loss.replace(0, np.inf)
    rsi = 100 - (100 / (1 + rs))
    
    # 生成信号
    # 超卖买入：RSI 从下方穿越超卖线
    entries = (rsi < oversold) & (rsi.shift(1) >= oversold)
    # 超买卖出：RSI 从上方穿越超买线
    exits = (rsi > overbought) & (rsi.shift(1) <= overbought)
    
    # 因子值：RSI 值（用于 RankIC 计算）
    factor_values = rsi.values
    
    return SignalOutput(
        entries=entries.fillna(False).values,
        exits=exits.fillna(False).values,
        factor_values=factor_values,
    )


def bollinger_signal(
    close: pd.Series,
    period: int = 20,
    std_dev: float = 2.0,
) -> SignalOutput:
    """布林带突破策略
    
    价格突破下轨时买入，突破上轨时卖出。
    
    Args:
        close: 收盘价序列
        period: 均线周期
        std_dev: 标准差倍数
        
    Returns:
        SignalOutput: 包含入场、出场信号和因子值
    """
    # 计算布林带
    middle = close.rolling(window=period).mean()
    std = close.rolling(window=period).std()
    upper = middle + std_dev * std
    lower = middle - std_dev * std
    
    # 生成信号
    # 突破下轨买入：价格从下方穿越下轨
    entries = (close > lower) & (close.shift(1) <= lower.shift(1))
    # 突破上轨卖出：价格从上方穿越上轨
    exits = (close < upper) & (close.shift(1) >= upper.shift(1))
    
    # 因子值：价格相对于中轨的位置（标准化）
    factor_values = ((close - middle) / std).values
    
    return SignalOutput(
        entries=entries.fillna(False).values,
        exits=exits.fillna(False).values,
        factor_values=factor_values,
    )


def macd_signal(
    close: pd.Series,
    fast_period: int = 12,
    slow_period: int = 26,
    signal_period: int = 9,
) -> SignalOutput:
    """MACD 策略
    
    MACD 线上穿信号线时买入，下穿时卖出。
    
    Args:
        close: 收盘价序列
        fast_period: 快速 EMA 周期
        slow_period: 慢速 EMA 周期
        signal_period: 信号线周期
        
    Returns:
        SignalOutput: 包含入场、出场信号和因子值
    """
    # 计算 EMA
    fast_ema = close.ewm(span=fast_period, adjust=False).mean()
    slow_ema = close.ewm(span=slow_period, adjust=False).mean()
    
    # 计算 MACD 线和信号线
    macd_line = fast_ema - slow_ema
    signal_line = macd_line.ewm(span=signal_period, adjust=False).mean()
    
    # 生成信号
    # 金叉买入：MACD 线上穿信号线
    entries = (macd_line > signal_line) & (macd_line.shift(1) <= signal_line.shift(1))
    # 死叉卖出：MACD 线下穿信号线
    exits = (macd_line < signal_line) & (macd_line.shift(1) >= signal_line.shift(1))
    
    # 因子值：MACD 柱状图（用于 RankIC 计算）
    factor_values = (macd_line - signal_line).values
    
    return SignalOutput(
        entries=entries.fillna(False).values,
        exits=exits.fillna(False).values,
        factor_values=factor_values,
    )


def dual_ma_signal(
    close: pd.Series,
    short_period: int = 5,
    medium_period: int = 10,
    long_period: int = 20,
) -> SignalOutput:
    """三均线策略
    
    短期均线上穿中期均线且中期均线在长期均线上方时买入，
    短期均线下穿中期均线时卖出。
    
    Args:
        close: 收盘价序列
        short_period: 短期均线周期
        medium_period: 中期均线周期
        long_period: 长期均线周期
        
    Returns:
        SignalOutput: 包含入场、出场信号和因子值
    """
    # 计算三条均线
    short_ma = close.rolling(window=short_period).mean()
    medium_ma = close.rolling(window=medium_period).mean()
    long_ma = close.rolling(window=long_period).mean()
    
    # 生成信号
    # 买入条件：短期上穿中期，且中期在长期上方
    short_cross_medium = (short_ma > medium_ma) & (short_ma.shift(1) <= medium_ma.shift(1))
    medium_above_long = medium_ma > long_ma
    entries = short_cross_medium & medium_above_long
    
    # 卖出条件：短期下穿中期
    exits = (short_ma < medium_ma) & (short_ma.shift(1) >= medium_ma.shift(1))
    
    # 因子值：短期与长期均线差（用于 RankIC 计算）
    factor_values = (short_ma - long_ma).values
    
    return SignalOutput(
        entries=entries.fillna(False).values,
        exits=exits.fillna(False).values,
        factor_values=factor_values,
    )


# ============================================================================
# 内置策略配置
# ============================================================================

def get_builtin_strategy_configs() -> List[StrategyConfig]:
    """获取内置策略配置列表（带信号函数）
    
    Returns:
        内置策略配置列表
    """
    strategies = [
        # 均线交叉策略
        StrategyConfig(
            name="ma_crossover",
            label="均线交叉",
            description="当快速均线上穿慢速均线时买入，下穿时卖出",
            signal_func=ma_crossover_signal,
            params=[
                ParamConfig(
                    name="fast_period",
                    label="快速均线周期",
                    param_type=ParamType.INT.value,
                    default=10,
                    min_value=2,
                    max_value=100,
                    step=1,
                    description="快速移动平均线的周期",
                ),
                ParamConfig(
                    name="slow_period",
                    label="慢速均线周期",
                    param_type=ParamType.INT.value,
                    default=30,
                    min_value=5,
                    max_value=200,
                    step=1,
                    description="慢速移动平均线的周期",
                ),
            ],
        ),
        # RSI 策略
        StrategyConfig(
            name="rsi",
            label="RSI 超买超卖",
            description="RSI 低于超卖线时买入，高于超买线时卖出",
            signal_func=rsi_signal,
            params=[
                ParamConfig(
                    name="period",
                    label="RSI 周期",
                    param_type=ParamType.INT.value,
                    default=14,
                    min_value=2,
                    max_value=50,
                    step=1,
                    description="RSI 计算周期",
                ),
                ParamConfig(
                    name="oversold",
                    label="超卖线",
                    param_type=ParamType.FLOAT.value,
                    default=30.0,
                    min_value=10.0,
                    max_value=50.0,
                    step=5.0,
                    description="RSI 超卖阈值",
                ),
                ParamConfig(
                    name="overbought",
                    label="超买线",
                    param_type=ParamType.FLOAT.value,
                    default=70.0,
                    min_value=50.0,
                    max_value=90.0,
                    step=5.0,
                    description="RSI 超买阈值",
                ),
            ],
        ),
        # 布林带策略
        StrategyConfig(
            name="bollinger",
            label="布林带突破",
            description="价格突破下轨时买入，突破上轨时卖出",
            signal_func=bollinger_signal,
            params=[
                ParamConfig(
                    name="period",
                    label="均线周期",
                    param_type=ParamType.INT.value,
                    default=20,
                    min_value=5,
                    max_value=100,
                    step=1,
                    description="布林带中轨（移动平均线）周期",
                ),
                ParamConfig(
                    name="std_dev",
                    label="标准差倍数",
                    param_type=ParamType.FLOAT.value,
                    default=2.0,
                    min_value=1.0,
                    max_value=4.0,
                    step=0.5,
                    description="布林带宽度（标准差倍数）",
                ),
            ],
        ),
        # MACD 策略
        StrategyConfig(
            name="macd",
            label="MACD 金叉死叉",
            description="MACD 线上穿信号线时买入，下穿时卖出",
            signal_func=macd_signal,
            params=[
                ParamConfig(
                    name="fast_period",
                    label="快速 EMA 周期",
                    param_type=ParamType.INT.value,
                    default=12,
                    min_value=2,
                    max_value=50,
                    step=1,
                    description="快速 EMA 周期",
                ),
                ParamConfig(
                    name="slow_period",
                    label="慢速 EMA 周期",
                    param_type=ParamType.INT.value,
                    default=26,
                    min_value=10,
                    max_value=100,
                    step=1,
                    description="慢速 EMA 周期",
                ),
                ParamConfig(
                    name="signal_period",
                    label="信号线周期",
                    param_type=ParamType.INT.value,
                    default=9,
                    min_value=2,
                    max_value=30,
                    step=1,
                    description="信号线 EMA 周期",
                ),
            ],
        ),
        # 三均线策略
        StrategyConfig(
            name="dual_ma",
            label="三均线系统",
            description="短期均线上穿中期均线且中期在长期上方时买入",
            signal_func=dual_ma_signal,
            params=[
                ParamConfig(
                    name="short_period",
                    label="短期均线周期",
                    param_type=ParamType.INT.value,
                    default=5,
                    min_value=2,
                    max_value=30,
                    step=1,
                    description="短期移动平均线周期",
                ),
                ParamConfig(
                    name="medium_period",
                    label="中期均线周期",
                    param_type=ParamType.INT.value,
                    default=10,
                    min_value=5,
                    max_value=50,
                    step=1,
                    description="中期移动平均线周期",
                ),
                ParamConfig(
                    name="long_period",
                    label="长期均线周期",
                    param_type=ParamType.INT.value,
                    default=20,
                    min_value=10,
                    max_value=100,
                    step=1,
                    description="长期移动平均线周期",
                ),
            ],
        ),
    ]
    
    return strategies


def create_backtest_service_with_builtin_strategies(
    config: Optional[FrameworkConfig] = None,
) -> BacktestService:
    """创建带有内置策略的回测服务
    
    Args:
        config: 框架配置
        
    Returns:
        已注册内置策略的回测服务
    """
    service = BacktestService(config=config)
    
    # 注册所有内置策略
    for strategy in get_builtin_strategy_configs():
        service.register_strategy(strategy)
    
    return service


# ============================================================================
# RankIC 指标提取函数
# ============================================================================

@dataclass
class RankICMetrics:
    """RankIC 指标数据类
    
    Attributes:
        rank_ic_mean: RankIC 均值
        rank_ic_std: RankIC 标准差
        rank_ic_ir: 信息比率 (IR = mean / std)
        positive_ratio: RankIC 为正的比例
        rank_ic_series: RankIC 时间序列（可选）
    """
    rank_ic_mean: float
    rank_ic_std: float
    rank_ic_ir: float
    positive_ratio: float
    rank_ic_series: Optional[pd.Series] = None


def extract_rank_ic_from_result(result: BacktestResult) -> Optional[RankICMetrics]:
    """从回测结果提取 RankIC 指标
    
    Args:
        result: 回测结果对象
        
    Returns:
        RankIC 指标，如果没有 RankIC 结果则返回 None
    """
    if result.rank_ic_result is None:
        return None
    
    ic_result = result.rank_ic_result
    
    return RankICMetrics(
        rank_ic_mean=ic_result.rank_ic_mean,
        rank_ic_std=ic_result.rank_ic_std,
        rank_ic_ir=ic_result.rank_ic_ir,
        positive_ratio=ic_result.positive_ratio,
        rank_ic_series=ic_result.rank_ic_series,
    )


def extract_rank_ic_from_dataframe(
    results_df: pd.DataFrame,
    row_index: int = 0,
) -> Optional[RankICMetrics]:
    """从回测结果 DataFrame 提取指定行的 RankIC 指标
    
    Args:
        results_df: 回测结果 DataFrame
        row_index: 行索引
        
    Returns:
        RankIC 指标，如果没有 RankIC 列则返回 None
    """
    if results_df.empty:
        return None
    
    # 检查是否有 RankIC 列（使用实际的列名）
    required_cols = ["rank_ic_mean", "rank_ic_std", "rank_ic_ir", "rank_ic_positive_ratio"]
    if not all(col in results_df.columns for col in required_cols):
        return None
    
    if row_index >= len(results_df):
        return None
    
    row = results_df.iloc[row_index]
    
    return RankICMetrics(
        rank_ic_mean=float(row.get("rank_ic_mean", 0.0)),
        rank_ic_std=float(row.get("rank_ic_std", 0.0)),
        rank_ic_ir=float(row.get("rank_ic_ir", 0.0)),
        positive_ratio=float(row.get("rank_ic_positive_ratio", 0.0)),
        rank_ic_series=None,  # DataFrame 中不包含时间序列
    )


def extract_all_rank_ic_metrics(
    results_df: pd.DataFrame,
) -> List[Dict[str, Any]]:
    """从回测结果 DataFrame 提取所有行的 RankIC 指标
    
    Args:
        results_df: 回测结果 DataFrame
        
    Returns:
        RankIC 指标字典列表
    """
    if results_df.empty:
        return []
    
    # 检查是否有 RankIC 列（使用实际的列名）
    required_cols = ["rank_ic_mean", "rank_ic_std", "rank_ic_ir", "rank_ic_positive_ratio"]
    if not all(col in results_df.columns for col in required_cols):
        return []
    
    metrics_list = []
    for idx in range(len(results_df)):
        row = results_df.iloc[idx]
        
        # 提取参数列
        metric_cols = {
            "total_return", "sharpe_ratio", "max_drawdown",
            "win_rate", "trade_count",
            "rank_ic_mean", "rank_ic_std", "rank_ic_ir", "rank_ic_positive_ratio",
        }
        param_cols = [c for c in results_df.columns if c not in metric_cols]
        params = {col: row[col] for col in param_cols}
        
        metrics_list.append({
            "params": params,
            "rank_ic_mean": float(row.get("rank_ic_mean", 0.0)),
            "rank_ic_std": float(row.get("rank_ic_std", 0.0)),
            "rank_ic_ir": float(row.get("rank_ic_ir", 0.0)),
            "positive_ratio": float(row.get("rank_ic_positive_ratio", 0.0)),
        })
    
    return metrics_list


def get_rank_ic_summary(results_df: pd.DataFrame) -> Dict[str, Any]:
    """获取 RankIC 指标汇总统计
    
    Args:
        results_df: 回测结果 DataFrame
        
    Returns:
        汇总统计字典
    """
    if results_df.empty:
        return {}
    
    # 检查是否有 RankIC 列
    if "rank_ic_mean" not in results_df.columns:
        return {}
    
    ic_mean_col = results_df["rank_ic_mean"]
    ic_ir_col = results_df.get("rank_ic_ir", pd.Series())
    positive_ratio_col = results_df.get("rank_ic_positive_ratio", pd.Series())
    
    return {
        "count": len(results_df),
        "ic_mean_avg": float(ic_mean_col.mean()) if len(ic_mean_col) > 0 else 0.0,
        "ic_mean_max": float(ic_mean_col.max()) if len(ic_mean_col) > 0 else 0.0,
        "ic_mean_min": float(ic_mean_col.min()) if len(ic_mean_col) > 0 else 0.0,
        "ic_ir_avg": float(ic_ir_col.mean()) if len(ic_ir_col) > 0 else 0.0,
        "ic_ir_max": float(ic_ir_col.max()) if len(ic_ir_col) > 0 else 0.0,
        "positive_ratio_avg": float(positive_ratio_col.mean()) if len(positive_ratio_col) > 0 else 0.0,
        "best_ic_mean_params": _get_best_params_by_metric(results_df, "rank_ic_mean"),
        "best_ic_ir_params": _get_best_params_by_metric(results_df, "rank_ic_ir"),
    }


def _get_best_params_by_metric(
    results_df: pd.DataFrame,
    metric: str,
) -> Dict[str, Any]:
    """根据指标获取最佳参数
    
    Args:
        results_df: 回测结果 DataFrame
        metric: 指标名称
        
    Returns:
        最佳参数字典
    """
    if results_df.empty or metric not in results_df.columns:
        return {}
    
    best_idx = results_df[metric].idxmax()
    best_row = results_df.loc[best_idx]
    
    # 提取参数列
    metric_cols = {
        "total_return", "sharpe_ratio", "max_drawdown",
        "win_rate", "trade_count",
        "rank_ic_mean", "rank_ic_std", "rank_ic_ir", "rank_ic_positive_ratio",
    }
    param_cols = [c for c in results_df.columns if c not in metric_cols]
    
    return {col: best_row[col] for col in param_cols}


def filter_by_rank_ic(
    results_df: pd.DataFrame,
    min_ic_mean: Optional[float] = None,
    min_ic_ir: Optional[float] = None,
    min_positive_ratio: Optional[float] = None,
) -> pd.DataFrame:
    """根据 RankIC 指标筛选结果
    
    Args:
        results_df: 回测结果 DataFrame
        min_ic_mean: 最小 IC 均值
        min_ic_ir: 最小 IR
        min_positive_ratio: 最小正比例
        
    Returns:
        筛选后的 DataFrame
    """
    if results_df.empty:
        return results_df
    
    mask = pd.Series([True] * len(results_df), index=results_df.index)
    
    if min_ic_mean is not None and "rank_ic_mean" in results_df.columns:
        mask &= results_df["rank_ic_mean"] >= min_ic_mean
    
    if min_ic_ir is not None and "rank_ic_ir" in results_df.columns:
        mask &= results_df["rank_ic_ir"] >= min_ic_ir
    
    if min_positive_ratio is not None and "rank_ic_positive_ratio" in results_df.columns:
        mask &= results_df["rank_ic_positive_ratio"] >= min_positive_ratio
    
    return results_df[mask]


def sort_by_rank_ic(
    results_df: pd.DataFrame,
    by: str = "rank_ic_ir",
    ascending: bool = False,
) -> pd.DataFrame:
    """根据 RankIC 指标排序结果
    
    Args:
        results_df: 回测结果 DataFrame
        by: 排序依据的列名
        ascending: 是否升序
        
    Returns:
        排序后的 DataFrame
    """
    if results_df.empty or by not in results_df.columns:
        return results_df
    
    return results_df.sort_values(by=by, ascending=ascending)


@dataclass
class BacktestProgress:
    """回测进度
    
    Attributes:
        total: 总参数组合数
        completed: 已完成数量
        current_params: 当前正在执行的参数
        elapsed_seconds: 已用时间（秒）
        estimated_remaining_seconds: 预计剩余时间（秒）
        is_cancelled: 是否已取消
        error_message: 错误信息（如果有）
    """
    total: int
    completed: int
    current_params: Dict[str, Any] = field(default_factory=dict)
    elapsed_seconds: float = 0.0
    estimated_remaining_seconds: float = 0.0
    is_cancelled: bool = False
    error_message: Optional[str] = None
    
    @property
    def progress_ratio(self) -> float:
        """进度比例 (0.0 - 1.0)"""
        if self.total == 0:
            return 1.0
        return self.completed / self.total
    
    @property
    def progress_percent(self) -> float:
        """进度百分比 (0.0 - 100.0)"""
        return self.progress_ratio * 100


@dataclass
class BacktestServiceResult:
    """回测服务结果
    
    Attributes:
        results_df: 回测结果 DataFrame
        best_params: 最佳参数组合
        best_metrics: 最佳参数的指标
        equity_curves: 净值曲线字典 (params_key -> equity Series)
        rank_ic_results: RankIC 结果字典 (params_key -> RankICResult)
        success: 是否成功
        error_message: 错误信息（如果有）
    """
    results_df: pd.DataFrame
    best_params: Dict[str, Any] = field(default_factory=dict)
    best_metrics: Dict[str, float] = field(default_factory=dict)
    equity_curves: Dict[str, pd.Series] = field(default_factory=dict)
    rank_ic_results: Dict[str, RankICResult] = field(default_factory=dict)
    success: bool = True
    error_message: Optional[str] = None


class BacktestService:
    """回测服务
    
    封装 vbt_backtest 模块调用，提供进度回调和取消功能。
    
    Attributes:
        config: 框架配置
        _cancel_flag: 取消标志
        _lock: 线程锁
    """
    
    def __init__(self, config: Optional[FrameworkConfig] = None):
        """初始化回测服务
        
        Args:
            config: 框架配置，None 时使用默认配置
        """
        self.config = config or FrameworkConfig()
        self._cancel_flag = False
        self._lock = threading.Lock()
        self._registered_strategies: Dict[str, StrategyConfig] = {}
    
    def register_strategy(self, strategy: StrategyConfig) -> None:
        """注册策略
        
        Args:
            strategy: 策略配置
        """
        self._registered_strategies[strategy.name] = strategy
    
    def get_registered_strategies(self) -> List[StrategyConfig]:
        """获取已注册的策略列表
        
        Returns:
            策略配置列表
        """
        return list(self._registered_strategies.values())
    
    def get_strategy(self, name: str) -> Optional[StrategyConfig]:
        """根据名称获取策略
        
        Args:
            name: 策略名称
            
        Returns:
            策略配置，未找到返回 None
        """
        return self._registered_strategies.get(name)
    
    def cancel(self) -> None:
        """取消当前回测"""
        with self._lock:
            self._cancel_flag = True
    
    def _is_cancelled(self) -> bool:
        """检查是否已取消"""
        with self._lock:
            return self._cancel_flag
    
    def _reset_cancel_flag(self) -> None:
        """重置取消标志"""
        with self._lock:
            self._cancel_flag = False
    
    def run_grid_search(
        self,
        close: pd.Series,
        signal_func: SignalFunction,
        param_grid: Dict[str, List[Any]],
        backtest_config: Optional[Dict[str, Any]] = None,
        progress_callback: Optional[Callable[[BacktestProgress], None]] = None,
        calculate_rank_ic: bool = True,
    ) -> BacktestServiceResult:
        """执行参数网格搜索回测
        
        Args:
            close: 收盘价序列
            signal_func: 信号生成函数
            param_grid: 参数网格
            backtest_config: 回测配置字典
            progress_callback: 进度回调函数
            calculate_rank_ic: 是否计算 RankIC
            
        Returns:
            回测服务结果
        """
        # 重置取消标志
        self._reset_cancel_flag()
        
        # 验证输入
        if close is None or len(close) == 0:
            return BacktestServiceResult(
                results_df=pd.DataFrame(),
                success=False,
                error_message="收盘价序列不能为空",
            )
        
        if not param_grid:
            return BacktestServiceResult(
                results_df=pd.DataFrame(),
                success=False,
                error_message="参数网格不能为空",
            )
        
        # 应用回测配置
        if backtest_config:
            self.config.backtest_config = BacktestConfig(
                init_cash=backtest_config.get("init_cash", 100000.0),
                fees=backtest_config.get("fees", 0.001),
                slippage=backtest_config.get("slippage", 0.001),
                direction=backtest_config.get("direction", "both"),
            )
        
        # 创建参数网格对象
        grid = ParameterGrid(param_grid)
        total_combinations = len(grid)
        
        # 初始化进度
        start_time = time.time()
        progress = BacktestProgress(
            total=total_combinations,
            completed=0,
        )
        
        if progress_callback:
            progress_callback(progress)
        
        try:
            # 创建回测器
            backtester = VectorBTBacktester(config=self.config)
            
            # 执行网格搜索
            # 注意：VectorBTBacktester 内部使用向量化回测，无法逐个报告进度
            # 这里我们在回测前后报告进度
            results_df = backtester.run_grid_search(
                close=close,
                signal_func=signal_func,
                param_grid=grid,
                calculate_rank_ic=calculate_rank_ic,
            )
            
            # 检查是否取消
            if self._is_cancelled():
                progress.is_cancelled = True
                if progress_callback:
                    progress_callback(progress)
                return BacktestServiceResult(
                    results_df=results_df,
                    success=False,
                    error_message="回测已取消",
                )
            
            # 更新进度为完成
            elapsed = time.time() - start_time
            progress.completed = total_combinations
            progress.elapsed_seconds = elapsed
            progress.estimated_remaining_seconds = 0.0
            
            if progress_callback:
                progress_callback(progress)
            
            # 提取最佳结果
            best_params, best_metrics = self._extract_best_result(results_df)
            
            # 提取净值曲线（需要重新运行单次回测获取）
            equity_curves = {}
            rank_ic_results = {}
            
            # 只为最佳参数提取净值曲线
            if best_params:
                try:
                    single_result = backtester.run_single(
                        close=close,
                        signal_func=signal_func,
                        params=best_params,
                        calculate_rank_ic=calculate_rank_ic,
                    )
                    
                    params_key = self._params_to_key(best_params)
                    
                    if single_result.portfolio is not None:
                        equity_curves[params_key] = single_result.portfolio.value()
                    
                    if single_result.rank_ic_result is not None:
                        rank_ic_results[params_key] = single_result.rank_ic_result
                        
                except Exception:
                    pass  # 忽略单次回测错误
            
            return BacktestServiceResult(
                results_df=results_df,
                best_params=best_params,
                best_metrics=best_metrics,
                equity_curves=equity_curves,
                rank_ic_results=rank_ic_results,
                success=True,
            )
            
        except Exception as e:
            progress.error_message = str(e)
            if progress_callback:
                progress_callback(progress)
            
            return BacktestServiceResult(
                results_df=pd.DataFrame(),
                success=False,
                error_message=str(e),
            )
    
    def run_single(
        self,
        close: pd.Series,
        signal_func: SignalFunction,
        params: Dict[str, Any],
        backtest_config: Optional[Dict[str, Any]] = None,
        calculate_rank_ic: bool = True,
    ) -> BacktestResult:
        """执行单次回测
        
        Args:
            close: 收盘价序列
            signal_func: 信号生成函数
            params: 策略参数
            backtest_config: 回测配置字典
            calculate_rank_ic: 是否计算 RankIC
            
        Returns:
            回测结果
        """
        # 应用回测配置
        if backtest_config:
            self.config.backtest_config = BacktestConfig(
                init_cash=backtest_config.get("init_cash", 100000.0),
                fees=backtest_config.get("fees", 0.001),
                slippage=backtest_config.get("slippage", 0.001),
                direction=backtest_config.get("direction", "both"),
            )
        
        backtester = VectorBTBacktester(config=self.config)
        return backtester.run_single(
            close=close,
            signal_func=signal_func,
            params=params,
            calculate_rank_ic=calculate_rank_ic,
        )
    
    def _extract_best_result(
        self,
        results_df: pd.DataFrame,
        metric: str = "sharpe_ratio",
    ) -> tuple[Dict[str, Any], Dict[str, float]]:
        """提取最佳结果
        
        Args:
            results_df: 回测结果 DataFrame
            metric: 排序指标
            
        Returns:
            (最佳参数, 最佳指标) 元组
        """
        if results_df.empty:
            return {}, {}
        
        # 按指标排序
        if metric not in results_df.columns:
            metric = "total_return"
        
        sorted_df = results_df.sort_values(metric, ascending=False)
        best_row = sorted_df.iloc[0]
        
        # 提取参数列（非指标列）
        metric_cols = {
            "total_return", "sharpe_ratio", "max_drawdown",
            "win_rate", "trade_count",
            "rank_ic_mean", "rank_ic_std", "rank_ic_ir", "rank_ic_positive_ratio",
        }
        param_cols = [c for c in results_df.columns if c not in metric_cols]
        
        best_params = {col: best_row[col] for col in param_cols}
        best_metrics = {
            "total_return": best_row.get("total_return", 0.0),
            "sharpe_ratio": best_row.get("sharpe_ratio", 0.0),
            "max_drawdown": best_row.get("max_drawdown", 0.0),
            "win_rate": best_row.get("win_rate", 0.0),
            "trade_count": best_row.get("trade_count", 0),
        }
        
        # 添加 RankIC 指标（如果存在）
        if "rank_ic_mean" in results_df.columns:
            best_metrics["rank_ic_mean"] = best_row.get("rank_ic_mean", 0.0)
            best_metrics["rank_ic_std"] = best_row.get("rank_ic_std", 0.0)
            best_metrics["rank_ic_ir"] = best_row.get("rank_ic_ir", 0.0)
            best_metrics["rank_ic_positive_ratio"] = best_row.get("rank_ic_positive_ratio", 0.0)
        
        return best_params, best_metrics
    
    def _params_to_key(self, params: Dict[str, Any]) -> str:
        """将参数字典转换为字符串键
        
        Args:
            params: 参数字典
            
        Returns:
            字符串键
        """
        items = sorted(params.items())
        return "_".join(f"{k}={v}" for k, v in items)
    
    def get_equity_curve(
        self,
        close: pd.Series,
        signal_func: SignalFunction,
        params: Dict[str, Any],
        backtest_config: Optional[Dict[str, Any]] = None,
    ) -> Optional[pd.Series]:
        """获取指定参数的净值曲线
        
        Args:
            close: 收盘价序列
            signal_func: 信号生成函数
            params: 策略参数
            backtest_config: 回测配置字典
            
        Returns:
            净值曲线 Series，失败返回 None
        """
        try:
            result = self.run_single(
                close=close,
                signal_func=signal_func,
                params=params,
                backtest_config=backtest_config,
                calculate_rank_ic=False,
            )
            
            if result.portfolio is not None:
                return result.portfolio.value()
            return None
            
        except Exception:
            return None
