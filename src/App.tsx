import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  Circle,
  Home,
  Mic,
  MicOff,
  Play,
  RefreshCw,
  Send,
  Settings,
  ShieldCheck,
  Square,
  X
} from "lucide-react";

type VoiceConfig = {
  home_assistant_url: string;
  home_assistant_token: string;
  language: string;
  wake_word: string;
  control_mode: "mock" | "ha";
  stt_provider: string;
  tts_provider: string;
  audio_input_device: string | null;
  confirmation_timeout_seconds: number;
  sensitive_keywords: string[];
  confirmation_words: string[];
  cancel_words: string[];
};

type PendingAction = {
  id: string;
  text: string;
  source: string;
  created_at: string;
  expires_at: string;
};

type CommandResult = {
  id: string;
  status: string;
  text: string;
  message: string;
  source: string;
  created_at: string;
  requires_confirmation: boolean;
  pending_action_id: string | null;
  ha_response?: Record<string, unknown>;
};

type AppStatus = {
  listening: boolean;
  wake_word: string;
  language: string;
  control_mode: "mock" | "ha";
  stt_provider: string;
  tts_provider: string;
  pending_action: PendingAction | null;
  last_result: CommandResult | null;
};

const emptyConfig: VoiceConfig = {
  home_assistant_url: "http://homeassistant.local:8123",
  home_assistant_token: "",
  language: "zh-CN",
  wake_word: "你好小家",
  control_mode: "mock",
  stt_provider: "manual",
  tts_provider: "browser",
  audio_input_device: null,
  confirmation_timeout_seconds: 15,
  sensitive_keywords: ["开门", "门锁", "解锁", "撤防", "安防", "燃气", "煤气", "车库"],
  confirmation_words: ["确认", "是的", "执行", "可以"],
  cancel_words: ["取消", "不要", "算了", "停止"]
};

const statusLabels: Record<string, string> = {
  executed: "已执行",
  pending_confirmation: "待确认",
  cancelled: "已取消",
  failed: "失败",
  ignored: "已忽略"
};

export function App() {
  const [config, setConfig] = useState<VoiceConfig>(emptyConfig);
  const [status, setStatus] = useState<AppStatus | null>(null);
  const [logs, setLogs] = useState<CommandResult[]>([]);
  const [command, setCommand] = useState("打开客厅灯");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [haTest, setHaTest] = useState<string>("");

  useEffect(() => {
    refresh();
    const socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/events`);
    socket.onmessage = (event) => {
      const data = JSON.parse(event.data);
      if (data.type === "status") setStatus(data.payload);
      if (data.type === "config") setConfig(data.payload);
      if (data.type === "command_result") {
        setStatus((current) => (current ? { ...current, last_result: data.payload } : current));
        setLogs((current) => [data.payload, ...current.filter((item) => item.id !== data.payload.id)].slice(0, 50));
        speak(data.payload.message);
      }
    };
    return () => socket.close();
  }, []);

  const lastResult = status?.last_result ?? logs[0] ?? null;
  const modeTone = config.control_mode === "mock" ? "Mock" : "Home Assistant";

  const sortedLogs = useMemo(() => {
    return [...logs].sort((a, b) => +new Date(b.created_at) - +new Date(a.created_at));
  }, [logs]);

  async function refresh() {
    const [configResponse, statusResponse, logsResponse] = await Promise.all([
      fetch("/api/config"),
      fetch("/api/status"),
      fetch("/api/logs")
    ]);
    setConfig(await configResponse.json());
    setStatus(await statusResponse.json());
    const loadedLogs: CommandResult[] = await logsResponse.json();
    setLogs(loadedLogs.reverse());
  }

  async function submitCommand(event?: FormEvent) {
    event?.preventDefault();
    if (!command.trim()) return;
    await fetch("/api/commands/text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: command, source: "manual" })
    });
  }

  async function confirmPending() {
    await fetch("/api/commands/confirm", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: "确认" })
    });
  }

  async function cancelPending() {
    await fetch("/api/commands/cancel", { method: "POST" });
  }

  async function toggleListening() {
    const next = status?.listening ? "stop" : "start";
    const response = await fetch(`/api/listening/${next}`, { method: "POST" });
    setStatus(await response.json());
  }

  async function saveConfig() {
    setSaving(true);
    try {
      const response = await fetch("/api/config", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(config)
      });
      setConfig(await response.json());
    } finally {
      setSaving(false);
    }
  }

  async function testHA() {
    setHaTest("检测中...");
    const response = await fetch("/api/ha/test");
    const data = await response.json();
    setHaTest(data.message);
  }

  function updateConfig<K extends keyof VoiceConfig>(key: K, value: VoiceConfig[K]) {
    setConfig((current) => ({ ...current, [key]: value }));
  }

  function updateList(key: "sensitive_keywords" | "confirmation_words" | "cancel_words", value: string) {
    updateConfig(
      key,
      value
        .split(/[,\n，]/)
        .map((item) => item.trim())
        .filter(Boolean) as VoiceConfig[typeof key]
    );
  }

  function speak(text: string) {
    if (config.tts_provider !== "browser" || !("speechSynthesis" in window)) return;
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = config.language;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div className="brand">
          <Home size={22} />
          <div>
            <h1>Voice Home</h1>
            <span>{modeTone} · {config.language}</span>
          </div>
        </div>
        <div className="top-actions">
          <button className="icon-button" onClick={refresh} title="刷新">
            <RefreshCw size={18} />
          </button>
          <button className="icon-button" onClick={() => setSettingsOpen((value) => !value)} title="设置">
            <Settings size={18} />
          </button>
        </div>
      </header>

      <section className="dashboard">
        <div className="left-pane">
          <section className="hero-panel">
            <div className="listen-orb">
              {status?.listening ? <Mic size={42} /> : <MicOff size={42} />}
            </div>
            <div>
              <span className="eyebrow">{status?.listening ? "正在监听" : "待机"}</span>
              <h2>{config.wake_word}</h2>
              <p>{lastResult?.message ?? "语音中枢已就绪"}</p>
            </div>
            <button className={status?.listening ? "danger action-button" : "action-button"} onClick={toggleListening}>
              {status?.listening ? <Square size={18} /> : <Play size={18} />}
              {status?.listening ? "停止" : "监听"}
            </button>
          </section>

          {status?.pending_action && (
            <section className="confirm-strip">
              <AlertTriangle size={22} />
              <div>
                <strong>{status.pending_action.text}</strong>
                <span>等待确认</span>
              </div>
              <button onClick={confirmPending}>
                <Check size={18} />
                确认
              </button>
              <button className="secondary" onClick={cancelPending}>
                <X size={18} />
                取消
              </button>
            </section>
          )}

          <form className="command-bar" onSubmit={submitCommand}>
            <input value={command} onChange={(event) => setCommand(event.target.value)} aria-label="命令文本" />
            <button type="submit">
              <Send size={18} />
              发送
            </button>
          </form>

          <section className="state-grid">
            <StatusTile label="监听" value={status?.listening ? "开启" : "关闭"} active={!!status?.listening} />
            <StatusTile label="STT" value={config.stt_provider} />
            <StatusTile label="TTS" value={config.tts_provider} />
            <StatusTile label="确认" value={status?.pending_action ? "等待" : "空闲"} active={!!status?.pending_action} />
          </section>

          <section className="logs">
            <div className="section-title">
              <h3>执行日志</h3>
              <span>{sortedLogs.length}</span>
            </div>
            <div className="log-list">
              {sortedLogs.map((item) => (
                <article className={`log-item ${item.status}`} key={item.id}>
                  <div className="log-status">
                    <Circle size={10} fill="currentColor" />
                    {statusLabels[item.status] ?? item.status}
                  </div>
                  <strong>{item.text || "空命令"}</strong>
                  <p>{item.message}</p>
                  <time>{new Date(item.created_at).toLocaleString()}</time>
                </article>
              ))}
            </div>
          </section>
        </div>

        <aside className={settingsOpen ? "settings open" : "settings"}>
          <div className="section-title">
            <h3>设置</h3>
            <ShieldCheck size={20} />
          </div>

          <label>
            模式
            <select value={config.control_mode} onChange={(event) => updateConfig("control_mode", event.target.value as "mock" | "ha")}>
              <option value="mock">Mock</option>
              <option value="ha">Home Assistant</option>
            </select>
          </label>

          <label>
            HA 地址
            <input value={config.home_assistant_url} onChange={(event) => updateConfig("home_assistant_url", event.target.value)} />
          </label>

          <label>
            HA 令牌
            <input
              type="password"
              value={config.home_assistant_token}
              onChange={(event) => updateConfig("home_assistant_token", event.target.value)}
            />
          </label>

          <label>
            唤醒词
            <input value={config.wake_word} onChange={(event) => updateConfig("wake_word", event.target.value)} />
          </label>

          <div className="split">
            <label>
              语言
              <input value={config.language} onChange={(event) => updateConfig("language", event.target.value)} />
            </label>
            <label>
              超时
              <input
                type="number"
                min={3}
                max={120}
                value={config.confirmation_timeout_seconds}
                onChange={(event) => updateConfig("confirmation_timeout_seconds", Number(event.target.value))}
              />
            </label>
          </div>

          <div className="split">
            <label>
              STT
              <select value={config.stt_provider} onChange={(event) => updateConfig("stt_provider", event.target.value)}>
                <option value="manual">manual</option>
                <option value="wyoming-whisper">wyoming-whisper</option>
                <option value="whisper-local">whisper-local</option>
              </select>
            </label>
            <label>
              TTS
              <select value={config.tts_provider} onChange={(event) => updateConfig("tts_provider", event.target.value)}>
                <option value="browser">browser</option>
                <option value="wyoming-piper">wyoming-piper</option>
                <option value="off">off</option>
              </select>
            </label>
          </div>

          <label>
            敏感词
            <textarea value={config.sensitive_keywords.join("，")} onChange={(event) => updateList("sensitive_keywords", event.target.value)} />
          </label>

          <label>
            确认词
            <input value={config.confirmation_words.join("，")} onChange={(event) => updateList("confirmation_words", event.target.value)} />
          </label>

          <label>
            取消词
            <input value={config.cancel_words.join("，")} onChange={(event) => updateList("cancel_words", event.target.value)} />
          </label>

          <div className="settings-actions">
            <button onClick={saveConfig} disabled={saving}>
              <Check size={18} />
              {saving ? "保存中" : "保存"}
            </button>
            <button className="secondary" onClick={testHA}>
              <RefreshCw size={18} />
              检测
            </button>
          </div>
          {haTest && <p className="test-result">{haTest}</p>}
        </aside>
      </section>
    </main>
  );
}

function StatusTile({ label, value, active = false }: { label: string; value: string; active?: boolean }) {
  return (
    <div className={active ? "status-tile active" : "status-tile"}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
