import { useCallback, useEffect, useState } from "react";

import { useIsDesktop } from "../lib/useIsDesktop";
import { useRoute } from "../lib/useRoute";
import type { TabView } from "../lib/route";
import { ALERTS, NAV_GROUPS, groupOf, viewLabel, type NavGroup } from "../lib/nav";
import { readWelcomeSeen, writeWelcomeSeen, readFirstScanDone, writeFirstScanDone } from "../lib/welcome";
import { getUnreadCount } from "../api/client";
import type { RecognizeResponse } from "../api/types";
import AlertsFeed from "./AlertsFeed";
import Binder from "./Binder";
import Wants from "./Wants";
import CameraCapture from "./CameraCapture";
import CardDetail from "./CardDetail";
import CornerAdjust from "./CornerAdjust";
import Browse from "./Browse";
import Dashboard from "./Dashboard";
import Deals from "./Deals";
import { finishLabel } from "../lib/format";
import { PLACE_MAX } from "../lib/place";
import More from "./More";
import PrintingCheck from "./PrintingCheck";
import ReviewScans from "./ReviewScans";
import PortfolioView from "./PortfolioView";
import PriceLookup from "./PriceLookup";
import TradeCheck from "./TradeCheck";
import StackPane from "./StackPane";
import type { Stack } from "../lib/useStack";
import ScanResult, { type AddedCard } from "./ScanResult";
import SealedCatalog from "./SealedCatalog";
import SetDetail from "./SetDetail";
import Sets from "./Sets";
import SealedDeals from "./SealedDeals";
import SealedLedger from "./SealedLedger";
import Sorter from "./Sorter";
import ShopAssistant from "./ShopAssistant";
import WatchCardSheet from "./WatchCardSheet";
import WelcomeOverlay from "./WelcomeOverlay";
import { CommandPalette } from "./CommandPalette";
import { useToast } from "./Toast";

// The scan flow stays owned by App (which holds the recognition state and the
// scan-log callbacks); AppShell receives it as a bundle so it can render the
// Scan tab without knowing the recognition mechanics.
export interface BulkFlow {
  results: RecognizeResponse[];
  batchId: string | null;
  scanIds: (number | null)[];
  variants: string[];
  logStatus: ("saved" | "failed" | null)[];
  busy: boolean;
  error: string | null;
  note: string | null;
  variantOptions: string[];
  onCapture: (image: Blob) => void;
  added?: (AddedCard | null)[];
  onConfirm: (i: number, acquiredPrice: number | null, quantity: number) => void | Promise<unknown>;
  onPick: (
    i: number,
    cardId: string,
    acquiredPrice: number | null,
    quantity: number,
  ) => void | Promise<unknown>;
  onUndo?: (i: number) => void;
  onPrinting?: (i: number, added: AddedCard) => void;
  onReject: (i: number) => void;
  onRescan: (i: number) => void;
  onVariantChange: (i: number, variant: string) => void;
  onAddAll: () => void;
  /** Where this page is kept, and whether its cards are already in the collection. */
  place: string;
  onPlaceChange: (place: string) => void;
  owned: boolean;
  onOwnedChange: (owned: boolean) => void;
  /** Why a card's place was not saved, per cell. */
  cellNotes: (string | null)[];
}

export type ScanMode = "single" | "stack" | "bulk";

export interface ScanFlow {
  result: RecognizeResponse | null;
  variant: string;
  scanId: number | null;
  busy: boolean;
  error: string | null;
  note: string | null;
  adjusting: boolean;
  lastImage: Blob | null;
  canAdjust: boolean;
  onCapture: (image: Blob) => void;
  onCorners: (corners: [number, number][]) => void;
  // Resolve to false when the card was not saved.
  onConfirm: (acquiredPrice: number | null, quantity: number) => void | Promise<unknown>;
  onPick: (cardId: string, acquiredPrice: number | null, quantity: number) => void | Promise<unknown>;
  onVariantChange?: (variant: string) => void;
  added?: AddedCard | null;
  /** Cards added since the app was opened. */
  addedCount?: number;
  onUndo?: () => void;
  onPrinting?: (added: AddedCard) => void;
  onReject: () => void;
  onRescan: () => void;
  onAdjust: () => void;
  onCancelAdjust: () => void;
  // Phase 4 bulk mode (additive). `mode` defaults to "single"; `bulk` is null
  // unless the user has toggled into bulk, so the single-card path is untouched.
  mode: ScanMode;
  onToggleMode: (mode: ScanMode) => void;
  stack: Stack;
  bulk: BulkFlow | null;
}

interface Props {
  scan: ScanFlow;
}

// Four places (lib/nav.ts) plus the bell and search in the header. Card and set
// details open over the current screen; Back returns to it.
export default function AppShell({ scan }: Props) {
  const { toast } = useToast();
  // The tab, the open set and the open card live in the URL rather than in
  // component state, so a reload lands back where the user was, a link can
  // point at a specific tab/card/set, and the manifest's `?view=` home-screen
  // shortcuts resolve. See lib/route.ts for the scheme.
  const { route, navigate, back } = useRoute();
  const { view, set: selectedSet, card: selectedCard } = route;
  const [unread, setUnread] = useState(0);
  const isDesktop = useIsDesktop();
  // The WatchCardSheet is app-level so any surface (AlertsFeed empty-state
  // CTA, CardDetail "Watch this card", the scan onboarding nudge) can open it
  // preselected to a card. `card` is undefined for the no-preselect CTA.
  const [watchSheet, setWatchSheet] = useState<{
    open: boolean;
    cardId?: string;
    variant?: string;
  }>({ open: false });
  const [paletteOpen, setPaletteOpen] = useState(false);
  // First-run welcome overlay. Read once at mount so a reload
  // honours the dismissed flag; the overlay is shown only on the Scan landing,
  // never over a card/set detail or another tab.
  const [welcomeOpen, setWelcomeOpen] = useState(() => !readWelcomeSeen());
  // First-scan gate: retires the CameraCapture hint and gates the one-time
  // "Added to your Vault" bridge toast to the very first confirm. Read once at
  // mount so a reload respects a prior first scan.
  const [firstScanDone, setFirstScanDone] = useState(() => readFirstScanDone());

  function openWatchSheet(card?: { cardId?: string; variant?: string }) {
    setWatchSheet({ open: true, cardId: card?.cardId, variant: card?.variant });
  }
  function closeWatchSheet() {
    setWatchSheet((prev) => ({ ...prev, open: false }));
  }

  function refreshUnread() {
    getUnreadCount()
      .then(setUnread)
      .catch(() => setUnread(0));
  }

  // Unread badge for the Alerts tab. Fetched on mount; refreshed when a watch
  // is created (the sheet's onCreated) so the badge reflects new activity. A
  // failed count is honest zero (no fake badge), not an error.
  useEffect(() => {
    refreshUnread();
  }, []);

  // Selecting a tab clears both overlays, exactly as the previous state-based
  // version did. Stable identity (navigate is stable, and this reads nothing
  // from the current route), so the keydown effect below can hold it without
  // going stale.
  const selectTab = useCallback(
    (tab: TabView) => navigate({ view: tab, set: null, card: null }),
    [navigate],
  );

  // Overlays push a history entry, so Back peels one layer off the stack
  // (card → set → tab) instead of leaving the app. Opening a card keeps the
  // view and any open set beneath it, which is what makes sets → set → card
  // unwind one step at a time.
  function openCard(card: { cardId: string; variant?: string }) {
    navigate({ ...route, card });
  }
  // `back` walks the entry that opening the card pushed, so the in-app Back
  // button and the browser Back button agree. On a card that was deep-linked
  // or reloaded into there is no such entry, so it rewrites to the layer
  // underneath instead — the set detail if one is open, otherwise the tab.
  function closeCard() {
    back({ ...route, card: null });
  }
  function openSet(setId: string) {
    navigate({ ...route, set: setId, card: null });
  }
  function closeSet() {
    back({ ...route, set: null, card: null });
  }

  // Cmd/Ctrl+K toggles the command palette; Escape closes it. Digit-key
  // shortcuts (1-4) jump to the four places, but only when NOT typing in an input,
  // textarea, select, or contenteditable — so typing in a search box never
  // jumps tabs. Cmd/Ctrl+K and Escape always work.
  useEffect(() => {
    function isTyping() {
      const el = document.activeElement;
      if (!el) return false;
      const tag = el.tagName;
      return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (el as HTMLElement).isContentEditable;
    }
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) {
        e.preventDefault();
        setPaletteOpen((o) => !o);
        return;
      }
      if (e.key === "Escape") {
        setPaletteOpen(false);
        return;
      }
      if (isTyping()) return;
      const group = NAV_GROUPS[Number(e.key) - 1];
      if (group) {
        e.preventDefault();
        selectTab(group.views[0].view);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectTab]);

  const group = groupOf(view);
  const detailOpen = !!selectedCard || !!selectedSet;
  // The phone names the place and lets the row beneath name the screen; the desktop
  // sidebar already shows both, so the title names the screen itself.
  const title = selectedCard
    ? "Card"
    : selectedSet
      ? "Set"
      : isDesktop || !group
        ? viewLabel(view)
        : group.label;

  function renderView() {
    if (selectedCard) {
      return (
        <CardDetail
          cardId={selectedCard.cardId}
          variant={selectedCard.variant}
          onBack={closeCard}
          onWatchCard={(c) => openWatchSheet(c)}
        />
      );
    }
    if (selectedSet) {
      return (
        <SetDetail
          setId={selectedSet}
          onBack={closeSet}
          onSelectCard={(cardId) => openCard({ cardId })}
        />
      );
    }
    switch (view) {
      case "scan":
        return (
          <ScanPane
            scan={scan}
            firstScanDone={firstScanDone}
            onFirstScan={() => {
              if (firstScanDone) return;
              writeFirstScanDone();
              setFirstScanDone(true);
              toast("Added. You can see it under My cards.", "success");
            }}
            onViewCard={(cardId) => openCard({ cardId })}
            onWatchCard={(card) => openWatchSheet(card)}
          />
        );
      case "home":
        return (
          <Dashboard
            unread={unread}
            onNavigate={(tab) => selectTab(tab)}
            onWatchCard={() => openWatchSheet()}
          />
        );
      case "vault":
        return (
          <PortfolioView
            onOpenCard={openCard}
            onScan={() => selectTab("scan")}
            onCheckPrintings={() => selectTab("printings")}
          />
        );
      case "printings":
        return <PrintingCheck onDone={() => selectTab("vault")} />;
      case "binder":
        return <Binder />;
      case "wants":
        return <Wants />;
      case "alerts":
        return (
          <AlertsFeed onOpenCard={(c) => openCard(c)} onWatchCard={(c) => openWatchSheet(c)} />
        );
      case "deals":
        return <Deals onOpenCard={(c) => openCard(c)} />;
      case "prices":
        return <PriceLookup />;
      case "trade":
        return <TradeCheck />;
      case "ledger":
        return <SealedLedger />;
      case "sealed":
        return <SealedDeals />;
      case "catalog":
        return <SealedCatalog />;
      case "browse":
        return <Browse onSelectCard={(c) => openCard(c)} />;
      case "sets":
        return <Sets onSelectSet={(id) => openSet(id)} />;
      case "shop":
        return <ShopAssistant />;
      case "more":
        return <More />;
      case "review":
        return <ReviewScans />;
      case "sorter":
        return <Sorter />;
    }
  }

  return (
    <main className="app app-shell">
      <header className="persistent-header">
        <div className="app-header">
          <h1>{title}</h1>
          <button className="search-trigger" onClick={() => setPaletteOpen(true)} aria-label="Search">
            <SearchGlyph />
            <span className="search-trigger-text" aria-hidden="true">
              Search cards
            </span>
          </button>
          <button
            className="bell"
            aria-label={unread > 0 ? `${ALERTS.label}, ${unread} unread` : ALERTS.label}
            aria-current={view === "alerts" && !detailOpen ? "page" : undefined}
            title={ALERTS.desc}
            onClick={() => selectTab("alerts")}
          >
            <BellGlyph />
            {unread > 0 && (
              <span className="nav-badge" aria-hidden="true">
                {unread > 99 ? "99+" : unread}
              </span>
            )}
          </button>
        </div>
        {!isDesktop && !detailOpen && group && group.views.length > 1 && (
          <SubNav group={group} view={view} onSelect={selectTab} />
        )}
      </header>

      <div className="app-content" key={selectedCard?.cardId ?? selectedSet ?? view}>
        {renderView()}
      </div>

      {welcomeOpen && view === "scan" && !selectedCard && !selectedSet && (
        <WelcomeOverlay
          onDismiss={() => {
            writeWelcomeSeen();
            setWelcomeOpen(false);
          }}
        />
      )}

      {watchSheet.open && (
        <WatchCardSheet
          cardId={watchSheet.cardId}
          variant={watchSheet.variant}
          onClose={closeWatchSheet}
          onCreated={() => {
            refreshUnread();
            toast("Watch created", "success");
          }}
        />
      )}

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onNavigate={(tab) => selectTab(tab)}
        onSelectCard={(cardId) => {
          openCard({ cardId });
          setPaletteOpen(false);
        }}
      />

      {isDesktop ? (
        <aside className="app-sidebar" aria-label="Primary">
          <p className="app-sidebar-title">Card Scan</p>
          {NAV_GROUPS.map((g) => (
            <div className="app-sidebar-group" key={g.id}>
              {g.views.length > 1 && <h2>{g.label}</h2>}
              {g.views.map((v) => (
                <button
                  key={v.view}
                  title={v.desc}
                  aria-current={!selectedCard && view === v.view ? "page" : undefined}
                  onClick={() => selectTab(v.view)}
                >
                  {v.label}
                </button>
              ))}
            </div>
          ))}
        </aside>
      ) : (
        <nav className="bottom-nav" aria-label="Primary">
          {NAV_GROUPS.map((g) => (
            <button
              key={g.id}
              aria-current={g === group ? "page" : undefined}
              onClick={() => selectTab(g.views[0].view)}
            >
              {GROUP_GLYPHS[g.id]}
              <span>{g.label}</span>
            </button>
          ))}
        </nav>
      )}
    </main>
  );
}

function SubNav({
  group,
  view,
  onSelect,
}: {
  group: NavGroup;
  view: TabView;
  onSelect: (tab: TabView) => void;
}) {
  // The row scrolls sideways on a phone, so bring the current screen into sight.
  const current = useCallback((el: HTMLButtonElement | null) => {
    el?.scrollIntoView?.({ block: "nearest", inline: "center" });
  }, []);
  return (
    <nav className="subnav" aria-label={group.label}>
      {group.views.map((v) => (
        <button
          key={v.view}
          ref={v.view === view ? current : undefined}
          title={v.desc}
          aria-current={v.view === view ? "page" : undefined}
          onClick={() => onSelect(v.view)}
        >
          {v.label}
        </button>
      ))}
    </nav>
  );
}

// The scan pane renders the existing CameraCapture → ScanResult flow exactly as
// App.tsx did, so no recognition behavior changes. The onboarding nudge is the
// Collectr-style "Watch this card" banner: after a successful scan resolving to a
// recognized card WITH a market price, surface a contextual prompt once per card
// (gated by a localStorage flag so it never nags). Tapping it opens WatchCardSheet
// preselected to that card. Non-blocking: a small banner, never a modal.
function ScanPane({
  scan,
  firstScanDone,
  onFirstScan,
  onViewCard,
  onWatchCard,
}: {
  scan: ScanFlow;
  firstScanDone: boolean;
  onFirstScan: () => void;
  onViewCard: (cardId: string) => void;
  onWatchCard: (card: { cardId: string; variant?: string }) => void;
}) {
  const {
    result,
    variant,
    scanId,
    busy,
    error,
    note,
    adjusting,
    lastImage,
    canAdjust,
    mode,
    onToggleMode,
    bulk,
  } = scan;

  // Onboarding nudge: only for a recognized card with a market price, and only
  // once per card. The flag is set when the banner is shown so a dismiss or a
  // tap both stop it reappearing — never nags. Suppressed in bulk mode.
  const card = result?.card ?? null;
  const hasMarketPrice = result?.price?.market != null;
  const nudgeKey = card ? `watch_nudge_${card.id}` : null;
  const [nudgeDismissed, setNudgeDismissed] = useState(false);
  const showNudge =
    mode === "single" &&
    !!card &&
    hasMarketPrice &&
    !!nudgeKey &&
    !localStorage.getItem(nudgeKey) &&
    !nudgeDismissed;

  function dismissNudge() {
    if (nudgeKey) localStorage.setItem(nudgeKey, "1");
    setNudgeDismissed(true);
  }

  return (
    <>
      <div className="segmented" role="group" aria-label="What to scan">
        <button aria-pressed={mode === "single"} onClick={() => onToggleMode("single")}>
          One card
        </button>
        <button aria-pressed={mode === "stack"} onClick={() => onToggleMode("stack")}>
          Stack
        </button>
        <button aria-pressed={mode === "bulk"} onClick={() => onToggleMode("bulk")}>
          Whole page
        </button>
      </div>

      {mode === "stack" ? (
        <StackPane stack={scan.stack} />
      ) : mode === "bulk" && bulk ? (
        <BulkPane bulk={bulk} />
      ) : (
        <>
          {!result && <CameraCapture onCapture={scan.onCapture} busy={busy} />}
          {!result && !!scan.addedCount && (
            <p className="muted small scan-tally" role="status">
              {scan.addedCount === 1 ? "1 card" : `${scan.addedCount} cards`} added so far.
            </p>
          )}
          {!result && !firstScanDone && (
            <p className="muted small scan-first-hint">
              Line the card up in the frame. You get its name and price, then choose whether to add it.
            </p>
          )}

          {error && <p className="error">{error}</p>}
          {note && <p className="note">{note}</p>}

          {result && adjusting && lastImage && (
            <CornerAdjust
              image={lastImage}
              onSubmit={scan.onCorners}
              onCancel={scan.onCancelAdjust}
            />
          )}

          {result && !adjusting && (
            <>
              <ScanResult
                result={result}
                variant={variant}
                scanId={scanId}
                onConfirm={async (p, q) => {
                  if ((await scan.onConfirm(p, q)) !== false) onFirstScan();
                }}
                onPick={async (c, p, q) => {
                  if ((await scan.onPick(c, p, q)) !== false) onFirstScan();
                }}
                onReject={scan.onReject}
                onRescan={scan.onRescan}
                onVariantChange={scan.onVariantChange}
                added={scan.added}
                onUndo={scan.onUndo}
                onPrinting={scan.onPrinting}
              />
              {card && (
                <button
                  className="link watch-scan-link"
                  onClick={() => onViewCard(card.id)}
                >
                  Open the full card page
                </button>
              )}
              {showNudge && card && (
                <div className="watch-nudge" role="status">
                  <p className="muted small">
                    Want an alert when {card.name} is back in stock or hits your price?
                  </p>
                  <button
                    className="link"
                    onClick={() => {
                      dismissNudge();
                      onWatchCard({ cardId: card.id, variant });
                    }}
                  >
                    Watch this card
                  </button>
                  <button className="link nudge-dismiss" onClick={dismissNudge} aria-label="Dismiss">
                    Not now
                  </button>
                </div>
              )}
              {canAdjust && (
                <button className="adjust-offer" onClick={scan.onAdjust} disabled={busy}>
                  Place corners myself
                </button>
              )}
            </>
          )}
        </>
      )}
    </>
  );
}

// The bulk review grid: one binder-page photo → N independent ScanResult cells.
// Each cell reuses ScanResult with its existing props; the per-index handlers
// (onConfirm/onPick/onReject/onRescan) are closures App wired in App.tsx. A
// per-cell variant selector lets the user override the variant before bulk-add;
// changing it re-renders that cell's ScanResult (and thus its PriceLine) with
// the new variant — a per-cell, user-initiated refetch, never a grid-render
// flood. Prices stay honest: a null price renders as "—" via formatMoney, never
// $0.00. The watch-nudge is suppressed in bulk (it is a single-card affordance).
function BulkPane({ bulk }: { bulk: BulkFlow }) {
  const {
    results,
    scanIds,
    variants,
    logStatus,
    busy,
    error,
    note,
    variantOptions,
    onCapture,
    onConfirm,
    onPick,
    onReject,
    onRescan,
    onVariantChange,
    onAddAll,
    onUndo,
    onPrinting,
    added = [],
    place,
    onPlaceChange,
    owned,
    onOwnedChange,
    cellNotes,
  } = bulk;
  const needsPlace = owned && place.trim() === "";

  const hasConfident = results.some((r, i) => r.status === "confident" && r.card && !added[i]);

  return (
    <>
      {results.length === 0 && <CameraCapture onCapture={onCapture} busy={busy} />}

      {error && <p className="error">{error}</p>}
      {note && <p className="note">{note}</p>}

      {results.length > 0 && (
        <>
          <div className="page-place">
            <div className="segmented" role="group" aria-label="Are these cards new?">
              <button aria-pressed={!owned} onClick={() => onOwnedChange(false)} disabled={busy}>
                New cards
              </button>
              <button aria-pressed={owned} onClick={() => onOwnedChange(true)} disabled={busy}>
                Already in my cards
              </button>
            </div>
            <label>
              <span>{owned ? "Where is this page?" : "Where is this page? (optional)"}</span>
              <input
                type="text"
                maxLength={PLACE_MAX}
                placeholder="Red binder, page 4"
                value={place}
                onChange={(e) => onPlaceChange(e.target.value)}
              />
            </label>
            <p className="muted small">
              {owned
                ? "Saves where each card is, so you can find it later. Nothing is added."
                : "Saved with every card you add from this page, so you can find it later."}
            </p>
          </div>
          <div className="bulk-grid">
            {results.map((r, i) => (
              <div className="bulk-cell" key={i}>
                <ScanResult
                  result={r}
                  variant={variants[i] ?? "normal"}
                  scanId={scanIds[i] ?? null}
                  onConfirm={(p, q) => onConfirm(i, p, q)}
                  onPick={(c, p, q) => onPick(i, c, p, q)}
                  onReject={() => onReject(i)}
                  added={added[i]}
                  onUndo={() => onUndo?.(i)}
                  onPrinting={(a) => onPrinting?.(i, a)}
                  owned={owned}
                />
                {cellNotes[i] && !added[i] && (
                  <p className="cell-note" role="status">
                    {cellNotes[i]}
                  </p>
                )}
                <label className="bulk-variant" hidden={!!added[i] || owned}>
                  <span>Printing</span>
                  <select
                    value={variants[i] ?? "normal"}
                    onChange={(e) => onVariantChange(i, e.target.value)}
                  >
                    {variantOptions.map((v) => (
                      <option key={v} value={v}>
                        {finishLabel(v)}
                      </option>
                    ))}
                  </select>
                </label>
                {logStatus[i] && (
                  <span className={`bulk-log-status ${logStatus[i]}`}>
                    {logStatus[i] === "saved" ? "Scan saved" : "Scan not saved"}
                  </span>
                )}
              </div>
            ))}
          </div>
          {hasConfident && (
            <button className="primary bulk-add-all" onClick={onAddAll} disabled={busy || needsPlace}>
              {owned
                ? busy
                  ? "Saving…"
                  : needsPlace
                    ? "Type where this page is first"
                    : "Save where these are"
                : busy
                  ? "Adding…"
                  : "Add all to my cards"}
            </button>
          )}
          <button className="rescan" onClick={() => onRescan(0)} disabled={busy}>
            Scan another page
          </button>
        </>
      )}
    </>
  );
}

// Glyphs are stroke-based so the active colour flows from currentColor.
function Glyph({ children }: { children: React.ReactNode }) {
  return (
    <svg
      className="nav-glyph"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}
function BellGlyph() {
  return (
    <Glyph>
      <path d="M6 9a6 6 0 1 1 12 0c0 5 2 6 2 6H4s2-1 2-6z" />
      <path d="M10 19a2 2 0 0 0 4 0" />
    </Glyph>
  );
}
function SearchGlyph() {
  return (
    <Glyph>
      <circle cx="11" cy="11" r="6" />
      <path d="M16 16l4 4" />
    </Glyph>
  );
}
const GROUP_GLYPHS: Record<NavGroup["id"], React.ReactNode> = {
  scan: (
    <Glyph>
      <path d="M4 8V5h3M17 5h3v3M20 16v3h-3M7 19H4v-3" />
      <rect x="8.5" y="7.5" width="7" height="9" rx="1" />
    </Glyph>
  ),
  // A nine-pocket binder page.
  cards: (
    <Glyph>
      <rect x="4" y="3" width="16" height="18" rx="2" />
      <path d="M9.3 3v18M14.7 3v18M4 9h16M4 15h16" />
    </Glyph>
  ),
  money: (
    <Glyph>
      <path d="M4 12.5V4h8.5l7.5 7.5-8.5 8.5L4 12.5z" />
      <circle cx="8.5" cy="8.5" r="1.3" />
    </Glyph>
  ),
  more: (
    <Glyph>
      <path d="M4 7h16M4 12h16M4 17h16" />
    </Glyph>
  ),
};
