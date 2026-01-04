"""
CAPTCHA Solver Module for Playwright Automation MCP Server

可扩展的验证码处理模块，支持手动处理和第三方打码服务。
实现 Provider Fallback Chain 机制。

Requirements: 9.1-9.10
"""

from __future__ import annotations

import asyncio
import base64
import json
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable

import httpx

from playwright_mcp.models import (
    CaptchaChallenge,
    CaptchaSolution,
    CaptchaSolverConfig,
    CaptchaType,
)
from playwright_mcp.database import DatabaseManager


# ============================================================================
# Exceptions
# ============================================================================

class CaptchaSolverError(Exception):
    """CAPTCHA 解决器基础异常"""
    pass


class CaptchaTimeoutError(CaptchaSolverError):
    """CAPTCHA 解决超时"""
    pass


class CaptchaProviderError(CaptchaSolverError):
    """CAPTCHA 提供商错误"""
    pass


class CaptchaNotSupportedError(CaptchaSolverError):
    """不支持的 CAPTCHA 类型"""
    pass


# ============================================================================
# CAPTCHA Solver Interface
# ============================================================================

@runtime_checkable
class ICaptchaSolver(Protocol):
    """验证码解决器接口（可扩展）"""
    
    @property
    def provider_name(self) -> str:
        """获取提供商名称"""
        ...
    
    async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution:
        """
        解决验证码
        
        Args:
            challenge: 验证码挑战信息
            
        Returns:
            CaptchaSolution: 解决方案
        """
        ...
    
    def supports(self, captcha_type: CaptchaType) -> bool:
        """
        检查是否支持指定类型的验证码
        
        Args:
            captcha_type: 验证码类型
            
        Returns:
            bool: 是否支持
        """
        ...


# ============================================================================
# Base CAPTCHA Solver
# ============================================================================

class BaseCaptchaSolver(ABC):
    """CAPTCHA 解决器基类"""
    
    def __init__(self, timeout: int = 120):
        """
        初始化解决器
        
        Args:
            timeout: 超时时间（秒）
        """
        self.timeout = timeout
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        """获取提供商名称"""
        pass
    
    @abstractmethod
    async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution:
        """解决验证码"""
        pass
    
    @abstractmethod
    def supports(self, captcha_type: CaptchaType) -> bool:
        """检查是否支持指定类型"""
        pass
    
    def _create_error_solution(
        self, 
        error: str, 
        solve_time_ms: float = 0.0
    ) -> CaptchaSolution:
        """创建错误解决方案"""
        return CaptchaSolution(
            success=False,
            error=error,
            provider=self.provider_name,
            solve_time_ms=solve_time_ms,
        )
    
    def _create_success_solution(
        self,
        token: Optional[str] = None,
        answer: Optional[str] = None,
        solve_time_ms: float = 0.0,
    ) -> CaptchaSolution:
        """创建成功解决方案"""
        return CaptchaSolution(
            success=True,
            token=token,
            answer=answer,
            provider=self.provider_name,
            solve_time_ms=solve_time_ms,
        )


# ============================================================================
# Manual CAPTCHA Solver
# ============================================================================

class ManualCaptchaSolver(BaseCaptchaSolver):
    """
    手动解决验证码
    
    通过回调函数通知用户需要手动解决验证码，
    然后等待用户输入解决方案。
    """
    
    def __init__(
        self,
        timeout: int = 120,
        notification_callback: Optional[callable] = None,
        solution_callback: Optional[callable] = None,
    ):
        """
        初始化手动解决器
        
        Args:
            timeout: 超时时间（秒）
            notification_callback: 通知用户的回调函数
            solution_callback: 获取用户输入的回调函数
        """
        super().__init__(timeout)
        self._notification_callback = notification_callback
        self._solution_callback = solution_callback
        self._pending_solutions: Dict[str, asyncio.Future] = {}
    
    @property
    def provider_name(self) -> str:
        return "manual"
    
    def supports(self, captcha_type: CaptchaType) -> bool:
        """手动模式支持所有类型的验证码"""
        return True
    
    async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution:
        """
        手动解决验证码
        
        通知用户并等待输入解决方案。
        """
        start_time = time.time()
        challenge_id = str(uuid.uuid4())
        
        # 通知用户
        if self._notification_callback:
            try:
                await self._notify_user(challenge, challenge_id)
            except Exception as e:
                return self._create_error_solution(
                    f"Failed to notify user: {str(e)}",
                    (time.time() - start_time) * 1000,
                )
        
        # 等待用户输入
        try:
            solution = await self._wait_for_solution(challenge_id)
            solve_time_ms = (time.time() - start_time) * 1000
            
            if solution:
                return self._create_success_solution(
                    token=solution.get("token"),
                    answer=solution.get("answer"),
                    solve_time_ms=solve_time_ms,
                )
            else:
                return self._create_error_solution(
                    "No solution provided",
                    solve_time_ms,
                )
        except asyncio.TimeoutError:
            return self._create_error_solution(
                f"Manual solve timeout after {self.timeout}s",
                (time.time() - start_time) * 1000,
            )
    
    async def _notify_user(
        self, 
        challenge: CaptchaChallenge, 
        challenge_id: str
    ) -> None:
        """通知用户需要解决验证码"""
        if self._notification_callback:
            notification_data = {
                "challenge_id": challenge_id,
                "type": challenge.type.value,
                "page_url": challenge.page_url,
                "site_key": challenge.site_key,
                "image_base64": challenge.image_base64,
            }
            if asyncio.iscoroutinefunction(self._notification_callback):
                await self._notification_callback(notification_data)
            else:
                self._notification_callback(notification_data)
    
    async def _wait_for_solution(
        self, 
        challenge_id: str
    ) -> Optional[Dict[str, Any]]:
        """等待用户输入解决方案"""
        if self._solution_callback:
            # 使用回调函数获取解决方案
            future = asyncio.get_event_loop().create_future()
            self._pending_solutions[challenge_id] = future
            
            try:
                return await asyncio.wait_for(future, timeout=self.timeout)
            finally:
                self._pending_solutions.pop(challenge_id, None)
        else:
            # 没有回调函数，直接超时
            await asyncio.sleep(self.timeout)
            return None
    
    def submit_solution(
        self, 
        challenge_id: str, 
        token: Optional[str] = None,
        answer: Optional[str] = None,
    ) -> bool:
        """
        提交解决方案（供外部调用）
        
        Args:
            challenge_id: 挑战 ID
            token: 验证码 token
            answer: 验证码答案
            
        Returns:
            bool: 是否成功提交
        """
        if challenge_id in self._pending_solutions:
            future = self._pending_solutions[challenge_id]
            if not future.done():
                future.set_result({"token": token, "answer": answer})
                return True
        return False


# ============================================================================
# 2Captcha Solver
# ============================================================================

class TwoCaptchaSolver(BaseCaptchaSolver):
    """
    2Captcha API 实现
    
    支持 reCAPTCHA v2/v3, hCaptcha, 图片验证码等。
    API 文档: https://2captcha.com/2captcha-api
    """
    
    API_BASE = "https://2captcha.com"
    
    def __init__(self, api_key: str, timeout: int = 120):
        """
        初始化 2Captcha 解决器
        
        Args:
            api_key: 2Captcha API 密钥
            timeout: 超时时间（秒）
        """
        super().__init__(timeout)
        self.api_key = api_key
        self._client: Optional[httpx.AsyncClient] = None
    
    @property
    def provider_name(self) -> str:
        return "2captcha"
    
    def supports(self, captcha_type: CaptchaType) -> bool:
        """2Captcha 支持大多数验证码类型"""
        return captcha_type in {
            CaptchaType.RECAPTCHA_V2,
            CaptchaType.RECAPTCHA_V3,
            CaptchaType.HCAPTCHA,
            CaptchaType.IMAGE,
            CaptchaType.SLIDER,
        }
    
    async def _get_client(self) -> httpx.AsyncClient:
        """获取 HTTP 客户端"""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)
        return self._client
    
    async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution:
        """解决验证码"""
        start_time = time.time()
        
        try:
            # 提交验证码任务
            task_id = await self._submit_task(challenge)
            if not task_id:
                return self._create_error_solution(
                    "Failed to submit task",
                    (time.time() - start_time) * 1000,
                )
            
            # 轮询获取结果
            result = await self._poll_result(task_id)
            solve_time_ms = (time.time() - start_time) * 1000
            
            if result:
                return self._create_success_solution(
                    token=result,
                    solve_time_ms=solve_time_ms,
                )
            else:
                return self._create_error_solution(
                    "Failed to get solution",
                    solve_time_ms,
                )
        except asyncio.TimeoutError:
            return self._create_error_solution(
                f"Timeout after {self.timeout}s",
                (time.time() - start_time) * 1000,
            )
        except Exception as e:
            return self._create_error_solution(
                str(e),
                (time.time() - start_time) * 1000,
            )
    
    async def _submit_task(self, challenge: CaptchaChallenge) -> Optional[str]:
        """提交验证码任务"""
        client = await self._get_client()
        
        # 构建请求参数
        params = {
            "key": self.api_key,
            "json": 1,
        }
        
        if challenge.type == CaptchaType.RECAPTCHA_V2:
            params.update({
                "method": "userrecaptcha",
                "googlekey": challenge.site_key,
                "pageurl": challenge.page_url,
            })
        elif challenge.type == CaptchaType.RECAPTCHA_V3:
            params.update({
                "method": "userrecaptcha",
                "version": "v3",
                "googlekey": challenge.site_key,
                "pageurl": challenge.page_url,
                "action": challenge.extra_data.get("action", "verify") if challenge.extra_data else "verify",
            })
        elif challenge.type == CaptchaType.HCAPTCHA:
            params.update({
                "method": "hcaptcha",
                "sitekey": challenge.site_key,
                "pageurl": challenge.page_url,
            })
        elif challenge.type == CaptchaType.IMAGE:
            if challenge.image_base64:
                params.update({
                    "method": "base64",
                    "body": challenge.image_base64,
                })
            else:
                return None
        elif challenge.type == CaptchaType.SLIDER:
            # 滑块验证码需要特殊处理
            if challenge.image_base64:
                params.update({
                    "method": "base64",
                    "body": challenge.image_base64,
                    "coordinatescaptcha": 1,
                })
            else:
                return None
        else:
            return None
        
        # 发送请求
        response = await client.post(f"{self.API_BASE}/in.php", data=params)
        data = response.json()
        
        if data.get("status") == 1:
            return data.get("request")
        return None
    
    async def _poll_result(self, task_id: str) -> Optional[str]:
        """轮询获取结果"""
        client = await self._get_client()
        start_time = time.time()
        
        while time.time() - start_time < self.timeout:
            await asyncio.sleep(5)  # 每 5 秒轮询一次
            
            response = await client.get(
                f"{self.API_BASE}/res.php",
                params={
                    "key": self.api_key,
                    "action": "get",
                    "id": task_id,
                    "json": 1,
                }
            )
            data = response.json()
            
            if data.get("status") == 1:
                return data.get("request")
            elif data.get("request") == "CAPCHA_NOT_READY":
                continue
            else:
                # 出错
                return None
        
        raise asyncio.TimeoutError()
    
    async def close(self) -> None:
        """关闭 HTTP 客户端"""
        if self._client:
            await self._client.aclose()
            self._client = None


# ============================================================================
# Anti-Captcha Solver
# ============================================================================

class AntiCaptchaSolver(BaseCaptchaSolver):
    """
    Anti-Captcha API 实现
    
    API 文档: https://anti-captcha.com/apidoc
    """
    
    API_BASE = "https://api.anti-captcha.com"
    
    def __init__(self, api_key: str, timeout: int = 120):
        """
        初始化 Anti-Captcha 解决器
        
        Args:
            api_key: Anti-Captcha API 密钥
            timeout: 超时时间（秒）
        """
        super().__init__(timeout)
        self.api_key = api_key
        self._client: Optional[httpx.AsyncClient] = None
    
    @property
    def provider_name(self) -> str:
        return "anti-captcha"
    
    def supports(self, captcha_type: CaptchaType) -> bool:
        """Anti-Captcha 支持的验证码类型"""
        return captcha_type in {
            CaptchaType.RECAPTCHA_V2,
            CaptchaType.RECAPTCHA_V3,
            CaptchaType.HCAPTCHA,
            CaptchaType.IMAGE,
        }
    
    async def _get_client(self) -> httpx.AsyncClient:
        """获取 HTTP 客户端"""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)
        return self._client
    
    async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution:
        """解决验证码"""
        start_time = time.time()
        
        try:
            # 创建任务
            task_id = await self._create_task(challenge)
            if not task_id:
                return self._create_error_solution(
                    "Failed to create task",
                    (time.time() - start_time) * 1000,
                )
            
            # 获取结果
            result = await self._get_task_result(task_id)
            solve_time_ms = (time.time() - start_time) * 1000
            
            if result:
                return self._create_success_solution(
                    token=result,
                    solve_time_ms=solve_time_ms,
                )
            else:
                return self._create_error_solution(
                    "Failed to get solution",
                    solve_time_ms,
                )
        except asyncio.TimeoutError:
            return self._create_error_solution(
                f"Timeout after {self.timeout}s",
                (time.time() - start_time) * 1000,
            )
        except Exception as e:
            return self._create_error_solution(
                str(e),
                (time.time() - start_time) * 1000,
            )
    
    async def _create_task(self, challenge: CaptchaChallenge) -> Optional[int]:
        """创建验证码任务"""
        client = await self._get_client()
        
        # 构建任务
        task: Dict[str, Any] = {}
        
        if challenge.type == CaptchaType.RECAPTCHA_V2:
            task = {
                "type": "RecaptchaV2TaskProxyless",
                "websiteURL": challenge.page_url,
                "websiteKey": challenge.site_key,
            }
        elif challenge.type == CaptchaType.RECAPTCHA_V3:
            task = {
                "type": "RecaptchaV3TaskProxyless",
                "websiteURL": challenge.page_url,
                "websiteKey": challenge.site_key,
                "minScore": 0.3,
                "pageAction": challenge.extra_data.get("action", "verify") if challenge.extra_data else "verify",
            }
        elif challenge.type == CaptchaType.HCAPTCHA:
            task = {
                "type": "HCaptchaTaskProxyless",
                "websiteURL": challenge.page_url,
                "websiteKey": challenge.site_key,
            }
        elif challenge.type == CaptchaType.IMAGE:
            if challenge.image_base64:
                task = {
                    "type": "ImageToTextTask",
                    "body": challenge.image_base64,
                }
            else:
                return None
        else:
            return None
        
        # 发送请求
        response = await client.post(
            f"{self.API_BASE}/createTask",
            json={
                "clientKey": self.api_key,
                "task": task,
            }
        )
        data = response.json()
        
        if data.get("errorId") == 0:
            return data.get("taskId")
        return None
    
    async def _get_task_result(self, task_id: int) -> Optional[str]:
        """获取任务结果"""
        client = await self._get_client()
        start_time = time.time()
        
        while time.time() - start_time < self.timeout:
            await asyncio.sleep(5)
            
            response = await client.post(
                f"{self.API_BASE}/getTaskResult",
                json={
                    "clientKey": self.api_key,
                    "taskId": task_id,
                }
            )
            data = response.json()
            
            if data.get("errorId") != 0:
                return None
            
            status = data.get("status")
            if status == "ready":
                solution = data.get("solution", {})
                # 根据不同类型返回不同的结果
                return (
                    solution.get("gRecaptchaResponse") or
                    solution.get("token") or
                    solution.get("text")
                )
            elif status == "processing":
                continue
            else:
                return None
        
        raise asyncio.TimeoutError()
    
    async def close(self) -> None:
        """关闭 HTTP 客户端"""
        if self._client:
            await self._client.aclose()
            self._client = None


# ============================================================================
# CapMonster Solver
# ============================================================================

class CapMonsterSolver(BaseCaptchaSolver):
    """
    CapMonster Cloud API 实现
    
    API 文档: https://capmonster.cloud/documentation
    """
    
    API_BASE = "https://api.capmonster.cloud"
    
    def __init__(self, api_key: str, timeout: int = 120):
        """
        初始化 CapMonster 解决器
        
        Args:
            api_key: CapMonster API 密钥
            timeout: 超时时间（秒）
        """
        super().__init__(timeout)
        self.api_key = api_key
        self._client: Optional[httpx.AsyncClient] = None
    
    @property
    def provider_name(self) -> str:
        return "capmonster"
    
    def supports(self, captcha_type: CaptchaType) -> bool:
        """CapMonster 支持的验证码类型"""
        return captcha_type in {
            CaptchaType.RECAPTCHA_V2,
            CaptchaType.RECAPTCHA_V3,
            CaptchaType.HCAPTCHA,
            CaptchaType.IMAGE,
        }
    
    async def _get_client(self) -> httpx.AsyncClient:
        """获取 HTTP 客户端"""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)
        return self._client
    
    async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution:
        """解决验证码"""
        start_time = time.time()
        
        try:
            # 创建任务
            task_id = await self._create_task(challenge)
            if not task_id:
                return self._create_error_solution(
                    "Failed to create task",
                    (time.time() - start_time) * 1000,
                )
            
            # 获取结果
            result = await self._get_task_result(task_id)
            solve_time_ms = (time.time() - start_time) * 1000
            
            if result:
                return self._create_success_solution(
                    token=result,
                    solve_time_ms=solve_time_ms,
                )
            else:
                return self._create_error_solution(
                    "Failed to get solution",
                    solve_time_ms,
                )
        except asyncio.TimeoutError:
            return self._create_error_solution(
                f"Timeout after {self.timeout}s",
                (time.time() - start_time) * 1000,
            )
        except Exception as e:
            return self._create_error_solution(
                str(e),
                (time.time() - start_time) * 1000,
            )
    
    async def _create_task(self, challenge: CaptchaChallenge) -> Optional[int]:
        """创建验证码任务"""
        client = await self._get_client()
        
        # 构建任务（与 Anti-Captcha 格式兼容）
        task: Dict[str, Any] = {}
        
        if challenge.type == CaptchaType.RECAPTCHA_V2:
            task = {
                "type": "NoCaptchaTaskProxyless",
                "websiteURL": challenge.page_url,
                "websiteKey": challenge.site_key,
            }
        elif challenge.type == CaptchaType.RECAPTCHA_V3:
            task = {
                "type": "RecaptchaV3TaskProxyless",
                "websiteURL": challenge.page_url,
                "websiteKey": challenge.site_key,
                "minScore": 0.3,
                "pageAction": challenge.extra_data.get("action", "verify") if challenge.extra_data else "verify",
            }
        elif challenge.type == CaptchaType.HCAPTCHA:
            task = {
                "type": "HCaptchaTaskProxyless",
                "websiteURL": challenge.page_url,
                "websiteKey": challenge.site_key,
            }
        elif challenge.type == CaptchaType.IMAGE:
            if challenge.image_base64:
                task = {
                    "type": "ImageToTextTask",
                    "body": challenge.image_base64,
                }
            else:
                return None
        else:
            return None
        
        # 发送请求
        response = await client.post(
            f"{self.API_BASE}/createTask",
            json={
                "clientKey": self.api_key,
                "task": task,
            }
        )
        data = response.json()
        
        if data.get("errorId") == 0:
            return data.get("taskId")
        return None
    
    async def _get_task_result(self, task_id: int) -> Optional[str]:
        """获取任务结果"""
        client = await self._get_client()
        start_time = time.time()
        
        while time.time() - start_time < self.timeout:
            await asyncio.sleep(3)  # CapMonster 推荐 3 秒轮询
            
            response = await client.post(
                f"{self.API_BASE}/getTaskResult",
                json={
                    "clientKey": self.api_key,
                    "taskId": task_id,
                }
            )
            data = response.json()
            
            if data.get("errorId") != 0:
                return None
            
            status = data.get("status")
            if status == "ready":
                solution = data.get("solution", {})
                return (
                    solution.get("gRecaptchaResponse") or
                    solution.get("token") or
                    solution.get("text")
                )
            elif status == "processing":
                continue
            else:
                return None
        
        raise asyncio.TimeoutError()
    
    async def close(self) -> None:
        """关闭 HTTP 客户端"""
        if self._client:
            await self._client.aclose()
            self._client = None



# ============================================================================
# CAPTCHA Solver Chain (Provider Fallback)
# ============================================================================

class CaptchaSolverChain:
    """
    验证码解决器链
    
    实现 Provider Fallback 机制：依次尝试多个提供商，
    直到成功或所有提供商都失败。
    
    Requirements: 9.10
    """
    
    def __init__(
        self,
        solvers: List[BaseCaptchaSolver],
        fallback_to_manual: bool = True,
        manual_solver: Optional[ManualCaptchaSolver] = None,
    ):
        """
        初始化解决器链
        
        Args:
            solvers: 解决器列表（按优先级排序）
            fallback_to_manual: 是否在所有提供商失败后回退到手动模式
            manual_solver: 手动解决器实例
        """
        self.solvers = solvers
        self.fallback_to_manual = fallback_to_manual
        self.manual_solver = manual_solver or ManualCaptchaSolver()
        self._attempt_history: List[Dict[str, Any]] = []
    
    @property
    def provider_name(self) -> str:
        return "chain"
    
    def supports(self, captcha_type: CaptchaType) -> bool:
        """检查是否有任何解决器支持该类型"""
        for solver in self.solvers:
            if solver.supports(captcha_type):
                return True
        if self.fallback_to_manual:
            return self.manual_solver.supports(captcha_type)
        return False
    
    async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution:
        """
        使用 Fallback 机制解决验证码
        
        依次尝试每个提供商，直到成功或全部失败。
        """
        self._attempt_history = []
        total_start_time = time.time()
        
        # 尝试每个解决器
        for solver in self.solvers:
            if not solver.supports(challenge.type):
                continue
            
            attempt_start = time.time()
            try:
                solution = await solver.solve(challenge)
                attempt_time = (time.time() - attempt_start) * 1000
                
                self._attempt_history.append({
                    "provider": solver.provider_name,
                    "success": solution.success,
                    "time_ms": attempt_time,
                    "error": solution.error,
                })
                
                if solution.success:
                    return solution
                    
            except Exception as e:
                attempt_time = (time.time() - attempt_start) * 1000
                self._attempt_history.append({
                    "provider": solver.provider_name,
                    "success": False,
                    "time_ms": attempt_time,
                    "error": str(e),
                })
        
        # 所有提供商都失败，尝试手动模式
        if self.fallback_to_manual:
            attempt_start = time.time()
            try:
                solution = await self.manual_solver.solve(challenge)
                attempt_time = (time.time() - attempt_start) * 1000
                
                self._attempt_history.append({
                    "provider": "manual",
                    "success": solution.success,
                    "time_ms": attempt_time,
                    "error": solution.error,
                })
                
                return solution
            except Exception as e:
                attempt_time = (time.time() - attempt_start) * 1000
                self._attempt_history.append({
                    "provider": "manual",
                    "success": False,
                    "time_ms": attempt_time,
                    "error": str(e),
                })
        
        # 全部失败
        total_time = (time.time() - total_start_time) * 1000
        return CaptchaSolution(
            success=False,
            error="All providers failed",
            provider="chain",
            solve_time_ms=total_time,
        )
    
    def get_attempt_history(self) -> List[Dict[str, Any]]:
        """获取尝试历史"""
        return self._attempt_history.copy()
    
    async def close(self) -> None:
        """关闭所有解决器"""
        for solver in self.solvers:
            if hasattr(solver, 'close'):
                await solver.close()


# ============================================================================
# CAPTCHA Logger
# ============================================================================

class CaptchaLogger:
    """
    CAPTCHA 日志记录器
    
    记录验证码遇到和解决的历史，用于分析。
    
    Requirements: 9.9
    """
    
    def __init__(self, db: DatabaseManager):
        """
        初始化日志记录器
        
        Args:
            db: 数据库管理器
        """
        self.db = db
    
    def log(
        self,
        challenge: CaptchaChallenge,
        solution: CaptchaSolution,
    ) -> str:
        """
        记录 CAPTCHA 解决日志
        
        Args:
            challenge: 验证码挑战
            solution: 解决方案
            
        Returns:
            str: 日志 ID
        """
        log_id = str(uuid.uuid4())
        
        with self.db.get_cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO captcha_logs 
                (id, type, page_url, provider, success, solve_time_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    log_id,
                    challenge.type.value,
                    challenge.page_url,
                    solution.provider,
                    1 if solution.success else 0,
                    solution.solve_time_ms,
                    time.time(),
                )
            )
        
        return log_id
    
    def get_logs(
        self,
        captcha_type: Optional[CaptchaType] = None,
        provider: Optional[str] = None,
        success_only: bool = False,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """
        获取 CAPTCHA 日志
        
        Args:
            captcha_type: 过滤验证码类型
            provider: 过滤提供商
            success_only: 只返回成功的记录
            limit: 返回数量限制
            
        Returns:
            List[Dict]: 日志列表
        """
        conditions = []
        params = []
        
        if captcha_type:
            conditions.append("type = ?")
            params.append(captcha_type.value)
        
        if provider:
            conditions.append("provider = ?")
            params.append(provider)
        
        if success_only:
            conditions.append("success = 1")
        
        where_clause = " AND ".join(conditions) if conditions else "1=1"
        params.append(limit)
        
        rows = self.db.fetch_all(
            f"""
            SELECT * FROM captcha_logs 
            WHERE {where_clause}
            ORDER BY created_at DESC
            LIMIT ?
            """,
            tuple(params)
        )
        
        return [dict(row) for row in rows]
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        获取 CAPTCHA 统计信息
        
        Returns:
            Dict: 统计信息
        """
        # 总体统计
        total_row = self.db.fetch_one(
            """
            SELECT 
                COUNT(*) as total,
                SUM(success) as success_count,
                AVG(solve_time_ms) as avg_time_ms
            FROM captcha_logs
            """
        )
        
        # 按类型统计
        type_rows = self.db.fetch_all(
            """
            SELECT 
                type,
                COUNT(*) as total,
                SUM(success) as success_count,
                AVG(solve_time_ms) as avg_time_ms
            FROM captcha_logs
            GROUP BY type
            """
        )
        
        # 按提供商统计
        provider_rows = self.db.fetch_all(
            """
            SELECT 
                provider,
                COUNT(*) as total,
                SUM(success) as success_count,
                AVG(solve_time_ms) as avg_time_ms
            FROM captcha_logs
            GROUP BY provider
            """
        )
        
        return {
            "total": total_row["total"] if total_row else 0,
            "success_count": total_row["success_count"] if total_row else 0,
            "success_rate": (
                total_row["success_count"] / total_row["total"] 
                if total_row and total_row["total"] > 0 else 0
            ),
            "avg_solve_time_ms": total_row["avg_time_ms"] if total_row else 0,
            "by_type": {
                row["type"]: {
                    "total": row["total"],
                    "success_count": row["success_count"],
                    "success_rate": row["success_count"] / row["total"] if row["total"] > 0 else 0,
                    "avg_time_ms": row["avg_time_ms"],
                }
                for row in type_rows
            },
            "by_provider": {
                row["provider"]: {
                    "total": row["total"],
                    "success_count": row["success_count"],
                    "success_rate": row["success_count"] / row["total"] if row["total"] > 0 else 0,
                    "avg_time_ms": row["avg_time_ms"],
                }
                for row in provider_rows
            },
        }


# ============================================================================
# CAPTCHA Detector
# ============================================================================

class CaptchaDetector:
    """
    CAPTCHA 检测器
    
    检测页面中的验证码类型。
    
    Requirements: 9.1
    """
    
    # 常见 CAPTCHA 选择器
    RECAPTCHA_V2_SELECTORS = [
        'iframe[src*="recaptcha"]',
        '.g-recaptcha',
        '#g-recaptcha',
        'div[data-sitekey]',
    ]
    
    RECAPTCHA_V3_SELECTORS = [
        'script[src*="recaptcha/api.js?render="]',
    ]
    
    HCAPTCHA_SELECTORS = [
        'iframe[src*="hcaptcha"]',
        '.h-captcha',
        'div[data-hcaptcha-sitekey]',
    ]
    
    IMAGE_CAPTCHA_SELECTORS = [
        'img[src*="captcha"]',
        'img[alt*="captcha"]',
        'img[id*="captcha"]',
        'img[class*="captcha"]',
    ]
    
    SLIDER_CAPTCHA_SELECTORS = [
        '.slider-captcha',
        '.slide-verify',
        'div[class*="slider"]',
    ]
    
    async def detect(self, page) -> Optional[CaptchaChallenge]:
        """
        检测页面中的验证码
        
        Args:
            page: Playwright Page 对象
            
        Returns:
            Optional[CaptchaChallenge]: 检测到的验证码挑战，未检测到返回 None
        """
        page_url = page.url
        
        # 检测 reCAPTCHA v2
        for selector in self.RECAPTCHA_V2_SELECTORS:
            element = await page.query_selector(selector)
            if element:
                site_key = await self._extract_recaptcha_sitekey(page)
                return CaptchaChallenge(
                    type=CaptchaType.RECAPTCHA_V2,
                    site_key=site_key,
                    page_url=page_url,
                )
        
        # 检测 reCAPTCHA v3
        for selector in self.RECAPTCHA_V3_SELECTORS:
            element = await page.query_selector(selector)
            if element:
                site_key = await self._extract_recaptcha_v3_sitekey(page)
                return CaptchaChallenge(
                    type=CaptchaType.RECAPTCHA_V3,
                    site_key=site_key,
                    page_url=page_url,
                )
        
        # 检测 hCaptcha
        for selector in self.HCAPTCHA_SELECTORS:
            element = await page.query_selector(selector)
            if element:
                site_key = await self._extract_hcaptcha_sitekey(page)
                return CaptchaChallenge(
                    type=CaptchaType.HCAPTCHA,
                    site_key=site_key,
                    page_url=page_url,
                )
        
        # 检测图片验证码
        for selector in self.IMAGE_CAPTCHA_SELECTORS:
            element = await page.query_selector(selector)
            if element:
                image_base64 = await self._capture_captcha_image(element)
                return CaptchaChallenge(
                    type=CaptchaType.IMAGE,
                    page_url=page_url,
                    image_base64=image_base64,
                )
        
        # 检测滑块验证码
        for selector in self.SLIDER_CAPTCHA_SELECTORS:
            element = await page.query_selector(selector)
            if element:
                image_base64 = await self._capture_captcha_image(element)
                return CaptchaChallenge(
                    type=CaptchaType.SLIDER,
                    page_url=page_url,
                    image_base64=image_base64,
                )
        
        return None
    
    async def _extract_recaptcha_sitekey(self, page) -> Optional[str]:
        """提取 reCAPTCHA site key"""
        # 从 data-sitekey 属性提取
        element = await page.query_selector('[data-sitekey]')
        if element:
            return await element.get_attribute('data-sitekey')
        
        # 从 iframe src 提取
        iframe = await page.query_selector('iframe[src*="recaptcha"]')
        if iframe:
            src = await iframe.get_attribute('src')
            if src and 'k=' in src:
                import re
                match = re.search(r'k=([^&]+)', src)
                if match:
                    return match.group(1)
        
        return None
    
    async def _extract_recaptcha_v3_sitekey(self, page) -> Optional[str]:
        """提取 reCAPTCHA v3 site key"""
        script = await page.query_selector('script[src*="recaptcha/api.js?render="]')
        if script:
            src = await script.get_attribute('src')
            if src:
                import re
                match = re.search(r'render=([^&]+)', src)
                if match:
                    return match.group(1)
        return None
    
    async def _extract_hcaptcha_sitekey(self, page) -> Optional[str]:
        """提取 hCaptcha site key"""
        element = await page.query_selector('[data-hcaptcha-sitekey]')
        if element:
            return await element.get_attribute('data-hcaptcha-sitekey')
        
        element = await page.query_selector('[data-sitekey]')
        if element:
            return await element.get_attribute('data-sitekey')
        
        return None
    
    async def _capture_captcha_image(self, element) -> Optional[str]:
        """捕获验证码图片"""
        try:
            screenshot = await element.screenshot()
            return base64.b64encode(screenshot).decode('utf-8')
        except Exception:
            return None


# ============================================================================
# Factory Functions
# ============================================================================

def create_captcha_solver(config: CaptchaSolverConfig) -> CaptchaSolverChain:
    """
    根据配置创建 CAPTCHA 解决器链
    
    Args:
        config: 解决器配置
        
    Returns:
        CaptchaSolverChain: 解决器链实例
    """
    solvers: List[BaseCaptchaSolver] = []
    
    for provider in config.providers:
        if provider == "2captcha" and config.two_captcha_key:
            solvers.append(TwoCaptchaSolver(
                api_key=config.two_captcha_key,
                timeout=config.timeout,
            ))
        elif provider == "anti-captcha" and config.anti_captcha_key:
            solvers.append(AntiCaptchaSolver(
                api_key=config.anti_captcha_key,
                timeout=config.timeout,
            ))
        elif provider == "capmonster" and config.capmonster_key:
            solvers.append(CapMonsterSolver(
                api_key=config.capmonster_key,
                timeout=config.timeout,
            ))
    
    manual_solver = ManualCaptchaSolver(timeout=config.timeout)
    
    return CaptchaSolverChain(
        solvers=solvers,
        fallback_to_manual=config.fallback_to_manual,
        manual_solver=manual_solver,
    )


def create_captcha_detector() -> CaptchaDetector:
    """创建 CAPTCHA 检测器"""
    return CaptchaDetector()
