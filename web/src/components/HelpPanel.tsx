import type { NavMode } from "../viewer/SplatViewer";
import { Panel } from "./Panel";

export function HelpPanel({ open, onClose, mode }: { open: boolean; onClose: () => void; mode: NavMode }) {
  return (
    <Panel title="Controls" open={open} onClose={onClose}>
      <h3 className="panel__section-title">{mode === "orbit" ? "Orbit mode" : "Walk mode"}</h3>
      {mode === "orbit" ? (
        <dl className="keys">
          <dt>Drag</dt>
          <dd>Rotate around the scene</dd>
          <dt>Scroll / pinch</dt>
          <dd>Zoom</dd>
          <dt>Right-drag / two fingers</dt>
          <dd>Pan</dd>
        </dl>
      ) : (
        <dl className="keys">
          <dt>
            <kbd>W</kbd>
            <kbd>A</kbd>
            <kbd>S</kbd>
            <kbd>D</kbd>
          </dt>
          <dd>Move</dd>
          <dt>
            <kbd>Q</kbd>
            <kbd>E</kbd>
          </dt>
          <dd>Down / up</dd>
          <dt>
            <kbd>Shift</kbd>
          </dt>
          <dd>Move faster</dd>
          <dt>Drag</dt>
          <dd>Look around</dd>
          <dt>Pinch</dt>
          <dd>Step forward or back (touch)</dd>
        </dl>
      )}
      <h3 className="panel__section-title">Shortcuts</h3>
      <dl className="keys">
        <dt>
          <kbd>1</kbd>
          <kbd>2</kbd>
        </dt>
        <dd>Orbit / walk</dd>
        <dt>
          <kbd>H</kbd>
        </dt>
        <dd>Place a hotspot</dd>
        <dt>
          <kbd>T</kbd>
        </dt>
        <dd>Tour panel</dd>
        <dt>
          <kbd>R</kbd>
        </dt>
        <dd>Back to start view</dd>
        <dt>
          <kbd>I</kbd>
        </dt>
        <dd>Stats</dd>
        <dt>
          <kbd>Esc</kbd>
        </dt>
        <dd>Cancel, close or stop the tour</dd>
      </dl>
    </Panel>
  );
}
