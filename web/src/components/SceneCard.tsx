import { useRef } from "react";
import { Link } from "react-router-dom";

import { gsap, motion, useGSAP } from "../animations/gsap";
import { formatBytes, formatCount } from "../lib/format";
import { resolveAssetUrl, type SceneEntry } from "../lib/manifest";

/**
 * A capture in the gallery. On hover/focus the print "develops" — the muted
 * thumbnail cross-fades to full colour (an opacity tween, compositor-only).
 */
export function SceneCard({ scene }: { scene: SceneEntry }) {
  const ref = useRef<HTMLAnchorElement>(null);
  const { contextSafe } = useGSAP({ scope: ref });

  const develop = contextSafe((on: boolean) => {
    gsap.to(".scene-card__img--developed", { opacity: on ? 1 : 0, duration: motion(on ? 0.5 : 0.35), ease: "power2.out", overwrite: true });
  });

  const thumb = scene.thumbnail ? resolveAssetUrl(scene.thumbnail) : null;
  const psnr = scene.metrics?.psnr;

  return (
    <Link
      ref={ref}
      className="scene-card"
      to={`/view?scene=${encodeURIComponent(scene.id)}`}
      onMouseEnter={() => develop(true)}
      onMouseLeave={() => develop(false)}
      onFocus={() => develop(true)}
      onBlur={() => develop(false)}
    >
      <div className="scene-card__print">
        {thumb ? (
          <>
            <img className="scene-card__img" src={thumb} alt="" loading="lazy" />
            <img className="scene-card__img scene-card__img--developed" src={thumb} alt="" loading="lazy" />
          </>
        ) : (
          <div className="scene-card__plate" aria-hidden>
            {scene.title}
          </div>
        )}
      </div>
      <h2 className="scene-card__title">{scene.title}</h2>
      {scene.description && <p className="scene-card__desc">{scene.description}</p>}
      <dl className="facts">
        <div>
          <dt>Splats</dt>
          <dd>{formatCount(scene.gaussianCount)}</dd>
        </div>
        <div>
          <dt>Size</dt>
          <dd>{formatBytes(scene.sizeBytes)}</dd>
        </div>
        <div>
          <dt>PSNR</dt>
          <dd className={psnr != null && psnr >= 25 ? "is-good" : undefined}>{psnr != null ? `${psnr.toFixed(1)} dB` : "—"}</dd>
        </div>
      </dl>
    </Link>
  );
}
