# Implementation Plan: Granger Causality Extension

## Overview

本实现计划将格兰杰因果检验作为快速选项添加到现有因果分析框架中。实现采用增量方式，先扩展数据模型，再实现核心分析器，最后集成到主入口类。

## Tasks

- [x] 1. 扩展数据模型
  - [x] 1.1 在models.py中添加CausalMethod枚举
    - 添加PCMCI、GRANGER、HYBRID三个枚举值
    - _Requirements: 1.1, 1.2, 1.3_

  - [x] 1.2 在models.py中添加GrangerResult和GrangerConfig数据类
    - GrangerResult包含cause, effect, lag, f_statistic, p_value, is_significant
    - GrangerConfig包含max_lag, significance_level, verbose
    - _Requirements: 2.3, 2.6_

  - [x] 1.3 在models.py中添加HybridStats数据类
    - 包含total_var_pairs, granger_significant_pairs, pcmci_analyzed_pairs
    - 包含granger_time, pcmci_time, total_time, speedup_ratio
    - _Requirements: 3.5, 6.3_

  - [x] 1.4 扩展PCMCIConfig添加新字段
    - 添加method字段，默认值CausalMethod.PCMCI
    - 添加granger_prefilter字段，默认值False
    - 添加granger_threshold字段，默认值0.05
    - _Requirements: 1.4, 1.5, 1.6_

  - [x] 1.5 扩展CausalAnalysisResult添加新字段
    - 添加method字段记录使用的分析方法
    - 添加analysis_time字段记录分析耗时
    - 添加hybrid_stats字段存储混合分析统计
    - _Requirements: 5.4, 6.3_

- [x] 2. 实现GrangerAnalyzer
  - [x] 2.1 创建granger_analyzer.py文件
    - 实现GrangerAnalyzer类基本结构
    - 实现__init__方法接受GrangerConfig
    - _Requirements: 2.1_

  - [x] 2.2 实现run_granger_test方法
    - 使用statsmodels.tsa.stattools.grangercausalitytests
    - 对所有变量对执行格兰杰检验
    - 提取F统计量和p值
    - _Requirements: 2.1, 2.2, 2.3_

  - [x] 2.3 实现_extract_best_lag方法
    - 从格兰杰检验结果中提取最显著的滞后阶数
    - 返回(lag, p_value, f_statistic)元组
    - _Requirements: 2.5_

  - [x] 2.4 实现to_causal_edges方法
    - 将GrangerResult列表转换为CausalEdge列表
    - 仅转换is_significant=True的结果
    - _Requirements: 2.4, 2.6_

  - [x] 2.5 实现run_rolling_granger方法
    - 支持滚动窗口格兰杰分析
    - 返回Dict[int, List[WindowResult]]格式
    - _Requirements: 4.1, 4.2_

  - [ ]* 2.6 编写Property 1属性测试
    - **Property 1: Granger analysis produces valid filtered CausalEdge results**
    - **Validates: Requirements 2.3, 2.4, 2.5, 2.6**

- [x] 3. 实现HybridAnalyzer
  - [x] 3.1 创建hybrid_analyzer.py文件
    - 实现HybridAnalyzer类基本结构
    - 组合GrangerAnalyzer和PCMCIAnalyzer
    - _Requirements: 3.1_

  - [x] 3.2 实现analyze方法
    - 阶段1: 执行格兰杰预筛选
    - 阶段2: 对显著变量对执行PCMCI分析
    - 返回(window_results, HybridStats)元组
    - _Requirements: 3.1, 3.2, 3.4_

  - [x] 3.3 实现_extract_significant_pairs方法
    - 从格兰杰结果中提取显著变量对
    - 返回Set[Tuple[str, str]]
    - _Requirements: 3.2_

  - [x] 3.4 实现_build_filtered_vars方法
    - 从显著变量对构建筛选后的变量列表
    - 保持原始变量顺序
    - _Requirements: 3.2, 3.4_

  - [ ]* 3.5 编写Property 2属性测试
    - **Property 2: Hybrid mode reduces PCMCI variable combinations**
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.4**

- [ ] 4. Checkpoint - 核心分析器测试
  - 确保GrangerAnalyzer和HybridAnalyzer测试通过
  - 如有问题请询问用户

- [x] 5. 集成到FuturesCausalAnalyzer
  - [x] 5.1 修改analyzer.py中的__init__方法
    - 初始化GrangerAnalyzer和HybridAnalyzer
    - _Requirements: 5.2_

  - [x] 5.2 实现_determine_method方法
    - 处理granger_prefilter=True时自动切换到HYBRID
    - _Requirements: 3.3_

  - [x] 5.3 修改analyze方法支持方法选择
    - 根据method参数选择分析器
    - 记录analysis_time
    - _Requirements: 5.2, 6.3_

  - [x] 5.4 实现_run_granger_only方法
    - 仅执行格兰杰分析的快速路径
    - _Requirements: 2.1_

  - [ ]* 5.5 编写Property 3属性测试
    - **Property 3: Rolling Granger produces StabilityAnalyzer-compatible results**
    - **Validates: Requirements 4.1, 4.2, 4.3**

- [x] 6. 扩展CausalReport
  - [x] 6.1 修改CausalReport.to_markdown方法
    - 添加分析方法信息
    - 添加性能统计信息（耗时、变量数、窗口数）
    - _Requirements: 5.5, 6.4_

  - [ ]* 6.2 编写Property 4属性测试
    - **Property 4: Analysis results contain complete metadata**
    - **Validates: Requirements 5.4, 5.5, 6.3, 6.4**

- [x] 7. 更新__init__.py导出
  - [x] 7.1 在causal/__init__.py中导出新类
    - 导出CausalMethod, GrangerAnalyzer, GrangerConfig, GrangerResult
    - 导出HybridAnalyzer, HybridStats
    - _Requirements: 5.1_

- [x] 8. 向后兼容性验证
  - [x] 8.1 运行现有因果分析测试
    - 确保所有现有测试通过
    - _Requirements: 5.1, 5.3_

- [ ] 9. Final Checkpoint
  - 确保所有测试通过
  - 如有问题请询问用户

## Notes

- 任务标记 `*` 为可选测试任务，可跳过以加快MVP开发
- 每个任务引用具体需求以确保可追溯性
- Checkpoint任务用于增量验证
- 属性测试验证通用正确性属性
