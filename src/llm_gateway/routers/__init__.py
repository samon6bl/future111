"""
LiteLLM Gateway Routers

API 端点路由：OpenAI、Anthropic、Admin、Health。
"""

from llm_gateway.routers.openai import router as openai_router
from llm_gateway.routers.anthropic import router as anthropic_router
from llm_gateway.routers.admin import router as admin_router
from llm_gateway.routers.health import router as health_router


__all__ = [
    "openai_router",
    "anthropic_router",
    "admin_router",
    "health_router",
]
