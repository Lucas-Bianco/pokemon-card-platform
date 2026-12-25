import { useEffect, useRef, useState } from "react";

import { searchCards } from "../api/client";
import type { CardSearchResult } from "../api/types";
import CardArt from "./CardArt";

export function Choice({
  id, name, set, number, art, disabled, onPick,
}: {
  id: string; name: string; set: string; number: string; art: string | null;
  disabled: boolean; onPick: (cardId: string) => void;
}) {
  return (
    <button className="pocket" disabled={disabled} onClick={() => onPick(id)}>
      <span className="sleeve"><CardArt src={art} name={name} /></span>
      <span className="checklist-name">{name}, {set} {number}</span>
    </button>
  );
}

/** Find a card by name when the scanner could not, or got it wrong. */
export default function CardSearch({
  disabled,
  onPick,
  placeholder = "Not there? Type its name",
}: {
  disabled: boolean;
  onPick: (cardId: string, card: CardSearchResult) => void;
  placeholder?: string;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<CardSearchResult[] | null>(null);
  const [failed, setFailed] = useState(false);
  const latest = useRef(0);

  useEffect(() => {
    const q = query.trim();
    const mine = ++latest.current;
    if (q.length < 2) {
      setResults(null);
      return;
    }
    const timer = setTimeout(() => {
      searchCards(q, 60)
        .then((r) => {
          if (mine !== latest.current) return;
          setFailed(false);
          setResults(r);
        })
        .catch(() => mine === latest.current && setFailed(true));
    }, 250);
    return () => clearTimeout(timer);
  }, [query]);

  return (
    <>
      <input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder={placeholder}
        aria-label="Search for the card"
        autoComplete="off"
      />
      {failed && <p className="error">Search did not work. Try again.</p>}
      {results?.length === 0 && <p className="muted">No card by that name.</p>}
      {results && results.length > 0 && (
        <ul className="review-choices binder-sheet">
          {results.map((c) => (
            <li key={c.id}>
              <Choice id={c.id} name={c.name} set={c.set_name} number={c.number} art={c.image_small} disabled={disabled} onPick={(id) => onPick(id, c)} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
