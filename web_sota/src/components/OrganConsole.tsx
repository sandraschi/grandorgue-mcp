import { useCallback, useEffect, useState } from "react";
import { api, type OrganControl, type OrganDefinition } from "@/api/client";
import ManualKeyboard from "./ManualKeyboard";
import StopPanel from "./StopPanel";

const keyOf = (c: OrganControl) => c.group;

export default function OrganConsole() {
  const [organ, setOrgan] = useState<OrganDefinition | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stops, setStops] = useState<Record<string, boolean>>({});
  const [crescendo, setCrescendo] = useState(0);

  const refresh = useCallback(async () => {
    try {
      const r = await api.organ();
      setLoading(r.loading);
      setError(null);
      setOrgan((prev) => {
        if (prev?.church_name !== r.organ?.church_name) setStops({});
        return r.organ;
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cannot reach the bridge");
    }
  }, []);

  useEffect(() => {
    void refresh();
    const t = setInterval(() => void refresh(), 4000);
    return () => clearInterval(t);
  }, [refresh]);

  const controls: OrganControl[] = organ
    ? [...organ.manuals.flatMap((m) => m.stops), ...organ.tremulants]
    : [];
  const mapped = controls.filter((c) => c.cc !== null && c.channel !== null);

  const send = (c: OrganControl, state: boolean) => {
    if (c.cc === null || c.channel === null) return;
    api.setStop(c.cc, state, c.channel).catch(() => setError("MIDI bridge not connected"));
  };

  const toggle = (c: OrganControl) => {
    const next = !stops[keyOf(c)];
    setStops((s) => ({ ...s, [keyOf(c)]: next }));
    send(c, next);
  };

  const setAll = (state: boolean) => {
    const next: Record<string, boolean> = {};
    mapped.forEach((c) => {
      next[keyOf(c)] = state;
      send(c, state);
    });
    setStops(next);
  };

  if (!organ) {
    return (
      <div className="max-w-6xl mx-auto space-y-2" data-testid="console-page">
        <h1 className="text-2xl font-serif text-organ-gold">Console</h1>
        <p className="text-zinc-400" data-testid="console-empty">
          {error ??
            (loading
              ? "GrandOrgue is loading a sample set..."
              : "No organ loaded in GrandOrgue. Load one from the Organs page.")}
        </p>
      </div>
    );
  }

  const enclosure = organ.enclosures[0];

  return (
    <div className="space-y-4 max-w-6xl mx-auto" data-testid="console-page">
      <div className="flex items-center gap-4">
        <div>
          <h1 className="text-2xl font-serif text-organ-gold">{organ.church_name}</h1>
          <div className="text-xs text-zinc-500">
            {organ.stop_count} stops, {organ.manuals.length} divisions
          </div>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => setAll(true)}
            className="px-3 py-1 text-sm bg-green-900 text-green-300 rounded"
          >
            Tutti
          </button>
          <button
            onClick={() => setAll(false)}
            className="px-3 py-1 text-sm bg-zinc-800 text-zinc-400 rounded"
          >
            Clear
          </button>
          <button
            onClick={() => api.panic()}
            className="px-3 py-1 text-sm bg-red-900 text-red-300 rounded"
          >
            Panic
          </button>
        </div>
        <div className="flex-1" />
        {enclosure && (
          <div className="flex items-center gap-2">
            <span className="text-sm text-zinc-500">{enclosure.name}</span>
            <input
              type="range"
              min={0}
              max={127}
              value={crescendo}
              onChange={(e) => {
                const v = +e.target.value;
                setCrescendo(v);
                api.setEnclosure(enclosure.cc, v, enclosure.channel);
              }}
              className="w-32"
            />
            <span className="text-sm text-zinc-500 w-8">{crescendo}</span>
          </div>
        )}
      </div>

      <StopPanel
        divisions={[
          ...organ.manuals.map((m) => ({ name: m.name, stops: m.stops })),
          ...(organ.tremulants.length ? [{ name: "Tremulants", stops: organ.tremulants }] : []),
        ]}
        stopState={stops}
        onToggle={toggle}
      />

      {organ.manuals.map((m) => (
        <div key={m.group} className="space-y-1">
          <div className="text-sm text-zinc-500 font-medium">{m.name}</div>
          <ManualKeyboard
            firstNote={m.first_note}
            noteCount={m.keys}
            channel={m.channel - 1}
            isPedal={m.is_pedal}
          />
        </div>
      ))}
    </div>
  );
}
