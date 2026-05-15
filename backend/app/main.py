from __future__ import annotations

from typing import List

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .event_bus import EventBus
from .ha_client import HomeAssistantClient
from .pipeline import VoicePipeline
from .schemas import AppStatus, CommandRequest, CommandResult, ConfirmRequest, HAConnectionResult, VoiceConfig
from .settings import ConfigStore, EventLogStore


app = FastAPI(title="Voice Home", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

event_bus = EventBus()
config_store = ConfigStore()
event_store = EventLogStore()
pipeline = VoicePipeline(config_store, event_store, event_bus)


@app.get("/api/config", response_model=VoiceConfig)
async def get_config() -> VoiceConfig:
    return config_store.load()


@app.put("/api/config", response_model=VoiceConfig)
async def put_config(config: VoiceConfig) -> VoiceConfig:
    saved = config_store.save(config)
    await event_bus.broadcast("config", saved.model_dump(mode="json"))
    await event_bus.broadcast("status", pipeline.status().model_dump(mode="json"))
    return saved


@app.get("/api/status", response_model=AppStatus)
async def get_status() -> AppStatus:
    return pipeline.status()


@app.post("/api/listening/start", response_model=AppStatus)
async def start_listening() -> AppStatus:
    return await pipeline.set_listening(True)


@app.post("/api/listening/stop", response_model=AppStatus)
async def stop_listening() -> AppStatus:
    return await pipeline.set_listening(False)


@app.post("/api/commands/text", response_model=CommandResult)
async def command_text(request: CommandRequest) -> CommandResult:
    return await pipeline.process_text(request.text, request.source)


@app.post("/api/commands/confirm", response_model=CommandResult)
async def confirm_command(_: ConfirmRequest = ConfirmRequest()) -> CommandResult:
    return await pipeline.confirm_pending()


@app.post("/api/commands/cancel", response_model=CommandResult)
async def cancel_command() -> CommandResult:
    return await pipeline.cancel_pending()


@app.get("/api/logs", response_model=List[CommandResult])
async def get_logs() -> List[CommandResult]:
    return pipeline.logs()


@app.get("/api/ha/test", response_model=HAConnectionResult)
async def test_home_assistant() -> HAConnectionResult:
    config = config_store.load()
    return await HomeAssistantClient(config).test_connection()


@app.get("/api/microphones")
async def get_microphones() -> List[dict]:
    return [
        {"id": "default", "name": "系统默认麦克风"},
    ]


@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket) -> None:
    await event_bus.connect(websocket)
    await websocket.send_json({"type": "status", "payload": pipeline.status().model_dump(mode="json")})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await event_bus.disconnect(websocket)
