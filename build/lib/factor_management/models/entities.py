"""
Core entity dataclasses for the Factor Management System.

包含因子、分类、回测记录、文档等核心实体定义。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional
import uuid

if TYPE_CHECKING:
    from vbt_backtest.data import BacktestResult


class FactorStatus(Enum):
    """因子状态"""
    DRAFT = "draft"           # 草稿
    ACTIVE = "active"         # 活跃
    DEPRECATED = "deprecated" # 已废弃
    ARCHIVED = "archived"     # 已归档


@dataclass
class Factor:
    """
    因子实体
    
    Attributes:
        id: 唯一标识符
        name: 因子名称（唯一）
        description: 因子描述
        category_id: 所属分类ID
        formula: 因子计算公式
        parameters: 因子参数字典
        data_requirements: 数据需求列表
        status: 因子状态
        created_at: 创建时间
        updated_at: 更新时间
        metadata: 额外元数据
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    description: str = ""
    category_id: Optional[str] = None
    formula: Optional[str] = None
    parameters: Dict[str, Any] = field(default_factory=dict)
    data_requirements: List[str] = field(default_factory=list)
    status: FactorStatus = FactorStatus.DRAFT
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Category:
    """
    因子分类
    
    支持层级结构，通过parent_id实现父子关系。
    
    Attributes:
        id: 唯一标识符
        name: 分类名称
        description: 分类描述
        parent_id: 父分类ID（None表示顶级分类）
        created_at: 创建时间
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    description: str = ""
    parent_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    
    # 预定义分类常量
    UNCATEGORIZED_ID: str = "uncategorized"
    UNCATEGORIZED_NAME: str = "Uncategorized"


@dataclass
class BacktestRecord:
    """
    回测记录
    
    存储单次回测的参数和结果指标，支持从BacktestResult自动创建。
    
    Attributes:
        id: 唯一标识符
        factor_id: 关联的因子ID
        params: 回测参数
        total_return: 总收益率
        sharpe_ratio: 夏普比率
        max_drawdown: 最大回撤
        win_rate: 胜率
        trade_count: 交易次数
        rank_ic_mean: RankIC均值
        rank_ic_std: RankIC标准差
        rank_ic_ir: RankIC信息比率
        positive_ratio: RankIC正比例
        causal_stability_score: 因果稳定性得分 (0-1)
        causal_edge_count: 稳定因果边数量
        alpha_factor_correlation: Alpha因子与目标变量的相关性
        created_at: 创建时间
        notes: 备注
        tags: 标签列表
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    factor_id: str = ""
    
    # 回测参数
    params: Dict[str, Any] = field(default_factory=dict)
    
    # 核心指标（来自BacktestResult）
    total_return: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0
    win_rate: float = 0.0
    trade_count: int = 0
    
    # RankIC指标（来自RankICResult）
    rank_ic_mean: Optional[float] = None
    rank_ic_std: Optional[float] = None
    rank_ic_ir: Optional[float] = None
    positive_ratio: Optional[float] = None
    
    # 因果分析指标（来自CausalAnalysisResult）
    causal_stability_score: Optional[float] = None
    causal_edge_count: Optional[int] = None
    alpha_factor_correlation: Optional[float] = None
    
    # 元数据
    created_at: datetime = field(default_factory=datetime.now)
    notes: str = ""
    tags: List[str] = field(default_factory=list)
    
    @classmethod
    def from_backtest_result(
        cls, 
        factor_id: str, 
        result: BacktestResult
    ) -> BacktestRecord:
        """
        从BacktestResult创建回测记录
        
        Args:
            factor_id: 关联的因子ID
            result: BacktestResult对象
            
        Returns:
            BacktestRecord: 新创建的回测记录
        """
        record = cls(
            factor_id=factor_id,
            params=result.params.copy() if result.params else {},
            total_return=result.total_return,
            sharpe_ratio=result.sharpe_ratio,
            max_drawdown=result.max_drawdown,
            win_rate=result.win_rate,
            trade_count=result.trade_count,
        )
        
        # 如果有RankIC结果，提取相关指标
        if result.rank_ic_result is not None:
            record.rank_ic_mean = result.rank_ic_result.rank_ic_mean
            record.rank_ic_std = result.rank_ic_result.rank_ic_std
            record.rank_ic_ir = result.rank_ic_result.rank_ic_ir
            record.positive_ratio = result.rank_ic_result.positive_ratio
        
        return record
    
    @classmethod
    def from_causal_result(
        cls,
        factor_id: str,
        causal_result: 'CausalAnalysisResult',
        params: Optional[Dict[str, Any]] = None,
        notes: str = "",
        tags: Optional[List[str]] = None,
    ) -> BacktestRecord:
        """
        从CausalAnalysisResult创建回测记录
        
        Args:
            factor_id: 关联的因子ID
            causal_result: CausalAnalysisResult对象
            params: 分析参数（可选）
            notes: 备注
            tags: 标签列表
            
        Returns:
            BacktestRecord: 新创建的回测记录
        """
        # 提取因果分析指标
        stability_score = None
        if causal_result.stability_result is not None:
            stability_score = causal_result.stability_result.stability_score
        
        edge_count = len(causal_result.stable_edges)
        
        alpha_correlation = None
        if causal_result.alpha_factor is not None:
            alpha_correlation = causal_result.alpha_factor.correlation_with_target
        
        return cls(
            factor_id=factor_id,
            params=params or causal_result.params.copy(),
            causal_stability_score=stability_score,
            causal_edge_count=edge_count,
            alpha_factor_correlation=alpha_correlation,
            notes=notes,
            tags=tags or [],
        )


# Type hint for CausalAnalysisResult (avoid circular import)
if TYPE_CHECKING:
    from vbt_backtest.causal.models import CausalAnalysisResult


@dataclass
class Document:
    """
    文档实体
    
    存储与回测记录关联的文档信息。
    
    Attributes:
        id: 唯一标识符
        backtest_record_id: 关联的回测记录ID
        filename: 文件名
        file_type: 文件类型（markdown, pdf, image）
        content: Markdown内容（用于全文搜索）
        file_path: 文件存储路径
        created_at: 创建时间
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    backtest_record_id: str = ""
    filename: str = ""
    file_type: str = ""  # markdown, pdf, image
    content: Optional[str] = None
    file_path: str = ""
    created_at: datetime = field(default_factory=datetime.now)
