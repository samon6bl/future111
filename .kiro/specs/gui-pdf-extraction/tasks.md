# Implementation Plan

## Overview

本实现计划将GUI PDF因子提取界面功能分解为5个主要任务,共16个子任务。任务按照配置管理→服务层扩展→状态管理→UI组件→集成的顺序组织,确保依赖关系清晰,支持增量开发和测试。

### Task Breakdown
- **Major Tasks**: 5 (配置管理、服务层、状态管理、UI组件、集成测试)
- **Sub-tasks**: 16
- **Total Requirements**: 10 (全部覆盖)
- **Estimated Effort**: 1-3小时/子-task

### Parallel Execution Opportunities
- **任务1.1和1.2** (P): 配置数据类和UI组件可并行开发
- **任务2.1和2.2** (P): OCR和LLM服务方法可并行实现
- **任务3.1和1.2** (P): 状态数据类可并行于配置UI开发

---

## Implementation Tasks

### 1. 配置管理扩展

扩展应用配置系统,支持OCR和LLM API配置,提供配置输入和持久化功能。

- [x] 1.1 (P) 扩展配置数据模型
  - 在AppConfig dataclass中添加ocr_config和llm_config字段(Optional[OCRConfig], Optional[LLMConfig])
  - 确保配置向后兼容,不破坏现有配置加载逻辑
  - 添加配置验证逻辑,检查API密钥非空且长度合理(>10字符)
  - 实现配置默认值处理(未配置时为None)
  - _Requirements: 9_

- [x] 1.2 (P) 创建AI配置UI组件
  - 在设置侧边栏添加"AI提取配置"分组
  - 创建OCR配置输入组件(API密钥password输入框、API端点text输入框、模型选择dropdown)
  - 创建LLM配置输入组件(API密钥password输入框、API端点text输入框、模型选择dropdown、温度slider、最大tokens number输入)
  - 实现"测试连接"按钮,调用FactorService.test_api_connection()
  - 实现配置保存按钮,调用save_config()持久化到YAML
  - 显示测试连接结果(成功/失败消息)
  - _Requirements: 9_

---

### 2. 服务层扩展

扩展FactorService,添加文档提取相关的方法,封装OCR和LLM API调用。

- [x] 2.1 (P) 实现OCR提取服务方法
  - 在FactorService中添加extract_from_document(file_path: str)方法
  - 实现文件路径验证,检查文件存在性和支持格式(.pdf, .png, .jpg, .jpeg)
  - 实现文件大小验证,拒绝超过10MB的文件
  - 调用self.system.ocr.extract_from_pdf()或extract_from_image()
  - 捕获OCRAPIError异常,返回友好的错误消息
  - 实现超时控制(30秒)
  - 返回tuple[bool, str, Optional[str]](成功标志、Markdown内容/错误消息、错误详情)
  - _Requirements: 1, 2, 8_

- [x] 2.2 (P) 实现LLM解析服务方法
  - 在FactorService中添加parse_factor_from_markdown(markdown: str)方法
  - 实现Markdown非空验证
  - 调用self.system.llm.parse_factor(markdown)
  - 捕获LLMAPIError异常,返回友好的错误消息
  - 实现超时控制(30秒)
  - 返回tuple[bool, Union[FactorExtraction, str]](成功标志、FactorExtraction或错误消息)
  - 处理LLM部分结果情况,标记missing_fields
  - _Requirements: 3, 8_

- [x] 2.3 实现因子创建服务方法
  - 在FactorService中添加create_factor_from_extraction(extraction, edits)方法
  - 实现用户编辑字段与提取结果的合并逻辑(edits参数覆盖extraction字段)
  - 实现因子名称唯一性验证,检查是否已存在
  - 实现必填字段验证(name字段必须非空)
  - 调用self.system.create_factor()创建因子
  - 捕获DuplicateFactorNameError和InvalidFactorDataError异常
  - 返回tuple[bool, Union[str, Exception]](成功标志、factor_id或异常对象)
  - _Requirements: 4, 5, 8_

- [x] 2.4 实现API连接测试方法
  - 在FactorService中添加test_api_connection(config_type, config)方法
  - 实现临时FactorManagementSystem实例创建(传入test配置)
  - 执行简单的API调用验证(如发送空请求或获取模型列表)
  - 捕获API异常并返回友好的错误消息
  - 返回tuple[bool, str](成功标志、消息)
  - _Requirements: 9_

---

### 3. 状态管理实现

创建文档提取页面的状态管理数据类和组件集合。

- [x] 3.1 (P) 创建工作流状态数据类
  - 创建ExtractionPageState dataclass
  - 添加current_step字段(str),支持uploaded/ocr_extracted/llm_parsed/created状态
  - 添加file_path, file_name, file_size字段存储文件信息
  - 添加markdown_content字段存储OCR提取内容
  - 添加factor_extraction字段存储LLM解析结果(Optional[FactorExtraction])
  - 添加error_message字段存储错误消息
  - 添加is_processing字段防止重复提交
  - 实现状态转换验证方法(如verify_step_transition(from_step, to_step))
  - _Requirements: 6_

- [x] 3.2 创建组件集合数据类
  - 创建ExtractionComponents dataclass
  - 添加file_upload组件(Any类型)
  - 添加ocr_button, llm_button, save_button, reset_button组件
  - 添加markdown_preview和json_preview组件
  - 添加factor_form字段(Dict[str, Any])存储表单组件
  - _Requirements: 1, 6, 7_

---

### 4. UI组件实现

实现文档提取页面的所有UI组件,包括文件上传、OCR/LLM处理、表单编辑和预览面板。

- [x] 4.1 实现文档上传组件
  - 创建file_upload组件(mo.ui.file),限制文件类型为.pdf, .png, .jpg, .jpeg
  - 实现文件上传成功后的处理逻辑
  - 显示文件名、文件大小、文件类型
  - 实现图片预览(显示缩略图)
  - 实现PDF预览(显示页数,使用PyPDF2库)
  - 实现文件格式验证,不支持的格式显示错误消息
  - 实现文件大小验证,超过10MB显示警告
  - 检查数据库连接状态,未连接时禁用上传并提示
  - 更新ExtractionPageState(uploaded状态)
  - _Requirements: 1, 7, 8, 10_

- [x] 4.2 实现OCR提取按钮和预览
  - 创建ocr_button组件(mo.ui.button),标签"OCR提取"
  - 实现按钮点击事件处理
  - 检查OCR配置是否已设置,未设置显示配置错误提示
  - 调用FactorService.extract_from_document()
  - 显示加载指示器(mo.md("处理中..."))
  - OCR成功后更新ExtractionPageState(ocr_extracted状态)
  - 在markdown_preview组件显示提取的Markdown内容
  - 实现Markdown内容折叠功能(>1000字符)
  - 实现"复制Markdown"按钮,复制内容到剪贴板
  - 允许用户手动编辑Markdown内容
  - OCR失败显示错误消息并保留工作流状态
  - 启用llm_button
  - _Requirements: 2, 6, 7, 8_

- [x] 4.3 实现LLM解析按钮和表单填充
  - 创建llm_button组件,标签"LLM解析因子",初始状态禁用
  - 实现按钮点击事件处理
  - 检查LLM配置是否已设置,未设置显示配置错误提示
  - 调用FactorService.parse_factor_from_markdown()
  - 显示加载指示器
  - LLM成功后更新ExtractionPageState(llm_parsed状态)
  - 根据FactorExtraction结果填充因子编辑表单
  - 提取到因子名称→填充name输入框
  - 提取到因子描述→填充description文本框
  - 提取到因子公式→填充formula输入框
  - 提取到参数信息→填充parameters表格
  - 提取到分类建议→选中category下拉选项
  - 未提取到的字段显示"未提取到"提示
  - 在json_preview组件显示提取的JSON结果(格式化展示)
  - 显示提取置信度指标
  - LLM失败显示错误消息并保留Markdown内容
  - 启用save_button
  - _Requirements: 3, 6, 7, 8_

- [x] 4.4 实现因子编辑表单
  - 创建name输入组件(mo.ui.text),实时验证名称唯一性
  - 创建description文本框组件(mo.ui.text)
  - 创建formula输入组件(mo.ui.text),验证公式格式
  - 创建category下拉组件(mo.ui.dropdown),显示完整分类树
  - 创建parameters表格组件
  - 实现"添加参数"按钮,显示参数名和参数值输入框
  - 实现"删除参数"按钮,从表格移除行
  - 实现"预览因子JSON"按钮,显示当前表单数据JSON预览
  - 实现表单修改检测,标记为"已修改"状态
  - 实现必填字段验证,提交时高亮错误字段
  - _Requirements: 4, 8_

- [x] 4.5 实现因子创建按钮和重新开始
  - 创建save_button组件,标签"创建因子",初始状态禁用
  - 实现按钮点击事件处理
  - 验证表单数据(必填字段、格式有效性)
  - 调用FactorService.create_factor_from_extraction()
  - 显示处理中状态,禁用按钮
  - 创建成功后显示成功提示
  - 跳转到因子列表页
  - 高亮显示新创建的因子行
  - 清空ExtractionPageState所有状态
  - 因子名称重复显示错误提示,保持表单状态
  - 数据库连接失败显示错误提示,保留表单数据
  - 创建reset_button组件,标签"重新开始"
  - 实现重新开始逻辑,清空所有步骤状态,返回上传文档步骤
  - _Requirements: 5, 6, 8, 10_

- [x] 4.6 实现工作流步骤指示器
  - 创建步骤指示器UI,包含4个步骤(上传文档 → OCR提取 → LLM解析 → 创建因子)
  - 使用mo.callout()组件显示步骤状态
  - 当前步骤进行中→蓝色信息callout,高亮显示
  - 当前步骤完成→绿色成功callout,标记"已完成"
  - 后续步骤未开始→灰色警告callout,标记"待开始",禁用相关按钮
  - 步骤执行失败→红色错误callout,标记"失败",显示错误信息
  - 点击已完成步骤允许查看该步骤的结果
  - 实现步骤状态动态更新逻辑
  - _Requirements: 6, 8_

---

### 5. 集成和测试

将文档提取功能集成到因子管理页面,编写测试用例。

- [x] 5.1 集成文档提取Tab到因子管理页面
  - 在factor_tabs中添加"extraction": "📄 文档提取因子"选项
  - 在factors.py中创建create_extraction_page_components()函数
  - 调用create_extraction_page_components()创建所有组件
  - 使用mo.state()创建ExtractionPageState响应式状态
  - 实现render_extraction_page()渲染函数
  - 添加Tab切换逻辑,切换到文档提取Tab时显示提取组件
  - 实现跨标签页状态保持(ExtractionPageState持久化)
  - 用户在编辑表单时切换标签页显示警告"当前有未保存的更改"
  - 验证与现有因子列表、分类管理、导入导出Tab的一致性
  - _Requirements: 6, 10_

- [x] 5.2 编写单元测试
  - 测试extract_from_document()方法(Mock OCR API)
  - 测试parse_factor_from_markdown()方法(Mock LLM API)
  - 测试create_factor_from_extraction()方法(Mock FMS)
  - 测试test_api_connection()方法(Mock API调用)
  - 测试API超时场景
  - 测试API密钥无效场景
  - 测试文件格式验证
  - 测试文件大小限制(10MB)
  - _Requirements: 1, 2, 3, 5, 8, 9_

- [x] 5.3 编写集成测试
  - 测试完整文档提取工作流(上传→OCR→LLM→创建因子)
  - 测试配置持久化(保存配置→重启应用→验证配置加载)
  - 测试错误恢复流程(API失败→修正配置→重试成功)
  - 测试工作流中断恢复(保留已完成步骤状态)
  - 测试跨标签页状态保持
  - _Requirements: 6, 8, 10_

- [ ] 5.4* 编写E2E测试
  - 测试文档上传流程(选择文件→验证文件信息显示)
  - 测试OCR提取流程(点击按钮→验证进度显示→验证Markdown预览)
  - 测试LLM解析流程(点击按钮→验证进度显示→验证表单填充)
  - 测试因子编辑流程(修改字段→验证实时验证→验证JSON预览)
  - 测试因子创建流程(提交表单→验证成功提示→验证跳转列表)
  - 测试配置管理流程(输入API密钥→测试连接→保存配置)
  - _Requirements: 1, 2, 3, 4, 5, 7, 9_

---

## Requirements Coverage Matrix

| Requirement ID | Description | Task Mappings |
|----------------|-------------|---------------|
| 1 | 文档上传功能 | 1.1, 3.2, 4.1 |
| 2 | OCR提取处理 | 2.1, 4.2 |
| 3 | LLM解析因子信息 | 2.2, 4.3 |
| 4 | 因子信息编辑 | 2.3, 4.4 |
| 5 | 因子创建和保存 | 2.3, 4.5 |
| 6 | 工作流状态管理 | 3.1, 4.6, 5.1 |
| 7 | 提取结果预览 | 3.2, 4.2, 4.3 |
| 8 | 错误处理和用户引导 | 2.1, 2.2, 2.3, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6 |
| 9 | 配置集成 | 1.1, 1.2, 2.4 |
| 10 | 集成和扩展性 | 4.1, 4.5, 5.1, 5.3 |

**Coverage Verification**: ✅ All 10 requirements mapped to implementation tasks.

---

## Dependencies & Ordering

### Critical Path
1. **配置管理** (Task 1) → **服务层** (Task 2) → **状态管理** (Task 3) → **UI组件** (Task 4) → **集成测试** (Task 5)

### Parallel Execution Opportunities
- Task 1.1 (配置数据类) **||** Task 1.2 (配置UI)
- Task 2.1 (OCR方法) **||** Task 2.2 (LLM方法)
- Task 3.1 (状态数据类) **||** Task 1.2 (配置UI)
- Task 5.2 (单元测试) **||** Task 5.3 (集成测试) [After Task 4]

### Prerequisites
- Task 2 requires Task 1.1 (配置数据类)
- Task 3 requires Task 2 (服务层方法)
- Task 4 requires Task 3 (状态管理)
- Task 5 requires Task 4 (UI组件完成)

---

## Notes

1. **Marimo Reactive Cell**: 所有UI组件必须遵循创建和值访问分离模式,参考现有factors.py实现
2. **Error Handling**: 所有API调用必须包含异常捕获和用户友好的错误消息
3. **State Immutability**: ExtractionPageState应通过创建新实例更新,而非修改属性
4. **Test Data**: 准备测试用PDF和图片文件,Mock OCR/LLM API响应
5. **API Keys**: 测试环境使用测试API密钥,生产环境用户自行配置
6. **Optional Tasks**: 5.4标记为`*`,可在MVP后补充,核心功能覆盖已在2.1-2.3,4.1-4.6中实现
