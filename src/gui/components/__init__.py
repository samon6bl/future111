"""
GUI Components Module

可复用的 UI 组件，包括：
- data_loader: 数据加载组件
- parameter_form: 参数表单组件
- result_table: 结果表格组件
- charts: 图表组件
"""

from __future__ import annotations

from gui.components.data_loader import (
    # 数据类
    SampleDataConfig,
    DataLoaderState,
    DataLoaderComponents,
    ColumnMappingComponents,
    DataPreviewConfig,
    DataLoadPageComponents,
    # 示例数据
    SAMPLE_DATA_OPTIONS,
    get_sample_data_options,
    load_sample_data,
    # 文件处理
    load_from_file_content,
    # UI 组件创建
    create_file_upload_ui,
    create_path_input_ui,
    create_sample_data_dropdown,
    create_load_method_tabs,
    # 列映射 UI
    create_column_dropdown,
    create_column_mapping_form,
    get_column_mapping_from_form,
    create_column_mapping_components,
    render_column_mapping_ui,
    get_mapping_from_components,
    render_mapping_validation,
    # 数据预览和统计
    create_data_preview_table,
    create_stats_display,
    create_column_info_table,
    create_error_display,
    create_numeric_stats_table,
    create_data_quality_summary,
    create_full_data_preview,
    create_preview_config_form,
    get_preview_config_from_form,
    # 完整数据加载器
    create_data_loader_components,
    render_data_loader_ui,
    process_data_load,
    render_load_result,
    # 完整页面组件
    create_data_load_page_components,
    render_data_load_page,
)

from gui.components.result_table import (
    # 枚举类型
    SortOrder,
    FilterOperator,
    # 数据类
    ColumnFormat,
    TableConfig,
    SortConfig,
    FilterCondition,
    TableData,
    ComparisonRow,
    ComparisonTable,
    # 默认格式配置
    DEFAULT_METRIC_FORMATS,
    # 格式化函数
    format_value,
    format_number,
    format_percent,
    # 表格数据转换函数
    dataframe_to_table_data,
    table_data_to_formatted_rows,
    dataframe_to_display_df,
    records_to_dataframe,
    # 排序函数
    sort_dataframe,
    sort_by_column,
    sort_by_multiple_columns,
    # 筛选函数
    apply_filter,
    apply_filters,
    filter_by_value,
    filter_by_range,
    filter_by_keyword,
    # 排序和筛选组合
    sort_and_filter,
    # 对比表格函数
    create_comparison_table,
    comparison_table_to_dataframe,
    format_comparison_table,
    compare_backtest_records,
)

from gui.components.parameter_form import (
    # 枚举类型
    ParamMode,
    ParamType,
    # 数据类
    ParamConfig,
    StrategyConfig,
    BacktestFormData,
    UIControlConfig,
    ParamTemplate,
    # 参数网格生成函数
    generate_param_values,
    generate_param_grid,
    generate_param_combinations,
    # 参数组合计数函数
    count_param_combinations,
    count_param_combinations_from_configs,
    estimate_param_count,
    # 策略参数控件配置生成
    generate_control_config,
    generate_strategy_controls,
    generate_mode_selector_config,
    # 参数模板保存和加载
    serialize_param_config,
    deserialize_param_config,
    serialize_backtest_form_data,
    deserialize_backtest_form_data,
    serialize_template,
    deserialize_template,
    save_template,
    load_template,
    save_form_data_as_template,
    load_form_data_from_template,
    # 内置策略
    get_builtin_strategies,
    get_strategy_by_name,
)

from gui.components.charts import (
    # 配置类
    ChartConfig,
    CausalEdge,
    # 净值曲线
    create_equity_curve,
    # 热力图
    create_heatmap,
    # RankIC 图表
    create_rank_ic_chart,
    create_rank_ic_comparison_chart,
    # 分布图
    create_distribution_chart,
    # 因果网络
    create_causal_network,
    # 趋势图
    create_trend_chart,
    create_metric_trend_chart,
    # 多曲线对比
    create_multi_curve_chart,
    # 辅助函数
    create_empty_chart,
    validate_chart_data,
    # 常量
    DEFAULT_COLORS,
    DEFAULT_LAYOUT,
)

__all__ = [
    # 数据加载器
    "SampleDataConfig",
    "DataLoaderState",
    "DataLoaderComponents",
    "ColumnMappingComponents",
    "DataPreviewConfig",
    "DataLoadPageComponents",
    "SAMPLE_DATA_OPTIONS",
    "get_sample_data_options",
    "load_sample_data",
    "load_from_file_content",
    "create_file_upload_ui",
    "create_path_input_ui",
    "create_sample_data_dropdown",
    "create_load_method_tabs",
    "create_column_dropdown",
    "create_column_mapping_form",
    "get_column_mapping_from_form",
    "create_column_mapping_components",
    "render_column_mapping_ui",
    "get_mapping_from_components",
    "render_mapping_validation",
    "create_data_preview_table",
    "create_stats_display",
    "create_column_info_table",
    "create_error_display",
    "create_numeric_stats_table",
    "create_data_quality_summary",
    "create_full_data_preview",
    "create_preview_config_form",
    "get_preview_config_from_form",
    "create_data_loader_components",
    "render_data_loader_ui",
    "process_data_load",
    "render_load_result",
    "create_data_load_page_components",
    "render_data_load_page",
    # 枚举类型
    "ParamMode",
    "ParamType",
    "SortOrder",
    "FilterOperator",
    # 数据类
    "ParamConfig",
    "StrategyConfig",
    "BacktestFormData",
    "UIControlConfig",
    "ParamTemplate",
    "ColumnFormat",
    "TableConfig",
    "SortConfig",
    "FilterCondition",
    "TableData",
    "ComparisonRow",
    "ComparisonTable",
    # 参数网格生成函数
    "generate_param_values",
    "generate_param_grid",
    "generate_param_combinations",
    # 参数组合计数函数
    "count_param_combinations",
    "count_param_combinations_from_configs",
    "estimate_param_count",
    # 策略参数控件配置生成
    "generate_control_config",
    "generate_strategy_controls",
    "generate_mode_selector_config",
    # 参数模板保存和加载
    "serialize_param_config",
    "deserialize_param_config",
    "serialize_backtest_form_data",
    "deserialize_backtest_form_data",
    "serialize_template",
    "deserialize_template",
    "save_template",
    "load_template",
    "save_form_data_as_template",
    "load_form_data_from_template",
    # 内置策略
    "get_builtin_strategies",
    "get_strategy_by_name",
    # 默认格式配置
    "DEFAULT_METRIC_FORMATS",
    # 格式化函数
    "format_value",
    "format_number",
    "format_percent",
    # 表格数据转换函数
    "dataframe_to_table_data",
    "table_data_to_formatted_rows",
    "dataframe_to_display_df",
    "records_to_dataframe",
    # 排序函数
    "sort_dataframe",
    "sort_by_column",
    "sort_by_multiple_columns",
    # 筛选函数
    "apply_filter",
    "apply_filters",
    "filter_by_value",
    "filter_by_range",
    "filter_by_keyword",
    # 排序和筛选组合
    "sort_and_filter",
    # 对比表格函数
    "create_comparison_table",
    "comparison_table_to_dataframe",
    "format_comparison_table",
    "compare_backtest_records",
    # 图表配置类
    "ChartConfig",
    "CausalEdge",
    # 净值曲线
    "create_equity_curve",
    # 热力图
    "create_heatmap",
    # RankIC 图表
    "create_rank_ic_chart",
    "create_rank_ic_comparison_chart",
    # 分布图
    "create_distribution_chart",
    # 因果网络
    "create_causal_network",
    # 趋势图
    "create_trend_chart",
    "create_metric_trend_chart",
    # 多曲线对比
    "create_multi_curve_chart",
    # 辅助函数
    "create_empty_chart",
    "validate_chart_data",
    # 常量
    "DEFAULT_COLORS",
    "DEFAULT_LAYOUT",
]
