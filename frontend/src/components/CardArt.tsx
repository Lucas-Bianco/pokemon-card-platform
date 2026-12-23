import { useEffect, useState } from "react";

/** A card picture, or a plain card with the name on it when there is no picture
 *  (none in the catalog, or the phone is offline). Decorative: the surrounding
 *  control names the card. */
export default function CardArt({ src, name }: { src?: string | null; name: string }) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [src]);
  if (!src || failed) {
    // Drawn by CSS, so a screen reader does not hear the name twice.
    return <span className="card-art card-art-blank" data-name={name} />;
  }
  return (
    <img className="card-art" src={src} alt="" loading="lazy" onError={() => setFailed(true)} />
  );
}
