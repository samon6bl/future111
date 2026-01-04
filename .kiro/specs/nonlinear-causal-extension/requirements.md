# Requirements Document

## Introduction

本功能扩展现有的 PCMCI 因果分析模块，增加非线性条件独立性检验支持（GPDC、CMIknn）和 DYNOTEARS 算法的 GPU 加速能力。目标是为量化研究员提供更强大的非线性因果关系发现工具，同时通过 GPU 加速提升大规模数据分析的效率。

## Glossary

- **PCMCI_Analyzer**: PCMCI因果分析器，使用tigramite库执行因果发现
- **ParCorr**: 线性偏相关条件独立性检验（当前默认）
- **GPDC**: 高斯过程距离相关检验，用于非线性因果关系检测
- **CMIknn**: 基于k近邻的条件互信息检验，用于非线性因果关系检测
- **Independence_Test**: 条件独立性检验接口，tigramite的检验基类
- **DYNOTEARS**: 动态因果发现算法，支持时序数据的因果结构学习
- **GPU_Accelerator**: GPU加速器，使用CUDA/PyTorch进行矩阵运算加速
- **Nonlinear_Config**: 非线性检验配置类
- **Test_Type**: 检验类型枚举（LINEAR/GPDC/CMIKNN）

## Requirements

### Requirement 1: 非线性条件独立性检验类型支持

**User Story:** As a 量化研究员, I want to 选择不同的条件独立性检验方法, so that I can 检测线性和非线性因果关系。

#### Acceptance Criteria

1. THE Nonlinear_Config SHALL define a Test_Type enum with values LINEAR, GPDC, and CMIKNN
2. WHEN Test_Type is LINEAR, THE PCMCI_Analyzer SHALL use ParCorr for independence testing
3. WHEN Test_Type is GPDC, THE PCMCI_Analyzer SHALL use GPDC for independence testing
4. WHEN Test_Type is CMIKNN, THE PCMCI_Analyzer SHALL use CMIknn for independence testing
5. THE Nonlinear_Config SHALL provide default parameters for each Test_Type

### Requirement 2: GPDC 高斯过程检验配置

**User Story:** As a 量化研究员, I want to 配置GPDC检验参数, so that I can 调整非线性检测的灵敏度。

#### Acceptance Criteria

1. THE Nonlinear_Config SHALL include gpdc_significance parameter with default value "analytic"
2. THE Nonlinear_Config SHALL include gpdc_gp_params parameter for Gaussian process configuration
3. WHEN GPDC is selected, THE PCMCI_Analyzer SHALL initialize GPDC with configured parameters
4. IF gpdc_gp_params is None, THEN THE PCMCI_Analyzer SHALL use tigramite default GP parameters

### Requirement 3: CMIknn 互信息检验配置

**User Story:** As a 量化研究员, I want to 配置CMIknn检验参数, so that I can 平衡检测精度和计算速度。

#### Acceptance Criteria

1. THE Nonlinear_Config SHALL include cmiknn_significance parameter with default value "shuffle_test"
2. THE Nonlinear_Config SHALL include cmiknn_knn parameter with default value 0.1
3. THE Nonlinear_Config SHALL include cmiknn_shuffle_neighbors parameter with default value 5
4. WHEN CMIknn is selected, THE PCMCI_Analyzer SHALL initialize CMIknn with configured parameters

### Requirement 4: 两阶段分析策略

**User Story:** As a 量化研究员, I want to 先用线性检验快速筛选再用非线性检验验证, so that I can 在保证精度的同时提高效率。

#### Acceptance Criteria

1. THE Nonlinear_Config SHALL include two_stage_analysis boolean parameter with default False
2. WHEN two_stage_analysis is True, THE PCMCI_Analyzer SHALL first run ParCorr to identify candidate pairs
3. WHEN two_stage_analysis is True, THE PCMCI_Analyzer SHALL then run nonlinear test only on candidate pairs
4. THE PCMCI_Analyzer SHALL return TwoStageResult containing both linear and nonlinear results
5. THE TwoStageResult SHALL include speedup_ratio comparing two-stage vs full nonlinear analysis

### Requirement 5: DYNOTEARS 算法实现

**User Story:** As a 量化研究员, I want to 使用DYNOTEARS算法进行因果发现, so that I can 获得另一种因果结构学习方法。

#### Acceptance Criteria

1. THE CausalMethod enum SHALL include DYNOTEARS value
2. THE DYNOTEARS_Analyzer SHALL implement causal discovery using DYNOTEARS algorithm
3. THE DYNOTEARS_Config SHALL include lambda_w parameter for W matrix regularization
4. THE DYNOTEARS_Config SHALL include lambda_a parameter for A matrix regularization
5. THE DYNOTEARS_Config SHALL include max_iter parameter with default value 100
6. THE DYNOTEARS_Analyzer SHALL return edges compatible with existing CausalEdge format

### Requirement 6: GPU 加速支持

**User Story:** As a 量化研究员, I want to 使用GPU加速DYNOTEARS计算, so that I can 处理大规模数据集。

#### Acceptance Criteria

1. THE DYNOTEARS_Config SHALL include use_gpu boolean parameter with default False
2. WHEN use_gpu is True AND GPU is available, THE DYNOTEARS_Analyzer SHALL use PyTorch CUDA tensors
3. WHEN use_gpu is True AND GPU is not available, THE DYNOTEARS_Analyzer SHALL fallback to CPU with warning
4. THE DYNOTEARS_Analyzer SHALL provide gpu_available property to check CUDA availability
5. THE DYNOTEARS_Analyzer SHALL report device_used in result metadata

### Requirement 7: 性能监控和报告

**User Story:** As a 量化研究员, I want to 查看非线性分析的性能统计, so that I can 评估不同方法的效率。

#### Acceptance Criteria

1. THE NonlinearStats SHALL include test_type used for analysis
2. THE NonlinearStats SHALL include computation_time in seconds
3. THE NonlinearStats SHALL include memory_usage_mb for peak memory consumption
4. WHEN GPU is used, THE NonlinearStats SHALL include gpu_memory_mb
5. THE CausalReport SHALL include nonlinear_stats when nonlinear tests are used

### Requirement 8: 向后兼容性

**User Story:** As a 现有用户, I want to 保持现有API不变, so that I can 无需修改代码即可升级。

#### Acceptance Criteria

1. THE PCMCIConfig SHALL maintain all existing parameters with same defaults
2. WHEN test_type is not specified, THE PCMCI_Analyzer SHALL default to LINEAR (ParCorr)
3. THE FuturesCausalAnalyzer.analyze() SHALL accept optional nonlinear_config parameter
4. IF nonlinear_config is None, THEN THE FuturesCausalAnalyzer SHALL use linear analysis
