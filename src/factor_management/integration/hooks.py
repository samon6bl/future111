"""
Integration hooks for the Factor Management System.

提供装饰器和钩子机制，用于自动记录回测结果到因子管理系统。
"""

from __future__ import annotations

from functools import wraps
from typing import TYPE_CHECKING, Any, Callable, List, Optional, TypeVar, Union

if TYPE_CHECKING:
    from vbt_backtest.data import BacktestResult
    from factor_management.managers.backtest_manager import BacktestRecordManager

# Type variable for the decorated function's return type
T = TypeVar('T')


def record_backtest(
    factor_id: str,
    record_manager: 'BacktestRecordManager',
    notes: str = "",
    tags: Optional[List[str]] = None,
    on_error: str = "raise",
) -> Callable[[Callable[..., 'BacktestResult']], Callable[..., 'BacktestResult']]:
    """
    装饰器：自动记录回测结果到因子管理系统
    
    当被装饰的函数成功执行并返回BacktestResult时，自动创建BacktestRecord。
    
    Args:
        factor_id: 关联的因子ID
        record_manager: BacktestRecordManager实例
        notes: 回测记录备注（可选）
        tags: 回测记录标签列表（可选）
        on_error: 错误处理策略
            - "raise": 记录失败时抛出异常（默认）
            - "ignore": 记录失败时忽略，仍返回回测结果
            - "log": 记录失败时打印警告，仍返回回测结果
    
    Returns:
        装饰器函数
    
    Usage:
        from factor_management.integration import record_backtest
        from factor_management.managers.backtest_manager import BacktestRecordManager
        
        record_manager = BacktestRecordManager(db_manager)
        
        @record_backtest(factor_id="xxx", record_manager=record_manager)
        def my_backtest():
            return backtester.run_single(...)
        
        # 执行回测，结果会自动记录
        result = my_backtest()
    
    Raises:
        ValueError: 无效的on_error参数
        FactorNotFoundError: 因子不存在（当on_error="raise"时）
    """
    if on_error not in ("raise", "ignore", "log"):
        raise ValueError(f"Invalid on_error value: {on_error}. Must be 'raise', 'ignore', or 'log'")
    
    def decorator(func: Callable[..., 'BacktestResult']) -> Callable[..., 'BacktestResult']:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> 'BacktestResult':
            # Execute the backtest function
            result = func(*args, **kwargs)
            
            # Try to record the result
            try:
                record_manager.create_record(
                    factor_id=factor_id,
                    result=result,
                    notes=notes,
                    tags=tags,
                )
            except Exception as e:
                if on_error == "raise":
                    raise
                elif on_error == "log":
                    import warnings
                    warnings.warn(
                        f"Failed to record backtest result for factor {factor_id}: {e}",
                        RuntimeWarning,
                    )
                # For "ignore", we just pass through
            
            return result
        
        return wrapper
    
    return decorator


class BacktestRecorder:
    """
    回测记录器类
    
    提供更灵活的回测记录方式，支持上下文管理器和手动记录。
    
    Usage:
        # 作为上下文管理器
        recorder = BacktestRecorder(factor_id, record_manager)
        with recorder:
            result = backtester.run_single(...)
            recorder.record(result)
        
        # 手动记录
        recorder = BacktestRecorder(factor_id, record_manager)
        result = backtester.run_single(...)
        recorder.record(result, notes="Manual test")
    """
    
    def __init__(
        self,
        factor_id: str,
        record_manager: 'BacktestRecordManager',
        default_notes: str = "",
        default_tags: Optional[List[str]] = None,
    ):
        """
        初始化回测记录器
        
        Args:
            factor_id: 关联的因子ID
            record_manager: BacktestRecordManager实例
            default_notes: 默认备注
            default_tags: 默认标签列表
        """
        self.factor_id = factor_id
        self.record_manager = record_manager
        self.default_notes = default_notes
        self.default_tags = default_tags or []
        self._recorded_results: List['BacktestResult'] = []
    
    def record(
        self,
        result: 'BacktestResult',
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> 'BacktestRecord':
        """
        记录回测结果
        
        Args:
            result: BacktestResult对象
            notes: 备注（可选，使用默认值）
            tags: 标签列表（可选，使用默认值）
            
        Returns:
            BacktestRecord: 创建的回测记录
        """
        from factor_management.models.entities import BacktestRecord
        
        record = self.record_manager.create_record(
            factor_id=self.factor_id,
            result=result,
            notes=notes if notes is not None else self.default_notes,
            tags=tags if tags is not None else self.default_tags,
        )
        self._recorded_results.append(result)
        return record
    
    @property
    def recorded_count(self) -> int:
        """返回已记录的回测结果数量"""
        return len(self._recorded_results)
    
    def __enter__(self) -> 'BacktestRecorder':
        """进入上下文"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        """退出上下文，不抑制异常"""
        return False
