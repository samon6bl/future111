"""
DYNOTEARS Causal Analyzer

DYNOTEARS动态因果发现分析器，支持GPU加速。
实现DYNOTEARS算法用于时序数据的因果结构学习。
"""

from __future__ import annotations

from typing import Optional, List, Tuple, Dict, Any
import numpy as np
import pandas as pd
import logging
import time
import tracemalloc
import warnings

from .models import (
    DYNOTEARSConfig,
    CausalEdge,
    NonlinearStats,
)

logger = logging.getLogger(__name__)


class DYNOTEARSAnalyzer:
    """
    DYNOTEARS 因果分析器（支持GPU）
    
    实现DYNOTEARS（Dynamic NOTEARS）算法用于时序数据的因果结构学习。
    支持CPU和GPU两种计算模式，GPU模式使用PyTorch CUDA加速。
    
    DYNOTEARS算法通过优化以下目标函数来学习因果结构：
    - 最小化预测误差
    - 满足DAG约束（无环约束）
    - L1正则化促进稀疏性
    
    Usage:
        # CPU模式
        analyzer = DYNOTEARSAnalyzer()
        edges, stats = analyzer.analyze(data, var_names)
        
        # GPU模式
        config = DYNOTEARSConfig(use_gpu=True)
        analyzer = DYNOTEARSAnalyzer(config)
        edges, stats = analyzer.analyze(data, var_names)
        
    Attributes:
        config: DYNOTEARS配置，包含正则化参数、迭代次数、GPU设置等
    """
    
    def __init__(self, config: Optional[DYNOTEARSConfig] = None):
        """
        初始化DYNOTEARS分析器
        
        Args:
            config: DYNOTEARS配置，如果为None则使用默认配置
        """
        self.config = config or DYNOTEARSConfig()
        self._gpu_available: Optional[bool] = None
        self._torch_available: Optional[bool] = None

    
    def _check_torch_available(self) -> bool:
        """
        检查PyTorch是否可用
        
        Returns:
            bool: PyTorch是否可用
        """
        if self._torch_available is None:
            try:
                import torch
                self._torch_available = True
            except ImportError:
                self._torch_available = False
        return self._torch_available
    
    def _check_gpu_availability(self) -> bool:
        """
        检查GPU（CUDA）是否可用
        
        Returns:
            bool: CUDA是否可用
        """
        if self._gpu_available is None:
            if not self._check_torch_available():
                self._gpu_available = False
            else:
                try:
                    import torch
                    self._gpu_available = torch.cuda.is_available()
                except Exception:
                    self._gpu_available = False
        return self._gpu_available
    
    @property
    def gpu_available(self) -> bool:
        """
        检查GPU是否可用
        
        Returns:
            bool: GPU（CUDA）是否可用
        """
        return self._check_gpu_availability()
    
    def analyze(
        self,
        data: pd.DataFrame,
        var_names: List[str],
    ) -> Tuple[List[CausalEdge], NonlinearStats]:
        """
        执行DYNOTEARS分析
        
        对输入数据执行DYNOTEARS因果发现算法，返回因果边列表和性能统计。
        
        Args:
            data: 输入数据DataFrame
            var_names: 要分析的变量名列表
            
        Returns:
            Tuple[List[CausalEdge], NonlinearStats]: 因果边列表和性能统计
            
        Raises:
            ValueError: 如果数据或变量名无效
        """
        # 开始计时和内存监控
        start_time = time.time()
        tracemalloc.start()
        
        # 初始化设备信息
        device_used = "cpu"
        gpu_memory_mb: Optional[float] = None
        
        # 验证输入
        if data.empty:
            tracemalloc.stop()
            return [], NonlinearStats(
                test_type="dynotears",
                computation_time=time.time() - start_time,
                memory_usage_mb=0.0,
                device_used=device_used,
            )
        
        # 过滤有效变量
        valid_vars = [v for v in var_names if v in data.columns]
        if len(valid_vars) < 2:
            tracemalloc.stop()
            return [], NonlinearStats(
                test_type="dynotears",
                computation_time=time.time() - start_time,
                memory_usage_mb=0.0,
                device_used=device_used,
            )
        
        # 提取分析变量并清理数据
        analysis_data = data[valid_vars].dropna()
        
        if len(analysis_data) < 10:  # 最小数据量要求
            tracemalloc.stop()
            return [], NonlinearStats(
                test_type="dynotears",
                computation_time=time.time() - start_time,
                memory_usage_mb=0.0,
                device_used=device_used,
            )
        
        # 转换为numpy数组
        X = analysis_data.values.astype(np.float64)
        
        # 选择计算设备
        if self.config.use_gpu and self.gpu_available:
            try:
                W, A, device_used, gpu_memory_mb = self._run_gpu(X)
            except Exception as e:
                logger.warning(
                    f"GPU execution failed, falling back to CPU: {e}"
                )
                W, A = self._run_cpu(X)
                device_used = "cpu"
        else:
            if self.config.use_gpu and not self.gpu_available:
                logger.warning(
                    "GPU requested but not available, falling back to CPU"
                )
            W, A = self._run_cpu(X)
            device_used = "cpu"
        
        # 提取因果边
        edges = self._extract_edges(W, A, valid_vars)
        
        # 获取内存使用
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        
        total_time = time.time() - start_time
        
        stats = NonlinearStats(
            test_type="dynotears",
            computation_time=total_time,
            memory_usage_mb=peak / (1024 * 1024),
            gpu_memory_mb=gpu_memory_mb,
            device_used=device_used,
        )
        
        return edges, stats

    
    def _run_cpu(self, X: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """
        CPU实现DYNOTEARS算法
        
        使用NumPy实现DYNOTEARS核心优化循环。
        
        DYNOTEARS优化目标：
        min_{W,A} 0.5 * ||X - X*W - X_lag*A||_F^2 + lambda_w*||W||_1 + lambda_a*||A||_1
        s.t. h(W) = tr(e^{W◦W}) - d = 0 (DAG约束)
        
        Args:
            X: 输入数据矩阵，shape (n_samples, n_vars)
            
        Returns:
            Tuple[np.ndarray, np.ndarray]: (W, A) 矩阵
                - W: 同期因果矩阵，shape (n_vars, n_vars)
                - A: 滞后因果矩阵，shape (n_vars, n_vars)
        """
        n_samples, n_vars = X.shape
        
        # 构建滞后数据矩阵
        X_lag = X[:-1, :]  # 滞后1期的数据
        X_curr = X[1:, :]  # 当前数据
        
        # 初始化W和A矩阵
        W = np.zeros((n_vars, n_vars))
        A = np.zeros((n_vars, n_vars))
        
        # 增广拉格朗日法参数
        rho = 1.0  # 惩罚参数
        alpha = 0.0  # 拉格朗日乘子
        
        for iteration in range(self.config.max_iter):
            # 保存旧值用于收敛检查
            W_old = W.copy()
            A_old = A.copy()
            
            # 更新W和A（梯度下降步骤）
            W, A = self._update_wa_cpu(
                X_curr, X_lag, W, A, rho, alpha
            )
            
            # 计算DAG约束违反程度
            h = self._compute_h(W)
            
            # 检查收敛
            if h < self.config.h_tol:
                break
            
            # 更新拉格朗日乘子和惩罚参数
            alpha = alpha + rho * h
            if h > 0.25 * self._compute_h(W_old):
                rho = min(rho * 10, self.config.rho_max)
        
        # 应用阈值，过滤小权重
        W = self._threshold_matrix(W)
        A = self._threshold_matrix(A)
        
        return W, A
    
    def _update_wa_cpu(
        self,
        X_curr: np.ndarray,
        X_lag: np.ndarray,
        W: np.ndarray,
        A: np.ndarray,
        rho: float,
        alpha: float,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        CPU上更新W和A矩阵
        
        使用梯度下降更新W和A，包含DAG约束的增广拉格朗日项。
        
        Args:
            X_curr: 当前时刻数据
            X_lag: 滞后时刻数据
            W: 同期因果矩阵
            A: 滞后因果矩阵
            rho: 惩罚参数
            alpha: 拉格朗日乘子
            
        Returns:
            Tuple[np.ndarray, np.ndarray]: 更新后的(W, A)
        """
        n_samples = X_curr.shape[0]
        n_vars = X_curr.shape[1]
        
        # 学习率
        lr = 0.001
        
        # 内部迭代次数
        inner_iters = 100
        
        for _ in range(inner_iters):
            # 计算残差
            residual = X_curr - X_curr @ W - X_lag @ A
            
            # 计算损失函数梯度
            # 对W的梯度
            grad_W = -X_curr.T @ residual / n_samples
            
            # 对A的梯度
            grad_A = -X_lag.T @ residual / n_samples
            
            # 添加DAG约束梯度（对W）
            h_grad = self._compute_h_grad(W)
            grad_W = grad_W + (alpha + rho * self._compute_h(W)) * h_grad
            
            # 添加L1正则化的次梯度
            grad_W = grad_W + self.config.lambda_w * np.sign(W)
            grad_A = grad_A + self.config.lambda_a * np.sign(A)
            
            # 梯度下降更新
            W = W - lr * grad_W
            A = A - lr * grad_A
            
            # 将对角线设为0（无自环）
            np.fill_diagonal(W, 0)
        
        return W, A
    
    def _compute_h(self, W: np.ndarray) -> float:
        """
        计算DAG约束函数 h(W) = tr(e^{W◦W}) - d
        
        当h(W) = 0时，W对应的图是DAG（有向无环图）。
        
        Args:
            W: 邻接矩阵
            
        Returns:
            float: DAG约束值
        """
        n_vars = W.shape[0]
        # W◦W 表示元素级平方
        W_squared = W * W
        # 使用矩阵指数的迹
        # 为了数值稳定性，使用特征值分解
        try:
            eigenvalues = np.linalg.eigvals(W_squared)
            h = np.sum(np.exp(eigenvalues)).real - n_vars
        except np.linalg.LinAlgError:
            # 如果特征值分解失败，使用近似方法
            h = np.trace(np.linalg.matrix_power(np.eye(n_vars) + W_squared / n_vars, n_vars)) - n_vars
        return float(h)
    
    def _compute_h_grad(self, W: np.ndarray) -> np.ndarray:
        """
        计算DAG约束函数的梯度
        
        ∂h/∂W = 2W ◦ e^{W◦W}
        
        Args:
            W: 邻接矩阵
            
        Returns:
            np.ndarray: 梯度矩阵
        """
        n_vars = W.shape[0]
        W_squared = W * W
        
        try:
            # 计算矩阵指数
            exp_W_squared = self._matrix_exp(W_squared)
        except Exception:
            # 使用近似
            exp_W_squared = np.eye(n_vars) + W_squared
        
        # 梯度 = 2W ◦ exp(W◦W)
        grad = 2 * W * exp_W_squared
        return grad
    
    def _matrix_exp(self, M: np.ndarray) -> np.ndarray:
        """
        计算矩阵指数 e^M
        
        使用Padé近似或特征值分解。
        
        Args:
            M: 输入矩阵
            
        Returns:
            np.ndarray: 矩阵指数
        """
        try:
            from scipy.linalg import expm
            return expm(M)
        except ImportError:
            # 如果scipy不可用，使用泰勒展开近似
            n = M.shape[0]
            result = np.eye(n)
            term = np.eye(n)
            for k in range(1, 20):  # 20阶泰勒展开
                term = term @ M / k
                result = result + term
                if np.max(np.abs(term)) < 1e-10:
                    break
            return result
    
    def _threshold_matrix(self, M: np.ndarray) -> np.ndarray:
        """
        对矩阵应用阈值，过滤小权重
        
        Args:
            M: 输入矩阵
            
        Returns:
            np.ndarray: 阈值化后的矩阵
        """
        M_thresholded = M.copy()
        M_thresholded[np.abs(M_thresholded) < self.config.w_threshold] = 0
        return M_thresholded

    
    def _run_gpu(
        self,
        X: np.ndarray,
    ) -> Tuple[np.ndarray, np.ndarray, str, Optional[float]]:
        """
        GPU实现DYNOTEARS算法
        
        使用PyTorch CUDA实现DYNOTEARS核心优化循环。
        
        Args:
            X: 输入数据矩阵，shape (n_samples, n_vars)
            
        Returns:
            Tuple[np.ndarray, np.ndarray, str, Optional[float]]: 
                (W, A, device_used, gpu_memory_mb)
                - W: 同期因果矩阵
                - A: 滞后因果矩阵
                - device_used: 使用的设备 ("cuda" 或 "cpu")
                - gpu_memory_mb: GPU内存使用量（MB）
                
        Raises:
            ImportError: 如果PyTorch未安装
            RuntimeError: 如果GPU执行失败
        """
        if not self._check_torch_available():
            raise ImportError(
                "PyTorch is required for GPU acceleration. "
                "Install it with: pip install torch"
            )
        
        import torch
        
        # 检查CUDA可用性
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA is not available")
        
        # 设置设备
        device = torch.device(f"cuda:{self.config.gpu_device}")
        
        try:
            # 转换数据到GPU
            X_tensor = torch.tensor(X, dtype=torch.float64, device=device)
            
            n_samples, n_vars = X.shape
            
            # 构建滞后数据矩阵
            X_lag = X_tensor[:-1, :]
            X_curr = X_tensor[1:, :]
            
            # 初始化W和A矩阵（需要梯度）
            W = torch.zeros((n_vars, n_vars), dtype=torch.float64, 
                          device=device, requires_grad=True)
            A = torch.zeros((n_vars, n_vars), dtype=torch.float64,
                          device=device, requires_grad=True)
            
            # 优化器
            optimizer = torch.optim.Adam([W, A], lr=0.001)
            
            # 增广拉格朗日法参数
            rho = 1.0
            alpha = 0.0
            
            for iteration in range(self.config.max_iter):
                # 保存旧的h值
                with torch.no_grad():
                    h_old = self._compute_h_torch(W)
                
                # 内部优化循环
                for _ in range(100):
                    optimizer.zero_grad()
                    
                    # 计算残差
                    residual = X_curr - X_curr @ W - X_lag @ A
                    
                    # 计算损失
                    loss = 0.5 * torch.sum(residual ** 2) / (n_samples - 1)
                    
                    # L1正则化
                    loss = loss + self.config.lambda_w * torch.sum(torch.abs(W))
                    loss = loss + self.config.lambda_a * torch.sum(torch.abs(A))
                    
                    # DAG约束（增广拉格朗日）
                    h = self._compute_h_torch(W)
                    loss = loss + alpha * h + 0.5 * rho * h ** 2
                    
                    # 反向传播
                    loss.backward()
                    
                    # 更新参数
                    optimizer.step()
                    
                    # 将对角线设为0
                    with torch.no_grad():
                        W.fill_diagonal_(0)
                
                # 计算当前h值
                with torch.no_grad():
                    h = self._compute_h_torch(W)
                
                # 检查收敛
                if h.item() < self.config.h_tol:
                    break
                
                # 更新拉格朗日乘子和惩罚参数
                alpha = alpha + rho * h.item()
                if h.item() > 0.25 * h_old.item():
                    rho = min(rho * 10, self.config.rho_max)
            
            # 获取GPU内存使用
            gpu_memory_mb = torch.cuda.max_memory_allocated(device) / (1024 * 1024)
            
            # 转换回NumPy
            W_np = W.detach().cpu().numpy()
            A_np = A.detach().cpu().numpy()
            
            # 应用阈值
            W_np = self._threshold_matrix(W_np)
            A_np = self._threshold_matrix(A_np)
            
            # 清理GPU内存
            torch.cuda.empty_cache()
            
            return W_np, A_np, "cuda", gpu_memory_mb
            
        except torch.cuda.OutOfMemoryError as e:
            # GPU内存不足，回退到CPU
            logger.warning(f"GPU out of memory, falling back to CPU: {e}")
            torch.cuda.empty_cache()
            W, A = self._run_cpu(X)
            return W, A, "cpu", None
        
        except Exception as e:
            # 其他GPU错误，回退到CPU
            logger.warning(f"GPU execution failed, falling back to CPU: {e}")
            torch.cuda.empty_cache()
            W, A = self._run_cpu(X)
            return W, A, "cpu", None
    
    def _compute_h_torch(self, W: 'torch.Tensor') -> 'torch.Tensor':
        """
        使用PyTorch计算DAG约束函数
        
        h(W) = tr(e^{W◦W}) - d
        
        Args:
            W: PyTorch张量，邻接矩阵
            
        Returns:
            torch.Tensor: DAG约束值
        """
        import torch
        
        n_vars = W.shape[0]
        W_squared = W * W
        
        # 使用矩阵指数
        # PyTorch的matrix_exp在某些版本可能不可用，使用泰勒展开
        try:
            exp_W_squared = torch.matrix_exp(W_squared)
        except AttributeError:
            # 使用泰勒展开近似
            exp_W_squared = torch.eye(n_vars, dtype=W.dtype, device=W.device)
            term = torch.eye(n_vars, dtype=W.dtype, device=W.device)
            for k in range(1, 20):
                term = term @ W_squared / k
                exp_W_squared = exp_W_squared + term
                if torch.max(torch.abs(term)).item() < 1e-10:
                    break
        
        h = torch.trace(exp_W_squared) - n_vars
        return h

    
    def _extract_edges(
        self,
        W: np.ndarray,
        A: np.ndarray,
        var_names: List[str],
    ) -> List[CausalEdge]:
        """
        从DYNOTEARS输出矩阵提取因果边
        
        将W（同期因果）和A（滞后因果）矩阵转换为CausalEdge列表。
        
        Args:
            W: 同期因果矩阵，W[i,j] != 0 表示 var_i -> var_j（同期）
            A: 滞后因果矩阵，A[i,j] != 0 表示 var_i(t-1) -> var_j(t)
            var_names: 变量名列表
            
        Returns:
            List[CausalEdge]: 因果边列表，与现有CausalEdge格式兼容
        """
        edges = []
        n_vars = len(var_names)
        
        # 提取同期因果边（lag=0）
        for i in range(n_vars):
            for j in range(n_vars):
                if i == j:
                    continue  # 跳过自环
                
                weight = W[i, j]
                if abs(weight) > 0:  # 已经过阈值处理
                    edges.append(CausalEdge(
                        cause=var_names[i],
                        effect=var_names[j],
                        lag=0,
                        strength=float(weight),
                        p_value=self._estimate_p_value(weight),
                        window_id=None,
                    ))
        
        # 提取滞后因果边（lag=1）
        for i in range(n_vars):
            for j in range(n_vars):
                weight = A[i, j]
                if abs(weight) > 0:  # 已经过阈值处理
                    edges.append(CausalEdge(
                        cause=var_names[i],
                        effect=var_names[j],
                        lag=1,
                        strength=float(weight),
                        p_value=self._estimate_p_value(weight),
                        window_id=None,
                    ))
        
        return edges
    
    def _estimate_p_value(self, weight: float) -> float:
        """
        估计因果边的p值
        
        DYNOTEARS不直接提供p值，这里基于权重大小进行估计。
        权重越大，p值越小（越显著）。
        
        Args:
            weight: 因果边权重
            
        Returns:
            float: 估计的p值
        """
        # 使用简单的启发式方法：
        # p_value = exp(-|weight| / threshold)
        # 这样当weight接近阈值时p_value接近1，weight很大时p_value接近0
        abs_weight = abs(weight)
        if abs_weight < self.config.w_threshold:
            return 1.0
        
        # 归一化权重
        normalized = (abs_weight - self.config.w_threshold) / self.config.w_threshold
        p_value = np.exp(-normalized)
        
        return float(min(1.0, max(0.0, p_value)))
