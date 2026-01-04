# Requirements Document

## Introduction

格兰杰因果扩展（Granger Causality Extension）是对现有期货因果分析系统的增强，在现有PCMCI因果分析基础上添加格兰杰因果检验作为快速选项。该扩展支持三种因果分析方法：PCMCI（精确但慢）、Granger（快速但简单）、Hybrid（先格兰杰筛选再PCMCI精化）。通过提供多种方法选择，用户可以根据数据规模和精度需求灵活选择分析策略。

## Glossary

- **CausalMethod**: 因果分析方法枚举，包含PCMCI、GRANGER、HYBRID三种选项
- **Granger_Causality**: 格兰杰因果检验，基于VAR模型的统计因果检验方法
- **Granger_Prefilter**: 格兰杰预筛选，使用格兰杰检验快速筛选候选因果对，再用PCMCI精化
- **VAR_Model**: 向量自回归模型，格兰杰因果检验的基础模型
- **F_Statistic**: F统计量，格兰杰因果检验的检验统计量
- **Granger_Edge**: 格兰杰因果边，通过格兰杰检验识别的因果关系
- **Hybrid_Analysis**: 混合分析，先用格兰杰快速筛选，再用PCMCI精确验证

## Requirements

### Requirement 1: 因果分析方法枚举

**User Story:** As a 量化研究员, I want to 选择不同的因果分析方法, so that 可以根据数据规模和精度需求灵活选择分析策略。

#### Acceptance Criteria

1. THE CausalMethod枚举 SHALL 包含PCMCI选项，表示使用完整PCMCI算法（精确但慢）
2. THE CausalMethod枚举 SHALL 包含GRANGER选项，表示仅使用格兰杰因果检验（快速但简单）
3. THE CausalMethod枚举 SHALL 包含HYBRID选项，表示先格兰杰筛选再PCMCI精化
4. THE PCMCIConfig SHALL 扩展支持method字段，默认值为CausalMethod.PCMCI
5. THE PCMCIConfig SHALL 扩展支持granger_prefilter字段，默认值为True
6. THE PCMCIConfig SHALL 扩展支持granger_threshold字段，默认值为0.05

### Requirement 2: 格兰杰因果检验实现

**User Story:** As a 量化研究员, I want to 使用格兰杰因果检验快速识别因果关系, so that 可以在大规模数据上快速获得初步因果结构。

#### Acceptance Criteria

1. WHEN 用户选择GRANGER方法 THEN THE GrangerAnalyzer SHALL 对所有变量对执行格兰杰因果检验
2. WHEN 执行格兰杰检验时 THEN THE GrangerAnalyzer SHALL 使用statsmodels的grangercausalitytests函数
3. WHEN 格兰杰检验返回结果 THEN THE GrangerAnalyzer SHALL 提取F统计量和p值
4. WHEN p值小于granger_threshold THEN THE GrangerAnalyzer SHALL 将该变量对标记为显著因果关系
5. THE GrangerAnalyzer SHALL 支持指定最大滞后阶数（max_lag）
6. THE GrangerAnalyzer SHALL 返回与CausalEdge兼容的结果格式
7. WHEN 数据长度不足 THEN THE GrangerAnalyzer SHALL 返回空结果而非抛出异常

### Requirement 3: 混合分析模式

**User Story:** As a 量化研究员, I want to 使用混合分析模式, so that 可以在保证精度的同时提高分析效率。

#### Acceptance Criteria

1. WHEN 用户选择HYBRID方法 THEN THE FuturesCausalAnalyzer SHALL 先执行格兰杰预筛选
2. WHEN 格兰杰预筛选完成 THEN THE FuturesCausalAnalyzer SHALL 仅对显著变量对执行PCMCI分析
3. WHEN granger_prefilter为True且method为PCMCI THEN THE FuturesCausalAnalyzer SHALL 自动启用混合模式
4. THE 混合模式 SHALL 显著减少PCMCI分析的变量组合数量
5. THE 混合模式结果 SHALL 包含格兰杰筛选阶段和PCMCI精化阶段的统计信息
6. IF 格兰杰预筛选未发现显著关系 THEN THE FuturesCausalAnalyzer SHALL 跳过PCMCI分析并返回空结果

### Requirement 4: 滚动窗口格兰杰分析

**User Story:** As a 量化研究员, I want to 在滚动窗口上执行格兰杰分析, so that 可以识别时变的因果关系。

#### Acceptance Criteria

1. WHEN 用户指定窗口大小列表 THEN THE GrangerAnalyzer SHALL 对每个窗口执行格兰杰检验
2. THE 滚动格兰杰分析 SHALL 返回与PCMCIAnalyzer兼容的WindowResult格式
3. THE GrangerAnalyzer SHALL 支持与StabilityAnalyzer集成进行稳定性检验
4. WHEN 单个窗口分析失败 THEN THE GrangerAnalyzer SHALL 记录空结果并继续下一窗口

### Requirement 5: 配置向后兼容

**User Story:** As a 开发者, I want to 确保新配置与现有代码向后兼容, so that 现有用户无需修改代码即可继续使用。

#### Acceptance Criteria

1. THE PCMCIConfig默认配置 SHALL 保持与现有行为一致（method=PCMCI, granger_prefilter=False）
2. THE FuturesCausalAnalyzer.analyze() SHALL 在不指定method时使用PCMCI方法
3. THE 现有测试 SHALL 在新配置下继续通过
4. THE CausalAnalysisResult SHALL 扩展支持method字段记录使用的分析方法
5. THE CausalReport SHALL 扩展支持显示使用的分析方法

### Requirement 6: 性能对比

**User Story:** As a 量化研究员, I want to 了解不同方法的性能差异, so that 可以做出合理的方法选择。

#### Acceptance Criteria

1. THE GrangerAnalyzer SHALL 在相同数据上比PCMCI快至少5倍
2. THE HYBRID模式 SHALL 在变量数量大于5时比纯PCMCI快至少2倍
3. THE CausalAnalysisResult SHALL 包含analysis_time字段记录分析耗时
4. THE CausalReport SHALL 包含性能统计信息（分析耗时、变量数、窗口数）

### Requirement 7: 测试覆盖

**User Story:** As a 开发者, I want to 确保格兰杰因果扩展的正确性, so that 可以信任分析结果。

#### Acceptance Criteria

1. THE 测试套件 SHALL 包含格兰杰因果检验正确性的属性测试
2. THE 测试套件 SHALL 包含混合模式筛选逻辑的属性测试
3. THE 测试套件 SHALL 包含方法选择配置的属性测试
4. THE 测试套件 SHALL 包含向后兼容性的回归测试
5. FOR ALL 有效输入数据，格兰杰分析流程 SHALL 不抛出未处理异常
