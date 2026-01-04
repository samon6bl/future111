"""
Parameter Form Component Module

参数表单组件模块，提供：
- ParamMode: 参数模式枚举 (SINGLE, LIST, RANGE)
- ParamConfig: 参数配置数据类
- StrategyConfig: 策略配置数据类
- BacktestFormData: 回测表单数据类
- 参数网格生成函数
- 参数组合计数函数
- 策略参数控件配置生成
- 参数模板保存和加载
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from enum import Enum
from itertools import product
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union


class ParamMode(Enum):
    """参数模式
    
    Attributes:
        SINGLE: 单值模式 - 使用单个固定值
        LIST: 列表模式 - 使用预定义的值列表
        RANGE: 范围模式 - 使用起始值、结束值和步长生成值序列
    """
    SINGLE = "single"
    LIST = "list"
    RANGE = "range"


class ParamType(Enum):
    """参数类型
    
    Attributes:
        INT: 整数类型
        FLOAT: 浮点数类型
        STR: 字符串类型
        BOOL: 布尔类型
    """
    INT = "int"
    FLOAT = "float"
    STR = "str"
    BOOL = "bool"


@dataclass
class ParamConfig:
    """参数配置
    
    定义单个策略参数的配置信息。
    
    Attributes:
        name: 参数名称（代码中使用）
        label: 参数标签（UI 显示）
        param_type: 参数类型
        default: 默认值
        mode: 参数模式（单值/列表/范围）
        min_value: 最小值（用于范围模式和 UI 验证）
        max_value: 最大值（用于范围模式和 UI 验证）
        step: 步长（用于范围模式）
        options: 可选值列表（用于下拉选择）
        description: 参数描述
        value: 当前值（单值模式）
        values: 值列表（列表模式）
        range_start: 范围起始值（范围模式）
        range_end: 范围结束值（范围模式）
        range_step: 范围步长（范围模式）
    """
    name: str
    label: str
    param_type: Union[str, ParamType]
    default: Any
    mode: ParamMode = ParamMode.SINGLE
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    step: Optional[float] = None
    options: Optional[List[Any]] = None
    description: Optional[str] = None
    # 当前配置的值
    value: Optional[Any] = None
    values: Optional[List[Any]] = None
    range_start: Optional[float] = None
    range_end: Optional[float] = None
    range_step: Optional[float] = None
    
    def __post_init__(self):
        """初始化后处理"""
        # 转换 param_type 为字符串
        if isinstance(self.param_type, ParamType):
            self.param_type = self.param_type.value
        # 如果没有设置 value，使用 default
        if self.value is None:
            self.value = self.default



@dataclass
class StrategyConfig:
    """策略配置
    
    定义一个交易策略的完整配置。
    
    Attributes:
        name: 策略名称（代码中使用）
        label: 策略标签（UI 显示）
        params: 策略参数列表
        signal_func: 信号生成函数（可选，用于回测执行）
        description: 策略描述
    """
    name: str
    label: str
    params: List[ParamConfig]
    signal_func: Optional[Callable] = None
    description: Optional[str] = None


@dataclass
class BacktestFormData:
    """回测表单数据
    
    存储回测配置表单的所有数据。
    
    Attributes:
        init_cash: 初始资金
        fees: 手续费率
        slippage: 滑点
        direction: 交易方向 (longonly, shortonly, both)
        strategy: 选择的策略名称
        strategy_params: 策略参数值字典
        param_grid: 参数网格（用于网格搜索）
    """
    init_cash: float = 100000.0
    fees: float = 0.001
    slippage: float = 0.001
    direction: str = "longonly"
    strategy: str = ""
    strategy_params: Dict[str, Any] = field(default_factory=dict)
    param_grid: Dict[str, List[Any]] = field(default_factory=dict)


@dataclass
class UIControlConfig:
    """UI 控件配置
    
    定义 Marimo UI 控件的配置信息。
    
    Attributes:
        control_type: 控件类型 (number, slider, dropdown, checkbox, text, multiselect)
        name: 控件名称
        label: 控件标签
        default: 默认值
        min_value: 最小值（数值控件）
        max_value: 最大值（数值控件）
        step: 步长（数值控件）
        options: 选项列表（下拉/多选控件）
        description: 控件描述
    """
    control_type: str
    name: str
    label: str
    default: Any
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    step: Optional[float] = None
    options: Optional[List[Any]] = None
    description: Optional[str] = None


# ============================================================================
# 参数网格生成函数
# ============================================================================

def generate_param_values(param: ParamConfig) -> List[Any]:
    """根据参数配置生成参数值列表
    
    根据参数的模式（单值/列表/范围）生成对应的值列表。
    
    Args:
        param: 参数配置
        
    Returns:
        参数值列表
        
    Raises:
        ValueError: 当参数配置无效时
    """
    if param.mode == ParamMode.SINGLE:
        # 单值模式：返回包含单个值的列表
        value = param.value if param.value is not None else param.default
        return [value]
    
    elif param.mode == ParamMode.LIST:
        # 列表模式：返回预定义的值列表
        if param.values is None or len(param.values) == 0:
            # 如果没有设置 values，使用 default
            return [param.default]
        return list(param.values)
    
    elif param.mode == ParamMode.RANGE:
        # 范围模式：根据起始值、结束值和步长生成值序列
        start = param.range_start
        end = param.range_end
        step = param.range_step
        
        # 验证范围参数
        if start is None or end is None:
            raise ValueError(
                f"参数 '{param.name}' 的范围模式需要设置 range_start 和 range_end"
            )
        
        if step is None or step <= 0:
            raise ValueError(
                f"参数 '{param.name}' 的范围模式需要设置正数 range_step"
            )
        
        if start > end:
            raise ValueError(
                f"参数 '{param.name}' 的 range_start ({start}) 不能大于 range_end ({end})"
            )
        
        # 生成值序列
        values = []
        current = start
        
        # 根据参数类型决定精度
        if param.param_type == "int":
            while current <= end:
                values.append(int(round(current)))
                current += step
        else:
            # 使用小数点精度避免浮点数误差
            decimal_places = _get_decimal_places(step)
            while current <= end + step * 0.001:  # 允许微小误差
                if current <= end:
                    values.append(round(current, decimal_places))
                current += step
        
        if not values:
            values = [start]
        
        return values
    
    else:
        raise ValueError(f"未知的参数模式: {param.mode}")


def _get_decimal_places(value: float) -> int:
    """获取浮点数的小数位数
    
    Args:
        value: 浮点数
        
    Returns:
        小数位数
    """
    str_value = str(value)
    if '.' in str_value:
        return len(str_value.split('.')[1])
    return 0


def generate_param_grid(params: List[ParamConfig]) -> Dict[str, List[Any]]:
    """生成参数网格
    
    根据参数配置列表生成参数网格字典。
    
    Args:
        params: 参数配置列表
        
    Returns:
        参数网格字典，键为参数名，值为参数值列表
    """
    grid = {}
    for param in params:
        values = generate_param_values(param)
        grid[param.name] = values
    return grid


def generate_param_combinations(param_grid: Dict[str, List[Any]]) -> List[Dict[str, Any]]:
    """生成参数组合（笛卡尔积）
    
    根据参数网格生成所有可能的参数组合。
    
    Args:
        param_grid: 参数网格字典
        
    Returns:
        参数组合列表，每个元素是一个参数字典
    """
    if not param_grid:
        return [{}]
    
    # 获取参数名和值列表
    param_names = list(param_grid.keys())
    param_values = [param_grid[name] for name in param_names]
    
    # 生成笛卡尔积
    combinations = []
    for values in product(*param_values):
        combo = dict(zip(param_names, values))
        combinations.append(combo)
    
    return combinations


# ============================================================================
# 参数组合计数函数
# ============================================================================

def count_param_combinations(param_grid: Dict[str, List[Any]]) -> int:
    """计算参数组合总数
    
    计算参数网格中所有可能组合的数量（各参数取值数量的乘积）。
    
    Args:
        param_grid: 参数网格字典
        
    Returns:
        参数组合总数
    """
    if not param_grid:
        return 1
    
    count = 1
    for values in param_grid.values():
        count *= len(values)
    
    return count


def count_param_combinations_from_configs(params: List[ParamConfig]) -> int:
    """从参数配置列表计算参数组合总数
    
    Args:
        params: 参数配置列表
        
    Returns:
        参数组合总数
    """
    grid = generate_param_grid(params)
    return count_param_combinations(grid)


def estimate_param_count(param: ParamConfig) -> int:
    """估算单个参数的取值数量
    
    Args:
        param: 参数配置
        
    Returns:
        取值数量
    """
    if param.mode == ParamMode.SINGLE:
        return 1
    elif param.mode == ParamMode.LIST:
        return len(param.values) if param.values else 1
    elif param.mode == ParamMode.RANGE:
        if param.range_start is None or param.range_end is None or param.range_step is None:
            return 1
        if param.range_step <= 0:
            return 1
        return max(1, int((param.range_end - param.range_start) / param.range_step) + 1)
    return 1



# ============================================================================
# 策略参数控件配置生成
# ============================================================================

def generate_control_config(param: ParamConfig) -> UIControlConfig:
    """根据参数配置生成 UI 控件配置
    
    根据参数类型和配置自动选择合适的 UI 控件类型。
    
    Args:
        param: 参数配置
        
    Returns:
        UI 控件配置
    """
    # 根据参数类型和配置决定控件类型
    control_type = _determine_control_type(param)
    
    return UIControlConfig(
        control_type=control_type,
        name=param.name,
        label=param.label,
        default=param.default,
        min_value=param.min_value,
        max_value=param.max_value,
        step=param.step,
        options=param.options,
        description=param.description,
    )


def _determine_control_type(param: ParamConfig) -> str:
    """确定参数对应的控件类型
    
    Args:
        param: 参数配置
        
    Returns:
        控件类型字符串
    """
    param_type = param.param_type
    
    # 布尔类型使用 checkbox
    if param_type == "bool":
        return "checkbox"
    
    # 有预定义选项的使用 dropdown
    if param.options and len(param.options) > 0:
        return "dropdown"
    
    # 字符串类型使用 text
    if param_type == "str":
        return "text"
    
    # 数值类型：有范围限制时使用 slider，否则使用 number
    if param_type in ("int", "float"):
        if param.min_value is not None and param.max_value is not None:
            # 如果范围较小，使用 slider
            range_size = param.max_value - param.min_value
            if param_type == "int" and range_size <= 100:
                return "slider"
            elif param_type == "float" and range_size <= 10:
                return "slider"
        return "number"
    
    # 默认使用 text
    return "text"


def generate_strategy_controls(strategy: StrategyConfig) -> List[UIControlConfig]:
    """根据策略配置生成所有参数的 UI 控件配置
    
    Args:
        strategy: 策略配置
        
    Returns:
        UI 控件配置列表
    """
    controls = []
    for param in strategy.params:
        control = generate_control_config(param)
        controls.append(control)
    return controls


def generate_mode_selector_config(param: ParamConfig) -> Dict[str, Any]:
    """生成参数模式选择器配置
    
    为参数生成模式选择器（单值/列表/范围）的配置。
    
    Args:
        param: 参数配置
        
    Returns:
        模式选择器配置字典
    """
    # 根据参数类型决定可用的模式
    available_modes = [ParamMode.SINGLE]
    
    if param.param_type in ("int", "float"):
        available_modes.extend([ParamMode.LIST, ParamMode.RANGE])
    elif param.param_type == "str" and param.options:
        available_modes.append(ParamMode.LIST)
    elif param.param_type == "bool":
        available_modes.append(ParamMode.LIST)
    
    return {
        "name": f"{param.name}_mode",
        "label": f"{param.label} 模式",
        "options": [mode.value for mode in available_modes],
        "default": param.mode.value,
    }


# ============================================================================
# 参数模板保存和加载
# ============================================================================

@dataclass
class ParamTemplate:
    """参数模板
    
    用于保存和加载参数配置。
    
    Attributes:
        name: 模板名称
        description: 模板描述
        strategy: 策略名称
        params: 参数配置列表（序列化格式）
        backtest_config: 回测配置
        created_at: 创建时间
        updated_at: 更新时间
    """
    name: str
    description: str = ""
    strategy: str = ""
    params: List[Dict[str, Any]] = field(default_factory=list)
    backtest_config: Dict[str, Any] = field(default_factory=dict)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


def serialize_param_config(param: ParamConfig) -> Dict[str, Any]:
    """序列化参数配置为字典
    
    Args:
        param: 参数配置
        
    Returns:
        序列化后的字典
    """
    data = {
        "name": param.name,
        "label": param.label,
        "param_type": param.param_type if isinstance(param.param_type, str) else param.param_type.value,
        "default": param.default,
        "mode": param.mode.value,
    }
    
    # 可选字段
    if param.min_value is not None:
        data["min_value"] = param.min_value
    if param.max_value is not None:
        data["max_value"] = param.max_value
    if param.step is not None:
        data["step"] = param.step
    if param.options is not None:
        data["options"] = param.options
    if param.description is not None:
        data["description"] = param.description
    if param.value is not None:
        data["value"] = param.value
    if param.values is not None:
        data["values"] = param.values
    if param.range_start is not None:
        data["range_start"] = param.range_start
    if param.range_end is not None:
        data["range_end"] = param.range_end
    if param.range_step is not None:
        data["range_step"] = param.range_step
    
    return data


def deserialize_param_config(data: Dict[str, Any]) -> ParamConfig:
    """从字典反序列化参数配置
    
    Args:
        data: 序列化的字典
        
    Returns:
        ParamConfig 实例
    """
    # 处理 mode 字段
    mode_str = data.get("mode", "single")
    mode = ParamMode(mode_str)
    
    return ParamConfig(
        name=data["name"],
        label=data["label"],
        param_type=data["param_type"],
        default=data["default"],
        mode=mode,
        min_value=data.get("min_value"),
        max_value=data.get("max_value"),
        step=data.get("step"),
        options=data.get("options"),
        description=data.get("description"),
        value=data.get("value"),
        values=data.get("values"),
        range_start=data.get("range_start"),
        range_end=data.get("range_end"),
        range_step=data.get("range_step"),
    )


def serialize_backtest_form_data(form_data: BacktestFormData) -> Dict[str, Any]:
    """序列化回测表单数据
    
    Args:
        form_data: 回测表单数据
        
    Returns:
        序列化后的字典
    """
    return asdict(form_data)


def deserialize_backtest_form_data(data: Dict[str, Any]) -> BacktestFormData:
    """从字典反序列化回测表单数据
    
    Args:
        data: 序列化的字典
        
    Returns:
        BacktestFormData 实例
    """
    return BacktestFormData(
        init_cash=data.get("init_cash", 100000.0),
        fees=data.get("fees", 0.001),
        slippage=data.get("slippage", 0.001),
        direction=data.get("direction", "longonly"),
        strategy=data.get("strategy", ""),
        strategy_params=data.get("strategy_params", {}),
        param_grid=data.get("param_grid", {}),
    )


def serialize_template(template: ParamTemplate) -> Dict[str, Any]:
    """序列化参数模板
    
    Args:
        template: 参数模板
        
    Returns:
        序列化后的字典
    """
    return asdict(template)


def deserialize_template(data: Dict[str, Any]) -> ParamTemplate:
    """从字典反序列化参数模板
    
    Args:
        data: 序列化的字典
        
    Returns:
        ParamTemplate 实例
    """
    return ParamTemplate(
        name=data.get("name", ""),
        description=data.get("description", ""),
        strategy=data.get("strategy", ""),
        params=data.get("params", []),
        backtest_config=data.get("backtest_config", {}),
        created_at=data.get("created_at"),
        updated_at=data.get("updated_at"),
    )


def save_template(
    template: ParamTemplate,
    file_path: Union[str, Path],
) -> bool:
    """保存参数模板到 JSON 文件
    
    Args:
        template: 参数模板
        file_path: 文件路径
        
    Returns:
        是否保存成功
    """
    path = Path(file_path)
    
    try:
        # 确保父目录存在
        path.parent.mkdir(parents=True, exist_ok=True)
        
        # 添加时间戳
        from datetime import datetime
        now = datetime.now().isoformat()
        if template.created_at is None:
            template.created_at = now
        template.updated_at = now
        
        # 序列化并保存
        data = serialize_template(template)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        return True
    except (OSError, IOError, TypeError) as e:
        return False


def load_template(file_path: Union[str, Path]) -> Optional[ParamTemplate]:
    """从 JSON 文件加载参数模板
    
    Args:
        file_path: 文件路径
        
    Returns:
        ParamTemplate 实例，加载失败返回 None
    """
    path = Path(file_path)
    
    if not path.exists():
        return None
    
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return deserialize_template(data)
    except (json.JSONDecodeError, OSError, IOError, KeyError, TypeError):
        return None


def save_form_data_as_template(
    form_data: BacktestFormData,
    params: List[ParamConfig],
    template_name: str,
    file_path: Union[str, Path],
    description: str = "",
) -> bool:
    """将回测表单数据保存为模板
    
    Args:
        form_data: 回测表单数据
        params: 参数配置列表
        template_name: 模板名称
        file_path: 文件路径
        description: 模板描述
        
    Returns:
        是否保存成功
    """
    template = ParamTemplate(
        name=template_name,
        description=description,
        strategy=form_data.strategy,
        params=[serialize_param_config(p) for p in params],
        backtest_config={
            "init_cash": form_data.init_cash,
            "fees": form_data.fees,
            "slippage": form_data.slippage,
            "direction": form_data.direction,
        },
    )
    return save_template(template, file_path)


def load_form_data_from_template(
    file_path: Union[str, Path],
) -> Tuple[Optional[BacktestFormData], Optional[List[ParamConfig]]]:
    """从模板加载回测表单数据
    
    Args:
        file_path: 文件路径
        
    Returns:
        (BacktestFormData, ParamConfig 列表) 元组，加载失败返回 (None, None)
    """
    template = load_template(file_path)
    if template is None:
        return None, None
    
    # 反序列化参数配置
    params = [deserialize_param_config(p) for p in template.params]
    
    # 构建表单数据
    backtest_config = template.backtest_config
    form_data = BacktestFormData(
        init_cash=backtest_config.get("init_cash", 100000.0),
        fees=backtest_config.get("fees", 0.001),
        slippage=backtest_config.get("slippage", 0.001),
        direction=backtest_config.get("direction", "longonly"),
        strategy=template.strategy,
        strategy_params={p.name: p.value for p in params},
        param_grid=generate_param_grid(params),
    )
    
    return form_data, params


# ============================================================================
# 内置策略配置
# ============================================================================

def get_builtin_strategies() -> List[StrategyConfig]:
    """获取内置策略配置列表
    
    Returns:
        内置策略配置列表
    """
    strategies = [
        # 均线交叉策略
        StrategyConfig(
            name="ma_crossover",
            label="均线交叉",
            description="当快速均线上穿慢速均线时买入，下穿时卖出",
            params=[
                ParamConfig(
                    name="fast_period",
                    label="快速均线周期",
                    param_type="int",
                    default=10,
                    min_value=2,
                    max_value=100,
                    step=1,
                    description="快速移动平均线的周期",
                ),
                ParamConfig(
                    name="slow_period",
                    label="慢速均线周期",
                    param_type="int",
                    default=30,
                    min_value=5,
                    max_value=200,
                    step=1,
                    description="慢速移动平均线的周期",
                ),
            ],
        ),
        # RSI 策略
        StrategyConfig(
            name="rsi",
            label="RSI 超买超卖",
            description="RSI 低于超卖线时买入，高于超买线时卖出",
            params=[
                ParamConfig(
                    name="period",
                    label="RSI 周期",
                    param_type="int",
                    default=14,
                    min_value=2,
                    max_value=50,
                    step=1,
                    description="RSI 计算周期",
                ),
                ParamConfig(
                    name="oversold",
                    label="超卖线",
                    param_type="float",
                    default=30.0,
                    min_value=10.0,
                    max_value=50.0,
                    step=5.0,
                    description="RSI 超卖阈值",
                ),
                ParamConfig(
                    name="overbought",
                    label="超买线",
                    param_type="float",
                    default=70.0,
                    min_value=50.0,
                    max_value=90.0,
                    step=5.0,
                    description="RSI 超买阈值",
                ),
            ],
        ),
        # 布林带策略
        StrategyConfig(
            name="bollinger",
            label="布林带突破",
            description="价格突破下轨时买入，突破上轨时卖出",
            params=[
                ParamConfig(
                    name="period",
                    label="均线周期",
                    param_type="int",
                    default=20,
                    min_value=5,
                    max_value=100,
                    step=1,
                    description="布林带中轨（移动平均线）周期",
                ),
                ParamConfig(
                    name="std_dev",
                    label="标准差倍数",
                    param_type="float",
                    default=2.0,
                    min_value=1.0,
                    max_value=4.0,
                    step=0.5,
                    description="布林带宽度（标准差倍数）",
                ),
            ],
        ),
    ]
    
    return strategies


def get_strategy_by_name(name: str) -> Optional[StrategyConfig]:
    """根据名称获取策略配置
    
    Args:
        name: 策略名称
        
    Returns:
        策略配置，未找到返回 None
    """
    strategies = get_builtin_strategies()
    for strategy in strategies:
        if strategy.name == name:
            return strategy
    return None
