"""
Data Preprocessor

数据预处理器，执行平稳性检验、协整分析和异常值处理。
"""

from __future__ import annotations

from typing import Optional, List, Tuple, Dict
import numpy as np
import pandas as pd

from .models import (
    PreprocessorConfig,
    PreprocessResult,
    StationarityResult,
    CointegrationResult,
)


class Preprocessor:
    """
    数据预处理器
    
    执行平稳性检验、协整分析和异常值处理。
    
    主要功能:
    - ADF平稳性检验：区分平稳/非平稳变量
    - EG协整检验：识别非平稳变量间的长期均衡关系
    - IQR异常值处理：将异常值替换为边界值
    - 优先变量池构建：为PCMCI分析提供高质量变量池
    
    Usage:
        preprocessor = Preprocessor()
        result = preprocessor.preprocess(data, target_col='close_return')
    """
    
    def __init__(self, config: Optional[PreprocessorConfig] = None):
        self.config = config or PreprocessorConfig()
    
    def preprocess(
        self,
        data: pd.DataFrame,
        target_col: str = "close_return",
    ) -> PreprocessResult:
        """
        执行完整预处理流程
        
        流程:
        1. 异常值处理 (IQR方法)
        2. 平稳性检验 (ADF检验)
        3. 协整检验 (EG检验，仅对非平稳变量)
        4. 构建优先变量池
        
        Args:
            data: 输入数据，DataFrame格式
            target_col: 目标变量列名
            
        Returns:
            PreprocessResult: 预处理结果，包含清洗后数据、平稳性结果、协整结果等
        """
        # 1. 异常值处理
        cleaned_data = self._handle_outliers(data)
        
        # 2. 平稳性检验
        stationarity_results: Dict[str, StationarityResult] = {}
        stationary_vars: List[str] = []
        non_stationary_vars: List[str] = []
        
        for col in cleaned_data.columns:
            # 跳过非数值列
            if not np.issubdtype(cleaned_data[col].dtype, np.number):
                continue
            
            result = self.test_stationarity(cleaned_data[col], col)
            stationarity_results[col] = result
            
            if result.is_stationary:
                stationary_vars.append(col)
            else:
                non_stationary_vars.append(col)
        
        # 3. 协整检验（仅对非平稳变量对执行）
        cointegration_results: List[CointegrationResult] = []
        cointegrated_pairs: List[Tuple[str, str]] = []
        
        if len(non_stationary_vars) >= 2:
            for i in range(len(non_stationary_vars)):
                for j in range(i + 1, len(non_stationary_vars)):
                    var1, var2 = non_stationary_vars[i], non_stationary_vars[j]
                    result = self.test_cointegration(
                        cleaned_data[var1], cleaned_data[var2], var1, var2
                    )
                    cointegration_results.append(result)
                    if result.is_cointegrated:
                        cointegrated_pairs.append((var1, var2))
        
        # 4. 构建优先变量池
        priority_vars = self._build_priority_pool(
            cointegrated_pairs, stationary_vars, target_col
        )
        
        return PreprocessResult(
            cleaned_data=cleaned_data,
            stationary_vars=stationary_vars,
            non_stationary_vars=non_stationary_vars,
            cointegrated_pairs=cointegrated_pairs,
            stationarity_results=stationarity_results,
            cointegration_results=cointegration_results,
            priority_vars=priority_vars,
        )
    
    def test_stationarity(self, series: pd.Series, name: str) -> StationarityResult:
        """
        ADF平稳性检验
        
        使用Augmented Dickey-Fuller检验判断时间序列是否平稳。
        
        Args:
            series: 待检验的时间序列
            name: 变量名称
            
        Returns:
            StationarityResult: 包含ADF统计量、p值、是否平稳等信息
        """
        from statsmodels.tsa.stattools import adfuller
        
        # 清理数据
        clean_series = series.dropna()
        
        # 数据量不足时返回非平稳结果
        if len(clean_series) < 20:
            return StationarityResult(
                variable=name,
                adf_statistic=0.0,
                p_value=1.0,
                is_stationary=False,
                critical_values={},
            )
        
        try:
            result = adfuller(clean_series, autolag='AIC')
            return StationarityResult(
                variable=name,
                adf_statistic=float(result[0]),
                p_value=float(result[1]),
                is_stationary=result[1] < self.config.adf_significance,
                critical_values={k: float(v) for k, v in result[4].items()},
            )
        except Exception:
            # 检验失败时返回非平稳结果
            return StationarityResult(
                variable=name,
                adf_statistic=0.0,
                p_value=1.0,
                is_stationary=False,
                critical_values={},
            )
    
    def test_cointegration(
        self, series1: pd.Series, series2: pd.Series, name1: str, name2: str
    ) -> CointegrationResult:
        """
        EG协整检验
        
        使用Engle-Granger两步法检验两个非平稳序列是否存在协整关系。
        
        Args:
            series1: 第一个时间序列
            series2: 第二个时间序列
            name1: 第一个变量名称
            name2: 第二个变量名称
            
        Returns:
            CointegrationResult: 包含协整统计量、p值、是否协整等信息
        """
        from statsmodels.tsa.stattools import coint
        
        # 对齐数据
        combined = pd.concat([series1, series2], axis=1).dropna()
        
        # 数据量不足时返回非协整结果
        if len(combined) < 30:
            return CointegrationResult(
                var1=name1,
                var2=name2,
                coint_statistic=0.0,
                p_value=1.0,
                is_cointegrated=False,
            )
        
        try:
            coint_stat, p_value, crit_values = coint(
                combined.iloc[:, 0], combined.iloc[:, 1]
            )
            return CointegrationResult(
                var1=name1,
                var2=name2,
                coint_statistic=float(coint_stat),
                p_value=float(p_value),
                is_cointegrated=p_value < self.config.coint_significance,
            )
        except Exception:
            # 检验失败时返回非协整结果
            return CointegrationResult(
                var1=name1,
                var2=name2,
                coint_statistic=0.0,
                p_value=1.0,
                is_cointegrated=False,
            )
    
    def _handle_outliers(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        异常值处理
        
        使用IQR方法识别并替换异常值。
        异常值定义：超出 [Q1 - 1.5*IQR, Q3 + 1.5*IQR] 范围的值。
        
        Args:
            data: 输入数据
            
        Returns:
            pd.DataFrame: 处理后的数据，异常值被替换为边界值
        """
        if self.config.outlier_method == "none":
            return data.copy()
        
        cleaned = data.copy()
        
        for col in cleaned.columns:
            # 跳过非数值列
            if not np.issubdtype(cleaned[col].dtype, np.number):
                continue
            
            if self.config.outlier_method == "iqr":
                q1 = cleaned[col].quantile(0.25)
                q3 = cleaned[col].quantile(0.75)
                iqr = q3 - q1
                lower = q1 - self.config.iqr_multiplier * iqr
                upper = q3 + self.config.iqr_multiplier * iqr
                cleaned[col] = cleaned[col].clip(lower, upper)
            elif self.config.outlier_method == "zscore":
                mean = cleaned[col].mean()
                std = cleaned[col].std()
                if std > 0:
                    z_scores = (cleaned[col] - mean) / std
                    # 将z-score超过3的值替换为边界值
                    lower = mean - 3 * std
                    upper = mean + 3 * std
                    cleaned[col] = cleaned[col].clip(lower, upper)
        
        return cleaned
    
    def _build_priority_pool(
        self,
        cointegrated_pairs: List[Tuple[str, str]],
        stationary_vars: List[str],
        target_col: str,
    ) -> List[str]:
        """
        构建PCMCI优先变量池
        
        优先级规则:
        1. 协整变量优先加入池（长期均衡关系更有价值）
        2. 确保目标变量在池中
        3. 如果协整变量不足，补充平稳变量
        
        Args:
            cointegrated_pairs: 协整变量对列表
            stationary_vars: 平稳变量列表
            target_col: 目标变量名
            
        Returns:
            List[str]: 优先变量池
        """
        # 优先使用协整变量
        priority = set()
        for var1, var2 in cointegrated_pairs:
            priority.add(var1)
            priority.add(var2)
        
        # 确保目标变量在池中
        if target_col not in priority:
            priority.add(target_col)
        
        # 如果协整变量不足，补充平稳变量
        if len(priority) < 3:
            for var in stationary_vars:
                if var not in priority:
                    priority.add(var)
                if len(priority) >= 5:
                    break
        
        return list(priority)
