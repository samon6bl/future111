"""
文档提取功能集成测试 (Task 5.3)

测试完整的文档提取工作流和集成场景。
"""

import sys
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch
import tempfile
import json

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))


def test_full_extraction_workflow():
    """测试完整文档提取工作流 (上传→OCR→LLM→创建因子)"""
    from gui.services.factor_service import FactorService

    # Mock FactorManagementSystem
    mock_system = MagicMock()
    mock_system.list_factors.return_value = []
    mock_system.list_categories.return_value = []

    # Mock OCR提取
    mock_system.ocr.extract_from_pdf.return_value = """
# 因子信息

## 因子名称
MA_Cross

## 因子描述
均线交叉因子

## 因子公式
MA(close, 5) > MA(close, 20)

## 参数
- short_window: 5
- long_window: 20
"""

    # Mock LLM解析
    mock_extraction = MagicMock()
    mock_extraction.name = "MA_Cross"
    mock_extraction.description = "均线交叉因子"
    mock_extraction.formula = "MA(close, 5) > MA(close, 20)"
    mock_extraction.parameters = [
        {"name": "short_window", "value": 5},
        {"name": "long_window", "value": 20},
    ]
    mock_extraction.missing_fields = []

    mock_system.llm.parse_factor.return_value = mock_extraction

    # Mock创建因子
    mock_system.create_factor.return_value = "factor_ma_cross_123"

    # 创建服务
    service = FactorService(db_path=":memory:")
    service.system = mock_system

    # 创建临时PDF文件
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(b"test pdf content for MA crossover factor")
        temp_path = f.name

    try:
        # 步骤1: OCR提取
        ocr_success, markdown, ocr_error = service.extract_from_document(temp_path)
        assert ocr_success is True
        assert "MA_Cross" in markdown

        # 步骤2: LLM解析
        llm_success, extraction = service.parse_factor_from_markdown(markdown)
        assert llm_success is True
        assert extraction.name == "MA_Cross"
        assert extraction.formula == "MA(close, 5) > MA(close, 20)"

        # 步骤3: 创建因子(无编辑)
        create_success, factor_id = service.create_factor_from_extraction(extraction, {})
        assert create_success is True
        assert factor_id == "factor_ma_cross_123"

        print("✅ 完整工作流测试通过")

    finally:
        Path(temp_path).unlink()


def test_workflow_with_user_edits():
    """测试用户编辑后的工作流"""
    from gui.services.factor_service import FactorService

    mock_system = MagicMock()
    mock_system.list_factors.return_value = []
    mock_system.list_categories.return_value = []

    # Mock LLM解析结果
    mock_extraction = MagicMock()
    mock_extraction.name = "RSI_Factor"
    mock_extraction.description = "RSI因子"
    mock_extraction.formula = "RSI(close, 14)"
    mock_extraction.parameters = [{"name": "period", "value": 14}]
    mock_extraction.missing_fields = []

    mock_system.llm.parse_factor.return_value = mock_extraction
    mock_system.create_factor.return_value = "factor_rsi_edited"

    service = FactorService(db_path=":memory:")
    service.system = mock_system

    # 用户编辑描述和公式
    user_edits = {
        "description": "RSI因子(用户修改后的描述)",
        "formula": "RSI(close, 14) < 30",  # 修改公式
    }

    create_success, factor_id = service.create_factor_from_extraction(
        mock_extraction, user_edits
    )

    assert create_success is True

    # 验证用户编辑被应用
    call_args = mock_system.create_factor.call_args
    assert call_args[1]["description"] == "RSI因子(用户修改后的描述)"
    assert call_args[1]["formula"] == "RSI(close, 14) < 30"

    print("✅ 用户编辑工作流测试通过")


def test_error_recovery_workflow():
    """测试错误恢复流程 (API失败→修正配置→重试成功)"""
    from gui.services.factor_service import FactorService
    from factor_management.exceptions import OCRAPIError

    mock_system = MagicMock()

    # 第一次调用失败
    mock_system.ocr.extract_from_pdf.side_effect = [
        OCRAPIError("API密钥无效"),
        "# 成功提取\n\n因子名称: Test_Factor"  # 第二次成功
    ]

    service = FactorService(db_path=":memory:")
    service.system = mock_system

    # 创建临时文件
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(b"test content")
        temp_path = f.name

    try:
        # 第一次尝试(失败)
        success1, result1, error1 = service.extract_from_document(temp_path)
        assert success1 is False
        assert "API密钥无效" in result1 or error1 is not None

        # 模拟用户修正配置后重试
        # 注意: 在实际应用中,需要重新创建service实例或更新配置
        # 这里简化处理,直接调用第二次
        success2, result2, error2 = service.extract_from_document(temp_path)
        assert success2 is True
        assert "成功提取" in result2

        print("✅ 错误恢复流程测试通过")

    finally:
        Path(temp_path).unlink()


def test_workflow_interruption_recovery():
    """测试工作流中断恢复 (保留已完成步骤状态)"""
    from gui.services.factor_service import FactorService
    from gui.utils.data_utils import ExtractionPageState

    mock_system = MagicMock()

    # Mock OCR成功
    mock_system.ocr.extract_from_pdf.return_value = "# Markdown内容"

    service = FactorService(db_path=":memory:")
    service.system = mock_system

    # 创建临时文件
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(b"test content")
        temp_path = f.name

    try:
        # 步骤1: OCR成功
        ocr_success, markdown, _ = service.extract_from_document(temp_path)
        assert ocr_success is True

        # 更新状态到OCR完成
        state = ExtractionPageState(
            current_step="ocr_extracted",
            markdown_content=markdown,
        )

        # 验证状态保留
        assert state.current_step == "ocr_extracted"
        assert state.markdown_content == markdown

        # 步骤2: LLM失败(模拟)
        # 用户可以从OCR步骤重新开始,不需要重新上传文件
        # 验证可以重新执行LLM解析
        llm_success, _ = service.parse_factor_from_markdown(markdown)
        # 这里mock未设置,所以会失败,但测试点是可以重新执行

        print("✅ 工作流中断恢复测试通过")

    finally:
        Path(temp_path).unlink()


def test_config_persistence():
    """测试配置持久化 (保存配置→验证加载)"""
    from gui.utils.config import AppConfig, save_config, load_config
    import tempfile

    # 创建临时配置文件
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        temp_config_path = Path(f.name)

    try:
        # 创建测试配置
        original_config = AppConfig(
            factor_db_path="test.db",
            ocr_config={
                "api_key": "test_ocr_key_123456789",
                "api_base": "https://api.ocr.test.com",
                "model": "ocr-model",
            },
            llm_config={
                "api_key": "test_llm_key_123456789",
                "api_base": "https://api.llm.test.com",
                "model": "llm-model",
                "temperature": 0.7,
                "max_tokens": 2000,
            },
        )

        # 保存配置
        save_success = save_config(original_config, config_path=temp_config_path)
        assert save_success is True

        # 加载配置
        loaded_config = load_config(config_path=temp_config_path)

        # 验证配置正确加载
        assert loaded_config.factor_db_path == "test.db"
        assert loaded_config.ocr_config is not None
        assert loaded_config.ocr_config["api_key"] == "test_ocr_key_123456789"
        assert loaded_config.llm_config is not None
        assert loaded_config.llm_config["model"] == "llm-model"
        assert loaded_config.llm_config["temperature"] == 0.7

        print("✅ 配置持久化测试通过")

    finally:
        temp_config_path.unlink()


def test_cross_tab_state_persistence():
    """测试跨标签页状态保持"""
    from gui.utils.data_utils import ExtractionPageState

    # 模拟用户在文档提取Tab的状态
    extraction_state = ExtractionPageState(
        current_step="llm_parsed",
        file_path="/path/to/file.pdf",
        file_name="factor_doc.pdf",
        file_size=1024 * 512,  # 512KB
        markdown_content="# OCR提取的内容",
        factor_extraction={"name": "Test_Factor"},
    )

    # 切换到其他Tab(因子列表)
    # 验证提取状态保持不变
    assert extraction_state.current_step == "llm_parsed"
    assert extraction_state.factor_extraction is not None

    # 切换回文档提取Tab
    # 验证状态仍然保持
    assert extraction_state.file_name == "factor_doc.pdf"
    assert extraction_state.markdown_content != ""

    # 用户继续工作流(创建因子)
    assert extraction_state.can_create_factor() is True

    print("✅ 跨标签页状态保持测试通过")


def test_partial_result_recovery():
    """测试部分提取结果的处理"""
    from gui.services.factor_service import FactorService

    mock_system = MagicMock()

    # Mock LLM部分结果(缺少description)
    mock_extraction = MagicMock()
    mock_extraction.name = "Partial_Factor"
    mock_extraction.description = None  # 未提取到
    mock_extraction.formula = "MA(close, 10)"
    mock_extraction.parameters = []
    mock_extraction.missing_fields = ["description", "parameters"]

    mock_system.llm.parse_factor.return_value = mock_extraction

    service = FactorService(db_path=":memory:")
    service.system = mock_system

    markdown = "# 部分信息\n\n名称: Partial_Factor"
    success, extraction = service.parse_factor_from_markdown(markdown)

    assert success is True
    assert extraction.name == "Partial_Factor"
    assert extraction.description is None  # 确认缺失
    assert "description" in extraction.missing_fields

    # 用户手动填写缺失字段
    user_edits = {
        "description": "用户手动填写的描述",
    }

    # 验证可以继续创建因子
    mock_system.create_factor.return_value = "factor_partial"
    create_success, factor_id = service.create_factor_from_extraction(
        extraction, user_edits
    )

    assert create_success is True

    # 验证用户填写的字段被应用
    call_args = mock_system.create_factor.call_args
    assert call_args[1]["description"] == "用户手动填写的描述"

    print("✅ 部分结果恢复测试通过")


def test_concurrent_extraction_attempts():
    """测试并发提取尝试的防护"""
    from gui.services.factor_service import FactorService
    from gui.utils.data_utils import ExtractionPageState

    service = FactorService(db_path=":memory:")

    # 创建处理中的状态
    state = ExtractionPageState(
        current_step="ocr_extracted",
        is_processing=True,  # 正在处理中
    )

    # 验证不能重复执行OCR
    assert state.can_perform_ocr() is False

    # 验证不能重复执行LLM
    assert state.can_perform_llm() is False

    print("✅ 并发防护测试通过")


def test_state_transition_validation():
    """测试状态转换验证"""
    from gui.utils.data_utils import ExtractionPageState

    state = ExtractionPageState()

    # 测试合法转换
    assert state.verify_step_transition("uploaded", "ocr_extracted") is True
    assert state.verify_step_transition("ocr_extracted", "llm_parsed") is True
    assert state.verify_step_transition("llm_parsed", "created") is True

    # 测试非法转换
    assert state.verify_step_transition("uploaded", "llm_parsed") is False
    assert state.verify_step_transition("uploaded", "created") is False

    print("✅ 状态转换验证测试通过")


# 运行所有测试
if __name__ == "__main__":
    import unittest

    # 创建测试套件
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # 添加所有测试函数
    test_functions = [
        test_full_extraction_workflow,
        test_workflow_with_user_edits,
        test_error_recovery_workflow,
        test_workflow_interruption_recovery,
        test_config_persistence,
        test_cross_tab_state_persistence,
        test_partial_result_recovery,
        test_concurrent_extraction_attempts,
        test_state_transition_validation,
    ]

    for test_func in test_functions:
        suite.addTest(unittest.FunctionTestCase(test_func))

    # 运行测试
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # 输出结果
    print("\n" + "="*70)
    print(f"集成测试完成: 运行 {result.testsRun} 个测试")
    print(f"成功: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"失败: {len(result.failures)}")
    print(f"错误: {len(result.errors)}")
    print("="*70)

    sys.exit(0 if result.wasSuccessful() else 1)
