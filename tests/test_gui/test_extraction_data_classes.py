"""
测试文档提取数据类

测试 ExtractionPageState 和 ExtractionComponents 数据类的功能。
"""

import sys
from pathlib import Path

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from dataclasses import asdict
from gui.utils.data_utils import ExtractionPageState, ExtractionComponents


def test_extraction_page_state_initialization():
    """测试 ExtractionPageState 初始化"""
    state = ExtractionPageState()

    assert state.current_step == "uploaded"
    assert state.file_path is None
    assert state.file_name is None
    assert state.file_size == 0
    assert state.markdown_content == ""
    assert state.factor_extraction is None
    assert state.error_message == ""
    assert state.is_processing is False

    print("✅ ExtractionPageState 初始化测试通过")


def test_extraction_page_state_with_values():
    """测试 ExtractionPageState 带值初始化"""
    state = ExtractionPageState(
        current_step="ocr_extracted",
        file_path="/test/file.pdf",
        file_name="file.pdf",
        file_size=1024,
        markdown_content="# Test Markdown",
        error_message="Test error",
        is_processing=True,
    )

    assert state.current_step == "ocr_extracted"
    assert state.file_path == "/test/file.pdf"
    assert state.file_name == "file.pdf"
    assert state.file_size == 1024
    assert state.markdown_content == "# Test Markdown"
    assert state.error_message == "Test error"
    assert state.is_processing is True

    print("✅ ExtractionPageState 带值初始化测试通过")


def test_verify_step_transition():
    """测试步骤转换验证"""
    state = ExtractionPageState()

    # 合法转换
    assert state.verify_step_transition("uploaded", "uploaded") is True
    assert state.verify_step_transition("uploaded", "ocr_extracted") is True
    assert state.verify_step_transition("ocr_extracted", "llm_parsed") is True
    assert state.verify_step_transition("llm_parsed", "created") is True

    # 非法转换
    assert state.verify_step_transition("uploaded", "llm_parsed") is False
    assert state.verify_step_transition("uploaded", "created") is False
    assert state.verify_step_transition("ocr_extracted", "created") is False

    print("✅ 步骤转换验证测试通过")


def test_can_perform_ocr():
    """测试 OCR 前置条件检查"""
    # 初始状态不能执行OCR(没有文件路径)
    state1 = ExtractionPageState()
    assert state1.can_perform_ocr() is False

    # 有文件路径时可以执行OCR
    state2 = ExtractionPageState(file_path="/test/file.pdf")
    assert state2.can_perform_ocr() is True

    # 处理中不能执行OCR
    state3 = ExtractionPageState(file_path="/test/file.pdf", is_processing=True)
    assert state3.can_perform_ocr() is False

    print("✅ OCR 前置条件检查测试通过")


def test_can_perform_llm():
    """测试 LLM 前置条件检查"""
    # 初始状态不能执行LLM
    state1 = ExtractionPageState()
    assert state1.can_perform_llm() is False

    # OCR完成且有内容时可以执行LLM
    state2 = ExtractionPageState(
        current_step="ocr_extracted",
        markdown_content="# Test Markdown"
    )
    assert state2.can_perform_llm() is True

    # 没有Markdown内容时不能执行LLM
    state3 = ExtractionPageState(current_step="ocr_extracted")
    assert state3.can_perform_llm() is False

    # 处理中不能执行LLM
    state4 = ExtractionPageState(
        current_step="ocr_extracted",
        markdown_content="# Test",
        is_processing=True
    )
    assert state4.can_perform_llm() is False

    print("✅ LLM 前置条件检查测试通过")


def test_can_create_factor():
    """测试创建因子前置条件检查"""
    # 初始状态不能创建因子
    state1 = ExtractionPageState()
    assert state1.can_create_factor() is False

    # LLM解析完成且有提取结果时可以创建因子
    state2 = ExtractionPageState(
        current_step="llm_parsed",
        factor_extraction={"name": "test_factor"}
    )
    assert state2.can_create_factor() is True

    # 没有提取结果时不能创建因子
    state3 = ExtractionPageState(current_step="llm_parsed")
    assert state3.can_create_factor() is False

    # 处理中不能创建因子
    state4 = ExtractionPageState(
        current_step="llm_parsed",
        factor_extraction={"name": "test"},
        is_processing=True
    )
    assert state4.can_create_factor() is False

    print("✅ 创建因子前置条件检查测试通过")


def test_reset():
    """测试状态重置"""
    state = ExtractionPageState(
        current_step="created",
        file_path="/test/file.pdf",
        file_name="file.pdf",
        file_size=1024,
        markdown_content="# Test",
        factor_extraction={"name": "test"},
        error_message="error",
        is_processing=True,
    )

    reset_state = state.reset()

    assert reset_state.current_step == "uploaded"
    assert reset_state.file_path is None
    assert reset_state.file_name is None
    assert reset_state.file_size == 0
    assert reset_state.markdown_content == ""
    assert reset_state.factor_extraction is None
    assert reset_state.error_message == ""
    assert reset_state.is_processing is False

    # 确保原状态未被修改
    assert state.current_step == "created"
    assert state.file_path == "/test/file.pdf"

    print("✅ 状态重置测试通过")


def test_extraction_components_initialization():
    """测试 ExtractionComponents 初始化"""
    components = ExtractionComponents()

    assert components.file_upload is None
    assert components.ocr_button is None
    assert components.llm_button is None
    assert components.save_button is None
    assert components.reset_button is None
    assert components.markdown_preview is None
    assert components.json_preview is None
    assert components.factor_form == {}

    print("✅ ExtractionComponents 初始化测试通过")


def test_extraction_components_with_ui_elements():
    """测试 ExtractionComponents 带 UI 元素"""
    # 模拟 Marimo UI 组件(使用字典代替实际组件对象)
    mock_file_upload = {"type": "file_upload", "value": None}
    mock_button = {"type": "button", "label": "Click"}
    mock_text = {"type": "text", "value": ""}

    components = ExtractionComponents(
        file_upload=mock_file_upload,
        ocr_button=mock_button,
        llm_button=mock_button,
        save_button=mock_button,
        reset_button=mock_button,
        markdown_preview=mock_text,
        json_preview=mock_text,
        factor_form={"name": mock_text, "description": mock_text},
    )

    assert components.file_upload == mock_file_upload
    assert components.ocr_button == mock_button
    assert components.factor_form == {"name": mock_text, "description": mock_text}

    print("✅ ExtractionComponents 带 UI 元素测试通过")


def test_dataclass_serialization():
    """测试 dataclass 序列化"""
    state = ExtractionPageState(
        current_step="ocr_extracted",
        file_path="/test/file.pdf",
        file_size=1024,
    )

    # 转换为字典
    state_dict = asdict(state)

    assert state_dict["current_step"] == "ocr_extracted"
    assert state_dict["file_path"] == "/test/file.pdf"
    assert state_dict["file_size"] == 1024

    print("✅ dataclass 序列化测试通过")


if __name__ == "__main__":
    print("开始测试文档提取数据类...\n")

    test_extraction_page_state_initialization()
    test_extraction_page_state_with_values()
    test_verify_step_transition()
    test_can_perform_ocr()
    test_can_perform_llm()
    test_can_create_factor()
    test_reset()
    test_extraction_components_initialization()
    test_extraction_components_with_ui_elements()
    test_dataclass_serialization()

    print("\n" + "="*50)
    print("🎉 所有测试通过!")
    print("="*50)
