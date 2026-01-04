# Requirements Document

## Introduction

GUI PDF因子提取界面是对现有因子管理系统GUI的扩展,为量化研究员提供通过Web界面上传PDF/图片文档、使用OCR提取因子信息、并通过LLM解析自动创建因子的完整工作流。该功能集成现有的OCRExtractor和LLMParser后端服务,在GUI中提供直观的文档处理和因子提取体验。

## Glossary

- **PDF Extraction Tab**: GUI中的文档提取因子标签页,包含文件上传、OCR处理、LLM解析和因子编辑功能
- **Document Upload Component**: 文档上传组件,支持PDF和图片格式选择和预览
- **OCR Processing**: OCR提取处理,调用OCRExtractor将PDF/图片转为Markdown格式
- **LLM Parsing**: LLM解析处理,调用LLMParser从Markdown中提取结构化因子信息
- **Factor Edit Form**: 因子编辑表单,允许用户手动调整LLM提取的因子信息
- **Extraction Preview Panel**: 提取预览面板,显示OCR提取的Markdown内容和LLM解析结果
- **Workflow State Management**: 工作流状态管理,跟踪文件上传、OCR处理、LLM解析、因子创建等阶段

## Requirements

### Requirement 1: 文档上传功能

**User Story:** As a 量化研究员, I want to 通过GUI上传PDF或图片文档, so that I can 开始因子提取工作流。

#### Acceptance Criteria

1. WHEN 用户访问因子管理页面的"文档提取因子"标签页, THEN GUI SHALL 显示文档上传组件
2. WHEN 用户选择文件上传, THEN GUI SHALL 支持 `.pdf`、`.png`、`.jpg`、`.jpeg` 格式
3. WHEN 用户上传文件, THEN GUI SHALL 显示文件名、文件大小和文件类型
4. WHEN 文件上传成功, THEN GUI SHALL 显示文件预览(图片显示内容,PDF显示页数)
5. IF 用户上传不支持的文件格式, THEN GUI SHALL 显示错误提示并拒绝上传
6. IF 用户上传超过10MB的文件, THEN GUI SHALL 显示文件过大警告
7. WHERE 数据库未连接, THEN GUI SHALL 禁用文件上传并提示用户先连接数据库

### Requirement 2: OCR提取处理

**User Story:** As a 量化研究员, I want to 一键触发OCR提取将文档转为Markdown, so that I can 获得文档的文本内容。

#### Acceptance Criteria

1. WHEN 用户在文档上传后点击"OCR提取"按钮, THEN GUI SHALL 调用 FactorManagementSystem.ocr.extract_from_pdf() 或 extract_from_image()
2. WHILE OCR处理进行中, THEN GUI SHALL 显示加载指示器和进度提示
3. WHEN OCR提取成功完成, THEN GUI SHALL 在提取预览面板显示Markdown内容
4. WHERE 文档为多页PDF, THEN GUI SHALL 在Markdown内容中显示分页分隔符
5. IF OCR API调用失败, THEN GUI SHALL 显示错误消息包含API错误详情
6. IF OCR API密钥未配置, THEN GUI SHALL 显示配置错误提示并提供配置指引
7. WHEN OCR处理完成, THEN GUI SHALL 启用"LLM解析因子"按钮

### Requirement 3: LLM解析因子信息

**User Story:** As a 量化研究员, I want to 使用LLM自动从Markdown内容中提取因子信息, so that I can 快速创建因子而无需手动输入。

#### Acceptance Criteria

1. WHEN 用户在OCR提取完成后点击"LLM解析因子"按钮, THEN GUI SHALL 调用 FactorManagementSystem.llm.parse_factor()
2. WHILE LLM解析进行中, THEN GUI SHALL 显示加载指示器
3. WHEN LLM解析成功完成, THEN GUI SHALL 在因子编辑表单中填充提取的因子信息
4. WHERE LLM提取到因子名称, THEN GUI SHALL 填充名称输入框
5. WHERE LLM提取到因子描述, THEN GUI SHALL 填充描述文本框
6. WHERE LLM提取到因子公式, THEN GUI SHALL 填充公式输入框
7. WHERE LLM提取到参数信息, THEN GUI SHALL 填充参数表格
8. WHERE LLM提取到分类建议, THEN GUI SHALL 选中对应分类下拉选项
9. IF LLM无法提取某个字段, THEN GUI SHALL 在该字段显示提示信息"未提取到"
10. IF LLM API调用失败, THEN GUI SHALL 显示错误消息并保留Markdown内容供重试
11. WHEN LLM解析完成, THEN GUI SHALL 显示提取置信度指标

### Requirement 4: 因子信息编辑

**User Story:** As a 量化研究员, I want to 手动编辑LLM提取的因子信息, so that I can 修正提取错误或补充缺失信息。

#### Acceptance Criteria

1. WHEN LLM解析完成, THEN GUI SHALL 显示完整的因子编辑表单包含所有字段
2. WHEN 用户修改因子名称, THEN GUI SHALL 实时验证名称唯一性并显示重名提示
3. WHEN 用户修改因子公式, THEN GUI SHALL 验证公式格式有效性
4. WHEN 用户添加参数, THEN GUI SHALL 提供参数名和参数值输入框
5. WHEN 用户删除参数, THEN GUI SHALL 从参数表格移除该行
6. WHERE 用户选择分类, THEN GUI SHALL 显示完整的分类树形结构
7. WHEN 用户点击"预览因子JSON"按钮, THEN GUI SHALL 显示当前表单数据的JSON预览
8. IF 用户提交时有必填字段为空, THEN GUI SHALL 高亮显示错误字段并阻止提交
9. WHEN 用户修改任何字段, THEN GUI SHALL 标记表单为"已修改"状态

### Requirement 5: 因子创建和保存

**User Story:** As a 量化研究员, I want to 保存提取和编辑后的因子信息到数据库, so that I can 在因子库中管理该因子。

#### Acceptance Criteria

1. WHEN 用户点击"创建因子"按钮且表单验证通过, THEN GUI SHALL 调用 FactorManagementSystem.create_factor()
2. WHILE 因子创建进行中, THEN GUI SHALL 禁用提交按钮并显示处理中状态
3. WHEN 因子创建成功, THEN GUI SHALL 显示成功提示并跳转到因子列表页
4. WHERE 创建的因子在列表中, THEN GUI SHALL 高亮显示新创建的因子行
5. IF 因子名称已存在, THEN GUI SHALL 显示错误提示"因子名称已存在"并保持表单状态
6. IF 数据库连接失败, THEN GUI SHALL 显示错误提示并保留表单数据供重试
7. WHEN 因子创建成功, THEN GUI SHALL 清空提取工作流状态(文件上传、OCR内容、LLM结果)

### Requirement 6: 工作流状态管理

**User Story:** As a 量化研究员, I want to 看到清晰的工作流进度指示, so that I can 了解当前处理阶段。

#### Acceptance Criteria

1. WHEN 用户进入文档提取标签页, THEN GUI SHALL 显示工作流步骤指示器包含4个步骤(上传文档 → OCR提取 → LLM解析 → 创建因子)
2. WHEN 当前步骤完成, THEN GUI SHALL 标记该步骤为"已完成"状态
3. WHEN 当前步骤进行中, THEN GUI SHALL 高亮显示该步骤
4. WHERE 后续步骤未开始, THEN GUI SHALL 标记为"待开始"状态并禁用相关按钮
5. WHEN 用户点击已完成的步骤, THEN GUI SHALL 允许查看该步骤的结果
6. WHEN 用户点击"重新开始"按钮, THEN GUI SHALL 清空所有步骤状态并返回上传文档步骤
7. WHERE 步骤执行失败, THEN GUI SHALL 标记该步骤为"失败"状态并显示错误信息

### Requirement 7: 提取结果预览

**User Story:** As a 量化研究员, I want to 在整个工作流中查看OCR和LLM的提取结果, so that I can 验证提取准确性并调整策略。

#### Acceptance Criteria

1. WHEN OCR提取完成, THEN GUI SHALL 在预览面板显示Markdown内容的只读文本框
2. WHERE Markdown内容超过1000字符, THEN GUI SHALL 提供内容折叠功能
3. WHEN 用户点击"复制Markdown"按钮, THEN GUI SHALL 将Markdown内容复制到剪贴板
4. WHEN LLM解析完成, THEN GUI SHALL 在预览面板显示提取的JSON结果
5. WHERE LLM JSON包含嵌套结构, THEN GUI SHALL 使用格式化的JSON树形展示
6. WHEN 用户点击"重新解析"按钮, THEN GUI SHALL 保留OCR内容并重新调用LLM解析
7. IF OCR内容质量较差, THEN GUI SHALL 允许用户手动编辑Markdown内容
8. WHEN 用户编辑Markdown内容, THEN GUI SHALL 标记内容为"已修改"并启用重新解析

### Requirement 8: 错误处理和用户引导

**User Story:** As a 量化研究员, I want to 获得清晰的错误提示和操作指引, so that I can 快速解决问题并完成因子提取。

#### Acceptance Criteria

1. WHEN OCR或LLM API未配置, THEN GUI SHALL 显示配置指引链接到设置页面
2. WHERE API密钥未设置, THEN GUI SHALL 显示"请先在设置中配置DeepSeek API密钥"
3. IF 网络请求超时, THEN GUI SHALL 显示"请求超时,请检查网络连接或稍后重试"
4. WHEN 文档上传失败, THEN GUI SHALL 显示具体的失败原因(格式不支持、文件过大等)
5. WHERE LLM解析返回部分结果, THEN GUI SHALL 显示警告"部分字段未提取到,请手动补充"
6. IF 因子创建失败, THEN GUI SHALL 在错误消息中包含具体的失败原因(名称冲突、验证失败等)
7. WHEN 用户操作错误, THEN GUI SHALL 提供恢复建议(如"修改因子名称后重试")
8. WHERE 工作流中断, THEN GUI SHALL 保留已完成步骤的状态供用户从中断处继续

### Requirement 9: 配置集成

**User Story:** As a 系统管理员, I want to 在GUI设置中配置OCR和LLM API参数, so that I can 无需编辑配置文件即可启用PDF因子提取功能。

#### Acceptance Criteria

1. WHEN 用户访问设置页面, THEN GUI SHALL 显示"AI提取配置"分组包含OCR和LLM配置
2. WHERE OCR配置区域, THEN GUI SHALL 提供DeepSeek API密钥输入框和API端点配置
3. WHERE LLM配置区域, THEN GUI SHALL 提供LLM API密钥输入框、模型选择下拉框和API端点配置
4. WHEN 用户修改配置, THEN GUI SHALL 验证API密钥格式有效性
5. WHEN 用户点击"测试连接"按钮, THEN GUI SHALL 调用API进行连接测试
6. IF 测试连接成功, THEN GUI SHALL 显示成功提示"API连接正常"
7. IF 测试连接失败, THEN GUI SHALL 显示错误提示包含API错误详情
8. WHEN 用户保存配置, THEN GUI SHALL 持久化配置到应用配置文件

### Requirement 10: 集成和扩展性

**User Story:** As a 开发者, I want to 文档提取界面与现有因子管理系统无缝集成, so that I can 保持一致的用户体验和数据流。

#### Acceptance Criteria

1. WHERE 数据库未连接, THEN GUI SHALL 在所有标签页显示统一的"未连接数据库"提示
2. WHEN 因子创建成功, THEN GUI SHALL 刷新因子列表页显示新因子
3. WHERE 因子已关联分类, THEN GUI SHALL 在列表中正确显示分类名称
4. WHEN 用户在文档提取过程中切换到其他标签页, THEN GUI SHALL 保留工作流状态
5. IF 用户在编辑表单时切换标签页, THEN GUI SHALL 显示警告"当前有未保存的更改"
6. WHERE FactorManagementSystem提供新功能, THEN GUI SHALL 支持通过服务层调用新功能
7. WHEN 文档提取功能需要扩展, THEN GUI SHALL 采用组件化设计便于添加新步骤
8. WHERE 后端API变更, THEN GUI SHALL 通过FactorService隔离变更对UI的影响
