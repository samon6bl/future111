# Implementation Plan: Vectorized Backtest

## Overview

本实现计划将 VectorBT 回测框架从循环并行模式改造为向量化回测模式，利用 vectorbt 的广播特性大幅提升性能。

## Tasks

- [x] 1. 扩展配置类和数据结构
  - [x] 1.1 在 `config.py` 中添加 `VectorizedConfig` 配置类
    - 添加 `enabled`、`batch_size`、`memory_limit_mb` 配置项
    - 添加 `estimate_batch_size()` 方法用于自动计算批次大小
    - _Requirements: 4.3_
  - [x] 1.2 在 `data.py` 中添加 `SignalMatrixOutput` 数据类
    - 定义 `entries`、`exits`、`factor_values` 矩阵字段
    - 添加 `param_list` 和 `errors` 字段
    - 添加 `n_timestamps`、`n_params`、`has_errors` 属性
    - _Requirements: 1.1, 1.3_
  - [x] 1.3 更新 `FrameworkConfig` 添加 `vectorized_config` 字段
    - _Requirements: 3.4_

- [x] 2. 实现向量化信号生成器
  - [x] 2.1 在 `signal.py` 中实现 `VectorizedSignalGenerator` 类
    - 实现 `generate_matrix()` 方法，生成信号矩阵
    - 处理单个参数组合的错误，用空信号填充
    - 记录错误信息到 `errors` 列表
    - _Requirements: 1.1, 1.2, 1.3, 1.4_
  - [x] 2.2 编写属性测试：信号矩阵形状正确性

    - **Property 1: Signal Matrix Shape Correctness**
    - **Validates: Requirements 1.1, 1.3**

- [x] 3. 实现向量化回测引擎
  - [x] 3.1 在 `engine.py` 中实现 `run_vectorized()` 方法
    - 调用 `vbt.Portfolio.from_signals()` 传入信号矩阵
    - 正确处理多列 Portfolio 对象
    - 提取每列的统计指标和收益率序列
    - _Requirements: 2.1, 2.2, 2.3, 2.4_
  - [x] 3.2 编写属性测试：向量化与顺序回测结果一致性

    - **Property 2: Vectorized vs Sequential Consistency**
    - **Validates: Requirements 1.2, 2.2, 2.3, 2.4, 6.4**

- [x] 4. Checkpoint - 确保核心功能测试通过
  - 运行所有测试，确保信号生成和回测引擎正常工作
  - 如有问题请询问用户

- [x] 5. 改造主入口类
  - [x] 5.1 在 `backtester.py` 中修改 `run_grid_search()` 方法
    - 添加 `use_vectorized` 参数，默认使用配置值
    - 根据参数选择向量化或循环模式
    - _Requirements: 3.1, 3.2, 3.4_
  - [x] 5.2 实现 `_run_vectorized_grid_search()` 私有方法
    - 实现分批处理逻辑
    - 合并各批次结果
    - _Requirements: 3.3, 4.1, 4.2_
  - [x] 5.3 实现 `_run_vectorized_batch()` 私有方法
    - 调用 VectorizedSignalGenerator 生成信号矩阵
    - 调用 BacktestEngine.run_vectorized() 执行回测
    - 计算 RankIC（如果需要）
    - _Requirements: 5.1, 5.2, 5.3_
  - [x] 5.4 编写属性测试：分批合并结果正确性

    - **Property 3: Batch Merge Correctness**
    - **Validates: Requirements 3.3, 4.1, 4.2**

- [-] 6. RankIC 向量化适配
  - [x] 6.1 确保 RankIC 计算在向量化模式下正常工作
    - 从因子矩阵和收益率矩阵中提取对应列
    - 为每组参数计算 RankIC
    - _Requirements: 5.1, 5.2, 5.3_
  - [ ] 6.2 编写属性测试：RankIC 向量化计算正确性

    - **Property 4: RankIC Vectorized Calculation Correctness**
    - **Validates: Requirements 5.1, 5.2**

- [x] 7. Checkpoint - 确保所有功能测试通过
  - 运行完整测试套件
  - 如有问题请询问用户

- [-] 8. 更新示例和文档
  - [ ] 8.1 更新 `examples/ma_crossover_example.py` 示例
    - 演示向量化回测的使用方法
    - 添加性能对比示例
    - _Requirements: 3.4_
  - [ ] 8.2 更新 `__init__.py` 导出新增类
    - 导出 `VectorizedConfig`、`SignalMatrixOutput`
    - _Requirements: 3.4_

- [ ] 9. Final Checkpoint - 确保所有测试通过
  - 运行 `uv run pytest tests/` 确保所有测试通过
  - 如有问题请询问用户

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties
- Unit tests validate specific examples and edge cases
