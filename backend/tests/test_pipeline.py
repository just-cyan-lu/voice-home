from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.event_bus import EventBus
from backend.app.ha_client import HAClientError
from backend.app.pipeline import VoicePipeline
from backend.app.schemas import VoiceConfig
from backend.app.settings import ConfigStore, EventLogStore


class FakeHAClient:
    def __init__(self, config: VoiceConfig):
        self.config = config

    async def process_conversation(self, text: str):
        if text == "触发失败":
            raise HAClientError("Home Assistant 执行失败。")
        return {"response": {"speech": {"plain": {"speech": f"已执行 {text}"}}}}


@pytest.fixture()
def pipeline(tmp_path: Path) -> VoicePipeline:
    config_store = ConfigStore(tmp_path / "config.json")
    config_store.save(VoiceConfig(control_mode="mock"))
    event_store = EventLogStore(tmp_path / "events.json")
    return VoicePipeline(config_store, event_store, EventBus(), FakeHAClient)


@pytest.mark.asyncio
async def test_executes_regular_light_command(pipeline: VoicePipeline):
    result = await pipeline.process_text("打开客厅灯")

    assert result.status == "executed"
    assert result.requires_confirmation is False
    assert result.message == "已执行 打开客厅灯"


@pytest.mark.asyncio
async def test_sensitive_command_requires_confirmation(pipeline: VoicePipeline):
    result = await pipeline.process_text("打开车库门")

    assert result.status == "pending_confirmation"
    assert result.requires_confirmation is True
    assert pipeline.status().pending_action is not None


@pytest.mark.asyncio
async def test_confirm_sensitive_command_executes_pending_action(pipeline: VoicePipeline):
    await pipeline.process_text("打开车库门")
    result = await pipeline.process_text("确认")

    assert result.status == "executed"
    assert result.text == "打开车库门"
    assert pipeline.status().pending_action is None


@pytest.mark.asyncio
async def test_cancel_sensitive_command(pipeline: VoicePipeline):
    await pipeline.process_text("撤防")
    result = await pipeline.process_text("取消")

    assert result.status == "cancelled"
    assert pipeline.status().pending_action is None


@pytest.mark.asyncio
async def test_records_home_assistant_failure(pipeline: VoicePipeline):
    result = await pipeline.process_text("触发失败")

    assert result.status == "failed"
    assert "Home Assistant" in result.message
