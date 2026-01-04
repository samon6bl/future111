"""
Playwright MCP 测试 fixtures
"""

from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path
from typing import Generator

import pytest

from playwright_mcp.database import DatabaseManager
from playwright_mcp.models import (
    Task,
    TaskStep,
    TaskStatus,
    StepType,
    OutputConfig,
    TaskOutputType,
    Session,
    Cookie,
    Fingerprint,
)


@pytest.fixture
def temp_db_path() -> Generator[Path, None, None]:
    """创建临时数据库文件路径"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir) / "test_automation.db"


@pytest.fixture
def db_manager(temp_db_path: Path) -> Generator[DatabaseManager, None, None]:
    """创建并初始化数据库管理器"""
    manager = DatabaseManager(str(temp_db_path))
    manager.initialize()
    yield manager
    manager.close()


@pytest.fixture
def sample_task_step() -> TaskStep:
    """示例任务步骤"""
    return TaskStep(
        id=str(uuid.uuid4()),
        type=StepType.CLICK,
        name="Click login button",
        selector="#login-btn",
        nlp_description="点击登录按钮",
        timeout=30000,
        retry_count=3,
    )


@pytest.fixture
def sample_task(sample_task_step: TaskStep) -> Task:
    """示例任务"""
    return Task(
        id=str(uuid.uuid4()),
        name="Login Task",
        description="自动登录任务",
        steps=[sample_task_step],
        parameters={"username": "test_user"},
        output_config=OutputConfig(type=TaskOutputType.JSON),
        status=TaskStatus.DRAFT,
        version=1,
    )


@pytest.fixture
def sample_cookie() -> Cookie:
    """示例 Cookie"""
    return Cookie(
        name="session_id",
        value="abc123",
        domain=".example.com",
        path="/",
        expires=None,
        http_only=True,
        secure=True,
        same_site="Lax",
    )


@pytest.fixture
def sample_session(sample_cookie: Cookie) -> Session:
    """示例会话"""
    return Session(
        id=str(uuid.uuid4()),
        name="Test Session",
        cookies=[sample_cookie],
        local_storage={"key1": "value1"},
        session_storage={"key2": "value2"},
        fingerprint_id=None,
    )


@pytest.fixture
def sample_fingerprint() -> Fingerprint:
    """示例指纹"""
    return Fingerprint(
        id=str(uuid.uuid4()),
        name="Test Fingerprint",
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        screen_width=1920,
        screen_height=1080,
        color_depth=24,
        timezone="Asia/Shanghai",
        locale="zh-CN",
        webgl_vendor="Google Inc. (NVIDIA)",
        webgl_renderer="ANGLE (NVIDIA, NVIDIA GeForce GTX 1080)",
        canvas_noise=0.0001,
        audio_noise=0.0001,
        fonts=["Arial", "Times New Roman", "Courier New"],
    )
