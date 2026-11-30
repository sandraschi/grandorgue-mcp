import type { OrganControl } from "@/api/client";

interface Division {
  name: string;
  stops: OrganControl[];
}

interface Props {
  divisions: Division[];
  stopState: Record<string, boolean>;
  onToggle: (c: OrganControl) => void;
}

export default function StopPanel({ divisions, stopState, onToggle }: Props) {
  return (
    <div className="flex gap-6 flex-wrap">
      {divisions
        .filter((d) => d.stops.length > 0)
        .map((d) => (
          <div key={d.name} className="bg-zinc-900 rounded-lg p-3 border border-zinc-800">
            <h3 className="text-sm text-zinc-500 mb-2 font-medium">{d.name}</h3>
            <div className="flex gap-2 flex-wrap">
              {d.stops.map((stop) => {
                const mapped = stop.cc !== null && stop.channel !== null;
                return (
                  <button
                    key={stop.group}
                    disabled={!mapped}
                    title={
                      mapped
                        ? `ch ${stop.channel} CC ${stop.cc}`
                        : "No free MIDI slot for this stop"
                    }
                    onClick={() => onToggle(stop)}
                    className={`stop-tab ${stopState[stop.group] ? "stop-tab-on" : "stop-tab-off"} ${mapped ? "" : "opacity-40"}`}
                  >
                    <span className="stop-tab-label">{stop.name}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
    </div>
  );
}
