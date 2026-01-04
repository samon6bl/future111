"""
独立验证脚本 - 验证文档提取数据类的定义

此脚本直接从文件中验证数据类定义,避免导入整个 gui 包。
"""

import ast
import sys
from pathlib import Path


def verify_dataclass_syntax(file_path: Path) -> dict:
    """验证 Python 文件中的 dataclass 定义

    Args:
        file_path: Python 文件路径

    Returns:
        验证结果字典
    """
    with open(file_path, "r", encoding="utf-8") as f:
        source = f.read()

    # 解析 AST
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return {
            "success": False,
            "error": f"语法错误: {e}",
            "dataclasses": [],
        }

    # 查找 dataclass 定义
    dataclasses = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            # 检查是否有 @dataclass 装饰器
            is_dataclass = any(
                isinstance(dec, ast.Name) and dec.id == "dataclass"
                or isinstance(dec, ast.Call) and isinstance(dec.func, ast.Name) and dec.func.id == "dataclass"
                for dec in node.decorator_list
            )

            if is_dataclass:
                # 提取类信息
                class_info = {
                    "name": node.name,
                    "bases": [base.id if isinstance(base, ast.Name) else str(base) for base in node.bases],
                    "methods": [],
                    "attributes": [],
                }

                # 提取方法和属性
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        class_info["methods"].append(item.name)
                    elif isinstance(item, ast.AnnAssign):
                        # 有类型注解的赋值(属性)
                        attr_name = item.target.id if isinstance(item.target, ast.Name) else str(item.target)
                        class_info["attributes"].append(attr_name)

                dataclasses.append(class_info)

    return {
        "success": True,
        "dataclasses": dataclasses,
    }


def verify_extraction_page_state(dataclasses: list) -> bool:
    """验证 ExtractionPageState 数据类

    Args:
        dataclasses: dataclass 信息列表

    Returns:
        是否符合要求
    """
    # 查找 ExtractionPageState
    state_class = next((dc for dc in dataclasses if dc["name"] == "ExtractionPageState"), None)

    if not state_class:
        print("[FAIL] ExtractionPageState dataclass not found")
        return False

    print(f"[OK] Found ExtractionPageState dataclass")

    # 验证必需的属性
    required_attrs = [
        "current_step",
        "file_path",
        "file_name",
        "file_size",
        "markdown_content",
        "factor_extraction",
        "error_message",
        "is_processing",
    ]

    missing_attrs = [attr for attr in required_attrs if attr not in state_class["attributes"]]
    if missing_attrs:
        print(f"[FAIL] Missing required attributes: {', '.join(missing_attrs)}")
        return False

    print(f"[OK] All required attributes exist: {', '.join(required_attrs)}")

    # 验证必需的方法
    required_methods = [
        "verify_step_transition",
        "can_perform_ocr",
        "can_perform_llm",
        "can_create_factor",
        "reset",
    ]

    missing_methods = [method for method in required_methods if method not in state_class["methods"]]
    if missing_methods:
        print(f"[FAIL] Missing required methods: {', '.join(missing_methods)}")
        return False

    print(f"[OK] All required methods exist: {', '.join(required_methods)}")

    return True


def verify_extraction_components(dataclasses: list) -> bool:
    """验证 ExtractionComponents 数据类

    Args:
        dataclasses: dataclass 信息列表

    Returns:
        是否符合要求
    """
    # 查找 ExtractionComponents
    components_class = next((dc for dc in dataclasses if dc["name"] == "ExtractionComponents"), None)

    if not components_class:
        print("[FAIL] ExtractionComponents dataclass not found")
        return False

    print(f"[OK] Found ExtractionComponents dataclass")

    # 验证必需的属性
    required_attrs = [
        "file_upload",
        "ocr_button",
        "llm_button",
        "save_button",
        "reset_button",
        "markdown_preview",
        "json_preview",
        "factor_form",
    ]

    missing_attrs = [attr for attr in required_attrs if attr not in components_class["attributes"]]
    if missing_attrs:
        print(f"[FAIL] Missing required attributes: {', '.join(missing_attrs)}")
        return False

    print(f"[OK] All required attributes exist: {', '.join(required_attrs)}")

    return True


def main():
    """主验证流程"""
    print("="*60)
    print("Verifying Extraction Data Classes")
    print("="*60)

    # 文件路径
    data_utils_file = Path(__file__).parent.parent.parent / "src" / "gui" / "utils" / "data_utils.py"

    print(f"\nChecking file: {data_utils_file}")
    if not data_utils_file.exists():
        print(f"[FAIL] File does not exist")
        return 1

    # 验证语法和提取 dataclass
    print(f"\nParsing file syntax and dataclass definitions...")
    result = verify_dataclass_syntax(data_utils_file)

    if not result["success"]:
        print(f"[FAIL] {result['error']}")
        return 1

    print(f"[OK] File syntax is correct, found {len(result['dataclasses'])} dataclasses")

    # 验证 ExtractionPageState
    print(f"\n{'='*60}")
    print("Verifying ExtractionPageState")
    print("="*60)
    state_valid = verify_extraction_page_state(result["dataclasses"])

    # 验证 ExtractionComponents
    print(f"\n{'='*60}")
    print("Verifying ExtractionComponents")
    print("="*60)
    components_valid = verify_extraction_components(result["dataclasses"])

    # 总结
    print(f"\n{'='*60}")
    if state_valid and components_valid:
        print("[SUCCESS] All verifications passed!")
        print("="*60)
        return 0
    else:
        print("[FAIL] Verification failed")
        print("="*60)
        return 1


if __name__ == "__main__":
    sys.exit(main())
