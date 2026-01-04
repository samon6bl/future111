"""
测试配置管理扩展
"""

import pytest
from pathlib import Path
from gui.utils.config import AppConfig, load_config, save_config
from factor_management.models.extraction import OCRConfig, LLMConfig


class TestAppConfigExtension:
    """测试AppConfig扩展AI配置支持"""

    def test_appconfig_has_ocr_and_llm_config_fields(self):
        """测试AppConfig包含ocr_config和llm_config字段"""
        config = AppConfig()

        # 验证字段存在
        assert hasattr(config, 'ocr_config')
        assert hasattr(config, 'llm_config')

        # 验证默认值为None
        assert config.ocr_config is None
        assert config.llm_config is None

    def test_appconfig_can_set_ocr_config(self):
        """测试AppConfig可以设置OCR配置"""
        ocr_config = OCRConfig(
            api_key="test-api-key-12345",
            api_base="https://api.test.com/v1",
            model="test-model",
            timeout=30
        )

        config = AppConfig(ocr_config=ocr_config)

        assert config.ocr_config is not None
        assert config.ocr_config.api_key == "test-api-key-12345"
        assert config.ocr_config.api_base == "https://api.test.com/v1"
        assert config.ocr_config.model == "test-model"
        assert config.ocr_config.timeout == 30

    def test_appconfig_can_set_llm_config(self):
        """测试AppConfig可以设置LLM配置"""
        llm_config = LLMConfig(
            api_key="test-api-key-67890",
            api_base="https://api.test.com/v1",
            model="test-llm-model",
            temperature=0.7,
            max_tokens=2000
        )

        config = AppConfig(llm_config=llm_config)

        assert config.llm_config is not None
        assert config.llm_config.api_key == "test-api-key-67890"
        assert config.llm_config.api_base == "https://api.test.com/v1"
        assert config.llm_config.model == "test-llm-model"
        assert config.llm_config.temperature == 0.7
        assert config.llm_config.max_tokens == 2000

    def test_appconfig_backward_compatibility(self):
        """测试配置向后兼容性"""
        # 旧配置只包含原有字段
        old_config_dict = {
            "factor_db_path": "test.db",
            "default_init_cash": 100000.0,
            "default_fees": 0.001,
            "default_slippage": 0.001,
        }

        # 应该能正常创建AppConfig
        config = AppConfig(**old_config_dict)

        assert config.factor_db_path == "test.db"
        assert config.default_init_cash == 100000.0
        assert config.ocr_config is None  # 新字段默认为None
        assert config.llm_config is None

    def test_load_config_with_ai_settings(self, tmp_path):
        """测试加载包含AI配置的配置文件"""
        config_file = tmp_path / "test_config.json"

        # 创建包含AI配置的配置
        config = AppConfig(
            factor_db_path="test.db",
            ocr_config=OCRConfig(api_key="ocr-key-12345"),
            llm_config=LLMConfig(api_key="llm-key-67890")
        )

        # 保存配置
        save_config(config, config_file)

        # 加载配置
        loaded_config = load_config(config_file)

        assert loaded_config.ocr_config is not None
        assert loaded_config.ocr_config.api_key == "ocr-key-12345"
        assert loaded_config.llm_config is not None
        assert loaded_config.llm_config.api_key == "llm-key-67890"

    def test_save_config_with_ai_settings(self, tmp_path):
        """测试保存包含AI配置的配置文件"""
        config_file = tmp_path / "test_config.json"

        config = AppConfig(
            factor_db_path="test.db",
            ocr_config=OCRConfig(api_key="ocr-key"),
            llm_config=LLMConfig(api_key="llm-key")
        )

        # 保存配置
        result = save_config(config, config_file)

        assert result is True
        assert config_file.exists()

        # 验证文件内容
        import json
        with open(config_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        assert 'ocr_config' in data
        assert 'llm_config' in data
        assert data['ocr_config']['api_key'] == 'ocr-key'
        assert data['llm_config']['api_key'] == 'llm-key'


class TestAPIKeyValidation:
    """测试API密钥验证"""

    def test_api_key_validation_non_empty(self):
        """测试API密钥非空验证"""
        from gui.utils.config import validate_api_key

        # 有效的API密钥
        assert validate_api_key("valid-key-12345") is True

        # 无效的空密钥
        assert validate_api_key("") is False
        assert validate_api_key(None) is False

    def test_api_key_validation_min_length(self):
        """测试API密钥最小长度验证(>10字符)"""
        from gui.utils.config import validate_api_key

        # 有效的密钥长度
        assert validate_api_key("12345678901") is True  # 11字符
        assert validate_api_key("sk-" + "a" * 20) is True

        # 无效的密钥长度
        assert validate_api_key("short") is False  # 5字符
        assert validate_api_key("1234567890") is False  # 10字符(不满足>10)

    def test_api_key_format_validation(self):
        """测试API密钥格式验证"""
        from gui.utils.config import validate_api_key

        # 有效的格式
        assert validate_api_key("sk-1234567890abcdef") is True
        assert validate_api_key("test-key-with-dashes") is True

        # 无效的格式(包含特殊字符)
        assert validate_api_key("key with spaces") is False
        assert validate_api_key("key\nwith\nnewlines") is False
