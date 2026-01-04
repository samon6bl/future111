# Requirements Document

## Introduction

本需求文档描述了对 VectorBT 回测框架的优化改进，将当前基于循环的并行回测方式改为利用 vectorbt 原生的向量化广播（broadcasting）特性，实现所有参数组合在单次调用中完成回测，大幅提升性能。

## Glossary

- **Vectorized_Backtest**: 向量化回测，利用 vectorbt 的广播特性，将所有参数组合的信号矩阵一次性传入 `vbt.Portfolio.from_signals()`，在单次调用中完成所有参数组合的回测
- **Signal_Matrix**: 信号矩阵，形状为 `(n_timestamps, n_params)` 的二维布尔数组，每列代表一组参数的入场/出场信号
- **Broadcasting**: vectorbt 的广播机制，允许将多列信号与单列价格数据进行批量回测
- **Parameter_Grid**: 参数网格，定义所有待测试参数组合的搜索空间
- **BacktestEngine**: 回测引擎，负责调用 vectorbt 执行回测计算
- **SignalGenerator**: 信号生成器，负责根据策略函数和参数生成交易信号
- **VectorBTBacktester**: 回测框架主入口类，整合所有组件

## Requirements

### Requirement 1: 向量化信号生成

**User Story:** As a 量化研究员, I want to 一次性生成所有参数组合的信号矩阵, so that 可以利用 vectorbt 的向量化特性进行批量回测。

#### Acceptance Criteria

1. WHEN 用户提供参数网格和信号函数 THEN THE SignalGenerator SHALL 生成形状为 `(n_timestamps, n_params)` 的信号矩阵
2. WHEN 生成信号矩阵时 THEN THE SignalGenerator SHALL 确保每列信号对应参数列表中相同索引的参数组合
3. WHEN 信号函数返回因子值时 THEN THE SignalGenerator SHALL 同时生成因子值矩阵，形状与信号矩阵一致
4. IF 信号生成过程中某参数组合出错 THEN THE SignalGenerator SHALL 记录错误并用空信号填充该列，不影响其他参数组合

### Requirement 2: 向量化回测执行

**User Story:** As a 量化研究员, I want to 使用 vectorbt 的广播特性一次性回测所有参数组合, so that 可以大幅提升回测效率。

#### Acceptance Criteria

1. WHEN 接收到信号矩阵和价格数据 THEN THE BacktestEngine SHALL 调用 `vbt.Portfolio.from_signals()` 进行向量化回测
2. WHEN 执行向量化回测时 THEN THE BacktestEngine SHALL 正确处理 vectorbt 返回的多列 Portfolio 对象
3. WHEN 提取回测统计指标时 THEN THE BacktestEngine SHALL 从每列 Portfolio 中提取 total_return、sharpe_ratio、max_drawdown、win_rate、trade_count
4. WHEN 向量化回测完成 THEN THE BacktestEngine SHALL 返回与参数列表一一对应的 BacktestResult 列表

### Requirement 3: 回测器主入口改造

**User Story:** As a 量化研究员, I want to 通过简单的 API 调用即可使用向量化回测, so that 无需关心底层实现细节。

#### Acceptance Criteria

1. WHEN 用户调用 `run_grid_search` 方法 THEN THE VectorBTBacktester SHALL 默认使用向量化回测模式
2. WHEN 用户设置 `use_vectorized=False` THEN THE VectorBTBacktester SHALL 回退到原有的循环并行模式
3. WHEN 参数组合数量超过配置的阈值 THEN THE VectorBTBacktester SHALL 自动分批执行向量化回测以避免内存溢出
4. THE VectorBTBacktester SHALL 保持与现有 API 的向后兼容性

### Requirement 4: 性能与内存管理

**User Story:** As a 量化研究员, I want to 在大规模参数搜索时系统能自动管理内存, so that 不会因内存不足导致程序崩溃。

#### Acceptance Criteria

1. WHEN 参数组合数量乘以时间序列长度超过内存阈值 THEN THE VectorBTBacktester SHALL 自动将参数分批处理
2. WHEN 执行分批回测时 THEN THE VectorBTBacktester SHALL 合并各批次结果为统一的 DataFrame
3. THE FrameworkConfig SHALL 提供 `vectorized_batch_size` 配置项，允许用户自定义批次大小

### Requirement 5: RankIC 计算适配

**User Story:** As a 量化研究员, I want to 在向量化回测模式下仍能计算 RankIC 指标, so that 可以评估因子的预测能力。

#### Acceptance Criteria

1. WHEN 向量化回测完成且因子值矩阵存在 THEN THE RankICCalculator SHALL 为每组参数计算 RankIC 指标
2. WHEN 计算 RankIC 时 THEN THE RankICCalculator SHALL 使用对应列的因子值和收益率序列
3. THE BacktestResult SHALL 包含 rank_ic_result 字段，存储 RankIC 计算结果

### Requirement 6: 测试覆盖

**User Story:** As a 开发者, I want to 确保向量化回测的正确性, so that 可以信任回测结果。

#### Acceptance Criteria

1. THE 测试套件 SHALL 包含向量化回测与循环回测结果一致性的属性测试
2. THE 测试套件 SHALL 验证信号矩阵生成的正确性
3. THE 测试套件 SHALL 验证分批回测结果合并的正确性
4. FOR ALL 有效参数组合，向量化回测结果 SHALL 与单独回测结果在数值精度范围内一致（round-trip property）
