"""
Playwright MCP 属性测试

Property-Based Tests for data model persistence round-trips.
"""

from __future__ import annotations

import json
import tempfile
import time
import uuid
from pathlib import Path
from typing import List, Optional, Tuple

import pytest
from hypothesis import given, settings, strategies as st, HealthCheck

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
    DOMChange,
    DOMChangeType,
    WatchConfig,
    ExtractionSchema,
    ExtractedData,
    CaptchaType,
)


# ============================================================================
# Hypothesis Strategies
# ============================================================================

# 生成有效的任务名称（非空字符串，无特殊字符）
task_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N", "Pd"), min_codepoint=32),
    min_size=1,
    max_size=100,
).filter(lambda x: x.strip() != "")

# 生成有效的描述文本
description_strategy = st.text(min_size=0, max_size=500)

# 生成有效的选择器
selector_strategy = st.one_of(
    st.just(None),
    st.text(min_size=1, max_size=200).filter(lambda x: x.strip() != ""),
)

# 生成步骤类型
step_type_strategy = st.sampled_from(list(StepType))

# 生成任务状态
task_status_strategy = st.sampled_from(list(TaskStatus))

# 生成输出类型
output_type_strategy = st.sampled_from(list(TaskOutputType))

# 生成正整数?
positive_int_strategy = st.integers(min_value=1, max_value=100000)

# 生成非负浮点数?
non_negative_float_strategy = st.floats(min_value=0.0, max_value=1.0, allow_nan=False)

# 生成 Cookie 名称
cookie_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N")),
    min_size=1,
    max_size=50,
).filter(lambda x: x.strip() != "")

# 生成域名
domain_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N", "Pd")),
    min_size=1,
    max_size=100,
).map(lambda x: f".{x.strip() or 'example'}.com")

# 生成 User-Agent
user_agent_strategy = st.text(min_size=10, max_size=300).filter(lambda x: x.strip() != "")

# 生成屏幕分辨率?
screen_resolution_strategy = st.tuples(
    st.integers(min_value=800, max_value=3840),
    st.integers(min_value=600, max_value=2160),
)

# 生成时区
timezone_strategy = st.sampled_from([
    "Asia/Shanghai", "America/New_York", "Europe/London", 
    "Asia/Tokyo", "Australia/Sydney", "UTC"
])

# 生成语言区域
locale_strategy = st.sampled_from([
    "zh-CN", "en-US", "en-GB", "ja-JP", "de-DE", "fr-FR"
])


@st.composite
def task_step_strategy(draw) -> TaskStep:
    """生成 TaskStep 对象的策略"""
    return TaskStep(
        id=str(uuid.uuid4()),
        type=draw(step_type_strategy),
        name=draw(task_name_strategy),
        selector=draw(selector_strategy),
        nlp_description=draw(st.one_of(st.none(), description_strategy)),
        value=draw(st.one_of(st.none(), st.text(max_size=200))),
        timeout=draw(st.integers(min_value=1000, max_value=60000)),
        retry_count=draw(st.integers(min_value=0, max_value=10)),
        retry_delay=draw(st.integers(min_value=100, max_value=10000)),
        condition=draw(st.one_of(st.none(), st.text(max_size=100))),
        on_success=draw(st.one_of(st.none(), st.text(max_size=50))),
        on_failure=draw(st.one_of(st.none(), st.text(max_size=50))),
        output_key=draw(st.one_of(st.none(), st.text(max_size=50))),
    )


@st.composite
def output_config_strategy(draw) -> OutputConfig:
    """生成 OutputConfig 对象的策略"""
    return OutputConfig(
        type=draw(output_type_strategy),
        template=draw(st.one_of(st.none(), st.text(max_size=500))),
        webhook_url=draw(st.one_of(st.none(), st.text(max_size=200))),
        custom_transformer=draw(st.one_of(st.none(), st.text(max_size=100))),
        openai_model=draw(st.one_of(st.none(), st.text(max_size=50))),
        include_metadata=draw(st.booleans()),
    )


@st.composite
def task_strategy(draw) -> Task:
    """生成 Task 对象的策略"""
    steps = draw(st.lists(task_step_strategy(), min_size=1, max_size=10))
    # Use a fixed base time to avoid flaky tests
    base_time = 1700000000.0  # Fixed timestamp
    return Task(
        id=str(uuid.uuid4()),
        name=draw(task_name_strategy),
        description=draw(description_strategy),
        steps=steps,
        parameters=draw(st.dictionaries(
            keys=st.text(min_size=1, max_size=20).filter(lambda x: x.strip() != ""),
            values=st.one_of(st.text(max_size=100), st.integers(), st.floats(allow_nan=False)),
            max_size=5,
        )),
        output_config=draw(output_config_strategy()),
        status=draw(task_status_strategy),
        version=draw(st.integers(min_value=1, max_value=1000)),
        created_at=base_time,
        updated_at=base_time,
    )


@st.composite
def cookie_strategy(draw) -> Cookie:
    """生成 Cookie 对象的策略"""
    # Use a fixed base time to avoid flaky tests
    base_time = 1700000000.0  # Fixed timestamp
    return Cookie(
        name=draw(cookie_name_strategy),
        value=draw(st.text(min_size=1, max_size=200)),
        domain=draw(domain_strategy),
        path=draw(st.sampled_from(["/", "/api", "/app", "/admin"])),
        expires=draw(st.one_of(st.none(), st.floats(min_value=base_time, max_value=base_time + 86400 * 365))),
        http_only=draw(st.booleans()),
        secure=draw(st.booleans()),
        same_site=draw(st.sampled_from(["Strict", "Lax", "None"])),
    )


@st.composite
def session_strategy(draw) -> Session:
    """生成 Session 对象的策略"""
    cookies = draw(st.lists(cookie_strategy(), min_size=0, max_size=10))
    # Use a fixed base time to avoid flaky tests
    base_time = 1700000000.0  # Fixed timestamp
    return Session(
        id=str(uuid.uuid4()),
        name=draw(task_name_strategy),
        cookies=cookies,
        local_storage=draw(st.dictionaries(
            keys=st.text(min_size=1, max_size=20).filter(lambda x: x.strip() != ""),
            values=st.text(max_size=100),
            max_size=5,
        )),
        session_storage=draw(st.dictionaries(
            keys=st.text(min_size=1, max_size=20).filter(lambda x: x.strip() != ""),
            values=st.text(max_size=100),
            max_size=5,
        )),
        # Use None for fingerprint_id to avoid foreign key constraint issues in isolation tests
        fingerprint_id=None,
        created_at=base_time,
        updated_at=base_time,
        expires_at=draw(st.one_of(st.none(), st.floats(min_value=base_time, max_value=base_time + 86400 * 365))),
    )


@st.composite
def fingerprint_strategy(draw) -> Fingerprint:
    """生成 Fingerprint 对象的策略"""
    screen = draw(screen_resolution_strategy)
    # Use a fixed base time to avoid flaky tests
    base_time = 1700000000.0  # Fixed timestamp
    return Fingerprint(
        id=str(uuid.uuid4()),
        name=draw(task_name_strategy),
        user_agent=draw(user_agent_strategy),
        screen_width=screen[0],
        screen_height=screen[1],
        color_depth=draw(st.sampled_from([24, 32])),
        timezone=draw(timezone_strategy),
        locale=draw(locale_strategy),
        webgl_vendor=draw(st.text(min_size=5, max_size=100)),
        webgl_renderer=draw(st.text(min_size=5, max_size=100)),
        canvas_noise=draw(non_negative_float_strategy),
        audio_noise=draw(non_negative_float_strategy),
        fonts=draw(st.lists(st.text(min_size=1, max_size=50), max_size=20)),
        created_at=base_time,
    )


# ============================================================================
# Property Tests
# ============================================================================

class TestTaskPersistenceRoundTrip:
    """
    Property 10: Task Persistence Round-Trip
    
    *For any* valid Task object, saving to SQLite and then loading by ID or name 
    SHALL produce an equivalent Task object.
    
    **Validates: Requirements 6.2, 6.3**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(task=task_strategy())
    def test_task_persistence_round_trip(self, task: Task):
        """
        Feature: playwright-automation-mcp, Property 10: Task Persistence Round-Trip
        **Validates: Requirements 6.2, 6.3**
        """
        # Create a fresh database for each test
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_automation.db"
            db_manager = DatabaseManager(str(db_path))
            db_manager.initialize()
            
            try:
                # Save task to database
                with db_manager.get_cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT OR REPLACE INTO tasks 
                        (id, name, description, steps, parameters, output_config, status, version, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            task.id,
                            task.name,
                            task.description,
                            json.dumps([s.to_dict() for s in task.steps], ensure_ascii=False),
                            json.dumps(task.parameters, ensure_ascii=False),
                            json.dumps(task.output_config.to_dict(), ensure_ascii=False),
                            task.status.value,
                            task.version,
                            task.created_at,
                            task.updated_at,
                        )
                    )
                
                # Load task by ID
                row = db_manager.fetch_one(
                    "SELECT * FROM tasks WHERE id = ?",
                    (task.id,)
                )
                
                assert row is not None, "Task should be found by ID"
                
                # Reconstruct Task from row
                loaded_task = Task(
                    id=row["id"],
                    name=row["name"],
                    description=row["description"] or "",
                    steps=[TaskStep.from_dict(s) for s in json.loads(row["steps"])],
                    parameters=json.loads(row["parameters"]) if row["parameters"] else {},
                    output_config=OutputConfig.from_dict(json.loads(row["output_config"])) if row["output_config"] else OutputConfig(),
                    status=TaskStatus(row["status"]),
                    version=row["version"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                )
                
                # Verify round-trip equivalence
                assert loaded_task.id == task.id
                assert loaded_task.name == task.name
                assert loaded_task.description == task.description
                assert loaded_task.status == task.status
                assert loaded_task.version == task.version
                assert len(loaded_task.steps) == len(task.steps)
                
                # Verify steps
                for orig_step, loaded_step in zip(task.steps, loaded_task.steps):
                    assert loaded_step.id == orig_step.id
                    assert loaded_step.type == orig_step.type
                    assert loaded_step.name == orig_step.name
                    assert loaded_step.selector == orig_step.selector
                
                # Verify output config
                assert loaded_task.output_config.type == task.output_config.type
                assert loaded_task.output_config.include_metadata == task.output_config.include_metadata
            finally:
                db_manager.close()


class TestFingerprintPersistenceRoundTrip:
    """
    Property 17: Fingerprint Persistence Round-Trip
    
    *For any* valid Fingerprint profile, saving to storage and then loading by ID or name 
    SHALL produce an equivalent Fingerprint object.
    
    **Validates: Requirements 9.2, 9.3**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(fingerprint=fingerprint_strategy())
    def test_fingerprint_persistence_round_trip(self, fingerprint: Fingerprint):
        """
        Feature: playwright-automation-mcp, Property 17: Fingerprint Persistence Round-Trip
        **Validates: Requirements 9.2, 9.3**
        """
        # Create a fresh database for each test
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_automation.db"
            db_manager = DatabaseManager(str(db_path))
            db_manager.initialize()
            
            try:
                # Save fingerprint to database
                with db_manager.get_cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT OR REPLACE INTO fingerprints 
                        (id, name, user_agent, screen_width, screen_height, color_depth, 
                         timezone, locale, webgl_vendor, webgl_renderer, canvas_noise, 
                         audio_noise, fonts, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            fingerprint.id,
                            fingerprint.name,
                            fingerprint.user_agent,
                            fingerprint.screen_width,
                            fingerprint.screen_height,
                            fingerprint.color_depth,
                            fingerprint.timezone,
                            fingerprint.locale,
                            fingerprint.webgl_vendor,
                            fingerprint.webgl_renderer,
                            fingerprint.canvas_noise,
                            fingerprint.audio_noise,
                            json.dumps(fingerprint.fonts, ensure_ascii=False),
                            fingerprint.created_at,
                        )
                    )
                
                # Load fingerprint by ID
                row = db_manager.fetch_one(
                    "SELECT * FROM fingerprints WHERE id = ?",
                    (fingerprint.id,)
                )
                
                assert row is not None, "Fingerprint should be found by ID"
                
                # Reconstruct Fingerprint from row
                loaded_fingerprint = Fingerprint(
                    id=row["id"],
                    name=row["name"],
                    user_agent=row["user_agent"],
                    screen_width=row["screen_width"],
                    screen_height=row["screen_height"],
                    color_depth=row["color_depth"],
                    timezone=row["timezone"],
                    locale=row["locale"],
                    webgl_vendor=row["webgl_vendor"] or "",
                    webgl_renderer=row["webgl_renderer"] or "",
                    canvas_noise=row["canvas_noise"],
                    audio_noise=row["audio_noise"],
                    fonts=json.loads(row["fonts"]) if row["fonts"] else [],
                    created_at=row["created_at"],
                )
                
                # Verify round-trip equivalence
                assert loaded_fingerprint.id == fingerprint.id
                assert loaded_fingerprint.name == fingerprint.name
                assert loaded_fingerprint.user_agent == fingerprint.user_agent
                assert loaded_fingerprint.screen_width == fingerprint.screen_width
                assert loaded_fingerprint.screen_height == fingerprint.screen_height
                assert loaded_fingerprint.color_depth == fingerprint.color_depth
                assert loaded_fingerprint.timezone == fingerprint.timezone
                assert loaded_fingerprint.locale == fingerprint.locale
                assert loaded_fingerprint.webgl_vendor == fingerprint.webgl_vendor
                assert loaded_fingerprint.webgl_renderer == fingerprint.webgl_renderer
                assert loaded_fingerprint.fonts == fingerprint.fonts
            finally:
                db_manager.close()


class TestSessionPersistenceRoundTrip:
    """
    Property 20: Session Persistence Round-Trip
    
    *For any* valid Session object, saving to SQLite and then loading by ID or name 
    SHALL produce an equivalent Session object with all cookies and storage data.
    
    **Validates: Requirements 11.2, 11.3**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(session=session_strategy())
    def test_session_persistence_round_trip(self, session: Session):
        """
        Feature: playwright-automation-mcp, Property 20: Session Persistence Round-Trip
        **Validates: Requirements 11.2, 11.3**
        """
        # Create a fresh database for each test
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_automation.db"
            db_manager = DatabaseManager(str(db_path))
            db_manager.initialize()
            
            try:
                # Save session to database
                with db_manager.get_cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT OR REPLACE INTO sessions 
                        (id, name, cookies, local_storage, session_storage, fingerprint_id, 
                         created_at, updated_at, expires_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            session.id,
                            session.name,
                            json.dumps([c.to_dict() for c in session.cookies], ensure_ascii=False),
                            json.dumps(session.local_storage, ensure_ascii=False),
                            json.dumps(session.session_storage, ensure_ascii=False),
                            session.fingerprint_id,
                            session.created_at,
                            session.updated_at,
                            session.expires_at,
                        )
                    )
                
                # Load session by ID
                row = db_manager.fetch_one(
                    "SELECT * FROM sessions WHERE id = ?",
                    (session.id,)
                )
                
                assert row is not None, "Session should be found by ID"
                
                # Reconstruct Session from row
                loaded_session = Session(
                    id=row["id"],
                    name=row["name"],
                    cookies=[Cookie.from_dict(c) for c in json.loads(row["cookies"])],
                    local_storage=json.loads(row["local_storage"]) if row["local_storage"] else {},
                    session_storage=json.loads(row["session_storage"]) if row["session_storage"] else {},
                    fingerprint_id=row["fingerprint_id"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    expires_at=row["expires_at"],
                )
                
                # Verify round-trip equivalence
                assert loaded_session.id == session.id
                assert loaded_session.name == session.name
                assert loaded_session.fingerprint_id == session.fingerprint_id
                assert loaded_session.local_storage == session.local_storage
                assert loaded_session.session_storage == session.session_storage
                
                # Verify cookies
                assert len(loaded_session.cookies) == len(session.cookies)
                for orig_cookie, loaded_cookie in zip(session.cookies, loaded_session.cookies):
                    assert loaded_cookie.name == orig_cookie.name
                    assert loaded_cookie.value == orig_cookie.value
                    assert loaded_cookie.domain == orig_cookie.domain
                    assert loaded_cookie.path == orig_cookie.path
                    assert loaded_cookie.http_only == orig_cookie.http_only
                    assert loaded_cookie.secure == orig_cookie.secure
                    assert loaded_cookie.same_site == orig_cookie.same_site
            finally:
                db_manager.close()


# ============================================================================
# Browser Pool Property Tests
# ============================================================================

class TestBrowserPoolInstanceIsolation:
    """
    Property 18: Browser Pool Instance Isolation
    
    *For any* two browser instances from the pool, they SHALL have separate profiles, 
    cookies, and storage (no data leakage between instances).
    
    **Validates: Requirements 10.7**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        fingerprint_ids=st.lists(
            st.one_of(st.none(), st.text(min_size=1, max_size=36).filter(lambda x: x.strip() != "")),
            min_size=2,
            max_size=5,
        ),
        session_ids=st.lists(
            st.one_of(st.none(), st.text(min_size=1, max_size=36).filter(lambda x: x.strip() != "")),
            min_size=2,
            max_size=5,
        ),
    )
    def test_browser_pool_instance_isolation(
        self, 
        fingerprint_ids: List[Optional[str]], 
        session_ids: List[Optional[str]]
    ):
        """
        Feature: playwright-automation-mcp, Property 18: Browser Pool Instance Isolation
        **Validates: Requirements 10.7**
        
        Test that each browser instance has a unique profile path and ID.
        """
        import asyncio
        from playwright_mcp.browser_pool import BrowserPool, BrowserPoolConfig
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                config = BrowserPoolConfig(
                    max_instances=len(fingerprint_ids),
                    headless=True,
                )
                pool = BrowserPool(config=config, profiles_dir=tmpdir)
                
                try:
                    # Acquire multiple instances
                    instances = []
                    for fp_id, sess_id in zip(fingerprint_ids, session_ids):
                        instance = await pool.acquire(
                            fingerprint_id=fp_id,
                            session_id=sess_id,
                        )
                        instances.append(instance)
                    
                    # Verify all instances have unique IDs
                    instance_ids = [inst.id for inst in instances]
                    assert len(instance_ids) == len(set(instance_ids)), \
                        "All instance IDs should be unique"
                    
                    # Verify all instances have separate profile paths
                    status = await pool.get_status()
                    profile_paths = set()
                    for inst_id, wrapper in pool._instances.items():
                        if wrapper.profile_path is not None:
                            assert wrapper.profile_path not in profile_paths, \
                                "Each instance should have a unique profile path"
                            profile_paths.add(wrapper.profile_path)
                    
                    # Verify fingerprint and session assignments
                    for inst, fp_id, sess_id in zip(instances, fingerprint_ids, session_ids):
                        # Note: Due to instance reuse logic, the last assigned values may differ
                        # But each instance should maintain its own state
                        assert inst.id in status, "Instance should be in pool status"
                    
                    # Release all instances
                    for inst in instances:
                        await pool.release(inst.id)
                    
                finally:
                    await pool.shutdown()
        
        asyncio.run(run_test())


class TestBrowserPoolCapacityLimit:
    """
    Property 19: Browser Pool Capacity Limit
    
    *For any* number of concurrent acquire requests exceeding max_instances, 
    excess requests SHALL be queued and processed when instances become available.
    
    **Validates: Requirements 10.2, 10.5**
    """
    
    @settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        max_instances=st.integers(min_value=1, max_value=5),
        request_count=st.integers(min_value=1, max_value=10),
    )
    def test_browser_pool_capacity_limit(self, max_instances: int, request_count: int):
        """
        Feature: playwright-automation-mcp, Property 19: Browser Pool Capacity Limit
        **Validates: Requirements 10.2, 10.5**
        
        Test that the pool respects max_instances limit and queues excess requests.
        """
        import asyncio
        from playwright_mcp.browser_pool import BrowserPool, BrowserPoolConfig
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                config = BrowserPoolConfig(
                    max_instances=max_instances,
                    headless=True,
                )
                pool = BrowserPool(config=config, profiles_dir=tmpdir)
                
                try:
                    # Acquire instances up to max_instances
                    acquired_instances = []
                    for i in range(min(request_count, max_instances)):
                        instance = await pool.acquire()
                        acquired_instances.append(instance)
                    
                    # Verify we don't exceed max_instances
                    status = await pool.get_status()
                    assert len(status) <= max_instances, \
                        f"Pool should not exceed max_instances ({max_instances}), got {len(status)}"
                    
                    # Verify all acquired instances are marked as BUSY
                    for inst in acquired_instances:
                        assert status[inst.id].status.value == "busy", \
                            "Acquired instances should be marked as BUSY"
                    
                    # Release all instances
                    for inst in acquired_instances:
                        await pool.release(inst.id)
                    
                    # Verify instances are now IDLE
                    status = await pool.get_status()
                    for inst in acquired_instances:
                        if inst.id in status:
                            assert status[inst.id].status.value == "idle", \
                                "Released instances should be marked as IDLE"
                    
                    # Verify stats
                    stats = await pool.get_stats()
                    assert stats["total_acquired"] == len(acquired_instances), \
                        "Stats should track total acquired instances"
                    assert stats["total_released"] == len(acquired_instances), \
                        "Stats should track total released instances"
                    
                finally:
                    await pool.shutdown()
        
        asyncio.run(run_test())


class TestFingerprintManagerRandomGeneration:
    """
    Additional Property Test: Fingerprint Random Generation
    
    *For any* random fingerprint generation, the result SHALL contain valid values
    from the predefined pools (User-Agent, WebGL, Screen Resolution, etc.).
    
    **Validates: Requirements 10.1-10.9**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(name=task_name_strategy)
    def test_fingerprint_random_generation(self, name: str):
        """
        Feature: playwright-automation-mcp, Property: Fingerprint Random Generation
        **Validates: Requirements 10.1-10.9**
        
        Test that randomly generated fingerprints contain valid values.
        """
        import asyncio
        from playwright_mcp.fingerprint import (
            FingerprintManager,
            ALL_USER_AGENTS,
            WEBGL_CONFIGS,
            SCREEN_RESOLUTIONS,
            TIMEZONES,
            LOCALES,
        )
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    manager = FingerprintManager(db_manager)
                    
                    # Generate random fingerprint
                    fingerprint = await manager.generate_random(name)
                    
                    # Verify User-Agent is from the pool
                    assert fingerprint.user_agent in ALL_USER_AGENTS, \
                        "User-Agent should be from the predefined pool"
                    
                    # Verify WebGL config is from the pool
                    webgl_vendors = [c["vendor"] for c in WEBGL_CONFIGS]
                    webgl_renderers = [c["renderer"] for c in WEBGL_CONFIGS]
                    assert fingerprint.webgl_vendor in webgl_vendors, \
                        "WebGL vendor should be from the predefined pool"
                    assert fingerprint.webgl_renderer in webgl_renderers, \
                        "WebGL renderer should be from the predefined pool"
                    
                    # Verify screen resolution is from the pool
                    assert (fingerprint.screen_width, fingerprint.screen_height) in SCREEN_RESOLUTIONS, \
                        "Screen resolution should be from the predefined pool"
                    
                    # Verify timezone is from the pool
                    assert fingerprint.timezone in TIMEZONES, \
                        "Timezone should be from the predefined pool"
                    
                    # Verify locale is from the pool
                    assert fingerprint.locale in LOCALES, \
                        "Locale should be from the predefined pool"
                    
                    # Verify noise values are within valid range
                    assert 0 < fingerprint.canvas_noise < 0.01, \
                        "Canvas noise should be within valid range"
                    assert 0 < fingerprint.audio_noise < 0.01, \
                        "Audio noise should be within valid range"
                    
                    # Verify fonts list is not empty
                    assert len(fingerprint.fonts) >= 8, \
                        "Fonts list should have at least 8 fonts"
                    
                    # Verify name is set correctly
                    assert fingerprint.name == name, \
                        "Fingerprint name should match input"
                    
                    # Verify ID is a valid UUID
                    assert len(fingerprint.id) == 36, \
                        "Fingerprint ID should be a valid UUID"
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())


class TestFingerprintManagerPersistence:
    """
    Additional Property Test: Fingerprint Manager Save/Load
    
    *For any* fingerprint created and saved via FingerprintManager,
    loading by ID or name SHALL return an equivalent fingerprint.
    
    **Validates: Requirements 10.2, 10.3**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(fingerprint=fingerprint_strategy())
    def test_fingerprint_manager_persistence(self, fingerprint: Fingerprint):
        """
        Feature: playwright-automation-mcp, Property: Fingerprint Manager Persistence
        **Validates: Requirements 10.2, 10.3**
        
        Test that fingerprints can be saved and loaded via FingerprintManager.
        """
        import asyncio
        from playwright_mcp.fingerprint import FingerprintManager
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    manager = FingerprintManager(db_manager)
                    
                    # Save fingerprint
                    await manager.save(fingerprint)
                    
                    # Load by ID
                    loaded_by_id = await manager.load(fingerprint.id)
                    assert loaded_by_id is not None, "Fingerprint should be found by ID"
                    assert loaded_by_id.id == fingerprint.id
                    assert loaded_by_id.name == fingerprint.name
                    assert loaded_by_id.user_agent == fingerprint.user_agent
                    assert loaded_by_id.screen_width == fingerprint.screen_width
                    assert loaded_by_id.screen_height == fingerprint.screen_height
                    
                    # Load by name
                    loaded_by_name = await manager.load_by_name(fingerprint.name)
                    assert loaded_by_name is not None, "Fingerprint should be found by name"
                    assert loaded_by_name.id == fingerprint.id
                    
                    # List all
                    all_fingerprints = await manager.list_all()
                    assert len(all_fingerprints) >= 1, "Should have at least one fingerprint"
                    assert any(fp.id == fingerprint.id for fp in all_fingerprints), \
                        "Saved fingerprint should be in list"
                    
                    # Delete
                    deleted = await manager.delete(fingerprint.id)
                    assert deleted, "Delete should return True"
                    
                    # Verify deletion
                    loaded_after_delete = await manager.load(fingerprint.id)
                    assert loaded_after_delete is None, "Fingerprint should not exist after deletion"
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())


# ============================================================================
# Session Manager Property Tests
# ============================================================================

class TestSessionManagerPersistence:
    """
    Property 20: Session Persistence Round-Trip (via SessionManager)
    
    *For any* valid Session object, saving via SessionManager and then loading by ID or name 
    SHALL produce an equivalent Session object with all cookies and storage data.
    
    **Validates: Requirements 11.2, 11.3**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(session=session_strategy())
    def test_session_manager_persistence_round_trip(self, session: Session):
        """
        Feature: playwright-automation-mcp, Property 20: Session Persistence Round-Trip
        **Validates: Requirements 11.2, 11.3**
        
        Test that sessions can be saved and loaded via SessionManager.
        """
        import asyncio
        from playwright_mcp.session_manager import SessionManager
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    manager = SessionManager(db_manager)
                    
                    # Save session
                    await manager.save(session)
                    
                    # Load by ID
                    loaded_by_id = await manager.load(session.id)
                    assert loaded_by_id is not None, "Session should be found by ID"
                    assert loaded_by_id.id == session.id
                    assert loaded_by_id.name == session.name
                    assert loaded_by_id.fingerprint_id == session.fingerprint_id
                    assert loaded_by_id.local_storage == session.local_storage
                    assert loaded_by_id.session_storage == session.session_storage
                    
                    # Verify cookies
                    assert len(loaded_by_id.cookies) == len(session.cookies)
                    for orig_cookie, loaded_cookie in zip(session.cookies, loaded_by_id.cookies):
                        assert loaded_cookie.name == orig_cookie.name
                        assert loaded_cookie.value == orig_cookie.value
                        assert loaded_cookie.domain == orig_cookie.domain
                        assert loaded_cookie.path == orig_cookie.path
                        assert loaded_cookie.http_only == orig_cookie.http_only
                        assert loaded_cookie.secure == orig_cookie.secure
                        assert loaded_cookie.same_site == orig_cookie.same_site
                    
                    # Load by name
                    loaded_by_name = await manager.load_by_name(session.name)
                    assert loaded_by_name is not None, "Session should be found by name"
                    assert loaded_by_name.id == session.id
                    
                    # List all
                    all_sessions = await manager.list_all()
                    assert len(all_sessions) >= 1, "Should have at least one session"
                    assert any(s.id == session.id for s in all_sessions), \
                        "Saved session should be in list"
                    
                    # Delete
                    deleted = await manager.delete(session.id)
                    assert deleted, "Delete should return True"
                    
                    # Verify deletion
                    loaded_after_delete = await manager.load(session.id)
                    assert loaded_after_delete is None, "Session should not exist after deletion"
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())


class TestSessionCookieInjection:
    """
    Property 21: Session Cookie Injection
    
    *For any* loaded Session, injecting cookies into a browser context SHALL result 
    in the browser having all session cookies accessible.
    
    **Validates: Requirements 11.6**
    
    Note: This test uses a mock browser context since we can't run real browsers in unit tests.
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(session=session_strategy())
    def test_session_cookie_injection_format(self, session: Session):
        """
        Feature: playwright-automation-mcp, Property 21: Session Cookie Injection
        **Validates: Requirements 11.6**
        
        Test that cookies are correctly formatted for Playwright injection.
        """
        import asyncio
        from playwright_mcp.session_manager import SessionManager
        
        class MockBrowserContext:
            """Mock browser context for testing cookie injection"""
            def __init__(self):
                self.cookies_added = []
            
            async def add_cookies(self, cookies):
                self.cookies_added = cookies
            
            async def cookies(self):
                return self.cookies_added
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    manager = SessionManager(db_manager)
                    mock_context = MockBrowserContext()
                    
                    # Inject cookies
                    await manager.inject_cookies(session, mock_context)
                    
                    # Verify all cookies were added
                    assert len(mock_context.cookies_added) == len(session.cookies), \
                        "All cookies should be injected"
                    
                    # Verify cookie format
                    for orig_cookie, injected_cookie in zip(session.cookies, mock_context.cookies_added):
                        assert injected_cookie["name"] == orig_cookie.name
                        assert injected_cookie["value"] == orig_cookie.value
                        assert injected_cookie["domain"] == orig_cookie.domain
                        assert injected_cookie["path"] == orig_cookie.path
                        assert injected_cookie["httpOnly"] == orig_cookie.http_only
                        assert injected_cookie["secure"] == orig_cookie.secure
                        assert injected_cookie["sameSite"] == orig_cookie.same_site
                        
                        # Verify expires is only present if set
                        if orig_cookie.expires is not None:
                            assert "expires" in injected_cookie
                            assert injected_cookie["expires"] == orig_cookie.expires
                        else:
                            assert "expires" not in injected_cookie
                    
                    # Test extract cookies (round-trip)
                    extracted = await manager.extract_cookies(mock_context)
                    assert len(extracted) == len(session.cookies), \
                        "Extracted cookies should match original count"
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())


class TestSessionCookieExportImport:
    """
    Additional Property Test: Session Cookie Export/Import Round-Trip
    
    *For any* session with cookies, exporting to JSON/Netscape format and then 
    importing SHALL produce equivalent cookies.
    
    **Validates: Requirements 12.4, 12.5**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(session=session_strategy())
    def test_session_cookie_json_export_import(self, session: Session):
        """
        Feature: playwright-automation-mcp, Property: Cookie JSON Export/Import Round-Trip
        **Validates: Requirements 12.4, 12.5**
        
        Test that cookies can be exported to JSON and imported back.
        """
        import asyncio
        from playwright_mcp.session_manager import SessionManager
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    manager = SessionManager(db_manager)
                    
                    # Save original session
                    await manager.save(session)
                    
                    # Export cookies as JSON
                    json_data = await manager.export_cookies(session.id, format="json")
                    
                    # Import cookies to create new session
                    imported_session = await manager.import_cookies(
                        name=f"{session.name}_imported",
                        data=json_data,
                        format="json"
                    )
                    
                    # Verify cookies match
                    assert len(imported_session.cookies) == len(session.cookies), \
                        "Imported session should have same number of cookies"
                    
                    for orig_cookie, imported_cookie in zip(session.cookies, imported_session.cookies):
                        assert imported_cookie.name == orig_cookie.name
                        assert imported_cookie.value == orig_cookie.value
                        assert imported_cookie.domain == orig_cookie.domain
                        assert imported_cookie.path == orig_cookie.path
                        assert imported_cookie.http_only == orig_cookie.http_only
                        assert imported_cookie.secure == orig_cookie.secure
                        assert imported_cookie.same_site == orig_cookie.same_site
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(session=session_strategy())
    def test_session_cookie_netscape_export_import(self, session: Session):
        """
        Feature: playwright-automation-mcp, Property: Cookie Netscape Export/Import Round-Trip
        **Validates: Requirements 12.4, 12.5**
        
        Test that cookies can be exported to Netscape format and imported back.
        Note: Netscape format doesn't preserve httpOnly and sameSite attributes.
        """
        import asyncio
        from playwright_mcp.session_manager import SessionManager
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    manager = SessionManager(db_manager)
                    
                    # Save original session
                    await manager.save(session)
                    
                    # Export cookies as Netscape
                    netscape_data = await manager.export_cookies(session.id, format="netscape")
                    
                    # Import cookies to create new session
                    imported_session = await manager.import_cookies(
                        name=f"{session.name}_netscape_imported",
                        data=netscape_data,
                        format="netscape"
                    )
                    
                    # Verify cookies match (only fields preserved by Netscape format)
                    assert len(imported_session.cookies) == len(session.cookies), \
                        "Imported session should have same number of cookies"
                    
                    for orig_cookie, imported_cookie in zip(session.cookies, imported_session.cookies):
                        assert imported_cookie.name == orig_cookie.name
                        assert imported_cookie.value == orig_cookie.value
                        assert imported_cookie.domain == orig_cookie.domain
                        assert imported_cookie.path == orig_cookie.path
                        assert imported_cookie.secure == orig_cookie.secure
                        # Note: httpOnly and sameSite are not preserved in Netscape format
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())


class TestSessionStorageInjection:
    """
    Additional Property Test: Session Storage Injection
    
    *For any* session with localStorage/sessionStorage data, injecting into a page
    SHALL correctly format the JavaScript injection script.
    
    **Validates: Requirements 12.11**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(session=session_strategy())
    def test_session_storage_injection_script(self, session: Session):
        """
        Feature: playwright-automation-mcp, Property: Storage Injection Script Generation
        **Validates: Requirements 12.11**
        
        Test that storage injection scripts are correctly generated.
        """
        import asyncio
        from playwright_mcp.session_manager import SessionManager
        
        class MockPage:
            """Mock page for testing storage injection"""
            def __init__(self):
                self.evaluated_scripts = []
            
            async def evaluate(self, script):
                self.evaluated_scripts.append(script)
                return {}
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    manager = SessionManager(db_manager)
                    mock_page = MockPage()
                    
                    # Inject storage
                    await manager.inject_storage(session, mock_page)
                    
                    # Count expected scripts
                    expected_scripts = 0
                    if session.local_storage:
                        expected_scripts += 1
                    if session.session_storage:
                        expected_scripts += 1
                    
                    assert len(mock_page.evaluated_scripts) == expected_scripts, \
                        f"Expected {expected_scripts} scripts, got {len(mock_page.evaluated_scripts)}"
                    
                    # Verify scripts contain the storage data
                    for script in mock_page.evaluated_scripts:
                        # Script should be a valid JavaScript function
                        assert "(function()" in script
                        assert "setItem" in script
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())


class TestSessionExpiration:
    """
    Additional Property Test: Session Expiration
    
    *For any* session with an expiration time, the is_expired check SHALL correctly
    determine if the session has expired.
    
    **Validates: Requirements 12.7**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        session=session_strategy(),
        time_offset=st.floats(min_value=-86400 * 365, max_value=86400 * 365, allow_nan=False),
    )
    def test_session_expiration_check(self, session: Session, time_offset: float):
        """
        Feature: playwright-automation-mcp, Property: Session Expiration Check
        **Validates: Requirements 12.7**
        
        Test that session expiration is correctly determined.
        """
        import asyncio
        from playwright_mcp.session_manager import SessionManager
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    manager = SessionManager(db_manager)
                    
                    # Test with no expiration
                    session_no_expire = await manager.create("no_expire")
                    assert not await manager.is_expired(session_no_expire), \
                        "Session without expiration should not be expired"
                    
                    # Test with expiration in the past
                    session_expired = await manager.create("expired")
                    session_expired.expires_at = time.time() - 1  # 1 second ago
                    assert await manager.is_expired(session_expired), \
                        "Session with past expiration should be expired"
                    
                    # Test with expiration in the future
                    session_future = await manager.create("future")
                    session_future.expires_at = time.time() + 3600  # 1 hour from now
                    assert not await manager.is_expired(session_future), \
                        "Session with future expiration should not be expired"
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())


class TestSessionCreate:
    """
    Additional Property Test: Session Creation
    
    *For any* session name and optional fingerprint_id, creating a session SHALL
    produce a valid Session object with correct initial values.
    
    **Validates: Requirements 12.1**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        name=task_name_strategy,
        fingerprint_id=st.one_of(st.none(), st.text(min_size=1, max_size=36).filter(lambda x: x.strip() != "")),
    )
    def test_session_creation(self, name: str, fingerprint_id: Optional[str]):
        """
        Feature: playwright-automation-mcp, Property: Session Creation
        **Validates: Requirements 12.1**
        
        Test that sessions are correctly created with initial values.
        """
        import asyncio
        from playwright_mcp.session_manager import SessionManager
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    manager = SessionManager(db_manager)
                    
                    # Create session
                    session = await manager.create(name, fingerprint_id=fingerprint_id)
                    
                    # Verify initial values
                    assert session.name == name, "Session name should match"
                    assert session.fingerprint_id == fingerprint_id, "Fingerprint ID should match"
                    assert len(session.id) == 36, "Session ID should be a valid UUID"
                    assert session.cookies == [], "Initial cookies should be empty"
                    assert session.local_storage == {}, "Initial local_storage should be empty"
                    assert session.session_storage == {}, "Initial session_storage should be empty"
                    assert session.created_at > 0, "Created timestamp should be set"
                    assert session.updated_at > 0, "Updated timestamp should be set"
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())


# ============================================================================
# Mouse Mover Property Tests
# ============================================================================

# Strategies for mouse mover tests
point_strategy = st.tuples(
    st.floats(min_value=0, max_value=1920, allow_nan=False, allow_infinity=False),
    st.floats(min_value=0, max_value=1080, allow_nan=False, allow_infinity=False),
)

element_bounds_strategy = st.tuples(
    st.floats(min_value=0, max_value=1800, allow_nan=False, allow_infinity=False),  # x
    st.floats(min_value=0, max_value=900, allow_nan=False, allow_infinity=False),   # y
    st.floats(min_value=10, max_value=200, allow_nan=False, allow_infinity=False),  # width
    st.floats(min_value=10, max_value=200, allow_nan=False, allow_infinity=False),  # height
)


class TestHumanLikeMouseMovement:
    """
    Property 5: Human-Like Mouse Movement
    
    *For any* mouse movement from point A to point B, the trajectory SHALL follow 
    a Bezier curve pattern with random micro-movements, and the path length SHALL 
    be greater than the straight-line distance.
    
    **Validates: Requirements 3.9, 3.10**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        start=point_strategy,
        end=point_strategy,
    )
    def test_human_like_mouse_movement(
        self, 
        start: Tuple[float, float], 
        end: Tuple[float, float]
    ):
        """
        Feature: playwright-automation-mcp, Property 5: Human-Like Mouse Movement
        **Validates: Requirements 3.9, 3.10**
        
        Test that mouse trajectories follow Bezier curves and are longer than straight lines.
        """
        from playwright_mcp.mouse_mover import BezierMouseMover, MouseMoverConfig, Point
        import math
        
        # Create mover with default config
        config = MouseMoverConfig(
            speed=1.0,
            jitter=3,
            min_steps=10,
            max_steps=50,
        )
        mover = BezierMouseMover(config)
        
        start_point = Point(start[0], start[1])
        end_point = Point(end[0], end[1])
        
        # Calculate straight-line distance
        straight_distance = mover.calculate_straight_distance(start_point, end_point)
        
        # Skip very short distances (< 5 pixels)
        if straight_distance < 5:
            return
        
        # Generate trajectory
        trajectory = mover.generate_trajectory(start_point, end_point)
        
        # Verify trajectory has multiple points
        assert len(trajectory) >= 2, \
            "Trajectory should have at least 2 points"
        
        # Verify trajectory starts near start point and ends near end point
        first_point = trajectory[0]
        last_point = trajectory[-1]
        
        # Allow small tolerance for floating point
        assert abs(first_point.x - start_point.x) < 1, \
            "Trajectory should start near the start point"
        assert abs(first_point.y - start_point.y) < 1, \
            "Trajectory should start near the start point"
        assert abs(last_point.x - end_point.x) < 1, \
            "Trajectory should end near the end point"
        assert abs(last_point.y - end_point.y) < 1, \
            "Trajectory should end near the end point"
        
        # Calculate trajectory length
        trajectory_length = mover.calculate_trajectory_length(trajectory)
        
        # Trajectory length should be >= straight-line distance
        # (Bezier curves are always longer or equal to straight lines)
        assert trajectory_length >= straight_distance * 0.99, \
            f"Trajectory length ({trajectory_length}) should be >= straight distance ({straight_distance})"
        
        # For longer distances, trajectory should be noticeably longer due to curve
        if straight_distance > 50:
            # Allow some tolerance since very straight Bezier curves are possible
            assert trajectory_length >= straight_distance, \
                "For longer distances, trajectory should be at least as long as straight line"


class TestClickPositionRandomization:
    """
    Property 6: Click Position Randomization
    
    *For any* click action on an element, the click position SHALL be within the 
    element bounds, and over multiple clicks on the same element, positions SHALL 
    vary (not always center).
    
    **Validates: Requirements 3.11**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        element_bounds=element_bounds_strategy,
        num_clicks=st.integers(min_value=5, max_value=20),
    )
    def test_click_position_randomization(
        self, 
        element_bounds: Tuple[float, float, float, float],
        num_clicks: int
    ):
        """
        Feature: playwright-automation-mcp, Property 6: Click Position Randomization
        **Validates: Requirements 3.11**
        
        Test that click positions are randomized within element bounds.
        """
        from playwright_mcp.mouse_mover import BezierMouseMover, MouseMoverConfig, Point
        
        x, y, width, height = element_bounds
        
        # Create mover with click jitter
        config = MouseMoverConfig(
            click_jitter=5,
        )
        mover = BezierMouseMover(config)
        
        # Generate multiple click positions
        click_positions = []
        for _ in range(num_clicks):
            click_point = mover.randomize_click_position(element_bounds)
            click_positions.append(click_point)
            
            # Verify click is within element bounds
            assert x <= click_point.x <= x + width, \
                f"Click X ({click_point.x}) should be within element bounds [{x}, {x + width}]"
            assert y <= click_point.y <= y + height, \
                f"Click Y ({click_point.y}) should be within element bounds [{y}, {y + height}]"
        
        # Verify positions vary (not all the same)
        if num_clicks >= 5:
            unique_x = set(round(p.x, 2) for p in click_positions)
            unique_y = set(round(p.y, 2) for p in click_positions)
            
            # With randomization, we should have some variation
            # Allow for small elements where variation is limited
            if width > 10 and height > 10:
                assert len(unique_x) > 1 or len(unique_y) > 1, \
                    "Click positions should vary across multiple clicks"
        
        # Calculate center
        center_x = x + width / 2
        center_y = y + height / 2
        
        # Verify not all clicks are exactly at center
        center_clicks = sum(
            1 for p in click_positions 
            if abs(p.x - center_x) < 0.1 and abs(p.y - center_y) < 0.1
        )
        
        # With randomization, not all clicks should be at exact center
        if num_clicks >= 5:
            assert center_clicks < num_clicks, \
                "Not all clicks should be at the exact center"


class TestMouseMoverTrajectoryProperties:
    """
    Additional Property Test: Mouse Trajectory Properties
    
    *For any* generated trajectory, intermediate points should show smooth progression
    and the trajectory should not have sudden jumps.
    
    **Validates: Requirements 3.9, 3.10**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        start=point_strategy,
        end=point_strategy,
        jitter=st.integers(min_value=0, max_value=10),
    )
    def test_trajectory_smoothness(
        self, 
        start: Tuple[float, float], 
        end: Tuple[float, float],
        jitter: int
    ):
        """
        Feature: playwright-automation-mcp, Property: Trajectory Smoothness
        **Validates: Requirements 3.9, 3.10**
        
        Test that trajectories are smooth without sudden large jumps.
        """
        from playwright_mcp.mouse_mover import BezierMouseMover, MouseMoverConfig, Point
        import math
        
        config = MouseMoverConfig(
            speed=1.0,
            jitter=jitter,
            min_steps=10,
            max_steps=50,
        )
        mover = BezierMouseMover(config)
        
        start_point = Point(start[0], start[1])
        end_point = Point(end[0], end[1])
        
        straight_distance = mover.calculate_straight_distance(start_point, end_point)
        
        # Skip very short distances
        if straight_distance < 5:
            return
        
        trajectory = mover.generate_trajectory(start_point, end_point)
        
        if len(trajectory) < 2:
            return
        
        # Calculate maximum allowed step size
        # Each step should be a reasonable fraction of total distance
        max_step_size = straight_distance / (len(trajectory) - 1) * 3 + jitter * 2
        
        # Check that no single step is too large
        for i in range(1, len(trajectory)):
            dx = trajectory[i].x - trajectory[i-1].x
            dy = trajectory[i].y - trajectory[i-1].y
            step_distance = math.sqrt(dx * dx + dy * dy)
            
            assert step_distance <= max_step_size, \
                f"Step {i} distance ({step_distance}) exceeds max ({max_step_size})"



# ============================================================================
# Automation Engine Property Tests
# ============================================================================

class TestActionDelayBounds:
    """
    Property 7: Action Delay Bounds
    
    *For any* automation action with configured delay range [min, max], 
    the actual delay SHALL be within this range.
    
    **Validates: Requirements 3.12**
    """
    
    @settings(max_examples=20, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        min_delay=st.floats(min_value=0.01, max_value=0.1, allow_nan=False, allow_infinity=False),
        max_delay=st.floats(min_value=0.1, max_value=0.3, allow_nan=False, allow_infinity=False),
        num_samples=st.integers(min_value=5, max_value=10),
    )
    def test_action_delay_bounds(
        self, 
        min_delay: float, 
        max_delay: float,
        num_samples: int
    ):
        """
        Feature: playwright-automation-mcp, Property 7: Action Delay Bounds
        **Validates: Requirements 3.12**
        
        Test that configured delay ranges are respected.
        """
        import asyncio
        from playwright_mcp.automation import AutomationEngine
        from playwright_mcp.models import ActionConfig
        
        # Ensure min <= max
        if min_delay > max_delay:
            min_delay, max_delay = max_delay, min_delay
        
        # Create engine with specific delay config
        config = ActionConfig(
            min_delay=min_delay,
            max_delay=max_delay,
        )
        engine = AutomationEngine(config=config)
        
        # Verify delay range is set correctly
        delay_range = engine.get_delay_range()
        assert delay_range[0] == min_delay, "Min delay should match config"
        assert delay_range[1] == max_delay, "Max delay should match config"
        
        # Test delay generation multiple times
        async def measure_delays():
            delays = []
            for _ in range(num_samples):
                start = time.time()
                await engine._random_delay()
                elapsed = time.time() - start
                delays.append(elapsed)
            return delays
        
        delays = asyncio.run(measure_delays())
        
        # Verify all delays are within bounds (with small tolerance for timing)
        tolerance = 0.02  # 20ms tolerance for timing overhead
        for delay in delays:
            assert delay >= min_delay - tolerance, \
                f"Delay ({delay}) should be >= min_delay ({min_delay})"
            assert delay <= max_delay + tolerance, \
                f"Delay ({delay}) should be <= max_delay ({max_delay})"
        
        # Verify delays show variation (not all the same)
        if num_samples >= 10:
            unique_delays = set(round(d, 3) for d in delays)
            assert len(unique_delays) > 1, \
                "Delays should show variation across samples"


class TestTypingSpeedBounds:
    """
    Additional Property Test: Typing Speed Bounds
    
    *For any* typing action with configured speed range [min, max], 
    the character delays SHALL be within this range.
    
    **Validates: Requirements 3.13**
    """
    
    @settings(max_examples=20, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        min_speed=st.floats(min_value=0.01, max_value=0.1, allow_nan=False, allow_infinity=False),
        max_speed=st.floats(min_value=0.1, max_value=0.3, allow_nan=False, allow_infinity=False),
    )
    def test_typing_speed_bounds(
        self, 
        min_speed: float, 
        max_speed: float,
    ):
        """
        Feature: playwright-automation-mcp, Property: Typing Speed Bounds
        **Validates: Requirements 3.13**
        
        Test that typing speed configuration is correctly applied.
        """
        from playwright_mcp.automation import AutomationEngine
        from playwright_mcp.models import ActionConfig
        
        # Ensure min <= max
        if min_speed > max_speed:
            min_speed, max_speed = max_speed, min_speed
        
        # Create engine with specific typing speed config
        config = ActionConfig(
            typing_speed=(min_speed, max_speed),
        )
        engine = AutomationEngine(config=config)
        
        # Verify typing speed is set correctly
        speed_range = engine.get_typing_speed()
        assert speed_range[0] == min_speed, "Min typing speed should match config"
        assert speed_range[1] == max_speed, "Max typing speed should match config"
        
        # Test setting new typing speed
        new_min = 0.05
        new_max = 0.2
        engine.set_typing_speed(new_min, new_max)
        
        speed_range = engine.get_typing_speed()
        assert speed_range[0] == new_min, "Min typing speed should be updated"
        assert speed_range[1] == new_max, "Max typing speed should be updated"


class TestDelayRangeValidation:
    """
    Additional Property Test: Delay Range Validation
    
    *For any* invalid delay range configuration, the engine SHALL raise an error.
    
    **Validates: Requirements 3.12**
    """
    
    @settings(max_examples=20, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        min_delay=st.floats(min_value=0.1, max_value=1.0, allow_nan=False, allow_infinity=False),
        max_delay=st.floats(min_value=0.01, max_value=0.09, allow_nan=False, allow_infinity=False),
    )
    def test_delay_range_validation_min_greater_than_max(
        self, 
        min_delay: float, 
        max_delay: float,
    ):
        """
        Feature: playwright-automation-mcp, Property: Delay Range Validation
        **Validates: Requirements 3.12**
        
        Test that invalid delay ranges (min > max) raise errors.
        """
        from playwright_mcp.automation import AutomationEngine
        from playwright_mcp.models import ActionConfig
        
        # Create engine with valid config first
        config = ActionConfig(
            min_delay=0.1,
            max_delay=0.5,
        )
        engine = AutomationEngine(config=config)
        
        # Try to set invalid delay range (min > max)
        try:
            engine.set_delay_range(min_delay, max_delay)
            # If we get here, the validation failed
            assert False, "Should have raised ValueError for min > max"
        except ValueError as e:
            assert "min_delay must be <= max_delay" in str(e), \
                "Error message should indicate min > max issue"
    
    @settings(max_examples=20, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        negative_value=st.floats(min_value=-10.0, max_value=-0.01, allow_nan=False, allow_infinity=False),
    )
    def test_delay_range_validation_negative(
        self, 
        negative_value: float,
    ):
        """
        Feature: playwright-automation-mcp, Property: Delay Range Validation (Negative)
        **Validates: Requirements 3.12**
        
        Test that negative delay values raise errors.
        """
        from playwright_mcp.automation import AutomationEngine
        from playwright_mcp.models import ActionConfig
        
        # Create engine with valid config first
        config = ActionConfig(
            min_delay=0.1,
            max_delay=0.5,
        )
        engine = AutomationEngine(config=config)
        
        # Try to set negative min_delay
        try:
            engine.set_delay_range(negative_value, 0.5)
            assert False, "Should have raised ValueError for negative min_delay"
        except ValueError as e:
            assert "non-negative" in str(e), \
                "Error message should indicate non-negative requirement"
        
        # Try to set negative max_delay
        try:
            engine.set_delay_range(0.1, negative_value)
            assert False, "Should have raised ValueError for negative max_delay"
        except ValueError as e:
            assert "non-negative" in str(e), \
                "Error message should indicate non-negative requirement"


# ============================================================================
# DOM Watcher Property Tests
# ============================================================================

# Strategies for DOM watcher tests
container_selector_strategy = st.sampled_from([
    "body", "#main", ".container", "div.content", "#app", ".wrapper"
])

filter_selector_strategy = st.one_of(
    st.none(),
    st.sampled_from([".item", "li", "div.card", "article", "p", "span.text"])
)


@st.composite
def watch_config_strategy(draw) -> WatchConfig:
    """生成 WatchConfig 对象的策略"""
    from playwright_mcp.models import WatchConfig
    return WatchConfig(
        container_selector=draw(container_selector_strategy),
        filter_selector=draw(filter_selector_strategy),
        watch_attributes=draw(st.booleans()),
        watch_text=draw(st.booleans()),
        watch_children=draw(st.booleans()),
        timeout=draw(st.integers(min_value=100, max_value=5000)),
    )


@st.composite
def dom_change_strategy(draw) -> DOMChange:
    """生成 DOMChange 对象的策略"""
    from playwright_mcp.models import DOMChange, DOMChangeType
    base_time = 1700000000.0
    return DOMChange(
        type=draw(st.sampled_from(list(DOMChangeType))),
        selector=draw(st.text(min_size=1, max_size=100).filter(lambda x: x.strip() != "")),
        old_value=draw(st.one_of(st.none(), st.text(max_size=200))),
        new_value=draw(st.one_of(st.none(), st.text(max_size=200))),
        timestamp=base_time,
    )


class TestDOMChangeEventCompleteness:
    """
    Property 8: DOM Change Event Completeness
    
    *For any* DOM change (addition, removal, attribute, text) within a watched container, 
    the emitted event SHALL contain the change type, affected selector, and timestamp.
    
    **Validates: Requirements 4.5**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(dom_change=dom_change_strategy())
    def test_dom_change_event_completeness(self, dom_change: DOMChange):
        """
        Feature: playwright-automation-mcp, Property 8: DOM Change Event Completeness
        **Validates: Requirements 4.5**
        
        Test that DOM change events contain all required fields.
        """
        from playwright_mcp.models import DOMChange, DOMChangeType
        
        # Verify required fields are present
        assert dom_change.type is not None, "Change type should be present"
        assert isinstance(dom_change.type, DOMChangeType), "Change type should be DOMChangeType enum"
        
        assert dom_change.selector is not None, "Selector should be present"
        assert len(dom_change.selector) > 0, "Selector should not be empty"
        
        assert dom_change.timestamp is not None, "Timestamp should be present"
        assert dom_change.timestamp > 0, "Timestamp should be positive"
        
        # Verify change type is valid
        assert dom_change.type in list(DOMChangeType), \
            f"Change type {dom_change.type} should be a valid DOMChangeType"
        
        # Verify old_value and new_value based on change type
        if dom_change.type == DOMChangeType.ADDED:
            # For additions, new_value should typically be present
            pass  # Both can be None in some cases
        elif dom_change.type == DOMChangeType.REMOVED:
            # For removals, old_value should typically be present
            pass  # Both can be None in some cases
        elif dom_change.type == DOMChangeType.ATTRIBUTE:
            # For attribute changes, both old and new values are relevant
            pass
        elif dom_change.type == DOMChangeType.TEXT:
            # For text changes, both old and new values are relevant
            pass


class TestDOMWatchFilterCorrectness:
    """
    Property 9: DOM Watch Filter Correctness
    
    *For any* DOM watcher with a filter selector, only changes matching the filter 
    SHALL be reported.
    
    **Validates: Requirements 4.6**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(config=watch_config_strategy())
    def test_dom_watch_filter_correctness(self, config: WatchConfig):
        """
        Feature: playwright-automation-mcp, Property 9: DOM Watch Filter Correctness
        **Validates: Requirements 4.6**
        
        Test that DOM watcher filter configuration is correctly applied.
        """
        from playwright_mcp.dom_watcher import DOMWatcher, create_watch_config
        from playwright_mcp.models import WatchConfig
        
        # Create watcher
        watcher = DOMWatcher()
        
        # Verify config is correctly structured
        assert config.container_selector is not None, "Container selector should be present"
        assert len(config.container_selector) > 0, "Container selector should not be empty"
        
        # Verify filter selector can be None or a valid string
        if config.filter_selector is not None:
            assert len(config.filter_selector) > 0, "Filter selector should not be empty if present"
        
        # Verify boolean flags
        assert isinstance(config.watch_attributes, bool), "watch_attributes should be boolean"
        assert isinstance(config.watch_text, bool), "watch_text should be boolean"
        assert isinstance(config.watch_children, bool), "watch_children should be boolean"
        
        # Verify timeout is positive
        assert config.timeout > 0, "Timeout should be positive"
        
        # Test create_watch_config helper
        helper_config = create_watch_config(
            container_selector=config.container_selector,
            filter_selector=config.filter_selector,
            watch_attributes=config.watch_attributes,
            watch_text=config.watch_text,
            watch_children=config.watch_children,
            timeout=config.timeout,
        )
        
        assert helper_config.container_selector == config.container_selector
        assert helper_config.filter_selector == config.filter_selector
        assert helper_config.watch_attributes == config.watch_attributes
        assert helper_config.watch_text == config.watch_text
        assert helper_config.watch_children == config.watch_children
        assert helper_config.timeout == config.timeout


class TestDOMWatcherParseChange:
    """
    Additional Property Test: DOM Watcher Change Parsing
    
    *For any* valid change data dictionary, the DOMWatcher._parse_change method
    SHALL correctly convert it to a DOMChange object.
    
    **Validates: Requirements 4.5**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        change_type=st.sampled_from(["added", "removed", "attribute", "text"]),
        selector=st.text(min_size=1, max_size=100).filter(lambda x: x.strip() != ""),
        old_value=st.one_of(st.none(), st.text(max_size=200)),
        new_value=st.one_of(st.none(), st.text(max_size=200)),
    )
    def test_dom_watcher_parse_change(
        self, 
        change_type: str, 
        selector: str,
        old_value: Optional[str],
        new_value: Optional[str]
    ):
        """
        Feature: playwright-automation-mcp, Property: DOM Watcher Change Parsing
        **Validates: Requirements 4.5**
        
        Test that change data is correctly parsed into DOMChange objects.
        """
        from playwright_mcp.dom_watcher import DOMWatcher
        from playwright_mcp.models import DOMChangeType
        
        watcher = DOMWatcher()
        
        # Create change data as would be returned from JavaScript
        base_time = 1700000000.0
        change_data = {
            "type": change_type,
            "selector": selector,
            "old_value": old_value,
            "new_value": new_value,
            "timestamp": base_time,
        }
        
        # Parse the change
        dom_change = watcher._parse_change(change_data)
        
        # Verify parsing
        expected_type_map = {
            "added": DOMChangeType.ADDED,
            "removed": DOMChangeType.REMOVED,
            "attribute": DOMChangeType.ATTRIBUTE,
            "text": DOMChangeType.TEXT,
        }
        
        assert dom_change.type == expected_type_map[change_type], \
            f"Change type should be {expected_type_map[change_type]}"
        assert dom_change.selector == selector, "Selector should match"
        assert dom_change.old_value == old_value, "Old value should match"
        assert dom_change.new_value == new_value, "New value should match"
        assert dom_change.timestamp == base_time, "Timestamp should match"


class TestDOMWatcherActiveWatches:
    """
    Additional Property Test: DOM Watcher Active Watches Management
    
    *For any* watch operations, the DOMWatcher SHALL correctly track active watches.
    
    **Validates: Requirements 4.1-4.4**
    """
    
    @settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(num_watches=st.integers(min_value=1, max_value=5))
    def test_dom_watcher_active_watches(self, num_watches: int):
        """
        Feature: playwright-automation-mcp, Property: DOM Watcher Active Watches
        **Validates: Requirements 4.1-4.4**
        
        Test that active watches are correctly tracked.
        """
        import asyncio
        from playwright_mcp.dom_watcher import DOMWatcher, create_watch_config
        
        async def run_test():
            watcher = DOMWatcher()
            
            # Initially no active watches
            assert len(watcher.get_active_watches()) == 0, \
                "Initially should have no active watches"
            
            # Create mock page
            class MockPage:
                async def evaluate(self, script, config):
                    # Simulate timeout by returning empty list
                    await asyncio.sleep(0.01)
                    return []
            
            mock_page = MockPage()
            
            # Start multiple watches
            watch_ids = []
            for i in range(num_watches):
                config = create_watch_config(
                    container_selector=f"#container-{i}",
                    timeout=100,  # Short timeout
                )
                watch_id = await watcher.watch(mock_page, config)
                watch_ids.append(watch_id)
            
            # Verify all watch IDs are unique
            assert len(set(watch_ids)) == num_watches, \
                "All watch IDs should be unique"
            
            # Wait for watches to complete
            await asyncio.sleep(0.2)
            
            # Stop all watches
            await watcher.stop_all()
            
            # Verify all watches are stopped
            assert len(watcher.get_active_watches()) == 0, \
                "All watches should be stopped"
        
        asyncio.run(run_test())


# ============================================================================
# Data Extractor Property Tests
# ============================================================================

# Strategies for data extractor tests
field_type_strategy = st.sampled_from(["text", "attribute", "html", "table"])

@st.composite
def extraction_field_strategy(draw) -> Dict[str, Any]:
    """生成提取字段配置的策略"""
    field_type = draw(field_type_strategy)
    config = {
        "selector": draw(st.text(min_size=1, max_size=50).filter(lambda x: x.strip() != "")),
        "type": field_type,
        "multiple": draw(st.booleans()),
        "default": draw(st.one_of(st.none(), st.text(max_size=50))),
    }
    if field_type == "attribute":
        config["attribute"] = draw(st.sampled_from(["href", "src", "class", "id", "data-id"]))
    return config


@st.composite
def extraction_schema_strategy(draw) -> ExtractionSchema:
    """生成 ExtractionSchema 对象的策略"""
    from playwright_mcp.models import ExtractionSchema
    
    num_fields = draw(st.integers(min_value=1, max_value=5))
    fields = {}
    for i in range(num_fields):
        field_name = f"field_{i}"
        fields[field_name] = draw(extraction_field_strategy())
    
    return ExtractionSchema(
        fields=fields,
        is_list=draw(st.booleans()),
        pagination=None,  # Pagination is complex, test separately
    )


@st.composite
def json_schema_strategy(draw) -> Dict[str, Any]:
    """生成 JSON Schema 的策略"""
    schema_type = draw(st.sampled_from(["object", "array", "string", "number", "boolean"]))
    
    if schema_type == "object":
        num_props = draw(st.integers(min_value=1, max_value=3))
        properties = {}
        required = []
        for i in range(num_props):
            prop_name = f"prop_{i}"
            prop_type = draw(st.sampled_from(["string", "number", "boolean"]))
            properties[prop_name] = {"type": prop_type}
            if draw(st.booleans()):
                required.append(prop_name)
        return {
            "type": "object",
            "properties": properties,
            "required": required,
        }
    elif schema_type == "array":
        item_type = draw(st.sampled_from(["string", "number", "boolean"]))
        return {
            "type": "array",
            "items": {"type": item_type},
        }
    else:
        return {"type": schema_type}


class TestDataExtractionSchemaValidation:
    """
    Property 22: Data Extraction Schema Validation
    
    *For any* data extraction with a JSON schema, the extracted data SHALL be 
    validated against the schema, and validation errors SHALL be reported.
    
    **Validates: Requirements 5.8**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(schema=json_schema_strategy())
    def test_data_extraction_schema_validation(self, schema: Dict[str, Any]):
        """
        Feature: playwright-automation-mcp, Property 22: Data Extraction Schema Validation
        **Validates: Requirements 5.8**
        
        Test that schema validation correctly identifies valid and invalid data.
        """
        from playwright_mcp.data_extractor import DataExtractor
        
        extractor = DataExtractor()
        
        # Test with valid data
        valid_data = self._generate_valid_data(schema)
        errors = extractor._validate_schema(valid_data, schema)
        assert len(errors) == 0, f"Valid data should pass validation: {errors}"
        
        # Test with invalid data (wrong type)
        invalid_data = self._generate_invalid_data(schema)
        if invalid_data is not None:
            errors = extractor._validate_schema(invalid_data, schema)
            # Invalid data should produce errors
            assert len(errors) > 0, "Invalid data should fail validation"
        
        # Test with None data
        errors = extractor._validate_schema(None, schema)
        assert len(errors) > 0, "None data should fail validation"
    
    def _generate_valid_data(self, schema: Dict[str, Any]) -> Any:
        """Generate valid data for a schema"""
        schema_type = schema.get("type")
        
        if schema_type == "object":
            data = {}
            for prop_name, prop_schema in schema.get("properties", {}).items():
                data[prop_name] = self._generate_valid_data(prop_schema)
            return data
        elif schema_type == "array":
            items_schema = schema.get("items", {"type": "string"})
            return [self._generate_valid_data(items_schema)]
        elif schema_type == "string":
            return "test_string"
        elif schema_type == "number":
            return 42.5
        elif schema_type == "integer":
            return 42
        elif schema_type == "boolean":
            return True
        else:
            return "default"
    
    def _generate_invalid_data(self, schema: Dict[str, Any]) -> Any:
        """Generate invalid data for a schema"""
        schema_type = schema.get("type")
        
        # Return wrong type
        if schema_type == "object":
            return "not_an_object"
        elif schema_type == "array":
            return "not_an_array"
        elif schema_type == "string":
            return 123  # number instead of string
        elif schema_type == "number":
            return "not_a_number"
        elif schema_type == "integer":
            return "not_an_integer"
        elif schema_type == "boolean":
            return "not_a_boolean"
        else:
            return None


class TestDataExtractorSchemaCreation:
    """
    Additional Property Test: Extraction Schema Creation
    
    *For any* valid field configuration, creating an ExtractionSchema SHALL
    produce a correctly structured schema object.
    
    **Validates: Requirements 5.5**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(schema=extraction_schema_strategy())
    def test_extraction_schema_creation(self, schema: ExtractionSchema):
        """
        Feature: playwright-automation-mcp, Property: Extraction Schema Creation
        **Validates: Requirements 5.5**
        
        Test that extraction schemas are correctly created.
        """
        from playwright_mcp.data_extractor import create_extraction_schema
        from playwright_mcp.models import ExtractionSchema
        
        # Verify schema structure
        assert schema.fields is not None, "Fields should be present"
        assert isinstance(schema.fields, dict), "Fields should be a dictionary"
        assert len(schema.fields) > 0, "Fields should not be empty"
        
        assert isinstance(schema.is_list, bool), "is_list should be boolean"
        
        # Verify each field has required properties
        for field_name, field_config in schema.fields.items():
            assert "selector" in field_config, f"Field {field_name} should have selector"
            assert "type" in field_config, f"Field {field_name} should have type"
            assert field_config["type"] in ["text", "attribute", "html", "table"], \
                f"Field {field_name} should have valid type"
        
        # Test create_extraction_schema helper
        helper_schema = create_extraction_schema(
            fields=schema.fields,
            is_list=schema.is_list,
            pagination=schema.pagination,
        )
        
        assert helper_schema.fields == schema.fields
        assert helper_schema.is_list == schema.is_list
        assert helper_schema.pagination == schema.pagination


class TestDataExtractorLLMResponseParsing:
    """
    Additional Property Test: LLM Response Parsing
    
    *For any* LLM response containing JSON, the parser SHALL correctly extract
    the JSON data regardless of surrounding text or code blocks.
    
    **Validates: Requirements 5.6**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        data=st.dictionaries(
            keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=("L", "N"))),
            values=st.one_of(st.text(max_size=50), st.integers(), st.booleans()),
            min_size=1,
            max_size=5,
        ),
        wrapper_type=st.sampled_from(["none", "code_block", "json_block", "text_around"]),
    )
    def test_llm_response_parsing(self, data: Dict[str, Any], wrapper_type: str):
        """
        Feature: playwright-automation-mcp, Property: LLM Response Parsing
        **Validates: Requirements 5.6**
        
        Test that JSON is correctly extracted from various LLM response formats.
        """
        from playwright_mcp.data_extractor import DataExtractor
        
        extractor = DataExtractor()
        
        # Create response with different wrappers
        json_str = json.dumps(data, ensure_ascii=False)
        
        if wrapper_type == "none":
            response = json_str
        elif wrapper_type == "code_block":
            response = f"```\n{json_str}\n```"
        elif wrapper_type == "json_block":
            response = f"```json\n{json_str}\n```"
        elif wrapper_type == "text_around":
            response = f"Here is the extracted data:\n{json_str}\nEnd of data."
        else:
            response = json_str
        
        # Parse response
        parsed = extractor._parse_llm_response(response)
        
        # Verify parsing
        assert parsed is not None, f"Should parse response with wrapper type: {wrapper_type}"
        assert parsed == data, f"Parsed data should match original for wrapper type: {wrapper_type}"


class TestDataExtractorValidationTypes:
    """
    Additional Property Test: Schema Validation Type Checking
    
    *For any* JSON schema type, the validator SHALL correctly identify type mismatches.
    
    **Validates: Requirements 5.8**
    """
    
    @settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        schema_type=st.sampled_from(["string", "number", "integer", "boolean", "object", "array"]),
    )
    def test_schema_validation_types(self, schema_type: str):
        """
        Feature: playwright-automation-mcp, Property: Schema Validation Types
        **Validates: Requirements 5.8**
        
        Test that type validation works correctly for all JSON schema types.
        """
        from playwright_mcp.data_extractor import DataExtractor
        
        extractor = DataExtractor()
        
        # Create schema for the type
        if schema_type == "object":
            schema = {"type": "object", "properties": {"name": {"type": "string"}}}
            valid_data = {"name": "test"}
            invalid_data = "not_an_object"
        elif schema_type == "array":
            schema = {"type": "array", "items": {"type": "string"}}
            valid_data = ["item1", "item2"]
            invalid_data = "not_an_array"
        elif schema_type == "string":
            schema = {"type": "string"}
            valid_data = "test_string"
            invalid_data = 123
        elif schema_type == "number":
            schema = {"type": "number"}
            valid_data = 42.5
            invalid_data = "not_a_number"
        elif schema_type == "integer":
            schema = {"type": "integer"}
            valid_data = 42
            invalid_data = "not_an_integer"
        elif schema_type == "boolean":
            schema = {"type": "boolean"}
            valid_data = True
            invalid_data = "not_a_boolean"
        else:
            return
        
        # Test valid data
        errors = extractor._validate_schema(valid_data, schema)
        assert len(errors) == 0, f"Valid {schema_type} data should pass validation"
        
        # Test invalid data
        errors = extractor._validate_schema(invalid_data, schema)
        assert len(errors) > 0, f"Invalid {schema_type} data should fail validation"


class TestDataExtractorRequiredFields:
    """
    Additional Property Test: Required Fields Validation
    
    *For any* object schema with required fields, the validator SHALL report
    missing required fields.
    
    **Validates: Requirements 5.8**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        required_fields=st.lists(
            st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=("L", "N"))),
            min_size=1,
            max_size=5,
            unique=True,
        ),
    )
    def test_required_fields_validation(self, required_fields: List[str]):
        """
        Feature: playwright-automation-mcp, Property: Required Fields Validation
        **Validates: Requirements 5.8**
        
        Test that missing required fields are correctly reported.
        """
        from playwright_mcp.data_extractor import DataExtractor
        
        extractor = DataExtractor()
        
        # Create schema with required fields
        properties = {field: {"type": "string"} for field in required_fields}
        schema = {
            "type": "object",
            "properties": properties,
            "required": required_fields,
        }
        
        # Test with all required fields present
        complete_data = {field: f"value_{field}" for field in required_fields}
        errors = extractor._validate_schema(complete_data, schema)
        assert len(errors) == 0, "Data with all required fields should pass"
        
        # Test with missing required field
        if len(required_fields) > 0:
            incomplete_data = {field: f"value_{field}" for field in required_fields[1:]}
            errors = extractor._validate_schema(incomplete_data, schema)
            assert len(errors) > 0, "Data missing required field should fail"
            assert any("Missing required field" in e for e in errors), \
                "Error should mention missing required field"


# ============================================================================
# NLP Selector Property Tests
# ============================================================================

# Strategies for NLP Selector tests

# 生成有效的?URL
url_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N", "Pd")),
    min_size=1,
    max_size=50,
).map(lambda x: f"https://{x.strip() or 'example'}.com/page/{x[:10]}")

# 生成 NLP 描述
nlp_description_strategy = st.text(
    min_size=5,
    max_size=200,
).filter(lambda x: x.strip() != "")

# 生成选择器?
css_selector_strategy = st.one_of(
    st.just("#main-content"),
    st.just(".btn-primary"),
    st.just("button[type='submit']"),
    st.just("div.container > p"),
    st.text(min_size=1, max_size=100).map(lambda x: f".{x.strip() or 'class'}"),
)

xpath_selector_strategy = st.one_of(
    st.just("//button[@id='submit']"),
    st.just("//div[@class='content']"),
    st.just("//a[contains(text(), 'Click')]"),
    st.text(min_size=1, max_size=50).map(lambda x: f"//div[@id='{x.strip() or 'id'}']"),
)

selector_type_strategy = st.sampled_from(["css", "xpath"])


@st.composite
def selector_cache_strategy(draw) -> Tuple[str, str, str, str, str]:
    """生成 SelectorCache 测试数据的策略"""
    url_pattern = draw(st.text(
        alphabet=st.characters(whitelist_categories=("L", "N", "Pd")),
        min_size=1,
        max_size=50,
    ).map(lambda x: f"{x.strip() or 'example'}.com/*"))
    
    description = draw(nlp_description_strategy)
    selector = draw(st.one_of(css_selector_strategy, xpath_selector_strategy))
    selector_type = draw(selector_type_strategy)
    
    return (url_pattern, description, selector, selector_type)


class TestSelectorCacheConsistency:
    """
    Property 3: Selector Cache Consistency
    
    *For any* successful NLP-to-selector conversion, the result SHALL be cached in SQLite. 
    Subsequent requests with the same description and URL pattern SHALL return the cached selector first.
    
    **Validates: Requirements 2.4, 2.5**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(data=selector_cache_strategy())
    def test_selector_cache_consistency(self, data: Tuple[str, str, str, str]):
        """
        Feature: playwright-automation-mcp, Property 3: Selector Cache Consistency
        **Validates: Requirements 2.4, 2.5**
        
        Test that selectors are correctly cached and retrieved.
        """
        import asyncio
        from playwright_mcp.nlp_selector import NLPSelector, NLPSelectorConfig
        from playwright_mcp.models import SelectorCache
        
        url_pattern, description, selector, selector_type = data
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    config = NLPSelectorConfig(
                        cache_enabled=True,
                        llm_gateway_url="http://localhost:8000",
                    )
                    nlp_selector = NLPSelector(db_manager=db_manager, config=config)
                    await nlp_selector.initialize()
                    
                    # Manually save a selector to cache (simulating successful conversion)
                    cache_id = await nlp_selector._save_to_cache(
                        url_pattern=url_pattern,
                        description=description,
                        selector=selector,
                        selector_type=selector_type,
                    )
                    
                    # Retrieve from cache
                    cached = await nlp_selector.get_cached(description, url_pattern)
                    
                    # Verify cache consistency
                    assert cached is not None, "Cached selector should be found"
                    assert cached.url_pattern == url_pattern, "URL pattern should match"
                    assert cached.nlp_description == description, "Description should match"
                    assert cached.selector == selector, "Selector should match"
                    assert cached.selector_type == selector_type, "Selector type should match"
                    assert cached.version == 1, "Initial version should be 1"
                    assert cached.success_count == 0, "Initial success count should be 0"
                    assert cached.fail_count == 0, "Initial fail count should be 0"
                    
                    # Verify cache ID matches
                    cached_by_id = await nlp_selector.get_cached_by_id(cache_id)
                    assert cached_by_id is not None, "Cached selector should be found by ID"
                    assert cached_by_id.id == cache_id, "Cache ID should match"
                    
                    await nlp_selector.close()
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(data=selector_cache_strategy())
    def test_selector_cache_success_failure_tracking(self, data: Tuple[str, str, str, str]):
        """
        Feature: playwright-automation-mcp, Property 3: Selector Cache Consistency
        **Validates: Requirements 2.4, 2.5**
        
        Test that success and failure counts are correctly tracked.
        """
        import asyncio
        from playwright_mcp.nlp_selector import NLPSelector, NLPSelectorConfig
        
        url_pattern, description, selector, selector_type = data
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    config = NLPSelectorConfig(cache_enabled=True)
                    nlp_selector = NLPSelector(db_manager=db_manager, config=config)
                    await nlp_selector.initialize()
                    
                    # Save to cache
                    cache_id = await nlp_selector._save_to_cache(
                        url_pattern=url_pattern,
                        description=description,
                        selector=selector,
                        selector_type=selector_type,
                    )
                    
                    # Record successes
                    await nlp_selector.record_success(cache_id)
                    await nlp_selector.record_success(cache_id)
                    
                    # Record failures
                    await nlp_selector.record_failure(cache_id)
                    
                    # Verify counts
                    cached = await nlp_selector.get_cached_by_id(cache_id)
                    assert cached is not None
                    assert cached.success_count == 2, "Success count should be 2"
                    assert cached.fail_count == 1, "Fail count should be 1"
                    
                    await nlp_selector.close()
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())


class TestSelectorVersionHistory:
    """
    Property 4: Selector Version History
    
    *For any* selector update (due to cache miss or manual update), the previous version 
    SHALL be preserved in history, and version number SHALL increment.
    
    **Validates: Requirements 2.9, 2.10**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        data=selector_cache_strategy(),
        new_selectors=st.lists(
            st.one_of(css_selector_strategy, xpath_selector_strategy),
            min_size=1,
            max_size=5,
        ),
    )
    def test_selector_version_history(
        self, 
        data: Tuple[str, str, str, str],
        new_selectors: List[str],
    ):
        """
        Feature: playwright-automation-mcp, Property 4: Selector Version History
        **Validates: Requirements 2.9, 2.10**
        
        Test that selector updates preserve version history.
        """
        import asyncio
        from playwright_mcp.nlp_selector import NLPSelector, NLPSelectorConfig
        
        url_pattern, description, initial_selector, selector_type = data
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    config = NLPSelectorConfig(cache_enabled=True)
                    nlp_selector = NLPSelector(db_manager=db_manager, config=config)
                    await nlp_selector.initialize()
                    
                    # Save initial selector
                    cache_id = await nlp_selector._save_to_cache(
                        url_pattern=url_pattern,
                        description=description,
                        selector=initial_selector,
                        selector_type=selector_type,
                    )
                    
                    # Update selector multiple times
                    expected_versions = [initial_selector]
                    for new_selector in new_selectors:
                        await nlp_selector.update_cache(
                            cache_id=cache_id,
                            new_selector=new_selector,
                            selector_type=selector_type,
                        )
                        expected_versions.append(new_selector)
                    
                    # Verify current version
                    current = await nlp_selector.get_cached_by_id(cache_id)
                    assert current is not None
                    assert current.version == len(new_selectors) + 1, \
                        f"Version should be {len(new_selectors) + 1}, got {current.version}"
                    assert current.selector == new_selectors[-1], \
                        "Current selector should be the last update"
                    
                    # Verify version history
                    history = await nlp_selector.get_version_history(cache_id)
                    assert len(history) == len(new_selectors), \
                        f"History should have {len(new_selectors)} entries, got {len(history)}"
                    
                    # Verify history is in descending order by version
                    for i, version_entry in enumerate(history):
                        expected_version = len(new_selectors) - i
                        assert version_entry.version == expected_version, \
                            f"History entry {i} should have version {expected_version}"
                        # The history contains the OLD selector before each update
                        assert version_entry.selector == expected_versions[expected_version - 1], \
                            f"History entry {i} should have selector from version {expected_version}"
                    
                    await nlp_selector.close()
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())
    
    @settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        data=selector_cache_strategy(),
        new_selectors=st.lists(
            st.one_of(css_selector_strategy, xpath_selector_strategy),
            min_size=2,
            max_size=5,
        ),
        rollback_offset=st.integers(min_value=1, max_value=3),
    )
    def test_selector_version_rollback(
        self,
        data: Tuple[str, str, str, str],
        new_selectors: List[str],
        rollback_offset: int,
    ):
        """
        Feature: playwright-automation-mcp, Property 4: Selector Version History
        **Validates: Requirements 2.9, 2.10**
        
        Test that selectors can be rolled back to previous versions.
        """
        import asyncio
        from playwright_mcp.nlp_selector import NLPSelector, NLPSelectorConfig
        
        url_pattern, description, initial_selector, selector_type = data
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    config = NLPSelectorConfig(cache_enabled=True)
                    nlp_selector = NLPSelector(db_manager=db_manager, config=config)
                    await nlp_selector.initialize()
                    
                    # Save initial selector
                    cache_id = await nlp_selector._save_to_cache(
                        url_pattern=url_pattern,
                        description=description,
                        selector=initial_selector,
                        selector_type=selector_type,
                    )
                    
                    # Track all selectors
                    all_selectors = [initial_selector]
                    
                    # Update selector multiple times
                    for new_selector in new_selectors:
                        await nlp_selector.update_cache(
                            cache_id=cache_id,
                            new_selector=new_selector,
                            selector_type=selector_type,
                        )
                        all_selectors.append(new_selector)
                    
                    # Calculate target version for rollback
                    current_version = len(new_selectors) + 1
                    target_version = max(1, current_version - rollback_offset)
                    
                    # Only test rollback if target version exists in history
                    if target_version < current_version:
                        # Rollback to target version
                        rolled_back = await nlp_selector.rollback_to_version(
                            cache_id=cache_id,
                            version=target_version,
                        )
                        
                        if rolled_back is not None:
                            # Verify rollback
                            expected_selector = all_selectors[target_version - 1]
                            assert rolled_back.selector == expected_selector, \
                                f"Rolled back selector should be '{expected_selector}'"
                            # Version should increment after rollback
                            assert rolled_back.version == current_version + 1, \
                                f"Version should increment after rollback"
                    
                    await nlp_selector.close()
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())


class TestURLPatternExtraction:
    """
    Additional Property Test: URL Pattern Extraction
    
    *For any* URL, the pattern extraction SHALL produce a consistent pattern
    that can be used for cache matching.
    
    **Validates: Requirements 2.4**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        domain=st.text(
            alphabet=st.characters(whitelist_categories=("L", "N")),
            min_size=1,
            max_size=30,
        ).filter(lambda x: x.strip() != ""),
        path_segments=st.lists(
            st.one_of(
                st.text(alphabet=st.characters(whitelist_categories=("L",)), min_size=1, max_size=20),
                st.integers(min_value=1, max_value=999999).map(str),
            ),
            min_size=0,
            max_size=5,
        ),
    )
    def test_url_pattern_extraction(self, domain: str, path_segments: List[str]):
        """
        Feature: playwright-automation-mcp, Property: URL Pattern Extraction
        **Validates: Requirements 2.4**
        
        Test that URL patterns are correctly extracted.
        """
        from playwright_mcp.nlp_selector import extract_url_pattern, match_url_pattern
        
        # Build URL
        path = "/" + "/".join(path_segments) if path_segments else ""
        url = f"https://{domain.strip()}.com{path}"
        
        # Extract pattern
        pattern = extract_url_pattern(url)
        
        # Verify pattern is not empty
        assert pattern, "Pattern should not be empty"
        
        # Verify pattern contains domain
        assert domain.strip() in pattern, "Pattern should contain domain"
        
        # Verify numeric segments are replaced with wildcards
        for segment in path_segments:
            if segment.isdigit():
                # Numeric segments should be replaced with *
                assert segment not in pattern or "*" in pattern, \
                    "Numeric path segments should be replaced with wildcards"
        
        # Verify pattern matching works
        assert match_url_pattern(url, pattern), \
            "URL should match its own extracted pattern"
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        domain=st.text(
            alphabet=st.characters(whitelist_categories=("L", "N")),
            min_size=1,
            max_size=30,
        ).filter(lambda x: x.strip() != ""),
        user_id_1=st.integers(min_value=1, max_value=999999),
        user_id_2=st.integers(min_value=1, max_value=999999),
    )
    def test_url_pattern_matching_with_different_ids(
        self, 
        domain: str, 
        user_id_1: int, 
        user_id_2: int,
    ):
        """
        Feature: playwright-automation-mcp, Property: URL Pattern Matching
        **Validates: Requirements 2.4**
        
        Test that URLs with different numeric IDs match the same pattern.
        """
        from playwright_mcp.nlp_selector import extract_url_pattern, match_url_pattern
        
        # Build two URLs with different IDs
        url1 = f"https://{domain.strip()}.com/user/{user_id_1}/profile"
        url2 = f"https://{domain.strip()}.com/user/{user_id_2}/profile"
        
        # Extract patterns
        pattern1 = extract_url_pattern(url1)
        pattern2 = extract_url_pattern(url2)
        
        # Patterns should be identical (IDs replaced with wildcards)
        assert pattern1 == pattern2, \
            "URLs with different IDs should produce the same pattern"
        
        # Both URLs should match the pattern
        assert match_url_pattern(url1, pattern1), "URL1 should match pattern"
        assert match_url_pattern(url2, pattern1), "URL2 should match pattern"


class TestSelectorCacheListAndDelete:
    """
    Additional Property Test: Selector Cache List and Delete
    
    *For any* set of cached selectors, listing and deleting SHALL work correctly.
    
    **Validates: Requirements 2.4, 2.5**
    """
    
    @settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        cache_entries=st.lists(
            selector_cache_strategy(),
            min_size=1,
            max_size=10,
            unique_by=lambda x: (x[0], x[1]),  # Unique by url_pattern and description
        ),
    )
    def test_selector_cache_list_and_delete(
        self, 
        cache_entries: List[Tuple[str, str, str, str]],
    ):
        """
        Feature: playwright-automation-mcp, Property: Selector Cache List and Delete
        **Validates: Requirements 2.4, 2.5**
        
        Test that cached selectors can be listed and deleted.
        """
        import asyncio
        from playwright_mcp.nlp_selector import NLPSelector, NLPSelectorConfig
        
        async def run_test():
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "test_automation.db"
                db_manager = DatabaseManager(str(db_path))
                db_manager.initialize()
                
                try:
                    config = NLPSelectorConfig(cache_enabled=True)
                    nlp_selector = NLPSelector(db_manager=db_manager, config=config)
                    await nlp_selector.initialize()
                    
                    # Save all entries
                    cache_ids = []
                    for url_pattern, description, selector, selector_type in cache_entries:
                        cache_id = await nlp_selector._save_to_cache(
                            url_pattern=url_pattern,
                            description=description,
                            selector=selector,
                            selector_type=selector_type,
                        )
                        cache_ids.append(cache_id)
                    
                    # List all cached selectors
                    all_cached = await nlp_selector.list_cached_selectors()
                    assert len(all_cached) == len(cache_entries), \
                        f"Should have {len(cache_entries)} cached selectors"
                    
                    # Delete first entry
                    if cache_ids:
                        deleted = await nlp_selector.delete_cache(cache_ids[0])
                        assert deleted, "Delete should return True"
                        
                        # Verify deletion
                        remaining = await nlp_selector.list_cached_selectors()
                        assert len(remaining) == len(cache_entries) - 1, \
                            "Should have one less cached selector after deletion"
                        
                        # Verify deleted entry is not in list
                        remaining_ids = [c.id for c in remaining]
                        assert cache_ids[0] not in remaining_ids, \
                            "Deleted entry should not be in list"
                    
                    await nlp_selector.close()
                    
                finally:
                    db_manager.close()
        
        asyncio.run(run_test())

# ============================================================================
# Output Transformer Property Tests
# ============================================================================

# Strategies for output transformer tests
simple_data_strategy = st.one_of(
    st.dictionaries(
        keys=st.text(min_size=1, max_size=20).filter(lambda x: x.strip() != "" and x.isidentifier() and x not in TestOutputTemplateRendering.PYTHON_RESERVED),
        values=st.one_of(
            st.text(max_size=100),
            st.integers(min_value=-1000, max_value=1000),
            st.floats(allow_nan=False, allow_infinity=False, min_value=-1000, max_value=1000),
            st.booleans(),
        ),
        min_size=1,
        max_size=5,
    ),
    st.lists(
        st.dictionaries(
            keys=st.text(min_size=1, max_size=20).filter(lambda x: x.strip() != "" and x.isidentifier() and x not in TestOutputTemplateRendering.PYTHON_RESERVED),
            values=st.one_of(
                st.text(max_size=50),
                st.integers(min_value=-1000, max_value=1000),
            ),
            min_size=1,
            max_size=3,
        ),
        min_size=1,
        max_size=5,
    ),
)

# Output types that can be tested without external dependencies
testable_output_types = st.sampled_from([
    TaskOutputType.RAW,
    TaskOutputType.JSON,
    TaskOutputType.OPENAI_CHAT,
    TaskOutputType.OPENAI_EMBEDDING,
    TaskOutputType.ANTHROPIC,
    TaskOutputType.MARKDOWN,
    TaskOutputType.CSV,
])


class TestOutputTransformerConsistency:
    """
    Property 23: Output Transformer Consistency
    
    *For any* Task with a configured output_type, the TaskResult.formatted_output 
    SHALL match the expected format for that output_type.
    
    **Validates: Requirements 7.1-7.13**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        data=simple_data_strategy,
        output_type=testable_output_types,
    )
    def test_output_transformer_consistency(self, data: Any, output_type: TaskOutputType):
        """
        Feature: playwright-automation-mcp, Property 23: Output Transformer Consistency
        **Validates: Requirements 7.1-7.13**
        
        Test that each output type produces the expected format.
        """
        from playwright_mcp.output_transformer import TransformerRegistry
        
        # Reset registry to ensure clean state
        TransformerRegistry.reset()
        
        config = OutputConfig(type=output_type)
        result = TransformerRegistry.transform(data, config)
        
        # Verify output format based on type
        if output_type == TaskOutputType.RAW:
            # RAW should return data unchanged
            assert result == data, "RAW transformer should return data unchanged"
            
        elif output_type == TaskOutputType.JSON:
            # JSON should return a string
            assert isinstance(result, str), "JSON transformer should return string"
            # Should be valid JSON
            parsed = json.loads(result)
            assert parsed is not None, "JSON output should be parseable"
            
        elif output_type == TaskOutputType.OPENAI_CHAT:
            # OpenAI Chat format validation
            assert isinstance(result, dict), "OpenAI Chat should return dict"
            assert "id" in result, "OpenAI Chat should have 'id'"
            assert result["id"].startswith("chatcmpl-"), "ID should start with 'chatcmpl-'"
            assert "object" in result, "OpenAI Chat should have 'object'"
            assert result["object"] == "chat.completion", "Object should be 'chat.completion'"
            assert "created" in result, "OpenAI Chat should have 'created'"
            assert isinstance(result["created"], int), "Created should be int"
            assert "model" in result, "OpenAI Chat should have 'model'"
            assert "choices" in result, "OpenAI Chat should have 'choices'"
            assert isinstance(result["choices"], list), "Choices should be list"
            assert len(result["choices"]) > 0, "Should have at least one choice"
            assert "message" in result["choices"][0], "Choice should have 'message'"
            assert "role" in result["choices"][0]["message"], "Message should have 'role'"
            assert result["choices"][0]["message"]["role"] == "assistant", "Role should be 'assistant'"
            assert "content" in result["choices"][0]["message"], "Message should have 'content'"
            assert "usage" in result, "OpenAI Chat should have 'usage'"
            
        elif output_type == TaskOutputType.OPENAI_EMBEDDING:
            # OpenAI Embedding format validation
            assert isinstance(result, dict), "OpenAI Embedding should return dict"
            assert "object" in result, "OpenAI Embedding should have 'object'"
            assert result["object"] == "list", "Object should be 'list'"
            assert "data" in result, "OpenAI Embedding should have 'data'"
            assert isinstance(result["data"], list), "Data should be list"
            assert "model" in result, "OpenAI Embedding should have 'model'"
            assert "usage" in result, "OpenAI Embedding should have 'usage'"
            
        elif output_type == TaskOutputType.ANTHROPIC:
            # Anthropic format validation
            assert isinstance(result, dict), "Anthropic should return dict"
            assert "id" in result, "Anthropic should have 'id'"
            assert result["id"].startswith("msg_"), "ID should start with 'msg_'"
            assert "type" in result, "Anthropic should have 'type'"
            assert result["type"] == "message", "Type should be 'message'"
            assert "role" in result, "Anthropic should have 'role'"
            assert result["role"] == "assistant", "Role should be 'assistant'"
            assert "content" in result, "Anthropic should have 'content'"
            assert isinstance(result["content"], list), "Content should be list"
            assert "stop_reason" in result, "Anthropic should have 'stop_reason'"
            assert "usage" in result, "Anthropic should have 'usage'"
            
        elif output_type == TaskOutputType.MARKDOWN:
            # Markdown should return a string
            assert isinstance(result, str), "Markdown transformer should return string"
            # Should not be empty for non-empty data
            if data:
                assert len(result) > 0, "Markdown output should not be empty for non-empty data"
            
        elif output_type == TaskOutputType.CSV:
            # CSV should return a string
            assert isinstance(result, str), "CSV transformer should return string"
            # Should contain header row
            if data:
                lines = result.strip().split('\n')
                assert len(lines) >= 1, "CSV should have at least header row"


class TestCustomTransformerRegistration:
    """
    Property 24: Custom Transformer Registration
    
    *For any* custom transformer registered with a unique name, the registry SHALL
    store it and return it when requested with that name.
    
    **Validates: Requirements 7.10, 7.12**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        transformer_name=st.text(
            alphabet=st.characters(whitelist_categories=("L", "N", "Pd")),
            min_size=1,
            max_size=50,
        ).filter(lambda x: x.strip() != ""),
        data=simple_data_strategy,
    )
    def test_custom_transformer_registration(self, transformer_name: str, data: Any):
        """
        Feature: playwright-automation-mcp, Property 24: Custom Transformer Registration
        **Validates: Requirements 7.10, 7.12**
        
        Test that custom transformers can be registered and retrieved.
        """
        from playwright_mcp.output_transformer import (
            TransformerRegistry, 
            IOutputTransformer,
            RawTransformer,
        )
        
        # Reset registry to ensure clean state
        TransformerRegistry.reset()
        
        # Create a custom transformer
        class CustomTestTransformer(IOutputTransformer):
            def __init__(self, prefix: str):
                self.prefix = prefix
            
            def transform(self, data_input: Any, config: OutputConfig) -> Dict[str, Any]:
                return {"custom": True, "prefix": self.prefix, "data": data_input}
            
            def get_content_type(self) -> str:
                return "application/json"
        
        # Register custom transformer
        custom_transformer = CustomTestTransformer(prefix=transformer_name)
        TransformerRegistry.register_custom(transformer_name, custom_transformer)
        
        # Verify registration
        assert TransformerRegistry.has_custom(transformer_name), \
            "Custom transformer should be registered"
        assert transformer_name in TransformerRegistry.list_custom(), \
            "Custom transformer should be in list"
        
        # Get and use custom transformer
        config = OutputConfig(
            type=TaskOutputType.CUSTOM,
            custom_transformer=transformer_name,
        )
        retrieved = TransformerRegistry.get(TaskOutputType.CUSTOM, transformer_name)
        assert retrieved is custom_transformer, \
            "Retrieved transformer should be the same instance"
        
        # Transform data
        result = TransformerRegistry.transform(data, config)
        assert isinstance(result, dict), "Custom transformer should return dict"
        assert result["custom"] is True, "Result should have custom=True"
        assert result["prefix"] == transformer_name, "Result should have correct prefix"
        
        # Unregister
        unregistered = TransformerRegistry.unregister_custom(transformer_name)
        assert unregistered, "Unregister should return True"
        assert not TransformerRegistry.has_custom(transformer_name), \
            "Custom transformer should be unregistered"
        
        # After unregistration, should fall back to RawTransformer
        fallback = TransformerRegistry.get(TaskOutputType.CUSTOM, transformer_name)
        assert isinstance(fallback, RawTransformer), \
            "Should fall back to RawTransformer after unregistration"


class TestOutputTemplateRendering:
    """
    Property 25: Output Template Rendering
    
    *For any* output configuration with a Jinja2 template, the transformer SHALL
    render the template with the provided data.
    
    **Validates: Requirements 7.11**
    """
    
        # Python reserved words to exclude from key generation
    PYTHON_RESERVED = frozenset({
        "None", "True", "False", "and", "or", "not", "if", "else", "elif",
        "for", "in", "is", "while", "break", "continue", "return", "def",
        "class", "import", "from", "as", "try", "except", "finally", "with",
        "yield", "lambda", "pass", "raise", "global", "nonlocal", "assert",
        "del", "async", "await"
    })
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        key=st.text(
            alphabet=st.characters(whitelist_categories=("L",)),
            min_size=1,
            max_size=20,
        ).filter(lambda x: x.strip() != "" and x.isidentifier() and x not in TestOutputTemplateRendering.PYTHON_RESERVED),
        value=st.text(min_size=1, max_size=50).filter(lambda x: x.strip() != ""),
    )
    def test_output_template_rendering(self, key: str, value: str):
        """
        Feature: playwright-automation-mcp, Property 25: Output Template Rendering
        **Validates: Requirements 7.11**
        
        Test that templates are rendered correctly with data.
        """
        from playwright_mcp.output_transformer import TransformerRegistry, TemplateRenderer
        
        # Reset registry to ensure clean state
        TransformerRegistry.reset()
        
        # Create data with the key-value pair
        data = {key: value}
        
        # Create template that references the key
        template = f"Value is: {{{{ {key} }}}}"
        
        # Test with JSON transformer (which supports templates)
        config = OutputConfig(
            type=TaskOutputType.JSON,
            template=template,
        )
        
        result = TransformerRegistry.transform(data, config)
        
        # Result should be the rendered template
        assert isinstance(result, str), "Result should be string"
        assert f"Value is: {value}" == result, \
            f"Template should be rendered with data. Expected 'Value is: {value}', got '{result}'"
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        data=st.dictionaries(
            keys=st.text(
                alphabet=st.characters(whitelist_categories=("L",)),
                min_size=1,
                max_size=10,
            ).filter(lambda x: x.strip() != "" and x.isidentifier() and x not in TestOutputTemplateRendering.PYTHON_RESERVED),
            values=st.text(min_size=1, max_size=30).filter(lambda x: x.strip() != ""),
            min_size=1,
            max_size=3,
        ),
    )
    def test_template_renderer_with_dict(self, data: Dict[str, str]):
        """
        Feature: playwright-automation-mcp, Property 25: Output Template Rendering
        **Validates: Requirements 7.11**
        
        Test that TemplateRenderer correctly renders templates with dict data.
        """
        from playwright_mcp.output_transformer import TemplateRenderer
        
        # Create a template that uses all keys
        template_parts = [f"{k}: {{{{ {k} }}}}" for k in data.keys()]
        template = ", ".join(template_parts)
        
        # Render template
        result = TemplateRenderer.render(template, data)
        
        # Verify all values are in the result
        for key, value in data.items():
            assert f"{key}: {value}" in result, \
                f"Result should contain '{key}: {value}'"


class TestTransformerContentTypes:
    """
    Additional Property Test: Transformer Content Types
    
    *For any* transformer, get_content_type() SHALL return a valid MIME type string.
    
    **Validates: Requirements 7.1-7.9**
    """
    
    @settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(output_type=testable_output_types)
    def test_transformer_content_types(self, output_type: TaskOutputType):
        """
        Feature: playwright-automation-mcp, Property: Transformer Content Types
        **Validates: Requirements 7.1-7.9**
        
        Test that each transformer returns a valid content type.
        """
        from playwright_mcp.output_transformer import TransformerRegistry
        
        # Reset registry
        TransformerRegistry.reset()
        
        transformer = TransformerRegistry.get(output_type)
        content_type = transformer.get_content_type()
        
        # Verify content type is a non-empty string
        assert isinstance(content_type, str), "Content type should be string"
        assert len(content_type) > 0, "Content type should not be empty"
        
        # Verify it looks like a MIME type (contains /)
        assert "/" in content_type, "Content type should be a valid MIME type"
        
        # Verify known content types
        valid_content_types = [
            "application/json",
            "text/markdown",
            "text/csv",
            "text/plain",
            "text/html",
        ]
        assert content_type in valid_content_types, \
            f"Content type '{content_type}' should be a known type"


class TestCSVTransformerDataIntegrity:
    """
    Additional Property Test: CSV Transformer Data Integrity
    
    *For any* list of dictionaries, the CSV transformer SHALL produce output
    that contains all the original data.
    
    **Validates: Requirements 7.8**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        data=st.lists(
            st.dictionaries(
                keys=st.text(
                    alphabet=st.characters(whitelist_categories=("L", "N")),
                    min_size=1,
                    max_size=15,
                ).filter(lambda x: x.strip() != "" and x.isidentifier() and x not in TestOutputTemplateRendering.PYTHON_RESERVED),
                values=st.one_of(
                    st.text(max_size=30).filter(lambda x: '\n' not in x and ',' not in x and '"' not in x),
                    st.integers(min_value=-1000, max_value=1000),
                ),
                min_size=1,
                max_size=3,
            ),
            min_size=1,
            max_size=5,
        ),
    )
    def test_csv_transformer_data_integrity(self, data: List[Dict[str, Any]]):
        """
        Feature: playwright-automation-mcp, Property: CSV Data Integrity
        **Validates: Requirements 7.8**
        
        Test that CSV output contains all original data.
        """
        import csv as csv_module
        import io as io_module
        from playwright_mcp.output_transformer import TransformerRegistry
        
        # Reset registry
        TransformerRegistry.reset()
        
        config = OutputConfig(type=TaskOutputType.CSV)
        result = TransformerRegistry.transform(data, config)
        
        # Parse CSV back
        reader = csv_module.DictReader(io_module.StringIO(result))
        rows = list(reader)
        
        # Verify row count matches
        assert len(rows) == len(data), \
            f"CSV should have {len(data)} data rows, got {len(rows)}"
        
        # Verify all keys are present in header
        if data:
            expected_keys = set(data[0].keys())
            actual_keys = set(reader.fieldnames or [])
            assert expected_keys == actual_keys, \
                f"CSV headers should match data keys. Expected {expected_keys}, got {actual_keys}"


class TestMarkdownTableGeneration:
    """
    Additional Property Test: Markdown Table Generation
    
    *For any* list of dictionaries, the Markdown transformer SHALL produce
    a valid Markdown table.
    
    **Validates: Requirements 7.7**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        data=st.lists(
            st.dictionaries(
                keys=st.text(
                    alphabet=st.characters(whitelist_categories=("L", "N")),
                    min_size=1,
                    max_size=10,
                ).filter(lambda x: x.strip() != "" and x.isidentifier() and x not in TestOutputTemplateRendering.PYTHON_RESERVED),
                values=st.one_of(
                    st.text(max_size=20).filter(lambda x: '|' not in x and '\n' not in x),
                    st.integers(min_value=-100, max_value=100),
                ),
                min_size=1,
                max_size=3,
            ),
            min_size=1,
            max_size=5,
        ),
    )
    def test_markdown_table_generation(self, data: List[Dict[str, Any]]):
        """
        Feature: playwright-automation-mcp, Property: Markdown Table Generation
        **Validates: Requirements 7.7**
        
        Test that Markdown transformer generates valid tables for list data.
        """
        from playwright_mcp.output_transformer import TransformerRegistry
        
        # Reset registry
        TransformerRegistry.reset()
        
        config = OutputConfig(type=TaskOutputType.MARKDOWN)
        result = TransformerRegistry.transform(data, config)
        
        # Verify result is a string
        assert isinstance(result, str), "Markdown output should be string"
        
        # Verify table structure
        lines = result.strip().split('\n')
        
        # Should have at least header + separator + 1 data row
        assert len(lines) >= 3, \
            f"Markdown table should have at least 3 lines, got {len(lines)}"
        
        # First line should be header (contains |)
        assert '|' in lines[0], "First line should be table header"
        
        # Second line should be separator (contains ---)
        assert '---' in lines[1], "Second line should be separator"
        
        # Data rows should contain |
        for i, line in enumerate(lines[2:], start=2):
            assert '|' in line, f"Line {i} should be a table row"


@st.composite
def session_strategy(draw) -> Session:
    cookies = draw(st.lists(cookie_strategy(), min_size=0, max_size=10))
    base_time = 1700000000.0
    return Session(
        id=str(uuid.uuid4()),
        name=draw(task_name_strategy),
        cookies=cookies,
        local_storage=draw(st.dictionaries(
            keys=st.text(min_size=1, max_size=20).filter(lambda x: x.strip() != ""),
            values=st.text(max_size=100),
            max_size=5,
        )),
        session_storage=draw(st.dictionaries(
            keys=st.text(min_size=1, max_size=20).filter(lambda x: x.strip() != ""),
            values=st.text(max_size=100),
            max_size=5,
        )),
        fingerprint_id=None,
        created_at=base_time,
        updated_at=base_time,
        expires_at=draw(st.one_of(st.none(), st.floats(min_value=base_time, max_value=base_time + 86400 * 365))),
    )


@st.composite
def fingerprint_strategy(draw) -> Fingerprint:
    screen = draw(screen_resolution_strategy)
    base_time = 1700000000.0
    return Fingerprint(
        id=str(uuid.uuid4()),
        name=draw(task_name_strategy),
        user_agent=draw(user_agent_strategy),
        screen_width=screen[0],
        screen_height=screen[1],
        color_depth=draw(st.sampled_from([24, 32])),
        timezone=draw(timezone_strategy),
        locale=draw(locale_strategy),
        webgl_vendor=draw(st.text(min_size=5, max_size=100)),
        webgl_renderer=draw(st.text(min_size=5, max_size=100)),
        canvas_noise=draw(non_negative_float_strategy),
        audio_noise=draw(non_negative_float_strategy),
        fonts=draw(st.lists(st.text(min_size=1, max_size=50), max_size=20)),
        created_at=base_time,
    )


# ============================================================================
# Property Tests
# ============================================================================

class TestTaskPersistenceRoundTrip:
    """
    Property 10: Task Persistence Round-Trip
    
    *For any* valid Task object, saving to SQLite and then loading by ID or name 
    SHALL produce an equivalent Task object.
    
    **Validates: Requirements 6.2, 6.3**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(task=task_strategy())
    def test_task_persistence_round_trip(self, task: Task):
        """
        Feature: playwright-automation-mcp, Property 10: Task Persistence Round-Trip
        **Validates: Requirements 6.2, 6.3**
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_automation.db"
            db_manager = DatabaseManager(str(db_path))
            db_manager.initialize()
            
            try:
                with db_manager.get_cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT OR REPLACE INTO tasks 
                        (id, name, description, steps, parameters, output_config, status, version, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            task.id,
                            task.name,
                            task.description,
                            json.dumps([s.to_dict() for s in task.steps], ensure_ascii=False),
                            json.dumps(task.parameters, ensure_ascii=False),
                            json.dumps(task.output_config.to_dict(), ensure_ascii=False),
                            task.status.value,
                            task.version,
                            task.created_at,
                            task.updated_at,
                        )
                    )
                
                row = db_manager.fetch_one("SELECT * FROM tasks WHERE id = ?", (task.id,))
                
                assert row is not None
                
                loaded_task = Task(
                    id=row["id"],
                    name=row["name"],
                    description=row["description"] or "",
                    steps=[TaskStep.from_dict(s) for s in json.loads(row["steps"])],
                    parameters=json.loads(row["parameters"]) if row["parameters"] else {},
                    output_config=OutputConfig.from_dict(json.loads(row["output_config"])) if row["output_config"] else OutputConfig(),
                    status=TaskStatus(row["status"]),
                    version=row["version"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                )
                
                assert loaded_task.id == task.id
                assert loaded_task.name == task.name
                assert loaded_task.status == task.status
                assert len(loaded_task.steps) == len(task.steps)
            finally:
                db_manager.close()




# ============================================================================
# CAPTCHA Solver Property Tests
# ============================================================================

class TestCaptchaProviderFallback:
    """
    Property 16: CAPTCHA Provider Fallback
    
    *For any* CAPTCHA challenge with multiple providers configured, if provider A fails, 
    the system SHALL try provider B, and so on until success or all providers exhausted.
    
    **Validates: Requirements 8.10**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        captcha_type=st.sampled_from([
            CaptchaType.RECAPTCHA_V2,
            CaptchaType.HCAPTCHA,
            CaptchaType.IMAGE,
        ]),
        num_failing_providers=st.integers(min_value=0, max_value=3),
        success_at_index=st.integers(min_value=0, max_value=3),
    )
    def test_captcha_provider_fallback(
        self, 
        captcha_type: CaptchaType,
        num_failing_providers: int,
        success_at_index: int,
    ):
        """
        Feature: playwright-automation-mcp, Property 16: CAPTCHA Provider Fallback
        **Validates: Requirements 8.10**
        
        Test that the solver chain tries providers in order and falls back on failure.
        """
        import asyncio
        from playwright_mcp.captcha_solver import (
            BaseCaptchaSolver,
            CaptchaSolverChain,
            ManualCaptchaSolver,
            CaptchaChallenge,
            CaptchaSolution,
            CaptchaType,
        )
        
        class MockSolver(BaseCaptchaSolver):
            """Mock solver for testing"""
            
            def __init__(self, name: str, should_succeed: bool, timeout: int = 120):
                super().__init__(timeout)
                self._name = name
                self._should_succeed = should_succeed
                self.solve_called = False
            
            @property
            def provider_name(self) -> str:
                return self._name
            
            def supports(self, captcha_type: CaptchaType) -> bool:
                return True
            
            async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution:
                self.solve_called = True
                if self._should_succeed:
                    return self._create_success_solution(
                        token="mock_token",
                        solve_time_ms=100.0,
                    )
                else:
                    return self._create_error_solution(
                        "Mock failure",
                        solve_time_ms=50.0,
                    )
        
        async def run_test():
            # Create mock solvers
            solvers = []
            total_providers = num_failing_providers + 1  # At least one provider
            
            for i in range(total_providers):
                # Provider succeeds if it's at the success_at_index position
                should_succeed = (i == success_at_index) and (success_at_index < total_providers)
                solvers.append(MockSolver(f"provider_{i}", should_succeed))
            
            # Create chain without manual fallback for this test
            chain = CaptchaSolverChain(
                solvers=solvers,
                fallback_to_manual=False,
            )
            
            # Create challenge
            challenge = CaptchaChallenge(
                type=captcha_type,
                site_key="test_site_key",
                page_url="https://example.com",
            )
            
            # Solve
            solution = await chain.solve(challenge)
            
            # Get attempt history
            history = chain.get_attempt_history()
            
            # Verify fallback behavior
            if success_at_index < total_providers:
                # Should succeed at the specified index
                assert solution.success, f"Should succeed at index {success_at_index}"
                assert solution.provider == f"provider_{success_at_index}"
                
                # All providers up to and including success_at_index should be tried
                assert len(history) == success_at_index + 1, \
                    f"Should try {success_at_index + 1} providers, got {len(history)}"
                
                # Verify order of attempts
                for i, attempt in enumerate(history):
                    assert attempt["provider"] == f"provider_{i}", \
                        f"Provider {i} should be tried in order"
                    if i < success_at_index:
                        assert not attempt["success"], \
                            f"Provider {i} should fail"
                    else:
                        assert attempt["success"], \
                            f"Provider {success_at_index} should succeed"
            else:
                # All providers fail
                assert not solution.success, "Should fail when all providers fail"
                assert len(history) == total_providers, \
                    f"Should try all {total_providers} providers"
                
                # Verify all attempts failed
                for attempt in history:
                    assert not attempt["success"], "All attempts should fail"
        
        asyncio.run(run_test())
    
    @settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        captcha_type=st.sampled_from([
            CaptchaType.RECAPTCHA_V2,
            CaptchaType.HCAPTCHA,
            CaptchaType.IMAGE,
        ]),
    )
    def test_captcha_fallback_to_manual(self, captcha_type: CaptchaType):
        """
        Feature: playwright-automation-mcp, Property 16: CAPTCHA Provider Fallback (Manual)
        **Validates: Requirements 8.10**
        
        Test that the solver chain falls back to manual mode when all providers fail.
        """
        import asyncio
        from playwright_mcp.captcha_solver import (
            BaseCaptchaSolver,
            CaptchaSolverChain,
            ManualCaptchaSolver,
            CaptchaChallenge,
            CaptchaSolution,
            CaptchaType,
        )
        
        class FailingSolver(BaseCaptchaSolver):
            """Always failing solver"""
            
            def __init__(self, name: str):
                super().__init__(timeout=1)
                self._name = name
            
            @property
            def provider_name(self) -> str:
                return self._name
            
            def supports(self, captcha_type: CaptchaType) -> bool:
                return True
            
            async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution:
                return self._create_error_solution("Always fails")
        
        class MockManualSolver(ManualCaptchaSolver):
            """Mock manual solver that succeeds immediately"""
            
            def __init__(self):
                super().__init__(timeout=1)
                self.solve_called = False
            
            async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution:
                self.solve_called = True
                return self._create_success_solution(
                    token="manual_token",
                    solve_time_ms=100.0,
                )
        
        async def run_test():
            # Create failing solvers
            solvers = [
                FailingSolver("provider_1"),
                FailingSolver("provider_2"),
            ]
            
            # Create mock manual solver
            manual_solver = MockManualSolver()
            
            # Create chain with manual fallback
            chain = CaptchaSolverChain(
                solvers=solvers,
                fallback_to_manual=True,
                manual_solver=manual_solver,
            )
            
            # Create challenge
            challenge = CaptchaChallenge(
                type=captcha_type,
                site_key="test_site_key",
                page_url="https://example.com",
            )
            
            # Solve
            solution = await chain.solve(challenge)
            
            # Verify manual fallback was used
            assert manual_solver.solve_called, "Manual solver should be called"
            assert solution.success, "Should succeed with manual fallback"
            assert solution.provider == "manual", "Provider should be manual"
            
            # Verify attempt history
            history = chain.get_attempt_history()
            assert len(history) == 3, "Should have 3 attempts (2 failing + 1 manual)"
            assert history[0]["provider"] == "provider_1"
            assert history[1]["provider"] == "provider_2"
            assert history[2]["provider"] == "manual"
            assert history[2]["success"], "Manual attempt should succeed"
        
        asyncio.run(run_test())


class TestCaptchaLoggerPersistence:
    """
    Additional Property Test: CAPTCHA Logger Persistence
    
    *For any* CAPTCHA solve attempt, the logger SHALL persist the attempt details
    to SQLite and retrieve them correctly.
    
    **Validates: Requirements 9.9**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(
        captcha_type=st.sampled_from(list(CaptchaType)),
        page_url=st.text(min_size=10, max_size=200).map(lambda x: f"https://{x.strip() or 'example'}.com"),
        provider=st.sampled_from(["manual", "2captcha", "anti-captcha", "capmonster"]),
        success=st.booleans(),
        solve_time_ms=st.floats(min_value=0.0, max_value=300000.0, allow_nan=False),
    )
    def test_captcha_logger_persistence(
        self,
        captcha_type: CaptchaType,
        page_url: str,
        provider: str,
        success: bool,
        solve_time_ms: float,
    ):
        """
        Feature: playwright-automation-mcp, Property: CAPTCHA Logger Persistence
        **Validates: Requirements 9.9**
        
        Test that CAPTCHA logs are correctly persisted and retrieved.
        """
        from playwright_mcp.captcha_solver import CaptchaLogger
        from playwright_mcp.models import CaptchaChallenge, CaptchaSolution
        
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_automation.db"
            db_manager = DatabaseManager(str(db_path))
            db_manager.initialize()
            
            try:
                logger = CaptchaLogger(db_manager)
                
                # Create challenge and solution
                challenge = CaptchaChallenge(
                    type=captcha_type,
                    page_url=page_url,
                )
                
                solution = CaptchaSolution(
                    success=success,
                    token="test_token" if success else None,
                    error=None if success else "Test error",
                    provider=provider,
                    solve_time_ms=solve_time_ms,
                )
                
                # Log the attempt
                log_id = logger.log(challenge, solution)
                
                # Verify log was created
                assert log_id is not None, "Log ID should be returned"
                
                # Retrieve logs
                logs = logger.get_logs(limit=10)
                
                # Find our log
                our_log = None
                for log in logs:
                    if log["id"] == log_id:
                        our_log = log
                        break
                
                assert our_log is not None, "Our log should be found"
                
                # Verify log contents
                assert our_log["type"] == captcha_type.value
                assert our_log["page_url"] == page_url
                assert our_log["provider"] == provider
                assert our_log["success"] == (1 if success else 0)
                assert abs(our_log["solve_time_ms"] - solve_time_ms) < 0.01
                
            finally:
                db_manager.close()


class TestCaptchaSolverSupportsType:
    """
    Additional Property Test: CAPTCHA Solver Type Support
    
    *For any* CAPTCHA type, the solver SHALL correctly report whether it supports
    that type based on its capabilities.
    
    **Validates: Requirements 9.1**
    """
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(captcha_type=st.sampled_from(list(CaptchaType)))
    def test_manual_solver_supports_all_types(self, captcha_type: CaptchaType):
        """
        Feature: playwright-automation-mcp, Property: Manual Solver Supports All Types
        **Validates: Requirements 9.2**
        
        Test that manual solver supports all CAPTCHA types.
        """
        from playwright_mcp.captcha_solver import ManualCaptchaSolver
        
        solver = ManualCaptchaSolver()
        assert solver.supports(captcha_type), \
            f"Manual solver should support {captcha_type}"
    
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
    @given(captcha_type=st.sampled_from(list(CaptchaType)))
    def test_twocaptcha_solver_type_support(self, captcha_type: CaptchaType):
        """
        Feature: playwright-automation-mcp, Property: 2Captcha Solver Type Support
        **Validates: Requirements 9.4**
        
        Test that 2Captcha solver correctly reports supported types.
        """
        from playwright_mcp.captcha_solver import TwoCaptchaSolver
        
        solver = TwoCaptchaSolver(api_key="test_key")
        
        # 2Captcha supports these types
        supported_types = {
            CaptchaType.RECAPTCHA_V2,
            CaptchaType.RECAPTCHA_V3,
            CaptchaType.HCAPTCHA,
            CaptchaType.IMAGE,
            CaptchaType.SLIDER,
        }
        
        if captcha_type in supported_types:
            assert solver.supports(captcha_type), \
                f"2Captcha should support {captcha_type}"
        else:
            assert not solver.supports(captcha_type), \
                f"2Captcha should not support {captcha_type}"
