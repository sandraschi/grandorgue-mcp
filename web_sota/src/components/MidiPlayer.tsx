import { AlphaTabApi, NotationElement, PlayerOutputMode } from "@coderline/alphatab";
import bravuraUrl from "@coderline/alphatab/font/Bravura.woff2?url";
import soundFontUrl from "@coderline/alphatab/soundfont/sonivox.sf3?url";
import {
  Church,
  FileDown,
  ListMusic,
  Music,
  Music2,
  Play,
  Search,
  SkipBack,
  Square,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "@/api/client";

interface MidiFileEntry {
  name: string;
  size_bytes: number;
  modified: number;
}

const NO_PREVIEW = "No notation for this file. It may be damaged or contain no notes.";

export default function MidiPlayer() {
  const [files, setFiles] = useState<MidiFileEntry[]>([]);
  const [current, setCurrent] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [loading, setLoading] = useState(false);
  const [query, setQuery] = useState("");
  const [goPlaying, setGoPlaying] = useState(false);
  const [goError, setGoError] = useState<string | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const viewportRef = useRef<HTMLDivElement>(null);
  const apiRef = useRef<AlphaTabApi | null>(null);

  useEffect(() => {
    api
      .get("/midi-depot")
      .then((r: any) => setFiles(r.files ?? []))
      .catch(() => {});

    if (!viewportRef.current || apiRef.current) return;

    // Score glyphs are drawn by alphaTab (not CSS), so pick colors for the active theme.
    const light = document.documentElement.classList.contains("light");
    const score = light
      ? {
          staffLineColor: "#71717a",
          barSeparatorColor: "#52525b",
          mainGlyphColor: "#18181b",
          secondaryGlyphColor: "#52525b",
          scoreInfoColor: "#27272a",
        }
      : {
          staffLineColor: "#52525b",
          barSeparatorColor: "#a1a1aa",
          mainGlyphColor: "#e4e4e7",
          secondaryGlyphColor: "#a1a1aa",
          scoreInfoColor: "#d4d4d8",
        };

    const at = new AlphaTabApi(viewportRef.current, {
      // Font and sounds ship with the app; nothing is loaded from the internet.
      core: {
        scriptFile: null,
        smuflFontSources: new Map([["woff2", bravuraUrl]]),
      },
      // Every note has the same loudness here, so a forte sign under each staff says nothing.
      notation: { elements: new Map([[NotationElement.EffectDynamics, false]]) },
      display: {
        layoutMode: "page",
        staveProfile: "Score",
        scale: 0.85,
        resources: score,
      },
      player: {
        enablePlayer: true,
        soundFont: soundFontUrl,
        outputMode: PlayerOutputMode.WebAudioScriptProcessor,
      },
    });

    at.error.on(() => {
      setPlaying(false);
      setPreviewError(NO_PREVIEW);
    });

    at.playerStateChanged.on((e) => {
      setPlaying(e.state === 1);
    });

    apiRef.current = at;

    return () => {
      at.destroy();
      apiRef.current = null;
    };
  }, []);

  const loadFile = async (name: string) => {
    setLoading(true);
    setPreviewError(null);
    setCurrent(name);
    apiRef.current?.stop();
    try {
      // alphaTab cannot read MIDI, so the backend sends the notation as alphaTex.
      const r = await api.get(`/midi-depot/${encodeURIComponent(name)}/score`);
      apiRef.current?.tex(r.tex, [-1]); // -1 = all voices
    } catch {
      setPreviewError(NO_PREVIEW);
    } finally {
      setLoading(false);
    }
  };

  const playThroughGo = async () => {
    if (!current) return;
    setGoError(null);
    try {
      const r = await api.post("/midi/play", { name: current });
      setGoPlaying(Boolean(r.playing ?? true));
    } catch (err: any) {
      setGoPlaying(false);
      setGoError(err?.message || "GO playback failed. Is the MIDI bridge connected?");
    }
  };

  const stopGoPlayback = async () => {
    setGoError(null);
    try {
      await api.post("/midi/stop", {});
    } catch {
      // stop is best-effort
    } finally {
      setGoPlaying(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-4" data-testid="player-page">
      <div className="flex items-center gap-3">
        <h1 className="text-2xl font-serif text-organ-gold">MIDI Player</h1>
        <div className="flex-1" />
        <button
          onClick={playThroughGo}
          disabled={!current || goPlaying}
          title="Play through GrandOrgue's pipe organ engine (requires MIDI bridge connected)"
          className="flex items-center gap-1 px-3 py-1.5 text-sm bg-organ-gold/20 text-organ-gold rounded-lg hover:bg-organ-gold/30 disabled:opacity-40 transition-colors"
        >
          <Church size={14} /> Play in GO
        </button>
        <button
          onClick={stopGoPlayback}
          disabled={!goPlaying}
          className="flex items-center gap-1 px-3 py-1.5 text-sm bg-zinc-800 text-zinc-300 rounded-lg hover:bg-zinc-700 disabled:opacity-40 transition-colors"
        >
          <Square size={14} /> Stop GO
        </button>
        <button
          onClick={() => apiRef.current?.play()}
          disabled={playing || !current || !!previewError}
          className="flex items-center gap-1 px-3 py-1.5 text-sm bg-green-900 text-green-300 rounded-lg hover:bg-green-800 disabled:opacity-40 transition-colors"
        >
          <Play size={14} /> Play
        </button>
        <button
          onClick={() => apiRef.current?.pause()}
          disabled={!playing}
          className="flex items-center gap-1 px-3 py-1.5 text-sm bg-zinc-800 text-zinc-300 rounded-lg hover:bg-zinc-700 disabled:opacity-40 transition-colors"
        >
          <Square size={14} /> Pause
        </button>
        <button
          onClick={() => apiRef.current?.stop()}
          disabled={!current || !!previewError}
          className="flex items-center gap-1 px-3 py-1.5 text-sm bg-zinc-800 text-zinc-300 rounded-lg hover:bg-zinc-700 disabled:opacity-40 transition-colors"
        >
          <SkipBack size={14} /> Stop
        </button>
        {current && (
          <div className="flex items-center gap-1.5 text-sm text-zinc-400 bg-zinc-900 px-2.5 py-1 rounded border border-zinc-800 truncate max-w-xs">
            <Music size={12} className="text-organ-gold shrink-0" />
            <span className="truncate">{current}</span>
          </div>
        )}
      </div>

      {goError && (
        <div className="rounded-lg border border-amber-800 bg-amber-950/40 px-4 py-2 text-sm text-amber-200">
          {goError}
        </div>
      )}

      {files.length > 0 && (
        <div className="bg-zinc-900 rounded-lg border border-zinc-800 overflow-hidden">
          <div className="flex items-center gap-2 px-3 py-2 text-sm text-zinc-600 border-b border-zinc-800">
            <ListMusic size={12} /> Load from depot
          </div>
          <div className="p-2">
            <div className="relative">
              <Search
                size={14}
                className="absolute left-2.5 top-1/2 -translate-y-1/2 text-zinc-600"
              />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Type to filter..."
                className="w-full pl-8 pr-3 py-1.5 text-sm bg-zinc-800 text-zinc-200 rounded border border-zinc-700 focus:outline-none focus:border-organ-gold/50 placeholder-zinc-600"
              />
            </div>
            <div className="mt-1.5 max-h-40 overflow-y-auto space-y-0.5">
              {files
                .filter((f) => !query || f.name.toLowerCase().includes(query.toLowerCase()))
                .map((f) => (
                  <button
                    key={f.name}
                    onClick={() => loadFile(f.name)}
                    disabled={loading}
                    className={`w-full text-left flex items-center gap-2 px-2.5 py-1.5 text-sm rounded transition-colors disabled:opacity-40 ${
                      current === f.name
                        ? "bg-organ-gold/20 text-organ-gold"
                        : "text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
                    }`}
                  >
                    <FileDown size={10} className="shrink-0" />
                    <span className="truncate">{f.name}</span>
                  </button>
                ))}
            </div>
          </div>
        </div>
      )}

      <div className="bg-zinc-900 rounded-lg border border-zinc-800 overflow-hidden min-h-[400px] [&_.at-viewport]:p-4 [&_svg]:max-w-full">
        {!current && !loading && (
          <div className="flex flex-col items-center justify-center min-h-[400px] text-zinc-600">
            <Music2 size={40} className="mb-3 opacity-30" />
            <p className="text-sm">Select a MIDI file to view notation</p>
            <p className="text-sm mt-1">Files are loaded from the MIDI Depot</p>
          </div>
        )}
        {previewError && (
          <div
            data-testid="preview-note"
            className="flex flex-col items-center justify-center min-h-[400px] px-8 text-center text-sm text-zinc-500"
          >
            <Music size={32} className="mb-3 text-organ-gold opacity-60" />
            {previewError}
          </div>
        )}
        {/* alphaTab owns this node; React must never render children into it. */}
        <div
          ref={viewportRef}
          data-testid="score-viewport"
          className={previewError ? "hidden" : ""}
        />
      </div>
    </div>
  );
}
