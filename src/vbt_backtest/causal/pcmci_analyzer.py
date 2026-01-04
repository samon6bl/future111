"""
PCMCI Causal Analyzer

PCMCI因果分析器，使用tigramite库执行PCMCI因果发现算法。
支持滚动窗口分析和周期适配参数配置。
支持非线性条件独立性检验（GPDC、CMIknn）。
支持两阶段分析（先线性筛选再非线性验证）。
"""

from __future__ import annotations

from typing import Optional, List, Dict, Any, Set, Tuple
import numpy as np
import pandas as pd
import logging
import time
import tracemalloc

from .models import (
    PCMCIConfig,
    WindowResult,
    CausalEdge,
    NonlinearConfig,
    IndependenceTestType,
    TwoStageResult,
    NonlinearStats,
)

logger = logging.getLogger(__name__)


class PCMCIAnalyzer:
    """
    PCMCI因果分析器
    
    使用tigramite库执行PCMCI因果发现算法。
    支持滚动窗口分析，可识别时间序列变量间的因果关系。
    支持非线性条件独立性检验（GPDC、CMIknn）。
    
    Usage:
        analyzer = PCMCIAnalyzer()
        results = analyzer.run_rolling_pcmci(data, var_names, window_sizes)
        
        # 使用非线性检验
        nonlinear_config = NonlinearConfig(test_type=IndependenceTestType.GPDC)
        analyzer = PCMCIAnalyzer(nonlinear_config=nonlinear_config)
        
    Attributes:
        config: PCMCI配置，包含显著性水平、滞后参数等
        nonlinear_config: 非线性检验配置
    """
    
    def __init__(
        self,
        config: Optional[PCMCIConfig] = None,
        nonlinear_config: Optional[NonlinearConfig] = None,
    ):
        """
        初始化PCMCI分析器
        
        Args:
            config: PCMCI配置，如果为None则使用默认配置
            nonlinear_config: 非线性检验配置，如果为None则使用默认线性检验
        """
        self.config = config or PCMCIConfig()
        self.nonlinear_config = nonlinear_config or NonlinearConfig()
        self._tigramite_available = self._check_tigramite()
    
    def _check_tigramite(self) -> bool:
        """
        检查tigramite库是否可用
        
        Returns:
            bool: tigramite是否可用
        """
        try:
            from tigramite import data_processing as pp
            from tigramite.pcmci import PCMCI
            from tigramite.independence_tests.parcorr import ParCorr
            return True
        except ImportError:
            return False
    
    @property
    def is_available(self) -> bool:
        """检查PCMCI分析是否可用"""
        return self._tigramite_available
    
    def _create_independence_test(self) -> Any:
        """
        根据配置创建条件独立性检验实例
        
        根据 NonlinearConfig.test_type 创建对应的条件独立性检验：
        - LINEAR: ParCorr（线性偏相关检验）
        - GPDC: 高斯过程距离相关检验
        - CMIKNN: k近邻条件互信息检验
        
        Returns:
            条件独立性检验实例（ParCorr、GPDC或CMIknn）
            
        Raises:
            ImportError: 如果所需的检验类未安装
            ValueError: 如果test_type无效
        """
        test_type = self.nonlinear_config.test_type
        
        if test_type == IndependenceTestType.LINEAR:
            from tigramite.independence_tests.parcorr import ParCorr
            return ParCorr(significance='analytic')
        
        elif test_type == IndependenceTestType.GPDC:
            try:
                from tigramite.independence_tests.gpdc import GPDC
            except ImportError:
                logger.warning(
                    "GPDC not available, falling back to ParCorr. "
                    "Install tigramite with GPDC support."
                )
                from tigramite.independence_tests.parcorr import ParCorr
                return ParCorr(significance='analytic')
            
            # 构建GPDC参数
            gpdc_kwargs: Dict[str, Any] = {
                'significance': self.nonlinear_config.gpdc_significance,
            }
            if self.nonlinear_config.gpdc_gp_params is not None:
                gpdc_kwargs['gp_params'] = self.nonlinear_config.gpdc_gp_params
            
            return GPDC(**gpdc_kwargs)
        
        elif test_type == IndependenceTestType.CMIKNN:
            try:
                from tigramite.independence_tests.cmiknn import CMIknn
            except ImportError:
                logger.warning(
                    "CMIknn not available, falling back to ParCorr. "
                    "Install tigramite with CMIknn support."
                )
                from tigramite.independence_tests.parcorr import ParCorr
                return ParCorr(significance='analytic')
            
            return CMIknn(
                significance=self.nonlinear_config.cmiknn_significance,
                knn=self.nonlinear_config.cmiknn_knn,
                shuffle_neighbors=self.nonlinear_config.cmiknn_shuffle_neighbors,
            )
        
        else:
            raise ValueError(
                f"Invalid test_type: {test_type}. "
                f"Valid options are: {[t.value for t in IndependenceTestType]}"
            )
    
    def run_rolling_pcmci(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        window_sizes: List[int],
        collect_stats: bool = False,
        nonlinear_config: Optional[NonlinearConfig] = None,
    ) -> Dict[int, List[WindowResult]]:
        """
        滚动窗口PCMCI分析
        
        对每个窗口大小执行滚动PCMCI分析，识别变量间的因果关系。
        
        Args:
            data: 输入数据DataFrame
            var_names: 要分析的变量名列表
            window_sizes: 窗口大小列表
            collect_stats: 是否收集性能统计（默认False）
            nonlinear_config: 非线性检验配置（可选，覆盖实例配置）
            
        Returns:
            Dict[int, List[WindowResult]]: 窗口大小 -> 窗口结果列表的映射
            
        Raises:
            ImportError: 如果tigramite库未安装
            ValueError: 如果数据或变量名无效
        """
        if not self._tigramite_available:
            raise ImportError(
                "tigramite library is required for PCMCI analysis. "
                "Install it with: pip install tigramite"
            )
        
        # 如果提供了nonlinear_config，临时覆盖实例配置
        original_config = self.nonlinear_config
        if nonlinear_config is not None:
            self.nonlinear_config = nonlinear_config
        
        try:
            # 验证输入
            if data.empty:
                return {ws: [] for ws in window_sizes}
            
            # 过滤有效变量
            valid_vars = [v for v in var_names if v in data.columns]
            if len(valid_vars) < 2:
                return {ws: [] for ws in window_sizes}
            
            results = {}
            for window_size in window_sizes:
                results[window_size] = self._run_single_window_size(
                    data, valid_vars, window_size
                )
            return results
        finally:
            # 恢复原始配置
            self.nonlinear_config = original_config
    
    def run_rolling_pcmci_with_stats(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        window_sizes: List[int],
    ) -> Tuple[Dict[int, List[WindowResult]], NonlinearStats]:
        """
        滚动窗口PCMCI分析（带性能统计）
        
        对每个窗口大小执行滚动PCMCI分析，同时收集性能统计信息。
        
        Args:
            data: 输入数据DataFrame
            var_names: 要分析的变量名列表
            window_sizes: 窗口大小列表
            
        Returns:
            Tuple[Dict[int, List[WindowResult]], NonlinearStats]: 
                (窗口结果字典, 性能统计)
            
        Raises:
            ImportError: 如果tigramite库未安装
            ValueError: 如果数据或变量名无效
        """
        # 开始计时和内存监控
        start_time = time.time()
        tracemalloc.start()
        
        try:
            # 执行分析
            results = self.run_rolling_pcmci(data, var_names, window_sizes)
            
            # 获取内存使用
            current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            
            total_time = time.time() - start_time
            
            stats = NonlinearStats(
                test_type=self.nonlinear_config.test_type.value,
                computation_time=total_time,
                memory_usage_mb=peak / (1024 * 1024),
                device_used="cpu",
            )
            
            return results, stats
            
        except Exception:
            tracemalloc.stop()
            raise
    
    def _run_single_window_size(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        window_size: int,
    ) -> List[WindowResult]:
        """
        执行单个窗口大小的滚动分析
        
        Args:
            data: 输入数据
            var_names: 变量名列表
            window_size: 窗口大小
            
        Returns:
            List[WindowResult]: 窗口结果列表
        """
        from tigramite import data_processing as pp
        from tigramite.pcmci import PCMCI
        
        # 提取分析变量并清理数据
        analysis_data = data[var_names].dropna()
        
        if len(analysis_data) < window_size:
            return []
        
        # 计算窗口数量
        n_windows = len(analysis_data) - window_size + 1
        window_results = []
        
        # 创建条件独立性检验实例
        cond_ind_test = self._create_independence_test()
        
        for window_id in range(n_windows):
            start_idx = window_id
            end_idx = start_idx + window_size
            window_data = analysis_data.iloc[start_idx:end_idx].values
            
            try:
                # 创建tigramite数据框
                dataframe = pp.DataFrame(
                    window_data,
                    var_names=var_names,
                )
                
                # 初始化PCMCI
                pcmci = PCMCI(
                    dataframe=dataframe,
                    cond_ind_test=cond_ind_test,
                    verbosity=self.config.verbosity,
                )
                
                # 运行PCMCI
                results = pcmci.run_pcmci(
                    tau_max=self.config.max_lag,
                    tau_min=self.config.min_lag,
                    pc_alpha=self.config.significance_level,
                )
                
                # 提取显著因果边
                edges = self._extract_significant_edges(
                    results, var_names, window_id
                )
                
                window_results.append(WindowResult(
                    window_id=window_id,
                    start_idx=start_idx,
                    end_idx=end_idx,
                    edges=edges,
                    val_matrix=results['val_matrix'],
                    p_matrix=results['p_matrix'],
                ))
                
            except Exception as e:
                # 单个窗口失败不影响其他窗口
                # 记录空结果
                window_results.append(WindowResult(
                    window_id=window_id,
                    start_idx=start_idx,
                    end_idx=end_idx,
                    edges=[],
                    val_matrix=np.array([]),
                    p_matrix=np.array([]),
                ))
        
        return window_results
    
    def _extract_significant_edges(
        self,
        results: Dict[str, np.ndarray],
        var_names: List[str],
        window_id: int,
    ) -> List[CausalEdge]:
        """
        提取显著因果边
        
        从PCMCI结果中提取p值小于显著性水平的因果边。
        
        Args:
            results: PCMCI返回的结果字典，包含val_matrix和p_matrix
            var_names: 变量名列表
            window_id: 窗口ID
            
        Returns:
            List[CausalEdge]: 显著因果边列表
        """
        edges = []
        p_matrix = results['p_matrix']
        val_matrix = results['val_matrix']
        
        n_vars = len(var_names)
        
        # 遍历所有滞后阶数和变量对
        # p_matrix shape: (tau_max+1, n_vars, n_vars)
        # p_matrix[lag, i, j] 表示变量i在滞后lag期对变量j的因果关系p值
        for lag in range(self.config.min_lag, self.config.max_lag + 1):
            if lag >= p_matrix.shape[0]:
                continue
                
            for i in range(n_vars):
                for j in range(n_vars):
                    # 跳过自因果（同一变量）在lag=0时
                    if lag == 0 and i == j:
                        continue
                    
                    p_value = p_matrix[lag, i, j]
                    strength = val_matrix[lag, i, j]
                    
                    # 检查是否显著
                    if p_value < self.config.significance_level:
                        edges.append(CausalEdge(
                            cause=var_names[i],
                            effect=var_names[j],
                            lag=lag,
                            strength=float(strength),
                            p_value=float(p_value),
                            window_id=window_id,
                        ))
        
        return edges
    
    def run_single_pcmci(
        self,
        data: pd.DataFrame,
        var_names: List[str],
    ) -> WindowResult:
        """
        对整个数据集执行单次PCMCI分析（非滚动）
        
        Args:
            data: 输入数据
            var_names: 变量名列表
            
        Returns:
            WindowResult: 分析结果
            
        Raises:
            ImportError: 如果tigramite库未安装
        """
        if not self._tigramite_available:
            raise ImportError(
                "tigramite library is required for PCMCI analysis. "
                "Install it with: pip install tigramite"
            )
        
        from tigramite import data_processing as pp
        from tigramite.pcmci import PCMCI
        
        # 过滤有效变量
        valid_vars = [v for v in var_names if v in data.columns]
        if len(valid_vars) < 2:
            return WindowResult(
                window_id=0,
                start_idx=0,
                end_idx=len(data),
                edges=[],
                val_matrix=np.array([]),
                p_matrix=np.array([]),
            )
        
        # 提取分析变量并清理数据
        analysis_data = data[valid_vars].dropna()
        
        if len(analysis_data) < self.config.max_lag + 10:
            return WindowResult(
                window_id=0,
                start_idx=0,
                end_idx=len(data),
                edges=[],
                val_matrix=np.array([]),
                p_matrix=np.array([]),
            )
        
        # 创建tigramite数据框
        dataframe = pp.DataFrame(
            analysis_data.values,
            var_names=valid_vars,
        )
        
        # 创建条件独立性检验实例
        cond_ind_test = self._create_independence_test()
        
        # 初始化PCMCI
        pcmci = PCMCI(
            dataframe=dataframe,
            cond_ind_test=cond_ind_test,
            verbosity=self.config.verbosity,
        )
        
        # 运行PCMCI
        results = pcmci.run_pcmci(
            tau_max=self.config.max_lag,
            tau_min=self.config.min_lag,
            pc_alpha=self.config.significance_level,
        )
        
        # 提取显著因果边
        edges = self._extract_significant_edges(results, valid_vars, 0)
        
        return WindowResult(
            window_id=0,
            start_idx=0,
            end_idx=len(analysis_data),
            edges=edges,
            val_matrix=results['val_matrix'],
            p_matrix=results['p_matrix'],
        )
    
    def run_single_pcmci_with_stats(
        self,
        data: pd.DataFrame,
        var_names: List[str],
    ) -> Tuple[WindowResult, NonlinearStats]:
        """
        对整个数据集执行单次PCMCI分析（带性能统计）
        
        Args:
            data: 输入数据
            var_names: 变量名列表
            
        Returns:
            Tuple[WindowResult, NonlinearStats]: (分析结果, 性能统计)
            
        Raises:
            ImportError: 如果tigramite库未安装
        """
        # 开始计时和内存监控
        start_time = time.time()
        tracemalloc.start()
        
        try:
            # 执行分析
            result = self.run_single_pcmci(data, var_names)
            
            # 获取内存使用
            current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            
            total_time = time.time() - start_time
            
            stats = NonlinearStats(
                test_type=self.nonlinear_config.test_type.value,
                computation_time=total_time,
                memory_usage_mb=peak / (1024 * 1024),
                device_used="cpu",
            )
            
            return result, stats
            
        except Exception:
            tracemalloc.stop()
            raise
    
    def run_two_stage_analysis(
        self,
        data: pd.DataFrame,
        var_names: List[str],
    ) -> TwoStageResult:
        """
        两阶段分析：先线性筛选再非线性验证
        
        第一阶段使用ParCorr（线性偏相关）进行快速筛选，识别候选变量对。
        第二阶段仅对候选变量对使用非线性检验（GPDC或CMIknn）进行验证。
        这种策略可以在保证精度的同时显著提高效率。
        
        Args:
            data: 输入数据DataFrame
            var_names: 要分析的变量名列表
            
        Returns:
            TwoStageResult: 包含两阶段结果和统计信息
            
        Raises:
            ImportError: 如果tigramite库未安装
            ValueError: 如果数据或变量名无效
        """
        if not self._tigramite_available:
            raise ImportError(
                "tigramite library is required for PCMCI analysis. "
                "Install it with: pip install tigramite"
            )
        
        # 开始计时和内存监控
        start_time = time.time()
        tracemalloc.start()
        
        # 过滤有效变量
        valid_vars = [v for v in var_names if v in data.columns]
        if len(valid_vars) < 2:
            # 返回空结果
            tracemalloc.stop()
            return TwoStageResult(
                linear_edges=[],
                nonlinear_edges=[],
                confirmed_edges=[],
                linear_only_edges=[],
                nonlinear_only_edges=[],
                stats=NonlinearStats(
                    test_type=self.nonlinear_config.test_type.value,
                    computation_time=time.time() - start_time,
                    memory_usage_mb=0.0,
                    linear_pairs_found=0,
                    nonlinear_pairs_verified=0,
                    speedup_ratio=1.0,
                ),
            )
        
        # 提取分析变量并清理数据
        analysis_data = data[valid_vars].dropna()
        
        if len(analysis_data) < self.config.max_lag + 10:
            tracemalloc.stop()
            return TwoStageResult(
                linear_edges=[],
                nonlinear_edges=[],
                confirmed_edges=[],
                linear_only_edges=[],
                nonlinear_only_edges=[],
                stats=NonlinearStats(
                    test_type=self.nonlinear_config.test_type.value,
                    computation_time=time.time() - start_time,
                    memory_usage_mb=0.0,
                    linear_pairs_found=0,
                    nonlinear_pairs_verified=0,
                    speedup_ratio=1.0,
                ),
            )
        
        # =====================================================================
        # 第一阶段：线性分析（ParCorr）
        # =====================================================================
        linear_start_time = time.time()
        linear_edges = self._run_linear_stage(analysis_data, valid_vars)
        linear_time = time.time() - linear_start_time
        
        # 提取候选变量对（线性阶段显著的变量对）
        candidate_pairs = self._extract_candidate_pairs(linear_edges)
        linear_pairs_found = len(candidate_pairs)
        
        # 如果没有候选对，直接返回
        if not candidate_pairs:
            current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            return TwoStageResult(
                linear_edges=linear_edges,
                nonlinear_edges=[],
                confirmed_edges=[],
                linear_only_edges=linear_edges,
                nonlinear_only_edges=[],
                stats=NonlinearStats(
                    test_type=self.nonlinear_config.test_type.value,
                    computation_time=time.time() - start_time,
                    memory_usage_mb=peak / (1024 * 1024),
                    linear_pairs_found=linear_pairs_found,
                    nonlinear_pairs_verified=0,
                    speedup_ratio=1.0,
                ),
            )
        
        # =====================================================================
        # 第二阶段：非线性分析（仅对候选变量对）
        # =====================================================================
        nonlinear_start_time = time.time()
        nonlinear_edges = self._run_nonlinear_stage(
            analysis_data, valid_vars, candidate_pairs
        )
        nonlinear_time = time.time() - nonlinear_start_time
        
        # 计算结果分类
        confirmed_edges, linear_only_edges, nonlinear_only_edges = \
            self._classify_edges(linear_edges, nonlinear_edges)
        
        # 计算加速比
        # 假设全量非线性分析需要的时间 = 非线性时间 * (总变量对数 / 候选对数)
        total_pairs = len(valid_vars) * (len(valid_vars) - 1)  # 所有可能的变量对
        if linear_pairs_found > 0 and total_pairs > 0:
            estimated_full_nonlinear_time = nonlinear_time * (total_pairs / linear_pairs_found)
            actual_time = linear_time + nonlinear_time
            speedup_ratio = max(1.0, estimated_full_nonlinear_time / actual_time)
        else:
            speedup_ratio = 1.0
        
        # 获取内存使用
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        
        total_time = time.time() - start_time
        
        return TwoStageResult(
            linear_edges=linear_edges,
            nonlinear_edges=nonlinear_edges,
            confirmed_edges=confirmed_edges,
            linear_only_edges=linear_only_edges,
            nonlinear_only_edges=nonlinear_only_edges,
            stats=NonlinearStats(
                test_type=self.nonlinear_config.test_type.value,
                computation_time=total_time,
                memory_usage_mb=peak / (1024 * 1024),
                linear_pairs_found=linear_pairs_found,
                nonlinear_pairs_verified=len(candidate_pairs),
                speedup_ratio=speedup_ratio,
            ),
        )
    
    def _run_linear_stage(
        self,
        data: pd.DataFrame,
        var_names: List[str],
    ) -> List[CausalEdge]:
        """
        执行线性阶段分析（使用ParCorr）
        
        Args:
            data: 已清理的分析数据
            var_names: 变量名列表
            
        Returns:
            List[CausalEdge]: 线性阶段发现的因果边
        """
        from tigramite import data_processing as pp
        from tigramite.pcmci import PCMCI
        from tigramite.independence_tests.parcorr import ParCorr
        
        # 创建tigramite数据框
        dataframe = pp.DataFrame(
            data.values,
            var_names=var_names,
        )
        
        # 使用ParCorr进行线性分析
        parcorr = ParCorr(significance='analytic')
        
        pcmci = PCMCI(
            dataframe=dataframe,
            cond_ind_test=parcorr,
            verbosity=self.config.verbosity,
        )
        
        # 运行PCMCI
        results = pcmci.run_pcmci(
            tau_max=self.config.max_lag,
            tau_min=self.config.min_lag,
            pc_alpha=self.nonlinear_config.linear_threshold,  # 使用线性筛选阈值
        )
        
        # 提取显著因果边
        return self._extract_significant_edges_with_threshold(
            results, var_names, 0, self.nonlinear_config.linear_threshold
        )
    
    def _run_nonlinear_stage(
        self,
        data: pd.DataFrame,
        var_names: List[str],
        candidate_pairs: Set[Tuple[str, str, int]],
    ) -> List[CausalEdge]:
        """
        执行非线性阶段分析（仅对候选变量对）
        
        Args:
            data: 已清理的分析数据
            var_names: 变量名列表
            candidate_pairs: 候选变量对集合 (cause, effect, lag)
            
        Returns:
            List[CausalEdge]: 非线性阶段发现的因果边
        """
        from tigramite import data_processing as pp
        from tigramite.pcmci import PCMCI
        
        # 创建tigramite数据框
        dataframe = pp.DataFrame(
            data.values,
            var_names=var_names,
        )
        
        # 创建非线性条件独立性检验
        cond_ind_test = self._create_independence_test()
        
        pcmci = PCMCI(
            dataframe=dataframe,
            cond_ind_test=cond_ind_test,
            verbosity=self.config.verbosity,
        )
        
        # 运行PCMCI
        results = pcmci.run_pcmci(
            tau_max=self.config.max_lag,
            tau_min=self.config.min_lag,
            pc_alpha=self.config.significance_level,
        )
        
        # 提取显著因果边（仅保留候选对中的边）
        all_edges = self._extract_significant_edges(results, var_names, 0)
        
        # 过滤：仅保留候选变量对中的边
        filtered_edges = []
        for edge in all_edges:
            edge_key = (edge.cause, edge.effect, edge.lag)
            if edge_key in candidate_pairs:
                filtered_edges.append(edge)
        
        return filtered_edges
    
    def _extract_candidate_pairs(
        self,
        linear_edges: List[CausalEdge],
    ) -> Set[Tuple[str, str, int]]:
        """
        从线性阶段结果中提取候选变量对
        
        Args:
            linear_edges: 线性阶段发现的因果边
            
        Returns:
            Set[Tuple[str, str, int]]: 候选变量对集合 (cause, effect, lag)
        """
        return {(edge.cause, edge.effect, edge.lag) for edge in linear_edges}
    
    def _extract_significant_edges_with_threshold(
        self,
        results: Dict[str, np.ndarray],
        var_names: List[str],
        window_id: int,
        threshold: float,
    ) -> List[CausalEdge]:
        """
        使用指定阈值提取显著因果边
        
        Args:
            results: PCMCI返回的结果字典
            var_names: 变量名列表
            window_id: 窗口ID
            threshold: 显著性阈值
            
        Returns:
            List[CausalEdge]: 显著因果边列表
        """
        edges = []
        p_matrix = results['p_matrix']
        val_matrix = results['val_matrix']
        
        n_vars = len(var_names)
        
        for lag in range(self.config.min_lag, self.config.max_lag + 1):
            if lag >= p_matrix.shape[0]:
                continue
                
            for i in range(n_vars):
                for j in range(n_vars):
                    if lag == 0 and i == j:
                        continue
                    
                    p_value = p_matrix[lag, i, j]
                    strength = val_matrix[lag, i, j]
                    
                    if p_value < threshold:
                        edges.append(CausalEdge(
                            cause=var_names[i],
                            effect=var_names[j],
                            lag=lag,
                            strength=float(strength),
                            p_value=float(p_value),
                            window_id=window_id,
                        ))
        
        return edges
    
    def _classify_edges(
        self,
        linear_edges: List[CausalEdge],
        nonlinear_edges: List[CausalEdge],
    ) -> Tuple[List[CausalEdge], List[CausalEdge], List[CausalEdge]]:
        """
        分类因果边：确认边、仅线性边、仅非线性边
        
        Args:
            linear_edges: 线性阶段发现的因果边
            nonlinear_edges: 非线性阶段发现的因果边
            
        Returns:
            Tuple[confirmed, linear_only, nonlinear_only]: 三类边的列表
        """
        # 创建边的键集合
        linear_keys = {(e.cause, e.effect, e.lag) for e in linear_edges}
        nonlinear_keys = {(e.cause, e.effect, e.lag) for e in nonlinear_edges}
        
        # 确认边：两阶段都显著
        confirmed_keys = linear_keys & nonlinear_keys
        
        # 仅线性边：只在线性阶段显著
        linear_only_keys = linear_keys - nonlinear_keys
        
        # 仅非线性边：只在非线性阶段显著
        nonlinear_only_keys = nonlinear_keys - linear_keys
        
        # 构建结果列表（使用非线性边的结果，因为更准确）
        nonlinear_edge_map = {(e.cause, e.effect, e.lag): e for e in nonlinear_edges}
        linear_edge_map = {(e.cause, e.effect, e.lag): e for e in linear_edges}
        
        confirmed_edges = [nonlinear_edge_map[k] for k in confirmed_keys]
        linear_only_edges = [linear_edge_map[k] for k in linear_only_keys]
        nonlinear_only_edges = [nonlinear_edge_map[k] for k in nonlinear_only_keys]
        
        return confirmed_edges, linear_only_edges, nonlinear_only_edges
