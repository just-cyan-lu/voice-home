from __future__ import annotations

from typing import Any, Dict
from urllib.parse import urlparse, urlunparse

import httpx
import websockets

from .schemas import HAConnectionResult, VoiceConfig


class HAClientError(RuntimeError):
    pass


class HomeAssistantClient:
    def __init__(self, config: VoiceConfig):
        self.config = config

    async def test_connection(self) -> HAConnectionResult:
        if self.config.control_mode == "mock":
            return HAConnectionResult(ok=True, message="当前为 mock 模式，未连接真实 Home Assistant。")
        if not self.config.home_assistant_token:
            return HAConnectionResult(ok=False, message="缺少 Home Assistant 长期访问令牌。")
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(
                    f"{self.config.home_assistant_url.rstrip('/')}/api/",
                    headers=self._headers(),
                )
            if response.status_code == 200:
                return HAConnectionResult(ok=True, message="Home Assistant 连接成功。", details=response.json())
            return HAConnectionResult(
                ok=False,
                message=f"Home Assistant 返回 HTTP {response.status_code}。",
                details={"body": response.text[:500]},
            )
        except Exception as exc:
            return HAConnectionResult(ok=False, message=f"无法连接 Home Assistant：{exc}")

    async def process_conversation(self, text: str) -> Dict[str, Any]:
        if self.config.control_mode == "mock":
            return {
                "conversation_id": "mock-local",
                "response": {
                    "speech": {"plain": {"speech": f"已模拟执行：{text}"}},
                    "card": {},
                    "language": self.config.language,
                },
            }
        if not self.config.home_assistant_token:
            raise HAClientError("缺少 Home Assistant 长期访问令牌。")

        ws_url = self._websocket_url()
        try:
            async with websockets.connect(ws_url, open_timeout=5, close_timeout=2) as websocket:
                auth_required = await websocket.recv()
                if "auth_required" not in auth_required:
                    raise HAClientError("Home Assistant WebSocket 未返回认证请求。")
                await websocket.send_json({"type": "auth", "access_token": self.config.home_assistant_token})
                auth_response = await websocket.recv()
                if "auth_ok" not in auth_response:
                    raise HAClientError("Home Assistant WebSocket 认证失败。")

                await websocket.send_json(
                    {
                        "id": 1,
                        "type": "conversation/process",
                        "text": text,
                        "language": self.config.language,
                    }
                )
                raw = await websocket.recv()
        except AttributeError:
            return await self._process_conversation_compat(text)
        except HAClientError:
            raise
        except Exception as exc:
            raise HAClientError(f"Home Assistant 执行失败：{exc}") from exc

        return self._parse_ws_payload(raw)

    async def _process_conversation_compat(self, text: str) -> Dict[str, Any]:
        import json

        ws_url = self._websocket_url()
        try:
            async with websockets.connect(ws_url, open_timeout=5, close_timeout=2) as websocket:
                auth_required = await websocket.recv()
                if "auth_required" not in auth_required:
                    raise HAClientError("Home Assistant WebSocket 未返回认证请求。")
                await websocket.send(json.dumps({"type": "auth", "access_token": self.config.home_assistant_token}))
                auth_response = await websocket.recv()
                if "auth_ok" not in auth_response:
                    raise HAClientError("Home Assistant WebSocket 认证失败。")
                await websocket.send(
                    json.dumps(
                        {
                            "id": 1,
                            "type": "conversation/process",
                            "text": text,
                            "language": self.config.language,
                        }
                    )
                )
                raw = await websocket.recv()
        except HAClientError:
            raise
        except Exception as exc:
            raise HAClientError(f"Home Assistant 执行失败：{exc}") from exc
        return self._parse_ws_payload(raw)

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.home_assistant_token}",
            "Content-Type": "application/json",
        }

    def _websocket_url(self) -> str:
        parsed = urlparse(self.config.home_assistant_url.rstrip("/"))
        scheme = "wss" if parsed.scheme == "https" else "ws"
        path = "/api/websocket"
        return urlunparse((scheme, parsed.netloc, path, "", "", ""))

    def _parse_ws_payload(self, raw: Any) -> Dict[str, Any]:
        import json

        payload = json.loads(raw) if isinstance(raw, str) else raw
        if not payload.get("success", False):
            raise HAClientError(f"Home Assistant 未能处理命令：{payload.get('error', payload)}")
        result = payload.get("result", {})
        if isinstance(result, dict):
            return result
        return {"result": result}
