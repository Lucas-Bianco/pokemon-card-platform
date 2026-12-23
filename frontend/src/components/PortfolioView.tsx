import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  getPriceHistory,
  getPortfolio,
  patchCollectionItem,
  removeHolding,
  restoreToCollection,
} from "../api/client";
import type { Portfolio, PortfolioItem, PricePoint } from "../api/types";
import {
  conditionLabel,
  finishLabel,
  formatMoney,
  formatStaleness,
  isGraded,
  sourceLabel,
} from "../lib/format";
import CardArt from "./CardArt";
import HoldingForm from "./HoldingForm";
import { useToast } from "./Toast";
import InsuranceValue from "./InsuranceValue";
import Diversification from "./Diversification";
import PortfolioHistoryChart from "./PortfolioHistoryChart";
import PriceUpdater from "./PriceUpdater";
import PrintingPicker from "./PrintingPicker";
import PriceFreshness from "./PriceFreshness";
import AcquisitionTimelineChart from "./AcquisitionTimelineChart";
import VaultExport from "./VaultExport";
import VaultImport from "./VaultImport";
import SoldLedger from "./SoldLedger";
import type { SoldPrefill } from "./SoldLedger";
import PriceChart from "./PriceChart";

interface Props {
  onOpenCard?: (card: { cardId: string; variant?: string }) => void;
  onScan?: () => void;
  onCheckPrintings?: () => void;
}

type Sort = "newest" | "value" | "name" | "set";
type Layout = "pages" | "list";
type Show = "all" | "unpriced" | "doubles" | "graded";

const LAYOUT_KEY = "cardplatform_collection_layout";
const POCKETS = 9;

function readLayout(): Layout {
  try {
    return localStorage.getItem(LAYOUT_KEY) === "list" ? "list" : "pages";
  } catch {
    return "pages";
  }
}

const VIEW_KEY = "cardplatform_collection_view";
const FRESH_VIEW: { query: string; show: Show; sort: Sort } = { query: "", show: "all", sort: "newest" };

/** The search, filter and order last used, so opening a card and coming back keeps them. */
function readView(): typeof FRESH_VIEW {
  try {
    return { ...FRESH_VIEW, ...JSON.parse(sessionStorage.getItem(VIEW_KEY) ?? "{}") };
  } catch {
    return FRESH_VIEW;
  }
}

/** Lower case without accents, so "flabebe" finds Flabébé. */
function plain(text: string): string {
  return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

/** Every word typed has to appear somewhere on the card: "charizard base", "151 holo". */
function matches(item: PortfolioItem, query: string, show: Show): boolean {
  if (show === "unpriced" && item.market_price !== null) return false;
  if (show === "doubles" && item.quantity < 2) return false;
  if (show === "graded" && !isGraded(item.condition)) return false;
  const text = plain(
    [
      item.card_name,
      item.set_name,
      item.card_id.slice(item.card_id.lastIndexOf("-") + 1),
      finishLabel(item.printing ?? item.variant),
      item.condition ? `${item.condition} ${conditionLabel(item.condition)}` : "",
      item.notes ?? "",
      item.location ?? "",
    ].join(" "),
  );
  return plain(query)
    .split(/\s+/)
    .every((word) => text.includes(word));
}

function sortItems(items: PortfolioItem[], sort: Sort): PortfolioItem[] {
  const by: Record<Sort, (a: PortfolioItem, b: PortfolioItem) => number> = {
    newest: (a, b) => (b.acquired_at ?? "").localeCompare(a.acquired_at ?? "") || b.id - a.id,
    // A card with no price is unknown, not worthless: it goes last, never among the cheap ones.
    value: (a, b) => (b.market_price ?? -1) - (a.market_price ?? -1),
    name: (a, b) => a.card_name.localeCompare(b.card_name),
    set: (a, b) => a.set_name.localeCompare(b.set_name) || a.card_id.localeCompare(b.card_id, undefined, { numeric: true }),
  };
  return [...items].sort(by[sort]);
}

function plural(n: number, one: string): string {
  return `${n} ${one}${n === 1 ? "" : "s"}`;
}

export default function PortfolioView({ onOpenCard, onScan, onCheckPrintings }: Props) {
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [error, setError] = useState<string | null>(null);
  // The card whose price history is showing is open, plus its fetched points.
  const [historyFor, setHistoryFor] = useState<number | null>(null);
  const [historyPoints, setHistoryPoints] = useState<PricePoint[] | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [editPrice, setEditPrice] = useState("");
  const [saving, setSaving] = useState(false);
  // Prefill for the sold-lot "Log a sale" form, handed down from a holding
  // row's "Log sale" button. Cleared once the SoldLedger consumes it.
  const [layout, setLayout] = useState<Layout>(readLayout);
  const [view, setView] = useState(readView);
  const { query, show, sort } = view;
  const [detailsFor, setDetailsFor] = useState<number | null>(null);
  const { toast } = useToast();

  function changeView(change: Partial<typeof FRESH_VIEW>) {
    const next = { ...view, ...change };
    setView(next);
    setOpenId(null);
    try {
      sessionStorage.setItem(VIEW_KEY, JSON.stringify(next));
    } catch {
      /* It still holds while this page is open. */
    }
  }
  // The card taken out of its pocket: its details show in the tray.
  const [openId, setOpenId] = useState<number | null>(null);
  const [salePrefill, setSalePrefill] = useState<SoldPrefill | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setPortfolio(await getPortfolio());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load your cards.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleHistory = useCallback(async (item: PortfolioItem) => {
    setHistoryFor(item.id);
    setHistoryPoints(null);
    setHistoryError(null);
    try {
      const history = await getPriceHistory(item.card_id, item.variant);
      setHistoryPoints(history.points);
    } catch (err) {
      setHistoryError(err instanceof Error ? err.message : "Could not load price history.");
    }
  }, []);

  const handleRemove = useCallback(
    async (item: PortfolioItem, quantity: number) => {
      try {
        await removeHolding(item.id, quantity);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not remove the card.");
        return;
      }
      toast(`Removed ${quantity > 1 ? `${quantity} × ` : ""}${item.card_name}`, "info", {
        label: "Undo",
        run: () =>
          void restoreToCollection(item, quantity)
            .then(load)
            .catch(() => setError(`${item.card_name} was not put back. Scan or search for it to add it again.`)),
      });
      await load();
    },
    [load, toast],
  );

  const startEdit = useCallback((item: PortfolioItem) => {
    setEditing(item.id);
    setEditPrice(item.acquired_price !== null ? String(item.acquired_price) : "");
  }, []);

  const saveEdit = useCallback(
    async (item: PortfolioItem) => {
      const trimmed = editPrice.trim();
      const acquiredPrice = trimmed === "" ? null : Number(trimmed);
      if (acquiredPrice !== null && Number.isNaN(acquiredPrice)) {
        return; // ignore non-numeric input rather than sending garbage
      }
      setSaving(true);
      try {
        await patchCollectionItem(item.id, { acquired_price: acquiredPrice });
        setEditing(null);
        await load();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not save the price you paid.");
      } finally {
        setSaving(false);
      }
    },
    [editPrice, load],
  );

  const summary = portfolio?.summary;
  // With nothing owned the server still returns a summary of zeros. Showing it would
  // state a value for a collection that does not exist, so the figures wait for a card.
  const hasHoldings = (portfolio?.items?.length ?? 0) > 0;
  const items = useMemo(() => sortItems(portfolio?.items ?? [], sort), [portfolio, sort]);
  const shown = useMemo(() => items.filter((i) => matches(i, query, show)), [items, query, show]);
  const narrowed = query.trim() !== "" || show !== "all";
  const shownWorth = shown.reduce((sum, i) => sum + (i.market_price ?? 0) * i.quantity, 0);
  const pages = useMemo(() => {
    const out: PortfolioItem[][] = [];
    for (let i = 0; i < shown.length; i += POCKETS) out.push(shown.slice(i, i + POCKETS));
    return out;
  }, [shown]);
  const oldPrices = items.filter((i) => isOld(i.market_source_updated_at)).length;
  const unsure = items.filter((i) => i.printing_unsure).length;
  const gainCards = items.filter((i) => i.unrealized !== null).length;
  const copies = items.reduce((n, i) => n + i.quantity, 0);
  const openItem = items.find((i) => i.id === openId) ?? null;

  const closeTray = useCallback(() => {
    setOpenId((id) => {
      if (id !== null) document.getElementById(`pocket-${id}`)?.focus({ preventScroll: true });
      return null;
    });
    setEditing(null);
    setHistoryFor(null);
    setDetailsFor(null);
  }, []);

  useEffect(() => {
    if (openId === null) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeTray();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [openId, closeTray]);

  // On a phone the tray covers the lower half, so bring the open pocket above it.
  useEffect(() => {
    if (openId !== null) document.getElementById(`pocket-${openId}`)?.scrollIntoView?.({ block: "nearest" });
  }, [openId]);

  function chooseLayout(next: Layout) {
    setLayout(next);
    setOpenId(null);
    try {
      localStorage.setItem(LAYOUT_KEY, next);
    } catch {
      /* The choice still holds until the app closes. */
    }
  }

  function renderPaid(item: PortfolioItem) {
    return editing === item.id ? (
      <input
        className="edit-price"
        type="number"
        inputMode="decimal"
        min="0"
        step="0.01"
        value={editPrice}
        onChange={(e) => setEditPrice(e.target.value)}
        placeholder="0.00"
        aria-label={`Paid for ${item.card_name}`}
      />
    ) : (
      formatMoney(item.acquired_price)
    );
  }

  function renderGain(item: PortfolioItem) {
    if (item.unrealized === null) return <span className="unknown">—</span>;
    return (
      <strong className={item.unrealized >= 0 ? "up" : "down"}>
        {item.unrealized >= 0 ? "+" : "−"}
        {formatMoney(Math.abs(item.unrealized))}
      </strong>
    );
  }

  function renderActions(item: PortfolioItem) {
    if (editing === item.id) {
      return (
        <>
          <button className="primary" onClick={() => saveEdit(item)} disabled={saving}>
            {saving ? "Saving…" : "Save"}
          </button>
          <button className="link" onClick={() => setEditing(null)}>
            Cancel
          </button>
        </>
      );
    }
    return (
      <>
        <button
          className="link"
          aria-expanded={historyFor === item.id}
          onClick={() => (historyFor === item.id ? setHistoryFor(null) : handleHistory(item))}
        >
          Price history
        </button>
        <button className="link" onClick={() => startEdit(item)}>
          Edit price paid
        </button>
        {openId === item.id && (
          <button className="link" onClick={() => setDetailsFor(item.id)}>
            Condition, value and place
          </button>
        )}
        <button
          className="link"
          onClick={() => {
            setOpenId(null);
            setSalePrefill({
              card_id: item.card_id,
              variant: item.variant,
              card_name: item.card_name,
              acquired_price: item.acquired_price,
            });
          }}
        >
          Log a sale
        </button>
        <RemoveButton item={item} onRemove={(n) => void handleRemove(item, n)} />
      </>
    );
  }

  function renderHistory(item: PortfolioItem) {
    if (historyFor !== item.id) return null;
    if (historyError) return <p className="error">{historyError}</p>;
    if (historyPoints === null) {
      return <div className="skeleton skeleton-block" aria-label="Loading price history" />;
    }
    return (
      <PriceChart
        points={historyPoints}
        variant={item.variant}
        onClose={() => setHistoryFor(null)}
      />
    );
  }

  return (
    <section className={`portfolio${openItem ? " has-tray" : ""}`}>
      {error && <p className="error">{error}</p>}

      {portfolio === null && !error && (
        <div className="binder-sheet" aria-label="Loading your cards">
          {Array.from({ length: POCKETS }, (_, i) => (
            <span className="pocket pocket-empty" key={i} />
          ))}
        </div>
      )}

      {portfolio !== null && !hasHoldings && (
        <div className="empty-page">
          <div className="binder-sheet" aria-hidden="true">
            {Array.from({ length: POCKETS }, (_, i) => (
              <span className="pocket pocket-empty" key={i} />
            ))}
          </div>
          <h2>Nothing here yet</h2>
          <p className="muted">Scan a card and add it, and it goes in the first pocket.</p>
          {onScan && (
            <button className="primary" onClick={onScan}>
              Scan your first card
            </button>
          )}
        </div>
      )}

      {hasHoldings && summary && (
        <>
          <dl className="valuation">
            <div className="valuation-main">
              <dt>Worth now</dt>
              <dd>
                {/* Every card unpriced means the worth is unknown, not zero. */}
                {summary.priced_items === 0 ? (
                  <span className="unknown">No prices yet</span>
                ) : (
                  formatMoney(summary.market_value)
                )}
              </dd>
            </div>
            <div>
              <dt>You paid</dt>
              <dd>{summary.cost_basis === 0 ? <span className="unknown">—</span> : formatMoney(summary.cost_basis)}</dd>
            </div>
            <div>
              <dt>Gain or loss</dt>
              <dd>
                {/* Without a price paid this would equal the worth and read as pure
                    profit. That is missing data, so it stays blank. */}
                {gainCards === 0 ? (
                  <span className="unknown">—</span>
                ) : (
                  <span className={summary.unrealized >= 0 ? "up" : "down"}>
                    {summary.unrealized >= 0 ? "+" : "−"}
                    {formatMoney(Math.abs(summary.unrealized))}
                  </span>
                )}
              </dd>
            </div>
          </dl>
          <p className="muted small valuation-note">
            {plural(copies, "card")}.
            {summary.unpriced_items > 0 &&
              ` ${summary.unpriced_items} ${summary.unpriced_items === 1 ? "has" : "have"} no price yet and ${summary.unpriced_items === 1 ? "is" : "are"} left out of the total.`}
            {oldPrices > 0 &&
              ` ${oldPrices === 1 ? "One price is" : `${oldPrices} prices are`} more than a month old.`}
            {gainCards === 0
              ? " Add what you paid for a card to see your gain."
              : gainCards < items.length &&
                ` Gain or loss covers the ${gainCards === 1 ? "one card" : `${gainCards} cards`} with a price you paid.`}
          </p>
          <PriceUpdater onUpdated={load} />
          {unsure > 0 && onCheckPrintings && (
            <div className="printing-notice">
              <p>
                {unsure === 1 ? "1 card comes" : `${unsure} cards come`} in more than one printing.
                Until you say which you have, {unsure === 1 ? "it is" : "they are"} priced as the
                standard one.
              </p>
              <button className="link" onClick={onCheckPrintings}>Check printings</button>
            </div>
          )}

          <div className="collection-search">
            <input
              type="search"
              value={query}
              onChange={(e) => changeView({ query: e.target.value })}
              placeholder="Name, set, number or place"
              aria-label="Search your cards"
              autoComplete="off"
            />
            <div className="segmented" role="group" aria-label="Layout">
              <button aria-pressed={layout === "pages"} onClick={() => chooseLayout("pages")}>
                Pages
              </button>
              <button aria-pressed={layout === "list"} onClick={() => chooseLayout("list")}>
                List
              </button>
            </div>
          </div>

          <div className="collection-tools">
            <label className="sort">
              <span>Show</span>
              <select value={show} onChange={(e) => changeView({ show: e.target.value as Show })}>
                <option value="all">All cards</option>
                <option value="unpriced">No price yet</option>
                <option value="doubles">More than one copy</option>
                <option value="graded">Graded</option>
              </select>
            </label>
            <label className="sort">
              <span>Sort</span>
              <select value={sort} onChange={(e) => changeView({ sort: e.target.value as Sort })}>
                <option value="newest">Newest first</option>
                <option value="value">Highest price</option>
                <option value="name">Name</option>
                <option value="set">Set</option>
              </select>
            </label>
          </div>

          {narrowed && (
            <p className="muted small shown-count" role="status">
              {shown.length === 0
                ? "None of your cards match."
                : `${plural(shown.reduce((n, i) => n + i.quantity, 0), "card")}${
                    shown.some((i) => i.priced) ? `, worth ${formatMoney(shownWorth)}` : ""
                  }.`}{" "}
              <button className="link" onClick={() => changeView({ query: "", show: "all" })}>
                Show all
              </button>
            </p>
          )}

          {shown.length === 0 ? null : layout === "pages" ? (
            <div className="binder-pages">
              {pages.map((page, p) => (
                <div className="binder-sheet" key={p} role="group" aria-label={`Page ${p + 1} of ${pages.length}`}>
                  {page.map((item) => (
                    <button
                      key={item.id}
                      id={`pocket-${item.id}`}
                      className="pocket"
                      aria-pressed={openId === item.id}
                      aria-label={`${item.card_name}, ${item.set_name}, ${item.quantity === 1 ? "1 copy" : `${item.quantity} copies`}${isGraded(item.condition) ? `, ${item.condition}` : ""}, ${item.market_price === null ? "no price yet" : formatMoney(item.market_price)}`}
                      onClick={() => {
                        if (openId === item.id) {
                          closeTray();
                        } else {
                          setEditing(null);
                          setHistoryFor(null);
                          setDetailsFor(null);
                          setOpenId(item.id);
                        }
                      }}
                    >
                      <span className="sleeve">
                        <CardArt src={item.image_small} name={item.card_name} />
                        {isGraded(item.condition) && <span className="grade">{item.condition}</span>}
                        {item.quantity > 1 && <span className="copies">×{item.quantity}</span>}
                      </span>
                      <span className="pocket-price">
                        {item.market_price === null ? (
                          <span className="unpriced">No price</span>
                        ) : (
                          formatMoney(item.market_price)
                        )}
                      </span>
                    </button>
                  ))}
                  {Array.from({ length: POCKETS - page.length }, (_, i) => (
                    <span className="pocket pocket-empty" key={`empty-${i}`} aria-hidden="true" />
                  ))}
                </div>
              ))}
            </div>
          ) : (
            <div className="portfolio-table-wrap">
              <table className="portfolio-table">
                <thead>
                  <tr>
                    <th>Copies</th>
                    <th>Card</th>
                    <th className="col-variant">Finish</th>
                    <th className="col-set">Set</th>
                    <th>Paid</th>
                    <th>Worth</th>
                    <th>Gain</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((item) => (
                    <Fragment key={item.id}>
                      <tr className="holding-row">
                        <td data-label="Copies">{item.quantity}</td>
                        <td data-label="Card" className="name">
                          {item.card_name}
                        </td>
                        <td data-label="Finish" className="col-variant">
                          {finishLabel(item.printing ?? item.variant)}
                        </td>
                        <td data-label="Set" className="muted col-set">
                          {item.set_name}
                        </td>
                        <td data-label="Paid">{renderPaid(item)}</td>
                        <td data-label="Worth">
                          {item.market_price !== null ? (
                            <span>
                              {formatMoney(item.market_price)}
                              {item.market_source_updated_at && (
                                <span className="muted small"> as of {item.market_source_updated_at}</span>
                              )}
                            </span>
                          ) : (
                            <span className="unpriced">No price yet</span>
                          )}
                        </td>
                        <td data-label="Gain">{renderGain(item)}</td>
                        <td data-label="Actions" className="actions">
                          {renderActions(item)}
                        </td>
                      </tr>
                      {historyFor === item.id && (
                        <tr className="chart-row">
                          <td colSpan={8} className="chart-cell">
                            {renderHistory(item)}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {openItem && (
            <Tray key={openItem.id} item={openItem} onClose={closeTray}>
              <dl className="facts">
                <div>
                  <dt>Worth now</dt>
                  <dd>
                    {openItem.market_price === null ? (
                      <span className="unpriced">No price yet</span>
                    ) : (
                      formatMoney(openItem.market_price)
                    )}
                  </dd>
                </div>
                <div>
                  <dt>You paid</dt>
                  <dd>{renderPaid(openItem)}</dd>
                </div>
                <div>
                  <dt>Gain or loss</dt>
                  <dd>{renderGain(openItem)}</dd>
                </div>
              </dl>
              {openItem.market_price !== null && (
                <p className="muted small tray-source">
                  {sourceLabel(openItem.market_source)}, {formatStaleness(openItem.market_source_updated_at)}
                </p>
              )}
              {isGraded(openItem.condition) && openItem.own_value == null && detailsFor !== openItem.id && (
                <p className="small tray-warning">
                  {openItem.market_price === null ? "There is no" : "This is an ungraded"} price. Tap
                  Condition, value and place to say what your {openItem.condition} is worth.
                </p>
              )}
              {detailsFor === openItem.id ? (
                <HoldingForm
                  item={openItem}
                  onCancel={() => setDetailsFor(null)}
                  onSaved={async () => {
                    setDetailsFor(null);
                    await load();
                  }}
                />
              ) : (
                <PrintingPicker item={openItem} onChanged={load} />
              )}
              {renderHistory(openItem)}
              <div className="tray-actions" hidden={detailsFor === openItem.id}>
                {onOpenCard && editing !== openItem.id && (
                  <button
                    className="primary"
                    onClick={() => onOpenCard({ cardId: openItem.card_id, variant: openItem.variant })}
                  >
                    Open card page
                  </button>
                )}
                {renderActions(openItem)}
              </div>
            </Tray>
          )}
        </>
      )}

      {/* Stays open: "Log a sale" on a card fills in this form and scrolls to it. */}
      {portfolio !== null && (
        <section className="vault-section vault-tools" aria-label="Sales, import and export">
          <h2>Sales, import and export</h2>
          <SoldLedger prefill={salePrefill} onPrefillConsumed={() => setSalePrefill(null)} />
          <VaultImport />
          {hasHoldings && <VaultExport />}
        </section>
      )}

      {hasHoldings && summary && (
        <details className="vault-section vault-analytics">
          <summary>Reports</summary>
          {summary.allocation.length > 1 && (
            <div className="allocation">
              <h3>Worth by set</h3>
              <ul>
                {summary.allocation.map((a) => (
                  <li key={a.set_id}>
                    <span>{a.set_name}</span>
                    <span className="muted small">{plural(a.item_count, "card")}</span>
                    <strong>
                      {a.market_value > 0 ? (
                        formatMoney(a.market_value)
                      ) : (
                        <span className="unpriced">No price yet</span>
                      )}
                    </strong>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {summary.top_gainers.length + summary.top_losers.length > 0 && (
            <div className="movers">
              <h3>Biggest gains and losses</h3>
              <ul>
                {summary.top_gainers.map((m) => (
                  <li key={`g-${m.id}`} className="up">
                    {m.card_name} +{formatMoney(m.unrealized)}
                  </li>
                ))}
                {summary.top_losers.map((m) => (
                  <li key={`l-${m.id}`} className="down">
                    {m.card_name} −{formatMoney(Math.abs(m.unrealized as number))}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <InsuranceValue />
          <Diversification />
          <PortfolioHistoryChart />
          <PriceFreshness />
          <AcquisitionTimelineChart />
        </details>
      )}
    </section>
  );
}

const MONTH_MS = 31 * 86_400_000;

function isOld(date: string | null): boolean {
  if (!date) return false;
  const then = new Date(date.replace(/\//g, "-")).getTime();
  return Number.isFinite(then) && Date.now() - then > MONTH_MS;
}

/** The card taken out of its pocket. Not modal: tapping another pocket swaps it. */
function Tray({
  item,
  onClose,
  children,
}: {
  item: PortfolioItem;
  onClose: () => void;
  children: React.ReactNode;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus({ preventScroll: true }), []);
  return (
    <aside className="tray" aria-label="Card details">
      <div className="tray-head">
        <CardArt src={item.image_small} name={item.card_name} />
        <div>
          <h2 ref={heading} tabIndex={-1}>
            {item.card_name}
          </h2>
          <p className="muted small">
            {item.set_name}, {finishLabel(item.printing ?? item.variant).toLowerCase()}
            {item.condition ? `, ${isGraded(item.condition) ? item.condition : conditionLabel(item.condition).toLowerCase()}` : ""}
            {item.quantity > 1 ? `, ${item.quantity} copies` : ""}
          </p>
          {item.location && <p className="small tray-place">Kept in: {item.location}</p>}
          {item.notes && <p className="muted small">{item.notes}</p>}
        </div>
        <button className="tray-close" onClick={onClose} aria-label="Close">
          ×
        </button>
      </div>
      {children}
    </aside>
  );
}

/** Asks once more before a card leaves the collection, and how many when there are several. */
function RemoveButton({ item, onRemove }: { item: PortfolioItem; onRemove: (quantity: number) => void }) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <button className="link danger" onClick={() => setAsking(true)}>
        Remove
      </button>
    );
  }
  return (
    <span className="confirm" role="group" aria-label={`Remove ${item.card_name}?`}>
      {item.quantity > 1 && (
        <button
          className="link danger"
          onClick={() => {
            setAsking(false);
            onRemove(1);
          }}
        >
          Just one
        </button>
      )}
      <button className="link danger" onClick={() => onRemove(item.quantity)}>
        {item.quantity > 1 ? `Yes, remove all ${item.quantity}` : "Yes, remove it"}
      </button>
      <button className="link" onClick={() => setAsking(false)}>
        Keep it
      </button>
    </span>
  );
}
