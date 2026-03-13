"""
LLM Client - LLM 调用客户端

支持多种后端：
- OpenAI API
- Ollama 本地模型
- 其他 OpenAI 兼容 API
"""

import os
import json
import httpx
from typing import Optional
from dataclasses import dataclass


@dataclass
class LLMConfig:
    """LLM 配置"""
    api_key: Optional[str]
    base_url: str
    model: str
    timeout: float = 60.0


class LLMClientError(Exception):
    """LLM 调用错误"""
    pass


class LLMClient:
    """LLM 调用客户端"""

    def __init__(self, config: Optional[LLMConfig] = None):
        """
        初始化 LLM 客户端

        Args:
            config: LLM 配置，为 None 时从环境变量读取
        """
        if config is None:
            # 优先使用 LLM_API_KEY，其次使用 OPENAI_API_KEY
            api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
            config = LLMConfig(
                api_key=api_key,
                base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
                model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
                timeout=float(os.getenv("LLM_TIMEOUT", "60.0")),
            )
        
        self.config = config
        
        # 如果没有 API key，记录警告（但允许继续，可能使用不需要 key 的本地服务）
        if not config.api_key and "localhost" not in config.base_url and "127.0.0.1" not in config.base_url:
            print(f"[LLMClient] Warning: No API key configured for {config.base_url}")

    async def chat(
        self, 
        messages: list[dict], 
        temperature: float = 0.7,
        max_tokens: int = 1000,
        response_format: Optional[dict] = None,
    ) -> str:
        """
        调用 chat completion API

        Args:
            messages: 消息列表，格式 [{"role": "user", "content": "..."}]
            temperature: 温度参数
            max_tokens: 最大 token 数
            response_format: 响应格式，如 {"type": "json_object"}

        Returns:
            生成的文本

        Raises:
            LLMClientError: API 调用失败
        """
        headers = {"Content-Type": "application/json"}
        
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        
        if response_format:
            payload["response_format"] = response_format

        try:
            async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                response = await client.post(
                    f"{self.config.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                
                if response.status_code != 200:
                    error_text = response.text[:500]
                    raise LLMClientError(
                        f"LLM API error (status {response.status_code}): {error_text}"
                    )
                
                result = response.json()
                
                if "choices" not in result or len(result["choices"]) == 0:
                    raise LLMClientError(f"Invalid response: {result}")
                
                return result["choices"][0]["message"]["content"]
                
        except httpx.TimeoutException:
            raise LLMClientError(f"LLM API timeout after {self.config.timeout}s")
        except httpx.RequestError as e:
            raise LLMClientError(f"LLM API request error: {e}")
        except json.JSONDecodeError as e:
            raise LLMClientError(f"Failed to parse LLM response: {e}")

    async def chat_json(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        max_tokens: int = 1000,
    ) -> dict:
        """
        调用 chat completion API 并返回 JSON

        Args:
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大 token 数

        Returns:
            解析后的 JSON dict

        Raises:
            LLMClientError: API 调用失败或 JSON 解析失败
        """
        # 尝试使用 response_format: json_object（如果 API 支持）
        try:
            content = await self.chat(
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
        except LLMClientError:
            # 如果不支持 json_object format，降级为普通调用
            content = await self.chat(
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        
        # 尝试解析 JSON
        try:
            # 清理可能的 markdown 代码块
            content = content.strip()
            if content.startswith("```"):
                # 移除 markdown 代码块
                lines = content.split("\n")
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines and lines[-1].strip() == "```":
                    lines = lines[:-1]
                content = "\n".join(lines).strip()
            
            return json.loads(content)
        except json.JSONDecodeError as e:
            raise LLMClientError(f"Failed to parse JSON from LLM response: {e}\nContent: {content[:500]}")


# 单例实例
_client_instance: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """获取 LLM 客户端单例"""
    global _client_instance
    if _client_instance is None:
        _client_instance = LLMClient()
    return _client_instance
