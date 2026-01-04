"""
LiteLLM Gateway Pydantic 请求/响应模型

定义 OpenAI 和 Anthropic 兼容的 API 请求和响应格式。
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field
import time


# =============================================================================
# OpenAI 兼容模型
# =============================================================================

class ChatMessage(BaseModel):
    """聊天消息"""
    role: Literal["system", "user", "assistant", "function", "tool"]
    content: Optional[str] = None
    name: Optional[str] = None
    function_call: Optional[Dict[str, Any]] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None


class FunctionDefinition(BaseModel):
    """函数定义"""
    name: str
    description: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


class ToolDefinition(BaseModel):
    """工具定义"""
    type: Literal["function"] = "function"
    function: FunctionDefinition


class ResponseFormat(BaseModel):
    """响应格式"""
    type: Literal["text", "json_object"] = "text"


class ChatCompletionRequest(BaseModel):
    """OpenAI Chat Completion 请求
    
    兼容 OpenAI /v1/chat/completions 端点格式。
    """
    model: str
    messages: List[ChatMessage]
    temperature: Optional[float] = Field(default=1.0, ge=0.0, le=2.0)
    top_p: Optional[float] = Field(default=1.0, ge=0.0, le=1.0)
    n: Optional[int] = Field(default=1, ge=1)
    stream: Optional[bool] = False
    stop: Optional[Union[str, List[str]]] = None
    max_tokens: Optional[int] = None
    presence_penalty: Optional[float] = Field(default=0.0, ge=-2.0, le=2.0)
    frequency_penalty: Optional[float] = Field(default=0.0, ge=-2.0, le=2.0)
    logit_bias: Optional[Dict[str, float]] = None
    user: Optional[str] = None
    functions: Optional[List[FunctionDefinition]] = None
    function_call: Optional[Union[str, Dict[str, str]]] = None
    tools: Optional[List[ToolDefinition]] = None
    tool_choice: Optional[Union[str, Dict[str, Any]]] = None
    response_format: Optional[ResponseFormat] = None
    seed: Optional[int] = None


class ChatCompletionChoice(BaseModel):
    """Chat Completion 选择"""
    index: int
    message: ChatMessage
    finish_reason: Optional[str] = None
    logprobs: Optional[Dict[str, Any]] = None


class UsageInfo(BaseModel):
    """使用量信息"""
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChatCompletionResponse(BaseModel):
    """OpenAI Chat Completion 响应"""
    id: str
    object: Literal["chat.completion"] = "chat.completion"
    created: int = Field(default_factory=lambda: int(time.time()))
    model: str
    choices: List[ChatCompletionChoice]
    usage: Optional[UsageInfo] = None
    system_fingerprint: Optional[str] = None


class ChatCompletionStreamChoice(BaseModel):
    """Chat Completion 流式选择"""
    index: int
    delta: ChatMessage
    finish_reason: Optional[str] = None
    logprobs: Optional[Dict[str, Any]] = None


class ChatCompletionStreamResponse(BaseModel):
    """OpenAI Chat Completion 流式响应"""
    id: str
    object: Literal["chat.completion.chunk"] = "chat.completion.chunk"
    created: int = Field(default_factory=lambda: int(time.time()))
    model: str
    choices: List[ChatCompletionStreamChoice]
    system_fingerprint: Optional[str] = None


class CompletionRequest(BaseModel):
    """OpenAI Completion 请求（旧版 API）"""
    model: str
    prompt: Union[str, List[str]]
    suffix: Optional[str] = None
    max_tokens: Optional[int] = Field(default=16)
    temperature: Optional[float] = Field(default=1.0, ge=0.0, le=2.0)
    top_p: Optional[float] = Field(default=1.0, ge=0.0, le=1.0)
    n: Optional[int] = Field(default=1, ge=1)
    stream: Optional[bool] = False
    logprobs: Optional[int] = None
    echo: Optional[bool] = False
    stop: Optional[Union[str, List[str]]] = None
    presence_penalty: Optional[float] = Field(default=0.0, ge=-2.0, le=2.0)
    frequency_penalty: Optional[float] = Field(default=0.0, ge=-2.0, le=2.0)
    best_of: Optional[int] = Field(default=1, ge=1)
    logit_bias: Optional[Dict[str, float]] = None
    user: Optional[str] = None


class CompletionChoice(BaseModel):
    """Completion 选择"""
    text: str
    index: int
    logprobs: Optional[Dict[str, Any]] = None
    finish_reason: Optional[str] = None


class CompletionResponse(BaseModel):
    """OpenAI Completion 响应"""
    id: str
    object: Literal["text_completion"] = "text_completion"
    created: int = Field(default_factory=lambda: int(time.time()))
    model: str
    choices: List[CompletionChoice]
    usage: Optional[UsageInfo] = None


class ModelInfo(BaseModel):
    """模型信息"""
    id: str
    object: Literal["model"] = "model"
    created: int = Field(default_factory=lambda: int(time.time()))
    owned_by: str = "organization"


class ModelsResponse(BaseModel):
    """模型列表响应"""
    object: Literal["list"] = "list"
    data: List[ModelInfo]


# =============================================================================
# Anthropic 兼容模型
# =============================================================================

class AnthropicContentBlock(BaseModel):
    """Anthropic 内容块"""
    type: Literal["text", "image", "tool_use", "tool_result"]
    text: Optional[str] = None
    # 图片内容
    source: Optional[Dict[str, Any]] = None
    # 工具调用
    id: Optional[str] = None
    name: Optional[str] = None
    input: Optional[Dict[str, Any]] = None
    # 工具结果
    tool_use_id: Optional[str] = None
    content: Optional[str] = None


class AnthropicMessage(BaseModel):
    """Anthropic 消息"""
    role: Literal["user", "assistant"]
    content: Union[str, List[AnthropicContentBlock]]


class AnthropicToolDefinition(BaseModel):
    """Anthropic 工具定义"""
    name: str
    description: Optional[str] = None
    input_schema: Dict[str, Any]


class AnthropicMessagesRequest(BaseModel):
    """Anthropic Messages 请求
    
    兼容 Anthropic /v1/messages 端点格式。
    """
    model: str
    messages: List[AnthropicMessage]
    max_tokens: int
    system: Optional[str] = None
    temperature: Optional[float] = Field(default=1.0, ge=0.0, le=1.0)
    top_p: Optional[float] = None
    top_k: Optional[int] = None
    stop_sequences: Optional[List[str]] = None
    stream: Optional[bool] = False
    metadata: Optional[Dict[str, Any]] = None
    tools: Optional[List[AnthropicToolDefinition]] = None
    tool_choice: Optional[Dict[str, Any]] = None


class AnthropicUsage(BaseModel):
    """Anthropic 使用量"""
    input_tokens: int
    output_tokens: int


class AnthropicMessagesResponse(BaseModel):
    """Anthropic Messages 响应"""
    id: str
    type: Literal["message"] = "message"
    role: Literal["assistant"] = "assistant"
    content: List[AnthropicContentBlock]
    model: str
    stop_reason: Optional[str] = None
    stop_sequence: Optional[str] = None
    usage: AnthropicUsage


class AnthropicStreamEvent(BaseModel):
    """Anthropic 流式事件"""
    type: str
    index: Optional[int] = None
    content_block: Optional[AnthropicContentBlock] = None
    delta: Optional[Dict[str, Any]] = None
    message: Optional[Dict[str, Any]] = None
    usage: Optional[AnthropicUsage] = None


# =============================================================================
# 错误响应模型
# =============================================================================

class OpenAIErrorDetail(BaseModel):
    """OpenAI 错误详情"""
    message: str
    type: str
    param: Optional[str] = None
    code: Optional[str] = None


class OpenAIErrorResponse(BaseModel):
    """OpenAI 格式错误响应"""
    error: OpenAIErrorDetail


class AnthropicErrorDetail(BaseModel):
    """Anthropic 错误详情"""
    type: str
    message: str


class AnthropicErrorResponse(BaseModel):
    """Anthropic 格式错误响应"""
    type: Literal["error"] = "error"
    error: AnthropicErrorDetail


# =============================================================================
# Admin API 模型
# =============================================================================

class CreateKeyRequest(BaseModel):
    """创建 API 密钥请求"""
    name: str
    permissions: List[str] = Field(default_factory=lambda: ["*"])
    requests_per_minute: Optional[int] = None
    requests_per_day: Optional[int] = None
    tokens_per_minute: Optional[int] = None
    tokens_per_day: Optional[int] = None


class CreateKeyResponse(BaseModel):
    """创建 API 密钥响应"""
    key_id: str
    api_key: str  # 仅在创建时返回明文密钥
    name: str
    created_at: str


class UsageQueryParams(BaseModel):
    """使用量查询参数"""
    api_key_id: Optional[str] = None
    model: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None


class UsageStats(BaseModel):
    """使用量统计"""
    total_requests: int
    successful_requests: int
    failed_requests: int
    total_input_tokens: int
    total_output_tokens: int
    total_tokens: int
    avg_latency_ms: float


class UsageResponse(BaseModel):
    """使用量响应"""
    stats: UsageStats
    by_model: Dict[str, UsageStats]
    by_day: Dict[str, UsageStats]


# =============================================================================
# Health API 模型
# =============================================================================

class BackendHealth(BaseModel):
    """后端健康状态"""
    name: str
    provider: str
    healthy: bool
    latency_ms: Optional[float] = None
    error: Optional[str] = None


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: Literal["healthy", "degraded", "unhealthy"]
    version: str = "0.1.0"
    backends: List[BackendHealth]
