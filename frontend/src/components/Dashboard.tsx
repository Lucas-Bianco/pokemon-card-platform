// Money → Overview. Reads GET /collection/portfolio once: what the cards are worth,
// where that worth sits, and what moved. Empty or failed loads say so and never show
// a made-up figure. No button here may be named exactly "Scan" (see lib/nav.ts).
import { useEffect, useState } from "react";
import { getPortfolio } from "../api/client";
import type { Portfolio, PortfolioSummary } from "../api/types";
import { features } from "../lib/features";
import { MoverBars, SetBars } from "./viz";

type Tab = "scan" | "vault" | "alerts" | "deals" | "prices" | "ledger" | "sealed" | "catalog" | "browse" | "shop" | "wants" | "more";

function formatMoney(n: number | null | undefined): string {
  if (n == null) return "—";
  return n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
}

export default function Dashboard({
  unread,
  onNavigate,
  onWatchCard,
}: {
  unread: number;
  onNavigate: (tab: Tab) => void;
  onWatchCard: () => void;
}) {
  const [summary, setSummary] = useState<PortfolioSummary | null>(null);
  // Only cards with both a price and a cost can show a gain.
  const [gainCards, setGainCards] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    // try/catch: a failed/empty portfolio degrades to an honest empty state,
    // never throws to an unmounted component (the BulkScan stub returns {} here).
    getPortfolio()
      .then((p: Portfolio) => {
        if (cancelled) return;
        setSummary(p?.summary ?? null);
        setGainCards((p?.items ?? []).filter((i) => i.unrealized !== null).length);
      })
      .catch(() => {
        if (cancelled) return;
        setSummary(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const market = summary?.market_value ?? 0;
  const cost = summary?.cost_basis ?? 0;
  const unrealized = summary?.unrealized ?? 0;
  const priced = summary?.priced_items ?? 0;
  const unpriced = summary?.unpriced_items ?? 0;
  const hasHoldings = market > 0 || cost > 0 || priced + unpriced > 0;

  if (loading) {
    return <div className="dashboard dashboard-loading" aria-busy="true"><p className="muted">Loading your collection…</p></div>;
  }

  if (!hasHoldings) {
    return (
      <div className="dashboard dashboard-empty">
        <h2 className="dashboard-h">Nothing to add up yet</h2>
        <p className="muted">Scan a card and its worth shows up here.</p>
        <div className="dashboard-ctas">
          <button className="primary" onClick={() => onNavigate("scan")}>Start scanning</button>
          <button className="link" onClick={() => onNavigate("browse")}>Search the catalog</button>
        </div>
      </div>
    );
  }

  const up = unrealized >= 0;
  const gainKnown = gainCards > 0;
  const gainers = summary?.top_gainers ?? [];
  const losers = summary?.top_losers ?? [];
  return (
    <div className="dashboard">
      <dl className="valuation">
        <div className="valuation-main">
          <dt>Worth now</dt>
          <dd>{priced > 0 ? formatMoney(market) : "No prices yet"}</dd>
        </div>
        <div>
          <dt>You paid</dt>
          <dd>{cost > 0 ? formatMoney(cost) : "—"}</dd>
        </div>
        <div>
          <dt>Gain or loss</dt>
          <dd className={gainKnown ? (up ? "up" : "down") : "unknown"}>
            {gainKnown ? `${up ? "+" : "−"}${formatMoney(Math.abs(unrealized))}` : "—"}
          </dd>
        </div>
      </dl>
      {unpriced > 0 && (
        <p className="muted small valuation-note">
          {unpriced} of {priced + unpriced} cards have no price yet and are left out of the total.
        </p>
      )}

      {gainKnown && gainCards < priced && (
        <p className="muted small valuation-note">
          Gain or loss covers the {gainCards === 1 ? "one card" : `${gainCards} cards`} with a price you paid.
        </p>
      )}

      <div className="dashboard-grid">
        <section>
          <h2>Worth by set</h2>
          <SetBars allocation={summary?.allocation ?? []} />
        </section>
        <section>
          <h2>Biggest gains and losses</h2>
          {gainers.length + losers.length === 0 ? (
            <p className="muted small">
              Add what you paid for your cards, and the ones that moved most show up here.
            </p>
          ) : (
            <>
              {gainers.length > 0 && <MoverBars items={gainers} kind="gainers" />}
              {losers.length > 0 && <MoverBars items={losers} kind="losers" />}
            </>
          )}
        </section>
      </div>

      <div className="dashboard-ctas">
        <button className="link" onClick={() => onNavigate("prices")}>Look up a price</button>
        {features.ebay && (
          <button className="link" onClick={() => onNavigate("deals")}>Find deals</button>
        )}
        <button className="link" onClick={onWatchCard}>Watch a card</button>
        {unread > 0 && <button className="link" onClick={() => onNavigate("alerts")}>View alerts</button>}
      </div>
    </div>
  );
}
