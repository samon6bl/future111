"""
LiteLLM Gateway LLM 服务层

封装 LiteLLM 调用，支持同步和异步调用、流式响应、代理配置集成。
"""

from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Dict, Generator, List, Optional, Set, Union

import httpx

from llm_gateway.models import (
    BackendConfig,
    GatewayConfig,
    UsageRecord,
)
from llm_gateway.schemas import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatCompletionChoice,
    ChatCompletionStreamResponse,
    ChatCompletionStreamChoice,
    ChatMessage,
    UsageInfo,
    CompletionRequest,
    CompletionResponse,
    CompletionChoice,
    AnthropicMessagesRequest,
    AnthropicMessagesResponse,
    AnthropicContentBlock,
    AnthropicUsage,
    AnthropicStreamEvent,
)
from llm_gateway.proxy import ProxyManager
from llm_gateway.router import ModelRouter, RouteResult


# 从 errors 模块导入异常类（保持向后兼容）
# 注意：这些类在 errors.py 中定义，这里重新导出以保持现有代码兼容
class LLMServiceError(Exception):
    """LLM 服务错误基类"""
    pass


class BackendError(LLMServiceError):
    """后端调用错误"""
    
    def __init__(self, backend_name: str, message: str, status_code: Optional[int] = None):
        self.backend_name = backend_name
        self.status_code = status_code
        super().__init__(f"Backend '{backend_name}' error: {message}")


class StreamingError(LLMServiceError):
    """流式响应错误"""
    pass


class ProxyConnectionFailedError(LLMServiceError):
    """代理连接失败错误"""
    
    def __init__(self, proxy_url: str, original_error: Exception):
        self.proxy_url = proxy_url
        self.original_error = original_error
        super().__init__(f"Failed to connect through proxy {proxy_url}: {original_error}")


@dataclass
class LLMCallResult:
    """LLM 调用结果
    
    Attributes:
        response: 响应内容（ChatCompletionResponse 或 AnthropicMessagesResponse）
        backend_name: 使用的后端名称
        model: 使用的模型名称
        input_tokens: 输入 token 数
        output_tokens: 输出 token 数
        latency_ms: 延迟（毫秒）
        is_failover: 是否是故障转移
    """
    response: Union[ChatCompletionResponse, AnthropicMessagesResponse, CompletionResponse]
    backend_name: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    is_failover: bool = False
    
    @property
    def total_tokens(self) -> int:
        """总 token 数"""
        return self.input_tokens + self.output_tokens
    
    def to_usage_record(self, api_key_id: str) -> UsageRecord:
        """转换为使用量记录"""
        return UsageRecord(
            id=UsageRecord.generate_id(),
            api_key_id=api_key_id,
            model=self.model,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            total_tokens=self.total_tokens,
            latency_ms=self.latency_ms,
            timestamp=__import__('datetime').datetime.now(),
            success=True,
        )



@dataclass
class LLMService:
    """LLM 服务层
    
    封装 LiteLLM 调用，提供统一的接口访问多种 LLM 后端。
    支持同步和异步调用、流式响应、代理配置集成。
    
    Attributes:
        config: 网关配置
        router: 模型路由器
        proxy_manager: 代理管理器
        _async_clients: 异步 HTTP 客户端缓存
        _sync_clients: 同步 HTTP 客户端缓存
    """
    config: GatewayConfig
    router: Optional[ModelRouter] = None
    proxy_manager: Optional[ProxyManager] = None
    _async_clients: Dict[str, httpx.AsyncClient] = field(default_factory=dict, repr=False)
    _sync_clients: Dict[str, httpx.Client] = field(default_factory=dict, repr=False)
    
    # 默认超时时间（秒）
    DEFAULT_TIMEOUT: float = 60.0
    
    def __post_init__(self):
        """初始化后处理"""
        if self.router is None:
            self.router = ModelRouter(config=self.config)
        if self.proxy_manager is None:
            self.proxy_manager = ProxyManager(config=self.config)
    
    # ==================== 客户端管理 ====================
    
    def _get_backend_api_url(self, backend: BackendConfig, endpoint: str) -> str:
        """获取后端 API URL
        
        Args:
            backend: 后端配置
            endpoint: API 端点路径
            
        Returns:
            完整的 API URL
        """
        # 根据 provider 确定默认 base URL
        default_bases = {
            "openai": "https://api.openai.com/v1",
            "anthropic": "https://api.anthropic.com/v1",
            "deepseek": "https://api.deepseek.com/v1",
            "gemini": "https://generativelanguage.googleapis.com/v1beta",
            "azure": "",  # Azure 需要自定义
        }
        
        base_url = backend.api_base or default_bases.get(backend.provider, "")
        if not base_url:
            raise LLMServiceError(f"No API base URL for provider '{backend.provider}'")
        
        return f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}"
    
    def _get_gemini_api_url(self, backend: BackendConfig, model: str, action: str = "generateContent") -> str:
        """获取 Gemini API URL
        
        Gemini API 使用不同的 URL 格式：
        https://generativelanguage.googleapis.com/v1beta/models/{model}:{action}?key={api_key}
        
        Args:
            backend: 后端配置
            model: 模型名称
            action: API 动作（generateContent, streamGenerateContent）
            
        Returns:
            完整的 API URL（包含 API key）
        """
        base_url = backend.api_base or "https://generativelanguage.googleapis.com/v1beta"
        return f"{base_url.rstrip('/')}/models/{model}:{action}?key={backend.api_key}"
    
    def _get_backend_headers(self, backend: BackendConfig) -> Dict[str, str]:
        """获取后端请求头
        
        Args:
            backend: 后端配置
            
        Returns:
            请求头字典
        """
        headers = {
            "Content-Type": "application/json",
        }
        
        # 根据 provider 设置认证头
        if backend.provider == "anthropic":
            headers["x-api-key"] = backend.api_key
            headers["anthropic-version"] = "2023-06-01"
        elif backend.provider == "gemini":
            # Gemini 使用 URL 参数认证，不需要 Authorization header
            pass
        else:
            # OpenAI 兼容格式
            headers["Authorization"] = f"Bearer {backend.api_key}"
        
        return headers
    
    async def _get_async_client(
        self, 
        backend: BackendConfig,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> httpx.AsyncClient:
        """获取或创建异步 HTTP 客户端
        
        Args:
            backend: 后端配置
            timeout: 超时时间
            
        Returns:
            httpx.AsyncClient 实例
        """
        if backend.name not in self._async_clients:
            # 获取代理配置
            proxy_url = self.proxy_manager.get_proxy_for_backend(backend.name)
            
            self._async_clients[backend.name] = httpx.AsyncClient(
                proxy=proxy_url,
                timeout=httpx.Timeout(timeout),
                follow_redirects=True,
            )
        
        return self._async_clients[backend.name]
    
    def _get_sync_client(
        self, 
        backend: BackendConfig,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> httpx.Client:
        """获取或创建同步 HTTP 客户端
        
        Args:
            backend: 后端配置
            timeout: 超时时间
            
        Returns:
            httpx.Client 实例
        """
        if backend.name not in self._sync_clients:
            # 获取代理配置
            proxy_url = self.proxy_manager.get_proxy_for_backend(backend.name)
            
            self._sync_clients[backend.name] = httpx.Client(
                proxy=proxy_url,
                timeout=httpx.Timeout(timeout),
                follow_redirects=True,
            )
        
        return self._sync_clients[backend.name]
    
    # ==================== OpenAI Chat Completion ====================
    
    async def chat_completion(
        self,
        request: ChatCompletionRequest,
        enable_failover: bool = True,
    ) -> LLMCallResult:
        """异步 Chat Completion 调用
        
        Args:
            request: Chat Completion 请求
            enable_failover: 是否启用故障转移
            
        Returns:
            LLM 调用结果
            
        Raises:
            LLMServiceError: 调用失败
        """
        start_time = time.time()
        excluded_backends: Set[str] = set()
        last_error: Optional[Exception] = None
        
        while True:
            # 路由到后端
            try:
                if enable_failover:
                    route_result = await self.router.route_with_failover(
                        request.model, 
                        excluded_backends
                    )
                else:
                    route_result = await self.router.route(request.model)
            except Exception as e:
                if last_error:
                    raise last_error
                raise LLMServiceError(f"Routing failed: {e}")
            
            backend = route_result.backend
            
            try:
                # 增加连接计数
                self.router.increment_connections(backend.name)
                
                # 执行调用
                result = await self._do_chat_completion(
                    request=request,
                    backend=backend,
                    route_result=route_result,
                    start_time=start_time,
                )
                
                # 记录成功
                self.router.record_success(backend.name)
                
                return result
                
            except Exception as e:
                # 记录失败
                self.router.record_failure(backend.name)
                last_error = e
                
                if enable_failover:
                    excluded_backends.add(backend.name)
                    # 继续尝试其他后端
                    continue
                else:
                    raise
                    
            finally:
                # 减少连接计数
                self.router.decrement_connections(backend.name)
    
    async def _do_chat_completion(
        self,
        request: ChatCompletionRequest,
        backend: BackendConfig,
        route_result: RouteResult,
        start_time: float,
    ) -> LLMCallResult:
        """执行 Chat Completion 调用
        
        Args:
            request: 请求
            backend: 后端配置
            route_result: 路由结果
            start_time: 开始时间
            
        Returns:
            调用结果
        """
        # Gemini 使用不同的 API 格式
        if backend.provider == "gemini":
            return await self._do_gemini_chat_completion(
                request=request,
                backend=backend,
                route_result=route_result,
                start_time=start_time,
            )
        
        client = await self._get_async_client(backend)
        url = self._get_backend_api_url(backend, "chat/completions")
        headers = self._get_backend_headers(backend)
        
        # 构建请求体，使用路由后的模型名称
        body = request.model_dump(exclude_none=True)
        body["model"] = route_result.model
        body["stream"] = False  # 非流式
        
        try:
            response = await client.post(url, headers=headers, json=body)
            response.raise_for_status()
            
            data = response.json()
            latency_ms = (time.time() - start_time) * 1000
            
            # 解析响应
            chat_response = self._parse_chat_completion_response(data, route_result.model)
            
            # 提取 token 使用量
            usage = data.get("usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)
            
            return LLMCallResult(
                response=chat_response,
                backend_name=backend.name,
                model=route_result.model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
                is_failover=route_result.is_failover,
            )
            
        except httpx.ProxyError as e:
            proxy_url = self.proxy_manager.get_proxy_for_backend(backend.name)
            raise ProxyConnectionFailedError(proxy_url or "unknown", e)
        except httpx.HTTPStatusError as e:
            raise BackendError(
                backend.name, 
                self._parse_error_response(e.response),
                e.response.status_code
            )
        except httpx.RequestError as e:
            raise BackendError(backend.name, str(e))
    
    def _parse_chat_completion_response(
        self, 
        data: Dict[str, Any],
        model: str,
    ) -> ChatCompletionResponse:
        """解析 Chat Completion 响应
        
        Args:
            data: 响应数据
            model: 模型名称
            
        Returns:
            ChatCompletionResponse 实例
        """
        choices = []
        for choice_data in data.get("choices", []):
            message_data = choice_data.get("message", {})
            message = ChatMessage(
                role=message_data.get("role", "assistant"),
                content=message_data.get("content"),
                function_call=message_data.get("function_call"),
                tool_calls=message_data.get("tool_calls"),
            )
            choices.append(ChatCompletionChoice(
                index=choice_data.get("index", 0),
                message=message,
                finish_reason=choice_data.get("finish_reason"),
            ))
        
        usage_data = data.get("usage", {})
        usage = UsageInfo(
            prompt_tokens=usage_data.get("prompt_tokens", 0),
            completion_tokens=usage_data.get("completion_tokens", 0),
            total_tokens=usage_data.get("total_tokens", 0),
        ) if usage_data else None
        
        return ChatCompletionResponse(
            id=data.get("id", f"chatcmpl-{uuid.uuid4().hex[:8]}"),
            created=data.get("created", int(time.time())),
            model=model,
            choices=choices,
            usage=usage,
            system_fingerprint=data.get("system_fingerprint"),
        )

    # ==================== 流式响应 ====================
    
    async def chat_completion_stream(
        self,
        request: ChatCompletionRequest,
        enable_failover: bool = True,
    ) -> AsyncGenerator[ChatCompletionStreamResponse, None]:
        """异步流式 Chat Completion 调用
        
        Args:
            request: Chat Completion 请求
            enable_failover: 是否启用故障转移
            
        Yields:
            流式响应块
            
        Raises:
            LLMServiceError: 调用失败
        """
        excluded_backends: Set[str] = set()
        last_error: Optional[Exception] = None
        
        while True:
            # 路由到后端
            try:
                if enable_failover:
                    route_result = await self.router.route_with_failover(
                        request.model, 
                        excluded_backends
                    )
                else:
                    route_result = await self.router.route(request.model)
            except Exception as e:
                if last_error:
                    raise last_error
                raise LLMServiceError(f"Routing failed: {e}")
            
            backend = route_result.backend
            
            try:
                # 增加连接计数
                self.router.increment_connections(backend.name)
                
                # 执行流式调用
                async for chunk in self._do_chat_completion_stream(
                    request=request,
                    backend=backend,
                    route_result=route_result,
                ):
                    yield chunk
                
                # 记录成功
                self.router.record_success(backend.name)
                return
                
            except Exception as e:
                # 记录失败
                self.router.record_failure(backend.name)
                last_error = e
                
                if enable_failover:
                    excluded_backends.add(backend.name)
                    continue
                else:
                    raise
                    
            finally:
                self.router.decrement_connections(backend.name)
    
    async def _do_chat_completion_stream(
        self,
        request: ChatCompletionRequest,
        backend: BackendConfig,
        route_result: RouteResult,
    ) -> AsyncGenerator[ChatCompletionStreamResponse, None]:
        """执行流式 Chat Completion 调用
        
        Args:
            request: 请求
            backend: 后端配置
            route_result: 路由结果
            
        Yields:
            流式响应块
        """
        # Gemini 使用不同的流式 API
        if backend.provider == "gemini":
            async for chunk in self._do_gemini_chat_completion_stream(
                request=request,
                backend=backend,
                route_result=route_result,
            ):
                yield chunk
            return
        
        client = await self._get_async_client(backend)
        url = self._get_backend_api_url(backend, "chat/completions")
        headers = self._get_backend_headers(backend)
        
        # 构建请求体
        body = request.model_dump(exclude_none=True)
        body["model"] = route_result.model
        body["stream"] = True
        
        response_id = f"chatcmpl-{uuid.uuid4().hex[:8]}"
        created = int(time.time())
        
        try:
            async with client.stream("POST", url, headers=headers, json=body) as response:
                response.raise_for_status()
                
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    
                    # SSE 格式: data: {...}
                    if line.startswith("data: "):
                        data_str = line[6:]
                        
                        if data_str == "[DONE]":
                            break
                        
                        try:
                            data = json.loads(data_str)
                            chunk = self._parse_stream_chunk(
                                data, 
                                response_id, 
                                created, 
                                route_result.model
                            )
                            if chunk:
                                yield chunk
                        except json.JSONDecodeError:
                            continue
                            
        except httpx.ProxyError as e:
            proxy_url = self.proxy_manager.get_proxy_for_backend(backend.name)
            raise ProxyConnectionFailedError(proxy_url or "unknown", e)
        except httpx.HTTPStatusError as e:
            raise BackendError(
                backend.name,
                self._parse_error_response(e.response),
                e.response.status_code
            )
        except httpx.RequestError as e:
            raise BackendError(backend.name, str(e))
    
    def _parse_stream_chunk(
        self,
        data: Dict[str, Any],
        response_id: str,
        created: int,
        model: str,
    ) -> Optional[ChatCompletionStreamResponse]:
        """解析流式响应块
        
        Args:
            data: 响应数据
            response_id: 响应 ID
            created: 创建时间戳
            model: 模型名称
            
        Returns:
            ChatCompletionStreamResponse 或 None
        """
        choices = data.get("choices", [])
        if not choices:
            return None
        
        stream_choices = []
        for choice_data in choices:
            delta_data = choice_data.get("delta", {})
            delta = ChatMessage(
                role=delta_data.get("role", "assistant") if delta_data.get("role") else "assistant",
                content=delta_data.get("content"),
                function_call=delta_data.get("function_call"),
                tool_calls=delta_data.get("tool_calls"),
            )
            stream_choices.append(ChatCompletionStreamChoice(
                index=choice_data.get("index", 0),
                delta=delta,
                finish_reason=choice_data.get("finish_reason"),
            ))
        
        return ChatCompletionStreamResponse(
            id=data.get("id", response_id),
            created=data.get("created", created),
            model=model,
            choices=stream_choices,
            system_fingerprint=data.get("system_fingerprint"),
        )
    
    # ==================== 同步调用 ====================
    
    def chat_completion_sync(
        self,
        request: ChatCompletionRequest,
        enable_failover: bool = True,
    ) -> LLMCallResult:
        """同步 Chat Completion 调用
        
        Args:
            request: Chat Completion 请求
            enable_failover: 是否启用故障转移
            
        Returns:
            LLM 调用结果
            
        Raises:
            LLMServiceError: 调用失败
        """
        start_time = time.time()
        excluded_backends: Set[str] = set()
        last_error: Optional[Exception] = None
        
        while True:
            # 同步路由（使用 asyncio.run 包装）
            try:
                if enable_failover:
                    route_result = asyncio.get_event_loop().run_until_complete(
                        self.router.route_with_failover(request.model, excluded_backends)
                    )
                else:
                    route_result = asyncio.get_event_loop().run_until_complete(
                        self.router.route(request.model)
                    )
            except RuntimeError:
                # 如果没有事件循环，创建新的
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    if enable_failover:
                        route_result = loop.run_until_complete(
                            self.router.route_with_failover(request.model, excluded_backends)
                        )
                    else:
                        route_result = loop.run_until_complete(
                            self.router.route(request.model)
                        )
                finally:
                    loop.close()
            except Exception as e:
                if last_error:
                    raise last_error
                raise LLMServiceError(f"Routing failed: {e}")
            
            backend = route_result.backend
            
            try:
                self.router.increment_connections(backend.name)
                
                result = self._do_chat_completion_sync(
                    request=request,
                    backend=backend,
                    route_result=route_result,
                    start_time=start_time,
                )
                
                self.router.record_success(backend.name)
                return result
                
            except Exception as e:
                self.router.record_failure(backend.name)
                last_error = e
                
                if enable_failover:
                    excluded_backends.add(backend.name)
                    continue
                else:
                    raise
                    
            finally:
                self.router.decrement_connections(backend.name)
    
    def _do_chat_completion_sync(
        self,
        request: ChatCompletionRequest,
        backend: BackendConfig,
        route_result: RouteResult,
        start_time: float,
    ) -> LLMCallResult:
        """执行同步 Chat Completion 调用"""
        client = self._get_sync_client(backend)
        url = self._get_backend_api_url(backend, "chat/completions")
        headers = self._get_backend_headers(backend)
        
        body = request.model_dump(exclude_none=True)
        body["model"] = route_result.model
        body["stream"] = False
        
        try:
            response = client.post(url, headers=headers, json=body)
            response.raise_for_status()
            
            data = response.json()
            latency_ms = (time.time() - start_time) * 1000
            
            chat_response = self._parse_chat_completion_response(data, route_result.model)
            
            usage = data.get("usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)
            
            return LLMCallResult(
                response=chat_response,
                backend_name=backend.name,
                model=route_result.model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
                is_failover=route_result.is_failover,
            )
            
        except httpx.ProxyError as e:
            proxy_url = self.proxy_manager.get_proxy_for_backend(backend.name)
            raise ProxyConnectionFailedError(proxy_url or "unknown", e)
        except httpx.HTTPStatusError as e:
            raise BackendError(
                backend.name,
                self._parse_error_response(e.response),
                e.response.status_code
            )
        except httpx.RequestError as e:
            raise BackendError(backend.name, str(e))

    # ==================== 同步流式响应 ====================
    
    def chat_completion_stream_sync(
        self,
        request: ChatCompletionRequest,
        enable_failover: bool = True,
    ) -> Generator[ChatCompletionStreamResponse, None, None]:
        """同步流式 Chat Completion 调用
        
        Args:
            request: Chat Completion 请求
            enable_failover: 是否启用故障转移
            
        Yields:
            流式响应块
            
        Raises:
            LLMServiceError: 调用失败
        """
        excluded_backends: Set[str] = set()
        last_error: Optional[Exception] = None
        
        while True:
            # 同步路由
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    if enable_failover:
                        route_result = loop.run_until_complete(
                            self.router.route_with_failover(request.model, excluded_backends)
                        )
                    else:
                        route_result = loop.run_until_complete(
                            self.router.route(request.model)
                        )
                finally:
                    loop.close()
            except Exception as e:
                if last_error:
                    raise last_error
                raise LLMServiceError(f"Routing failed: {e}")
            
            backend = route_result.backend
            
            try:
                self.router.increment_connections(backend.name)
                
                for chunk in self._do_chat_completion_stream_sync(
                    request=request,
                    backend=backend,
                    route_result=route_result,
                ):
                    yield chunk
                
                self.router.record_success(backend.name)
                return
                
            except Exception as e:
                self.router.record_failure(backend.name)
                last_error = e
                
                if enable_failover:
                    excluded_backends.add(backend.name)
                    continue
                else:
                    raise
                    
            finally:
                self.router.decrement_connections(backend.name)
    
    def _do_chat_completion_stream_sync(
        self,
        request: ChatCompletionRequest,
        backend: BackendConfig,
        route_result: RouteResult,
    ) -> Generator[ChatCompletionStreamResponse, None, None]:
        """执行同步流式 Chat Completion 调用"""
        client = self._get_sync_client(backend)
        url = self._get_backend_api_url(backend, "chat/completions")
        headers = self._get_backend_headers(backend)
        
        body = request.model_dump(exclude_none=True)
        body["model"] = route_result.model
        body["stream"] = True
        
        response_id = f"chatcmpl-{uuid.uuid4().hex[:8]}"
        created = int(time.time())
        
        try:
            with client.stream("POST", url, headers=headers, json=body) as response:
                response.raise_for_status()
                
                for line in response.iter_lines():
                    if not line:
                        continue
                    
                    if line.startswith("data: "):
                        data_str = line[6:]
                        
                        if data_str == "[DONE]":
                            break
                        
                        try:
                            data = json.loads(data_str)
                            chunk = self._parse_stream_chunk(
                                data,
                                response_id,
                                created,
                                route_result.model
                            )
                            if chunk:
                                yield chunk
                        except json.JSONDecodeError:
                            continue
                            
        except httpx.ProxyError as e:
            proxy_url = self.proxy_manager.get_proxy_for_backend(backend.name)
            raise ProxyConnectionFailedError(proxy_url or "unknown", e)
        except httpx.HTTPStatusError as e:
            raise BackendError(
                backend.name,
                self._parse_error_response(e.response),
                e.response.status_code
            )
        except httpx.RequestError as e:
            raise BackendError(backend.name, str(e))
    
    # ==================== Anthropic Messages API ====================
    
    async def anthropic_messages(
        self,
        request: AnthropicMessagesRequest,
        enable_failover: bool = True,
    ) -> LLMCallResult:
        """异步 Anthropic Messages 调用
        
        Args:
            request: Anthropic Messages 请求
            enable_failover: 是否启用故障转移
            
        Returns:
            LLM 调用结果
            
        Raises:
            LLMServiceError: 调用失败
        """
        start_time = time.time()
        excluded_backends: Set[str] = set()
        last_error: Optional[Exception] = None
        
        while True:
            try:
                if enable_failover:
                    route_result = await self.router.route_with_failover(
                        request.model,
                        excluded_backends
                    )
                else:
                    route_result = await self.router.route(request.model)
            except Exception as e:
                if last_error:
                    raise last_error
                raise LLMServiceError(f"Routing failed: {e}")
            
            backend = route_result.backend
            
            try:
                self.router.increment_connections(backend.name)
                
                result = await self._do_anthropic_messages(
                    request=request,
                    backend=backend,
                    route_result=route_result,
                    start_time=start_time,
                )
                
                self.router.record_success(backend.name)
                return result
                
            except Exception as e:
                self.router.record_failure(backend.name)
                last_error = e
                
                if enable_failover:
                    excluded_backends.add(backend.name)
                    continue
                else:
                    raise
                    
            finally:
                self.router.decrement_connections(backend.name)
    
    async def _do_anthropic_messages(
        self,
        request: AnthropicMessagesRequest,
        backend: BackendConfig,
        route_result: RouteResult,
        start_time: float,
    ) -> LLMCallResult:
        """执行 Anthropic Messages 调用"""
        client = await self._get_async_client(backend)
        url = self._get_backend_api_url(backend, "messages")
        headers = self._get_backend_headers(backend)
        
        body = request.model_dump(exclude_none=True)
        body["model"] = route_result.model
        body["stream"] = False
        
        try:
            response = await client.post(url, headers=headers, json=body)
            response.raise_for_status()
            
            data = response.json()
            latency_ms = (time.time() - start_time) * 1000
            
            anthropic_response = self._parse_anthropic_response(data, route_result.model)
            
            usage = data.get("usage", {})
            input_tokens = usage.get("input_tokens", 0)
            output_tokens = usage.get("output_tokens", 0)
            
            return LLMCallResult(
                response=anthropic_response,
                backend_name=backend.name,
                model=route_result.model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
                is_failover=route_result.is_failover,
            )
            
        except httpx.ProxyError as e:
            proxy_url = self.proxy_manager.get_proxy_for_backend(backend.name)
            raise ProxyConnectionFailedError(proxy_url or "unknown", e)
        except httpx.HTTPStatusError as e:
            raise BackendError(
                backend.name,
                self._parse_error_response(e.response),
                e.response.status_code
            )
        except httpx.RequestError as e:
            raise BackendError(backend.name, str(e))
    
    def _parse_anthropic_response(
        self,
        data: Dict[str, Any],
        model: str,
    ) -> AnthropicMessagesResponse:
        """解析 Anthropic Messages 响应"""
        content_blocks = []
        for block_data in data.get("content", []):
            content_blocks.append(AnthropicContentBlock(
                type=block_data.get("type", "text"),
                text=block_data.get("text"),
                source=block_data.get("source"),
                id=block_data.get("id"),
                name=block_data.get("name"),
                input=block_data.get("input"),
                tool_use_id=block_data.get("tool_use_id"),
                content=block_data.get("content"),
            ))
        
        usage_data = data.get("usage", {})
        usage = AnthropicUsage(
            input_tokens=usage_data.get("input_tokens", 0),
            output_tokens=usage_data.get("output_tokens", 0),
        )
        
        return AnthropicMessagesResponse(
            id=data.get("id", f"msg_{uuid.uuid4().hex[:8]}"),
            content=content_blocks,
            model=model,
            stop_reason=data.get("stop_reason"),
            stop_sequence=data.get("stop_sequence"),
            usage=usage,
        )

    # ==================== Anthropic 流式响应 ====================
    
    async def anthropic_messages_stream(
        self,
        request: AnthropicMessagesRequest,
        enable_failover: bool = True,
    ) -> AsyncGenerator[AnthropicStreamEvent, None]:
        """异步流式 Anthropic Messages 调用
        
        Args:
            request: Anthropic Messages 请求
            enable_failover: 是否启用故障转移
            
        Yields:
            流式事件
            
        Raises:
            LLMServiceError: 调用失败
        """
        excluded_backends: Set[str] = set()
        last_error: Optional[Exception] = None
        
        while True:
            try:
                if enable_failover:
                    route_result = await self.router.route_with_failover(
                        request.model,
                        excluded_backends
                    )
                else:
                    route_result = await self.router.route(request.model)
            except Exception as e:
                if last_error:
                    raise last_error
                raise LLMServiceError(f"Routing failed: {e}")
            
            backend = route_result.backend
            
            try:
                self.router.increment_connections(backend.name)
                
                async for event in self._do_anthropic_messages_stream(
                    request=request,
                    backend=backend,
                    route_result=route_result,
                ):
                    yield event
                
                self.router.record_success(backend.name)
                return
                
            except Exception as e:
                self.router.record_failure(backend.name)
                last_error = e
                
                if enable_failover:
                    excluded_backends.add(backend.name)
                    continue
                else:
                    raise
                    
            finally:
                self.router.decrement_connections(backend.name)
    
    async def _do_anthropic_messages_stream(
        self,
        request: AnthropicMessagesRequest,
        backend: BackendConfig,
        route_result: RouteResult,
    ) -> AsyncGenerator[AnthropicStreamEvent, None]:
        """执行流式 Anthropic Messages 调用"""
        client = await self._get_async_client(backend)
        url = self._get_backend_api_url(backend, "messages")
        headers = self._get_backend_headers(backend)
        
        body = request.model_dump(exclude_none=True)
        body["model"] = route_result.model
        body["stream"] = True
        
        try:
            async with client.stream("POST", url, headers=headers, json=body) as response:
                response.raise_for_status()
                
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    
                    # Anthropic SSE 格式
                    if line.startswith("event: "):
                        event_type = line[7:]
                        continue
                    
                    if line.startswith("data: "):
                        data_str = line[6:]
                        
                        try:
                            data = json.loads(data_str)
                            event = self._parse_anthropic_stream_event(data)
                            if event:
                                yield event
                        except json.JSONDecodeError:
                            continue
                            
        except httpx.ProxyError as e:
            proxy_url = self.proxy_manager.get_proxy_for_backend(backend.name)
            raise ProxyConnectionFailedError(proxy_url or "unknown", e)
        except httpx.HTTPStatusError as e:
            raise BackendError(
                backend.name,
                self._parse_error_response(e.response),
                e.response.status_code
            )
        except httpx.RequestError as e:
            raise BackendError(backend.name, str(e))
    
    def _parse_anthropic_stream_event(
        self,
        data: Dict[str, Any],
    ) -> Optional[AnthropicStreamEvent]:
        """解析 Anthropic 流式事件"""
        event_type = data.get("type", "")
        
        if not event_type:
            return None
        
        content_block = None
        if "content_block" in data:
            block_data = data["content_block"]
            content_block = AnthropicContentBlock(
                type=block_data.get("type", "text"),
                text=block_data.get("text"),
            )
        
        usage = None
        if "usage" in data:
            usage_data = data["usage"]
            usage = AnthropicUsage(
                input_tokens=usage_data.get("input_tokens", 0),
                output_tokens=usage_data.get("output_tokens", 0),
            )
        
        return AnthropicStreamEvent(
            type=event_type,
            index=data.get("index"),
            content_block=content_block,
            delta=data.get("delta"),
            message=data.get("message"),
            usage=usage,
        )
    
    # ==================== Completion API (Legacy) ====================
    
    async def completion(
        self,
        request: CompletionRequest,
        enable_failover: bool = True,
    ) -> LLMCallResult:
        """异步 Completion 调用（旧版 API）
        
        Args:
            request: Completion 请求
            enable_failover: 是否启用故障转移
            
        Returns:
            LLM 调用结果
        """
        start_time = time.time()
        excluded_backends: Set[str] = set()
        last_error: Optional[Exception] = None
        
        while True:
            try:
                if enable_failover:
                    route_result = await self.router.route_with_failover(
                        request.model,
                        excluded_backends
                    )
                else:
                    route_result = await self.router.route(request.model)
            except Exception as e:
                if last_error:
                    raise last_error
                raise LLMServiceError(f"Routing failed: {e}")
            
            backend = route_result.backend
            
            try:
                self.router.increment_connections(backend.name)
                
                result = await self._do_completion(
                    request=request,
                    backend=backend,
                    route_result=route_result,
                    start_time=start_time,
                )
                
                self.router.record_success(backend.name)
                return result
                
            except Exception as e:
                self.router.record_failure(backend.name)
                last_error = e
                
                if enable_failover:
                    excluded_backends.add(backend.name)
                    continue
                else:
                    raise
                    
            finally:
                self.router.decrement_connections(backend.name)
    
    async def _do_completion(
        self,
        request: CompletionRequest,
        backend: BackendConfig,
        route_result: RouteResult,
        start_time: float,
    ) -> LLMCallResult:
        """执行 Completion 调用"""
        client = await self._get_async_client(backend)
        url = self._get_backend_api_url(backend, "completions")
        headers = self._get_backend_headers(backend)
        
        body = request.model_dump(exclude_none=True)
        body["model"] = route_result.model
        body["stream"] = False
        
        try:
            response = await client.post(url, headers=headers, json=body)
            response.raise_for_status()
            
            data = response.json()
            latency_ms = (time.time() - start_time) * 1000
            
            completion_response = self._parse_completion_response(data, route_result.model)
            
            usage = data.get("usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)
            
            return LLMCallResult(
                response=completion_response,
                backend_name=backend.name,
                model=route_result.model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
                is_failover=route_result.is_failover,
            )
            
        except httpx.ProxyError as e:
            proxy_url = self.proxy_manager.get_proxy_for_backend(backend.name)
            raise ProxyConnectionFailedError(proxy_url or "unknown", e)
        except httpx.HTTPStatusError as e:
            raise BackendError(
                backend.name,
                self._parse_error_response(e.response),
                e.response.status_code
            )
        except httpx.RequestError as e:
            raise BackendError(backend.name, str(e))
    
    def _parse_completion_response(
        self,
        data: Dict[str, Any],
        model: str,
    ) -> CompletionResponse:
        """解析 Completion 响应"""
        choices = []
        for choice_data in data.get("choices", []):
            choices.append(CompletionChoice(
                text=choice_data.get("text", ""),
                index=choice_data.get("index", 0),
                logprobs=choice_data.get("logprobs"),
                finish_reason=choice_data.get("finish_reason"),
            ))
        
        usage_data = data.get("usage", {})
        usage = UsageInfo(
            prompt_tokens=usage_data.get("prompt_tokens", 0),
            completion_tokens=usage_data.get("completion_tokens", 0),
            total_tokens=usage_data.get("total_tokens", 0),
        ) if usage_data else None
        
        return CompletionResponse(
            id=data.get("id", f"cmpl-{uuid.uuid4().hex[:8]}"),
            created=data.get("created", int(time.time())),
            model=model,
            choices=choices,
            usage=usage,
        )

    # ==================== Gemini API 支持 ====================
    
    def _convert_openai_to_gemini(
        self,
        request: ChatCompletionRequest,
    ) -> Dict[str, Any]:
        """将 OpenAI Chat Completion 请求转换为 Gemini 格式
        
        Gemini API 使用不同的请求格式：
        - contents: 消息列表，每个消息有 role 和 parts
        - generationConfig: 生成配置（temperature, maxOutputTokens 等）
        - systemInstruction: 系统指令（可选）
        
        Args:
            request: OpenAI Chat Completion 请求
            
        Returns:
            Gemini API 请求体字典
        """
        contents = []
        system_instruction = None
        
        for msg in request.messages:
            role = msg.role
            content = msg.content or ""
            
            # Gemini 使用 "user" 和 "model" 作为角色
            if role == "system":
                # 系统消息作为 systemInstruction
                system_instruction = {"parts": [{"text": content}]}
                continue
            elif role == "assistant":
                role = "model"
            elif role == "user":
                role = "user"
            else:
                # 其他角色映射为 user
                role = "user"
            
            contents.append({
                "role": role,
                "parts": [{"text": content}]
            })
        
        # 构建请求体
        body: Dict[str, Any] = {
            "contents": contents,
        }
        
        # 添加系统指令
        if system_instruction:
            body["systemInstruction"] = system_instruction
        
        # 添加生成配置
        generation_config: Dict[str, Any] = {}
        
        if request.temperature is not None:
            generation_config["temperature"] = request.temperature
        
        if request.max_tokens is not None:
            generation_config["maxOutputTokens"] = request.max_tokens
        
        if request.top_p is not None:
            generation_config["topP"] = request.top_p
        
        if request.stop is not None:
            if isinstance(request.stop, str):
                generation_config["stopSequences"] = [request.stop]
            else:
                generation_config["stopSequences"] = request.stop
        
        if generation_config:
            body["generationConfig"] = generation_config
        
        return body
    
    def _parse_gemini_response(
        self,
        data: Dict[str, Any],
        model: str,
    ) -> ChatCompletionResponse:
        """解析 Gemini API 响应为 OpenAI 格式
        
        Gemini 响应格式：
        {
            "candidates": [{
                "content": {
                    "parts": [{"text": "..."}],
                    "role": "model"
                },
                "finishReason": "STOP",
                ...
            }],
            "usageMetadata": {
                "promptTokenCount": 10,
                "candidatesTokenCount": 20,
                "totalTokenCount": 30
            }
        }
        
        Args:
            data: Gemini API 响应数据
            model: 模型名称
            
        Returns:
            OpenAI 格式的 ChatCompletionResponse
        """
        choices = []
        
        for i, candidate in enumerate(data.get("candidates", [])):
            content_data = candidate.get("content", {})
            parts = content_data.get("parts", [])
            
            # 合并所有 parts 的文本
            text_content = ""
            for part in parts:
                if "text" in part:
                    text_content += part["text"]
            
            # 转换 finishReason
            finish_reason_map = {
                "STOP": "stop",
                "MAX_TOKENS": "length",
                "SAFETY": "content_filter",
                "RECITATION": "content_filter",
                "OTHER": "stop",
            }
            gemini_finish_reason = candidate.get("finishReason", "STOP")
            finish_reason = finish_reason_map.get(gemini_finish_reason, "stop")
            
            message = ChatMessage(
                role="assistant",
                content=text_content,
            )
            
            choices.append(ChatCompletionChoice(
                index=i,
                message=message,
                finish_reason=finish_reason,
            ))
        
        # 解析 token 使用量
        usage_data = data.get("usageMetadata", {})
        usage = UsageInfo(
            prompt_tokens=usage_data.get("promptTokenCount", 0),
            completion_tokens=usage_data.get("candidatesTokenCount", 0),
            total_tokens=usage_data.get("totalTokenCount", 0),
        ) if usage_data else None
        
        return ChatCompletionResponse(
            id=f"chatcmpl-gemini-{uuid.uuid4().hex[:8]}",
            created=int(time.time()),
            model=model,
            choices=choices,
            usage=usage,
        )
    
    async def _do_gemini_chat_completion(
        self,
        request: ChatCompletionRequest,
        backend: BackendConfig,
        route_result: RouteResult,
        start_time: float,
    ) -> LLMCallResult:
        """执行 Gemini Chat Completion 调用
        
        Args:
            request: 请求
            backend: 后端配置
            route_result: 路由结果
            start_time: 开始时间
            
        Returns:
            调用结果
        """
        client = await self._get_async_client(backend)
        url = self._get_gemini_api_url(backend, route_result.model, "generateContent")
        headers = self._get_backend_headers(backend)
        
        # 转换请求格式
        body = self._convert_openai_to_gemini(request)
        
        try:
            response = await client.post(url, headers=headers, json=body)
            response.raise_for_status()
            
            data = response.json()
            latency_ms = (time.time() - start_time) * 1000
            
            # 解析响应
            chat_response = self._parse_gemini_response(data, route_result.model)
            
            # 提取 token 使用量
            usage_data = data.get("usageMetadata", {})
            input_tokens = usage_data.get("promptTokenCount", 0)
            output_tokens = usage_data.get("candidatesTokenCount", 0)
            
            return LLMCallResult(
                response=chat_response,
                backend_name=backend.name,
                model=route_result.model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
                is_failover=route_result.is_failover,
            )
            
        except httpx.ProxyError as e:
            proxy_url = self.proxy_manager.get_proxy_for_backend(backend.name)
            raise ProxyConnectionFailedError(proxy_url or "unknown", e)
        except httpx.HTTPStatusError as e:
            raise BackendError(
                backend.name,
                self._parse_error_response(e.response),
                e.response.status_code
            )
        except httpx.RequestError as e:
            raise BackendError(backend.name, str(e))
    
    async def _do_gemini_chat_completion_stream(
        self,
        request: ChatCompletionRequest,
        backend: BackendConfig,
        route_result: RouteResult,
    ) -> AsyncGenerator[ChatCompletionStreamResponse, None]:
        """执行 Gemini 流式 Chat Completion 调用
        
        Args:
            request: 请求
            backend: 后端配置
            route_result: 路由结果
            
        Yields:
            流式响应块
        """
        client = await self._get_async_client(backend)
        # 流式使用 streamGenerateContent
        url = self._get_gemini_api_url(backend, route_result.model, "streamGenerateContent")
        # 添加 alt=sse 参数以获取 SSE 格式
        url += "&alt=sse"
        headers = self._get_backend_headers(backend)
        
        # 转换请求格式
        body = self._convert_openai_to_gemini(request)
        
        response_id = f"chatcmpl-gemini-{uuid.uuid4().hex[:8]}"
        created = int(time.time())
        
        try:
            async with client.stream("POST", url, headers=headers, json=body) as response:
                response.raise_for_status()
                
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    
                    # SSE 格式: data: {...}
                    if line.startswith("data: "):
                        data_str = line[6:]
                        
                        if data_str == "[DONE]":
                            break
                        
                        try:
                            data = json.loads(data_str)
                            chunk = self._parse_gemini_stream_chunk(
                                data,
                                response_id,
                                created,
                                route_result.model
                            )
                            if chunk:
                                yield chunk
                        except json.JSONDecodeError:
                            continue
                            
        except httpx.ProxyError as e:
            proxy_url = self.proxy_manager.get_proxy_for_backend(backend.name)
            raise ProxyConnectionFailedError(proxy_url or "unknown", e)
        except httpx.HTTPStatusError as e:
            raise BackendError(
                backend.name,
                self._parse_error_response(e.response),
                e.response.status_code
            )
        except httpx.RequestError as e:
            raise BackendError(backend.name, str(e))
    
    def _parse_gemini_stream_chunk(
        self,
        data: Dict[str, Any],
        response_id: str,
        created: int,
        model: str,
    ) -> Optional[ChatCompletionStreamResponse]:
        """解析 Gemini 流式响应块
        
        Args:
            data: 响应数据
            response_id: 响应 ID
            created: 创建时间戳
            model: 模型名称
            
        Returns:
            ChatCompletionStreamResponse 或 None
        """
        candidates = data.get("candidates", [])
        if not candidates:
            return None
        
        stream_choices = []
        for i, candidate in enumerate(candidates):
            content_data = candidate.get("content", {})
            parts = content_data.get("parts", [])
            
            # 提取文本内容
            text_content = ""
            for part in parts:
                if "text" in part:
                    text_content += part["text"]
            
            # 转换 finishReason
            finish_reason = None
            if "finishReason" in candidate:
                finish_reason_map = {
                    "STOP": "stop",
                    "MAX_TOKENS": "length",
                    "SAFETY": "content_filter",
                    "RECITATION": "content_filter",
                    "OTHER": "stop",
                }
                finish_reason = finish_reason_map.get(candidate["finishReason"], "stop")
            
            delta = ChatMessage(
                role="assistant",
                content=text_content if text_content else None,
            )
            
            stream_choices.append(ChatCompletionStreamChoice(
                index=i,
                delta=delta,
                finish_reason=finish_reason,
            ))
        
        return ChatCompletionStreamResponse(
            id=response_id,
            created=created,
            model=model,
            choices=stream_choices,
        )

    # ==================== 辅助方法 ====================
    
    def _parse_error_response(self, response: httpx.Response) -> str:
        """解析错误响应
        
        Args:
            response: HTTP 响应
            
        Returns:
            错误描述字符串
        """
        try:
            data = response.json()
            
            # OpenAI 格式
            if "error" in data:
                error = data["error"]
                if isinstance(error, dict):
                    return error.get("message", str(error))
                return str(error)
            
            # Anthropic 格式
            if "type" in data and data.get("type") == "error":
                error = data.get("error", {})
                return error.get("message", str(error))
            
            return str(data)
            
        except Exception:
            return response.text[:200] if response.text else "Unknown error"
    
    # ==================== 格式转换 ====================
    
    def convert_openai_to_anthropic(
        self,
        request: ChatCompletionRequest,
    ) -> AnthropicMessagesRequest:
        """将 OpenAI 请求转换为 Anthropic 格式
        
        Args:
            request: OpenAI Chat Completion 请求
            
        Returns:
            Anthropic Messages 请求
        """
        # 提取 system 消息
        system_content = None
        messages = []
        
        for msg in request.messages:
            if msg.role == "system":
                system_content = msg.content
            else:
                from llm_gateway.schemas import AnthropicMessage
                messages.append(AnthropicMessage(
                    role="user" if msg.role == "user" else "assistant",
                    content=msg.content or "",
                ))
        
        return AnthropicMessagesRequest(
            model=request.model,
            messages=messages,
            max_tokens=request.max_tokens or 4096,
            system=system_content,
            temperature=request.temperature,
            top_p=request.top_p,
            stop_sequences=request.stop if isinstance(request.stop, list) else ([request.stop] if request.stop else None),
            stream=request.stream,
        )
    
    def convert_anthropic_to_openai(
        self,
        response: AnthropicMessagesResponse,
    ) -> ChatCompletionResponse:
        """将 Anthropic 响应转换为 OpenAI 格式
        
        Args:
            response: Anthropic Messages 响应
            
        Returns:
            OpenAI Chat Completion 响应
        """
        # 合并所有文本内容
        content_parts = []
        for block in response.content:
            if block.type == "text" and block.text:
                content_parts.append(block.text)
        
        content = "\n".join(content_parts)
        
        message = ChatMessage(
            role="assistant",
            content=content,
        )
        
        choice = ChatCompletionChoice(
            index=0,
            message=message,
            finish_reason=response.stop_reason or "stop",
        )
        
        usage = UsageInfo(
            prompt_tokens=response.usage.input_tokens,
            completion_tokens=response.usage.output_tokens,
            total_tokens=response.usage.input_tokens + response.usage.output_tokens,
        )
        
        return ChatCompletionResponse(
            id=response.id,
            model=response.model,
            choices=[choice],
            usage=usage,
        )
    
    # ==================== 资源管理 ====================
    
    async def close(self) -> None:
        """关闭服务，释放资源"""
        # 关闭异步客户端
        for client in self._async_clients.values():
            await client.aclose()
        self._async_clients.clear()
        
        # 关闭同步客户端
        for client in self._sync_clients.values():
            client.close()
        self._sync_clients.clear()
    
    def close_sync(self) -> None:
        """同步关闭服务"""
        # 关闭同步客户端
        for client in self._sync_clients.values():
            client.close()
        self._sync_clients.clear()
        
        # 异步客户端需要在事件循环中关闭
        if self._async_clients:
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    # 如果事件循环正在运行，创建任务
                    for client in self._async_clients.values():
                        loop.create_task(client.aclose())
                else:
                    # 否则同步关闭
                    for client in self._async_clients.values():
                        loop.run_until_complete(client.aclose())
            except RuntimeError:
                # 没有事件循环，创建新的
                loop = asyncio.new_event_loop()
                for client in self._async_clients.values():
                    loop.run_until_complete(client.aclose())
                loop.close()
            
            self._async_clients.clear()
    
    async def __aenter__(self) -> "LLMService":
        """异步上下文管理器入口"""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """异步上下文管理器出口"""
        await self.close()
    
    def __enter__(self) -> "LLMService":
        """同步上下文管理器入口"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """同步上下文管理器出口"""
        self.close_sync()
    
    # ==================== 工厂方法 ====================
    
    @classmethod
    def from_config(cls, config: GatewayConfig) -> "LLMService":
        """从网关配置创建服务
        
        Args:
            config: 网关配置
            
        Returns:
            LLMService 实例
        """
        return cls(config=config)
    
    @classmethod
    def from_yaml(cls, yaml_path: str) -> "LLMService":
        """从 YAML 配置文件创建服务
        
        Args:
            yaml_path: YAML 文件路径
            
        Returns:
            LLMService 实例
        """
        from llm_gateway.config import ConfigManager
        config_manager = ConfigManager(yaml_path)
        config = config_manager.load()
        return cls(config=config)
