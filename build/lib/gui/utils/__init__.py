"""
GUI Utils Module

工具函数，包括：
- config: 应用配置
- data_utils: 数据处理工具
- export_import: 数据导出导入工具
"""

from __future__ import annotations

from gui.utils.config import (
    AppConfig,
    load_config,
    save_config,
    get_config_value,
    update_config,
)

from gui.utils.data_utils import (
    # Enums
    FillMethod,
    ResampleFrequency,
    # Data classes
    ColumnMapping,
    DataStats,
    ValidationError,
    DataLoadResult,
    PreprocessResult,
    # Loading functions
    load_csv,
    load_parquet,
    load_data,
    load_and_validate,
    # Stats functions
    compute_data_stats,
    get_preview,
    # Mapping and validation
    apply_column_mapping,
    validate_price_data,
    auto_detect_mapping,
    # Preprocessing
    handle_missing_values,
    resample_data,
    # Error detection
    detect_format_errors,
    generate_error_report,
)

from gui.utils.export_import import (
    # Enums
    ExportFormat,
    ImportMode,
    # Data classes
    ExportResult,
    ImportResult,
    ExportConfig,
    # DataFrame export functions
    export_dataframe_to_csv,
    export_dataframe_to_json,
    export_dataframe_to_parquet,
    export_dataframe,
    # Dict/list export functions
    export_dict_to_json,
    export_records_to_csv,
    # Series export functions
    export_series_to_csv,
    # Backtest results export
    export_backtest_results,
    # Causal analysis export
    export_causal_results,
    export_alpha_factor,
    # DataFrame import functions
    import_dataframe_from_csv,
    import_dataframe_from_json,
    import_dataframe_from_parquet,
    import_dataframe,
    # Import mode handling
    merge_dataframes,
    import_with_mode,
    # Records import functions
    import_records_from_json,
    merge_records,
    # Convenience functions
    quick_export,
)

__all__ = [
    # Config
    "AppConfig",
    "load_config",
    "save_config",
    "get_config_value",
    "update_config",
    # Data utils - Enums
    "FillMethod",
    "ResampleFrequency",
    # Data utils - Data classes
    "ColumnMapping",
    "DataStats",
    "ValidationError",
    "DataLoadResult",
    "PreprocessResult",
    # Data utils - Loading
    "load_csv",
    "load_parquet",
    "load_data",
    "load_and_validate",
    # Data utils - Stats
    "compute_data_stats",
    "get_preview",
    # Data utils - Mapping and validation
    "apply_column_mapping",
    "validate_price_data",
    "auto_detect_mapping",
    # Data utils - Preprocessing
    "handle_missing_values",
    "resample_data",
    # Data utils - Error detection
    "detect_format_errors",
    "generate_error_report",
    # Export/Import - Enums
    "ExportFormat",
    "ImportMode",
    # Export/Import - Data classes
    "ExportResult",
    "ImportResult",
    "ExportConfig",
    # Export/Import - DataFrame export
    "export_dataframe_to_csv",
    "export_dataframe_to_json",
    "export_dataframe_to_parquet",
    "export_dataframe",
    # Export/Import - Dict/list export
    "export_dict_to_json",
    "export_records_to_csv",
    # Export/Import - Series export
    "export_series_to_csv",
    # Export/Import - Backtest results
    "export_backtest_results",
    # Export/Import - Causal analysis
    "export_causal_results",
    "export_alpha_factor",
    # Export/Import - DataFrame import
    "import_dataframe_from_csv",
    "import_dataframe_from_json",
    "import_dataframe_from_parquet",
    "import_dataframe",
    # Export/Import - Mode handling
    "merge_dataframes",
    "import_with_mode",
    # Export/Import - Records import
    "import_records_from_json",
    "merge_records",
    # Export/Import - Convenience
    "quick_export",
]
