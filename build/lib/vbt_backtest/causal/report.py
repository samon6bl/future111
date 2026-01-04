"""
Causal Report Generator

因果分析报告生成器，生成包含因果图、强度、滞后结构和交易建议的分析报告。

Requirements:
- 7.1: 生成CausalReport对象
- 7.2: 包含因果图（NetworkX DiGraph对象）
- 7.3: 包含因果强度矩阵（val_matrix）
- 7.4: 包含滞后结构信息（lag_structure字典）
- 7.5: 包含稳定性得分（基于因果边频率的0-1分数）
- 7.6: 包含基于因果结构的交易策略建议
- 7.7: 支持LLM辅助生成交易建议
- 7.8: 支持导出为Markdown格式
- 7.9: Markdown报告包含因果网络图的Base64编码图片
"""

from __future__ import annotations

from typing import Optional, List, Any, Dict
from datetime import datetime
import numpy as np
import pandas as pd

from .models import (
    CausalReport,
    TradingSuggestion,
    StableCausalEdge,
    StabilityResult,
    AlphaFactorResult,
)


class CausalReportGenerator:
    """
    因果分析报告生成器
    
    生成包含因果图、强度、滞后结构和交易建议的分析报告。
    
    核心功能：
    1. 组装因果图、强度矩阵、滞后结构、稳定性得分
    2. 基于因果强度生成基础交易建议
    3. 支持LLM辅助生成交易建议（可选）
    4. 导出为Markdown格式，包含表格和Base64图片
    
    Usage:
        generator = CausalReportGenerator()
        report = generator.generate(
            stable_edges=stable_edges,
            causal_graph=graph,
            stability_result=stability_result,
            alpha_result=alpha_result,
            graph_base64=base64_img,
        )
        
        # 导出为Markdown
        markdown = report.to_markdown()
        
        # 使用LLM生成建议
        generator_with_llm = CausalReportGenerator(llm_parser=llm_parser)
        report = generator_with_llm.generate(..., use_llm=True)
    
    Attributes:
        llm_parser: LLMParser实例（可选，用于生成交易建议）
    """
    
    def __init__(self, llm_parser: Any = None):
        """
        初始化报告生成器
        
        Args:
            llm_parser: LLMParser实例（可选，用于LLM辅助生成交易建议）
        """
        self.llm_parser = llm_parser
    
    def generate(
        self,
        stable_edges: List[StableCausalEdge],
        causal_graph: Any,
        stability_result: StabilityResult,
        alpha_result: Optional[AlphaFactorResult] = None,
        graph_base64: Optional[str] = None,
        use_llm: bool = False,
        data_period: str = "",
        target_variable: str = "",
        val_matrix: Optional[np.ndarray] = None,
        method: Optional[Any] = None,
        analysis_time: float = 0.0,
        var_count: int = 0,
        window_count: int = 0,
        hybrid_stats: Optional[Any] = None,
        nonlinear_stats: Optional[Any] = None,
    ) -> CausalReport:
        """
        生成因果分析报告
        
        Args:
            stable_edges: 稳定因果边列表
            causal_graph: NetworkX有向图
            stability_result: 稳定性分析结果
            alpha_result: Alpha因子结果（可选）
            graph_base64: 图片Base64编码（可选）
            use_llm: 是否使用LLM生成交易建议
            data_period: 数据周期（如 "5min", "daily"）
            target_variable: 目标变量名
            val_matrix: 因果强度矩阵（可选）
            method: 分析方法（CausalMethod枚举）
            analysis_time: 分析耗时（秒）
            var_count: 分析变量数量
            window_count: 分析窗口数量
            hybrid_stats: 混合分析统计信息
            nonlinear_stats: 非线性分析统计信息
            
        Returns:
            CausalReport: 因果分析报告
        """
        # 1. 构建滞后结构
        lag_structure = self._build_lag_structure(stable_edges, target_variable)
        
        # 2. 生成交易建议
        trading_suggestions = self._generate_trading_suggestions(
            stable_edges=stable_edges,
            target_variable=target_variable,
            alpha_result=alpha_result,
            use_llm=use_llm,
        )
        
        # 3. 组装报告
        report = CausalReport(
            causal_graph=causal_graph,
            stable_edges=stable_edges,
            val_matrix=val_matrix,
            lag_structure=lag_structure,
            stability_score=stability_result.stability_score,
            edge_count=stability_result.stable_edges_count,
            trading_suggestions=trading_suggestions,
            graph_base64=graph_base64,
            created_at=datetime.now().isoformat(),
            data_period=data_period,
            target_variable=target_variable,
            method=method,
            analysis_time=analysis_time,
            var_count=var_count,
            window_count=window_count,
            hybrid_stats=hybrid_stats,
            nonlinear_stats=nonlinear_stats,
        )
        
        return report
    
    def _build_lag_structure(
        self,
        stable_edges: List[StableCausalEdge],
        target_variable: str,
    ) -> Dict[str, List[int]]:
        """
        构建滞后结构信息
        
        从稳定因果边中提取指向目标变量的滞后结构。
        
        Args:
            stable_edges: 稳定因果边列表
            target_variable: 目标变量名
            
        Returns:
            Dict[str, List[int]]: 变量 -> 滞后阶数列表的映射
        """
        lag_structure: Dict[str, List[int]] = {}
        
        for edge in stable_edges:
            # 只记录指向目标变量的边的滞后结构
            if target_variable and edge.effect == target_variable:
                cause = edge.cause
                lag = edge.lag
                
                if cause not in lag_structure:
                    lag_structure[cause] = []
                
                if lag not in lag_structure[cause]:
                    lag_structure[cause].append(lag)
        
        # 对每个变量的滞后阶数排序
        for cause in lag_structure:
            lag_structure[cause].sort()
        
        return lag_structure
    
    def _generate_trading_suggestions(
        self,
        stable_edges: List[StableCausalEdge],
        target_variable: str,
        alpha_result: Optional[AlphaFactorResult] = None,
        use_llm: bool = False,
    ) -> List[TradingSuggestion]:
        """
        生成交易建议
        
        基于因果强度生成基础建议，可选使用LLM辅助生成。
        
        Args:
            stable_edges: 稳定因果边列表
            target_variable: 目标变量名
            alpha_result: Alpha因子结果
            use_llm: 是否使用LLM生成建议
            
        Returns:
            List[TradingSuggestion]: 交易建议列表
        """
        suggestions = []
        
        # 筛选指向目标变量的因果边
        target_edges = [e for e in stable_edges if e.effect == target_variable]
        
        if not target_edges:
            # 无指向目标变量的因果边，返回中性建议
            suggestions.append(TradingSuggestion(
                signal_type="neutral",
                confidence=0.0,
                reasoning="未发现指向目标变量的稳定因果关系",
                key_factors=[],
            ))
            return suggestions
        
        # 基于因果强度生成基础建议
        base_suggestion = self._generate_base_suggestion(target_edges, alpha_result)
        suggestions.append(base_suggestion)
        
        # 如果启用LLM且有LLM解析器，生成LLM辅助建议
        if use_llm and self.llm_parser is not None:
            llm_suggestion = self._generate_llm_suggestion(
                target_edges=target_edges,
                alpha_result=alpha_result,
                target_variable=target_variable,
            )
            if llm_suggestion:
                suggestions.append(llm_suggestion)
        
        return suggestions
    
    def _generate_base_suggestion(
        self,
        target_edges: List[StableCausalEdge],
        alpha_result: Optional[AlphaFactorResult] = None,
    ) -> TradingSuggestion:
        """
        基于因果强度生成基础交易建议
        
        计算正向和负向因果强度的综合信号。
        
        Args:
            target_edges: 指向目标变量的因果边
            alpha_result: Alpha因子结果
            
        Returns:
            TradingSuggestion: 基础交易建议
        """
        # 计算正向和负向因果强度
        positive_strength = sum(
            e.avg_strength for e in target_edges if e.avg_strength > 0
        )
        negative_strength = sum(
            abs(e.avg_strength) for e in target_edges if e.avg_strength < 0
        )
        
        total_strength = positive_strength + negative_strength
        
        # 确定信号类型和置信度
        if total_strength == 0:
            signal_type = "neutral"
            confidence = 0.5
        elif positive_strength > negative_strength * 1.5:
            signal_type = "long"
            confidence = min(0.9, positive_strength / (total_strength + 0.1))
        elif negative_strength > positive_strength * 1.5:
            signal_type = "short"
            confidence = min(0.9, negative_strength / (total_strength + 0.1))
        else:
            signal_type = "neutral"
            confidence = 0.5
        
        # 提取关键因子（按强度排序取前3个）
        sorted_edges = sorted(
            target_edges,
            key=lambda x: abs(x.avg_strength),
            reverse=True
        )
        key_factors = [e.cause for e in sorted_edges[:3]]
        
        # 构建推理依据
        reasoning = self._build_reasoning(
            signal_type=signal_type,
            n_edges=len(target_edges),
            positive_strength=positive_strength,
            negative_strength=negative_strength,
            alpha_result=alpha_result,
        )
        
        return TradingSuggestion(
            signal_type=signal_type,
            confidence=confidence,
            reasoning=reasoning,
            key_factors=key_factors,
        )
    
    def _build_reasoning(
        self,
        signal_type: str,
        n_edges: int,
        positive_strength: float,
        negative_strength: float,
        alpha_result: Optional[AlphaFactorResult] = None,
    ) -> str:
        """
        构建推理依据文本
        
        Args:
            signal_type: 信号类型
            n_edges: 因果边数量
            positive_strength: 正向因果强度总和
            negative_strength: 负向因果强度总和
            alpha_result: Alpha因子结果
            
        Returns:
            str: 推理依据文本
        """
        parts = [f"基于{n_edges}个稳定因果关系的综合分析"]
        
        if signal_type == "long":
            parts.append(f"正向因果强度({positive_strength:.3f})显著高于负向({negative_strength:.3f})")
        elif signal_type == "short":
            parts.append(f"负向因果强度({negative_strength:.3f})显著高于正向({positive_strength:.3f})")
        else:
            parts.append("正负向因果强度相近，信号不明确")
        
        if alpha_result and alpha_result.correlation_with_target is not None:
            corr = alpha_result.correlation_with_target
            parts.append(f"Alpha因子与目标相关性: {corr:.3f}")
        
        return "；".join(parts)
    
    def _generate_llm_suggestion(
        self,
        target_edges: List[StableCausalEdge],
        alpha_result: Optional[AlphaFactorResult],
        target_variable: str,
    ) -> Optional[TradingSuggestion]:
        """
        使用LLM生成交易建议
        
        Args:
            target_edges: 指向目标变量的因果边
            alpha_result: Alpha因子结果
            target_variable: 目标变量名
            
        Returns:
            Optional[TradingSuggestion]: LLM生成的交易建议，失败时返回None
        """
        if self.llm_parser is None:
            return None
        
        try:
            # 构建LLM提示
            prompt = self._build_llm_prompt(
                target_edges=target_edges,
                alpha_result=alpha_result,
                target_variable=target_variable,
            )
            
            # 调用LLM（假设llm_parser有extract方法）
            if hasattr(self.llm_parser, 'extract'):
                result = self.llm_parser.extract(prompt)
                
                # 解析LLM响应
                return self._parse_llm_response(result, target_edges)
            
            return None
            
        except Exception:
            # LLM调用失败，返回None
            return None
    
    def _build_llm_prompt(
        self,
        target_edges: List[StableCausalEdge],
        alpha_result: Optional[AlphaFactorResult],
        target_variable: str,
    ) -> str:
        """
        构建LLM提示
        
        Args:
            target_edges: 指向目标变量的因果边
            alpha_result: Alpha因子结果
            target_variable: 目标变量名
            
        Returns:
            str: LLM提示文本
        """
        lines = [
            "请基于以下因果分析结果生成交易建议：",
            "",
            f"目标变量: {target_variable}",
            "",
            "稳定因果关系:",
        ]
        
        for edge in target_edges:
            lines.append(
                f"- {edge.cause} -> {edge.effect} "
                f"(滞后{edge.lag}期, 强度{edge.avg_strength:.4f}, "
                f"频率{edge.occurrence_freq:.2%})"
            )
        
        if alpha_result and alpha_result.correlation_with_target is not None:
            lines.append("")
            lines.append(f"Alpha因子与目标相关性: {alpha_result.correlation_with_target:.4f}")
        
        lines.extend([
            "",
            "请提供：",
            "1. 信号类型（long/short/neutral）",
            "2. 置信度（0-1）",
            "3. 推理依据",
            "4. 关键因子列表",
        ])
        
        return "\n".join(lines)
    
    def _parse_llm_response(
        self,
        response: Any,
        target_edges: List[StableCausalEdge],
    ) -> Optional[TradingSuggestion]:
        """
        解析LLM响应
        
        Args:
            response: LLM响应
            target_edges: 指向目标变量的因果边
            
        Returns:
            Optional[TradingSuggestion]: 解析后的交易建议
        """
        try:
            # 尝试从响应中提取信息
            if isinstance(response, dict):
                signal_type = response.get('signal_type', 'neutral')
                confidence = float(response.get('confidence', 0.5))
                reasoning = response.get('reasoning', 'LLM生成的交易建议')
                key_factors = response.get('key_factors', [])
                
                # 验证信号类型
                if signal_type not in ['long', 'short', 'neutral']:
                    signal_type = 'neutral'
                
                # 验证置信度范围
                confidence = max(0.0, min(1.0, confidence))
                
                # 如果没有关键因子，从边中提取
                if not key_factors:
                    key_factors = [e.cause for e in target_edges[:3]]
                
                return TradingSuggestion(
                    signal_type=signal_type,
                    confidence=confidence,
                    reasoning=f"[LLM] {reasoning}",
                    key_factors=key_factors,
                )
            
            return None
            
        except Exception:
            return None
    
    def generate_strength_matrix_summary(
        self,
        val_matrix: np.ndarray,
        var_names: List[str],
    ) -> str:
        """
        生成因果强度矩阵摘要
        
        Args:
            val_matrix: 因果强度矩阵 (max_lag+1, n_vars, n_vars)
            var_names: 变量名列表
            
        Returns:
            str: 强度矩阵的Markdown表格
        """
        if val_matrix is None or len(var_names) == 0:
            return "*无因果强度矩阵数据*"
        
        lines = ["| 原因 \\ 结果 |"]
        lines[0] += " | ".join(var_names) + " |"
        
        separator = "|" + "|".join(["---"] * (len(var_names) + 1)) + "|"
        lines.append(separator)
        
        # 取lag=1的强度矩阵作为主要展示
        if len(val_matrix.shape) == 3 and val_matrix.shape[0] > 1:
            matrix_2d = val_matrix[1]  # lag=1
        else:
            matrix_2d = val_matrix
        
        for i, cause in enumerate(var_names):
            row = f"| {cause} |"
            for j in range(len(var_names)):
                if i < matrix_2d.shape[0] and j < matrix_2d.shape[1]:
                    val = matrix_2d[i, j]
                    row += f" {val:.4f} |"
                else:
                    row += " - |"
            lines.append(row)
        
        return "\n".join(lines)
