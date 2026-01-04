"""
Parameter Grid module for the VectorBT Backtest Framework.

参数网格生成器，支持定义多参数搜索空间并生成所有参数组合。
"""

from dataclasses import dataclass
from typing import Dict, List, Any, Iterator
import itertools


@dataclass
class ParameterGrid:
    """
    参数网格定义和生成
    
    支持整数、浮点数和列表类型的参数值。
    自动生成所有参数组合用于网格搜索。
    
    Example:
        >>> grid = ParameterGrid({
        ...     'fast_period': [5, 10, 15],
        ...     'slow_period': [20, 30, 40],
        ...     'threshold': [0.01, 0.02]
        ... })
        >>> len(grid)
        18
        >>> for params in grid:
        ...     print(params)
    """
    params: Dict[str, List[Any]]
    
    def __post_init__(self):
        """验证参数网格"""
        if not isinstance(self.params, dict):
            raise ValueError("params must be a dictionary")
        
        for key, values in self.params.items():
            if not isinstance(values, (list, tuple)):
                raise ValueError(f"Parameter '{key}' values must be a list or tuple")
            if len(values) == 0:
                raise ValueError(f"Parameter '{key}' values cannot be empty")
    
    def __len__(self) -> int:
        """返回参数组合总数"""
        if not self.params:
            return 0
        count = 1
        for values in self.params.values():
            count *= len(values)
        return count
    
    def __iter__(self) -> Iterator[Dict[str, Any]]:
        """迭代所有参数组合"""
        if not self.params:
            return iter([])
        
        keys = list(self.params.keys())
        for values in itertools.product(*self.params.values()):
            yield dict(zip(keys, values))
    
    def estimate_combinations(self) -> int:
        """
        预估参数组合数量
        
        Returns:
            int: 参数组合总数
        """
        return len(self)
    
    def get_param_names(self) -> List[str]:
        """
        获取所有参数名称
        
        Returns:
            List[str]: 参数名称列表
        """
        return list(self.params.keys())
    
    def get_param_values(self, param_name: str) -> List[Any]:
        """
        获取指定参数的所有取值
        
        Args:
            param_name: 参数名称
            
        Returns:
            List[Any]: 参数取值列表
            
        Raises:
            KeyError: 参数名称不存在
        """
        if param_name not in self.params:
            raise KeyError(f"Parameter '{param_name}' not found in grid")
        return self.params[param_name]
