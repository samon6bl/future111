"""
Parallel execution module for the VectorBT Backtest Framework.

实现并行回测执行器，支持多进程并行执行回测任务。
"""

from dataclasses import dataclass, field
from typing import List, Callable, Dict, Any, Optional
from concurrent.futures import ProcessPoolExecutor, as_completed
import pandas as pd

from .config import ParallelConfig
from .data import BacktestResult


@dataclass
class ExecutionError:
    """执行错误记录"""
    params: Dict[str, Any]
    error: str


@dataclass
class ExecutionResult:
    """执行结果汇总"""
    results: List[BacktestResult]
    errors: List[ExecutionError]
    
    @property
    def success_count(self) -> int:
        """成功任务数"""
        return len(self.results)
    
    @property
    def error_count(self) -> int:
        """失败任务数"""
        return len(self.errors)
    
    @property
    def total_count(self) -> int:
        """总任务数"""
        return self.success_count + self.error_count


def _execute_single_task(
    task_func: Callable,
    close: pd.Series,
    params: Dict[str, Any],
    kwargs: Dict[str, Any]
) -> BacktestResult:
    """
    执行单个回测任务（在子进程中运行）
    
    Args:
        task_func: 回测任务函数
        close: 收盘价序列
        params: 策略参数
        kwargs: 额外参数
        
    Returns:
        BacktestResult: 回测结果
    """
    return task_func(close, params, **kwargs)


@dataclass
class ParallelExecutor:
    """
    并行回测执行器
    
    使用ProcessPoolExecutor实现多进程并行执行回测任务，
    支持进度条显示和错误隔离。
    """
    config: ParallelConfig = field(default_factory=ParallelConfig)
    
    def execute(
        self,
        task_func: Callable[[pd.Series, Dict[str, Any]], BacktestResult],
        param_combinations: List[Dict[str, Any]],
        close: pd.Series,
        **kwargs
    ) -> ExecutionResult:
        """
        并行执行回测任务
        
        Args:
            task_func: 回测任务函数，签名为 (close, params, **kwargs) -> BacktestResult
            param_combinations: 参数组合列表
            close: 收盘价序列
            **kwargs: 传递给task_func的额外参数
            
        Returns:
            ExecutionResult: 包含成功结果和错误记录的执行结果
        """
        results: List[BacktestResult] = []
        errors: List[ExecutionError] = []
        
        # 如果没有任务，直接返回空结果
        if not param_combinations:
            return ExecutionResult(results=results, errors=errors)
        
        # 确定worker数量（不超过任务数）
        n_workers = min(self.config.n_workers, len(param_combinations))
        
        # 尝试导入tqdm用于进度条
        try:
            from tqdm import tqdm
            has_tqdm = True
        except ImportError:
            has_tqdm = False
        
        with ProcessPoolExecutor(max_workers=n_workers) as executor:
            # 提交所有任务
            futures = {
                executor.submit(
                    _execute_single_task,
                    task_func,
                    close,
                    params,
                    kwargs
                ): params
                for params in param_combinations
            }
            
            # 设置迭代器（带或不带进度条）
            iterator = as_completed(futures)
            if self.config.show_progress and has_tqdm:
                iterator = tqdm(
                    iterator, 
                    total=len(futures), 
                    desc="Backtesting"
                )
            
            # 收集结果
            for future in iterator:
                params = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    # 记录错误，继续执行其他任务
                    errors.append(ExecutionError(
                        params=params,
                        error=str(e)
                    ))
        
        # 输出警告信息
        if errors:
            print(f"Warning: {len(errors)} tasks failed")
            
        return ExecutionResult(results=results, errors=errors)
    
    def execute_sequential(
        self,
        task_func: Callable[[pd.Series, Dict[str, Any]], BacktestResult],
        param_combinations: List[Dict[str, Any]],
        close: pd.Series,
        **kwargs
    ) -> ExecutionResult:
        """
        顺序执行回测任务（用于调试或单进程环境）
        
        Args:
            task_func: 回测任务函数
            param_combinations: 参数组合列表
            close: 收盘价序列
            **kwargs: 传递给task_func的额外参数
            
        Returns:
            ExecutionResult: 包含成功结果和错误记录的执行结果
        """
        results: List[BacktestResult] = []
        errors: List[ExecutionError] = []
        
        # 尝试导入tqdm用于进度条
        try:
            from tqdm import tqdm
            has_tqdm = True
        except ImportError:
            has_tqdm = False
        
        iterator = param_combinations
        if self.config.show_progress and has_tqdm:
            iterator = tqdm(iterator, desc="Backtesting")
        
        for params in iterator:
            try:
                result = task_func(close, params, **kwargs)
                results.append(result)
            except Exception as e:
                errors.append(ExecutionError(
                    params=params,
                    error=str(e)
                ))
        
        if errors:
            print(f"Warning: {len(errors)} tasks failed")
            
        return ExecutionResult(results=results, errors=errors)
