from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class VoiceConfig(BaseModel):
    home_assistant_url: str = "http://homeassistant.local:8123"
    home_assistant_token: str = ""
    language: str = "zh-CN"
    wake_word: str = "你好小家"
    control_mode: str = Field(default="mock", pattern="^(mock|ha)$")
    stt_provider: str = "manual"
    tts_provider: str = "browser"
    audio_input_device: Optional[str] = None
    confirmation_timeout_seconds: int = Field(default=15, ge=3, le=120)
    sensitive_keywords: List[str] = Field(
        default_factory=lambda: [
            "开门",
            "门锁",
            "解锁",
            "撤防",
            "安防",
            "燃气",
            "煤气",
            "车库",
            "garage",
            "unlock",
            "disarm",
        ]
    )
    confirmation_words: List[str] = Field(default_factory=lambda: ["确认", "是的", "执行", "可以"])
    cancel_words: List[str] = Field(default_factory=lambda: ["取消", "不要", "算了", "停止"])


class CommandRequest(BaseModel):
    text: str
    source: str = "manual"


class ConfirmRequest(BaseModel):
    text: str = "确认"


class HAConnectionResult(BaseModel):
    ok: bool
    message: str
    details: Optional[Dict[str, Any]] = None


class PendingAction(BaseModel):
    id: str
    text: str
    source: str
    created_at: datetime
    expires_at: datetime


class CommandResult(BaseModel):
    id: str
    status: str
    text: str
    message: str
    source: str
    created_at: datetime
    requires_confirmation: bool = False
    pending_action_id: Optional[str] = None
    ha_response: Optional[Dict[str, Any]] = None


class AppStatus(BaseModel):
    listening: bool
    wake_word: str
    language: str
    control_mode: str
    stt_provider: str
    tts_provider: str
    pending_action: Optional[PendingAction] = None
    last_result: Optional[CommandResult] = None


class StatusEvent(BaseModel):
    type: str
    payload: Dict[str, Any]
