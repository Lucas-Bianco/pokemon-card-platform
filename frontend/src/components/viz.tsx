// Bar lists for Money → Overview. Plain HTML; empty lists say so.
import type { Allocation, PortfolioItem } from "../api/types";

function formatMoney(n: number | null | undefined): string {
  if (n == null) return "—";
  return n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
}

// Worth by set, largest first. One hue: the bars compare amounts, and the names
// already say which set is which. Unpriced sets are counted, never drawn as zero.
export function SetBars({ allocation, limit = 8 }: { allocation: Allocation[]; limit?: number }) {
  const priced = [...(allocation ?? [])]
    .filter((a) => a.market_value > 0)
    .sort((a, b) => b.market_value - a.market_value);
  const unpriced = (allocation ?? []).length - priced.length;
  if (priced.length === 0) {
    return <p className="muted small">No set has a price yet.</p>;
  }
  const max = priced[0].market_value;
  const more = priced.length - limit;
  return (
    <>
      <ul className="movers set-bars">
        {priced.slice(0, limit).map((a) => (
          <li key={a.set_id} className="mover-row">
            <span className="mover-name" title={a.set_name}>{a.set_name}</span>
            <span className="mover-track" aria-hidden="true">
              <span className="mover-bar" style={{ width: `${Math.max(1, (a.market_value / max) * 100)}%` }} />
            </span>
            <span className="mover-amt">{formatMoney(a.market_value)}</span>
          </li>
        ))}
      </ul>
      {(more > 0 || unpriced > 0) && (
        <p className="muted small">
          {[
            more > 0 ? `${more} smaller set${more === 1 ? "" : "s"} not shown` : null,
            unpriced > 0 ? `${unpriced} set${unpriced === 1 ? " has" : "s have"} no price yet` : null,
          ]
            .filter(Boolean)
            .join(". ")}
          .
        </p>
      )}
    </>
  );
}

// Horizontal bars for top gainers / losers. Each row: name, a signed bar, and the
// unrealized amount. Honest-empty when the list is empty.
export function MoverBars({ items, kind }: { items: PortfolioItem[]; kind: "gainers" | "losers" }) {
  const rows = (items ?? []).slice(0, 5);
  if (rows.length === 0) {
    return <p className="muted small movers-empty">{kind === "gainers" ? "No gainers yet." : "No losers yet."}</p>;
  }
  const max = Math.max(1, ...rows.map((r) => Math.abs(r.unrealized ?? 0)));
  const color = kind === "gainers" ? "var(--ok)" : "var(--down)";
  return (
    <ul className={`movers movers-${kind}`}>
      {rows.map((r) => {
        const u = r.unrealized ?? 0;
        const pct = Math.min(100, (Math.abs(u) / max) * 100);
        return (
          <li key={r.id} className="mover-row">
            <span className="mover-name" title={r.card_name}>{r.card_name}</span>
            <span className="mover-track" aria-hidden="true">
              <span className="mover-bar" style={{ width: `${pct}%`, background: color }} />
            </span>
            <span className={`mover-amt ${u >= 0 ? "up" : "down"}`}>{formatMoney(u)}</span>
          </li>
        );
      })}
    </ul>
  );
}