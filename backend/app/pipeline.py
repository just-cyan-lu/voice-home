from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable, List, Optional

from .event_bus import EventBus
from .ha_client import HAClientError, HomeAssistantClient
from .schemas import AppStatus, CommandResult, PendingAction, VoiceConfig
from .settings import ConfigStore, EventLogStore


HAClientFactory = Callable[[VoiceConfig], HomeAssistantClient]


class VoicePipeline:
    def __init__(
        self,
        config_store: ConfigStore,
        event_store: EventLogStore,
        event_bus: EventBus,
        ha_client_factory: HAClientFactory = HomeAssistantClient,
    ) -> None:
        self.config_store = config_store
        self.event_store = event_store
        self.event_bus = event_bus
        self.ha_client_factory = ha_client_factory
        self.listening = False
        self.pending_action: Optional[PendingAction] = None
        self.last_result: Optional[CommandResult] = None

    def status(self) -> AppStatus:
        config = self.config_store.load()
        self._expire_pending_if_needed()
        return AppStatus(
            listening=self.listening,
            wake_word=config.wake_word,
            language=config.language,
            control_mode=config.control_mode,
            stt_provider=config.stt_provider,
            tts_provider=config.tts_provider,
            pending_action=self.pending_action,
            last_result=self.last_result,
        )

    async def set_listening(self, listening: bool) -> AppStatus:
        self.listening = listening
        status = self.status()
        await self.event_bus.broadcast("status", status.model_dump(mode="json"))
        return status

    async def process_text(self, text: str, source: str = "manual") -> CommandResult:
        config = self.config_store.load()
        normalized = self._normalize(text)
        self._expire_pending_if_needed()

        if not normalized:
            return await self._record("ignored", text, "没有识别到可执行的中文命令。", source)

        if self.pending_action:
            if self._matches_any(normalized, config.confirmation_words):
                pending = self.pending_action
                self.pending_action = None
                result = await self._execute(pending.text, pending.source, config)
                await self.event_bus.broadcast("status", self.status().model_dump(mode="json"))
                return result
            if self._matches_any(normalized, config.cancel_words):
                pending_text = self.pending_action.text
                self.pending_action = None
                result = await self._record("cancelled", pending_text, "已取消敏感动作。", source)
                await self.event_bus.broadcast("status", self.status().model_dump(mode="json"))
                return result

        if self._is_sensitive(normalized, config.sensitive_keywords):
            now = self._now()
            pending = PendingAction(
                id=str(uuid.uuid4()),
                text=text.strip(),
                source=source,
                created_at=now,
                expires_at=now + timedelta(seconds=config.confirmation_timeout_seconds),
            )
            self.pending_action = pending
            result = await self._record(
                "pending_confirmation",
                text,
                "这是敏感动作，请说“确认”继续，或说“取消”。",
                source,
                requires_confirmation=True,
                pending_action_id=pending.id,
            )
            await self.event_bus.broadcast("status", self.status().model_dump(mode="json"))
            return result

        return await self._execute(text.strip(), source, config)

    async def cancel_pending(self) -> CommandResult:
        if not self.pending_action:
            return await self._record("ignored", "", "当前没有等待确认的动作。", "system")
        text = self.pending_action.text
        self.pending_action = None
        result = await self._record("cancelled", text, "已取消敏感动作。", "system")
        await self.event_bus.broadcast("status", self.status().model_dump(mode="json"))
        return result

    async def confirm_pending(self) -> CommandResult:
        if not self.pending_action:
            return await self._record("ignored", "", "当前没有等待确认的动作。", "system")
        config = self.config_store.load()
        pending = self.pending_action
        self.pending_action = None
        result = await self._execute(pending.text, pending.source, config)
        await self.event_bus.broadcast("status", self.status().model_dump(mode="json"))
        return result

    def logs(self) -> List[CommandResult]:
        return self.event_store.load()

    async def _execute(self, text: str, source: str, config: VoiceConfig) -> CommandResult:
        client = self.ha_client_factory(config)
        try:
            ha_response = await client.process_conversation(text)
            speech = self._extract_speech(ha_response) or "命令已发送到 Home Assistant。"
            return await self._record("executed", text, speech, source, ha_response=ha_response)
        except HAClientError as exc:
            return await self._record("failed", text, str(exc), source)
        except Exception as exc:
            return await self._record("failed", text, f"执行失败：{exc}", source)

    async def _record(
        self,
        status: str,
        text: str,
        message: str,
        source: str,
        requires_confirmation: bool = False,
        pending_action_id: Optional[str] = None,
        ha_response: Optional[dict] = None,
    ) -> CommandResult:
        result = CommandResult(
            id=str(uuid.uuid4()),
            status=status,
            text=text.strip(),
            message=message,
            source=source,
            created_at=self._now(),
            requires_confirmation=requires_confirmation,
            pending_action_id=pending_action_id,
            ha_response=ha_response,
        )
        self.last_result = result
        self.event_store.append(result)
        await self.event_bus.broadcast("command_result", result.model_dump(mode="json"))
        return result

    def _expire_pending_if_needed(self) -> None:
        if self.pending_action and self.pending_action.expires_at <= self._now():
            self.pending_action = None

    def _normalize(self, text: str) -> str:
        return re.sub(r"\s+", "", text.strip().lower())

    def _is_sensitive(self, normalized_text: str, sensitive_keywords: List[str]) -> bool:
        return self._matches_any(normalized_text, sensitive_keywords)

    def _matches_any(self, normalized_text: str, words: List[str]) -> bool:
        normalized_words = [self._normalize(word) for word in words]
        return any(word and word in normalized_text for word in normalized_words)

    def _extract_speech(self, ha_response: dict) -> Optional[str]:
        response = ha_response.get("response")
        if not isinstance(response, dict):
            return None
        speech = response.get("speech")
        if not isinstance(speech, dict):
            return None
        plain = speech.get("plain")
        if isinstance(plain, dict):
            spoken = plain.get("speech")
            if isinstance(spoken, str):
                return spoken
        return None

    def _now(self) -> datetime:
        return datetime.now(timezone.utc)
