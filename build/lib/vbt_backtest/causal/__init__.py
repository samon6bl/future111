"""
Futures Causal Analysis Module

期货因果分析模块，使用PCMCI算法识别期货市场中变量间的稳定因果关系，
并将因果关系转化为可交易的Alpha因子。

核心功能：
1. Tick数据聚合 - 将半秒Tick数据聚合为多周期K线
2. 协整检验 - 识别变量间的长期均衡关系
3. PCMCI因果分析 - 识别短期动态因果关系
4. 稳定性检验 - 通过滚动窗口验证因果关系稳定性
5. Alpha因子生成 - 将因果关系转化为可交易信号

Usage:
    from vbt_backtest.causal import FuturesCausalAnalyzer, CausalAnalysisResult
    
    analyzer = FuturesCausalAnalyzer()
    result = analyzer.analyze(data, target_col='close_return')
"""

__version__ = "0.1.0"

# Data Models
from .models import (
    # Causal Method enum
    CausalMethod,
    # Causal Edge types
    CausalEdge,
    StableCausalEdge,
    # Result types
    CausalAnalysisResult,
    CausalReport,
    TradingSuggestion,
    # Aggregation types
    AggregationPeriod,
    AggregatedData,
    TickAggregatorConfig,
    # Preprocessing types
    StationarityResult,
    CointegrationResult,
    PreprocessResult,
    PreprocessorConfig,
    # PCMCI types
    WindowResult,
    PCMCIConfig,
    # Granger types
    GrangerResult,
    GrangerConfig,
    HybridStats,
    # Stability types
    StabilityResult,
    StabilityConfig,
    # Network types
    CausalNetworkConfig,
    # Alpha types
    AlphaFactorResult,
    # Nonlinear types
    IndependenceTestType,
    NonlinearConfig,
    DYNOTEARSConfig,
    NonlinearStats,
    TwoStageResult,
)

# Core Components
from .aggregator import TickAggregator
from .preprocessor import Preprocessor
from .pcmci_analyzer import PCMCIAnalyzer
from .granger_analyzer import GrangerAnalyzer
from .hybrid_analyzer import HybridAnalyzer
from .dynotears_analyzer import DYNOTEARSAnalyzer
from .stability import StabilityAnalyzer
from .network import CausalNetworkBuilder
from .alpha import AlphaFactorGenerator
from .report import CausalReportGenerator

# Main Entry Point
from .analyzer import FuturesCausalAnalyzer

__all__ = [
    # Main entry point
    "FuturesCausalAnalyzer",
    
    # Core components
    "TickAggregator",
    "Preprocessor",
    "PCMCIAnalyzer",
    "GrangerAnalyzer",
    "HybridAnalyzer",
    "DYNOTEARSAnalyzer",
    "StabilityAnalyzer",
    "CausalNetworkBuilder",
    "AlphaFactorGenerator",
    "CausalReportGenerator",
    
    # Data models - Causal method
    "CausalMethod",
    
    # Data models - Causal edges
    "CausalEdge",
    "StableCausalEdge",
    
    # Data models - Results
    "CausalAnalysisResult",
    "CausalReport",
    "TradingSuggestion",
    
    # Data models - Aggregation
    "AggregationPeriod",
    "AggregatedData",
    "TickAggregatorConfig",
    
    # Data models - Preprocessing
    "StationarityResult",
    "CointegrationResult",
    "PreprocessResult",
    "PreprocessorConfig",
    
    # Data models - PCMCI
    "WindowResult",
    "PCMCIConfig",
    
    # Data models - Granger
    "GrangerResult",
    "GrangerConfig",
    "HybridStats",
    
    # Data models - Stability
    "StabilityResult",
    "StabilityConfig",
    
    # Data models - Network
    "CausalNetworkConfig",
    
    # Data models - Alpha
    "AlphaFactorResult",
    
    # Data models - Nonlinear
    "IndependenceTestType",
    "NonlinearConfig",
    "DYNOTEARSConfig",
    "NonlinearStats",
    "TwoStageResult",
]
