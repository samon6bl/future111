"""
Configuration classes for the VectorBT Backtest Framework.
"""

from dataclasses import dataclass, field
from typing import Union
import numpy as np


@dataclass
class BacktestConfig:
    """回测配置"""
    init_cash: float = 100000.0
    fees: float = 0.001  # 手续费率
    slippage: float = 0.001  # 滑点
    freq: str = "1D"  # 数据频率
    direction: str = "both"  # 'longonly', 'shortonly', 'both'
    size: Union[float, np.ndarray] = np.inf  # 下单数量，np.inf表示全仓
    size_type: str = "amount"  # 'amount', 'value', 'percent'


@dataclass
class ParallelConfig:
    """并行配置"""
    n_workers: int = 4  # 并行进程数
    show_progress: bool = True


@dataclass
class VectorizedConfig:
    """向量化回测配置
    
    控制向量化回测模式的行为，包括是否启用、批次大小和内存限制。
    """
    enabled: bool = True  # 是否启用向量化模式
    batch_size: int = 1000  # 每批次最大参数组合数
    memory_limit_mb: int = 4096  # 内存限制（MB）
    
    def estimate_batch_size(self, n_timestamps: int, n_params: int) -> int:
        """
        根据内存限制估算合适的批次大小
        
        每个信号矩阵占用: n_timestamps * n_params * 1 byte (bool)
        因子矩阵占用: n_timestamps * n_params * 8 bytes (float64)
        
        Args:
            n_timestamps: 时间序列长度
            n_params: 参数组合总数
            
        Returns:
            int: 建议的批次大小
        """
        # entries (bool) + exits (bool) + factor_values (float64)
        bytes_per_param = n_timestamps * (1 + 1 + 8)
        max_params = (self.memory_limit_mb * 1024 * 1024) // bytes_per_param
        return min(self.batch_size, max(1, max_params))


@dataclass
class FrameworkConfig:
    """框架总配置"""
    backtest_config: BacktestConfig = field(default_factory=BacktestConfig)
    parallel_config: ParallelConfig = field(default_factory=ParallelConfig)
    vectorized_config: VectorizedConfig = field(default_factory=VectorizedConfig)
    rank_ic_forward_periods: int = 1
