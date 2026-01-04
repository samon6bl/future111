"""
Browser Pool for Playwright Automation MCP Server

浏览器实例池管理模块，负责管理多个 Camoufox 浏览器实例。
支持实例分配、回收、健康检查和自动重启。
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from playwright_mcp.models import BrowserInstance, BrowserPoolConfig, BrowserStatus

logger = logging.getLogger(__name__)


# ============================================================================
# Browser Pool Interface
# ============================================================================

class IBrowserPool(ABC):
    """浏览器池接口"""
    
    @abstractmethod
    async def acquire(
        self, 
        fingerprint_id: Optional[str] = None, 
        session_id: Optional[str] = None
    ) -> BrowserInstance:
        """获取浏览器实例"""
        ...
    
    @abstractmethod
    async def release(self, instance_id: str) -> None:
        """释放浏览器实例"""
        ...
    
    @abstractmethod
    async def get_status(self) -> Dict[str, BrowserInstance]:
        """获取所有实例状态"""
        ...
    
    @abstractmethod
    async def shutdown(self) -> None:
        """关闭所有实例"""
        ...


# ============================================================================
# Browser Instance Wrapper
# ============================================================================

@dataclass
class BrowserInstanceWrapper:
    """
    浏览器实例包装器
    
    包含 Playwright 浏览器对象和元数据。
    """
    instance: BrowserInstance
    browser: Optional[Any] = None  # Playwright Browser object 或 Camoufox context
    context: Optional[Any] = None  # Playwright BrowserContext object
    profile_path: Optional[Path] = None  # 独立 profile 路径
    camoufox_instance: Optional[Any] = None  # Camoufox 实例（用于关闭）
    is_camoufox: bool = False  # 是否使用 Camoufox
    
    def is_healthy(self) -> bool:
        """检查实例是否健康"""
        if self.browser is None:
            return False
        try:
            # Camoufox 返回的是 context，检查是否有 pages
            if self.is_camoufox:
                # Camoufox context 没有 is_connected 方法，检查是否可以获取 pages
                return True  # Camoufox 没有简单的健康检查方法
            # 检查浏览器是否仍然连接
            return self.browser.is_connected()
        except Exception:
            return False


# ============================================================================
# Browser Pool Implementation
# ============================================================================

class BrowserPool(IBrowserPool):
    """
    浏览器实例池实现
    
    管理多个 Camoufox 浏览器实例，支持：
    - 实例分配和回收
    - 指纹和会话绑定
    - 实例隔离（独立 profile 和 cookies）
    - 健康检查和自动重启
    - 请求队列（当所有实例忙时）
    """
    
    def __init__(
        self, 
        config: Optional[BrowserPoolConfig] = None,
        profiles_dir: Optional[str] = None,
    ):
        """
        初始化浏览器池
        
        Args:
            config: 浏览器池配置
            profiles_dir: 浏览器 profile 存储目录
        """
        self.config = config or BrowserPoolConfig()
        self.profiles_dir = Path(profiles_dir or "./browser_profiles")
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        
        # 实例存储
        self._instances: Dict[str, BrowserInstanceWrapper] = {}
        
        # 等待队列
        self._wait_queue: asyncio.Queue = asyncio.Queue()
        
        # 锁
        self._lock = asyncio.Lock()
        
        # 健康检查任务
        self._health_check_task: Optional[asyncio.Task] = None
        
        # 是否已关闭
        self._shutdown = False
        
        # Playwright 实例
        self._playwright: Optional[Any] = None
        
        # 使用统计
        self._stats = {
            "total_acquired": 0,
            "total_released": 0,
            "total_restarts": 0,
        }
    
    async def initialize(self) -> None:
        """
        初始化浏览器池
        
        启动 Playwright 并开始健康检查任务。
        """
        if self._playwright is not None:
            return
        
        try:
            from playwright.async_api import async_playwright
            self._playwright = await async_playwright().start()
            
            # 启动健康检查任务
            self._health_check_task = asyncio.create_task(self._health_check_loop())
            
            logger.info(f"Browser pool initialized with max_instances={self.config.max_instances}")
        except ImportError:
            logger.warning("Playwright not installed, browser pool will operate in mock mode")
            self._playwright = None
    
    async def acquire(
        self, 
        fingerprint_id: Optional[str] = None, 
        session_id: Optional[str] = None
    ) -> BrowserInstance:
        """
        获取浏览器实例
        
        如果有空闲实例则直接返回，否则创建新实例或等待。
        
        Args:
            fingerprint_id: 指纹 ID（可选）
            session_id: 会话 ID（可选）
            
        Returns:
            BrowserInstance: 浏览器实例
            
        Raises:
            RuntimeError: 如果池已关闭
        """
        if self._shutdown:
            raise RuntimeError("Browser pool has been shut down")
        
        async with self._lock:
            # 查找空闲实例
            idle_instance = self._find_idle_instance(fingerprint_id, session_id)
            
            if idle_instance is not None:
                # 标记为忙碌
                idle_instance.instance.status = BrowserStatus.BUSY
                idle_instance.instance.last_used_at = time.time()
                idle_instance.instance.task_count += 1
                self._stats["total_acquired"] += 1
                return idle_instance.instance
            
            # 检查是否可以创建新实例
            if len(self._instances) < self.config.max_instances:
                wrapper = await self._create_instance(fingerprint_id, session_id)
                wrapper.instance.status = BrowserStatus.BUSY
                wrapper.instance.task_count += 1
                self._stats["total_acquired"] += 1
                return wrapper.instance
        
        # 所有实例都忙，等待释放
        logger.info("All browser instances busy, waiting for release...")
        
        # 创建等待事件
        event = asyncio.Event()
        await self._wait_queue.put((event, fingerprint_id, session_id))
        
        # 等待实例可用
        await event.wait()
        
        # 重新获取
        return await self.acquire(fingerprint_id, session_id)
    
    async def release(self, instance_id: str) -> None:
        """
        释放浏览器实例
        
        将实例标记为空闲，并通知等待队列。
        
        Args:
            instance_id: 实例 ID
        """
        async with self._lock:
            wrapper = self._instances.get(instance_id)
            
            if wrapper is None:
                logger.warning(f"Instance {instance_id} not found in pool")
                return
            
            # 标记为空闲
            wrapper.instance.status = BrowserStatus.IDLE
            wrapper.instance.last_used_at = time.time()
            self._stats["total_released"] += 1
            
            logger.debug(f"Released browser instance {instance_id}")
            
            # 通知等待队列
            await self._notify_waiters()
    
    async def get_status(self) -> Dict[str, BrowserInstance]:
        """
        获取所有实例状态
        
        Returns:
            Dict[str, BrowserInstance]: 实例 ID 到实例的映射
        """
        async with self._lock:
            return {
                instance_id: wrapper.instance 
                for instance_id, wrapper in self._instances.items()
            }
    
    async def get_stats(self) -> Dict[str, Any]:
        """
        获取使用统计
        
        Returns:
            Dict[str, Any]: 统计信息
        """
        async with self._lock:
            idle_count = sum(
                1 for w in self._instances.values() 
                if w.instance.status == BrowserStatus.IDLE
            )
            busy_count = sum(
                1 for w in self._instances.values() 
                if w.instance.status == BrowserStatus.BUSY
            )
            
            return {
                **self._stats,
                "current_instances": len(self._instances),
                "idle_instances": idle_count,
                "busy_instances": busy_count,
                "max_instances": self.config.max_instances,
                "queue_size": self._wait_queue.qsize(),
            }
    
    async def shutdown(self) -> None:
        """
        关闭所有实例
        
        优雅地关闭所有浏览器实例和 Playwright。
        """
        self._shutdown = True
        
        # 取消健康检查任务
        if self._health_check_task is not None:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass
        
        # 关闭所有实例
        async with self._lock:
            for instance_id, wrapper in list(self._instances.items()):
                await self._close_instance(wrapper)
            
            self._instances.clear()
        
        # 关闭 Playwright
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None
        
        logger.info("Browser pool shut down")
    
    async def restart_instance(self, instance_id: str) -> Optional[BrowserInstance]:
        """
        重启指定实例
        
        Args:
            instance_id: 实例 ID
            
        Returns:
            Optional[BrowserInstance]: 重启后的实例，失败返回 None
        """
        async with self._lock:
            wrapper = self._instances.get(instance_id)
            
            if wrapper is None:
                return None
            
            # 保存原始配置
            fingerprint_id = wrapper.instance.fingerprint_id
            session_id = wrapper.instance.session_id
            
            # 关闭旧实例
            await self._close_instance(wrapper)
            del self._instances[instance_id]
            
            # 创建新实例
            new_wrapper = await self._create_instance(fingerprint_id, session_id)
            self._stats["total_restarts"] += 1
            
            logger.info(f"Restarted browser instance {instance_id} -> {new_wrapper.instance.id}")
            
            return new_wrapper.instance
    
    def _find_idle_instance(
        self, 
        fingerprint_id: Optional[str], 
        session_id: Optional[str]
    ) -> Optional[BrowserInstanceWrapper]:
        """
        查找空闲实例
        
        优先查找匹配指纹和会话的实例。
        
        Args:
            fingerprint_id: 指纹 ID
            session_id: 会话 ID
            
        Returns:
            Optional[BrowserInstanceWrapper]: 空闲实例包装器
        """
        # 首先查找完全匹配的空闲实例
        for wrapper in self._instances.values():
            if wrapper.instance.status == BrowserStatus.IDLE:
                if (wrapper.instance.fingerprint_id == fingerprint_id and 
                    wrapper.instance.session_id == session_id):
                    return wrapper
        
        # 如果没有完全匹配，查找任意空闲实例
        for wrapper in self._instances.values():
            if wrapper.instance.status == BrowserStatus.IDLE:
                # 更新指纹和会话
                wrapper.instance.fingerprint_id = fingerprint_id
                wrapper.instance.session_id = session_id
                return wrapper
        
        return None
    
    async def _create_instance(
        self, 
        fingerprint_id: Optional[str], 
        session_id: Optional[str]
    ) -> BrowserInstanceWrapper:
        """
        创建新的浏览器实例
        
        Args:
            fingerprint_id: 指纹 ID
            session_id: 会话 ID
            
        Returns:
            BrowserInstanceWrapper: 实例包装器
        """
        instance_id = str(uuid.uuid4())
        
        # 创建独立的 profile 目录
        profile_path = self.profiles_dir / instance_id
        profile_path.mkdir(parents=True, exist_ok=True)
        
        # 创建实例元数据
        instance = BrowserInstance(
            id=instance_id,
            status=BrowserStatus.STARTING,
            fingerprint_id=fingerprint_id,
            session_id=session_id,
            created_at=time.time(),
            last_used_at=time.time(),
            task_count=0,
        )
        
        browser = None
        context = None
        camoufox_instance = None
        is_camoufox = False
        
        # 启动浏览器
        if self._playwright is not None:
            try:
                # 尝试使用 Camoufox
                browser, camoufox_instance, is_camoufox = await self._launch_browser(profile_path)
                
                if is_camoufox:
                    # Camoufox 返回的 browser 实际上是 context
                    context = browser
                else:
                    # 普通 Playwright 浏览器，创建上下文
                    context = await browser.new_context(
                        viewport={"width": 1920, "height": 1080},
                    )
                
                instance.status = BrowserStatus.IDLE
                logger.info(f"Created browser instance {instance_id} (camoufox={is_camoufox})")
            except Exception as e:
                logger.error(f"Failed to create browser instance: {e}")
                instance.status = BrowserStatus.ERROR
        else:
            # Mock 模式
            instance.status = BrowserStatus.IDLE
            logger.info(f"Created mock browser instance {instance_id}")
        
        wrapper = BrowserInstanceWrapper(
            instance=instance,
            browser=browser,
            context=context,
            profile_path=profile_path,
            camoufox_instance=camoufox_instance,
            is_camoufox=is_camoufox,
        )
        
        self._instances[instance_id] = wrapper
        
        return wrapper
    
    async def _launch_browser(self, profile_path: Path) -> tuple:
        """
        启动浏览器
        
        优先使用 Camoufox，如果不可用则使用 Firefox。
        
        Args:
            profile_path: profile 目录路径
            
        Returns:
            tuple: (browser/context, camoufox_instance, is_camoufox)
                - browser/context: Playwright Browser 对象或 Camoufox context
                - camoufox_instance: Camoufox 实例（用于关闭），普通浏览器为 None
                - is_camoufox: 是否使用 Camoufox
        """
        launch_options = {
            "headless": self.config.headless,
        }
        
        if self.config.proxy:
            launch_options["proxy"] = {"server": self.config.proxy}
        
        try:
            # 尝试使用 Camoufox
            from camoufox.async_api import AsyncCamoufox
            
            # Camoufox 使用上下文管理器协议，手动调用 __aenter__
            # AsyncCamoufox() 返回的对象实现了 async context manager
            # __aenter__ 返回一个类似 BrowserContext 的对象
            camoufox = AsyncCamoufox(
                headless=self.config.headless,
                proxy={"server": self.config.proxy} if self.config.proxy else None,
            )
            # 手动进入上下文，获取 browser context
            browser_context = await camoufox.__aenter__()
            logger.info("Launched Camoufox browser")
            return (browser_context, camoufox, True)
        except ImportError:
            logger.info("Camoufox not available, using Firefox")
            # 回退到 Firefox
            browser = await self._playwright.firefox.launch(**launch_options)
            return (browser, None, False)
        except Exception as e:
            logger.warning(f"Camoufox launch failed: {e}, falling back to Firefox")
            browser = await self._playwright.firefox.launch(**launch_options)
            return (browser, None, False)
    
    async def _close_instance(self, wrapper: BrowserInstanceWrapper) -> None:
        """
        关闭浏览器实例
        
        Args:
            wrapper: 实例包装器
        """
        try:
            if wrapper.is_camoufox and wrapper.camoufox_instance is not None:
                # Camoufox 使用 __aexit__ 关闭
                await wrapper.camoufox_instance.__aexit__(None, None, None)
            else:
                # 普通 Playwright 浏览器
                if wrapper.context is not None:
                    await wrapper.context.close()
                
                if wrapper.browser is not None:
                    await wrapper.browser.close()
            
            logger.debug(f"Closed browser instance {wrapper.instance.id}")
        except Exception as e:
            logger.error(f"Error closing browser instance: {e}")
    
    async def _notify_waiters(self) -> None:
        """通知等待队列中的请求"""
        try:
            while not self._wait_queue.empty():
                event, _, _ = self._wait_queue.get_nowait()
                event.set()
        except asyncio.QueueEmpty:
            pass
    
    async def _health_check_loop(self) -> None:
        """健康检查循环"""
        while not self._shutdown:
            try:
                await asyncio.sleep(self.config.health_check_interval)
                await self._perform_health_check()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Health check error: {e}")
    
    async def _perform_health_check(self) -> None:
        """执行健康检查"""
        async with self._lock:
            current_time = time.time()
            
            for instance_id, wrapper in list(self._instances.items()):
                # 检查实例是否健康
                if not wrapper.is_healthy():
                    logger.warning(f"Instance {instance_id} is unhealthy, restarting...")
                    wrapper.instance.status = BrowserStatus.ERROR
                    
                    # 异步重启
                    asyncio.create_task(self.restart_instance(instance_id))
                    continue
                
                # 检查空闲超时
                if wrapper.instance.status == BrowserStatus.IDLE:
                    idle_time = current_time - wrapper.instance.last_used_at
                    if idle_time > self.config.instance_timeout:
                        logger.info(f"Instance {instance_id} idle timeout, closing...")
                        await self._close_instance(wrapper)
                        del self._instances[instance_id]
    
    async def get_context(self, instance_id: str) -> Optional[Any]:
        """
        获取浏览器上下文
        
        Args:
            instance_id: 实例 ID
            
        Returns:
            Optional[BrowserContext]: 浏览器上下文
        """
        wrapper = self._instances.get(instance_id)
        if wrapper is None:
            return None
        return wrapper.context
    
    async def get_browser(self, instance_id: str) -> Optional[Any]:
        """
        获取浏览器对象
        
        Args:
            instance_id: 实例 ID
            
        Returns:
            Optional[Browser]: 浏览器对象
        """
        wrapper = self._instances.get(instance_id)
        if wrapper is None:
            return None
        return wrapper.browser
