# Voice Home

本地优先的中文智能家居语音中枢 MVP。后端使用 FastAPI，前端使用 React/Vite，第一版通过 Home Assistant Assist / Conversation API 控制灯、开关和场景。

## 功能

- 中文命令控制 Home Assistant 设备和场景
- 敏感动作二次确认，例如开门、撤防、燃气、车库门
- 本地配置文件保存 HA 地址、令牌、唤醒词、语音 provider 和安全词
- WebSocket 实时同步监听状态、命令结果、确认状态和错误
- 开发期内置 mock 模式，可在没有 Home Assistant 的情况下验证完整交互

## 运行

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

另开一个终端：

```bash
npm install
npm run dev
```

打开 Vite 输出的本地地址。默认前端会把 `/api` 和 `/ws` 代理到 `http://127.0.0.1:8000`。

## Home Assistant 配置

在设置里切换到 `Home Assistant` 模式，填写：

- Home Assistant 地址，例如 `http://homeassistant.local:8123`
- 长期访问令牌
- 语言默认 `zh-CN`

后端优先使用 Home Assistant WebSocket API 的 `conversation/process` 调用 Assist。开发 mock 模式不会真实控制设备。

## 测试

```bash
pytest backend/tests
npm run build
```
