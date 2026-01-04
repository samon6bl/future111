# Implementation Plan: Futures Causal Analysis System

## Overview

本实现计划将期货因果分析系统分解为可执行的编码任务，按照依赖关系排序。系统使用Python实现，依赖tigramite库进行PCMCI因果分析。

## Tasks

- [x] 1. 项目结构和依赖配置
  - 在pyproject.toml中添加tigramite、statsmodels、networkx依赖
  - 创建src/vbt_backtest/causal/目录结构
  - 创建__init__.py导出公开API
  - _Requirements: 8.7_

- [x] 2. 核心数据模型定义
  - [x] 2.1 创建因果边数据类
    - 在src/vbt_backtest/causal/models.py中定义CausalEdge、StableCausalEdge
    - 包含cause、effect、lag、strength、p_value等字段
    - _Requirements: 3.5, 4.2_
  - [x] 2.2 创建CausalAnalysisResult数据类
    - 定义stable_edges、causal_graph、alpha_factor、report等字段
    - 实现to_dict()和get_target_edges()方法
    - _Requirements: 8.2, 8.3_
  - [x] 2.3 创建CausalReport数据类
    - 定义因果图、强度矩阵、滞后结构、稳定性得分、交易建议字段
    - 实现to_markdown()导出方法
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.8_

- [x] 3. Tick数据聚合模块
  - [x] 3.1 创建TickAggregator类
    - 在src/vbt_backtest/causal/aggregator.py中实现
    - 实现aggregate()方法支持多周期聚合
    - _Requirements: 1.1, 1.5_
  - [x] 3.2 实现OHLCV计算逻辑
    - 计算开盘价（first）、最高价（max）、最低价（min）、收盘价（last）、成交量（sum）
    - _Requirements: 1.2_
  - [x] 3.3 实现持仓量和成交额聚合
    - 持仓量取周期末值（last）
    - 成交额取周期累计值（sum）
    - _Requirements: 1.3, 1.4_
  - [x] 3.4 实现缺失值处理
    - 支持前值填充（ffill）和NaN标记两种模式
    - _Requirements: 1.6_
  - [x] 3.5 编写OHLCV聚合属性测试

    - **Property 1: OHLCV Aggregation Correctness**
    - **Validates: Requirements 1.2, 1.3, 1.4**

- [x] 4. 数据预处理模块
  - [x] 4.1 创建Preprocessor类
    - 在src/vbt_backtest/causal/preprocessor.py中实现
    - 定义PreprocessorConfig配置类
    - _Requirements: 2.5_
  - [x] 4.2 实现ADF平稳性检验
    - 使用statsmodels.tsa.stattools.adfuller
    - 返回StationarityResult包含adf_statistic、p_value、is_stationary
    - _Requirements: 2.1_
  - [x] 4.3 实现EG协整检验
    - 使用statsmodels.tsa.stattools.coint
    - 仅对非平稳变量对执行检验
    - 返回CointegrationResult包含coint_statistic、p_value、is_cointegrated
    - _Requirements: 2.2, 2.6_
  - [x] 4.4 实现IQR异常值处理
    - 计算Q1、Q3和IQR
    - 将超出[Q1-1.5*IQR, Q3+1.5*IQR]的值替换为边界值
    - _Requirements: 2.4_
  - [x] 4.5 实现优先变量池构建
    - 协整变量优先加入池
    - 确保目标变量在池中
    - _Requirements: 2.3_
  - [x] 4.6 编写IQR异常值处理属性测试

    - **Property 3: IQR Outlier Handling**
    - **Validates: Requirements 2.4**
  - [x] 4.7 编写协整检验范围属性测试

    - **Property 4: Cointegration Test Scope**
    - **Validates: Requirements 2.2**

- [x] 5. Checkpoint - 预处理模块完成
  - 确保所有测试通过，ask the user if questions arise.

- [x] 6. PCMCI因果分析模块
  - [x] 6.1 创建PCMCIAnalyzer类
    - 在src/vbt_backtest/causal/pcmci_analyzer.py中实现
    - 定义PCMCIConfig配置类，包含周期适配参数
    - _Requirements: 3.6, 3.7_
  - [x] 6.2 实现滚动窗口PCMCI分析
    - 使用tigramite.pcmci.PCMCI和ParCorr检验
    - 对每个窗口大小执行滚动分析
    - _Requirements: 3.1, 3.2, 3.3_
  - [x] 6.3 实现显著因果边提取
    - 提取p_value < 0.05的因果边
    - 记录cause、effect、lag、strength、p_value
    - _Requirements: 3.4, 3.5_
  - [x] 6.4 编写因果边提取属性测试

    - **Property 6: Causal Edge Extraction Correctness**
    - **Validates: Requirements 3.4, 3.5**
  - [x] 6.5 编写窗口覆盖属性测试

    - **Property 7: Window Coverage**
    - **Validates: Requirements 3.1**

- [x] 7. 稳定性分析模块
  - [x] 7.1 创建StabilityAnalyzer类
    - 在src/vbt_backtest/causal/stability.py中实现
    - 定义StabilityConfig配置类
    - _Requirements: 4.1_
  - [x] 7.2 实现因果边聚合逻辑
    - 使用(cause, effect, lag)作为唯一标识
    - 统计每条边的出现次数和频率
    - _Requirements: 4.2, 4.3_
  - [x] 7.3 实现稳定因果边筛选
    - 按频率阈值（默认0.8）筛选稳定边
    - 计算平均强度和平均p值
    - _Requirements: 4.4, 4.5_
  - [x] 7.4 实现稳定性得分计算
    - stability_score = stable_edges_count / unique_edges_count
    - _Requirements: 4.7_
  - [x] 7.5 编写稳定性阈值筛选属性测试

    - **Property 9: Stability Threshold Filtering**
    - **Validates: Requirements 4.4**
  - [x] 7.6 编写稳定性得分计算属性测试

    - **Property 10: Stability Score Calculation**
    - **Validates: Requirements 4.7**

- [x] 8. Checkpoint - 因果分析核心完成
  - 确保所有测试通过，ask the user if questions arise.

- [x] 9. 因果网络可视化模块
  - [x] 9.1 创建CausalNetworkBuilder类
    - 在src/vbt_backtest/causal/network.py中实现
    - 定义CausalNetworkConfig配置类
    - _Requirements: 5.1_
  - [x] 9.2 实现NetworkX图构建
    - 为每条稳定边创建有向边
    - 设置lag、strength、freq属性
    - _Requirements: 5.1_
  - [x] 9.3 实现可视化方法
    - 按强度设置边宽度
    - 标注滞后阶数和因果强度
    - 支持保存为PNG和返回Base64
    - _Requirements: 5.2, 5.3, 5.4_
  - [x] 9.4 编写因果图一致性属性测试

    - **Property 11: Causal Graph Consistency**
    - **Validates: Requirements 5.1**

- [x] 10. Alpha因子生成模块
  - [x] 10.1 创建AlphaFactorGenerator类
    - 在src/vbt_backtest/causal/alpha.py中实现
    - _Requirements: 6.1_
  - [x] 10.2 实现因果权重计算
    - 筛选指向目标变量的因果边
    - 按因果强度归一化权重（sum=1）
    - _Requirements: 6.1, 6.2_
  - [x] 10.3 实现滞后对齐和标准化
    - 对每个原因变量按lag进行shift
    - 标准化为零均值、单位方差
    - _Requirements: 6.3, 6.4, 6.5_
  - [x] 10.4 编写权重归一化属性测试

    - **Property 12: Alpha Factor Weight Normalization**
    - **Validates: Requirements 6.2**
  - [x] 10.5 编写因子标准化属性测试

    - **Property 13: Alpha Factor Standardization**
    - **Validates: Requirements 6.4, 6.5**

- [x] 11. 报告生成模块
  - [x] 11.1 创建CausalReportGenerator类
    - 在src/vbt_backtest/causal/report.py中实现
    - _Requirements: 7.1_
  - [x] 11.2 实现报告内容组装
    - 组装因果图、强度矩阵、滞后结构、稳定性得分
    - _Requirements: 7.2, 7.3, 7.4, 7.5_
  - [x] 11.3 实现交易建议生成
    - 基于因果强度生成基础建议
    - 支持LLM辅助生成（可选）
    - _Requirements: 7.6, 7.7_
  - [x] 11.4 实现Markdown导出
    - 生成包含表格和Base64图片的Markdown
    - _Requirements: 7.8, 7.9_
  - [x] 11.5 编写报告内容完整性属性测试

    - **Property 15: Report Content Completeness**
    - **Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5**

- [x] 12. Checkpoint - 后处理模块完成
  - 确保所有测试通过，ask the user if questions arise.

- [x] 13. 主入口类FuturesCausalAnalyzer
  - [x] 13.1 创建FuturesCausalAnalyzer类
    - 在src/vbt_backtest/causal/analyzer.py中实现
    - 整合所有组件
    - _Requirements: 8.1_
  - [x] 13.2 实现analyze()主方法
    - 串联预处理→PCMCI→稳定性→网络→Alpha→报告
    - 返回CausalAnalysisResult
    - _Requirements: 8.2, 8.3_
  - [x] 13.3 实现analyze_multi_period()方法
    - 支持多周期分析
    - 返回Dict[str, CausalAnalysisResult]
    - _Requirements: 1.1_

- [x] 14. 因子管理系统集成
  - [x] 14.1 扩展BacktestRecord实体
    - 添加causal_stability_score、causal_edge_count、alpha_factor_correlation字段
    - 更新from_causal_result()类方法
    - _Requirements: 8.4_
  - [x] 14.2 扩展BacktestRecordManager
    - 添加按因果分析指标筛选的方法
    - _Requirements: 8.5_
  - [x] 14.3 更新__init__.py导出
    - 导出FuturesCausalAnalyzer、CausalAnalysisResult等公开类
    - _Requirements: 8.7_

- [x] 15. Final Checkpoint - 全部完成
  - 确保所有测试通过，ask the user if questions arise.
  - 运行完整测试套件验证集成

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties
- Unit tests validate specific examples and edge cases
