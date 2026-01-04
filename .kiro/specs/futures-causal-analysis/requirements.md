# Requirements Document

## Introduction

期货因果分析系统（Futures Causal Analysis System）是对现有VectorBT回测框架的重大升级，用PCMCI因果分析替代原有的RankIC检测流程。该系统通过滚动窗口PCMCI算法识别期货市场中变量间的稳定因果关系，并将因果关系转化为可交易的Alpha因子。相比RankIC的相关性分析，因果分析能够识别真正的因果驱动关系，避免伪相关，提供更可靠的因子评价和策略生成能力。

## Glossary

- **FuturesCausalAnalyzer**: 期货因果分析核心类，整合预处理、PCMCI分析、稳定因果识别和因子转化功能
- **TickAggregator**: Tick数据聚合器，将半秒Tick数据聚合为不同周期K线
- **PCMCI**: Peter-Clark Momentary Conditional Independence算法，用于时间序列因果发现
- **Causal_Edge**: 因果边，表示变量间的因果关系，包含原因变量、结果变量、滞后阶数和因果强度
- **Stable_Causality**: 稳定因果关系，在多个滚动窗口中持续出现的因果边
- **Stationarity_Test**: 平稳性检验，使用ADF检验判断时间序列是否平稳
- **Cointegration_Test**: 协整检验，识别非平稳变量间的长期均衡关系
- **Causal_Network**: 因果网络，由稳定因果边构成的有向图
- **Alpha_Factor**: Alpha因子，基于因果关系加权生成的交易信号
- **Causal_Report**: 因果分析报告，包含因果图、强度、滞后结构和交易建议

## Requirements

### Requirement 1: Tick数据K线聚合

**User Story:** As a 量化研究员, I want to 将半秒Tick数据聚合成不同周期的K线数据, so that 可以在多个时间尺度上进行因果分析。

#### Acceptance Criteria

1. WHEN 用户提供半秒Tick数据 THEN THE TickAggregator SHALL 支持聚合为1min、5min、15min、30min、1hour、daily等周期
2. WHEN 聚合K线时 THEN THE TickAggregator SHALL 计算OHLCV（开盘价、最高价、最低价、收盘价、成交量）
3. WHEN 聚合K线时 THEN THE TickAggregator SHALL 计算持仓量（open_interest）的周期末值
4. WHEN 聚合K线时 THEN THE TickAggregator SHALL 计算成交额（turnover）的周期累计值
5. THE TickAggregator SHALL 支持自定义聚合周期（如3min、7min等非标准周期）
6. WHEN Tick数据存在缺失 THEN THE TickAggregator SHALL 使用前值填充或标记为NaN
7. THE TickAggregator SHALL 返回PriceData兼容的数据结构

### Requirement 2: 数据预处理与长期均衡关系识别

**User Story:** As a 量化研究员, I want to 对期货数据进行平稳性检验和协整分析, so that 可以识别变量间的长期均衡关系并为PCMCI因果分析提供高质量的变量池。

#### Acceptance Criteria

1. WHEN 用户提供期货数据 THEN THE FuturesCausalAnalyzer SHALL 执行ADF平稳性检验并区分平稳/非平稳变量
2. WHEN 存在非平稳变量 THEN THE FuturesCausalAnalyzer SHALL 对非平稳变量对执行EG协整检验识别长期均衡关系
3. WHEN 检测到协整关系 THEN THE FuturesCausalAnalyzer SHALL 记录协整变量对作为PCMCI分析的优先变量池
4. WHEN 数据包含异常值 THEN THE FuturesCausalAnalyzer SHALL 使用IQR方法替换异常值为边界值
5. THE FuturesCausalAnalyzer SHALL 支持不同数据周期（tick_500ms、1min、5min、daily）的参数自动适配
6. THE 协整检验结果 SHALL 包含协整统计量、p值和协整向量

### Requirement 3: 滚动窗口PCMCI短期动态因果分析

**User Story:** As a 量化研究员, I want to 在多个滚动窗口上执行PCMCI因果分析, so that 可以识别变量间的短期动态因果关系。

#### Acceptance Criteria

1. WHEN 用户指定窗口大小列表 THEN THE FuturesCausalAnalyzer SHALL 对每个窗口大小执行滚动PCMCI分析
2. WHEN 存在协整变量池 THEN THE FuturesCausalAnalyzer SHALL 优先使用协整变量进行PCMCI分析
3. WHEN 执行PCMCI分析时 THEN THE FuturesCausalAnalyzer SHALL 使用偏相关检验（ParCorr）作为条件独立性检验方法
4. WHEN PCMCI返回结果 THEN THE FuturesCausalAnalyzer SHALL 提取p值小于0.05的显著因果边
5. FOR ALL 显著因果边 THE FuturesCausalAnalyzer SHALL 记录原因变量、结果变量、滞后阶数、p值和因果强度
6. WHEN 数据周期为tick_500ms THEN THE FuturesCausalAnalyzer SHALL 使用max_lag=5（2.5秒）
7. WHEN 数据周期为daily THEN THE FuturesCausalAnalyzer SHALL 使用max_lag=14（2周）

### Requirement 4: 因果图稳定性检验

**User Story:** As a 量化研究员, I want to 通过滚动窗口检验因果图的稳定性, so that 可以过滤噪声并获得可靠的因果结构。

#### Acceptance Criteria

1. WHEN 多窗口PCMCI分析完成 THEN THE FuturesCausalAnalyzer SHALL 聚合所有窗口的因果边进行稳定性检验
2. WHEN 聚合因果边时 THEN THE FuturesCausalAnalyzer SHALL 使用(原因变量, 结果变量, 滞后阶数)作为唯一标识
3. WHEN 计算因果边频率 THEN THE FuturesCausalAnalyzer SHALL 统计每条边在所有窗口中的出现比例
4. WHEN 因果边频率超过阈值（默认0.8） THEN THE FuturesCausalAnalyzer SHALL 将其标记为稳定因果边
5. FOR ALL 稳定因果边 THE FuturesCausalAnalyzer SHALL 计算平均因果强度和平均p值
6. THE 稳定性检验结果 SHALL 包含每条边的出现频率、强度方差和p值分布
7. THE FuturesCausalAnalyzer SHALL 计算整体因果图稳定性得分（稳定边数/总边数）

### Requirement 5: 因果网络可视化

**User Story:** As a 量化研究员, I want to 将稳定因果关系可视化为有向网络图, so that 可以直观理解变量间的因果结构。

#### Acceptance Criteria

1. WHEN 稳定因果边识别完成 THEN THE FuturesCausalAnalyzer SHALL 构建NetworkX有向图
2. WHEN 绘制因果网络时 THEN THE FuturesCausalAnalyzer SHALL 按因果强度设置边的宽度
3. WHEN 绘制因果网络时 THEN THE FuturesCausalAnalyzer SHALL 在边上标注滞后阶数和因果强度
4. THE FuturesCausalAnalyzer SHALL 支持将因果网络图保存为PNG文件
5. IF 无稳定因果边 THEN THE FuturesCausalAnalyzer SHALL 跳过可视化并提示用户

### Requirement 6: Alpha因子生成

**User Story:** As a 量化研究员, I want to 将因果关系转化为可交易的Alpha因子, so that 可以直接用于策略开发。

#### Acceptance Criteria

1. WHEN 稳定因果边存在 THEN THE FuturesCausalAnalyzer SHALL 筛选指向目标变量的因果边
2. WHEN 计算因果权重时 THEN THE FuturesCausalAnalyzer SHALL 按因果强度归一化权重
3. WHEN 生成Alpha因子时 THEN THE FuturesCausalAnalyzer SHALL 对原因变量进行滞后对齐
4. WHEN 生成Alpha因子时 THEN THE FuturesCausalAnalyzer SHALL 对原因变量进行标准化（零均值、单位方差）
5. THE Alpha因子 SHALL 为零均值、单位方差的标准化序列
6. IF 无指向目标变量的因果边 THEN THE FuturesCausalAnalyzer SHALL 返回None并提示用户

### Requirement 7: 因果分析报告生成

**User Story:** As a 量化研究员, I want to 生成包含因果图、强度、滞后结构和交易建议的分析报告, so that 可以系统化地记录和分享分析结果。

#### Acceptance Criteria

1. WHEN 因果分析完成 THEN THE FuturesCausalAnalyzer SHALL 生成CausalReport对象
2. THE CausalReport SHALL 包含因果图（NetworkX DiGraph对象）
3. THE CausalReport SHALL 包含因果强度矩阵（val_matrix）
4. THE CausalReport SHALL 包含滞后结构信息（lag_structure字典）
5. THE CausalReport SHALL 包含稳定性得分（基于因果边频率的0-1分数）
6. THE CausalReport SHALL 包含基于因果结构的交易策略建议（trading_suggestions列表）
7. THE FuturesCausalAnalyzer SHALL 支持LLM辅助生成交易建议（通过LLMParser）
8. THE CausalReport SHALL 支持导出为Markdown格式，兼容DocumentManager存储
9. WHEN 导出Markdown报告 THEN THE CausalReport SHALL 包含因果网络图的Base64编码图片

### Requirement 8: 与回测框架和因子管理系统集成

**User Story:** As a 量化研究员, I want to 将因果分析结果与现有回测框架和因子管理系统集成, so that 可以直接使用因果因子进行回测并追踪分析历史。

#### Acceptance Criteria

1. THE FuturesCausalAnalyzer SHALL 替代RankICCalculator作为因子评价的主要方法
2. WHEN 回测完成 THEN THE BacktestResult SHALL 包含causal_analysis_result字段（替代rank_ic_result）
3. THE CausalAnalysisResult SHALL 包含稳定因果边列表、因果网络、Alpha因子、CausalReport
4. THE BacktestRecord实体 SHALL 扩展支持因果分析指标（causal_stability_score、causal_edge_count、alpha_factor_correlation）
5. THE BacktestRecordManager SHALL 支持按因果分析指标筛选回测记录
6. WHEN 因果分析报告生成 THEN THE DocumentManager SHALL 支持存储Markdown格式的因果报告
7. THE integration SHALL 保持与现有回测框架API的向后兼容性（RankIC相关字段可选）
8. THE Factor_Manager SHALL 支持查询因子的因果分析历史记录

### Requirement 9: 测试覆盖

**User Story:** As a 开发者, I want to 确保因果分析的正确性和稳定性, so that 可以信任分析结果。

#### Acceptance Criteria

1. THE 测试套件 SHALL 包含K线聚合正确性的属性测试（OHLCV计算）
2. THE 测试套件 SHALL 包含平稳性检验结果正确性的属性测试
3. THE 测试套件 SHALL 包含协整检验结果正确性的属性测试
4. THE 测试套件 SHALL 包含PCMCI因果边提取正确性的属性测试
5. THE 测试套件 SHALL 包含稳定因果边聚合逻辑的属性测试
6. THE 测试套件 SHALL 包含Alpha因子生成的round-trip属性测试
7. FOR ALL 有效输入数据，因果分析流程 SHALL 不抛出未处理异常
