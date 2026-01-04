"""
VectorBT Backtester - Main entry point for the framework.

整合所有组件的主入口类，提供参数网格搜索回测功能。
支持向量化回测模式和传统循环并行模式。
"""

from dataclasses import dataclass, field
from typing import Optional, Callable, Dict, Any, List
import pandas as pd

from .config import FrameworkConfig, BacktestConfig, ParallelConfig
from .data import BacktestResult, SignalOutput
from .parameter_grid import ParameterGrid
from .signal import SignalGenerator, SignalFunction, VectorizedSignalGenerator
from .engine import BacktestEngine
from .rank_ic import RankICCalculator
from .executor import ParallelExecutor, ExecutionResult
from .aggregator import ResultAggregator


def _create_backtest_task(
    signal_gen: SignalGenerator,
    engine: BacktestEngine,
    ic_calc: Optional[RankICCalculator],
    calculate_rank_ic: bool
) -> Callable[[pd.Series, Dict[str, Any]], BacktestResult]:
    """
    创建回测任务函数
    
    Args:
        signal_gen: 信号生成器
        engine: 回测引擎
        ic_calc: RankIC计算器
        calculate_rank_ic: 是否计算RankIC
        
    Returns:
        回测任务函数
    """
    def backtest_task(close: pd.Series, params: Dict[str, Any]) -> BacktestResult:
        # 生成信号
        signals = signal_gen.generate(close, params)
        
        # 执行回测
        result = engine.run(
            close=close,
            entries=signals.entries,
            exits=signals.exits,
            params=params,
            factor_values=signals.factor_values,
            short_entries=signals.short_entries,
            short_exits=signals.short_exits,
        )
        
        # 计算RankIC
        if calculate_rank_ic and signals.factor_values is not None and ic_calc is not None:
            if result.returns is not None and len(result.returns) > 0:
                ic_result = ic_calc.calculate(
                    signals.factor_values,
                    result.returns,
                    close.index
                )
                result.rank_ic_result = ic_result
        
        return result
    
    return backtest_task


@dataclass
class VectorBTBacktester:
    """
    VectorBT回测框架主类
    
    整合参数网格、信号生成、回测引擎、RankIC计算、并行执行和结果聚合，
    提供一站式参数网格搜索回测功能。
    
    Attributes:
        config: 框架配置，包含回测配置、并行配置和RankIC配置
        
    Example:
        >>> from vbt_backtest import VectorBTBacktester, ParameterGrid, ma_crossover_signal
        >>> 
        >>> # 创建回测器
        >>> backtester = VectorBTBacktester()
        >>> 
        >>> # 定义参数网格
        >>> param_grid = ParameterGrid({
        ...     'fast_period': [5, 10, 15],
        ...     'slow_period': [20, 30, 40]
        ... })
        >>> 
        >>> # 执行网格搜索
        >>> results_df = backtester.run_grid_search(
        ...     close=price_data,
        ...     signal_func=ma_crossover_signal,
        ...     param_grid=param_grid
        ... )
    """
    config: FrameworkConfig = field(default_factory=FrameworkConfig)
    
    def run_grid_search(
        self,
        close: pd.Series,
        signal_func: SignalFunction,
        param_grid: ParameterGrid,
        calculate_rank_ic: bool = True,
        use_parallel: bool = True,
        use_vectorized: Optional[bool] = None,
    ) -> pd.DataFrame:
        """
        执行参数网格搜索回测
        
        遍历所有参数组合，执行回测并计算评价指标，返回汇总结果。
        支持向量化回测模式（默认）和传统循环并行模式。
        
        Args:
            close: 收盘价序列
            signal_func: 信号生成函数，必须符合SignalFunction协议
            param_grid: 参数网格，定义搜索空间
            calculate_rank_ic: 是否计算RankIC指标，默认True
            use_parallel: 是否使用并行执行（仅在非向量化模式下生效），默认True
            use_vectorized: 是否使用向量化回测模式，None表示使用配置默认值
            
        Returns:
            pd.DataFrame: 包含所有参数组合回测结果的DataFrame，
                         列包括参数值、total_return、sharpe_ratio、
                         max_drawdown、win_rate、trade_count，
                         以及RankIC相关指标（如果calculate_rank_ic=True）
                         
        Raises:
            ValueError: 如果close为空或param_grid为空
        """
        # 参数验证
        if close is None or len(close) == 0:
            raise ValueError("close price series cannot be empty")
        
        if len(param_grid) == 0:
            raise ValueError("parameter grid cannot be empty")
        
        # 确定是否使用向量化模式
        vectorized = use_vectorized if use_vectorized is not None else self.config.vectorized_config.enabled
        
        if vectorized:
            return self._run_vectorized_grid_search(
                close, signal_func, param_grid, calculate_rank_ic
            )
        else:
            return self._run_sequential_grid_search(
                close, signal_func, param_grid, calculate_rank_ic, use_parallel
            )
    
    def _run_sequential_grid_search(
        self,
        close: pd.Series,
        signal_func: SignalFunction,
        param_grid: ParameterGrid,
        calculate_rank_ic: bool,
        use_parallel: bool,
    ) -> pd.DataFrame:
        """
        顺序/并行网格搜索实现（原有逻辑）
        
        Args:
            close: 收盘价序列
            signal_func: 信号生成函数
            param_grid: 参数网格
            calculate_rank_ic: 是否计算RankIC
            use_parallel: 是否使用并行执行
            
        Returns:
            pd.DataFrame: 回测结果DataFrame
        """
        
        # 初始化组件
        signal_gen = SignalGenerator(signal_func)
        engine = BacktestEngine(self.config.backtest_config)
        executor = ParallelExecutor(self.config.parallel_config)
        aggregator = ResultAggregator()
        
        # RankIC计算器（可选）
        ic_calc = None
        if calculate_rank_ic:
            ic_calc = RankICCalculator(
                forward_periods=self.config.rank_ic_forward_periods
            )
        
        # 创建回测任务函数
        backtest_task = _create_backtest_task(
            signal_gen, engine, ic_calc, calculate_rank_ic
        )
        
        # 获取参数组合列表
        param_list = list(param_grid)
        
        # 执行回测
        if use_parallel and self.config.parallel_config.n_workers > 1:
            execution_result = executor.execute(
                backtest_task, param_list, close
            )
        else:
            execution_result = executor.execute_sequential(
                backtest_task, param_list, close
            )
        
        # 聚合结果
        return aggregator.aggregate(execution_result.results)
    
    def _run_vectorized_grid_search(
        self,
        close: pd.Series,
        signal_func: SignalFunction,
        param_grid: ParameterGrid,
        calculate_rank_ic: bool,
    ) -> pd.DataFrame:
        """
        向量化网格搜索实现
        
        利用 vectorbt 的广播特性，一次性回测所有参数组合。
        当参数组合数量超过批次大小时，自动分批处理。
        
        Args:
            close: 收盘价序列
            signal_func: 信号生成函数
            param_grid: 参数网格
            calculate_rank_ic: 是否计算RankIC
            
        Returns:
            pd.DataFrame: 回测结果DataFrame
        """
        param_list = list(param_grid)
        
        # 根据内存限制估算批次大小
        n_timestamps = len(close)
        n_params = len(param_list)
        batch_size = self.config.vectorized_config.estimate_batch_size(
            n_timestamps, n_params
        )
        
        # 分批处理
        all_results: List[BacktestResult] = []
        for batch_start in range(0, len(param_list), batch_size):
            batch_end = min(batch_start + batch_size, len(param_list))
            batch_params = param_list[batch_start:batch_end]
            
            batch_results = self._run_vectorized_batch(
                close, signal_func, batch_params, calculate_rank_ic
            )
            all_results.extend(batch_results)
        
        # 聚合结果
        aggregator = ResultAggregator()
        return aggregator.aggregate(all_results)
    
    def _run_vectorized_batch(
        self,
        close: pd.Series,
        signal_func: SignalFunction,
        param_list: List[Dict[str, Any]],
        calculate_rank_ic: bool,
    ) -> List[BacktestResult]:
        """
        执行单批次向量化回测
        
        生成信号矩阵，执行向量化回测，并计算RankIC（如果需要）。
        
        Args:
            close: 收盘价序列
            signal_func: 信号生成函数
            param_list: 参数组合列表
            calculate_rank_ic: 是否计算RankIC
            
        Returns:
            List[BacktestResult]: 回测结果列表
        """
        # 生成信号矩阵
        vec_signal_gen = VectorizedSignalGenerator(signal_func)
        signal_output = vec_signal_gen.generate_matrix(close, param_list)
        
        # 如果有错误，输出警告
        if signal_output.has_errors:
            import warnings
            for idx, params, error in signal_output.errors:
                warnings.warn(
                    f"Signal generation failed for params {params}: {error}"
                )
        
        # 执行向量化回测
        engine = BacktestEngine(self.config.backtest_config)
        results = engine.run_vectorized(
            close=close,
            entries_matrix=signal_output.entries,
            exits_matrix=signal_output.exits,
            param_list=param_list,
            factor_matrix=signal_output.factor_values,
            short_entries_matrix=signal_output.short_entries,
            short_exits_matrix=signal_output.short_exits,
        )
        
        # 计算 RankIC（如果需要）
        if calculate_rank_ic and signal_output.factor_values is not None:
            ic_calc = RankICCalculator(
                forward_periods=self.config.rank_ic_forward_periods
            )
            for i, result in enumerate(results):
                if result.returns is not None and result.factor_values is not None:
                    # 检查因子值是否全为NaN（信号生成失败的情况）
                    if not all(pd.isna(result.factor_values)):
                        ic_result = ic_calc.calculate(
                            result.factor_values,
                            result.returns,
                            close.index
                        )
                        result.rank_ic_result = ic_result
        
        return results
    
    def run_single(
        self,
        close: pd.Series,
        signal_func: SignalFunction,
        params: Dict[str, Any],
        calculate_rank_ic: bool = True,
    ) -> BacktestResult:
        """
        执行单次回测
        
        使用指定参数执行单次回测，返回详细结果。
        
        Args:
            close: 收盘价序列
            signal_func: 信号生成函数
            params: 策略参数
            calculate_rank_ic: 是否计算RankIC指标
            
        Returns:
            BacktestResult: 回测结果对象
        """
        # 初始化组件
        signal_gen = SignalGenerator(signal_func)
        engine = BacktestEngine(self.config.backtest_config)
        
        # 生成信号
        signals = signal_gen.generate(close, params)
        
        # 执行回测
        result = engine.run(
            close=close,
            entries=signals.entries,
            exits=signals.exits,
            params=params,
            factor_values=signals.factor_values,
            short_entries=signals.short_entries,
            short_exits=signals.short_exits,
        )
        
        # 计算RankIC
        if calculate_rank_ic and signals.factor_values is not None:
            if result.returns is not None and len(result.returns) > 0:
                ic_calc = RankICCalculator(
                    forward_periods=self.config.rank_ic_forward_periods
                )
                ic_result = ic_calc.calculate(
                    signals.factor_values,
                    result.returns,
                    close.index
                )
                result.rank_ic_result = ic_result
        
        return result
    
    def get_top_results(
        self,
        results_df: pd.DataFrame,
        by: str = 'sharpe_ratio',
        n: int = 10,
        ascending: bool = False
    ) -> pd.DataFrame:
        """
        获取Top N结果
        
        Args:
            results_df: run_grid_search返回的结果DataFrame
            by: 排序依据的列名
            n: 返回的结果数量
            ascending: 是否升序排列
            
        Returns:
            pd.DataFrame: 筛选后的DataFrame
        """
        aggregator = ResultAggregator()
        return aggregator.filter_top(results_df, by=by, n=n, ascending=ascending)
    
    def export_results(
        self,
        results_df: pd.DataFrame,
        path: str,
        format: str = 'csv'
    ) -> None:
        """
        导出结果到文件
        
        Args:
            results_df: 结果DataFrame
            path: 导出文件路径
            format: 文件格式，'csv' 或 'parquet'
        """
        aggregator = ResultAggregator()
        aggregator.export(results_df, path, format)
