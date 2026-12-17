import { useRef, type ReactNode } from "react";

import { useGSAP } from "../animations/gsap";
import { panelIn, panelOut } from "../animations/ui";
import { Icon } from "./Icon";

interface Props {
  title: string;
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  actions?: ReactNode;
}

/** Side panel (bottom sheet on phones). Stays mounted so GSAP can animate it out. */
export function Panel({ title, open, onClose, children, actions }: Props) {
  const root = useRef<HTMLElement>(null);
  const first = useRef(true);

  useGSAP(
    () => {
      const el = root.current;
      if (!el) return;
      if (first.current) {
        first.current = false;
        if (!open) return; // starts hidden via CSS
      }
      if (open) panelIn(el);
      else panelOut(el);
    },
    { dependencies: [open], scope: root },
  );

  return (
    <aside ref={root} className="panel" aria-label={title} aria-hidden={!open} inert={!open}>
      <div className="panel__head">
        <h2 className="panel__title">{title}</h2>
        <button type="button" className="icon-btn" aria-label={`Close ${title}`} onClick={onClose}>
          <Icon name="close" />
        </button>
      </div>
      <div className="panel__body">{children}</div>
      {actions && <div className="panel__actions">{actions}</div>}
    </aside>
  );
}
