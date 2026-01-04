"""
Futures Causal Analyzer

期货因果分析核心类，整合预处理、PCMCI分析、稳定因果识别和因子转化功能。

Requirements:
- 8.1: 替代RankICCalculator作为因子评价的主要方法
- 8.2: 回测完成后包含causal_analysis_result字段
- 8.3: CausalAnalysisResult包含稳定因果边列表、因果网络、Alpha因子、CausalReport
"""

from __future__ import annotations

from typing import Optional, List, Dict, Any, Tuple
import pandas as pd
import numpy as np

from .models import (
    CausalAnalysisResult,
    CausalReport,
    CausalMethod,
    PCMCIConfig,
    PreprocessorConfig,
    StabilityConfig,
    CausalNetworkConfig,
    TickAggregatorConfig,
    GrangerConfig,
    HybridStats,
    NonlinearConfig,
    DYNOTEARSConfig,
    NonlinearStats,
    IndependenceTestType,
)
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


class FuturesCausalAnalyzer:
    """
    期货因果分析核心类
    
    整合预处理、PCMCI分析、稳定因果识别和因子转化功能。
    替代RankICCalculator作为因子评价的主要方法。
    
    核心流程：
    1. 数据预处理（平稳性检验、协整分析、异常值处理）
    2. PCMCI因果分析（滚动窗口因果发现）
    3. 稳定性检验（识别跨窗口稳定的因果关系）
    4. 因果网络构建（NetworkX有向图可视化）
    5. Alpha因子生成（基于因果关系的交易信号）
    6. 报告生成（Markdown格式的分析报告）
    
    Usage:
        analyzer = FuturesCausalAnalyzer()
        result = analyzer.analyze(data, target_col='close_return')
        
        # 多周期分析
        results = analyzer.analyze_multi_period(
            tick_data, 
            periods=['1min', '5min', '15min'],
            target_col='close_return'
        )
        
        # 使用自定义配置
        analyzer = FuturesCausalAnalyzer(
            pcmci_config=PCMCIConfig(max_lag=10),
            stability_config=StabilityConfig(frequency_threshold=0.7),
        )
    
    Attributes:
        pcmci_config: PCMCI分析配置
        preprocess_config: 预处理配置
        stability_config: 稳定性分析配置
        network_config: 因果网络配置
        preprocessor: 数据预处理器
        pcmci_analyzer: PCMCI分析器
        stability_analyzer: 稳定性分析器
        network_builder: 因果网络构建器
        alpha_generator: Alpha因子生成器
        report_generator: 报告生成器
    """
    
    # 默认窗口大小配置（按数据周期）
    DEFAULT_WINDOW_SIZES: Dict[str, List[int]] = {
        'tick_500ms': [100, 200, 500],
        '1min': [60, 120, 240],
        '5min': [48, 96, 192],
        '15min': [32, 64, 128],
        '30min': [24, 48, 96],
        '1H': [24, 48, 72],
        'daily': [20, 40, 60],
    }
    
    def __init__(
        self,
        pcmci_config: Optional[PCMCIConfig] = None,
        preprocess_config: Optional[PreprocessorConfig] = None,
        stability_config: Optional[StabilityConfig] = None,
        network_config: Optional[CausalNetworkConfig] = None,
        llm_parser: Any = None,
    ):
        """
        初始化期货因果分析器
        
        Args:
            pcmci_config: PCMCI分析配置
            preprocess_config: 预处理配置
            stability_config: 稳定性分析配置
            network_config: 因果网络配置
            llm_parser: LLM解析器（可选，用于生成交易建议）
        """
        self.pcmci_config = pcmci_config or PCMCIConfig()
        self.preprocess_config = preprocess_config or PreprocessorConfig()
        self.stability_config = stability_config or StabilityConfig()
        self.network_config = network_config or CausalNetworkConfig()
        
        # 初始化组件
        self.preprocessor = Preprocessor(self.preprocess_config)
        self.pcmci_analyzer = PCMCIAnalyzer(self.pcmci_config)
        self.stability_analyzer = StabilityAnalyzer(self.stability_config)
        self.network_builder = CausalNetworkBuilder(self.network_config)
        self.alpha_generator = AlphaFactorGenerator()
        self.report_generator = CausalReportGenerator(llm_parser=llm_parser)
        
        # 初始化格兰杰和混合分析器
        self._init_granger_analyzers()
    
    def _init_granger_analyzers(self) -> None:
        """
        初始化格兰杰和混合分析器
        
        根据PCMCIConfig中的配置创建GrangerAnalyzer和HybridAnalyzer实例。
        """
        # 创建格兰杰配置
        granger_config = GrangerConfig(
            max_lag=self.pcmci_config.max_lag,
            significance_level=self.pcmci_config.granger_threshold,
            verbose=self.pcmci_config.verbosity > 0,
        )
        
        # 初始化格兰杰分析器
        self.granger_analyzer = GrangerAnalyzer(granger_config)
        
        # 初始化混合分析器
        self.hybrid_analyzer = HybridAnalyzer(
            granger_config=granger_config,
            pcmci_config=self.pcmci_config,
        )
    
    def _determine_method(self, method: Optional[CausalMethod] = None) -> CausalMethod:
        """
        确定实际使用的分析方法
        
        处理granger_prefilter=True时自动切换到HYBRID模式。
        
        Args:
            method: 用户指定的方法（可选），如果为None则使用配置中的方法
            
        Returns:
            CausalMethod: 实际使用的分析方法
        """
        # 如果未指定方法，使用配置中的默认方法
        if method is None:
            method = self.pcmci_config.method
        
        # 如果选择PCMCI但启用了granger_prefilter，自动切换到HYBRID
        if method == CausalMethod.PCMCI and self.pcmci_config.granger_prefilter:
            return CausalMethod.HYBRID
        
        return method
    
    def analyze(
        self,
        data: pd.DataFrame,
        target_col: str = "close_return",
        var_names: Optional[List[str]] = None,
        window_sizes: Optional[List[int]] = None,
        generate_report: bool = True,
        use_llm: bool = False,
        data_period: str = "5min",
        method: Optional[CausalMethod] = None,
        nonlinear_config: Optional[NonlinearConfig] = None,
        dynotears_config: Optional[DYNOTEARSConfig] = None,
    ) -> CausalAnalysisResult:
        """
        执行完整因果分析流程
        
        串联预处理→因果分析→稳定性→网络→Alpha→报告的完整分析流程。
        支持四种分析方法：PCMCI、GRANGER、HYBRID、DYNOTEARS。
        
        Args:
            data: 输入数据DataFrame，需包含目标变量和分析变量
            target_col: 目标变量列名（默认为close_return）
            var_names: 分析变量列表（默认使用所有数值列）
            window_sizes: 滚动窗口大小列表（默认根据数据周期自动选择）
            generate_report: 是否生成报告（默认True）
            use_llm: 是否使用LLM生成交易建议（默认False）
            data_period: 数据周期（用于参数适配，如"5min", "daily"）
            method: 分析方法（可选，覆盖配置中的方法）
            nonlinear_config: 非线性检验配置（可选，用于PCMCI非线性检验）
            dynotears_config: DYNOTEARS配置（可选，用于DYNOTEARS方法）
            
        Returns:
            CausalAnalysisResult: 因果分析结果，包含：
                - stable_edges: 稳定因果边列表
                - causal_graph: NetworkX有向图
                - alpha_factor: Alpha因子结果
                - report: 因果分析报告
                - preprocess_result: 预处理结果
                - stability_result: 稳定性分析结果
                - stationary_vars: 平稳变量列表
                - cointegrated_pairs: 协整变量对列表
                - params: 分析参数配置
                - method: 使用的分析方法
                - analysis_time: 分析耗时
                - hybrid_stats: 混合分析统计（仅HYBRID模式）
                - nonlinear_stats: 非线性分析统计（仅非线性模式）
        
        Raises:
            ValueError: 如果数据为空或目标变量不存在
        """
        import time
        start_time = time.time()
        
        # 验证输入
        self._validate_input(data, target_col)
        
        # 确定实际使用的分析方法
        actual_method = self._determine_method(method)
        
        # 确定分析变量
        if var_names is None:
            var_names = self._get_numeric_columns(data)
        
        # 确保目标变量在分析变量中
        if target_col not in var_names:
            var_names = [target_col] + list(var_names)
        
        # 确定窗口大小
        if window_sizes is None:
            window_sizes = self._get_default_window_sizes(data_period, len(data))
        
        # 记录分析参数
        params = {
            'target_col': target_col,
            'var_names': var_names,
            'window_sizes': window_sizes,
            'data_period': data_period,
            'method': actual_method.value,
            'pcmci_config': {
                'max_lag': self.pcmci_config.max_lag,
                'min_lag': self.pcmci_config.min_lag,
                'significance_level': self.pcmci_config.significance_level,
            },
            'stability_config': {
                'frequency_threshold': self.stability_config.frequency_threshold,
                'min_window_count': self.stability_config.min_window_count,
            },
        }
        
        # 1. 数据预处理
        preprocess_result = self.preprocessor.preprocess(data, target_col)
        
        # 使用优先变量池（如果有协整变量）
        analysis_vars = self._select_analysis_vars(
            var_names, 
            preprocess_result.priority_vars,
            target_col
        )
        
        # 2. 根据方法选择执行因果分析
        hybrid_stats = None
        nonlinear_stats = None
        
        if actual_method == CausalMethod.DYNOTEARS:
            # DYNOTEARS分析
            window_results, nonlinear_stats = self._run_dynotears(
                preprocess_result.cleaned_data,
                analysis_vars,
                dynotears_config,
            )
        elif actual_method == CausalMethod.GRANGER:
            # 仅执行格兰杰分析
            window_results, hybrid_stats = self._run_granger_only(
                preprocess_result.cleaned_data,
                analysis_vars,
                window_sizes,
            )
        elif actual_method == CausalMethod.HYBRID:
            # 混合模式：先格兰杰筛选再PCMCI精化
            window_results, hybrid_stats = self.hybrid_analyzer.analyze(
                preprocess_result.cleaned_data,
                analysis_vars,
                window_sizes,
            )
        else:
            # 默认PCMCI分析（支持非线性检验配置）
            window_results = self.pcmci_analyzer.run_rolling_pcmci(
                data=preprocess_result.cleaned_data,
                var_names=analysis_vars,
                window_sizes=window_sizes,
                nonlinear_config=nonlinear_config,
            )
        
        # 3. 稳定性检验
        stability_result = self.stability_analyzer.identify_stable_causality(
            window_results
        )
        
        # 4. 构建因果网络
        causal_graph = self.network_builder.build_graph(
            stability_result.stable_edges
        )
        
        # 5. 生成Alpha因子
        alpha_result = self.alpha_generator.generate(
            data=preprocess_result.cleaned_data,
            stable_edges=stability_result.stable_edges,
            target_col=target_col,
        )
        
        # 6. 生成报告（可选）
        report = None
        graph_base64 = None
        
        if generate_report:
            # 生成因果网络图的Base64编码
            graph_base64 = self.network_builder.visualize(
                causal_graph,
                title=f"期货因果网络 ({data_period})",
            )
            
            # 获取因果强度矩阵（从最后一个窗口结果）
            val_matrix = self._get_val_matrix(window_results)
            
            # 计算窗口总数
            total_window_count = sum(
                len(results) for results in window_results.values()
            )
            
            report = self.report_generator.generate(
                stable_edges=stability_result.stable_edges,
                causal_graph=causal_graph,
                stability_result=stability_result,
                alpha_result=alpha_result,
                graph_base64=graph_base64,
                use_llm=use_llm,
                data_period=data_period,
                target_variable=target_col,
                val_matrix=val_matrix,
                method=actual_method,
                analysis_time=time.time() - start_time,
                var_count=len(analysis_vars),
                window_count=total_window_count,
                hybrid_stats=hybrid_stats,
            )
        
        # 计算分析耗时
        analysis_time = time.time() - start_time
        
        # 构建结果
        return CausalAnalysisResult(
            stable_edges=stability_result.stable_edges,
            causal_graph=causal_graph,
            alpha_factor=alpha_result,
            report=report,
            preprocess_result=preprocess_result,
            stability_result=stability_result,
            stationary_vars=preprocess_result.stationary_vars,
            cointegrated_pairs=preprocess_result.cointegrated_pairs,
            params=params,
            method=actual_method,
            analysis_time=analysis_time,
            hybrid_stats=hybrid_stats,
            nonlinear_stats=nonlinear_stats,
        )
    
    def analyze_multi_period(
        self,
        tick_data: pd.DataFrame,
        periods: List[str],
        target_col: str = "close_return",
        **kwargs,
    ) -> Dict[str, CausalAnalysisResult]:
        """
        多周期因果分析
        
        将Tick数据聚合为多个周期的K线，分别执行因果分析。
        
        Args:
            tick_data: Tick数据DataFrame，需包含datetime, price, volume列
            periods: 周期列表，如 ["1min", "5min", "15min"]
            target_col: 目标变量列名
            **kwargs: 传递给analyze()的其他参数
            
        Returns:
            Dict[str, CausalAnalysisResult]: 周期 -> 分析结果的映射
            
        Example:
            results = analyzer.analyze_multi_period(
                tick_data,
                periods=['1min', '5min', '15min'],
                target_col='close_return',
                generate_report=True,
            )
            
            for period, result in results.items():
                print(f"{period}: {len(result.stable_edges)} stable edges")
        """
        # 初始化Tick聚合器
        aggregator = TickAggregator()
        
        # 聚合为多周期K线
        aggregated_data = aggregator.aggregate_multi_period(tick_data, periods)
        
        results = {}
        
        for period, agg_data in aggregated_data.items():
            # 转换为DataFrame
            df = agg_data.to_dataframe()
            
            # 计算收益率作为目标变量（如果需要）
            if target_col == "close_return" and "close_return" not in df.columns:
                df["close_return"] = df["close"].pct_change()
            
            # 删除NaN行
            df = df.dropna()
            
            if len(df) < 50:
                # 数据量不足，跳过该周期
                continue
            
            # 执行因果分析
            try:
                result = self.analyze(
                    data=df,
                    target_col=target_col,
                    data_period=period,
                    **kwargs,
                )
                results[period] = result
            except Exception as e:
                # 单个周期分析失败不影响其他周期
                # 可以记录日志或返回空结果
                pass
        
        return results
    
    def _validate_input(self, data: pd.DataFrame, target_col: str) -> None:
        """
        验证输入数据
        
        Args:
            data: 输入数据
            target_col: 目标变量列名
            
        Raises:
            ValueError: 如果数据无效
        """
        if data is None or data.empty:
            raise ValueError("输入数据不能为空")
        
        if target_col not in data.columns:
            raise ValueError(f"目标变量 '{target_col}' 不在数据列中")
    
    def _get_numeric_columns(self, data: pd.DataFrame) -> List[str]:
        """
        获取所有数值列
        
        Args:
            data: 输入数据
            
        Returns:
            List[str]: 数值列名列表
        """
        numeric_cols = data.select_dtypes(include=[np.number]).columns.tolist()
        return numeric_cols
    
    def _get_default_window_sizes(
        self, 
        data_period: str, 
        data_length: int
    ) -> List[int]:
        """
        获取默认窗口大小
        
        根据数据周期和数据长度选择合适的窗口大小。
        
        Args:
            data_period: 数据周期
            data_length: 数据长度
            
        Returns:
            List[int]: 窗口大小列表
        """
        # 获取默认窗口大小
        default_sizes = self.DEFAULT_WINDOW_SIZES.get(
            data_period, 
            [50, 100, 200]
        )
        
        # 过滤掉超过数据长度的窗口
        valid_sizes = [s for s in default_sizes if s < data_length * 0.8]
        
        # 如果没有有效窗口，使用数据长度的一定比例
        if not valid_sizes:
            valid_sizes = [
                max(30, int(data_length * 0.3)),
                max(50, int(data_length * 0.5)),
            ]
        
        return valid_sizes
    
    def _select_analysis_vars(
        self,
        var_names: List[str],
        priority_vars: List[str],
        target_col: str,
    ) -> List[str]:
        """
        选择分析变量
        
        优先使用协整变量池中的变量。
        
        Args:
            var_names: 原始变量列表
            priority_vars: 优先变量池
            target_col: 目标变量
            
        Returns:
            List[str]: 最终分析变量列表
        """
        # 如果优先变量池足够大，使用优先变量
        if len(priority_vars) >= 3:
            # 确保目标变量在列表中
            if target_col not in priority_vars:
                return [target_col] + priority_vars
            return priority_vars
        
        # 否则使用原始变量列表
        return var_names
    
    def _get_val_matrix(
        self, 
        window_results: Dict[int, List]
    ) -> Optional[np.ndarray]:
        """
        从窗口结果中获取因果强度矩阵
        
        取最后一个有效窗口的val_matrix。
        
        Args:
            window_results: 窗口结果
            
        Returns:
            Optional[np.ndarray]: 因果强度矩阵
        """
        for window_size in sorted(window_results.keys(), reverse=True):
            results = window_results[window_size]
            if results:
                # 取最后一个窗口的结果
                last_result = results[-1]
                if last_result.val_matrix is not None and last_result.val_matrix.size > 0:
                    return last_result.val_matrix
        return None
    
    def _run_granger_only(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        window_sizes: List[int],
    ) -> tuple:
        """
        仅执行格兰杰分析的快速路径
        
        使用GrangerAnalyzer执行滚动窗口格兰杰分析，
        返回与PCMCI兼容的结果格式。
        
        Args:
            data: 输入数据DataFrame
            var_names: 变量名列表
            window_sizes: 窗口大小列表
            
        Returns:
            Tuple[Dict[int, List[WindowResult]], HybridStats]: 
                (窗口结果字典, 统计信息)
        """
        import time
        start_time = time.time()
        
        # 执行滚动格兰杰分析
        window_results = self.granger_analyzer.run_rolling_granger(
            data, var_names, window_sizes
        )
        
        total_time = time.time() - start_time
        n_vars = len(var_names)
        
        # 统计显著边数量
        significant_count = 0
        for ws_results in window_results.values():
            for wr in ws_results:
                significant_count += len([
                    e for e in wr.edges 
                    if e.p_value < self.pcmci_config.granger_threshold
                ])
        
        # 构建统计信息
        stats = HybridStats(
            total_var_pairs=n_vars * (n_vars - 1) if n_vars > 1 else 0,
            granger_significant_pairs=significant_count,
            pcmci_analyzed_pairs=0,  # 纯格兰杰模式不执行PCMCI
            granger_time=total_time,
            pcmci_time=0.0,
            total_time=total_time,
            speedup_ratio=1.0,  # 基准模式
        )
        
        return window_results, stats
    
    def _run_dynotears(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        dynotears_config: Optional[DYNOTEARSConfig] = None,
    ) -> Tuple[Dict[int, List], NonlinearStats]:
        """
        执行DYNOTEARS分析
        
        使用DYNOTEARSAnalyzer执行因果发现，返回与其他方法兼容的结果格式。
        
        Args:
            data: 输入数据DataFrame
            var_names: 变量名列表
            dynotears_config: DYNOTEARS配置（可选）
            
        Returns:
            Tuple[Dict[int, List[WindowResult]], NonlinearStats]: 
                (窗口结果字典, 非线性统计信息)
        """
        from .models import WindowResult
        
        # 创建DYNOTEARS分析器
        config = dynotears_config or DYNOTEARSConfig()
        dynotears_analyzer = DYNOTEARSAnalyzer(config)
        
        # 执行分析
        edges, stats = dynotears_analyzer.analyze(data, var_names)
        
        # 将结果转换为WindowResult格式（使用单个窗口）
        # DYNOTEARS不使用滚动窗口，所以我们创建一个包含所有数据的单窗口结果
        window_result = WindowResult(
            window_id=0,
            start_idx=0,
            end_idx=len(data),
            edges=edges,
            val_matrix=np.array([]),  # DYNOTEARS不提供val_matrix
            p_matrix=np.array([]),    # DYNOTEARS不提供p_matrix
        )
        
        # 返回与其他方法兼容的格式
        # 使用窗口大小0表示这是非滚动分析
        window_results = {0: [window_result]}
        
        return window_results, stats
    
    @property
    def is_pcmci_available(self) -> bool:
        """
        检查PCMCI分析是否可用
        
        Returns:
            bool: tigramite库是否已安装
        """
        return self.pcmci_analyzer.is_available
    
    def get_analysis_summary(self, result: CausalAnalysisResult) -> Dict[str, Any]:
        """
        获取分析结果摘要
        
        Args:
            result: 因果分析结果
            
        Returns:
            Dict[str, Any]: 分析摘要
        """
        summary = {
            'stable_edges_count': len(result.stable_edges),
            'stability_score': (
                result.stability_result.stability_score 
                if result.stability_result else 0.0
            ),
            'has_alpha_factor': result.alpha_factor is not None,
            'alpha_correlation': (
                result.alpha_factor.correlation_with_target
                if result.alpha_factor else None
            ),
            'stationary_vars_count': len(result.stationary_vars),
            'cointegrated_pairs_count': len(result.cointegrated_pairs),
        }
        
        # 添加关键因果关系
        if result.stable_edges:
            target_col = result.params.get('target_col', '')
            target_edges = [e for e in result.stable_edges if e.effect == target_col]
            summary['target_edges_count'] = len(target_edges)
            summary['key_causes'] = [e.cause for e in target_edges[:5]]
        
        return summary
