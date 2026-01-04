# Implementation Plan: Nonlinear Causal Extension

## Overview

本实现计划扩展现有 PCMCI 因果分析模块，增加非线性条件独立性检验支持（GPDC、CMIknn）和 DYNOTEARS 算法的 GPU 加速能力。实现遵循现有代码结构，使用 Python 和 PyTorch。

## Tasks

- [x] 1. 扩展数据模型
  - [x] 1.1 添加 IndependenceTestType 枚举和 NonlinearConfig 配置类
    - 在 `src/vbt_backtest/causal/models.py` 中添加 `IndependenceTestType` 枚举
    - 添加 `NonlinearConfig` 数据类，包含 test_type、GPDC 参数、CMIknn 参数、两阶段分析配置
    - _Requirements: 1.1, 1.5, 2.1, 2.2, 3.1, 3.2, 3.3, 4.1_
  - [x] 1.2 添加 DYNOTEARSConfig 配置类
    - 添加 `DYNOTEARSConfig` 数据类，包含 lambda_w、lambda_a、max_iter、use_gpu 等参数
    - _Requirements: 5.3, 5.4, 5.5, 6.1_
  - [x] 1.3 添加 NonlinearStats 和 TwoStageResult 数据类
    - 添加 `NonlinearStats` 数据类，包含 test_type、computation_time、memory_usage_mb、gpu_memory_mb
    - 添加 `TwoStageResult` 数据类，包含 linear_edges、nonlinear_edges、confirmed_edges、stats
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 4.4, 4.5_
  - [x] 1.4 扩展 CausalMethod 枚举
    - 在 `CausalMethod` 枚举中添加 `DYNOTEARS` 值
    - _Requirements: 5.1_

- [x] 2. 扩展 PCMCIAnalyzer 支持非线性检验
  - [x] 2.1 实现 _create_independence_test 方法
    - 根据 NonlinearConfig.test_type 创建对应的条件独立性检验实例
    - 支持 ParCorr（LINEAR）、GPDC、CMIknn 三种检验
    - 传递配置参数到检验实例
    - _Requirements: 1.2, 1.3, 1.4, 2.3, 2.4, 3.4_
  - [ ]* 2.2 编写 Property 1 属性测试：Independence Test Type Selection
    - **Property 1: Independence Test Type Selection**
    - **Validates: Requirements 1.2, 1.3, 1.4**
  - [ ]* 2.3 编写 Property 2 属性测试：Nonlinear Config Parameter Passthrough
    - **Property 2: Nonlinear Config Parameter Passthrough**
    - **Validates: Requirements 2.3, 3.4**
  - [x] 2.4 修改 run_rolling_pcmci 和 run_single_pcmci 使用 _create_independence_test
    - 替换硬编码的 ParCorr() 为 _create_independence_test() 调用
    - _Requirements: 1.2, 1.3, 1.4_

- [x] 3. 实现两阶段分析功能
  - [x] 3.1 实现 run_two_stage_analysis 方法
    - 第一阶段：使用 ParCorr 进行线性分析，识别候选变量对
    - 第二阶段：仅对候选变量对使用非线性检验
    - 返回 TwoStageResult 包含两阶段结果和统计信息
    - _Requirements: 4.2, 4.3, 4.4, 4.5_
  - [ ]* 3.2 编写 Property 3 属性测试：Two-Stage Analysis Linear-First Execution
    - **Property 3: Two-Stage Analysis Linear-First Execution**
    - **Validates: Requirements 4.2, 4.3**
  - [ ]* 3.3 编写 Property 4 属性测试：Two-Stage Result Structure Completeness
    - **Property 4: Two-Stage Result Structure Completeness**
    - **Validates: Requirements 4.4, 4.5**

- [x] 4. Checkpoint - 确保 PCMCI 非线性扩展测试通过
  - 运行 `uv run pytest tests/test_causal/test_nonlinear_properties.py -v`
  - 确保所有测试通过，如有问题请询问用户

- [x] 5. 实现 DYNOTEARSAnalyzer
  - [x] 5.1 创建 dynotears_analyzer.py 文件
    - 实现 `DYNOTEARSAnalyzer` 类
    - 实现 `gpu_available` 属性检查 CUDA 可用性
    - 实现 `analyze` 方法执行 DYNOTEARS 算法
    - _Requirements: 5.2, 6.4_
  - [x] 5.2 实现 CPU 版本 DYNOTEARS 算法
    - 实现 `_run_cpu` 方法使用 NumPy
    - 实现 DYNOTEARS 核心优化循环
    - _Requirements: 5.2_
  - [x] 5.3 实现 GPU 版本 DYNOTEARS 算法
    - 实现 `_run_gpu` 方法使用 PyTorch CUDA
    - 实现 GPU 内存管理和错误处理
    - 实现 GPU 不可用时的 CPU 回退
    - _Requirements: 6.2, 6.3_
  - [x] 5.4 实现边提取和格式转换
    - 将 DYNOTEARS 输出矩阵转换为 CausalEdge 列表
    - 确保输出格式与现有 CausalEdge 兼容
    - _Requirements: 5.6_
  - [ ]* 5.5 编写 Property 5 属性测试：DYNOTEARS Output Format Compatibility
    - **Property 5: DYNOTEARS Output Format Compatibility**
    - **Validates: Requirements 5.2, 5.6**
  - [ ]* 5.6 编写 Property 6 属性测试：GPU/CPU Device Selection and Reporting
    - **Property 6: GPU/CPU Device Selection and Reporting**
    - **Validates: Requirements 6.2, 6.3, 6.5**

- [x] 6. 实现性能监控
  - [x] 6.1 实现 NonlinearStats 收集
    - 在分析过程中收集 computation_time、memory_usage_mb
    - 当使用 GPU 时收集 gpu_memory_mb
    - 记录 device_used
    - _Requirements: 7.1, 7.2, 7.3, 7.4_
  - [ ]* 6.2 编写 Property 7 属性测试：NonlinearStats Completeness
    - **Property 7: NonlinearStats Completeness**
    - **Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5**

- [x] 7. Checkpoint - 确保 DYNOTEARS 测试通过
  - 运行 `uv run pytest tests/test_causal/test_dynotears_properties.py -v`
  - 确保所有测试通过，如有问题请询问用户

- [x] 8. 集成到 FuturesCausalAnalyzer
  - [x] 8.1 扩展 analyze 方法支持 nonlinear_config 参数
    - 添加 `nonlinear_config: Optional[NonlinearConfig] = None` 参数
    - 添加 `dynotears_config: Optional[DYNOTEARSConfig] = None` 参数
    - 根据配置选择分析方法
    - _Requirements: 8.3_
  - [x] 8.2 实现 DYNOTEARS 方法分支
    - 当 `method=CausalMethod.DYNOTEARS` 时使用 DYNOTEARSAnalyzer
    - 将结果转换为 CausalAnalysisResult 格式
    - _Requirements: 5.1, 5.2_
  - [x] 8.3 确保向后兼容性
    - 当 nonlinear_config 为 None 时使用默认线性分析
    - 保持所有现有参数的默认值不变
    - _Requirements: 8.1, 8.2, 8.4_
  - [ ]* 8.4 编写 Property 8 属性测试：Backward Compatibility
    - **Property 8: Backward Compatibility**
    - **Validates: Requirements 8.1, 8.4**

- [x] 9. 扩展 CausalReport
  - [x] 9.1 添加 nonlinear_stats 字段到 CausalReport
    - 在 `CausalReport` 数据类中添加 `nonlinear_stats: Optional[NonlinearStats]` 字段
    - 更新 `to_markdown()` 方法输出非线性统计信息
    - 更新 `to_dict()` 方法包含非线性统计
    - _Requirements: 7.5_

- [x] 10. 更新 __init__.py 导出
  - [x] 10.1 导出新增类型
    - 导出 `IndependenceTestType`、`NonlinearConfig`、`DYNOTEARSConfig`
    - 导出 `NonlinearStats`、`TwoStageResult`
    - 导出 `DYNOTEARSAnalyzer`
    - _Requirements: 1.1, 5.1_

- [ ] 11. Final Checkpoint - 运行完整测试套件
  - 运行 `uv run pytest tests/test_causal/ -v`
  - 确保所有测试通过，包括现有测试和新增测试
  - 验证向后兼容性

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties
- Unit tests validate specific examples and edge cases
- GPU 测试需要 CUDA 环境，CI 中可能需要 mock
