# 因子管理系统文档 (factor_management)

因子全生命周期管理系统，支持因子 CRUD、回测记录、文档管理和 AI 信息提取。

## 安装

```bash
uv pip install -e ".[dev]"
```

## 核心组件

### FactorManagementSystem

主入口 facade 类，整合所有管理功能。

```python
from factor_management import FactorManagementSystem

system = FactorManagementSystem(db_path="factors.db")
```

### Factor

因子实体。

```python
from factor_management import Factor, FactorStatus

factor = Factor(
    name="MA_Cross_5_20",
    description="5日与20日均线交叉策略",
    formula="cross(ma(close, 5), ma(close, 20))",
    status=FactorStatus.ACTIVE,
    parameters={"fast_period": 5, "slow_period": 20},
)
```

### Category

分类实体，支持层级结构。

```python
from factor_management import Category

category = Category(
    name="动量因子",
    description="基于价格动量的因子",
    parent_id=None,  # 顶级分类
)
```

## 使用示例

### 因子管理

```python
from factor_management import FactorManagementSystem

system = FactorManagementSystem(db_path="factors.db")

# 创建分类
category = system.create_category("动量因子", description="基于价格动量")

# 创建因子
factor = system.create_factor(
    name="MA_Cross_5_20",
    description="均线交叉策略",
    category_id=category.id,
    parameters={"fast_period": 5, "slow_period": 20},
)

# 查询因子
factors = system.list_factors(category_id=category.id)

# 更新因子
system.update_factor(factor.id, description="更新后的描述")

# 删除因子
system.delete_factor(factor.id)
```


### 回测记录

```python
# 直接记录回测结果
record = system.record_backtest_direct(
    factor_id=factor.id,
    total_return=0.15,
    sharpe_ratio=1.5,
    max_drawdown=-0.08,
    win_rate=0.55,
    trade_count=120,
    rank_ic_mean=0.05,
    rank_ic_ir=0.8,
)

# 查询回测历史
history = system.get_backtest_history(factor_id=factor.id)
for record in history:
    print(f"{record.timestamp}: 收益={record.total_return:.2%}")
```

### 使用装饰器自动记录

```python
from factor_management.integration import record_backtest

@record_backtest(system=system, factor_id=factor.id)
def run_backtest(close, params):
    result = backtester.run_single(
        close=close,
        signal_func=ma_crossover_signal,
        params=params,
    )
    return result

# 执行回测，结果自动记录
result = run_backtest(close, {'fast_period': 5, 'slow_period': 20})
```

### 文档管理

```python
# 上传文档
doc = system.upload_document(
    factor_id=factor.id,
    file_path="research_paper.pdf",
    title="因子研究报告",
)

# 全文搜索
results = system.search_documents("动量因子")
```

### 数据导入导出

```python
# 导出因子库
system.export_library("backup.json")

# 导入因子库
system.import_library("backup.json", mode="merge")
```

## AI 功能

### OCR 提取

```python
from factor_management import OCRExtractor, OCRConfig

extractor = OCRExtractor(
    config=OCRConfig(
        api_key="your-api-key",
        base_url="https://api.deepseek.com",
    ),
)
markdown = extractor.extract("image.png")
```

### LLM 因子信息提取

```python
from factor_management import LLMParser, LLMConfig

parser = LLMParser(
    config=LLMConfig(
        api_key="your-api-key",
        model="deepseek-chat",
    ),
)
extraction = parser.extract_factor_info(markdown_content)
```

## 错误处理

```python
from factor_management import (
    DuplicateFactorNameError,
    FactorNotFoundError,
    CategoryNotFoundError,
)

try:
    system.create_factor(name="existing_name", ...)
except DuplicateFactorNameError:
    print("因子名称已存在")
```
