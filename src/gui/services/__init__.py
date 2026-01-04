"""
GUI Services Module

服务层，封装业务逻辑调用，包括：
- backtest_service: 回测服务
- causal_service: 因果分析服务
- factor_service: 因子管理服务
"""

from __future__ import annotations

from .backtest_service import (
    # 数据类
    BacktestProgress,
    BacktestServiceResult,
    RankICMetrics,
    # 服务类
    BacktestService,
    # 策略信号函数
    rsi_signal,
    bollinger_signal,
    macd_signal,
    dual_ma_signal,
    # 工厂函数
    get_builtin_strategy_configs,
    create_backtest_service_with_builtin_strategies,
    # RankIC 提取函数
    extract_rank_ic_from_result,
    extract_rank_ic_from_dataframe,
    extract_all_rank_ic_metrics,
    get_rank_ic_summary,
    filter_by_rank_ic,
    sort_by_rank_ic,
)

from .causal_service import (
    # 数据类
    CausalEdgeInfo,
    CausalAnalysisSummary,
    CausalAnalysisServiceResult,
    # 服务类
    CausalService,
    # 相关性计算函数
    compute_correlation,
    compute_alpha_target_correlation,
    compute_lagged_correlation,
    find_optimal_lag,
    # 摘要生成辅助函数
    generate_edge_statistics,
    generate_variable_importance,
    format_summary_text,
)

from .factor_service import (
    # 数据类
    FactorInfo,
    CategoryInfo,
    BacktestRecordInfo,
    # 服务类
    FactorService,
)

__all__ = [
    # Backtest 数据类
    "BacktestProgress",
    "BacktestServiceResult",
    "RankICMetrics",
    # Backtest 服务类
    "BacktestService",
    # 策略信号函数
    "rsi_signal",
    "bollinger_signal",
    "macd_signal",
    "dual_ma_signal",
    # 工厂函数
    "get_builtin_strategy_configs",
    "create_backtest_service_with_builtin_strategies",
    # RankIC 提取函数
    "extract_rank_ic_from_result",
    "extract_rank_ic_from_dataframe",
    "extract_all_rank_ic_metrics",
    "get_rank_ic_summary",
    "filter_by_rank_ic",
    "sort_by_rank_ic",
    # Causal 数据类
    "CausalEdgeInfo",
    "CausalAnalysisSummary",
    "CausalAnalysisServiceResult",
    # Causal 服务类
    "CausalService",
    # 相关性计算函数
    "compute_correlation",
    "compute_alpha_target_correlation",
    "compute_lagged_correlation",
    "find_optimal_lag",
    # 摘要生成辅助函数
    "generate_edge_statistics",
    "generate_variable_importance",
    "format_summary_text",
    # Factor 数据类
    "FactorInfo",
    "CategoryInfo",
    "BacktestRecordInfo",
    # Factor 服务类
    "FactorService",
]
