import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { buildTour, flyTo, stopCamera } from "../animations/camera";
import {
  annotationsAsManifestPatch,
  clearAnnotations,
  loadAnnotations,
  newId,
  saveAnnotations,
  type Annotations,
} from "../lib/annotations";
import { fetchWithProgress, type DownloadProgress } from "../lib/fetchWithProgress";
import { fetchManifest, resolveAssetUrl, type CameraView, type Hotspot, type SceneEntry, type TourStop, type Vec3 } from "../lib/manifest";
import { pullBack, SplatViewer, type NavMode } from "../viewer/SplatViewer";
import { HelpPanel } from "./HelpPanel";
import { HotspotForm } from "./HotspotForm";
import { HotspotLayer } from "./HotspotLayer";
import { Icon } from "./Icon";
import { LoadingScreen, type LoadPhase } from "./LoadingScreen";
import { StatsOverlay } from "./StatsOverlay";
import { Toast } from "./Toast";
import { Toolbar } from "./Toolbar";
import { TourPanel } from "./TourPanel";

type PanelId = "tour" | "help" | null;
const EMPTY: Annotations = { hotspots: [], tour: [], startView: null };

export function ViewerPage() {
  const [params] = useSearchParams();
  const sceneId = params.get("scene") ?? "";

  const stageRef = useRef<HTMLDivElement>(null);
  const [viewer, setViewer] = useState<SplatViewer | null>(null);
  const [entry, setEntry] = useState<SceneEntry | null>(null);
  const [phase, setPhase] = useState<LoadPhase>("manifest");
  const [progress, setProgress] = useState<DownloadProgress>({ loaded: 0, total: null });
  const [error, setError] = useState<string | null>(null);
  const [loaderVisible, setLoaderVisible] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [fileBytes, setFileBytes] = useState(0);

  const [mode, setModeState] = useState<NavMode>("orbit");
  const [panel, setPanel] = useState<PanelId>(null);
  const [showStats, setShowStats] = useState(false);
  const [placing, setPlacing] = useState(false);
  const [draft, setDraft] = useState<{ point: Vec3; x: number; y: number } | null>(null);
  const [annotations, setAnnotations] = useState<Annotations>(EMPTY);
  const [activeHotspot, setActiveHotspot] = useState<string | null>(null);
  const [touring, setTouring] = useState(false);
  const [tourStop, setTourStop] = useState<number | null>(null);
  const [toast, setToast] = useState<{ message: string | null; stamp: number }>({ message: null, stamp: 0 });
  const tourRef = useRef<gsap.core.Timeline | null>(null);
  const introView = useRef<CameraView | null>(null);

  const notify = useCallback((message: string) => setToast((t) => ({ message, stamp: t.stamp + 1 })), []);

  // ---- load: manifest → download (real progress) → decode -------------- //
  useEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    const ctrl = new AbortController();
    let v: SplatViewer | null = null;
    setPhase("manifest");
    setError(null);
    setProgress({ loaded: 0, total: null });

    (async () => {
      const manifest = await fetchManifest(ctrl.signal);
      const found = manifest.scenes.find((s) => s.id === sceneId);
      if (!found) {
        throw new Error(
          sceneId
            ? `There's no scene called "${sceneId}" in scenes.json. Run the pipeline's publish stage, or pick a scene from the gallery.`
            : "No scene was given. Open a scene from the gallery, or add ?scene=<id> to the address.",
        );
      }
      setEntry(found);
      document.title = `${found.title} — SplatScape`;
      v = new SplatViewer(stage);
      setPhase("download");
      const bytes = await fetchWithProgress(resolveAssetUrl(found.url), setProgress, {
        signal: ctrl.signal,
        ...(found.sizeBytes ? { expectedBytes: found.sizeBytes } : {}),
      });
      setFileBytes(bytes.byteLength);
      setPhase("decode");
      await v.load(found, bytes);
      if (ctrl.signal.aborted) return;

      const a = loadAnnotations(found);
      setAnnotations(a);
      // Start a little further out, then fly in when the loader lifts.
      const home = v.fitToAspect(a.startView ?? v.defaultView());
      introView.current = home;
      v.setView(pullBack(home, 1.35));
      setViewer(v);
      setPhase("ready");
    })().catch((err: unknown) => {
      if (ctrl.signal.aborted) return;
      setError(describeError(err));
      setPhase("error");
    });

    return () => {
      ctrl.abort();
      tourRef.current?.kill();
      v?.dispose();
      setViewer(null);
    };
  }, [sceneId, attempt]);

  const onLoaderExited = useCallback(() => {
    setLoaderVisible(false);
    if (viewer && introView.current) flyTo(viewer, introView.current, { duration: 1.6 });
  }, [viewer]);

  // ---- annotations ------------------------------------------------------- //
  const updateAnnotations = useCallback(
    (fn: (a: Annotations) => Annotations) => {
      setAnnotations((prev) => {
        const next = fn(prev);
        if (entry) saveAnnotations(entry.id, next);
        return next;
      });
    },
    [entry],
  );

  // ---- actions ------------------------------------------------------------ //
  const setMode = useCallback(
    (m: NavMode) => {
      if (!viewer) return;
      viewer.setMode(m);
      setModeState(m);
    },
    [viewer],
  );

  const stopTour = useCallback(() => {
    tourRef.current?.kill();
    tourRef.current = null;
    if (viewer) stopCamera(viewer);
    setTouring(false);
    setTourStop(null);
  }, [viewer]);

  const playTour = useCallback(() => {
    if (!viewer || annotations.tour.length === 0) return;
    stopTour();
    setActiveHotspot(null);
    const tl = buildTour(viewer, annotations.tour, {
      onStop: (i) => setTourStop(i),
      onComplete: () => {
        setTouring(false);
        setTourStop(null);
      },
    });
    tourRef.current = tl;
    setTouring(true);
    tl.play(0);
  }, [viewer, annotations.tour, stopTour]);

  const goHome = useCallback(() => {
    if (!viewer) return;
    stopTour();
    flyTo(viewer, viewer.fitToAspect(annotations.startView ?? viewer.defaultView()));
  }, [viewer, annotations.startView, stopTour]);

  const openHotspot = useCallback(
    (h: Hotspot) => {
      if (!viewer) return;
      stopTour();
      setActiveHotspot(h.id);
      flyTo(viewer, h.view);
    },
    [viewer, stopTour],
  );

  const copyJson = useCallback(async () => {
    const text = annotationsAsManifestPatch(annotations);
    try {
      await navigator.clipboard.writeText(text);
      notify("Copied. Paste it into this scene's entry in scenes.json.");
    } catch {
      const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
      const a = Object.assign(document.createElement("a"), { href: url, download: `${entry?.id ?? "scene"}-annotations.json` });
      a.click();
      URL.revokeObjectURL(url);
      notify("Clipboard unavailable, so the JSON was downloaded instead.");
    }
  }, [annotations, entry, notify]);

  // ---- hotspot placement: a click (not a drag) on the canvas ------------- //
  useEffect(() => {
    const stage = stageRef.current;
    if (!viewer || !stage || !placing) return;
    let down: { x: number; y: number } | null = null;
    const onDown = (e: PointerEvent) => (down = { x: e.clientX, y: e.clientY });
    const onUp = (e: PointerEvent) => {
      if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6) return;
      const hit = viewer.pick(e.clientX, e.clientY);
      if (hit) setDraft({ point: viewer.toLocal(hit), x: e.clientX, y: e.clientY });
      down = null;
    };
    stage.addEventListener("pointerdown", onDown);
    stage.addEventListener("pointerup", onUp);
    return () => {
      stage.removeEventListener("pointerdown", onDown);
      stage.removeEventListener("pointerup", onUp);
    };
  }, [viewer, placing]);

  const saveDraft = (label: string, description: string) => {
    if (!viewer || !draft) return;
    const h: Hotspot = { id: newId("hs"), label, position: draft.point, view: viewer.getView(), ...(description ? { description } : {}) };
    updateAnnotations((a) => ({ ...a, hotspots: [...a.hotspots, h] }));
    setDraft(null);
    setPlacing(false);
    setActiveHotspot(h.id);
    notify(`Saved hotspot "${label}".`);
  };

  // ---- keyboard shortcuts ---------------------------------------------- //
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA")) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      switch (e.key) {
        case "1":
          setMode("orbit");
          break;
        case "2":
          setMode("walk");
          break;
        case "h":
        case "H":
          setPlacing((p) => !p);
          setDraft(null);
          break;
        case "t":
        case "T":
          setPanel((p) => (p === "tour" ? null : "tour"));
          break;
        case "i":
        case "I":
          setShowStats((s) => !s);
          break;
        case "r":
        case "R":
          goHome();
          break;
        case "?":
          setPanel((p) => (p === "help" ? null : "help"));
          break;
        case "Escape":
          if (draft) setDraft(null);
          else if (placing) setPlacing(false);
          else if (touring) stopTour();
          else if (activeHotspot) setActiveHotspot(null);
          else setPanel(null);
          break;
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setMode, goHome, stopTour, draft, placing, touring, activeHotspot]);

  const thumbnail = entry?.thumbnail ? resolveAssetUrl(entry.thumbnail) : null;
  const caption = touring && tourStop != null ? annotations.tour[tourStop]?.label : null;

  return (
    <div className={`viewer${placing ? " is-placing" : ""}`}>
      <div className="viewer__stage" ref={stageRef} />

      {viewer && (
        <>
          <HotspotLayer
            viewer={viewer}
            hotspots={annotations.hotspots}
            activeId={activeHotspot}
            onOpen={openHotspot}
            onRemove={(id) => {
              updateAnnotations((a) => ({ ...a, hotspots: a.hotspots.filter((h) => h.id !== id) }));
              setActiveHotspot(null);
            }}
          />

          <header className="topbar">
            <Link to="/" className="icon-btn" aria-label="Back to gallery">
              <Icon name="back" />
            </Link>
            <h1 className="topbar__title">{entry?.title}</h1>
          </header>

          {showStats && <StatsOverlay viewer={viewer} fileBytes={fileBytes} />}
          {placing && !draft && <div className="placing-hint">Click the spot to pin. Esc cancels.</div>}
          {caption && <div className="caption">{caption}</div>}
          {draft && <HotspotForm x={draft.x} y={draft.y} onSave={saveDraft} onCancel={() => setDraft(null)} />}

          <Toolbar
            mode={mode}
            onMode={setMode}
            placing={placing}
            onTogglePlacing={() => {
              setPlacing((p) => !p);
              setDraft(null);
            }}
            tourOpen={panel === "tour"}
            onToggleTour={() => setPanel((p) => (p === "tour" ? null : "tour"))}
            statsOpen={showStats}
            onToggleStats={() => setShowStats((s) => !s)}
            helpOpen={panel === "help"}
            onToggleHelp={() => setPanel((p) => (p === "help" ? null : "help"))}
            onHome={goHome}
          />

          <TourPanel
            open={panel === "tour"}
            onClose={() => setPanel(null)}
            annotations={annotations}
            playing={touring}
            currentStop={tourStop}
            onAddStop={() => {
              const stop: TourStop = { id: newId("stop"), view: viewer.getView() };
              updateAnnotations((a) => ({ ...a, tour: [...a.tour, stop] }));
            }}
            onRenameStop={(id, label) => updateAnnotations((a) => ({ ...a, tour: a.tour.map((s) => (s.id === id ? { ...s, label } : s)) }))}
            onRemoveStop={(id) => updateAnnotations((a) => ({ ...a, tour: a.tour.filter((s) => s.id !== id) }))}
            onGoToStop={(s) => flyTo(viewer, s.view)}
            onPlay={playTour}
            onStop={stopTour}
            onSetStartView={() => {
              updateAnnotations((a) => ({ ...a, startView: viewer.getView() }));
              notify("This view is now the start view.");
            }}
            onCopyJson={copyJson}
            onResetToPublished={() => {
              if (!entry) return;
              clearAnnotations(entry.id);
              setAnnotations(loadAnnotations(entry));
              notify("Local edits discarded.");
            }}
          />
          <HelpPanel open={panel === "help"} onClose={() => setPanel(null)} mode={mode} />
        </>
      )}

      {loaderVisible && (
        <LoadingScreen
          title={entry?.title ?? (sceneId || "SplatScape")}
          thumbnail={thumbnail}
          phase={phase}
          progress={progress}
          error={error}
          credit={entry?.attribution}
          onRetry={() => setAttempt((n) => n + 1)}
          onExited={onLoaderExited}
        />
      )}
      <Toast message={toast.message} stamp={toast.stamp} />
    </div>
  );
}

function describeError(err: unknown): string {
  const msg = err instanceof Error ? err.message : String(err);
  if (/Failed to fetch|NetworkError|Load failed/i.test(msg)) {
    return "The scene file couldn't be downloaded. If it's hosted on another domain (R2, Hugging Face), that host must allow cross-origin requests (CORS) — see README › Hosting large scenes.";
  }
  return msg;
}
