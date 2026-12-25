import { useEffect, useRef, useState } from "react";

import {
  getSealedProductMarket,
  getSealedProducts,
  logSealedFromCatalog,
} from "../api/client";
import type {
  SealedPrintStatus,
  SealedProduct,
  SealedProductMarket,
  SealedProductType,
  SealedProductsResponse,
} from "../api/types";
import { features } from "../lib/features";
import { formatMoney, formatStaleness } from "../lib/format";
import { useToast } from "./Toast";

// Every sealed Pokemon product on TCGplayer with its price, updated once a day by the server
// (sealed/tcgcsv.py). A product with no sales shows an em dash, never $0, and a listing price is
// always labelled as one. `msrp` and `print_status` are only known for a few rows, so they show
// only when there is something to say.
//
// Each card opens a form to log a purchase, which "Sealed I bought" then values. With eBay
// connected (features.ebay) it also compares the store price with recent eBay sales.

const PAGE = 60;

const TYPE_OPTIONS: { value: "" | SealedProductType; label: string }[] = [
  { value: "", label: "All types" },
  { value: "booster_pack", label: "Booster packs" },
  { value: "booster_box", label: "Booster boxes" },
  { value: "etb", label: "Elite Trainer Boxes" },
  { value: "premium_bundle", label: "Bundles and premium" },
  { value: "collection_box", label: "Collections and boxes" },
  { value: "tin", label: "Tins" },
  { value: "blister", label: "Blisters" },
  { value: "deck", label: "Decks" },
  { value: "case", label: "Cases and displays" },
  { value: "other", label: "Other" },
];

const PRINT_LABEL: Record<SealedPrintStatus, string> = {
  in_print: "In print",
  out_of_print: "Out of print",
  unknown: "Print unknown",
};

const TYPE_LABEL: Record<SealedProductType, string> = {
  booster_pack: "Booster pack",
  booster_box: "Booster box",
  etb: "ETB",
  collection_box: "Collection",
  tin: "Tin",
  premium_bundle: "Bundle or premium",
  blister: "Blister",
  deck: "Deck",
  case: "Case or display",
  other: "Other",
};

function formatDay(day: string): string {
  return new Date(`${day.slice(0, 10)}T12:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export default function SealedCatalog() {
  const [query, setQuery] = useState("");
  const [productType, setProductType] = useState<"" | SealedProductType>("");
  const [data, setData] = useState<SealedProductsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // An answer to an older search must not land on top of a newer one.
  const search = useRef(0);

  useEffect(() => {
    const mine = ++search.current;
    setLoadingMore(false);
    const timer = setTimeout(() => {
      setLoading(true);
      setError(null);
      getSealedProducts(query.trim() || undefined, productType || undefined, undefined, PAGE)
        .then((res) => mine === search.current && setData(res))
        .catch((err) => {
          if (mine !== search.current) return;
          setData(null);
          setError(err instanceof Error ? err.message : "Couldn't load the list.");
        })
        .finally(() => mine === search.current && setLoading(false));
    }, 300);
    return () => clearTimeout(timer);
  }, [query, productType]);

  async function showMore() {
    if (!data) return;
    const mine = search.current;
    setLoadingMore(true);
    setError(null);
    try {
      const next = await getSealedProducts(
        query.trim() || undefined,
        productType || undefined,
        undefined,
        PAGE,
        data.products.length,
      );
      if (mine === search.current) {
        setData({ ...next, products: [...data.products, ...next.products] });
      }
    } catch (err) {
      if (mine === search.current) {
        setError(err instanceof Error ? err.message : "Couldn't load more.");
      }
    } finally {
      if (mine === search.current) setLoadingMore(false);
    }
  }

  const pricedOn = data?.products.find((p) => p.price_updated_at)?.price_updated_at;

  return (
    <section className="deals sealed-catalog">
      <p className="muted small">
        Every sealed Pokémon product on TCGplayer, in English, with what it sells for there.
        {pricedOn && ` Prices from ${formatDay(pricedOn)}.`}
      </p>

      <div className="sealed-catalog-toolbar">
        <input
          type="search"
          className="deals-search"
          placeholder="Try '151 ETB' or 'Charizard tin'"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Search sealed products"
          autoComplete="off"
        />
        <select
          className="sealed-catalog-select"
          value={productType}
          onChange={(e) => setProductType(e.target.value as "" | SealedProductType)}
          aria-label="Filter by product type"
        >
          {TYPE_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>

      {error && <p className="error">{error}</p>}

      {loading && !data && (
        <div className="skeleton skeleton-block" aria-label="Loading sealed products" />
      )}

      {data && <SealedCatalogBody data={data} />}

      {data && data.products.length < data.total && (
        <button type="button" className="link" onClick={showMore} disabled={loadingMore}>
          {loadingMore ? "Loading…" : "Show more"}
        </button>
      )}
    </section>
  );
}

function SealedCatalogBody({ data }: { data: SealedProductsResponse }) {
  if (data.products.length === 0) {
    return <p className="muted">Nothing matches. Try fewer words or all types.</p>;
  }
  return (
    <>
      <p className="muted small sealed-catalog-count" aria-live="polite">
        {data.total.toLocaleString("en-US")} product{data.total === 1 ? "" : "s"}
      </p>
      <ul className="deal-list sealed-catalog-list">
        {data.products.map((p) => (
          <SealedCatalogCard key={p.slug} product={p} />
        ))}
      </ul>
    </>
  );
}

function SealedCatalogCard({ product }: { product: SealedProduct }) {
  const [openMarket, setOpenMarket] = useState(false);
  const [openLog, setOpenLog] = useState(false);
  const released = product.released_at;
  const upcoming = released !== null && new Date(`${released}T00:00:00`) > new Date();
  const facts = [
    product.set_name ?? product.era,
    released && (upcoming ? `Comes out ${formatDay(released)}` : released.slice(0, 4)),
  ].filter(Boolean);

  return (
    <li className="deal-card sealed-catalog-card">
      <div className="sealed-catalog-main">
        {product.image_url && (
          <img
            className="sealed-catalog-image"
            src={product.image_url}
            alt=""
            loading="lazy"
            width={64}
            height={64}
          />
        )}
        <div className="sealed-catalog-facts">
          <strong className="deal-title">{product.name}</strong>
          <span className="muted small">{facts.join(", ")}</span>
          <div className="deal-chips sealed-catalog-chips">
            <span className={`deal-chip sealed-catalog-type type-${product.product_type}`}>
              {TYPE_LABEL[product.product_type]}
            </span>
            {product.print_status !== "unknown" && (
              <span className={`deal-chip sealed-catalog-print print-${product.print_status}`}>
                {PRINT_LABEL[product.print_status]}
              </span>
            )}
          </div>
        </div>
        <div className="sealed-catalog-price">
          <span className="deal-price">{formatMoney(product.market_price)}</span>
          {product.market_price === null && <span className="muted small">No recent price</span>}
          {product.low_price !== null && (
            <span className="muted small">Listed from {formatMoney(product.low_price)}</span>
          )}
          {product.msrp !== null && (
            <span className="muted small">Store price {formatMoney(product.msrp)}</span>
          )}
        </div>
      </div>

      <div className="sealed-catalog-actions">
        <button
          type="button"
          className="sealed-catalog-action"
          aria-expanded={openLog}
          aria-controls={`log-${product.slug}`}
          onClick={() => setOpenLog((v) => !v)}
        >
          {openLog ? "Close" : "I bought this"}
        </button>
        {features.ebay && (
          <button
            type="button"
            className="sealed-catalog-action"
            aria-expanded={openMarket}
            aria-controls={`market-${product.slug}`}
            onClick={() => setOpenMarket((v) => !v)}
          >
            {openMarket ? "Close" : "vs market"}
          </button>
        )}
        {product.source_url && (
          <a
            className="sealed-catalog-action sealed-catalog-source"
            href={product.source_url}
            target="_blank"
            rel="noopener noreferrer"
          >
            TCGplayer
          </a>
        )}
      </div>

      {openLog && <SealedCatalogLogForm product={product} />}
      {openMarket && <SealedCatalogMarketPanel product={product} />}
    </li>
  );
}

// Phase B — inline "log this buy to the ledger" form. The product's name +
// product_type are resolved server-side from the slug, so the form only collects
// the purchase facts: quantity (default 1), cost (required), optional source.
// On submit it POSTs /sealed/ledger/from-catalog and toasts the honest result:
// success carries the logged quantity + name; a 404/422 surfaces the backend's
// detail (the client throws with that message). The form never fabricates a
// cost — the input is required and the button is disabled until it's filled.
function SealedCatalogLogForm({ product }: { product: SealedProduct }) {
  const { toast } = useToast();
  const [quantity, setQuantity] = useState("1");
  const [cost, setCost] = useState("");
  const [source, setSource] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const costNum = parseFloat(cost);
  const qtyNum = parseInt(quantity, 10);
  const canSubmit =
    !submitting &&
    Number.isFinite(costNum) &&
    costNum >= 0 &&
    Number.isInteger(qtyNum) &&
    qtyNum >= 1;

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    setSubmitting(true);
    try {
      await logSealedFromCatalog({
        slug: product.slug,
        quantity: qtyNum,
        cost_per_unit: costNum,
        source: source.trim() || null,
      });
      toast(`Logged ${qtyNum} × ${product.name}. It is in Sealed I bought.`, "success");
      setCost("");
      setSource("");
      setQuantity("1");
    } catch (err) {
      toast(
        err instanceof Error ? err.message : "Couldn't log the purchase.",
        "warn",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form
      id={`log-${product.slug}`}
      className="sealed-catalog-log-form"
      onSubmit={onSubmit}
    >
      <label className="sealed-catalog-field">
        <span>Quantity</span>
        <input
          type="number"
          min={1}
          step={1}
          value={quantity}
          onChange={(e) => setQuantity(e.target.value)}
          aria-label={`Quantity of ${product.name}`}
        />
      </label>
      <label className="sealed-catalog-field">
        <span>Cost each</span>
        <input
          type="number"
          min={0}
          step="0.01"
          value={cost}
          onChange={(e) => setCost(e.target.value)}
          aria-label={`Cost per unit for ${product.name}`}
          placeholder="0.00"
          required
        />
      </label>
      <label className="sealed-catalog-field">
        <span>Bought from (optional)</span>
        <input
          type="text"
          value={source}
          onChange={(e) => setSource(e.target.value)}
          aria-label={`Source for ${product.name}`}
          placeholder="Pokémon Center, eBay, …"
        />
      </label>
      <button type="submit" className="sealed-catalog-submit" disabled={!canSubmit}>
        {submitting ? "Saving…" : "Save purchase"}
      </button>
    </form>
  );
}

// Phase C — inline "MSRP vs market" panel. Fetches the live sold-comps median
// for this product on expand and shows it against the curated MSRP. Honest
// states mirror the sold-comps tab exactly: `unavailable` (no listings key) →
// "set a listings key"; `empty` (key set, 0 comps) → "no recent sold comps";
// `market_median` null in both → no fabricated $0. `delta` is null unless BOTH
// msrp and market_median are real. The panel never raises out of a provider
// failure — the backend degrades to [] and `empty` is true.
function SealedCatalogMarketPanel({ product }: { product: SealedProduct }) {
  const [market, setMarket] = useState<SealedProductMarket | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    getSealedProductMarket(product.slug)
      .then((res) => {
        if (!cancelled) setMarket(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Couldn't load the market.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [product.slug]);

  if (loading) {
    return (
      <div
        id={`market-${product.slug}`}
        className="sealed-catalog-market"
        aria-label={`Loading market for ${product.name}`}
      >
        <div className="skeleton skeleton-block" />
      </div>
    );
  }

  if (error) {
    return (
      <div id={`market-${product.slug}`} className="sealed-catalog-market">
        <p className="error small">{error}</p>
      </div>
    );
  }

  if (!market) return null;

  return (
    <div id={`market-${product.slug}`} className="sealed-catalog-market">
      <div className="deal-row sealed-catalog-market-msrp">
        <span className="deal-row-label">MSRP</span>
        <span className="deal-row-value">
          {market.msrp === null ? (
            <span className="muted small">no MSRP</span>
          ) : (
            <>
              {formatMoney(market.msrp)}
              <span className="muted small"> {market.msrp_currency}</span>
            </>
          )}
        </span>
      </div>

      <div className="deal-row sealed-catalog-market-median">
        <span className="deal-row-label">Market median</span>
        <span className="deal-row-value">
          {market.unavailable ? (
            <span className="muted small">set a listings key to see this</span>
          ) : market.empty || market.market_median === null ? (
            <span className="muted small">no recent sold comps</span>
          ) : (
            formatMoney(market.market_median)
          )}
        </span>
      </div>

      <div className="deal-row sealed-catalog-market-delta">
        <span className="deal-row-label">MSRP − market</span>
        <span className="deal-row-value">
          {market.delta === null ? (
            <span className="muted small">—</span>
          ) : (
            <span className={market.delta >= 0 ? "deal-delta-over" : "deal-delta-under"}>
              {market.delta >= 0 ? "+" : ""}
              {formatMoney(market.delta)}
            </span>
          )}
        </span>
      </div>

      <div className="deal-row sealed-catalog-market-comps">
        <span className="deal-row-label">Sold comps</span>
        <span className="deal-row-value muted small">{market.sold_comps_count}</span>
      </div>

      {market.market_source && (
        <div className="deal-row sealed-catalog-market-source">
          <span className="deal-row-label">Source</span>
          <span className="deal-row-value muted small">
            {market.market_source}
            {market.market_source_updated_at
              ? ` · ${formatStaleness(market.market_source_updated_at)}`
              : ""}
          </span>
        </div>
      )}

      <p className="deal-caveat muted small">
        {market.unavailable
          ? "No listings API key configured — the market median needs eBay sold comps."
          : market.empty
            ? "A key is set but eBay returned 0 confirmed sales for this product."
            : "Median of recent eBay sold comps — actual transactions, not a listed estimate."}
      </p>
    </div>
  );
}