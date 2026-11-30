/**
 * Backend origin. "" in dev (the Vite proxy makes same-origin correct). Installer builds set
 * VITE_API_BASE to the operator backend (see native/build.ps1) because the Tauri webview has
 * no proxy: same-origin there is tauri://localhost, not the backend.
 */
export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "";

/** ws(s) origin of the backend, for WebSocket connections. */
export function wsOrigin(): string {
  if (API_BASE) return API_BASE.replace(/^http/, "ws");
  return `${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}`;
}

const BASE = `${API_BASE}/api`;

export async function apiGet<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!r.ok) throw new ApiError(`HTTP ${r.status}`, r.status);
  return (await r.json().catch(() => ({}))) as T;
}

export async function apiPost<T>(url: string, body?: unknown): Promise<T> {
  return apiGet<T>(url, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export async function apiDelete<T>(url: string): Promise<T> {
  return apiGet<T>(url, { method: "DELETE" });
}

export interface OrganStatus {
  go_running: boolean;
  go_path: string | null;
  go_version: string | null;
  midi_connected: boolean;
  midi_input_connected?: boolean;
  go_midi_input_configured?: boolean | null;
  organ: { name: string; path: string; loaded: boolean } | null;
}

export interface OrganControl {
  kind: "stop" | "tremulant";
  group: string;
  name: string;
  manual: string;
  channel: number | null;
  cc: number | null;
}

export interface OrganManual {
  group: string;
  index: number;
  name: string;
  is_pedal: boolean;
  first_note: number;
  keys: number;
  channel: number;
  stops: OrganControl[];
}

export interface OrganDefinition {
  church_name: string;
  builder: string;
  manuals: OrganManual[];
  tremulants: OrganControl[];
  enclosures: { group: string; name: string; channel: number; cc: number }[];
  stop_count: number;
}

export interface OrganResponse {
  success: boolean;
  loaded: boolean;
  loading: boolean;
  organ: OrganDefinition | null;
}

export interface MidiPort {
  name: string;
  port_type: string;
  connected: boolean;
}

export interface AppSettings {
  go_exe_path: string;
  midi_input_port: string;
  midi_output_port: string;
  config_dir: string;
  go_exe_exists: boolean;
  resolved_go_exe_path: string | null;
  default_go_paths: string[];
  go_version: string | null;
  midi_connected: boolean;
  go_config_path: string;
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function fetchJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) {
    const message = typeof body?.message === "string" ? body.message : `HTTP ${r.status}`;
    throw new ApiError(message, r.status);
  }
  return body as T;
}

export const api = {
  status: () => fetchJSON<OrganStatus>("/status"),
  midiPorts: () => fetchJSON<{ inputs: MidiPort[]; outputs: MidiPort[] }>("/midi/ports"),
  midiConnect: () => fetchJSON<{ success: boolean }>("/midi/connect", { method: "POST" }),
  midiDisconnect: () => fetchJSON<{ success: boolean }>("/midi/disconnect", { method: "POST" }),
  midiPlay: (name: string) =>
    fetchJSON<{ success: boolean; message: string; playing: boolean }>("/midi/play", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  midiStop: () =>
    fetchJSON<{ success: boolean; message: string }>("/midi/stop", { method: "POST" }),
  midiPlaybackStatus: () =>
    fetchJSON<{ success: boolean; playing: boolean }>("/midi/playback-status"),
  playNote: (note: number, velocity = 64, channel = 0) =>
    fetchJSON<{ success: boolean }>("/note", {
      method: "POST",
      body: JSON.stringify({ note, velocity, channel }),
    }),
  releaseNote: (note: number, channel = 0) =>
    fetchJSON<{ success: boolean }>("/note/off", {
      method: "POST",
      body: JSON.stringify({ note, channel }),
    }),
  setStop: (cc: number, state: boolean, channel = 16) =>
    fetchJSON<{ success: boolean }>("/stop", {
      method: "POST",
      body: JSON.stringify({ cc, state, channel }),
    }),
  organ: () => fetchJSON<OrganResponse>("/organ"),
  loadOrgan: (name: string, path = "") =>
    fetchJSON<{ success: boolean; message?: string }>("/organs/load", {
      method: "POST",
      body: JSON.stringify({ name, path }),
    }),
  setCrescendo: (value: number) =>
    fetchJSON<{ success: boolean }>("/crescendo", {
      method: "POST",
      body: JSON.stringify({ value }),
    }),
  setEnclosure: (cc: number, value: number, channel = 15) =>
    fetchJSON<{ success: boolean }>("/enclosure", {
      method: "POST",
      body: JSON.stringify({ cc, value, channel }),
    }),
  combination: (num: number) =>
    fetchJSON<{ success: boolean }>("/combination", {
      method: "POST",
      body: JSON.stringify({ number: num }),
    }),
  panic: () => fetchJSON<{ success: boolean }>("/panic", { method: "POST" }),
  goStart: () =>
    fetchJSON<{ success: boolean; pid: number | null }>("/go/start", { method: "POST" }),
  goStop: () => fetchJSON<{ success: boolean }>("/go/stop", { method: "POST" }),
  goStatus: () => fetchJSON<{ running: boolean; pid: number | null }>("/go/status"),
  settings: () => fetchJSON<AppSettings>("/settings"),
  saveSettings: (
    settings: Pick<AppSettings, "go_exe_path" | "midi_input_port" | "midi_output_port">,
  ) =>
    fetchJSON<AppSettings & { success: boolean }>("/settings", {
      method: "PUT",
      body: JSON.stringify(settings),
    }),
  organs: () => fetchJSON<{ installed: any[]; catalog: any[] }>("/organs"),
  lastOrgan: () =>
    fetchJSON<{ success: boolean; organ: { name: string; path: string } | null }>("/organs/last"),
  post: (url: string, body: any) =>
    fetchJSON<any>(url, { method: "POST", body: JSON.stringify(body) }),
  get: (url: string) => fetchJSON<any>(url),
  del: (url: string) => fetchJSON<any>(url, { method: "DELETE" }),
  capabilities: () =>
    fetchJSON<{ server: string; version: string; tools: string[]; features: any }>("/capabilities"),
  llmProviders: () =>
    fetchJSON<{ providers: { id: string; label: string; models: string[] }[] }>("/llm/providers"),
  llmDiscover: () => fetchJSON<any>("/llm/discover"),
  llmModels: (provider: string) =>
    fetchJSON<{ provider: string; models: string[] }>(
      `/llm/models?provider=${encodeURIComponent(provider)}`,
    ),
  llmOnboarding: () => fetchJSON<any>("/llm/onboarding"),
  llmChatStream: async function* (body: {
    provider: string;
    model: string;
    prompt: string;
    system?: string;
  }) {
    const r = await fetch(`${BASE}/llm/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!r.ok || !r.body) throw new ApiError(`HTTP ${r.status}`, r.status);
    const reader = r.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const parts = buf.split("\n\n");
      buf = parts.pop() ?? "";
      for (const part of parts) {
        const line = part.trim();
        if (!line.startsWith("data:")) continue;
        const payload = line.slice(5).trim();
        if (payload === "[DONE]") return;
        try {
          const obj = JSON.parse(payload);
          if (obj.chunk) yield obj.chunk as string;
          else if (obj.error) throw new ApiError(obj.error, 502);
        } catch (e) {
          if (e instanceof ApiError) throw e;
        }
      }
    }
  },
};
