"""
VectorBT Backtest Framework

基于vectorbt的量化回测框架，支持并行参数网格搜索和RankIC因子评价。
"""

__version__ = "0.1.0"

from .config import BacktestConfig, ParallelConfig, FrameworkConfig, VectorizedConfig
from .data import SignalOutput, BacktestResult, PriceData, BacktestTask, SignalMatrixOutput
from .parameter_grid import ParameterGrid
from .signal import SignalGenerator, SignalFunction, ma_crossover_signal, VectorizedSignalGenerator
from .engine import BacktestEngine
from .rank_ic import RankICCalculator, RankICResult
from .executor import ParallelExecutor, ExecutionResult, ExecutionError
from .aggregator import ResultAggregator
from .backtester import VectorBTBacktester

# Causal Analysis Module
from .causal import (
    # Main entry point
    FuturesCausalAnalyzer,
    # Core components
    TickAggregator,
    Preprocessor,
    PCMCIAnalyzer,
    StabilityAnalyzer,
    CausalNetworkBuilder,
    AlphaFactorGenerator,
    CausalReportGenerator,
    # Data models - Causal edges
    CausalEdge,
    StableCausalEdge,
    # Data models - Results
    CausalAnalysisResult,
    CausalReport,
    TradingSuggestion,
    # Data models - Aggregation
    AggregationPeriod,
    AggregatedData,
    TickAggregatorConfig,
    # Data models - Preprocessing
    StationarityResult,
    CointegrationResult,
    PreprocessResult,
    PreprocessorConfig,
    # Data models - PCMCI
    WindowResult,
    PCMCIConfig,
    # Data models - Stability
    StabilityResult,
    StabilityConfig,
    # Data models - Network
    CausalNetworkConfig,
    # Data models - Alpha
    AlphaFactorResult,
)

__all__ = [
    # Main entry point
    "VectorBTBacktester",
    # Config
    "BacktestConfig",
    "ParallelConfig", 
    "FrameworkConfig",
    "VectorizedConfig",
    # Data structures
    "SignalOutput",
    "BacktestResult",
    "PriceData",
    "BacktestTask",
    "SignalMatrixOutput",
    # Components
    "ParameterGrid",
    "SignalGenerator",
    "VectorizedSignalGenerator",
    "SignalFunction",
    "ma_crossover_signal",
    "BacktestEngine",
    "RankICCalculator",
    "RankICResult",
    "ParallelExecutor",
    "ExecutionResult",
    "ExecutionError",
    "ResultAggregator",
    
    # Causal Analysis Module
    "FuturesCausalAnalyzer",
    "TickAggregator",
    "Preprocessor",
    "PCMCIAnalyzer",
    "StabilityAnalyzer",
    "CausalNetworkBuilder",
    "AlphaFactorGenerator",
    "CausalReportGenerator",
    "CausalEdge",
    "StableCausalEdge",
    "CausalAnalysisResult",
    "CausalReport",
    "TradingSuggestion",
    "AggregationPeriod",
    "AggregatedData",
    "TickAggregatorConfig",
    "StationarityResult",
    "CointegrationResult",
    "PreprocessResult",
    "PreprocessorConfig",
    "WindowResult",
    "PCMCIConfig",
    "StabilityResult",
    "StabilityConfig",
    "CausalNetworkConfig",
    "AlphaFactorResult",
]
