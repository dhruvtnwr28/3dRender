import type { Annotations } from "../lib/annotations";
import type { TourStop } from "../lib/manifest";
import { Icon } from "./Icon";
import { Panel } from "./Panel";

interface Props {
  open: boolean;
  onClose: () => void;
  annotations: Annotations;
  playing: boolean;
  currentStop: number | null;
  onAddStop: () => void;
  onRenameStop: (id: string, label: string) => void;
  onRemoveStop: (id: string) => void;
  onGoToStop: (stop: TourStop) => void;
  onPlay: () => void;
  onStop: () => void;
  onSetStartView: () => void;
  onCopyJson: () => void;
  onResetToPublished: () => void;
}

export function TourPanel(p: Props) {
  const stops = p.annotations.tour;
  return (
    <Panel
      title="Guided tour"
      open={p.open}
      onClose={p.onClose}
      actions={
        <>
          {p.playing ? (
            <button type="button" className="btn btn--primary" onClick={p.onStop}>
              <Icon name="stop" /> Stop tour
            </button>
          ) : (
            <button type="button" className="btn btn--primary" onClick={p.onPlay} disabled={stops.length === 0}>
              <Icon name="play" /> Play tour
            </button>
          )}
          <button type="button" className="btn" onClick={p.onAddStop} disabled={p.playing}>
            <Icon name="plus" /> Add current view
          </button>
        </>
      }
    >
      <p className="panel__hint">
        Frame a view, then add it as a stop. The tour flies through the stops in order and pauses at each one.
      </p>

      {stops.length === 0 ? (
        <p className="panel__hint">No stops yet.</p>
      ) : (
        <ol className="stop-list">
          {stops.map((stop, i) => (
            <li key={stop.id} className={`stop${p.currentStop === i ? " is-current" : ""}`}>
              <span className="stop__index">{i + 1}</span>
              <input
                className="stop__label"
                aria-label={`Caption for stop ${i + 1}`}
                value={stop.label ?? ""}
                placeholder="Add a caption"
                onChange={(e) => p.onRenameStop(stop.id, e.target.value)}
              />
              <span>
                <button type="button" className="icon-btn" aria-label={`Go to stop ${i + 1}`} onClick={() => p.onGoToStop(stop)}>
                  <Icon name="camera" />
                </button>
                <button type="button" className="icon-btn" aria-label={`Remove stop ${i + 1}`} onClick={() => p.onRemoveStop(stop.id)}>
                  <Icon name="trash" />
                </button>
              </span>
            </li>
          ))}
        </ol>
      )}

      <h3 className="panel__section-title">Sharing</h3>
      <p className="panel__hint">
        Hotspots and tour stops are saved in this browser. To publish them, copy the JSON and paste it into this scene's entry in
        web/public/scenes/scenes.json.
      </p>
      <div className="loader__error-actions">
        <button type="button" className="btn" onClick={p.onSetStartView}>
          <Icon name="home" /> Use view as start
        </button>
        <button type="button" className="btn" onClick={p.onCopyJson}>
          <Icon name="copy" /> Copy JSON
        </button>
        <button type="button" className="btn btn--quiet btn--danger" onClick={p.onResetToPublished}>
          <Icon name="reset" /> Discard local edits
        </button>
      </div>
    </Panel>
  );
}
