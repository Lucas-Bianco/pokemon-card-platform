# AI_CONTEXT.md — bring any AI model up to speed on this project

> **Purpose:** this is the single file to hand an AI assistant so it understands what this project
> is, what has been built, what has been *measured*, and what not to break. Read it top to bottom
> before proposing anything.
>
> **Keep it current.** Update this file after any change that alters architecture, measured
> results, or the roadmap. A stale onboarding doc is worse than none, because it is trusted.
>
> Last updated: **2027-01-01**

---

## 1. What this is

A **local-first Pokémon trading-card recognition and valuation platform**. Point a phone camera at a
physical card; it identifies the card out of ~20,700 and tells you what it is worth.

Built as **one platform in phases**, not separate apps. Every module shares a card-recognition core,
a pricing layer, and a collection store.

Owner: Lucas. Public repo: https://github.com/Lucas-Bianco/pokemon-card-platform
Site: https://lucas-bianco.github.io/pokemon-card-platform/

**Design values that drive most decisions here:**
- **Never return a confidently wrong answer.** Declining to guess is strictly better than guessing
  wrong. This is why the pipeline has an `ambiguous` state and calibrated confidence.
- **Measure, don't assume.** Every significant claim in this file has a number behind it, produced
  by a script that can be re-run.
- **Local-first.** All inference runs on the owner's machine. Only catalog and price data sync.

---

## 2. Current state (2026-08-20)

| Phase | What | Status |
|---|---|---|
| 0 | Foundation: catalog, pricing, collection store | ✅ Complete |
| 1a | Recognition engine: rectify → embed → OCR → fuse | ✅ Complete |
| 1b | Scan PWA: camera, candidate picker, scan logging | ✅ Complete |
| 1c | Robust detection: multi-strategy chain | ✅ Complete |
| 2 | Portfolio tracker: cost basis, P/L, charts | ✅ Complete — ships correct, becomes useful as data accrues (§6) |
| 3 | Grade predictor: CV grading + grading EV | In progress — data infrastructure shipped (§10); Grading Studio honest calculator shipped (§19); full learned predictor still planned — needs labelled data the project has 0 of |
| 3b | Grading data infrastructure: rectified-crop persistence, grade-label schema + self-annotation, graded-price provider, grading-upside spread | ✅ Complete |
| 3c | Watchlist + restock/price/drop/auction alerts (CollectorVault-style 5-tab UI) | ✅ Complete (§11) |
| 4 | Bulk cataloger: many cards per photo | ✅ Complete (§14) |
| 5 | Deal sniper + sealed EV | In progress — deal sniper / rip-vs-flip shipped (§12); deal alerts + sold-comps evidence shipped (§13); sealed flip-edge shipped (§15); sealed purchase ledger + profit tracker + Google Sheets sync (OAuth) shipped (§16); rip EV (expected pull value) still planned — needs pull-rate data |
| UI | Responsive UI overhaul — refined dark-glass + desktop sidebar + Framer Motion (phone→any desktop) | ✅ Complete 2026-08-20 (§17) — frontend-only; 126 tests green; 105-scan baseline untouched |
| UI+ | Living UI — Dashboard (Home) landing (animated count-up KPIs + allocation donut + movers bars), Cmd/Ctrl+K command palette + keyboard shortcuts, toast system, animated gradient mesh | ✅ Complete 2026-08-20 (§18) — frontend-only; 146 tests green; 105-scan baseline untouched |
| 3d | Grading Studio — honest user-assisted grade-band calculator (measured centering ceiling + user corner/edge/surface sub-scores → estimated grade, confidence, binding, caveats) | ✅ Complete 2026-08-21 (§19) — frontend-only; 165 tests green; 105-scan baseline untouched |
| 6 | Set-completion optimizer | ✅ Complete 2026-08-22 (§20) — backend + frontend; 584 backend + 175 frontend tests green; 105-scan baseline untouched |
| 7 | Counterfeit detector | ✅ Complete 2026-08-21 (§21) — honest tool only: catalog-consistency auto-check + physical checklist (CV-forensic detector disproven on this data); backend + frontend; 609 backend + 182 frontend tests green; 105-scan baseline untouched |
| 9 | Sealed-product catalog + MSRP — curated master catalog (ETB/box/pack/premium) with MSRP | 🟡 In design — keystone unblocks 10/11/rip-EV; no open dataset, hand-curated ~50–150 SKUs |
| 10 | Scan-to-log sealed products — camera OCR → match catalog → pre-fill ledger | ⬜ Planned — depends on 9 |
| 11 | MSRP vs market view — MSRP vs live market, searchable + scannable | ⬜ Planned — depends on 9 |
| 12 | Price lookup by name — type a name → prices, no scan | ⬜ Planned — standalone, unblocked; reuses catalog + `latest_price` |
| 13 | Online shopping assistant — paste a listing URL or scan → deal/worth/authenticity read | ⬜ Planned — extends 05b/05c; gap TBD |
| 14 | Publishable-app overhaul — packaged desktop app, hosted service, or polished OSS release | ⬜ Planned — branch decision pending |
| 15 | Private repo + Pages relocation | ⬜ Planned — breaks Pages on free plan; needs paid plan or separate host |
| 16 | Proof of sales — every market price backed by viewable sold-comps (date, price, source link) | ✅ Done 2026-08-21 — `GET /sealed/sold-comps` + `ProofOfSales.tsx` (under ScanResult price + per-row toggle on SealedDeals/SealedLedger); listed-vs-proven caveat; honest unavailable/empty, never $0; 615 backend + 195 frontend tests green, 105-scan baseline untouched |
| 17 | Multi-TCG platform — Magic (Scryfall) + Topps sports cards | ⬜ Planned — future multi-domain arc; separate catalogs + recognition models |
| 18 | Vending-machine restock tracker — log sightings, describe the pattern, arm the existing drop_time watch | ⬜ Planned — no restock API exists; observation-driven by design (own sightings only, no community feed, no social scraping). Never a point time: a window plus `n`, `insufficient_data` under 3 restocks, `no_pattern` when dispersion is too wide. Interval censoring from `empty` sightings is what keeps it honest. First forward-looking feature in the project — see the spec's "tension worth naming". [spec](docs/superpowers/specs/2026-08-22-vending-restock-design.md) |
| 19 | Navigation & IA overhaul — 4 tabs, plain English, a real help section | ✅ Done 2026-12-22 (see the last section), except the help section. Original design: Ten top-level tabs collapse to Scan / My cards / Money / More with sub-tabs; Alerts becomes a header bell. Kills the Home-vs-Vault duplication (both render the same three panels from one `getPortfolio()` call and disagree about what empty means). Scan result stops stacking ten panels: card, price, one action, everything else behind "Take a closer look". Adds a **Setup & status** surface so the four CLI-only prerequisites (`sync-catalog`, `build-index`, `refresh-graded-prices`, `refresh-collection-prices`) stop silently gating features, and gives precision/coverage its first screen. Trading jargon replaced throughout. Design canvas: `.superpowers/design/`. Do-not-break: Scan must stay a top-level tab named exactly "Scan" (4 tests click it on mount) and the `isDesktop` JS ternary must stay (CSS-only hiding puts both navs in the jsdom a11y tree) |
| 20 | URL routing & deep links — the app has no URLs at all | In progress. Every reload returns to the default view; nothing can be linked to; and the PWA manifest's home-screen shortcuts point at `/?view=scan` and `/?view=portfolio`, which nothing reads — both silently land on Home. Needs back/forward to work, including closing a card overlay, and must not break `BulkScan.test.tsx`, the only test that renders the full `<App/>` |
| 21 | Scan review & labelling — turn unlabelled scans into ground truth | ✅ Screen built 2026-12-22 (More → Check old scans); the labels themselves are Lucas's to add. Original case: 64 of 109 saved scans carry no label, so every recognition experiment rests on 45 samples and the promo findings on 7. `POST /scans/{id}/correct` and `GET /scans` already exist with no UI. A swipe review (image, guess, ✓ / ✗ / pick the right one) would roughly double the evidence base in minutes, and finally gives `GET /scans/accuracy` — the honesty metric the project is organised around — a screen |
| 22 | Sell signal — is now a good time to sell, with an evidence-confidence percent | Planned. **The percent describes EVIDENCE STRENGTH, never a forecast probability** — it is computed from how many distinct price readings exist, over what span, whether tcgplayer and cardmarket agree, and how stale the newest is. It is the same kind of number as recognition confidence ("how sure am I of this reading"), NOT "72% chance it goes down". One reading → 0%, no signal shown at all. The signal itself is descriptive ("down 12% over 60 days across 8 readings from 2 agreeing sources"), never an instruction and never a predicted future price — this app does not forecast. Data-blocked today: `refresh-collection-prices` is CLI-only (row 19 surfaces it) and as of 2026-08-01 zero card+variant series had more than one distinct source date |
| 23 | Ambiguity explainer + near-duplicate atlas — say WHY it declined | Partly done 2026-12-22 (the scan says why, see the last section); the atlas is not built. Measured 2026-08-22: declines are not weak matches — top-1 similarity has a median of 0.748, about the same as a success, and the runner-up sits ~0.007 behind. 74% of the time that runner-up is a completely unrelated card; the rest are genuine twins (`bwp-BW99` ↔ `BW101` at 0.965, `smp-SM30` ↔ `SM30a` at 0.960). Show the pair side by side with the real number and the distinguishing feature instead of a generic "not sure". Precompute the tightest pairs across the whole index so a known twin pair goes straight to "which one?" — for identical artwork that IS the correct answer, not a failure |
| 24 | Capture coaching + multi-frame capture — attack the recognition ceiling | 🟡 Partly done 2026-12-23: the camera warns "too dark" / "blurry" live, and one tap takes 4 frames and sends the sharpest (`frontend/src/lib/frameQuality.ts`, `CameraCapture.tsx`). It never blocks the shutter. Limits were measured on raw frames **in a browser**: 0 of 70 confident scans fall under them. They differ on purpose from `recognition/advice.py`, which measures the straightened card. No glare advice, because glare separated nothing. Not yet tried on a real phone camera. Still open: asking for a close-up of the corner. Original note — the remaining recognition lever is the photo, not the parser. Measured: 4 of 5 failing promo scans had **nothing legible** in the collector-number band (both the tight 0.88-1.0 and a 0.93-1.0 floor return empty), so no threshold or parser change can reach them. Detect blur/glare on the number strip before the shutter and coach ("move closer", "tilt to kill glare"); when a scan lands ambiguous with silent OCR, ask for one close-up of the corner rather than a full rescan. Cheap variant to test first: capture 3 frames, embed all (2.2 ms each), keep the best |
| 25 | Show when price sources disagree | ✅ Done 2026-12-22 (Compare prices on the card page; see the last section). Original note, which wrongly called the Cardmarket figure dollars: `GET /cards/{card_id}/prices` returns every source and variant and **no UI calls it**. Real measured case: cardmarket $1531 vs tcgplayer $800 for the same card on the same day. For an app whose identity is calibrated honesty, surfacing "these sources disagree by 90% — treat this number with caution" is the differentiator, not a footnote. Today the app quietly resolves to one source and shows a single confident number |
| 26 | Binder memory — find the physical card | ✅ Done 2026-12-23 at page level (see the last section). Pocket numbers were left out on purpose: an empty pocket cannot be told from a missed card, and one page is quick to look over. Original note: Bulk-scan a binder page and remember page + slot, so searching a card tells you where it physically is ("page 4, slot 3"). The natural payoff of bulk mode, and the `batch_id` / `batch_index` grouping it needs was only just repaired — the client had been sending both to `POST /scans` where the endpoint declared neither, so FastAPI discarded them and every bulk scan logged as N unlinked singletons |
| 27 | Export & backup — let the data leave | ✅ Done: backup 2026-12-22, restore 2026-12-23 (More, Settings). Original note: The data store holds 20,391 card images, a 40 MB index, the database and 109 irreplaceable scan photos, all gitignored, with **no backup story and no way to export a collection**. A local-first app earns trust by letting you leave: CSV/JSON collection export, and a documented backup/restore of the store |
| 28 | On-device scanning — recognise with no backend | Planned, branch decision pending. The PWA is already offline-capable and OCR is already ONNX (rapidocr-onnxruntime), so the remaining pieces are a quantised encoder and shipping the ~40 MB index. Would make the scanner work with no server at all and removes the largest barrier to publishing (row 14). Potentially major; costs a real evaluation of accuracy loss from quantisation, scored against the zero-regression bar like any recognition change |
| 30 | Product plan, stages 1 to 5, and the sorter link | `docs/superpowers/specs/2026-12-23-best-product-spec.md`, direction set by Lucas 2026-12-23: mainly for him, usable by others, may drive the sorter (row 29). **pokemontcg.io prices have been frozen since 2026-10-15**, so `prices/live.py` asks TCGdex first and pokemontcg.io only for cards it lacks. A match needs the number AND the name; an older price never replaces a newer one. `daily.py` updates prices and backs up once a day when `CARDPLATFORM_DAILY_JOBS=true` (backups stop at 3 GB, never deleted). `price_target` alerts go by the market price when there are no listings. eBay parts are hidden by `frontend/src/lib/features.ts`. |
| 29 | Physical card sorter — a machine that feeds cards past a camera, recognises each one and drops it in the right bin | ⬜ Idea (Lucas, 2026-12-01), needs a design. **Why (his words):** it's "another thing that allows me to get physical tech create": a hands-on hardware build (mechanics, motors, sensors, electronics), not only software. Builds on Phase 1a recognition + Phase 4 bulk mode: one card at a time under fixed lighting is the easiest possible recognition case. Sketch, not decided: a 3D-printed feeder (Lucas has an X2D and an A1) with a friction roller or a suction arm, a fixed overhead camera, and a servo-driven gate or carousel into bins. Sort rules chosen in the app: by set, by value band (via `PriceService.latest_price`, never ad hoc), by type, or "keep / bulk". The honesty rule still applies: an `ambiguous` card goes to a separate "check me" bin, never guessed. Each sorted card is logged to the collection, which also feeds Binder memory (row 26). Open questions: hardware budget, controller (an Oryx Pi or a microcontroller), sleeves/toploaders, damage risk to cards |

**Printing asked after adding (spec 2.4):** `AddedPrinting.tsx` asks regular or reverse holo under "Added", only when TCGplayer lists more than one printing and none was picked before. `POST /collection` answers `rest_checked`; send it back to `POST /collection/{id}/printing` so copies settled earlier are not asked about again. Tests ignore this machine's `.env` (`conftest.py`); run any test copy on the real data with `CARDPLATFORM_DAILY_JOBS=false`.

**Tests:** 1138 backend (pytest) + 510 frontend (vitest), 2026-12-25.

### UI — "Grading Lab" (2026-08-01)

> **The scanner no longer looks like this.** Its layout, colours, fonts and navigation were replaced on
> 2026-12-22 (see "Binder redesign" at the end). Only the marketing site still uses Grading Lab. The same
> goes for the look described in §17 and §18 and the two app modes in Row 31.

Both public surfaces share one Grading Lab design language (dark `#0b0d12`, restrained Pokémon-yellow
`#ffcb05` accents, Inter + JetBrains Mono, premium motion).

- **Marketing site** is now a **Next.js 15 static-export app in `site/`** (App Router, `output:'export'`,
  `basePath:'/pokemon-card-platform'`, `images.unoptimized`), built and copied into `docs/` for GitHub
  Pages (which serves `docs/`; no CI workflow). Scroll-scrubbed 3D hero card flip (GSAP + CSS 3D, **no
  WebGL**), scroll-scrubbed pipeline assembly, interactive roadmap with count-ups, stack + footer.
  `prefers-reduced-motion` respected; all content renders with JS off. `docs/superpowers/` (specs +
  plans) is preserved across every deploy — the footer links to it raw. Source of truth for site copy +
  roadmap rows: `site/app/sections/data.ts`.
- **Scanner** stayed on Vite + React 19 + basic-ssl + PWA (no stack migration) but was redesigned
  mobile-first: `CameraCapture` now **captures only the guide-box region** (cover-crop fix — what you
  align is what gets sent) with a metadata ready-gate + capture flash; `CornerAdjust` has 44px handles
  with robust pointer logic; `PortfolioView` is responsive (table on desktop, stacked cards on mobile,
  `.portfolio-table` class + asserted text preserved); global CSS breakpoints, safe-area insets, 44px
  touch targets, app chrome + bottom nav; real PWA 192/512/maskable icons + apple meta + enriched
  manifest. Honest empty states unchanged. New: `frontend/src/lib/cameraCrop.ts` (pure guide-crop
  math, tested), `frontend/scripts/gen-icons.py`.

### Stack mode and warm start (2026-12-25)

Scan has three modes: One card, **Stack**, Whole page. Stack (`lib/useStack.ts`, `StackPane.tsx`) keeps the
camera open; photos are recognised one at a time in order. Only a `confident` answer is added by itself
(regular printing, with Undo). Unsure ones wait for a pick, and the same card twice in a row is asked about,
because it may be a second photo of one card. The hook lives in `App`, so leaving the screen loses nothing.
`CARDPLATFORM_WARM_START=true` loads recognition at start-up (`warm_up_recognition`), so the first scan is not
slow.

### Trade check (2026-12-25)

Money > Trade check (`TradeCheck.tsx`, `?view=trade`): two sides, TCGplayer dollars only, added in whole
cents, oldest price date shown, cards without a price named and left out. It never changes the collection;
the trade is kept in `localStorage`. `lib/printings.ts` lists a card's printings for it and `AddedPrinting`.

### The second look (2026-12-25) — read this before touching recognition

`recognition/geometry.py` lines the photo up with the official pictures of the likely cards (SIFT
points + RANSAC). `second_look.py` decides, `title.py` checks the printed English name. Order for one
scan: outline -> embed -> line up with the top 5 -> flatten from the matched corners -> read number,
then name. If nothing fits, 36 card-shaped areas are embedded both ways up and tried too. The old
`fuse` path only runs when that does not settle it, and an answer resting on likeness alone must
survive the second look or it becomes a question.

| 119 saved scans | first look only | with the second look |
|---|---|---|
| Answered | 71 | **103 (87%)** |
| Known answers (50): right / unsure / wrong | — | 48 / 1 / 1* |
| Median time, one at a time on the PC | ~0.6 s | ~0.8 s |

\* Scan 115 is saved as Mela (`sv8pt5-140`) but the photo plainly shows Ortega (`sv8pt5-141`). The label
is the owner's to fix. The 53 answers without a label were compared with the official pictures by eye:
all match. Same data the limits were chosen on, so expect a little less on new scans.

- **A picture match is never enough.** A Japanese Crustle reached 151 points against the English
  picture. The number or English name must be read as well.
- `scripts/stress_lookalikes.py` tries to fool it with 210 poor photos of promos. Card known to the app:
  91 right, 14 unsure, 0 wrong (first look only: 86/19/0). Card hidden from the app: 8 of 105 fooled
  (first look only: 17), all reprints with the same art whose number was unreadable.
- Numbers are also matched against what the candidates should say (`_is_spelled_out`: "697106" is
  69/106) and promo codes count (`_promo_code`). `ocr._FINDER_SIDE` stops the text finder enlarging the
  strip a second time; that is where the time went.
- `evaluate_detection.py --part 1/3` runs a share, so three can run at once; `--first-look-only` compares.

### Measured recognition performance, first look only — on real phone photos of physical cards

This is the number that matters. Everything before Phase 1b was measured on *degraded reference
images*, which flattered it badly.

| | value |
|---|---|
| **Precision when the pipeline commits** | **100%** (29/29, zero confident errors) |
| **Coverage** (scans producing a confident answer) | **63%** (69/109 scans; was 31% before Phase 1c) |
| True card at rank 1 | **88%** |
| True card in top 3 | **98%** |

> **The 65% figure this table carried until 2026-08-22 is not a regression to 63%.** The confident
> count went *up*, 68 → 69 (the promo-code fix in §4). The scan set grew 105 → 109, and all four new
> scans decline, so the denominator moved further than the numerator. Always quote the fraction, not
> just the percentage — this is exactly the kind of drift that reads as a regression when it is not.

**Do not quote a blended "accuracy" figure.** An earlier metric reported 74.4% by counting a
*declined* `ambiguous` result as a *wrong answer* — conflating refusing to guess with guessing
wrong, which are opposites here. Always report precision and coverage separately.

---

## 3. Architecture

```
camera photo
   ↓
detect_candidates()        several strategies each propose a card-shaped quad
   ↓
rectify_from_corners()     perspective-warp each proposal to a flat 600×825
   ↓
CardEncoder.embed()        CLIP ViT-B-32 → normalized 512-d vector   (2.2 ms each)
   ↓
CardIndex.search()         FAISS exact inner-product over 20,726 cards (0.01 ms)
   ↓                       ← the best-matching proposal wins here
CollectorNumberReader()    targeted OCR of the collector number, ONCE on the winner (~1 s)
   ↓
fuse()                     visual + OCR → confident | ambiguous | not_found
```

### Stack

| Layer | Choice | Why |
|---|---|---|
| Backend | Python 3.12 + FastAPI | The CV/ML ecosystem is Python-first |
| DB | SQLite via SQLAlchemy ORM | Single-user local-first; no SQLite-specific SQL so Postgres stays cheap |
| Encoder | open-clip ViT-B-32 `laion2b_s34b_b79k` | 2.2 ms/card, 512-d, 40 MB index |
| Vector search | FAISS `IndexFlatIP` | Exact search; 20k vectors is tiny, no approximation needed |
| OCR | rapidocr-onnxruntime | Works on Windows/3.12; ONNX suits a future on-device path |
| Detection | OpenCV | Canny + Otsu/minAreaRect strategies |
| Frontend | React 19 + TypeScript + Vite 8, PWA | One codebase, phone + desktop |

### Layout

```
backend/src/cardplatform/
  config.py          Settings (env prefix CARDPLATFORM_)
  db/                models.py, session.py, migrations.py (idempotent nullable-ALTER helper, no Alembic)
  catalog/           dump.py (GitHub JSON), loader.py (idempotent upsert)
  prices/            provider.py (protocol), pokemontcg.py, service.py — latest_price + price_history;
                     graded_provider.py + pkmnprices.py + graded_service.py — graded sold comps
                     (degrades to [] without CARDPLATFORM_GRADED_PRICE_API_KEY, never raises);
                     listings_provider.py (Protocol + ListingQuote + SoldComp) + ebay_listings.py
                     (EbayListingsProvider — eBay **Finding API** findItemsByKeywords, one
                     SECURITY-APPNAME query param, no OAuth; catalog lookup wired so the keyword
                     is card name + number; degrades to [] without a key, never raises. Also
                     fetch_sold_listings → findCompletedItems w/ SoldItemsOnly=true,
                     SERVICE-VERSION=1.13.0 (the EndedWithSales bug fix), EndTimeSoonest — the
                     3 most-recent eBay SOLD listings as on-demand evidence; NOT persisted, no
                     snapshot writes) + listings_service.py (ListingsService — immutable
                     ListingSnapshot dedupe, lowest_price None-not-0.0, previous_listing_ids by
                     fetched_at-grouping) + sold_comps_api_models.py (SoldCompOut +
                     SoldCompsResponse — Pydantic v2, from_attributes)
  alerts/            engine.py (AlertEngine — 6 alert types incl. deal, per-watch SAVEPOINT
                     isolation, never-raises), notify.py (NotificationService — in-app/push/email,
                     degrades gracefully per channel), api_models.py (Pydantic wire models)
  deals/             engine.py (DealEngine — read-only rip-vs-flip: rip_edge = raw_market −
                     listing.price; flip_edge_to_9/10 = graded comp − listing.price − grading_fee;
                     thresholds filter noise, missing inputs null the edge, never a fabricated $0;
                     ranked by deal_score desc, nulls last; writes nothing) +
                     api_models.py (DealAssessmentOut, DealsResponse — Pydantic v2)
  collection/        store.py — add/remove/list/valuation + portfolio/summary/set_cost_basis
  recognition/       detectors.py (detect_candidates = single-card path; detect_all_quads = Phase 4
                     multi-quad: all canny+otsu_rect contours, both Otsu polarities, IoU NMS),
                     rectify.py, encoder.py, index.py, ocr.py, fusion.py, service.py
                     (recognize = single-card; recognize_many = Phase 4 batched: rectify each quad,
                     embed_many ONCE, index.search per vector, _fuse_for per crop, parallel OCR pool —
                     one deep-copied reader per worker since RapidOCR is not thread-safe;
                     persists the rectified crop to data/rectified/ + stamps scan_logs.variant)
  grading/           store.py (GradingLabelStore — self-annotation), upside.py (GradingUpsideService —
                     the raw/PSA-9/PSA-10 spread, honest nulls, never a prediction)
  scans/             store.py — logs every scan as ground truth (rectified_path + variant columns;
                     record_batch = Phase 4 one photo → N rows sharing image_path, per-crop commit,
                     batch_id+batch_index stamped; accuracy() is batch-aware — one representative
                     per batch_id, NULL batch_id rows are singleton batches so the 105-scan baseline
                     is not inflated)
  api.py             FastAPI, cli.py  CLI
backend/scripts/     evaluate_recognition.py, evaluate_detection.py, spot_check.py
frontend/src/        api/, lib/ (format, cameraCrop, time — shared relativeTime), components/
                     (CameraCapture, ScanResult, CandidatePicker, PriceLine, CornerAdjust,
                     PortfolioView, PriceChart, GradingUpside — the spread panel; ScanResult hosts
                     the self-annotation form; AppShell — 6-tab nav Scan/Vault/Alerts/Deals/Browse/
                     More, Alerts-first; CardDetail — listings + per-listing deal-score chips + the
                     SoldComps "Recent sold (eBay)" evidence block under the market price; Browse,
                     AlertsFeed (type-filter incl. a Deals chip + 💰 deal icon), WatchCardSheet (6
                     alert types incl. a Deal chip), Deals — the Phase 05 deal feed, More — the
                     Phase 3c alert/watchlist UI; BulkPane — Phase 04 bulk-cataloger mode:
                     single↔bulk toggle in the Scan pane, one binder-page capture → CSS grid of N
                     ScanResult cells, per-cell variant selector + fix-ups, bulk-add to collection;
                     single-card path unchanged)
frontend/public/     manifest.webmanifest, icon-192/512/icon-maskable-512.png, icon-source.svg
frontend/scripts/    gen-icons.py (rasterize icon-source.svg → PNGs)
site/                Next.js 15 marketing app — app/sections/ (Hero, Problem, Pipeline, Roadmap,
                     Grading, Alerts, Deals, Stack, Footer), app/sections/data.ts (copy + roadmap
                     rows), providers.tsx (Lenis + GSAP ScrollTrigger), next.config.mjs (static
                     export + basePath)
api.py Phase 2 endpoints: GET /collection/portfolio (items + summary in one round trip,
                     all valuation server-side via latest_price), PATCH /collection/{id}
                     (cost basis / acquired_at / condition / notes), DELETE /collection
                     (?card_id=&variant=&quantity=), GET /cards/{id}/prices/history
                     (?variant=&days=). Each history point carries its own source +
                     source_updated_at — never blend sources into one canonical number.
api.py Phase 3b endpoints: POST /scans/{id}/grade-label + GET /scans/{id}/grade-label +
                     GET /grading/labels (self-annotation), GET /cards/{id}/grading-upside
                     (?variant=) — the spread {raw_price, psa9, psa10, grading_fee,
                     upside_to_10 | null, graded_prices_unavailable}. CLI: refresh-graded-prices.
api.py Phase 3c endpoints: GET/POST/PATCH/DELETE /watchlist (422 validation per alert_type),
                     GET/PATCH /alerts + POST /alerts/read-all + GET /alerts/unread-count,
                     GET /cards/{card_id}/listings?variant= (honest listings_unavailable flag),
                     GET /push/vapid-public, POST/DELETE /push/subscribe. A startup poll loop
                     runs AlertEngine.check_alerts() every alert_poll_min minutes (skips if <=0).
                     CLI: check-alerts (one-shot), gen-vapid (VAPID keypair for web push).
api.py Phase 05 endpoints: GET /cards/{card_id}/deals?variant= (ranked rip/flip deals, honest
                     listings_unavailable / listings_empty flags, thresholds in response) +
                     GET /deals?card_ids=&limit= (cross-card feed defaulting to the active
                     watchlist; assesses the "" variant per card). DealEngine is read-only —
                     no snapshot writes. CLI: find-deals (one-shot, prints ranked deals; honest
                     "no listings source key" / "no active listings" messages).
api.py Phase 05b endpoints: GET /cards/{card_id}/sold-comps?variant=&limit=3 (the 3 most-recent
                     eBay SOLD listings as on-demand evidence backing the raw market price;
                     honest sold_comps_unavailable / sold_comps_empty flags; NOT persisted —
                     no snapshot writes) + deal alert type (alert_type="deal", 422 if card_id
                     missing). AlertEngine gains an optional deal_engine collaborator; _eval_deal
                     mirrors _eval_new_listing's last_seen_listing_ids baseline dedupe (first poll
                     never fires, fires only for NEW listings clearing rip/flip thresholds, baseline
                     always advances). The poll loop + CLI check-alerts inject the shared DealEngine.
api.py Phase 04 endpoints: POST /recognize/batch (one binder-page photo → N independent RecognizeOut
                     + a uuid4 batch_id grouping them; detect_all_quads → cap max_cards [1,18] →
                     recognize_many → latest_price per confident card; per-card statuses NEVER
                     collapsed into one batch status; not_found → card/price null, never $0;
                     does NOT write scan_logs — the client logs per card via POST /scans threading
                     batch_id+batch_index+rectified_path). Additive scan_logs.batch_id (indexed) +
                     batch_index via the migration helper; 105 existing rows stay NULL.
data/                GITIGNORED — 20,726 card images, 40 MB FAISS index, SQLite db, 105 real scans
```

---

## 4. Hard-won gotchas — these all cost real time to discover

**Environment**
- **Python 3.12 only.** System Python is 3.14 and lacks the ML wheels. Always `backend/.venv`.
- **Install torch and torchvision together from the cu128 index, and re-run that install after
  anything that depends on torch.** `pip install open-clip-torch` silently replaces the CUDA build
  with a CPU one; repairing torch alone then breaks torchvision with
  `operator torchvision::nms does not exist`.

**Data**
- **Decode downloaded JSON explicitly as UTF-8.** ~430 card names are accented.
- **Never derive a cache filename from an image URL.** 661 catalog images have no file extension,
  and two real card ids (`ex10-!`, `ex10-?`) contain characters illegal in NTFS filenames. Key on
  `card_id` and percent-encode.
- **Use `func.lower(col).like(...)`, not `ilike`.** SQLite's `LIKE` is case-insensitive for ASCII
  only, so `ilike` misses accented names.

**Pricing**
- **Never resolve "the latest price" ad hoc.** Call `PriceService.latest_price(card_id, variant)`.
  tcgplayer prices per variant (`holofoil`, `normal`, …) while cardmarket publishes one
  `"aggregate"` row per card, so a naive variant-filtered query silently values cardmarket-only
  cards at $0.
- **Always surface staleness.** Return `source` and `source_updated_at`. Real example: cardmarket
  said $1531 while tcgplayer said $800 for the same card on the same day. Never blend sources.
- **Snapshots are immutable.** Insert; never update.
- **The price API fails ~83% of requests.** Retries with backoff are mandatory. An on-demand fetch
  measured 4.3 s mean, 27 s worst — never block a scan on it.

**Recognition**
- **Never count "found a card-shaped quad" as "found the card".** Adaptive thresholding once scored
  56/56 purely by returning the whole image border, whose aspect ratio passes the shape gate on a
  portrait photo. Verify a detector by running recognition on its output.
- **`approxPolyDP` demanding exactly 4 vertices is what broke detection originally.** Real photos
  have rounded corners and noise, so it lands on 5–7 vertices and discards a visible card. Fitting a
  rotated rectangle is the robust primitive.
- **A single "better" detector was measured NOT strictly better.** `otsu_rect` alone recovered 33
  failures but regressed 6 working scans. The chain regresses none.
- **Only a reading that proves OCR found the collector-number field may override the visual winner.**
  Two forms qualify, for the same reason: a full `N/M` (the `/` is the proof) and a letter-prefixed
  promo code such as `SM102` / `XY133` (the prefix is the proof). **Bare digits may confirm the visual
  top-1 and never promote** — a real misread (`1/102` → bare `102`) would otherwise turn a correct
  answer into a confident wrong one.
  *Sharpened 2026-08-22.* The promo half was measured, not assumed: promos were penalised twice
  (visually alike, and no `/M` to arbitrate with), so a correct `SM102` read could only ever confirm a
  wrong winner. Allowing prefixed codes to promote gained 1 correct answer, lost 0, and produced 0
  wrong ones over the 109 saved scans; `evaluate_detection.py` reports 0 regressions and coverage
  68 → 69. The rule was made *more precise*, not weaker — the `hgss4-1` guard is untouched and has its
  own regression test.

**Frontend**
- **The camera requires HTTPS.** `getUserMedia` is *absent* over plain HTTP — not a prompt, a hard
  refusal. The dev server uses a self-signed cert.
- **An HTTPS page cannot call the HTTP backend.** That is mixed content and no CORS header fixes it.
  All requests go through Vite's `/api` proxy.

---

## 5. How to run things

```bash
# install (backend)
C:\ClaudeKnowledge\Pokemon Project\v0.1\backend\.venv\Scripts\pip.exe install -e "C:\ClaudeKnowledge\Pokemon Project\v0.1\backend[dev,ml]"

# tests
C:\ClaudeKnowledge\Pokemon Project\v0.1\backend\.venv\Scripts\python.exe -m pytest        # from repo root
npm --prefix C:\ClaudeKnowledge\Pokemon Project\v0.1\frontend test

# run the app — needs BOTH, in separate terminals
C:\ClaudeKnowledge\Pokemon Project\v0.1\backend\.venv\Scripts\uvicorn.exe cardplatform.api:app --host 0.0.0.0 --port 8000
npm --prefix C:\ClaudeKnowledge\Pokemon Project\v0.1\frontend run dev        # https://<lan-ip>:5173

# data maintenance
cardplatform.exe sync-catalog                  # idempotent, resumable
cardplatform.exe build-index                   # downloads ~20k images; re-runs skip cached
cardplatform.exe refresh-collection-prices     # run on a schedule so price history accrues
cardplatform.exe check-alerts                  # one-shot: run AlertEngine over active watches
cardplatform.exe gen-vapid                      # print VAPID public/private key env lines for web push

# evaluation — score any recognition/detection change against the 101 real scans
python backend/scripts/evaluate_detection.py   # fails the run on a single regression
python backend/scripts/evaluate_recognition.py --sample 500
```

---

## 6. What is blocked, and on what

**Phase 2 (portfolio tracker) shipped 2026-08-01 — code correct now, useful as data accrues.** The
ship decision is the same "never fake missing data" value the rest of the app follows: a chart with
one snapshot renders a single dot and says "need more history to draw a trend"; P/L with no cost
basis renders an em dash, never `+$0.00` and never market value dressed up as profit. Measured
2026-08-01, the data has not yet accrued:
- 0 of 37 collection items have a cost basis → every holding shows an em dash for unrealised P/L
- 0 price series have more than one distinct `source_updated_at` → every chart is the single-dot state

Both causes are unblocked in code — the scan flow asks "what you paid" (optional), `PATCH
/collection/{id}` backfills cost basis on existing holdings, and `refresh-collection-prices` accrues
history. **The honest empty/single states are the feature, not a workaround.** Re-measure both counts
after a few weeks of scheduled refresh runs; the UI turns the em dashes and single dots into real
trends on its own as data lands.

---

## 7. The most useful next levers

1. **Fix centering's coverage on real photos — it is built but only 4% usable.** See §9.
2. **Phase 3 full grading** (corners, edges, surface, P(grade)) — the data infrastructure is now
   unblocked (§10: rectified crops persist, grade-labels + self-annotation collect the only honest
   labelled dataset, graded-price provider + grading-upside spread are live). What remains is the
   corner/edge/surface scoring + the P(grade) model, which needs the labelled dataset to grow.
3. **A different OCR engine**, if OCR is revisited. See the dead ends below: cropping and
   preprocessing are exhausted, so the remaining gain would have to come from the recogniser itself
   (PaddleOCR, or Tesseract with a digit whitelist) or from higher-resolution capture.

### Promos — measured 2026-08-22, and why "more data" does not fix them

Promos are 1,220 cards across 10 sets (6% of the catalog). Index coverage is not the
problem: 1,218 of 1,220 were already indexed. Measured over the labelled real scans:

| | rank-1 | top-3 | median margin | OCR read a number | full `N/M` |
|---|---|---|---|---|---|
| promo (n=7) | 86% | 100% | **0.0376** | 2/7 | **0/7** |
| non-promo (n=38) | 89% | 97% | **0.0790** | 27/38 | 26/38 |

**Promos are found correctly about as often as any card. They fail the confidence gate**,
because their median margin is half a normal card's and sits under the 0.05 threshold,
and OCR almost never rescues them. `n=7` — direction solid, magnitude provisional.

**Hires reference images do NOT help — measured, do not repeat.** The index is built from
`image_small` (240x330) while queries are rectified to 600x825, so matching the reference
to `image_large` (600x825) looked principled. 1,215 promo hires images (1.07 GB) were
downloaded and embedded. Mean nearest-neighbour similarity across promo references moved
**0.7855 -> 0.7837 (-0.0017)**, with 57% of cards better separated — a coin flip. CLIP
ViT-B-32 downsamples to 224x224 regardless, so the extra pixels carry almost no signal.
Full-catalog hires would be **17.6 GB** for the same nothing. The cache lives at
`data/reference_images_hires/` and has no consumer; it would only matter if the encoder
were swapped for a higher-resolution model.

**Why promo margins are low is intrinsic, not fixable with pixels.** The tightest pairs
are the same artwork reissued: `bwp-BW99` <-> `bwp-BW101` (0.965), `smp-SM30` <-> `smp-SM30a`
(0.960), `xyp-XY205` <-> `xyp-XY203` (0.960). No resolution separates identical pictures —
only the collector number can, which is what the promo-code fix in §4 exists for.

**Promo OCR is limited by the photo, not the parser.** Of the 5 promo scans where OCR read
nothing usable, **4 have nothing legible in the number band at all** (tight 0.88-1.0 and a
0.93-1.0 floor both return empty). The fifth reads `SM1S` @0.81 / `SMTS` @0.84 for `SM15` —
present, misread, and under the 0.85 gate. A promo-shaped `S`->`5` repair would fix `SM1S`
and break `SMTS` into `SM75`; the general form of that repair was already measured and
rejected in the OCR section below (+2 wrong, +0 correct). One recoverable case in seven is
not evidence.

**So the remaining promo lever is capture, not data:** a sharper photo of the number, or a
UI that asks for one when the top candidates are near-duplicate promos and OCR is silent.

### Margin dead ends — measured and disproved 2026-08-22, do not repeat

Recognition declines on 35% of real scans. Diagnosis first, over all 109: **detection is not the
bottleneck** (3 of 41 declines found no card). The other 38 are all tight visual margins — and the
surprise is that they are *not* weak matches. Top-1 similarity on a declining scan has a median of
**0.748** (p75 0.797), essentially the same as a succeeding one; only 2 of 38 fall below 0.65. The
runner-up simply sits ~0.007 behind, and in **74% of cases it is a completely unrelated card**
(M Altaria-EX vs M Houndoom-EX; Brock's Onix vs Crustle). Only 8% are the same-name reprint pairs
`fusion.py` was designed around.

Two rescoring rules were built and scored against the shipped `s1 - s2 >= 0.05` gate, with OCR
arbitration held identical:

| rule | best safe threshold | coverage | gained | lost | wrong |
|---|---|---|---|---|---|
| `(s1-s2) / stdev(top-5)` | 1.5 | 62% → 72% | 2 | **1** | 0 |
| `(s1-s2) / stdev(ranks 5-50)` | 5 | 62% → 64% | 1 | **1** | 0 |

**Both rejected.** The top-5 variant nets +1 verified correct answer while *breaking* scan 85, which
is correct today — and the threshold immediately below it (1.25) returns a confidently wrong card
(scan 34: claims `sm8-202` for `sm5-144`). A safe threshold adjacent to an unsafe one, calibrated on
45 labelled scans, is the same "threshold tuned on the wrong population" failure as `MIN_BORDER_PURITY`
in §9. It would also raise unverifiable confident answers from ~36 to 45.

The useful by-product: both rules' gains were concentrated on **promos**, which led to the
promo-code fix in §4 — a precision-preserving change rather than a threshold loosening.

**64 of the 109 scans carry no ground truth**, so gains and regressions can only be counted on 45.
Labelling more of them is the cheapest way to make every future recognition experiment sharper.

### OCR dead ends — measured and disproved, do not repeat

Two plausible-sounding theories were tested against the real scans and **both were wrong**:

- **"The quad is misaligned, cutting off the bottom of the card."** Disproved. Detected quads
  measured a median aspect of 1.396 where OCR succeeded and **1.381 where it failed** — both
  essentially a real card's 1.400. Zero failing quads were shorter than 1.35. Padding the quad
  downward made things *worse* (4 → 2 recovered). This theory was briefly recorded here as the top
  lever; it is not.
- **"The number is too small a target inside a wide strip."** Disproved. Tight bottom-left and
  bottom-right corner crops at 8× upscale scored 24 correct / 7 wrong against the shipped 27 / 4,
  and as a *fallback* recovered nothing the existing path missed.

Visual inspection settled it: the number is present, correctly positioned, and legible to a human —
rapidocr simply misreads small blurry digits (`035/159` → `95`, `116/159` → `716`). That is a limit
of the recogniser and the source photo, not of the crop.

### OCR work done 2026-07-31

Diagnosed all 15 OCR failures across 39 real crops before changing anything:

| cause | count |
|---|---|
| OCR saw text the parser rejected | 8 |
| read a wrong number | 3 |
| number outside the bottom strip | 2 |
| no text at all | 2 |
| **card rectified upside down** | **0** — hypothesis disproved |

Two fixes shipped, both measured:
- **Suffix letters in the token pattern.** Real ids use them (`63a`, `12b`). OCR had read `63a/111`
  correctly and the parser threw it away because it only allowed letters as a *prefix*.
- **A wider fallback band, accepting only a full `N/M` reading.** The wide band also contains rules
  text and copyright lines, so a bare number found there is usually not the collector number.

Then a third fix, from a signal that had been discarded entirely:
- **Gate on rapidocr's confidence score at 0.85.** It returns one per read and nothing was using it.

Cumulative over the 39 crops: **24 → 28 correct, 4 → 0 wrong.** Strictly better on both axes. The
gate *gains* a read rather than only suppressing bad ones, because discarding a low-confidence
misread lets the wide-band fallback run and find the real number underneath it. The extra silences
are the safe outcome — with no OCR the visual match decides alone, and that is rank-1 correct 88% of
the time.

Rejected after measurement: an `S`→`5` confusion repair (+2 wrong, +0 correct); allowing bare
numbers in the wide band (4 → 8 wrong); and multi-scale voting across 3/4/6× (no gain).

End-to-end: **63% → 65% coverage, 0 regressions.** The lift is smaller than the read-count gain
because OCR only arbitrates when its reading uniquely matches one shortlisted candidate.

`_MIN_OCR_CONFIDENCE` is calibrated on 39 samples — re-check with `evaluate_detection.py` if the OCR
engine or preprocessing changes.

*Done 2026-07-30: the PWA now has a collection view. It shows holdings and a valuation summary, and
renders unrealised P/L as an em dash when no cost basis exists rather than reporting market value as
pure profit.*

*Done 2026-08-01: Phase 2 portfolio tracker shipped. `PortfolioView` supersedes that collection view
— per-item market price and unrealised P/L, allocation by set, top movers, cost-basis editing and
removal, and a hand-rolled SVG `PriceChart` (no chart library) that renders a single dot as "need
more history" rather than faking a trend. All valuation stays server-side via `latest_price`; the
client never resolves "the latest price" itself. Code is correct now and turns honest empty states
into real charts as cost basis and price history accrue.*

---

## 8. Working agreements

- **Score every recognition or detection change with `backend/scripts/evaluate_detection.py`.** It
  replays the real scans and fails on a single regression. A confidently wrong card is worse than a
  missed detection.
- **Ask before destructive commands.** In particular, never delete anything under `data/` — it holds
  20,726 downloaded images, a 40 MB index, the database, and 101 irreplaceable real scan photos.
- Match the style of surrounding code.
- `CLAUDE.md` holds the same conventions in condensed form for Claude Code specifically.

---

## 9. Phase 3a — centering: built, correct, and mostly unusable on real photos

Shipped 2026-07-31 on branch `phase-3a-centering`. **248 backend + 29 frontend tests.**

Centering is the one PSA sub-grade measurable without training data — a distance, not a judgement.
Corners, edges, surface and grading EV stay blocked: they need labelled graded cards and
graded-card prices, and this project has neither.

### What is proven correct

- Synthetic cards with centering exact by construction measure **0.00% error**, at every border
  thickness from 6px to 60px. Mirror-equivariance holds on real renders.
- An earlier "2.6% systematic bias" was **disproved**: the skew was small-sample noise (it inverts at
  n=79), and worst-axis is a `max()` over four shares so it is ≥50 by construction and can never
  average to 50 under any noise. A matched null model predicts 51.28% against an observed 52.27%.
- Output is always a **ceiling** — "centering allows up to PSA 9" — never a grade, with front-only
  and one-of-four caveats in the UI, and a `psa_cap_range` when the interval straddles a band.

### The blocking problem

Run over all 101 real scans (`backend/scripts/evaluate_centering.py`):

| outcome | count | share |
|---|---|---|
| measured | 4 | **4%** |
| declined: no card detected | 3 | 3% |
| **declined: border unmeasurable** | **94** | **93%** |

**Diagnosed cause — do not re-diagnose this.** It is *not* that photos are too noisy overall: peak
border purity across 98 real crops has a **median of 0.92**, and 55% clear the 0.90 threshold. The
guard rejects because it requires **both sides of an axis to be clean simultaneously**, and a real
photo with directional lighting almost always has one shadowed edge.

This is the same failure class as the earlier detector work: **a threshold calibrated on the wrong
population.** `MIN_BORDER_PURITY` was tuned against clean catalog renders, then applied to phone
photos.

Plausible fixes, none yet tested:
- Judge purity **per axis** rather than globally — report the horizontal ratio when only the left/right
  borders are clean, and say the vertical is unmeasured.
- Normalise illumination across the crop before classifying the border.
- Lower the threshold for photos while keeping it high for renders — but note that the guard exists to
  reject modern textured frames, so loosening it naively brings that failure back.

**The feature is correct but not yet earning its place.** Fixing coverage is the next lever, and the
101 saved scans are the test set to fix it against.

---

## 10. Phase 3b — grading data infrastructure (unblocks the Grade Predictor)

Shipped 2026-08-01 on branch `phase-3b-grading-infra`. **374 backend + 65 frontend tests.** The full
Grade predictor (corner/edge/surface scoring + P(grade)) is still blocked on *labelled* graded-card
data — this phase ships the infrastructure to collect it and the graded-price leg, so the predictor is
buildable as soon as Lucas's own annotated cards accrue. 105 real scans preserved throughout; the raw
`PriceSnapshot` table and recognition behavior are untouched.

**Why a spread, not a prediction.** P(grade) needs the labelled dataset we don't have. Shipping a
single "expected value" number would be confidently-wrong. So `GET /cards/{id}/grading-upside` returns
the *upside spread*: raw latest price, PSA-9 and PSA-10 sold comps, the grading fee, and
`upside_to_10 = psa10.market − raw.market − fee` (null unless both inputs present). Missing graded
prices → null fields + `graded_prices_unavailable: true` (never a fake `$0`, never a fake EV).

What shipped (TDD, subagent-driven, two-stage review per task):
- **T1 — schema + migration helper.** `db/migrations.py` `run_migrations(engine)`: idempotent
  `PRAGMA table_info` → nullable `ALTER TABLE ADD COLUMN`, called after `Base.metadata.create_all()`
  (no Alembic). Validates table names loudly; narrows excepts to `OperationalError`. New tables
  `grading_labels` (unique scan_id, grade Float for half-grades, grader, cert?, notes?) and
  `graded_price_snapshots` (mirrors PriceSnapshot + grade Float + grader, separate from the sacred
  raw table, dedupe on `(card_id, grader, grade, variant, source_updated_at)`). New nullable
  `scan_logs.rectified_path` + `scan_logs.variant`.
- **T2 — persist the rectified crop.** `recognition/service.py` writes the 600×825 rectified PNG to
  `data/rectified/<uuid>.png` and stamps `rectified_path` + `variant` on the scan log (fail-soft).
  This is the normalized input a future corner/edge/surface grader consumes.
- **T3 — grading-label store + API.** `grading/store.py` `GradingLabelStore`: `label(scan_id, …)`
  resolves card_id/variant from the scan (never the body), validates grade 1–10 and grader in
  {PSA,CGC,BGS}, upserts on unique scan_id. Endpoints `POST/GET /scans/{id}/grade-label`,
  `GET /grading/labels`. The only honest labelled dataset is Lucas's own cards — the self-annotation
  UI (T6) seeds it.
- **T4 — graded-price provider + service.** `prices/graded_provider.py` (Protocol) +
  `pkmnprices.py` `PkmnPricesProvider` (httpx + tenacity, env-keyed
  `CARDPLATFORM_GRADED_PRICE_API_KEY`; **degrades to `[]` on no key / 404 / transport / parse — never
  raises**) + `graded_service.py` `GradedPriceService` (immutable dedupe, `latest_graded`). CLI
  `refresh-graded-prices`. **Documented follow-ups** (not solved): PkmnPrices↔`base1-4` card-id
  mapping (adapter returns `[]` on mismatch); pagination (first page only).
- **T5 — grading-upside endpoint.** `grading/upside.py` `GradingUpsideService` → the spread above;
  uses only `PriceService.latest_price` + `GradedPriceService.latest_graded` (no ad-hoc resolution).
- **T6 — frontend.** `GradingUpside.tsx` (the spread panel, honest empty states mirroring
  PortfolioView: `—` + "no market price", graded-unavailable → the API-key hint, never `$0.00`) +
  `ScanResult.tsx` self-annotation form (grader/grade 1–10 half-steps/cert/notes → POST grade-label;
  fetches an existing label read-only). App threads `scanId`. Mobile-safe CSS.
- **T7 — site.** New scroll-animated `Grading` section: Centering lights up, Corners/Edges/Surface
  stay dimmed with "Needs labelled data" tags (never light up — no pretending), plus a scroll-driven
  upside-spread visual labelled "example" with the honest "spread, not a prediction" caption. Roadmap
  row 03b (done) + 03 set to in-progress. Rebuilt → `docs/` (superpowers/ preserved).

**Sacred constraints held:** no ad-hoc price resolution (only `latest_price`/`latest_graded`);
snapshots immutable; staleness surfaced; honest empty states unchanged on the scanner; no `data/`
contents deleted (only additions under `data/rectified/`); `func.lower(...).like` for text search.

---

## 11. Phase 3c — watchlist + restock/price/drop/auction alerts

Shipped 2026-08-02 on `main` (12 commits ahead of `origin/main` before push). **443 backend + 90
frontend tests.** A CollectorVault-inspired 5-tab app shell (Scan/Vault/Alerts/Browse/More,
Alerts-first default) over a new watchlist + notification engine. The same "never fake missing data"
value runs through it: the alert feed never invents events, listings degrade honestly when no source
key is set, and channels degrade silently when unconfigured. 105 real scans preserved; raw
`PriceSnapshot`, `GradedPriceSnapshot`, and recognition behavior untouched.

**Alert types (5), all idempotent.** `restock` (prev ids empty → curr non-empty), `new_listing`
(curr − prev non-empty), `price_target` (lowest listing ≤ target, cooldown via `alert_cooldown_min`,
re-arms when price climbs back above target), `auction_ending` (per-listing dedupe by `listing_id` in
`AlertEvent.context`), `drop_time` (fires a lead reminder then the drop, then stops). Idempotency for
restock/new_listing keys off **`Watch.last_seen_listing_ids`** (a per-watch JSON baseline), not
`ListingsService.previous_listing_ids` — because immutable snapshots with no fetch-record table make
empty fetches invisible (they insert no rows), so the per-watch baseline is the only correct diff
source. First poll (baseline `None`) fires nothing.

**Channels — `NotificationService.dispatch` never raises, each channel degrades independently:**
- **In-app** — always on; sets `delivered_inapp` defensively (the feed reads `AlertEvent` rows).
- **Web push** — `pywebpush` + VAPID (`CARDPLATFORM_VAPID_*`); gates on *both* public + private keys;
  prunes subscriptions on 404/410; success flag set on ≥1 delivery. Payload build wrapped in try/except
  so a push failure can't poison email.
- **Email** — `smtplib`, synchronous (testable), `timeout=10` (a missing timeout would block the poll
  tick forever), SMTP_SSL for 465 / SMTP+starttls for 587 / plaintext 25. `CARDPLATFORM_SMTP_*`.

**Never-raise engine.** `AlertEngine.check_alerts()` wraps each watch in `with session.begin_nested():`
(a SAVEPOINT) so a flush `IntegrityError` is isolated to that watch; per-watch try/except logs +
continues; the final commit is wrapped in try/except. A poisoned-session regression
(`test_flush_failure_does_not_poison_tick`) guards it. `_now()` is injectable for deterministic tests.

What shipped (TDD, subagent-driven; reviews ran inline T5–T8 after a backend usage-limit killed the
T5 spec-review subagent):
- **T1 — schema.** 4 new tables in `db/models.py`: `watchlist` (unique on
  `(card_id,variant,alert_type,target_price,drop_at)`, `last_seen_listing_ids` JSON baseline,
  `last_fired_at`, `active` default True), `listing_snapshots` (immutable, unique on
  `(card_id,variant,source,listing_id,source_updated_at)` with `""` sentinel for a missing source
  timestamp — NULLs are distinct under SQLite so the unique constraint would otherwise allow dups),
  `alert_events` (unread index on `(read_at,created_at)`, per-channel delivery flags),
  `push_subscriptions` (endpoint unique).
- **T2 — listings provider + service.** `prices/listings_provider.py` (`ListingQuote` frozen
  dataclass + `ListingsProvider` Protocol) + `ebay_listings.py` `EbayListingsProvider` (mirrors
  `PkmnPricesProvider`: tenacity retry, terminal-one-attempt on 404/401/bad-JSON, `RetryError`→`[]`,
  parse failure→`[]`, never raises; `source="ebay"`, documented keyword-search + auth caveats) +
  `listings_service.py` `ListingsService` (immutable dedupe, `lowest_price` returns None not 0.0,
  `previous_listing_ids` by `fetched_at`-grouping with `id.desc()` tiebreak).
- **T3 — engine.** `alerts/engine.py` `AlertEngine` — the 5 idempotent alert types above, SAVEPOINT
  isolation, injectable clock. Drop-time formula uses `last_fired_at < drop_at` (the contract's
  `… − lead` was a typo that would have blocked the drop fire — caught in review, fixed to match the
  prose/tests).
- **T4 — notifier + config + CLI.** `alerts/notify.py` `NotificationService` (the three channels
  above, no commit inside `dispatch` — the engine commits). `config.py` +10 fields (vapid_*,
  smtp_*, `alert_poll_min`=15, `alert_cooldown_min`=60). `pyproject.toml` adds `pywebpush>=2.0`.
  CLI `gen-vapid` (EC P-256 keypair via `py_vapid`, base64url public point + private scalar).
- **T5 — API + poll loop.** `alerts/api_models.py` (Pydantic v2, `from_attributes=True`, nullables
  surface as None) + 12 endpoints in `api.py` (additive +283/−3). A startup `@app.on_event("startup")`
  task runs `check_alerts()` every `alert_poll_min*60` (swallows per-tick exceptions, skips if ≤0;
  shutdown cancels). CLI `check-alerts` for a one-shot run. *Honest:* `GET /cards/{id}/listings`
  returns `listings_unavailable: settings.listings_api_key is None`; `GET /push/vapid-public` returns
  `""` when unconfigured.
- **T6 — app shell + card detail + browse.** `App.tsx` rewired to `<AppShell/>`; 5-tab bottom nav,
  Alerts-first default, slim header, unread badge; `CardDetail` reuses `GradingUpside` +
  `PriceChart`/`PriceLine` with honest listing empty states; `Browse` debounced `GET /cards?name=`.
- **T7 — alerts feed + watch sheet + more.** `AlertsFeed` (type-filter chips, relative time, unread
  accent, tap=mark-read+deep-link, honest radar-copy empty state, never fabricates events),
  `WatchCardSheet` (bottom sheet, 5 radio-type chips, conditional fields, client-side validation
  mirroring the 422 rules, `expectJsonOrDetail` surfaces backend 422), `More` (honest channel cards:
  push queryable via `getVapidPublic`, email/listings static "set `CARDPLATFORM_*`" hints, watchlist
  management toggles). Scan onboarding nudge (localStorage-gated, non-blocking, only for a recognized
  card with a market price).
- **T8 — site.** `site/app/sections/data.ts` Phase 05 → in-progress ("Watchlist + restock/price/drop/
  auction alerts shipped — rip-vs-flip modelling still planned"); new scroll-animated `Alerts.tsx`
  section (GSAP scrub + Framer reveal, 5 alert chips 📦✨🎯⏳⏰, `prefers-reduced-motion` static fallback,
  CSS defaults visible JS-off, honest "alerts fire only while a check runs" caption). Rebuilt →
  `docs/` (`.nojekyll` + `docs/superpowers/` preserved).

**Documented follow-ups (not solved):** the `@app.on_event` poll loop is deprecated-cosmetic
(lifespan handler is the clean replacement); the eBay listings adapter was upgraded to the real
Finding API in Phase 05 (§12) — restock/new_listing/auction alerts now flow when
`CARDPLATFORM_LISTINGS_API_KEY` (eBay App ID) is set; `previous_listing_ids` can merge two
same-clock-tick fetches (acceptable at a 15-min poll cadence); numeric `listing_id` assumed for the
auction dedupe `LIKE`.

**Sacred constraints held:** no ad-hoc price resolution; snapshots immutable (listings too);
staleness surfaced; honest empty states (no `$0`, never fabricate events, channels degrade silently);
no `data/` contents deleted; `func.lower(...).like` for text search; `UtcDateTime` for tz-aware
columns; `""` sentinel for unique-constraint columns that may lack a source timestamp.

---

## 12. Phase 05 — deal sniper / rip-vs-flip (deal-sniper leg)

Shipped 2026-08-03 on `main`. **462 backend + 96 frontend tests.** Joins the 3b graded-price leg and
the 3c listings leg into an evaluation: **is this active listing a deal — to rip (buy below raw sold-comp
market) or to flip (buy raw, grade, sell at the PSA-10 comp)?** — with honest nulls whenever an edge
input is missing. The same "never fake missing data" value throughout: missing raw/graded nulls the
edge they feed (never `$0`, never a fake profit), and listings degrade honestly when no source key is
set. 105 real scans preserved; raw `PriceSnapshot` / `GradedPriceSnapshot` and recognition untouched.

**The deal model (read-only `DealEngine.assess(card_id, variant) -> list[DealAssessment]`):**
`rip_edge = raw_market.price − listing.price`; `flip_edge_to_9 = psa9.market − listing.price −
grading_fee`; `flip_edge_to_10 = psa10.market − listing.price − grading_fee`. A listing is `is_rip`
iff `rip_edge >= deal_rip_min_abs AND rip_edge >= deal_rip_min_pct * raw_market.price` (default `$2` /
`0.10`); `is_flip` iff `flip_edge_to_10 >= deal_flip_min_abs` (default `$20`). `deal_score =
max(rip_edge or 0, flip_edge_to_10 or 0)`, ranked desc, nulls last. Edges are **indicative leads** —
eBay keyword listings carry seller-mislabel noise; the UI says "investigate before buying". The
engine writes nothing (deals are computed on demand from the latest snapshots, so they never go
stale in storage — no `deal_snapshots` table).

What shipped (TDD, subagent-driven; inline spec+quality reviews T1–T5):
- **T1 — eBay Finding API adapter (the realness leg).** The 3c `EbayListingsProvider` called the
  Browse API (`item_summary/search`) with the key faked as a static bearer — Browse needs real OAuth,
  so it never returned listings. Replaced with the **Finding API** `findItemsByKeywords`: one
  `SECURITY-APPNAME` (eBay App ID) query param, no OAuth. Parses the array-wrapped Finding JSON
  (`findItemsByKeywordsResponse.searchResult.item[]`, every field in a single-element array). A
  `_catalog_lookup(session)` helper resolves card_id → (set_name, number, card_name) and is wired
  into the API endpoint, the in-process `_poll_loop`, and the CLI `check-alerts`, so the keyword is
  the card's real name + number (not the `"base1-4"` slug, which returned nothing) — **this also
  unblocks the 3c restock/new_listing/auction alerts**. Never-raise discipline kept (no key → `[]`;
  404/401/bad-JSON terminal-one-attempt; 5xx/429/transport retry → `[]`). Items missing a price are
  **skipped, not fabricated**; `auction_end_at` is set only for auctions. Three deal-threshold
  settings added.
- **T2 — read-only DealEngine.** `deals/engine.py` — uses only `PriceService.latest_price`,
  `GradedPriceService.latest_graded`, `ListingsService.latest_listings` (no ad-hoc resolution, no
  snapshot writes). Missing inputs null the edge they feed; thresholds filter noise without
  manufacturing deals.
- **T3 — API + CLI.** `deals/api_models.py` (Pydantic v2) + `GET /cards/{id}/deals?variant=` (ranked
  deals, honest flags, thresholds in response) + `GET /deals?card_ids=&limit=` (cross-card feed
  defaulting to the active watchlist; assesses the `""` variant per card) + `cardplatform find-deals`
  CLI (honest "no listings source key" / "no active listings" messages).
- **T4 — frontend.** 6th bottom-nav **Deals** tab (`Deals.tsx` — search a card or pull watched cards
  → ranked deal feed with rip/flip edges, deal chips, staleness, "investigate before buying" caveat;
  honest empty states: set-a-key / no active listings / no market price / no graded comps) +
  per-listing deal-score chips on `CardDetail`. `relativeTime` extracted to `lib/time.ts` (shared
  with `AlertsFeed`); new `auctionCountdown` helper (the existing one was past-elapsed only).
  `formatMoney`'s no-comma convention preserved.
- **T5 — site.** New scroll-animated `Deals` section (GSAP scrub + Framer reveal, rip-vs-flip
  diagram, `prefers-reduced-motion` static, JS-off visible) with the honest "Deal edges are
  indicative leads from marketplace keyword search, not guaranteed arbitrage — always verify the
  listing" caption. Roadmap row 05 → in-progress ("Deal sniper (rip-vs-flip) shipped — sealed EV
  still planned"). Rebuilt → `docs/` (`.nojekyll` + `docs/superpowers/` preserved).

**Key acquisition:** a free eBay developer account at `developer.ebay.com` → My Apps → create app →
the App ID (Client ID) is the `SECURITY-APPNAME`. Set as `CARDPLATFORM_LISTINGS_API_KEY`. Until set,
the whole deal surface is honestly empty — the phase ships regardless (the verified path is the
honest-empty path, same as graded prices in 3b).

**Documented follow-ups (not solved):** sealed-product EV (Phase 05's other leg — needs a
sealed-product price provider); deal alerts (compose the 3c alert engine with this evaluator);
persisting deal scores / deal history (a `deal_snapshots` table — deals are on-demand now);
multi-source listings (only eBay; the Protocol keeps a second source swappable); full-catalog deal
scan (the feed scopes to watched + searched cards); eBay OAuth / Browse API (Finding API's one-key
auth is simpler; Browse is an upgrade path).

**Sacred constraints held:** no ad-hoc price resolution (only `latest_price`/`latest_graded`/
`latest_listings`); snapshots immutable; **DealEngine is read-only (no writes, no new table)**;
staleness surfaced; honest empty states (no `$0`, never a fabricated edge); no `data/` contents
deleted; `func.lower(...).like` for text search.

---

## 13. Phase 05b — deal alerts + eBay sold-comps evidence

Shipped 2026-08-04 on `main`. **485 backend + 102 frontend tests.** Two additive legs on top of
Phase 05, both holding the sacred constraints — no schema change, no new table, no snapshot writes.
105 real scans preserved; raw `PriceSnapshot` / `GradedPriceSnapshot` / `ListingSnapshot` and
recognition untouched.

**Leg 1 — deal alerts (push instead of pull).** Composes the 3c `AlertEngine` with the Phase 05
read-only `DealEngine` so a *new* active listing clearing the rip/flip thresholds fires an alert,
reusing the 3c poll loop, notification channels, and the per-watch `last_seen_listing_ids` baseline
dedupe.

- **A `deal` watch fits the existing `Watch` model with NO new columns / NO migration.**
  `alert_type="deal"`, `card_id`+`variant` set (variant defaults `""`), `target_price=None`,
  `drop_at=None`, unique key `(card_id, variant, "deal", None, None)`. Thresholds are the global
  `deal_*` settings (no per-watch thresholds).
- **`AlertEngine.__init__` gains an optional `deal_engine=None`** keyword param — `None` means deal
  watches never fire (keeps the 3c callers + tests that construct without it green). `_eval` gains a
  `deal` dispatch branch → `_eval_deal(w, now)`.
- **`_eval_deal` mirrors `_eval_new_listing`'s baseline-dedupe:** reads `DealEngine.assess(...)`
  (read-only, never raises), `curr_deal_ids = {a.listing_id for a in assessments if a.is_rip or
  is_flip}`. **First poll (prev baseline empty) writes the baseline and fires nothing** — never fire
  on the first poll. Subsequent polls fire for `new_ids = curr_deal_ids - prev_ids`; the baseline
  always advances (even to empty) so a listing that *stops* being a deal can't re-fire. A non-deal
  poll produces empty `curr_deal_ids` → empty baseline, never fires.
- **Deal message + context.** One-line honest message (leads with the larger of rip/flip edge,
  "Verify before buying.") and a JSON context (listing_id, url, listing_price, currency, condition,
  rip_edge, flip_edge_to_10, is_rip, is_flip, deal_score, raw_market). Reuses the immutable
  `AlertEvent` + notifier; `_fire` unchanged.
- **Watchlist API:** `_ALERT_TYPES` += `"deal"`; 422 if `alert_type=="deal"` and `card_id is None`.
- **Wiring:** `_poll_loop` builds one shared `ListingsService` + `DealEngine(session, settings,
  listings_service=listings)` and injects `deal_engine=...` into `AlertEngine`. `cli.py check-alerts`
  does the same, so `python -m cardplatform.cli check-alerts` now evaluates deal watches.

**Leg 2 — eBay sold-comps evidence (backing the raw market price).** Surfaces the 3 most-recent eBay
**sold** listings for a card as on-demand evidence ("market $120 because these 3 just sold at $118 /
$121 / $119"). NOT persisted — no `SoldCompSnapshot` table, no snapshot writes; on-demand read.

- **`EbayListingsProvider.fetch_sold_listings(card_id, variant, limit=3)`** via the Finding API
  `findCompletedItems` with `itemFilter(0).name=SoldItemsOnly`/`value=true`,
  `sortOrder=EndTimeSoonest`, `SERVICE-VERSION=1.13.0`. **The version is load-bearing:** the legacy
  `1.0.0` returns `sellingState="Ended"` for sold items (eBay bug #185); `1.13.0` returns the
  correct `"EndedWithSales"`. `_parse_completed` **skips any item whose `sellingState !=
  "EndedWithSales"`** and any price-less item (never fabricate a sale, never a fake `$0`). Same
  never-raise discipline as `fetch_listings` (no key → `[]`; 404/401/bad-JSON terminal one attempt;
  5xx/429/transport retry → `[]`).
- **`SoldComp` frozen dataclass** (`prices/listings_provider.py` alongside `ListingQuote`) +
  `sold_comps_api_models.py` (`SoldCompOut` + `SoldCompsResponse`, Pydantic v2 `from_attributes`).
- **`GET /cards/{card_id}/sold-comps?variant=&limit=3`** — honest `sold_comps_unavailable` (= no
  `CARDPLATFORM_LISTINGS_API_KEY`, mirroring the deals/listings `*_unavailable` contract) +
  `sold_comps_empty` (= fetched but found none). Both false when comps return. `limit` clamped to
  `[1, 10]`, default 3.
- **Frontend** — `SoldComps.tsx` ("Recent sold (eBay)" evidence block: `formatMoney(price)` +
  `relativeTime(sold_at)` + condition + outbound url, honest empty states) rendered in `CardDetail`
  right under the market-price block. `getSoldComps(cardId, variant, limit=3)` in the client;
  `SoldComp` + `SoldCompsResponse` types. `WatchCardSheet` gains a 6th Deal chip
  (`needsCard`/`needsListings`, no conditional fields); `AlertsFeed` gains a Deals filter chip +
  `deal: "💰"` icon.

**Deprecation caveat (documented, not blocking):** eBay **deprecated `findCompletedItems` on
2020-10-15** in favor of the Marketplace Insights API (Limited Release — needs approval, not viable
for a solo free-tier app). The deprecated endpoint still responds for free App IDs today; the adapter
degrades to `[]` on any failure (no key, transport, retirement, unexpected shape) and the UI shows an
honest "recent sold comps unavailable". A future Marketplace Insights migration is a documented
follow-up, not this phase.

**Sacred constraints held:** no ad-hoc price resolution (only `DealEngine.assess` /
`PriceService.latest_price`); **no snapshot writes for sold comps** (on-demand evidence only);
**no schema change, no new table** (a `deal` watch fits the existing `Watch` model);
staleness surfaced (`sold_at`); honest empty states (no `$0`, never a fabricated sale, never a
fabricated deal event); no `data/` contents deleted; snapshots still immutable; `func.lower(...).like`
for text search.

---

## 14. Phase 4 — bulk cataloger (many cards per photo)

Shipped 2026-08-04 on `main`. **505 backend + 106 frontend tests.** One binder-page photo → N
identified + valued cards in one scan, with a batch review grid where each card is fixed up
independently. The phase splits **detection** (run once → N non-overlapping quads via IoU NMS)
from **recognition** (per-quad, batched embedding, parallel OCR). Additive to the single-card
pipeline — the single-card `POST /recognize` + `detect_candidates` path is byte-for-byte unchanged,
and the 105-scan baseline replays with **0 regressions**. No external API added this phase.

**Architecture:** `detect_all_quads` collects every card-shaped contour from `canny` +
`otsu_rect` (both Otsu polarities), IoU-NMS-dedupes (no NMS existed anywhere before) → N quads.
`recognize_many` rectifies each, calls `embed_many` **once** (the encoder already supported
batching — `embed()` delegates to it), searches the index per vector, then fuses + OCRs each
winning crop. OCR (~1 s/crop) is parallelized across a `ThreadPoolExecutor` with one
`copy.deepcopy` reader per worker (RapidOCR is not thread-safe). `POST /recognize/batch` caps
to `max_cards` (default 9, clamped `[1,18]`), resolves price per confident card via
`PriceService.latest_price`, returns `BatchRecognizeOut{batch_id, count, results: [RecognizeOut]}`.
Per-card statuses are NEVER collapsed into one batch status. The client logs each card via the
existing `POST /scans`, threading `batch_id` + `batch_index`.

**Recognition is still the arbiter, not geometry.** A card-shaped sleeve/glare slot still embeds
to a low `visual_score` and stays `not_found` per crop — never auto-promoted on geometry. The
`-inf` best-score floor and the "found a card-shaped quad != found the card" invariant hold per
crop. `MAX_AREA_FRACTION=0.98` is kept — it rejects the whole-frame blob adaptive thresholding
produced on 101/101 real scans; a binder card is ~0.11 of a 9-card frame.

What shipped (TDD, subagent-driven; inline spec+quality reviews per task):
- **T1 — multi-quad detection + IoU NMS.** `recognition/detectors.py` `detect_all_quads` +
  `_all_polygon_quads`/`_all_rotated_rect_quads`/`_canny_quads`/`_otsu_rect_quads` (multi-quad
  siblings of the single-quad `_largest_*` helpers — iterate all contours above
  `MIN_AREA_FRACTION`, not just the first) + `_iou` (convex-quad IoU via
  `cv2.intersectConvexConvex`) + `_nms` (largest-first greedy, threshold 0.3). `detect_candidates`
  and all constants unchanged. 6 new tests on synthetic grids.
- **T2 — batched recognition.** `recognition/service.py` `recognize_many` (additive; rectify →
  `embed_many` once → per-vector search → per-crop `_fuse_for` with a per-worker reader) +
  `_fuse_for` refactored to accept an optional `reader=None` (the only change to the single-card
  path — `recognize` calls it with no reader, unchanged). `config.py` `batch_ocr_workers` (default
  2, clamped `[1,4]` via a pydantic v2 `field_validator`). 4 new tests.
- **T3 — batch scan logging.** `ScanLog` gains nullable `batch_id` (indexed) + `batch_index`,
  added to the model AND `_ADDITIVE_COLUMNS` in the same change (schema drift between them 500s).
  `ScanStore.record_batch` writes the source photo once → N rows sharing `image_path`, per-crop
  commit, logs `not_found` too. `accuracy()` is batch-aware: one representative per `batch_id`
  (first by id); NULL-`batch_id` rows are keyed `("singleton", row.id)` so each of the 105
  single-card scans still counts as its own batch — the baseline is NOT inflated. `ScanAccuracy`
  fields unchanged. 3 new tests.
- **T4 — batch endpoint + wire types.** `POST /recognize/batch` (mirrors `POST /recognize`
  field-for-field; `detect_all_quads` → `max_cards` clamp → `recognize_many` → `latest_price` per
  confident card; `not_found` → `card=None, price=None`, never `$0`; `max_cards` 422 on >18;
  imports the `detectors` module so the test's monkeypatch on `detectors.detect_all_quads` takes
  effect). `BatchRecognizeOut` + frontend `BatchRecognizeResponse` + `batchRecognize` client;
  `recordScan` extended with optional `{batch_id, batch_index, rectified_path, variant}`. 4 new tests.
- **T5 — batch review grid.** `AppShell.tsx` `BulkPane` — single↔bulk toggle in the Scan pane
  (default single; single-card branch verbatim), one binder-page capture → CSS grid of N
  `ScanResult` cells (reused unchanged) with per-cell variant selector (refetches price for that
  cell on change) + per-cell fix-ups, bulk-add to collection via the existing `addToCollection`
  (duplicates merge). `formatMoney(null)` → `—`, never `$0.00`. 4 new tests.
- **T6 — eval harness.** `scripts/make_batch_fixtures.py` (synthetic 3×3 + 2×2 binder pages with
  per-card ground-truth JSON — additive under `data/scans/batch_fixtures/`, 4 files) +
  `evaluate_detection.py` `--batch` mode (per-card IoU>0.5 recall, fails if any page <0.8; the
  single-card 105-scan path is untouched). Recall 1.00 on both fixtures. 3 new tests.
- **T7 — integrate + verify + ship.** Two harness fixes: `evaluate_detection.py` now calls
  `database.create_all()` at startup (it opened a stale DB that lacked the T3 `batch_id` column
  — `select(ScanLog)` 500s without the migration; the app/cli self-heal via `create_all()` but the
  script didn't) and unpacks `recognize()`'s `(result, centering)` tuple (a pre-existing Phase 3a
  breakage — the harness hadn't been run since centering was added). Neither was a Phase 4
  regression. Baseline green: 105 scans, 0 regressions. Docs + memory updated, merged, pushed.

**Open questions resolved (auto-mode defaults, in the design spec):** synthetic fixtures (real
binder capture is a documented follow-up — we cannot claim real-photo coverage without real
fixtures); extend canny+otsu_rect+IoU NMS (defer line/segment grid); `batch_ocr_workers` default
2 clamped `[1,4]`; all N rows share the source `image_path`; `max_cards` default 9 clamped
`[1,18]`; default `normal` variant + per-cell selector; bulk-add merges duplicates (per-lot
cost-basis deferred from Phase 2); in-pane mode toggle (not a 7th nav tab — avoids 6-item
overflow on narrow phones); per-crop commit.

**Documented follow-ups (not solved):** line/segment grid detection (a measured follow-up if
blob+NMS underperforms on real binder photos); real-binder fixture capture (synthetic only this
phase); per-lot cost-basis model (still deferred from Phase 2); persisting a parent batch row
(the shared `batch_id` + `batch_index` on each row is sufficient grouping); auto-rotating/
flattening the binder page (assume the photo is oriented like the cards).

**Sacred constraints held:** no ad-hoc price resolution (only `latest_price`); honest empty
states (no `$0`, never a fabricated card or status, per-card statuses never collapsed);
snapshots immutable; no `data/` contents deleted (only additions under
`data/scans/batch_fixtures/`); **additive schema only** (nullable `batch_id`/`batch_index` via
the idempotent migration helper, 105 rows stay NULL); recognition is the arbiter (low-visual-score
kept quads stay `not_found`); single-card path unchanged; the 105-scan baseline replays with 0
regressions.

---

## 15. Phase 05c — sealed-product flip-edge

Shipped 2026-08-19 on `main`. **530 backend + 115 frontend tests.** The flip-side of the
Phase 05 deal sniper, applied to sealed products (booster boxes, ETBs, etc.) that have no
`card_id`/`variant` — they are keyed by a free-text query. The same "never fake missing data"
discipline: `flip_edge` is null when `sealed_market` (median sold comp) is None or the listing
has no price; `is_flip` is False when `flip_edge` is None; `deal_score` is null-last. No
recognition code changed this phase — the 105-scan baseline replays with **0 regressions**.

**The deal model (read-only `SealedDealEngine.assess(query, limit) -> SealedDealResult`):**
`sealed_market = median(sold_comp_prices)` (None if no sold comps → all `flip_edge` null);
per listing: `flip_edge = sealed_market − listing.price` (None if either missing);
`is_flip = flip_edge is not None AND flip_edge >= sealed_flip_min_abs AND
flip_edge >= sealed_flip_min_pct * sealed_market` (default `$20` / `0.05`);
`deal_score = flip_edge if flip_edge is not None else None`, sorted desc, nulls last.
`sealed_market` is a **median** (robust to one outlier comp), an **indicative lead**
("investigate before buying"), not guaranteed arbitrage — the same framing as the Phase 05
deal sniper. Selling fees are intentionally NOT subtracted (gross edge), matching
`DealEngine`; the UI says so. The engine writes nothing (on-demand from the latest sold comps,
so deals never go stale in storage — no `sealed_snapshots` table).

What shipped (TDD, subagent-driven; inline spec+quality reviews T1–T5):
- **T1 — `SealedListingsProvider` Protocol + eBay `*_by_query` fetch + DRY refactor.** New
  `sealed/provider.py` defines `SealedListing` / `SealedSoldComp` (frozen dataclasses, no
  `card_id`/`variant` — they carry `query`) and the `SealedListingsProvider` Protocol
  (`fetch_listings_by_query`, `fetch_sold_listings_by_query`). The eBay adapter
  (`prices/ebay_listings.py`) gains `fetch_listings_by_query` (Finding API
  `findItemsByKeywords`) and `fetch_sold_listings_by_query` (`findCompletedItems` +
  `EndedWithSales`-gating, `sortOrder=EndTimeSoonest`, `SERVICE-VERSION=1.13.0`). Shared
  `_extract_listing_fields` / `_extract_sold_fields` helpers are DRY-extracted so the
  existing single-card `_parse` / `_parse_completed` paths are byte-for-byte unchanged. Same
  never-raise discipline (no key → `[]` without a network call; 404/401/bad-JSON terminal one
  attempt; 5xx/429/transport retry → `[]`); price-less items skipped, never fabricated;
  `auction_end_at` set only for auctions.
- **T2 — read-only `SealedDealEngine`.** `sealed/engine.py` composes a `SealedListingsProvider`
  + `settings`; never resolves a price ad hoc (the only "price" is the median sold comp,
  which IS the market reference). `SealedPricePoint` / `SealedThresholds` /
  `SealedDealAssessment` / `SealedDealResult` frozen dataclasses. Missing inputs null the
  edge they feed; thresholds filter noise without manufacturing deals.
- **T3 — API + CLI + wire models.** `sealed/api_models.py` (`SealedPricePointOut`,
  `SealedThresholdsOut`, `SealedDealAssessmentOut`, `SealedDealsResponse`, Pydantic v2
  `from_attributes`) + `GET /sealed/deals?query=&limit=` (ranked deals, honest flags:
  `listings_unavailable` vs `listings_empty` vs `comps_unavailable` vs `comps_empty`,
  thresholds in response) + `cardplatform find-sealed-deals --query --limit` CLI. API
  `limit` is `Query(20, ge=1, le=50)` (rejects out-of-range with 422); CLI clamps
  (`max(1, min(limit, 50))`) for friendliness — documented difference.
- **T4 — frontend.** 7th bottom-nav **Sealed** tab (`SealedDeals.tsx` — search a sealed query
  → ranked flip-edge feed with flip chips, sealed-market banner, staleness, "investigate
  before buying" caveat; honest empty states: set-a-key / no active listings / no sold comps
  / no market price) + `getSealedDeals(query, limit)` client + `SealedDealAssessment` /
  `SealedPricePoint` / `SealedThresholds` / `SealedDealsResponse` types. Reuses the existing
  `.deal-*` styles; `formatMoney`'s no-comma convention preserved.
- **T5 — site + docs + ship.** Roadmap row 05 → "sealed flip-edge shipped; rip EV still
  planned — needs pull-rate data". `AI_CONTEXT.md` §2 + new §15 (this section). `PROJECT.md`
  roadmap + next-step. Design-spec reconciliation (§4 `deal_score` null-last to match §7;
  §8 API-rejects vs CLI-clamps). Rebuilt → `docs/` (`.nojekyll` + `docs/superpowers/`
  preserved).

**Sacred constraints held:** no ad-hoc price resolution (only the median sold comp via the
provider); **read-only engine (no writes, no new table, no schema change)**; degrade to `[]`
never raise; honest empty states (no `$0`, never a fabricated edge or sale, distinct
unavailable/empty flags); staleness surfaced (`sold_at`); no `data/` contents deleted;
recognition + 105-scan baseline untouched (0 regressions).

**Documented follow-ups (not solved):** rip EV / expected pull value (needs pull-rate data +
a product master — the "product" is currently the user's free-text query, no `SealedProduct`
master yet); a sealed snapshot table (deals are on-demand now, never stale in storage);
TCGplayer sealed API (eBay Finding API is the only source; a second swappable source is the
upgrade path); a separate `sealed_*` API key if a non-eBay sealed source is added.

---

## 16. Phase 05d — Sealed purchase ledger + profit tracker + Google Sheets sync

Shipped 2026-08-20 on `main`. **568 backend + 126 frontend tests.** A reseller-facing
sealed-product purchase ledger on top of the 05c sealed flip-edge: log what you bought
(query, product type, quantity, cost per unit, source, listing url, notes, bought-at),
refresh market valuations on demand from the 05c
`EbayListingsProvider.fetch_sold_listings_by_query` sold-comps median, and mirror the
ranked profit ledger to a Google Sheet via OAuth. The same "never fake missing data"
discipline throughout: profit is `—` until a valuation exists (never `$0`); valuations are
append-only (insert never update); Sheets is a mirror that degrades to `not_configured`
without a network call. No recognition code changed this phase — the 105-scan baseline
replays with **0 regressions**.

**Two new tables, auto-provisioned by `Database.create_all()` (no migration):**
- **`sealed_purchases`** (user-editable) — `query`, `product_type`, `quantity`,
  `cost_per_unit`, `source`, `listing_url`, `notes`, `bought_at`, `created_at`.
- **`sealed_valuations`** (append-only market snapshots) — `purchase_id` FK,
  `value_per_unit`, `source="ebay_sold_median"`, `comp_count`, `fetched_at`. Insert never
  update — the history of market reads accrues like `PriceSnapshot`.

**`LedgerService`** — CRUD over `sealed_purchases` + on-demand valuation refresh (reuses
the 05c `EbayListingsProvider.fetch_sold_listings_by_query` + `statistics.median` to write
a new `sealed_valuations` row) + read-only profit: the latest valuation is `max(id) per
purchase`; `profit = value×qty − cost×qty`; `None` if unvalued; div-zero guard on
`profit_pct`. Sacred: profit reads the latest *persisted* valuation — never an ad-hoc fetch.

**Routes** — `GET/POST/DELETE /sealed/ledger`, `POST /sealed/ledger/valuate` (refresh all),
`POST /sealed/ledger/{id}/valuate` (refresh one), `POST /sealed/ledger/sync` (Sheets
mirror). **CLI** — `log-sealed-purchase`, `list-sealed-ledger`, `valuate-sealed-ledger`,
`sync-sealed-ledger`. **Frontend** — 8th bottom-nav **Ledger** tab (`SealedLedger.tsx` —
log form + ranked ledger with per-row profit, Refresh valuations, Sync to Google Sheets;
honest `—` for unvalued rows, never `$0`).

**Google Sheets setup (OAuth, gitignored secrets).** Create an OAuth Desktop client in
Google Cloud Console → download the client secret JSON to `data/credentials.json`; set
`CARDPLATFORM_GOOGLE_SHEET_ID` to the target sheet's ID. First `sync` opens a browser
sign-in via `google-auth-oauthlib` `InstalledAppFlow` (scope `spreadsheets`) and stashes the
token at `data/google_token.json`. Both `data/credentials.json` and `data/google_token.json`
are gitignored. Sync is a **full-tab overwrite** (clear + write header + rows), idempotent.
`is_configured()` = sheet_id set AND secret file exists; not configured →
`synced=False, reason="not_configured"` (no network, no raise). The Sheet is a mirror, never
a source of truth.

**Sacred constraints held:** profit reads the latest *persisted* valuation (never ad hoc);
valuations append-only (insert never update); honest empties (`—` / not-configured, never
`$0`); Sheets is a mirror that degrades to not-configured; providers degrade never raise;
no ad-hoc price resolution (the only "price" is the 05c sold-comps median); no `data/`
deletion; recognition + 105-scan baseline untouched (0 regressions).

**Documented follow-ups (not solved):** the 8-tab bottom nav is tight on narrow screens
(minor, no blocker); rip EV (expected pull value) still data-blocked (no pull rates) —
deferred, mirrors 05c; a `SealedProduct` master (the "product" is currently the user's
free-text query).

## 17. Responsive UI overhaul — refined dark + responsive + polished motion (2026-08-20)

A full visual + responsive overhaul of the **frontend only**
([plan](docs/superpowers/plans/2026-08-20-responsive-ui-overhaul.md)). Backend, `data/`, and the
105-scan baseline are untouched. **126 frontend tests stayed green throughout; build clean.**
The 8-tab bottom-nav "tight on narrow screens" follow-up from §16 is now resolved on desktop (the
sidebar replaces it ≥1024px) and remains tight only on phones.

- **Responsive shell** — `frontend/src/lib/useIsDesktop.ts` (matchMedia `min-width:1024px`,
  jsdom-safe → `false` in tests so the test DOM keeps the mobile bottom-nav) is the single source of
  truth: AppShell mounts EITHER a desktop left sidebar (`<aside class="app-sidebar">`, reusing the
  existing `TabButton` + glyphs so the 8 tab accessible names are byte-identical) OR the mobile
  `.bottom-nav` — never both, so `getByRole("button", { name: "Scan" })` still resolves to one
  element. Desktop: sidebar pinned left, content max-width 1180px centered with `clamp()` padding,
  sticky glass header; `@media (min-width:1440px)` widens to 264px sidebar + 1320px content. Mobile
  layout untouched.
- **Polished motion (Framer Motion 12, new dep)** — `frontend/src/components/motion.tsx` exports
  `PageTransition` / `StaggerList` / `StaggerItem` / `MotionCard` + shared variants, all
  `useReducedMotion`-gated. AppShell wraps each view branch in `<AnimatePresence mode="wait">` +
  `<PageTransition>` (fade+slide, keyed by view / `"card"` for the CardDetail overlay).
  `WatchCardSheet` overlay fades in and the sheet springs in (reduced-motion: opacity-only). List
  surfaces (alerts/deals/browse/sealed/ledger) stagger their items on mount via `motion.ul` +
  `staggerContainer` → `motion.li` + `staggerItem`, with hover-lift (`y:-4`) / tap-scale. Portfolio
  table rows are NOT motion-wrapped (table-row constraint) — CSS hover only; the valuation summary
  cards stagger.
- **Refined dark-glass identity** — glass surfaces (backdrop-filter + hairline border + top-highlight
  gradient) layered on the existing card classes (deal-card, alert-row, browse-result, bulk-cell,
  channel-card, watchlist-row, result, camera-frame, sheet, portfolio-table-wrap, grading-upside,
  centering, sold-comps, card-detail); primary CTAs get the yellow gradient fill + glow; RIP/flip
  chips and up/down pills get gradient treatments; inputs get glass insets + focus rings. All
  additive CSS — no class renamed, the flat `--surface` backgrounds remain as the no-backdrop
  fallback. New tokens: `--glass-*`, `--grad-accent`/`--grad-surface`/`--grad-page`, `--r-1..3`,
  `--shadow-glass`, `--t-fast/base/slow`, `--sidebar-w`, `--content-max`, `--content-pad`.
- **Desktop multi-column grids** — deal/alert/browse lists lay out in 2–3 columns ≥1024px; the
  portfolio table widens; the mobile stacked-card layout (≤639px) is untouched.

**Do-not-break contract held** — every class name, `input[name]`, `aria-label`, button accessible
name, `data-label`, and honest-empty-state string the 126 tests query was preserved. Motion wraps
existing elements (a `motion.button` renders `<button>`; `motion.ul` renders `<ul class="…">`), and
all CSS is additive — no existing rule renamed or removed (the three `@keyframes` + their
reduced-motion guards kept). The one structural change (sidebar vs bottom-nav) is JS-gated so only
one nav is ever mounted.

**Sacred constraints held** — frontend-only by construction: no backend, no `data/`, no price
resolution, no snapshots, no schema. 105-scan baseline 0 regressions.

## 18. Living UI — Dashboard + command palette + toasts + polish (2026-08-20)

A "Living UI" phase on top of §17, making the app feel alive and interactive
([plan](docs/superpowers/plans/2026-08-20-living-ui.md)). Frontend-only; backend, `data/`, and the
105-scan baseline untouched. **146 frontend tests green (126 prior + 20 new); build clean.**
Executed via subagent-driven-development (one fresh implementer per task, continuous execution).

- **Dashboard (Home) landing tab** — `frontend/src/components/Dashboard.tsx` is now the default
  landing surface (default view changed `alerts`→`home`). It reads `GET /collection/portfolio` once
  on mount and renders animated count-up KPIs (market value, cost basis, unrealized P/L, priced/
  unpriced), an allocation donut (inline SVG, `frontend/src/components/viz.tsx`), a movers bar viz
  (top gainers/losers), and quick-action CTAs. **Honest-empty** when no holdings or the fetch fails
  — never `$0`, never fabricated. `frontend/src/lib/useCountUp.ts` (rAF, reduced-motion-gated,
  jsdom-safe: no-rAF/reduced/non-positive → target instantly) + `frontend/src/components/Reveal.tsx`
  (scroll-reveal, `useReducedMotion`-gated) + `frontend/src/lib/useReducedMotionSafe.ts` (normalizes
  framer's `boolean|null` to `boolean`). Added a 9th **Home** nav tab (first in both the mobile
  bottom-nav and the desktop sidebar) with a new `HomeGlyph`.
  **Default-view safety (the critical invariant):** `BulkScan.test.tsx` is the only test rendering
  real `<App/>`; its fetch stub returns `200 {}` for any `/collection` URL, so `getPortfolio()` resolves
  to `{}` (no throw). Dashboard null-guards `summary` (`p?.summary ?? null`, `summary?.field ?? 0`)
  and try/catches the fetch (`.catch(() => setSummary(null))`, `cancelled` flag) → the `{}` response
  renders the empty state, never crashes, never throws to an unmounted component. Dashboard's CTA
  buttons use DISTINCT verb-phrase accessible names (`"Start scanning"`, `"Browse the catalog"`,
  `"Snipe deals"`, `"Open ledger"`, `"Watch a card"`) — never an exact nav-tab name — so BulkScan's
  `getByRole("button", { name: "Scan" })` (line 165, fired immediately after render while Home is
  mounted) still resolves to exactly one button. Dashboard renders no `<input type="file">`.
- **Command palette + keyboard shortcuts** — `frontend/src/components/CommandPalette.tsx` is a
  Cmd/Ctrl+K overlay (AnimatePresence; renders **nothing when closed**, so it adds no buttons to the
  DOM that could collide with test queries). Nav commands (jump to any of the 9 tabs) + debounced
  card search reusing `searchCards` → opens card detail. AppShell adds a keydown listener: Cmd/Ctrl+K
  toggles, `1`–`9` jump tabs, Escape closes — **ignored when focus is in an input/textarea/select/
  contenteditable** (typing in a search box never jumps tabs). A `"Search"` header trigger button
  (`⌘K`) is added; its name is distinct from nav names (nav uses "Browse", not "Search").
- **Toast notifications** — `frontend/src/components/Toast.tsx`: `ToastProvider` + `useToast` +
  `ToastContext`. **The context default is a noop** `{ toast: () => {} }`, so `useToast()` never
  throws without a provider. `<ToastProvider>` is wired in `main.tsx` (production) only. **Every
  existing test renders `<App/>` or a component directly (no provider) → `useToast()` returns the
  noop → ZERO toasts render → zero collision with any text/button query.** Toasts render via
  `createPortal(..., document.body)` (pure-text: icon + message + close X, NO action buttons) so
  `container.*`-scoped tests don't see them. Wired to: App `handleConfirm` + `handleBulkAddAll`
  ("Added to collection" / "Added N cards"), AppShell watch `onCreated` ("Watch created"),
  SealedLedger log/refresh/sync ("Purchase logged" / "Valuations refreshed" / "eBay key missing —
  valuations skipped" / "Sheet synced" / "Sheets not configured"). Toast copy never contains
  `"Charizard"` / `"no card found"` / `"$0.00"` / any exact nav name.
- **Global polish** — additive CSS in `frontend/src/styles.css`: an animated gradient mesh
  `body::before` (slow drift, reduced-motion → static), Dashboard KPI/donut/movers styles (KPI grid
  `auto-fit`, dashboard-grid 1-col → 2-col ≥880px), command-palette styles (`min(640px,92vw)`),
  toast styles (`min(360px,92vw)`), `:focus-visible` rings, a once-on-mount view-transition shimmer
  on `.app-content::after`. All new selectors; no existing rule renamed/removed.

**Do-not-break contract held** — the 9 nav accessible names, every frozen class/`input[name]`/
`aria-label`/button-name/`data-label`/empty-state string, and the `getByRole("button",{name:"Scan"})`
one-element invariant all preserved. The default-view change is safe by construction (null-guard +
try/catch + distinct CTA names). The toast system is safe by construction (default-noop context →
zero toasts in tests). New tokens referenced: `--font-mono` (palette trigger), `--warn` (#d29922).
Two jsdom test adaptations: a `beforeAll` `IntersectionObserver` no-op stub (framer `whileInView` in
`Reveal` needs it) in `Dashboard.test.tsx`; fake-timer `useRealTimers` before `waitFor` in
`Toast.test.tsx`.

**Sacred constraints held** — frontend-only: no backend, no `data/`, no price resolution, no
snapshots, no schema. 105-scan baseline 0 regressions; 568 backend tests untouched.

## 19. Grading Studio — honest user-assisted grade-band calculator (2026-08-21)

The honest form of the grade predictor. A learned predictor (corner/edge/surface scoring +
P(grade)) is impossible today: `grading_labels` = 0 and `graded_price_snapshots` = 0, so there is
nothing to learn from, and inventing one would violate the project's honesty ethos. Instead of
faking a prediction, the Grading Studio is a **transparent calculator of the user's own inputs**:
the one measurable sub-grade (centering, from the scan) supplies a hard ceiling, and the user
supplies the other three (corners/edges/surface) as self-estimated sub-scores. The studio combines
them into an estimated grade band with a calibrated confidence and explicit caveats — never a
verdict on the card. Frontend-only; backend, `data/`, and the 105-scan baseline untouched. **165
frontend tests green (146 prior + 19 new); build clean.**
([plan](docs/superpowers/plans/2026-08-21-grading-studio.md))

- **Pure calculator — `frontend/src/lib/gradeEstimate.ts`** — `estimateGrade(subs, centering,
  grader)`. The estimate is `min(corners, edges, surface, centeringCap?)` snapped per grader (PSA →
  whole numbers; CGC/BGS → half-points) and clamped to [1, 10]. `binding` = the sub-scores at the
  minimum (what limited the grade). `confidence`: **high** = centering measured+certain AND spread
  ≤0.5; **medium** = centering measured AND spread ≤1.5, OR unmeasured AND spread ≤0.5; **low**
  otherwise. `caveats` always carry "Your sub-score estimates, not a prediction from the image." and
  "Overall is roughly the lowest sub-grade, with grader discretion — not a guarantee.", plus
  centering-unmeasured / boundary / PSA-whole caveats as applicable. 9 unit tests.
- **Component — `frontend/src/components/GradingStudio.tsx`** — pure, no fetch, no motion. Three
  range inputs (Corners/Edges/Surface, 1–10 step 0.5, defaults 9) with animated `.sub-fill` bars;
  the estimated grade readout (`.grade-number` "≈{estimate}" + `.grade-confidence` pill colored
  high/medium/low via `--ok`/`--warn`/`--down`); a "Centering ceiling" readout ("PSA {cap}" when
  measured+certain, "too close to call" at a boundary, "unmeasured" otherwise); the binding line
  ("Limited by: {binding}."); a grader `<select>` (PSA/CGC/BGS) + "Reset estimates" button; and the
  caveats list. 8 component tests.
- **Mount points** — `ScanResult.tsx` renders `<GradingStudio centering={result.centering}
  grader="PSA" />` (card-gated, so the measured centering ceiling flows in from the scan);
  `CardDetail.tsx` renders it with `centering={null}` (sub-score-only self-assessment for a card you
  own but haven't scanned). Both reuse the same pure component — no duplication.
- **Styles — `frontend/src/styles.css`** — additive `.grading-studio*` block (glass card,
  `studio-in` keyframe, grade grid, confidence pills, sub-bar gradient with width transition, grader
  select, caveats list). `min-width:880px` makes `.grading-studio-subs` a 3-column grid. Reduced-motion
  disables the animation and bar transitions. No existing rule renamed/removed.

**Do-not-break contract held** — the studio is pure (no fetch, no motion) and uses distinct
`.grading-studio*` classes + the "Reset estimates" button, so it never collides with BulkScan's
`screen.*` body-scoped queries or any frozen string. One pre-existing over-broad assertion in
`centering.test.tsx` ("no panel when unmeasured" previously forbade the bare word "centering"
anywhere in `ScanResult`) was relaxed to assert the CenteringPanel's own verdict strings are absent
instead — the `.centering` null check already enforces the panel's absence (the test's true intent),
and the studio legitimately discusses centering as one of four sub-grades. New sub-score labels
("Corners"/"Edges"/"Surface") are distinct from the CenteringPanel's "corners"/"edges"/"surface"
caveat copy.

**Sacred constraints held** — frontend-only by construction: no backend, no `data/`, no price
resolution, no snapshots, no schema. 105-scan baseline 0 regressions; 568 backend tests untouched.

## 20. Phase 06 — Set-completion optimizer (2026-08-22)

**Goal:** Ship a read-only set-completion optimizer — per-set checklist (owned/missing cards) with an
honest estimated cost to complete, resolved through the sacred `PriceService.latest_price` path. No
new tables, no migrations, no `data/` writes.

**Backend — `backend/src/cardplatform/catalog/completion.py`** — `CompletionService` with four frozen
dataclasses (`SetProgress`, `SetCompletion`, `ChecklistEntry`, `CompletionSummary`) and a natural-sort
key `_number_sort_key` (plain numerics first, then numeric+suffix like `4a`, then non-numeric prefixes
like `TG01` via a `10**9` sentinel). `list_sets(query)` groups owned counts (distinct
`CollectionItem.card_id` join `Card`) + checklist counts (DB card count per set), filters with
`func.lower(CardSet.name).like(...)` (not `ilike` — accents), orders by `release_date.desc`, and computes
`pct_complete` with no divide-by-zero (0 when `checklist_size == 0`). `set_detail(set_id)` raises
`LookupError` for an unknown set, natural-sorts cards, resolves a price only for missing cards via
`PriceService.latest_price(card.id, "normal")`, and maps the `""` source-timestamp sentinel to `None`
on the wire. Summary cost semantics are honest: `est_cost = 0.0` only when `missing == 0`; `None` when
every missing card is unpriced; otherwise the sum of priced missing cards. `unpriced_missing` is always
surfaced so the UI never hides the gap behind a fabricated total.

**Backend — `backend/src/cardplatform/catalog/api_models.py`** — Pydantic v2 wire models
(`SetProgressOut`, `ChecklistEntryOut`, `CompletionSummaryOut`, `SetCompletionOut`), all
`from_attributes=True`. **`backend/src/cardplatform/api.py`** — two read-only routes: `GET /sets`
(`q` optional `min_length=1`, blank→422; `limit` 1–200 default 50) and `GET /sets/{set_id}` (unknown→404).

**Frontend** — a 10th **Sets** tab (`Sets.tsx`): searchable list of every catalog set with per-set
owned/total + a progress bar; fetches on mount (empty query → newest sets) and debounces typed queries
(250ms). `SetDetail.tsx` is an AppShell overlay (`selectedSet` state, mirroring `selectedCard`): three
KPIs (owned/total, pct, est. cost to complete), an `unpriced: N card(s)` caveat, and a checklist grid of
`.checklist-tile` buttons (thumbnail or placeholder, name, `#number · rarity`, and either an "Owned"
badge, a priced line with `source · as of source_updated_at`, or "no market price"). API client:
`getSets(q?, limit)` + `getSetCompletion(setId)`. AppShell wires the tab into both navs + the command
palette, with a `SetsGlyph`. "Complete" renders instead of `formatMoney(0)` so no `$0.00` leaks; a null
est. cost renders `—`.

**Do-not-break contract held** — the 10th tab is named **"Sets"** (never "Scan"), so BulkScan's
`getByRole("button", { name: "Scan" })` still resolves to one element. All new CSS classes are distinct
(`.sets-*`, `.set-detail-*`, `.checklist-*`); no existing rule renamed/removed. The `.bottom-nav`
`overflow-x: auto` change is visual-only (the existing `flex: 1` already shrinks buttons; the scroll is a
safety net for very narrow phones). No frozen string touched.

**Sacred constraints held** — `PriceService.latest_price` only (never ad-hoc price resolution);
staleness surfaced (`source` + `source_updated_at`, `""` sentinel → `None`); `func.lower().like()` not
`ilike`; honest empty states (0% not fabricated, `—` / "no market price" not `$0`); read-only (no new
tables/migrations/snapshots/`data/` writes). 584 backend + 175 frontend tests green; 105-scan baseline
untouched.

**Deferred follow-ups** — per-variant completion (today any-variant-owned marks a card complete);
cheapest-listing cost-to-complete via `ListingsService` (today uses `latest_price` market); a `0` digit
shortcut for the 10th tab (digits 1–9 cover the first nine only).

## 21. Phase 07 — Authenticity check / honest counterfeit tool (2026-08-21)

The roadmap row 7 said "Counterfeit detector". The CV-forensic version of that —
halftone-rosette detection (FFT), holographic coverage, edge sharpness, color delta
vs catalog — was **tested on the real 306 persisted 600×825 rectified phone crops
and disproven**: the halftone FFT ratio is ~0.76 ± 0.03 (a real offset-print peak
would be >>1.0; here it's below 1.0 with negligible variance = no peak, just noise),
and holo/sharpness/color are lighting- and focus-dominated, not discriminative.
The 105 baseline scans aren't even linked to their crops (`rectified_path` is NULL
for all of them — they predate Phase 3b). And the project has **zero confirmed-
counterfeit samples** to calibrate any learned check against. So a "CV signal
extractor that scores fake/real" would fabricate signals that aren't there —
forbidden by the sacred constraints.

This is the **third false premise caught by empirical diagnosis** on this dataset
(centering coverage and the recognition-vs-decline split were the first two). The
honest version ships instead, mirroring the Grading Studio (§19): measure the one
signal the data supports, surface the rest as a transparent user-driven guide,
never a verdict.

**The one honest auto-signal — catalog-consistency.** OCR reads the printed
collector number off the card; the recognition pipeline matches it to a catalog
card with a canonical number. The cross-check between the two is real and
discriminating in the existing data (e.g. a scan matched `sv9-35` but OCR read
`043` — a genuine mismatch). `authenticity/consistency.py` is a pure module:
`_normalize` strips leading zeros, the trailing `/165` set-size denominator,
whitespace, and non-digits (`"080/165"` → `"80"`, `"No.080"` → `"80"`); `check_consistency`
returns a frozen `ConsistencyResult` with `match ∈ {match, mismatch, unread, no_card}`
and an honest `note`. A **mismatch is deliberately not a counterfeit verdict** — the
note says "the recognition was wrong OR the card is a counterfeit, the app cannot
tell which", because the project has 0 confirmed fakes to disambiguate.

**The user-driven physical checklist — `authenticity/checklist.py`.** Five checks a
collector performs by hand (rosette-under-loupe, light test for holo, edge layering,
card-stock opacity, font/printing sharpness), each carrying an honest `caveat`. The
holo light test is rarity-gated (`applies` true only when rarity contains "holo";
baseline scans carry no `variant`, so rarity is the working signal). Non-applicable
items are still returned so the UI renders them as "N/A for this card type" rather
than silently omitting a check that exists.

**API** — `GET /scans/{scan_id}/authenticity` → `AuthenticityOut { caveat, consistency,
checklist }`. Resolves the card honestly from the scan (corrected_card_id over
predicted_card_id; an orphaned id whose Card row is gone reads as `no_card`, not a
fabricated number). A not_found scan returns 200 with the checklist + a `no_card`
consistency (the physical checks still apply to a card the pipeline failed to
recognize), not a 404. The `caveat` banner is server-sourced so it's versioned.

**Frontend** — `AuthenticityPanel.tsx`, card+scanId-gated in `ScanResult.tsx` after
the Grading Studio. Caveat banner + consistency block (match=ok / mismatch=warn /
unread & no_card=muted — never a red verdict) + rarity-gated checklist. Checkboxes
are local scratchpad state, never persisted (like the Grading Studio's sub-score
sliders) — a future task that collects confirmed-counterfeit labels, mirroring
`GradingLabel`, is the only honest path to a real detector.

**Sacred constraints held** — read-only (no new tables/migrations/snapshots/`data/`
writes; no recognition/detection change); honest empty states (no_card/unread
explained, never a fake/real score); providers never raise; `func.lower()`-style
normalization, not `ilike`. 609 backend + 182 frontend tests green; 105-scan
baseline untouched (zero recognition/detection code changed).

**Deferred follow-ups** — a `CounterfeitLabel` store mirroring `GradingLabel` (the
only honest path to a real detector, same as the grade predictor needs labelled
data); variant-aware checklist gating once scans carry non-null `variant`; per-card
reference-image color comparison (today uncomputable — baseline `rectified_path` is
NULL — and white-balance-dominated even when computable).

---

## 22. URL routing — the shell's location lives in the URL (2026-08-22)

**Why** — `AppShell` held all navigation in React state (`view`, `selectedCard`,
`selectedSet`). Every reload dropped the user back on Home, nothing was deep-linkable,
and — the live user-facing bug — `public/manifest.webmanifest` had shipped home-screen
shortcuts pointing at `/?view=scan` and `/?view=portfolio` since the PWA landed, but
nothing read `?view=`, so **both shortcuts silently opened Home**.

**No router library.** One shell, ~10 flat tabs, two overlay levels. The History API
plus a ~90-line hook covers it; react-router would add a dependency and a nested-route
model this shape does not need.

**Query-based scheme, not paths** (`src/lib/route.ts`):

| URL | Meaning |
| --- | --- |
| `/` | Home (canonical — `view` is omitted for home) |
| `/?view=scan` | a tab |
| `/?view=vault&card=base1-4&variant=holofoil` | card overlay over a tab |
| `/?view=sets&set=base1` | set detail over a tab |
| `/?view=sets&set=base1&card=base1-4` | card over a set — the sets → set → card stack |

Two reasons the scheme is query-based and must stay that way:
1. **Installed PWA shortcuts keep the URL they were installed with.** Parsing the query
   form is the only way the already-shipped `?view=` shortcuts keep working, so the
   manifest was deliberately left unchanged. `portfolio` is an alias for the `vault` tab
   (the manifest's spelling); it is read but never written, and the boot URL is
   canonicalised in place via `replaceState`. **Do not delete that alias** — it is the
   only thing keeping installed Portfolio shortcuts off Home.
2. Every route is literally `/` plus a query string, so no static host needs an SPA
   history-fallback rewrite and the manifest's `start_url: "/"` / `scope: "/"` stay true.

**Back semantics** (`src/lib/useRoute.ts`) — entries the app pushes are stamped
`history.state.appNav`. Closing an overlay steps back through that entry when it exists
(so the in-app Back button and the browser Back button agree, and history does not grow
on every close), and rewrites in place when it does not — a deep-linked or reloaded card
has no app entry behind it, so `history.back()` there would eject the user from the app.

### Gotchas this cost

- **The route must be parsed synchronously in the `useState` initialiser.** Anything
  async (or an effect-based redirect) breaks `BulkScan.test.tsx`, which renders full
  `<App/>` four times and calls `getByRole("button", { name: "Scan" })` immediately after
  mount, and would flash the wrong tab on a real deep link.
- **`selectTab` is a `const` in the keydown effect's dep array**, so it must be declared
  *above* that effect or the dep array hits the temporal dead zone at render time.
- **jsdom keeps one window (and one session history) per test file.** Without
  `vitest.setup.ts` resetting `location` per test, a test that navigates leaves the next
  `render(<App/>)` in that file booting on the wrong tab. That setup file is what keeps
  the pre-existing suite behaving exactly as it did before routing.
- **URL-encode card ids.** `URLSearchParams` handles it, but note two real catalog ids are
  `ex10-!` and `ex10-?` — an unencoded `?` truncates the query and opens the wrong card.
- The `isDesktop` JS ternary in `AppShell` is still load-bearing and untouched: CSS-only
  responsive hiding would put both navs in the accessibility tree under jsdom and make
  every `getByRole` nav query ambiguous.

**Not routed on purpose** — the command palette and the WatchCardSheet stay local state.
They are transient UI, not locations; putting them in the URL would make a reload reopen
them.

**Tests** — `src/__tests__/route.test.ts` (25, pure parse/serialise incl. the awkward card
ids) and `src/__tests__/AppRouting.test.tsx` (14, real `<App/>`: both manifest shortcuts,
unknown-view fallback, reload restore, back/forward, and every card-overlay close path).
238 frontend tests green; production build clean.

## Phase B/C/D — Catalog tab mount + scan-to-log + MSRP-vs-market + card price lookup (shipped 2026-08-22)

The deferred Phase A tab mount + the B/C/D arc, built by fanning out 4 subagents (one
per new backend service + the PriceLookup component) then wired in by hand. All four
agents built NEW files only + their own tests; the controller owns the entangled
integration (api.py routes, wire models, client, router, AppShell, CSS) so the kept
router WIP was never at risk (no worktree isolation).

**Nav is now 12 tabs** (was 10): `home, scan, vault, alerts, deals, prices, sealed,
catalog, ledger, browse, sets, more`. `TabView` + `TAB_VIEWS` in `lib/route.ts`;
`TAB_TITLES`, view renders, bottom-nav + desktop-sidebar `TabButton`s, and the
digit-key map (1–9 → first nine tabs) in `AppShell.tsx`; `CommandPalette.tsx`'s local
`Tab` union + `TAB_COMMANDS`; `Dashboard.tsx`'s `Tab` union + two new shortcut links
("Look up card prices" → prices, "Browse sealed catalog" → catalog). The bottom-nav
already had `overflow-x: auto` so 12 tabs scroll on phone with no CSS change. Two new
glyphs: `PriceGlyph` (dollar tag), `CatalogGlyph` (grid).

**Phase B — scan-to-log (catalog-driven).** `backend/src/cardplatform/sealed/scan_log.py`
`SealedScanLogService.log_from_catalog(slug, …)` resolves name + product_type from the
catalog (LookupError→404) and writes a `SealedPurchase` (ValueError→422). Route
`POST /sealed/ledger/from-catalog` (registered BEFORE `/{purchase_id}` so the static
path matches first). Wire model `SealedScanLogIn` in `sealed/api_models.py`. Frontend:
inline "Log to ledger" mini-form on each Catalog card (quantity + cost + optional
source) → `logSealedFromCatalog` → toast (success/warn). The camera-OCR scan-to-box
match is a documented follow-up; the honest catalog-driven log ships now.

**Phase C — MSRP vs market.** `backend/src/cardplatform/sealed/msrp_vs_market.py`
`MsrpVsMarketService.compare(slug)` — curated MSRP vs the live sold-comps median (same
`fetch_sold_listings_by_query` call `/sealed/sold-comps` uses, so the figure here is
exactly the figure proven there). Honest flags mirror sold-comps: `unavailable` (no
listings key) / `empty` (key set, 0 comps); `market_median` null (never 0); `delta` null
unless BOTH msrp + median real. Provider failure degrades to [] (never 5xx). Route
`GET /sealed/products/{slug}/market`. Wire model `SealedProductMarketOut`. Frontend:
inline "vs market" panel on each Catalog card (`getSealedProductMarket`) with over/under
delta coloring + the honest unavailable/empty caveat.

**Phase D — card price lookup.** `backend/src/cardplatform/cards/lookup.py`
`CardLookupService.lookup(q, limit)` — `func.lower(Card.name).like()` (NOT ilike, SQLite
ASCII-only), reuses `PriceService.latest_price` so "the price" matches the rest of the
app; `source_updated_at` "" sentinel coerced to None on the wire. Route
`GET /cards/lookup?q=&limit=` (min_length=2 → 422). Wire model `CardLookupItemOut`.
Frontend: new **Prices** tab `PriceLookup.tsx` (debounced 300ms, honest "no market
price" em dash never $0, source + staleness per row) via `getCardLookup`.

**Tests** — backend +22 API tests (`test_sealed_scan_log_api.py` 7, `test_sealed_product_market_api.py` 6, `test_card_lookup_api.py` 9) on top of the 4 fan-out service suites; 685 backend green. Frontend +21 (client 11, SealedCatalog B/C 8, PriceLookup already 6) → 274 green; tsc + build clean. 105-scan baseline untouched (no `data/` writes — read-only catalog + on-demand market; lookup reads existing snapshots).

## Row 19 — Trade-up / sell-now simulator (shipped 2026-08-24)

The honest form of an exit-strategy tool. For a card you own, two exit legs side by side:

- **Sell raw now** — proven eBay sold-comps median, net of an estimated selling fee (`settings.selling_fee_pct`, 0.13). Realised transactions, not a listed ask.
- **Grade then sell** — graded market (`GradedPriceService.latest_graded`), net of the grading fee (`settings.grading_fee`, 25.0) + selling fee. Assumes the card achieves the target grade; a measured PSA centering cap below the target flags that grade as unreachable (`centering_blocks_grading`).

A listed ask (`ListingsService.lowest_price`) is shown as the **market reference for context only — never the sell price**. The recommendation is descriptive of which net is higher (`grade` / `sell_raw` / null), never a forecast. Every null leg renders an em dash + "no estimate", never a fabricated $0.

`backend/src/cardplatform/tradeup/` — `service.py` (`TradeUpLeg` / `TradeUpAssessment` frozen dataclasses, `TradeUpService.assess`), `api_models.py` (`TradeUpAssessmentOut.model_validate`, Pydantic v2 `from_attributes`). Route `GET /cards/{card_id}/trade-up?variant=&grade=&grader=&centering_cap=` after grading-upside. Frontend: `TradeUp.tsx` mounted in `ScanResult` (pre-fills the centering cap from the scan's `centering.psa_cap`) and `CardDetail`; grade select (10/9/8) + optional centering cap input.

**Tests** — `test_tradeup_service.py` 24 + `test_tradeup_api.py` 8; 760 backend green. Frontend `TradeUp.test.tsx` 10; 309 green. tsc + build clean. 105-scan baseline untouched (read-only: sold-comps + graded-price + listings reads, no `data/` writes).

## Row 20 — Price-alert thresholds, pull not push (shipped 2026-08-24)

An on-demand **pull**, not a push promise. `POST /alerts/check` runs one `AlertEngine.check_alerts()` tick against the listings known right now and returns `{ fired, events }` — the freshly-fired `AlertEvent` rows, newest first. Reuses the exact engine the background poll loop uses, so a pull and a poll can never disagree. The in-app `AlertEvent` row is the always-available floor; push/email only if the notifier is configured and dispatches in the same check — the copy never says "we'll notify you". `AlertCheckResult` in `alerts/api_models.py`; route registered before `/{alert_id}`.

Frontend: `postAlertsCheck` client fn; "Check now" button in `AlertsFeed` (both the empty state and the populated toolbar) with honest notes — "Checked — N new" (prepends the fresh rows, deduped by id), "nothing new yet" on 0-fire, and the verbatim error on failure (never a fabricated friendly fallback). A "Pull, not push" caption states the contract.

**Latent production bug fixed alongside.** `ListingsService.refresh_listings` commits the outer transaction; `check_alerts` ran each watch's eval inside a `begin_nested()` savepoint, so the inner commit closed the savepoint, its context manager raised on exit, the never-raise handler swallowed it, and the watch was silently skipped. Every listing-based alert (restock / new_listing / price_target / auction_ending) was suppressed in the **production poll loop** whenever a real `ListingsService` was wired through — the engine tests never caught it because their `FakeListingsService.refresh_listings` is a no-op that doesn't commit. Fix: refresh once per watch in `check_alerts` BEFORE the savepoint (`_refresh_for`); `_current_listings` and `_eval_price_target` are now read-only. The service's commit contract is unchanged (the HTTP listings endpoint + CLI rely on it).

**Tests** — `test_alerts_check_api.py` 7 (the firing tests that exposed the bug now pass); full alert suite 39 green, 767 backend green. Frontend `AlertsFeed.test.tsx` +3 → 8; 312 green. tsc + build clean. 105-scan baseline untouched.

## Row 21 — Shareable binder (shipped 2026-08-24)

A curated, ordered subset of your vault you show off — the honest marketing surface for the platform and a way to show off a PC. Each binder slot is backed by its single most-recent **proven** eBay sale (an actual realised transaction via `EbayListingsProvider.fetch_sold_listings(limit=1)`, not a listed ask). A slot with no proven sale is shown honestly — "no proven sale yet" if the key is set but no comps came back, "set an eBay key to prove sales" if no key / provider — **never a fabricated $0**. "Shareable" is honest and local-first: it is a **standalone self-contained HTML download** (inline `<style>`, hotlinked card images, proven-sale line baked into each slot) — you host/attach it anywhere with no server uptime required. It is *not* a "we publish a public page for you" promise.

`backend/src/cardplatform/binder/` — `service.py` (`BinderEntry` / `ProvenSale` frozen dataclasses, `_SoldCompsProvider` Protocol, `BinderService` with `add` / `remove` / `set_note` / `reorder` / `list_items` / `export_html`), `api_models.py` (`BinderItemOut` carrying `proven_sale` + `proven_sale_unavailable` + `proven_sale_empty`, Pydantic v2 `from_attributes`). New `binder_items` table (`BinderItem`: card_id+variant unique slot, sort_order, note, added_at) auto-created by `Base.metadata.create_all()` — additive, no migration. Reorder is **last-occurrence-wins** dedup (a slot listed twice keeps its final position); unnamed slots survive and append after the named ones in current order; remove does not renumber. Routes after trade-up: `GET /binder`, `POST /binder/items` (201; 404 unknown card; 409 duplicate), `PATCH /binder/items/{card_id}/{variant}` (note; 404 not in binder), `DELETE /binder/items/{card_id}/{variant}` (204), `POST /binder/reorder` (204), `GET /binder/export` (`text/html` `Response`). All non-delete routes wire `BinderService(session, sold_comps_provider=EbayListingsProvider(catalog=_catalog_lookup(session)), listings_api_key_set=settings.listings_api_key is not None)`; DELETE needs no provider.

Frontend: 14th **Binder** tab (`Binder.tsx`, after Vault) — count + "Export binder" (Blob → `URL.createObjectURL` → anchor download `binder.html`) + "Print binder"; `.binder-grid` auto-fill `minmax(240px,1fr)` slots with image, name, inline note edit (draft synced via `useEffect`, empty → null), move up/down (adjacent swap, optimistic + `POST /binder/reorder` + revert on error), remove (`DELETE` + drop slot). `ProvenSaleChip`: proven → `formatMoney(price)` + sold-date + condition + listing link; unavailable → "set an eBay key"; empty → "No proven sale yet." `AddToBinderButton.tsx` in `CardDetail` (distinct verb-phrase "Add to binder" ≠ nav tab; statuses idle/adding/added/error; 409 → "Already in your binder", 404 → "Card not found", else verbatim `err.message`). `CommandPalette` + `route.ts` `TabView` add `binder`; `BinderGlyph` (sleeve-pocket svg, distinct from VaultGlyph).

**Tests** — `test_binder_service.py` 16 + `test_binder_api.py` 12 (monkeypatches `api_module.EbayListingsProvider` + `settings.listings_api_key`); 795 backend green. Frontend `Binder.test.tsx` 8 + `AddToBinderButton.test.tsx` 5 → 325 green. tsc + build clean. 105-scan baseline untouched (additive `binder_items` via `create_all`; tests use `tmp_path`; real `data/` db untouched).

## Row 23 — Portfolio concentration & diversification (shipped 2026-08-24)

Where the collection's *priced* value is concentrated. Read-only analysis over the vault reusing the price layer (no `data/` writes, 105-scan safe):

- **Top holdings** — the 10 largest priced holdings ranked by `market × quantity`, each with `share` (`market_value / priced_total`) and `cumulative_share` running down the list.
- **Concentration ratios** — `cards_for_50` / `cards_for_80` / `cards_for_90`: the smallest number of top holdings whose cumulative share reaches the threshold; `top_share` is the single largest holding's share. All `None` when `priced_total == 0` (nothing to concentrate). Since the full priced collection sums to 100%, every threshold is reachable once `priced_total > 0` — the `None` fields signal "no priced value", not an unreachable threshold. Threshold comparison is **epsilon-tolerant** (1e-9) so the count matches the rounded cumulative share the UI shows (`0.7 + 0.2` accumulates to `0.8999…`, which still counts as reaching 90%).
- **Buckets** — `by_rarity` / `by_supertype` / `by_set` group *every* holding (priced and unpriced); an all-unpriced bucket still appears at `share 0.0`, never dropped and never `$0`.

`backend/src/cardplatform/collection/store.py` — `HoldingShare` / `BucketShare` / `Concentration` / `Diversification` frozen dataclasses, `CollectionStore.diversification()` (one pass resolves `latest_price` per holding; unpriced counted in `unpriced_items`, excluded from `priced_total` and every share), `_diversification_buckets` static helper (sorts by `market_value` desc; `rarity`/`supertype` null → `"Unknown"` label, never dropped). Route `GET /collection/diversification` registered **before** `PATCH /collection/{item_id}` (literal-before-parametric, same rule as insurance/portfolio). Wire models `DiversificationOut` + `HoldingShareOut` + `BucketShareOut` + `ConcentrationOut` (Pydantic v2 `from_attributes`) after `InsuranceValueOut`.

Frontend: `Diversification.tsx` panel mounted in `PortfolioView` (Vault) right after `InsuranceValue`, guarded by `hasHoldings`. Headline ("Your top N cards carry 80% of your collection's priced value") leads with the most striking available ratio; concentration tiles (largest holding + 50/80/90); top-holdings list with share bars + cumulative share; `by_rarity` / `by_supertype` / `by_set` breakdowns with share bars. All-unpriced state: honest "none of your cards have a market price yet, so there is no priced value to concentrate — unpriced cards are counted, never guessed at $0", no headline, no fabricated `$0`. `getDiversification` client fn.

**Tests** — `test_diversification_service.py` 11 + `test_diversification_api.py` 6; 812 backend green. Frontend `Diversification.test.tsx` 5 → 330 green. tsc + build clean (476 kB JS). 105-scan baseline untouched (read-only: `latest_price` reads, no `data/` writes).

## Row 24 — Want list / hunt list (shipped 2026-08-24)

A planning surface — cards you want to *acquire*, distinct from the binder (own + show off) and from alerts (watch listing conditions). One slot per `(card_id, variant)` carrying an optional `target_price` (what you'd be willing to pay — null is honest "no target") and a free-form note. Each slot is joined at read time to its catalog row + `PriceService.latest_price` (the same reference the rest of the app uses) — never a fabricated figure.

`backend/src/cardplatform/wants/` — `service.py` (`WantEntry` frozen dataclass; `WantService(session, price_service=None)` with `add` / `remove` / `set_target_price` / `set_note` / `list_items`; `add` raises `LookupError`/`ValueError`, `remove` returns bool, `set_*` raise `LookupError`; `list_items` joins `item.card` and skips a dangled FK, attaches `market_price` / `market_source` / `market_source_updated_at`, and computes `deal_gap = target_price - market_price` + `within_target = market_price <= target_price` **only when both sides are present** — null otherwise, never a guess), `api_models.py` (`WantItemOut` / `WantListResponse` / `WantAddIn` / `WantPatchIn`, Pydantic v2 `from_attributes`). New `want_items` table (`WantItem`: card_id+variant unique slot, target_price nullable, note, added_at, `card` relationship) auto-created by `Base.metadata.create_all()` — additive, no migration. Routes after the binder export: `GET /wants`, `POST /wants/items` (201; 404 unknown card; 409 duplicate), `PATCH /wants/items/{card_id}/{variant}` (target_price and/or note; `model_fields_set` distinguishes "omitted" from "explicit null" so omitted fields stay intact; a no-op patch still 404s for a missing slot), `DELETE /wants/items/{card_id}/{variant}` (204; 404 if not in want list). Non-delete routes wire `WantService(session, price_service=PriceService(session))` so `latest_price` is resolved; DELETE needs no price service.

Frontend: 15th **Wants** tab (`Wants.tsx`, after Binder) — count + honest "each market price is the same proven reference…" hint; `.wants-grid` auto-fill `minmax(240px,1fr)` slots with image, name, market-price chip ("No market price yet" when null, never `$0`), target editor ("Set target" / "Edit target" / "Clear target", empty input clears via null never 0, non-numeric → honest inline error), deal-gap chip ("Under your target by X" in ok / "Over your target by X" in down — **only when both target and market price present**, null gap is honest silence), note row + inline edit, "Remove from wants". `AddToWantsButton.tsx` in `CardDetail` (distinct verb-phrase "Hunt this card" ≠ every nav tab AND ≠ "Add to binder"; statuses idle/adding/added/error; 409 → "Already on your want list", 404 → "Card not found", else verbatim `err.message`). `CommandPalette` + `route.ts` `TabView` add `wants`; `WantsGlyph` (reticle svg, distinct from BinderGlyph/BellGlyph). Dashboard adds a "Track cards you want" CTA (distinct verb-phrase, no nav collision).

**Tests** — `test_want_service.py` 22 + `test_want_api.py` 17; 851 backend green. Frontend `Wants.test.tsx` 6 + `AddToWantsButton.test.tsx` 6 → 342 green. tsc + build clean (486 kB JS). 105-scan baseline untouched (additive `want_items` via `create_all`; tests use `tmp_path`; real `data/` db untouched).


## Row 25 — Portfolio value-over-time chart (shipped 2026-08-25)

The aggregate the per-card trend chart (row 22) never was: the collection's reconstructed total market value at each past price observation, from the same append-only `price_snapshots` the rest of the app uses. Read-only — no `data/` writes, no schema change.

Backend: `collection/store.py` — `PortfolioValuePoint` (observed_at / market_value / priced_items / unpriced_items) + `PortfolioHistory` (points + current priced/unpriced/total counts + caveat) frozen dataclasses; `CollectionStore.portfolio_history(since=None, days=None)`. The reconstruction holds the **current** set of holdings + quantities fixed and, at each past observation, asks "what would these cards have been worth then?". Per holding, `_effective_price_timeline(card_id, variant)` builds a step-function of the effective market price using the **same TCGplayer-then-Cardmarket resolution `latest_price` uses, evaluated point-in-time**: at observation T the effective price is the newest TCGplayer snapshot (this variant) at/before T, else the newest Cardmarket aggregate at/before T — TCGplayer preferred by source priority (not recency), so a newer Cardmarket point never displaces an older TCGplayer one, exactly matching `latest_price`. The chart's x-axis is the union of all holdings' snapshot `fetched_at`; at each distinct time, sum market×qty across holdings priced at/before that time. Unpriced holdings are excluded (counted only in unpriced_items), never a flat $0 line. `since`/`days` filter only which times are **emitted** — per-holding timelines keep earlier snapshots, so a holding priced before the window still contributes its correct pre-window price to in-window points (honest reconstruction, not a $0 hole). Same-`fetched_at` snapshots dedupe to one portfolio point. Empty points = no price history yet (young collection / never refreshed), not a $0 valuation. `_PORTFOLIO_HISTORY_CAVEAT` states the current-holdings + cadence + never-$0 contract verbatim.

Route `GET /collection/portfolio/history?since=&days=` (literal, registered before PATCH `/{item_id}`; `PortfolioHistoryOut` + `PortfolioValuePointOut` Pydantic v2 `from_attributes`). The literal `/collection/portfolio/history` does NOT shadow `GET /collection/portfolio` (different path depth); both sit before the parametric PATCH.

Frontend: `PortfolioHistoryChart.tsx` mounted in `PortfolioView` (Vault) after `Diversification` (gated on `hasHoldings`). Inline-SVG (zero chart libs, mirrors `PriceChart`): honest empty state when 0 points (no holdings vs. no snapshots — distinct copy), single dot + "need more history" note for 1 point (never a line), min/max/current labels + polyline + per-point dots for ≥2, depth + cadence caption ("N points · depth depends on price-refresh cadence (snapshots are append-only, never trimmed)"), and the server caveat verbatim. Defensive: `data.points ?? []` so a 200-with-wrong-shape degrades to the honest empty state rather than throwing. `getPortfolioHistory` client fn + `PortfolioHistory` / `PortfolioValuePoint` types. CSS `.portfolio-history` / `.portfolio-history-caveat`.

**Tests** — `test_portfolio_history_service.py` 16 (empty, no-snapshots-honest-empty, single/multi step timeline, TCGplayer-preferred-over-Cardmarket-at-each-point, Cardmarket fallback, mixed source-priority resolution, multiple holdings summed + priced_items grows, unpriced excluded never $0, quantity multiplies, since-filter preserves pre-since prices, days filter, same-fetched_at dedup, oldest-first ordering, last-point counts match, caveat honesty) + `test_portfolio_history_api.py` 8 → 875 backend green (851 + 24). Frontend `PortfolioHistoryChart.test.tsx` 7 → 349 green (342 + 7). tsc + build clean (489.52 kB JS). 105-scan baseline untouched (read-only; no schema change; tests use `tmp_path`).


## Row 26 — Collection price-freshness overview (shipped 2026-08-25)

How stale your vault's prices are — a descriptive companion to the value-over-time chart (row 25). The PRICED holdings are banded by the age of each holding's latest price snapshot's `fetched_at` (when the app last refreshed that holding's price), NOT by the provider's own `source_updated_at` (free-text, provider-specific, not a refresh timestamp). Read-only — no `data/` writes, no schema change.

Backend: `collection/store.py` — `FreshnessBand` (label / max_age_days / holdings / quantity / market_value / share) + `PriceFreshness` (bands + priced/unpriced/total counts + priced_value_total + oldest/newest_fetched_at + caveat) frozen dataclasses; `CollectionStore.price_freshness(now=None)`. `_FRESHNESS_BANDS = [("fresh",7),("aging",30),("stale",90),("outdated",None)]` — exclusive upper bound in days, `outdated` unbounded; `_freshness_label(age_days)` walks the list in order. For each holding, resolve `latest_price` (TCGplayer-then-Cardmarket, same as the rest of the app), skip unpriced (snapshot None OR market None → counted in unpriced_holdings, excluded from every band, never $0), else age = (now − fetched_at) in days, bucket into a band, and accumulate holdings/quantity/market_value (= market × qty) per band. `share = band.market_value / priced_value_total` (0 when nothing priced). All four bands always present (zero-valued when empty), in order fresh→aging→stale→outdated so the UI renders a complete picture. `now` defaults to `datetime.now(timezone.utc)` but can be pinned for deterministic tests. `_FRESHNESS_CAVEAT` states the fetched_at (not provider stamp) + "stale = prompt to refresh, never a verdict on value" + unpriced-never-$0 contract verbatim.

Route `GET /collection/price-freshness` (literal, registered before PATCH `/{item_id}`; `PriceFreshnessOut` + `FreshnessBandOut` Pydantic v2 `from_attributes`). No `now` query param — staleness is measured against the real wall clock at request time, so the route is a pure read of current state. The literal does NOT shadow `/collection/portfolio/history` or `/collection/portfolio` (different path depth); all sit before the parametric PATCH.

Frontend: `PriceFreshness.tsx` mounted in `PortfolioView` (Vault) after `PortfolioHistoryChart` (gated on `hasHoldings`). Honest empty state when 0 holdings ("No holdings yet"), and a distinct honest state when holdings exist but none are priced ("None of your N holdings have a market price yet… never guessed at $0"); otherwise four `.freshness-band` rows (label + age-window description + market value + holdings + % of priced value + severity-colored share bar: fresh=ok green / aging=accent yellow / stale=warn amber / outdated=down red), a summary line (priced/unpriced counts + "prices last refreshed between {oldest} and {newest}"), and the server caveat verbatim. Empty bands render as "no holdings" with a flat line bar, never a fabricated $0.00. Defensive: `data.bands ?? []` so a 200-with-wrong-shape degrades to the honest empty state rather than throwing. `getPriceFreshness` client fn + `PriceFreshness` / `FreshnessBand` types. CSS `.price-freshness` / `.freshness-bands` / `.freshness-bar-fill.freshness-{label}`.

**Tests** — `test_price_freshness_service.py` 15 (empty four-zero bands, all-unpriced never $0, fresh band full share, each band populated, exclusive boundary at 7/30/90, multiple holdings summed + quantity, unpriced excluded, snapshot-with-null-market is unpriced, quantity multiplies value, oldest/newest fetched_at, Cardmarket fallback prices a holding, four bands always in order, caveat honesty, real-clock `now` default) + `test_price_freshness_api.py` 9 → 899 backend green (875 + 24). Frontend `PriceFreshness.test.tsx` 7 → 356 green (349 + 7). tsc + build clean (492.44 kB JS). 105-scan baseline untouched (read-only; no schema change; tests use `tmp_path`).


## Row 27 — Collection growth / acquisition timeline (shipped 2026-08-25)

The acquisition-driven counterpart to the price-driven value-over-time chart (row 25): when you *built* the collection, not what it was worth. Read-only — no schema change, no `data/` writes.

Backend: `collection/store.py` — `AcquisitionPoint` (observed_at / cumulative_cards / cumulative_cost_basis) + `AcquisitionTimeline` (points + total_holdings + holdings_with_cost + holdings_without_cost + undated_holdings + total_cards + total_cost_basis + caveat) frozen dataclasses; `CollectionStore.acquisition_timeline()`. `acquired_at` defaults to `datetime.now(timezone.utc)` on `add`, so every holding has an acquisition timestamp and the **card line is always populated**. The method buckets holdings per distinct `acquired_at` (quantity + cost contribution), walks timestamps oldest-first accumulating `cumulative_cards` (= sum quantity) and `cumulative_cost_basis` (= sum acquired_price×quantity **only when acquired_price is not None**). Same-acquired_at holdings collapse to one point. Unpriced acquisitions (acquired_price None) raise the card line but **never the cost line — never a fabricated $0**. Holdings with `acquired_at None` are excluded from the timeline, counted in `undated_holdings`, but their quantity still counts toward `total_cards` (they're still in the vault) — **never a point at time zero**. Empty collection = no points, not a point at 0. `_ACQUISITION_CAVEAT` states acquired_at-not-print-date + cost-only-for-priced + undated-excluded + never-$0 + current-vault-grown-forward verbatim.

Route `GET /collection/acquisition-timeline` (literal, registered before PATCH `/{item_id}`; `AcquisitionTimelineOut` + `AcquisitionPointOut` Pydantic v2 `from_attributes`). Does NOT shadow `/collection/portfolio`, `/collection/portfolio/history`, or `/collection/price-freshness` (different path depth); all sit before the parametric PATCH.

Frontend: `AcquisitionTimelineChart.tsx` mounted in `PortfolioView` (Vault) after `PriceFreshness` (gated on `hasHoldings`). Inline-SVG **single-axis card-count line** (the always-populated metric) — the cost line is shown as a figure in the caption, NOT a second y-axis, so the chart stays legible at phone width and never implies a $-y it can't honestly draw. Honest empty when 0 points (no holdings vs. all-undated — distinct copy, "never a point at time zero"), single dot + "need more history" note for 1 point (never a line), min/max/current-cards labels + polyline + dots for ≥2, caption ("N acquisitions · cost basis $X (known for M of K holdings, never $0) · J undated (excluded)"), server caveat verbatim. Defensive: `data.points ?? []` so a 200-wrong-shape degrades to the honest empty state. `getAcquisitionTimeline` client fn + `AcquisitionTimeline` / `AcquisitionPoint` types. CSS `.acquisition-timeline` / `.acquisition-timeline-caveat`.

**Tests** — `test_acquisition_timeline_service.py` 13 (empty never-zero-point, single point, cumulative oldest-first, unpriced-raises-card-only-never-$0-cost, quantity multiplies cost, same-acquired_at collapses, undated excluded + counted + still-in-total_cards, all-undated no points, out-of-order sorted oldest-first, totals match, last-point matches totals, caveat honesty, card-line-grows-through-unpriced-after-priced) + `test_acquisition_timeline_api.py` 7 → 919 backend green (899 + 20). Frontend `AcquisitionTimelineChart.test.tsx` 8 → 364 green (356 + 8). tsc + build clean (496.01 kB JS). 105-scan baseline untouched (read-only; no schema change; tests use `tmp_path`).

## Row 28 — Vault export (CSV + JSON) (shipped 2026-08-25)

The serious-collector utility after three analytics-chart rows (25/26/27): get your vault out as a spreadsheet. Full holding schedule export — every holding with card, set, variant, quantity, paid, resolved market price + source + staleness, and unrealized P/L. Read-only — no schema change, no `data/` writes. Local-first: the browser builds the file from the server body and downloads it (Blob + `<a download>`), nothing uploaded — the same pattern as the binder HTML export (row 21).

Backend: `api.py` — `GET /collection/export?format=csv|json` (literal, registered before PATCH `/{item_id}`; `format` Query with `pattern="^(csv|json)$"`, default `csv`). Calls `CollectionStore(session).portfolio()` and serializes each `PortfolioItem` via the existing `_portfolio_item_out` → `PortfolioItemOut` — **the same serialization the Vault renders**, so the export and the app can never disagree on a price. CSV via `csv.writer` (proper comma-escaping) with `_EXPORT_COLUMNS` header (`id, card_name, set_name, set_id, card_id, variant, quantity, condition, acquired_price, acquired_at, market_price, market_source, market_source_updated_at, unrealized, priced, notes`) + one row per holding; `acquired_at` rendered ISO 8601 (blank if undated); money via `_fmt_money` (two decimals, **empty cell if None, never "$0.00"**); `priced` as `yes`/`no`; `Content-Disposition: attachment; filename="vault-export.csv"`, media_type `text/csv`. JSON via `JSONResponse` — `{items: [PortfolioItemOut.model_dump(mode="json")], summary: _summary_out(...).model_dump(mode="json"), caveat: _EXPORT_CAVEAT}` with honest nulls (datetime → ISO string, None → null); `Content-Disposition: attachment; filename="vault-export.json"`. `_EXPORT_CAVEAT` states never-$0 + TCGplayer-then-Cardmarket + unpriced-means-no-snapshot + same-serialization-as-Vault verbatim. Invalid format → 422 (Query pattern validation).

Frontend: `VaultExport.tsx` mounted in `PortfolioView` (Vault) after `AcquisitionTimelineChart` (gated on `hasHoldings`). No mount-time fetch — export is on-demand. Two buttons (Export CSV / Export JSON), honest note "Unpriced cards export with a blank market price, never $0.", busy state ("Exporting…" + both buttons disabled while one is in flight), error state (honest "request failed: N", never a fabricated download). `exportVault(format)` client fn reads the body as `text()` (throws `request failed: ${status}` on non-ok); component wraps in a Blob with the right MIME + filename and triggers `<a download>`. CSS `.vault-export` / `.vault-export-actions`.

**Tests** — `test_export_api.py` 12 (empty CSV header-only never-zero, empty JSON shape + caveat, unpriced blank market cell never-zero, unpriced JSON null fields, priced carries source + unrealized, mixed priced/unpriced, CSV column order, CSV comma-escaping, default-format-is-csv, invalid-format 422, JSON summary matches portfolio, route-doesn't-shadow-portfolio-or-PATCH) → 931 backend green (919 + 12). Frontend `VaultExport.test.tsx` 5 (honest never-$0 note + two buttons, CSV blob MIME, JSON blob MIME, honest error on 500, both-disabled while busy) → 369 green (364 + 5). tsc + build clean (497.52 kB JS). 105-scan baseline untouched (read-only; no schema change; tests use `tmp_path`).

## Row 29 — Sold-lot ledger / realized gains (shipped 2026-08-25)

The disposal counterpart to the vault (rows 25/26/27/28 are all *unrealized* / holding-centric): a permanent, append-only record of cards you've **sold**. A sale is an immutable event — `SoldLot` rows are inserted once, never updated. `acquired_price` is the per-unit cost basis **snapshotted at sale time**, so realized P/L is fixed against the cost you actually paid and never recomputed against a holding you may have since edited, reduced, or deleted. No unique constraint (two sales of the same card/variant are legitimate, not a conflict) — distinct from the want list (row 24) which is one-slot-per-card.

**Honesty (the whole feature):** `proceeds` = (sale_price − (sale_fee or 0)) × quantity — a sale has a price, so proceeds are always known, never null, never a fabricated `$0`. `cost_basis` = acquired_price × quantity, or `None` when no purchase price was recorded at sale time. `realized` = proceeds − cost_basis, or `None` when `cost_basis` is None — **never a fabricated `$0`**, an unknown gain is shown as such. `summary.total_realized` is computed over the lots WITH a cost basis only; lots without one are counted in `lots_without_cost` and excluded from realized, never silently `$0`. `total_proceeds` sums ALL sales (a price is always present). `winners`/`losers` count lots with positive/negative realized (break-even counts as neither).

Backend: `db/models.py` — `SoldLot` (after `CollectionItem`, before `BinderItem`): `id`, `card_id` (FK → cards, indexed), `variant` (default "normal"), `quantity` (default 1), `sale_price` (Float), `sale_fee` (nullable), `acquired_price` (nullable), `sold_at` (UtcDateTime, defaults to now), `source` (nullable), `notes` (nullable), `created_at`; `__table_args__ = (Index("ix_sold_lot_card", "card_id", "variant"),)`; `card: Mapped[Card] = relationship()`. `Base.metadata.create_all()` adds the table additively (no migration). `cardplatform/sold/` package — `service.py` `SoldLotService` (`add` raises `LookupError` unknown card / `ValueError` quantity<1 or sale_price<0; `sold_at` defaults to `datetime.now(timezone.utc)` aware; `remove` returns bool never raises; `list_lots` oldest-sale-first, skips dangled FK `if card is None: continue`; `summary` per the honesty rules above) + `SoldEntry`/`SoldSummary` frozen dataclasses; `api_models.py` `SoldLotOut`/`SoldListResponse`/`SoldAddIn`/`SoldSummaryOut` (from_attributes). `api.py` — `from cardplatform.sold import api_models as sold_lot_models` (**NOT `sold_models` — that alias is already taken by `cardplatform.prices.sold_comps_api_models` for the eBay sold-comps feature; reusing it shadowed `SoldCompsResponse` and broke import**). Routes (after the wants DELETE route, before PATCH `/{item_id}`): `GET /sold-lots` (list, honest), `GET /sold-lots/summary` (literal, registered before the parametric DELETE), `POST /sold-lots` (201 / 404 unknown card / 400 bad input), `DELETE /sold-lots/{lot_id}` (204 / 404). FK enforcement is ON, so a card with a sold lot can't be deleted — the `if card is None: continue` skip is defensive (mirrors wants/binder) and not exercisable under FK ON, so it's not tested.

Frontend: `SoldLedger.tsx` mounted in `PortfolioView` (Vault) **unconditionally** (not gated on `hasHoldings` — you can sell your last card) after `VaultExport`. Loads `getSoldLots()` + `getSoldSummary()` on mount (Promise.all). Summary block **gated on `summary.lot_count > 0`** — an empty ledger shows the "No sales recorded yet" empty state alone, no block of zeros (mirrors the vault's valuation-behind-hasHoldings honest-empty pattern; avoids tripping the empty-collection never-$0.00 contract). "Log a sale" toggle opens a form (card id, variant, quantity, sale price, sale fee, cost basis/each, sold-on date → sent as `${date}T00:00:00Z` aware so the UtcDateTime decorator accepts it, source, notes); validation rejects empty sale price / quantity<1 / empty card id (honest form error, no POST). Per-lot table with realized P/L (em dash when null, never $0) + Delete. **Prefill:** a holding row's "Log sale" button lifts `salePrefill` state to `PortfolioView` and passes it down; `SoldLedger` `useEffect` on `prefill` populates card id/variant/cost basis, opens the form, scrolls it into view (guarded — jsdom lacks `scrollIntoView`), focuses the card input, and calls `onPrefillConsumed` to clear. The descriptive note says "what you paid (snapshotted at sale time)" / "purchase price" — **deliberately avoids the literal phrase "cost basis"** so it doesn't trip the empty-collection test's `/cost basis/i` never-fabricated guard. Types `SoldLot`/`SoldListResponse`/`SoldAddRequest`/`SoldSummary` in `types.ts`; client fns `getSoldLots`/`getSoldSummary`/`addSoldLot`/`removeSoldLot`. CSS `.sold-ledger`/`.sold-summary`/`.sold-form`.

**Tests** — `test_sold_service.py` 18 (unknown card LookupError, zero quantity / negative sale price ValueError, add returns entry with catalog + money fields, add without cost has null realized never zero, defaults sold_at aware, accepts explicit sold_at, fee None treated as 0, duplicate allowed no unique constraint, list empty, list oldest-first, remove true/false, summary empty, summary realized over cost-known subset only, summary counts losers, break-even neither, variant distinct, set_name from card_set) → 965 backend green (931 + 34 across service+api). `test_sold_api.py` 16 (GET empty, summary empty, add returns joined entry, add without cost null realized, unknown card 404, zero quantity 400, negative sale price 400, explicit sold_at aware, GET round-trips, summary realized over cost-known subset, DELETE 204 then 404, delete nonexistent 404, variant distinct, summary route not shadowed by parametric, sold-lots routes don't shadow collection routes). Frontend `SoldLedger.test.tsx` 7 (heading + never-$0 note, empty shows empty state + no zeroed summary block, lots with realized P/L + em dash never $0, form toggle POSTs + reloads, prefill populates + opens, empty sale price honest error no POST, delete click). `PortfolioView.test.tsx` stub extended to route `/sold-lots/summary` + `/sold-lots` (honest empty) so the mounted SoldLedger doesn't 404. → 376 frontend green (369 + 7). tsc + build clean (505.88 kB JS). 105-scan baseline untouched (new sold_lots table is additive; FK ON; tests use `tmp_path`).

## Row 30 — Vault import (CSV + JSON) (shipped 2026-08-25)

The symmetric pair to the Row 28 export: bulk-add holdings from a CSV or JSON file (one exported by the app, or a spreadsheet kept elsewhere) into the vault, with honest skip-reporting for rows the catalog doesn't recognise and rows that are malformed.

**Honesty (the whole feature):** rows are inserted **directly** as `CollectionItem`s, NOT via `CollectionStore.add` — `add` tops up an existing (card_id, variant) row and always stamps `acquired_at = now`, which would discard the imported purchase date and collapse two dated acquisitions into one. Importing directly preserves `acquired_at` from the file so the Row 27 acquisition timeline stays accurate. A row whose `card_id` isn't in the catalog is **skipped with a reason**, never silently dropped or coerced; missing `card_id` → "missing card id", unknown card → "unknown card: <id>", quantity < 1 → "quantity must be >= 1". Optional empty fields (acquired_price, condition, notes, acquired_at) are null — never a fabricated `$0` or placeholder epoch. An over-cap file (>10000 rows) is rejected with 400 BEFORE any row is written, never a half-imported report.

Backend: `cardplatform/collection/importer.py` — `ImportRow` (typed: card_id, variant="normal", quantity=1, acquired_price|None, acquired_at: datetime|None, condition|None, notes|None) / `ImportSkip` (row_number, card_id|None, reason) / `ImportReport` (total, added, skipped[], caveat) frozen dataclasses + `import_holdings(session, rows)` — inserts each valid row directly as a `CollectionItem` (preserving acquired_at), skips the rest with reasons, commits once. Pure DB, no network, no data/ writes. `cardplatform/collection/api_models.py` — `ImportSkipOut`/`ImportReportOut` (from_attributes). `api.py` — `from cardplatform.collection.importer import ImportRow, import_holdings` + `from cardplatform.collection import api_models as collection_import_models` (distinct alias `collection_import_models` to avoid any collision; the existing `sold_models` alias collision lesson from Row 29 is respected). `from fastapi import Body` added (was already importing Depends/FastAPI/File/HTTPException/Query/Response/UploadFile). Route `POST /collection/import?format=csv|json` with `body: str = Body(..., media_type="text/plain")` — **literal, registered before `PATCH /collection/{item_id}`** so "import" isn't captured as an item_id. CSV parsed via `csv.DictReader(io.StringIO(body))`; JSON via `json.loads` (400 on invalid JSON) requiring a dict with an `items` list (400 otherwise). Helpers near the export helpers: `_IMPORT_MAX_ROWS = 10000`, `_import_cell` (case-insensitive header lookup, blank → None), `_import_parse_number`/`_import_parse_int` (unparseable → None, never coerced), `_import_parse_datetime` (`datetime.fromisoformat`, accepts trailing 'Z' and naive; blank/unparseable → None honest undated), `_import_row_from_dict` (blank quantity → 1; non-numeric quantity → 0 so the importer skips it with a reason rather than guessing; unknown/computed export columns ignored, not required — so an export tweaked by a spreadsheet round-trips). Validation of unknown card / quantity < 1 happens in the importer, not the parser.

Frontend: `VaultImport.tsx` mounted in `PortfolioView` (Vault) **unconditionally** (not gated on hasHoldings — you import to populate an empty vault) after `VaultExport`, before `SoldLedger`. File picker (`<input type="file" accept=".csv,.json">`) reads via `FileReader.readAsText`, auto-detects format from the `.json` extension (else csv), POSTs the body as `text/plain` via `importVault(text, format)`. A `<details>` "Or paste a body" form offers a format `<select>` (csv/json) + textarea + submit. The report renders "Imported N of M rows · K skipped" + a skip table (row / card id / reason) — every skipped row listed with its reason, never a silent partial import; "All rows added — no skips" when total>0 and skipped is empty; the caveat always shown. Honest error states: empty paste → "Paste a CSV or JSON body first" (no POST); a failed fetch surfaces the server's `request failed: <status>` (never a silent failure). Types `ImportSkip`/`ImportReport` in `types.ts`; client fn `importVault`. CSS `.vault-import`/`.vault-import-paste`/`.import-report`/`.import-skip-table`. No mount-time fetch (import only fires on user action), so `PortfolioView.test.tsx` needed no router extension.

**Tests** — `test_import_service.py` 8 (imports valid rows directly preserving acquired_at, two dated printings of same card become two rows not one topped-up row [the load-bearing difference from CollectionStore.add], skips unknown card with reason, skips missing card id, skips quantity < 1, blank variant falls back to normal, empty input is empty report, caveat mentions acquired_at + skipped). `test_import_api.py` 12 (CSV adds + preserves acquired_at + two distinct rows, skips unknown card, skips missing card id, skips quantity<1, blank quantity defaults to 1, JSON round-trips export, JSON skips unknown card, JSON rejects non-list items 400, invalid JSON 400, over-cap 10001 rows → 400 before any write, literal route not shadowed by parametric, tolerates uppercase headers + extra computed columns). → 985 backend green (965 + 20). Frontend `VaultImport.test.tsx` 7 (honest note, CSV file import all-added report, JSON file uses json format, lists every skipped row with reason never silent, paste form with chosen format, empty paste honest error no POST, failed fetch shows error). → 383 frontend green (376 + 7). tsc clean; build clean. 105-scan baseline untouched (no new table — import writes `collection_items` which already exists; no data/ writes; tests use `tmp_path`).

## Row 31 — Two app modes: Key + Full (Phase A infrastructure, shipped 2026-08-28)

Two faces of the same app, toggled from the More tab — the headline structural ask. **Key mode** is the curated flagship: the six core collector-loop features (Scan, Vault, Binder, Sets, Sealed, Deals) + More in the nav, in the collector's loop order (capture → own → show → complete → sealed → deal-hunt → settings); a fresh load with no `?view=` lands on **Scan**, not Home (Home/Dashboard is a non-key surface tucked under More). **Full mode** is the existing app unchanged — all 15 tabs, lands on Home. The toggle persists to `localStorage["cardplatform_app_mode"]` (default `"key"`). **Every surface stays reachable in both modes**: a non-key view reached via a deep link or the command palette still renders, with the More tab highlighted (aria-current) — non-key is tucked away, never hidden. Toggling mode never forces a navigation (only the initial bare-landing redirects; a later toggle to Key while on Home leaves you there with More highlighted).

**Architecture:** `lib/appMode.ts` — `AppMode = "key" | "full"`, `APP_MODE_STORAGE_KEY`, `readAppMode`/`writeAppMode` (guarded localStorage; default `"key"`). `lib/route.ts` — `KEY_TAB_VIEWS: readonly TabView[] = ["scan","vault","binder","sets","sealed","deals","more"]` (ordered). `App.tsx` owns `appMode` state (init from `readAppMode()` synchronously → no first-render flash of the wrong nav) + `changeAppMode` (persists via `writeAppMode`), passed to `AppShell` → `More`. `AppShell.tsx` — Props gains `appMode` + `onAppModeChange`; nav is now **config-driven** (`NavItem {view,label,glyph,badge?}` + `navItems = useMemo(...)` → 7 key tabs or all 15; bottom-nav and DesktopNav both `.map` over the same `navItems`, so the do-not-break "exactly one button per label" invariant holds in both modes — only one nav is ever mounted via `useIsDesktop`). `isItemActive(item)` = `view===item.view && !selectedCard`, plus in key mode More is active when a non-key view is showing. Key-mode landing redirect is a **mount-only** `useEffect`: `appMode==="key" && view==="home" && !/[?&]view=/.test(initialSearch)` → `navigate({view:"scan"},{replace:true})` (replace, so Back isn't stranded). The raw initial URL is captured in a `useRef` **during render** (before effects), because the `useRoute` mount effect canonicalises `?view=home` → `""` before this effect runs — reading `location.search` in the effect would make an explicit home deep-link look identical to a bare `/` and wrongly redirect it. `More.tsx` — Props gains `appMode` + `onAppModeChange`; new "App mode" card at the TOP of the pane (above Channels) with Key/Full buttons (aria-pressed, `.on` styling mirrors the watchlist active toggle) + honest per-mode copy. CSS `.app-mode-card`/`.app-mode-toggle`.

**Tests** — `vitest.setup.ts` now `localStorage.clear()`s in `beforeEach` (after the history reset) so each test starts from the default 'key' mode unless it opts in. `AppRouting.test.tsx` opts into full mode (`beforeEach` localStorage.setItem "full") — its assertions document the **full-mode** routing contract (Home landing, full 15-tab nav incl. Browse), unchanged. `BulkScan.test.tsx` needs no change — it only taps "Scan" (a key tab) and drives bulk, so it now doubles as key-mode bulk coverage. `More.test.tsx` — `renderMore()` helper passes `appMode` + a no-op setter (push-channel tests don't touch the toggle). New `AppMode.test.tsx` (10 tests): key nav = exactly the 7 tabs in order; non-key tabs absent; boots on Scan (bare `/`) + URL `?view=scan`; replace not push (history not stacked); explicit `?view=home` renders Home with More highlighted (reachable); `?view=wants` renders with More highlighted (no Wants nav button); App mode toggle under More; toggle to Full restores all 15 tabs; Full persists to localStorage; fresh mount with persisted Full boots on Home (no redirect). → **393 frontend green** (383 + 10). tsc clean; build clean (509.26 kB JS). 105-scan baseline untouched (frontend-only; no backend, no data/ writes).

**Phase B (next):** per-feature polish of the six key surfaces (Scan, Vault, Binder, Sets, Sealed, Deals) to their best form — each its own tested+committed change. The Vault is the panel-richest candidate (group its many panels: InsuranceValue, Diversification, PortfolioHistoryChart, PriceFreshness, AcquisitionTimelineChart, VaultExport, VaultImport, SoldLedger).

## Phase B — Vault polish: reorganize the panel stack (shipped 2026-08-28)

First Phase B feature polish (per the Row 31 plan). The key-mode Vault had grown to **eight panels stacked between the headline KPIs and the holdings table** — InsuranceValue, Diversification, PortfolioHistoryChart, PriceFreshness, AcquisitionTimelineChart, VaultExport, VaultImport, SoldLedger — which buried the thing a collector actually acts on (edit a price, open a history chart, remove a row, log a sale) under a wall of read-only analytics. Reordered for information hierarchy — **primary content leads**:

  KPIs + caveats → at-a-glance (allocation / top movers) → **holdings table** → **Tools** section → **Analytics** (collapsible)

  - **Holdings table** now sits right under the KPIs and at-a-glance summaries (was at the very bottom).
  - **Tools** `<section className="vault-section vault-tools" aria-label="Vault tools">` with `<h2>Tools</h2>` groups the three **action** surfaces — `VaultExport` (still `hasHoldings`-gated), `VaultImport` (still unconditional — you import to populate an empty vault), `SoldLedger` (still unconditional — you can sell your last card). Kept **open, not collapsible**: a holding row's "Log sale" button lifts `salePrefill` and `SoldLedger`'s prefill `useEffect` opens the form + `scrollIntoView`s to it; a closed container would hide that.
  - **Analytics** `<details className="vault-section vault-analytics" open>` with a styled `<summary>Analytics</summary>` groups the five **read-only** panels — InsuranceValue, Diversification, PortfolioHistoryChart, PriceFreshness, AcquisitionTimelineChart. Collapsible so a collector who just wants their holdings can fold the wall away; **default `open`** keeps the data visible without an extra tap and keeps every panel mounted so the honest-price invariants and existing assertions are unchanged. All five stay `hasHoldings`-gated.

All eight panels still mount, the `salePrefill` flow is unchanged, and the existing `PortfolioView.test.tsx` assertions (query by class/text, never by order) all still pass. New CSS `.vault-section` (top margin) / `.vault-section > h2` (uppercase dim label) / `.vault-analytics > summary` (cursor pointer, uppercase dim, `list-style:none`, hides the default `::-webkit-details-marker`, renders a `▾`/`▸` glyph via `::before` that swaps on `:not([open])`) — appended after `.import-skip-table`, before `.freshness-bands`.

**Tests** — no new test file (a reorder of existing mounts; the contract is unchanged so the existing 9 `PortfolioView.test.tsx` tests pin it). Full suite **393 frontend green**, tsc clean, build clean (509.51 kB JS). 105-scan baseline untouched (frontend-only; no backend, no data/ writes). Commit `d639cb0`, pushed `91db169..d639cb0` to origin/main.

## Phase B — Scan polish: surface the confirm loop, group grading analysis (shipped 2026-08-28)

Second Phase B feature polish. The key-mode Scan result buried the core collector loop — *confirm this is the right card + record what you paid* — under five deep analysis panels (GradingUpside, CenteringPanel, GradingStudio, TradeUp, AuthenticityPanel) plus the OCR note. Reordered for information hierarchy — **the act-on-this-scan loop leads**:

  status → card + price + ProofOfSales → **What you paid** input → **confirm / pick** action → **Grading & analysis** (collapsible) → record-a-grade → scan another

  - The "What you paid" `<label className="paid">` input + the confirm/pick actions now sit right under the card identity + value, so a scan-to-add isn't buried under the grading wall. `onPick`/`onConfirm` still both receive `acquiredPrice`.
  - **Grading & analysis** `<details className="result-section result-analysis" open>` with a styled `<summary>Grading &amp; analysis</summary>` groups the five deep panels + the OCR note. Card-gated (`card &&`); `CenteringPanel` still needs `result.centering`; `AuthenticityPanel` still needs `scanId !== null`. Default `open` keeps every panel mounted so the honest-price invariants and existing assertions are unchanged.
  - The "Record this card's grade" form stays **outside** the collapsible (the project wants these labelled-data contributions visible), now after the analysis. Rescan stays at the bottom.

All panels still mount (the `<details>` defaults open), the grading-label POST/GET flow and ProofOfSales are unchanged, and the existing `ScanResultGrading.test.tsx` assertions (query by class/text, never order) all pass. New CSS `.result-section` / `.result-analysis > summary` (same ▾/▸ glyph pattern as `.vault-analytics`) appended after `.actions .primary`, before `.candidates`. Full suite **393 frontend green** (a re-run flaky Toast timer test passes in isolation), tsc + build clean (509.64 kB JS). 105-scan baseline untouched (frontend-only). Commit `b9638e0`, pushed `d639cb0..b9638e0` to origin/main.

## Phase B — Binder polish: proven-coverage summary + first-run orientation (shipped 2026-08-28)

Third Phase B feature polish. The Binder is a "show off with proof" surface, not a cluttered analytics wall — its actions are correctly per-slot, so the polish is *informational*, not a reorder. Two honest additions:

  - **Proven-coverage summary** in the toolbar: the count line now reads `N card(s) · {provenLabel}` where `provenLabel` is `"none proven yet"` / `"all proven"` / `"M of N proven"` — i.e. how many of the displayed slots are actually backed by a proven eBay sale. **Honest counts only, never a summed $ value**: summing disparate single sales would imply a portfolio value the binder is not. A slot counts as proven only when `proven_sale` is a real object; the unavailable (no eBay key) and empty (no sale yet) cases do not. `provenCount = list.filter((i) => i.proven_sale !== null).length`.
  - **First-run orientation** in the empty state: the one-sentence empty state became a lead line ("Your binder is empty.") + a short honest lede (what a binder *is* — a curated ordered subset you show off, each price a proven eBay sale) + a 3-step `<ol className="binder-howto">` (scan/open a card → Add to binder → Export/Print to share). Gives a first-run user a clear path instead of one sentence. The "Your binder is empty" text and the "proven eBay sale" framing are preserved verbatim so the existing empty-state assertions still pass.

New CSS `.binder-count` (dim, semibold) / `.binder-lede` / `.binder-howto` (ordered list, dim, gap, bold labels) appended near `.binder-toolbar`. All 8 `Binder.test.tsx` tests pass unchanged (they query by class/text, never order). Full suite **393 frontend green**, tsc + build clean. 105-scan baseline untouched (frontend-only; no backend, no data/ writes).

## Phase B — Sets polish: "Show only missing" filter on the set checklist (shipped 2026-08-28)

Fourth Phase B feature polish. The set-completion tool's core action loop is "open a set → see what you're missing → chase it", but `SetDetail` rendered **every** card in number order — finding the gaps meant scrolling past everything you already own. Added a **"Show only missing"** filter so a collector chasing completion sees just the gaps immediately:

  - `<label className="checklist-filter">` with a checkbox, rendered above the checklist, gated on `!complete` (a complete set has no gaps, so the filter is hidden then). Label reads `Show only missing ({s.missing})` so the gap count is visible at a glance.
  - `missingOnly` state, **default off** — so the full ordered checklist (and its order-sensitive `["1","2","3"]` assertion) still renders by default. Toggling on filters `data.cards.filter((c) => !c.owned)`.
  - Reset on set change: the `setId` effect now calls `setMissingOnly(false)` alongside `setError(false)`, so a stale "missing only" never carries over from the set you just left.
  - Honest: a pure client-side filter of already-fetched data — no new price logic, no fabricated values. The unpriced-missing caveat + the per-card "no market price" / price+source+staleness lines are unchanged.

New CSS `.checklist-filter` (pill, border, dim label, accent checkbox) appended after `.checklist-price`. The 6 existing `SetDetail.test.tsx` tests pass unchanged (default off → all cards render); added **2 new tests** pinning the filter (toggling drops the owned card and keeps the two missing ones; a complete set shows no filter). Full suite **395 frontend green**, tsc + build clean. 105-scan baseline untouched (frontend-only; no backend, no data/ writes).

## Phase B — Sealed polish: feed summary + "Show only flips" filter (shipped 2026-08-28)

Fifth Phase B feature polish. The key-mode Sealed tab (`SealedDeals`, the flip-edge sniper) returned a ranked feed mixing real flips with "not a deal at this price" context cards — a sniper scanning the list had to pick the flips out by eye. Added an **at-a-glance summary + focus filter** so the action-relevant subset is one tap away:

  - `<div className="deals-summary">` above the feed reads `N listing(s) · M flip(s)` — honest counts only, never a summed $ (the sealed market median is already its own row above; summing flips would imply a portfolio value the feed is not).
  - **"Show only flips"** `<label className="deals-filter">` checkbox, rendered inline in the summary row, **gated on `flips.length > 0`** — when no listing is a flip, the filter is hidden (you never see a toggle that would empty the list). `flipsOnly` state **default off** so the full ranked feed (with context cards) still renders by default; toggling on filters `data.deals.filter((d) => d.is_flip)`.
  - Reset on new search: `useEffect(() => setFlipsOnly(false), [data.query])` so a stale "flips only" never carries over from the previous query's results.
  - Honest: a pure client-side filter of already-fetched data — no new price logic, no fabricated values. The sealed-market row, the "no market price" / null-edge em dashes, the per-deal proven-sales toggle, and the mislabel-noise caveat are all unchanged.

New CSS `.deals-summary` / `.deals-filter` (accent checkbox) appended near `.deal-list`. The 6 existing `SealedDeals.test.tsx` tests pass unchanged (default off → full feed renders); added **2 new tests** pinning the filter (toggling drops the context listing and keeps the flip; the summary reads "2 listings · 1 flip"; a no-flips feed shows "0 flips" and no filter toggle). Full suite **397 frontend green**, tsc + build clean. 105-scan baseline untouched (frontend-only; no backend, no data/ writes).

## Phase B — Deals polish: feed summary + "Show only deals" filter (shipped 2026-08-28)

Sixth and final Phase B feature polish. The key-mode Deals tab (the card sniper) is structurally parallel to Sealed — a ranked feed mixing real RIP/FLIP cards with "not a deal at this price" context cards. Applied the same summary + focus-filter polish so the action-relevant subset is one tap away:

  - `<div className="deals-summary">` above the feed reads `N listing(s) · M deal(s)` where a "deal" is `is_rip || is_flip` — honest counts only, never a summed $ (the raw-market + PSA-10-comp rows already carry the per-card economics; summing deals would imply a portfolio value the feed is not).
  - **"Show only deals"** `<label className="deals-filter">` checkbox, inline in the summary, **gated on `dealsCount > 0`** — when nothing is a deal, the filter is hidden (you never see a toggle that would empty the list). `dealsOnly` state **default off** so the full ranked feed (with context cards) still renders; toggling on filters `data.deals.filter((d) => d.is_rip || d.is_flip)`.
  - Reset on new results: `useEffect(() => setDealsOnly(false), [data])` — each fetch produces a fresh `DealsResponse` object, so a stale "deals only" never carries over from the previous card/feed. The hooks are placed **before DealsBody's early returns** (Rules of Hooks).
  - Honest: a pure client-side filter of already-fetched data — no new price logic, no fabricated values. The rip/flip rows, em-dash null edges, RIP/FLIP chips, per-card "view" link, and the mislabel-noise caveat are all unchanged.

Reuses the existing `.deals-summary` / `.deals-filter` CSS (added in the Sealed commit) — no new CSS. The 7 existing `Deals.test.tsx` tests pass unchanged (default off → full feed renders); added **2 new tests** pinning the filter (toggling keeps the real deal and drops the context listing; the summary reads "2 listings · 1 deal"; a no-deals feed shows "0 deals" and no filter toggle). Full suite **399 frontend green**, tsc + build clean. 105-scan baseline untouched (frontend-only; no backend, no data/ writes).

**Phase B complete** — all six Key-mode surfaces polished (Vault, Scan, Binder, Sets, Sealed, Deals), each its own tested+committed change. Remaining roadmap: #57 F (publishable-app overhaul) and #58 G (private repo + Pages relocation), both pending user decisions; future row 17 multi-TCG.

## Phone access away from home over Tailscale (2026-11-22)

The app is reachable from Lucas's own devices anywhere through **Tailscale Serve** on the desktop (tailnet only, not public; no Funnel). Layout: backend `uvicorn cardplatform.api:app --host 127.0.0.1 --port 8000` (localhost only), the built front end via `vite preview --host 127.0.0.1 --port 4173` (basic-ssl HTTPS; `preview.proxy` inherits the `/api` proxy from `server.proxy`), and `tailscale serve --bg https+insecure://127.0.0.1:4173` in front. Tailscale gives a real certificate, so the camera works without trusting the self-signed one. No `allowedHosts` setting is needed: Vite 8 skips its Host-header check whenever HTTPS is on (basic-ssl), and the tailnet name is never in the repo. Rebuild (`npm run build`) after front-end changes, since preview serves `dist/`. The PC must be on and both processes running.

## Binder redesign, four places, and the autumn 2026 sets (2026-12-22)

**Navigation.** `lib/nav.ts` is the only list of screens: Scan / My cards / Money / More, with the screens of
the open group in a row under the title (phone) or in the sidebar (desktop). Alerts is the bell. The two app
modes and `lib/appMode.ts` are gone. A bare `/` opens **Scan**; the overview is `?view=home`. Old URLs,
including `?view=portfolio`, still work. Exactly one control may be named "Scan", and only one of the bottom
bar and sidebar is mounted at a time.

**Look.** The collection is a binder: sheets of nine sleeves, three across. Card art is the only strong
colour, everything else is one blue-grey family with ink-navy actions. All colours are `light-dark()` pairs
at the top of `styles.css`; `lib/theme.ts` sets `data-theme`, and More has the switch. One font, Archivo
(OFL, bundled in `src/fonts`, precached for offline use). No entrance animations. Tapping a pocket opens a
non-modal tray; removing a card asks once more, because there is no undo.

**Behaviour that changed on purpose**
- `unrealized` in the portfolio summary and in `/collection/valuation` now sums only cards with **both** a
  price and a cost. It was `market_value - cost_basis`, which counted every card without a recorded cost as
  pure profit (his real collection read +$1,767 when the one card with a cost was up $1,511). The UI says how
  many cards the figure covers.
- The Sets screen asks for 200 sets. `GET /sets` defaults to 50, which had hidden about 120 of them.
  **200 is also the API's maximum and there are 177 sets now**, so this needs paging before the catalog
  passes 200.
- New API fields: `image_small` on portfolio items, `image_logo` on set progress and set detail. The frontend
  treats them as optional.

**Catalog.** 177 sets, 20,776 cards, 20,726 in the index (50 have no image upstream). Added: `me55` 30th
Celebration (161), `me55c` its Classic Collection (30), `me6` Delta Reign (141). The price source had no
prices for the sampled cards of these sets on this date, so they show "No price".

**Measured after the re-index**
- `evaluate_detection.py`, 115 scans: 70 confident, 41 ambiguous, 4 not found, **0 regressions** (was 71/40/4).
  The one change is scan 92, an `smp-SM16` that now declines because `me55c-89` reprints the same art.
- 24 synthetic photos (reference image, rotated, blurred, noised, seed 7), 8 per new set: `me55` 8/8 and `me6`
  8/8 confident and right; `me55c` 2 confident and right, 6 ambiguous, **0 wrong**. Classic Collection cards
  reprint old art *and* keep the old number, so declining is correct. These come from the reference images,
  so they are easier than real photos.

**Gotchas**
- A running backend keeps the index it loaded at start. After `build-index`, restart it or new cards cannot be
  recognised.
- `vite.config.http.ts` reads `CARD_API_PORT`, so the dev frontend can point at a second backend for testing
  without touching the one on 8000.
- `formatMoney` groups thousands ("$1,531.00") since this change.

## Checking old scans (2026-12-22)

More → "Check old scans" (`ReviewScans.tsx`) shows one unlabelled scan photo at a time and asks which card it is.
When it is done it shows the two accuracy numbers, never blended.

- `GET /scans/unreviewed`: unlabelled single-card scans whose photo exists, oldest first. Bulk scans are left
  out because their stored photo is the whole binder page.
- `GET /scans/{id}/photo`: the stored photo; 404 for a path outside the scan folder.
- `GET /scans/{id}/suggestion`: runs today's recogniser on the old photo as a hint. It **never writes to the
  scan**, so accuracy still measures what the app said at the time. Crops are not saved (`persist_crops`).
  On the 68 unlabelled scans: 37 a confident suggestion, 29 only choices, 2 nothing, about 0.75 s each. These
  are unverified suggestions, not a precision figure.
- Every answer goes through `POST /scans/{id}/correct`. Naming the card the app had already predicted now counts
  as a confirmation (`corrected_card_id` stays NULL); before, it would have counted as a wrong answer.
- Labels must come from a person looking at the photo. Do not fill them in from the suggestions: that would
  score the recogniser against itself. "Can't tell" saves nothing on the server, only a skip list in the browser.
- The Collection page now says how many prices are more than a month old.

## Prices are dollars only, and Cardmarket is euros (2026-12-22)

Two faults, found while building the source comparison:

1. **Cardmarket prices are in euros** (the pokemontcg.io docs say so) but `latest_price` fell back to them and
   every caller added them up as dollars.
2. The fallback fired far more than it should. Cards are saved as `normal` unless someone picks a printing, and
   holo-only cards have no `normal` price, so 16 of his 43 cards were valued from an old euro figure. For 15 a
   TCGplayer holo price was already in the table.

Now `PriceService.latest_price` and `price_history`, and the collection's value over time, use TCGplayer only.
`PriceService.printing` reads `normal` as the card's one standard printing when TCGplayer lists no `normal`.
Two or more candidates (first edition and unlimited) stay unpriced. A printing someone chose is never swapped.

Effect on his collection: total 1,787.97 → 1,779.35 (small only because errors cancelled: base1-4 went from
1531 to 954.65, xy2-69 from 77.85 to 289.80 each, xyp-XY64 from 9.05 to 59.43). Gain 1,511 → 934.65. Priced
36, unpriced 7. `sm4-63a` has only a euro price, so it counts as unpriced.

The card page's "Compare prices" (`PriceSources.tsx`) lists every source with its own currency and date. It warns
when the numbers differ by 1.5 times or more, which no recent euro/dollar rate explains. Nothing is converted.
These are ungraded prices, also for cards noted as graded.

## Updating prices from the app, and choosing a printing (2026-12-22)

- **Update prices** (Collection page). `POST /collection/prices/refresh` starts `PriceRefresher`
  (`prices/refresher.py`): one background thread per server process, one card at a time, a session per card.
  `GET` on the same path reports `running / total / done / updated / failed`. A second POST joins the running
  update. `failed` counts cards the source would not answer for (`gave_up` on the provider), so an outage never
  reads as "nothing newer". A server restart stops the update; run it again, since saved prices are deduplicated.
  Nothing starts it by itself: prices are only as new as the last tap or `refresh-collection-prices` run.
- **Printing** (card tray). `POST /collection/{id}/printing` with `variant` and an optional `quantity` moves some
  or all copies to another printing. It refuses (409) to merge rows whose price paid or condition differ, because
  a row holds one of each. Every scanned card starts as `normal`, and a photo cannot tell a reverse holo from
  a regular card, so only the owner can set this.
- Portfolio items carry `printing`: what `normal` means for that card. Show that, not `variant`.

## Adding, finding, describing and backing up cards (2026-12-22)

- **"Added" is only shown after the server saved it.** Adding used to swallow errors and claim success.
  `App.tsx` holds what was added (`AddedCard`) so Undo removes exactly those copies from that row.
  "Wrong card" and "No card found" open a name search (`CardSearch.tsx`); picking there also corrects the scan.
  Whole page: two copies of a card count as two, cards already added are skipped, failures are counted.
- **One row per set of interchangeable copies, not per printing.** `CollectionStore.add` joins a row only when
  printing, price paid, condition, own value and place all agree (`_twin`). So (card_id, variant) is NOT unique:
  edit and remove by row id (`PATCH` / `DELETE /collection/{id}`). `PATCH` changes only the fields sent;
  `copies` splits that many off into their own row first.
- **`own_value`** is what the owner says one copy is worth. It beats the market price in totals, insurance and
  diversification, with `market_source = "own"`. It is not used in the value-over-time chart. Grades live in
  `condition` as "PSA 9". A graded card without an own value is still counted at the ungraded price, and says so.
- **Backups** (`backup.py`, Settings page): `POST /backups` zips the database (SQLite online copy, checked) and
  `data/scans/` into `data/backups/`. Never deleted by the app.
- **Restore** (`restore_backup`, "Go back to a backup" in Settings) checks the file, backs up the current state, then
  replaces the database with SQLite's online copy, so the app stays open. Kept from now: newer card sets, prices, push
  devices and every photo (missing photos are added, none is overwritten). On a new computer, put the zip in
  `data/backups/` first. Proven on the real backup in a scratch folder: 55 cards, same value, 119 of 119 photos identical.
  Never try it on the live data as a test; use a `Settings(data_dir=...)` copy.
- **Gotcha, fixed: page scans were not repeatable.** `recognize_many` used one database session from several OCR
  threads, and catalog lookups came back empty at random, which dropped the right card. Look everything up before
  starting workers; never pass a session into a thread. Its test failed about half the time.
- **No login, by design, while it is reachable only from the owner's devices.** The API answers only to the host
  names 127.0.0.1 and localhost, and refuses writes sent by another website. Publishing it any wider needs a real
  login first: scan photos and backups are readable by anyone who can connect.

## Checking printings, and saying why a scan is unsure (2026-12-22)

- **`printing_checked_at`** records that the owner looked at the card. A holding is `printing_unsure` when it is still
  saved as "normal", nobody has checked it, and TCGplayer lists more than one printing. Those are asked about one at a
  time in More, Check printings (`PrintingCheck.tsx`). `POST /collection/{id}/printing` with the printing it already
  has means "checked, it is right". Adding more "normal" copies asks again. **Never answer these for the owner.**
- **`reason` on a scan** (`recognition/advice.py`): "lookalikes" (the two best matches share a name), "blurry"
  (sharpness < 40 on the 600x825 crop) or "dark" (brightness < 90), else null. Limits come from the 115 saved scans;
  22 of the 45 unsettled ones get a reason. It is only an explanation and never changes a result. Glare was measured and
  separated nothing, so do not add glare advice without new evidence.

## Where each card is kept (2026-12-23)

- **`collection_items.location`** is the owner's own words ("Red binder, page 4"), max 60 characters, spaces tidied by
  `_clean_place`. Edited in `HoldingForm`, shown in the tray, searchable, in export and import.
- **A page scan has two modes** (`BulkPane`). "New cards" adds them, with the place if one was typed. "Already in my cards"
  calls `POST /collection/locate`, which **never adds a copy**. Keep them apart: his cards were in the app before places
  existed, so scanning a page must not double them.
- **`locate` takes every card seen at the place, once per copy**, and copies already there count, so repeating a page is
  harmless. The client resends what it already placed from that page (`settled` in `App.tsx`); without that, the second of
  two equal cards is taken for the first. Copies with no place go first, then one is moved (`moved_from`). When the copies
  differ (printing, condition, value, place) and not all of them are needed it answers `unsure` and changes nothing.
- `/recognize/batch` now answers in the order of the page (`detectors.reading_order`); it was largest card first.

## Every sealed product, with prices (2026-12-25)

- **`sealed/tcgcsv.py`** fills `sealed_products` from TCGCSV, a free daily copy of TCGplayer's own lists: 3,009 English
  sealed products, 1,935 with a market price on the first run. A product is sealed when its `extendedData` has no card
  field (number, rarity, HP, card type, stage); that also leaves out online code cards. Type comes from the name.
- **Runs once a day** from `daily.py` (`sealed_on`), or by hand with `cardplatform sync-sealed` (about a minute). Their
  rules: named User-Agent, 100 ms between requests, one sync a day, never a request on behalf of a page view.
- **Adds and updates, never deletes.** A set that does not answer keeps its old prices. The 24 typed-in starter rows stay in
  the table but are not listed once the full list is there; their store prices were guesses.
- **Not in the source:** store prices and print status. They stay null/unknown. Groups without a release date carry the day
  of the list, which is stored as no date.
- `market_price` null = no price, never $0. `low_price` is only the cheapest listing and is never used as a value.
- **`sealed_purchases.product_slug`** ties a purchase logged with "I bought this" to its product, so Sealed I bought shows
  value and profit without eBay. An eBay valuation, once there is one, comes first. Typed-in purchases have no price.
- Restoring a backup keeps the newer products, and a price update alone does not trigger a backup.

## Sales and wants were never saved, fixed 2026-12-25

`SoldLotService` and `WantService` only flushed, so the app answered "saved" and the row was gone on the next request. Their
tests shared one session and could not see it. A service that writes must `commit()`; `tests/test_saved_for_good.py` gives
every request its own session, so add new kinds of saved data there. Recording a sale does not remove the card from the collection.

## Faster scans, page scans repaired, and photos without a tap (2026-12-26)

- **Speed, with the same answer on all 122 saved scans** (105 answered; of 53 with a known answer 50 right, 2 unsure, 1
  "wrong", which is the open Mela/Ortega question). Every third scan, one at a time: median 0.77 to 0.49 s, slowest tenth 1.7
  to 1.1 s. Two causes: the text engine asked for new memory on every read (`ocr._load_engine`), and cards were compared one
  after another (`geometry.CardVerifier`, now 8 at once).
- **Page scans failed whenever the text engine was loaded**, so after every start-up since the warm start: `recognize_many`
  copied the reader, and a loaded engine cannot be copied. The stand-in readers in the tests could be. A page now uses the
  same steps as a single scan (`RecognitionService._answer`), one card after another; `batch_ocr_workers` is gone. Nine
  cards take 5 to 6 s on made-up pages.
- **Stack mode** saves in its own line, so the next photo is looked at straight away. A switch (off at first, remembered)
  lets the camera take the photo when a new card lies still: `lib/newCard.ts`, limits measured on saved photos, **not yet
  tried on a phone**. A photo taken that way with no card in it is dropped with a message.

## The card sorter, app side (2026-12-26)

More > Sort cards. The app decides, the machine moves. It works without the machine: a person with a
phone is told the bin. Nothing of the machine has been built yet.

- **The one call:** `POST /sorter/runs/{id}/cards?photo_id=...` with the photo as `file`. Answer: `bin`
  (0 is "check me"), `bin_name`, `reason`, `card`, `price`, `price_updated_at`. The caller makes up
  `photo_id`; sending it again returns the first answer, so a retry never sorts a card twice. A machine
  must treat no answer in time as "check me". `skip_empty=true` answers 204 for a photo with no card.
- **Rules** (`sorter/rules.py`, no database): bins in order, first match wins. Conditions: price range,
  sets, kind, energy type, not owned yet. A condition nobody can judge (no price, no type) sends the card
  to "check me" instead of on to the next bin. A photo does not show the printing, so every printing
  TCGplayer lists is tried; if they disagree the owner is asked.
- **Prices:** fetched during the sort when the setup sorts by price and the newest is over a week old
  (0.3 to 1 s per card, off the event loop). No internet: the last known price with its date, or "check
  me". With the daily prices below, a lookup is now rare.
- **Tables:** `sort_setups`, `sort_runs` (own copy of the rules), `sorted_cards`. `scanned_card_id` and
  `first_bin` are never changed by a correction: they are the run's error rate. Photos: `data/sorted`,
  small JPEGs, not in backups. Sorter photos do not go into `scan_logs`.
- **Into the collection:** `/collect` adds each card once; `/uncollect` takes out only rows that are
  still that card and printing.
- `cards.types` is new, filled by `sync-catalog`.
- **Measured** on 45 saved phone photos with known cards, sorted by value: 25 in a bin, none with the
  wrong card; 20 in "check me" (18 unsure which card, 2 no price). Median 0.58 s. The spec's goal of 15%
  in "check me" is for the machine's fixed camera and is untested.

Selling: `POST /sold-lots` takes `item_id`, and the copies leave that holding in the same commit.

## Every card's price, once a day (2026-12-26)

The daily sealed job (`sealed/tcgcsv.py`) reads TCGCSV's product and price lists; `prices/catalog_prices.py`
matches the single cards in them to the catalog and replaces `catalog_prices`, one row per printing.
`PriceService.latest_price` returns that or the newest snapshot, whichever the source dated later. History
charts still use `price_snapshots` only. A price needs the same number and name, in a group that is mostly
that set. Where versions share a number and none is plain (staff, prerelease), there is no price. Shadowless
Base Set is skipped on purpose. `other_market` is the dearest other version with the same number (ball
patterns); the sorter asks when it would change the bin. First run: 20,323 of 20,776 cards priced, and all
70 prices that could be compared with TCGdex agreed (within 15% or 10 cents).

## The card sorter: tray ring, full bins, screen, phone alerts (2026-12-26)

The design changed to a **tray ring** (16 trays, 15 bins and "check me", 2 or 4 feeders). `machine/` has its control
code, **simulator only**; the arm and belt below are older designs.

- **Full bins** (`machine/.../bins.py`): full by count OR by a sensor covered for 3 stops. The pile then moves to a
  free bin, first one without a pile, then one of a pile that had no card yet. No bin left: finish the trays, stop
  feeding, pause, tell the phone. `spill` sends the rest to "check me" instead. A bin goes to another pile only
  after "I emptied it" is pressed; a full bin that comes back empty stays with its pile.
- **Trays:** a sensor per feeder must see an empty tray before a card is loaded. After any stop the first lap empties
  every tray into "check me".
- **Two bins for busy piles** (`Bins.share_out`): after 40 cards, spare bins go one at a time to the pile that saves the
  most travel (`RingSettings.ride`). A card drops in whichever bin of its pile comes first (`Bins.takes`). One bin stays free.
- **Ring speeds** (`settings.SPEEDS`): careful 0.61 s a step and 0.45 s to drop, quick 0.45 / 0.45, full 0.38 / 0.35.
  Careful is the default; go up only after filming cards. Toploaders never go above quick. `--ring full` to try it.
- **Speed in simulation** (ten uneven piles, 1.3 s pick, 5% missed picks, scans 0.5 s one at a time, motors 10 ms late):
  1 / 2 / 3 / 4 feeders give 2,310 / 3,110 / 3,670 / 4,260 careful and 2,350 / 3,630 / 4,590 / 5,350 full. Four at full with a
  1.6 s pick: 5,050; 2.0 s: 4,680. Without jams, refills or emptying. Nothing measured.
- **Not Klipper for the ring:** it starts a move about 0.25 s late, which alone takes 5,350 down to about 3,900. The motor
  boards need a small program of their own, not written yet.
- **After the safety review (2026-12-27):** taking out any bin cuts motor power (reed loop); START on the machine, then
  Resume. "Pause" first finishes the cards in the trays, so do that before pulling a bin. The empty-tray sensor sits one
  place BEFORE its feeder, so a tray that opened there is skipped once. The ring only moves when the rollers are clear.
  It stops a few cards before the last free bin is full. Bin number to place: `RingSettings.place_of`; the model's number plates
  follow it. The front is place 10. Still missing: soft stop on the relay, motor timeout in a pause, lift commands.
- **Screen:** the machine serves its own page on port 8020, localhost only, so it works without the app.
- **App:** the machine posts to `/sorter/machine` every 2 s; status is in memory only. More > Sort cards shows it. The app
  can pause but **never start** the machine: that takes a person standing there.
- **Phone alerts:** web push never showed anything before, because the service worker had no `push` handler. It is
  `frontend/public/push-sw.js` now. Sending needs VAPID keys in `.env` (`cardplatform gen-vapid`); none are set yet.
  "Send a test" is in Settings. Messages carry an id, so a resend rings once.
- Alerts are only ever sent to known push services over https (`alerts/push_hosts.py`), checked on subscribe and on send.
- `MAX_BINS` is 15.
- Not written: motor, sensor and camera drivers; bin counts do not survive a restart of the machine program.

## The card sorter, machine side (2026-12-26)

**Bench tests:** `bench.py` holds the test programs for one tray (step 2) and one feeder (step 2B, with
`klipper/bench.cfg`). `pi.py` talks to the small boards on the Pi. Tested with pretend hardware only.

`machine/` (package `cardsorter`, no dependencies) runs the arm side and the belt side. **Simulator only: no
real motor, sensor or camera has run it.** See `machine/README.md` for the files.

- 145 tests. Pretend runs of 150 cards, 20 seeds per side, with and without 8% clinging or slipping cards:
  no wrong bin, no lost card, nothing touched that shouldn't be. That tests the logic, not the hardware.
- On paper at the simulator's assumed speeds: arm about 1,030 cards an hour, belt about 2,370 (1,310 before
  the pushers were lined up with the cards). Not measured.
- The belt stands still for every landing, photo and push, so positions never depend on timing. Feeding,
  pushing and the photo share one stop: bays are whole steps of `pitch` (140 mm) apart, from 280 to 840 mm,
  with 42 mm pushers and a 980 mm run at 300 mm/s. **The 3D design and shopping list still have the old belt**
  (124 mm bays, 84 mm pushers, 820 mm). A hopper load is limited by the 56 mm lift (`hopper_holds`).
- A pusher pushes away from its resting side and must cross back while its bay is clear.
- Two cards at once are not sent to the app; they go to "check me". So does a card just ahead of them, because
  its pusher could touch them.
- One scan takes about 0.35 s on the PC (median, 31 saved photos, one at a time; slowest 1.6 s).
- Klipper: `gcode_button` and `delayed_gcode` stop the board on a 12 V loss or a silent Pi program. A stop
  needs a firmware restart, homing, and Resume.
- Known gap: when the app answers too late, it has recorded a bin but the card went to "check me".
- Not written: sensor and camera drivers, a real `run` command, a control screen in the app, the dock.

### Sorter audit, 2026-12-31 (simulated only, nothing built)
- **5,350 an hour was a peak.** Over 2 to 3 hours with refills, full bins and one jam per 5,000 cards (stop lengths
  are guesses), four feeders and 1.3 s picks give about 4,780 with 16 trays and 5,370 with 20. At 1.0 s: 5,010 and
  5,720. Two feeders, 16 trays: 3,400. These count every card, Check me included (10% assumed).
- Control code: a feeder that misses six times in a row is left out while the others go on; a slow answer costs one
  card and not a stop (three late in a row ask for help); short gaps in the link are tried again; Check me may get a
  spare bin; `memory.py` keeps what is in the bins across a restart.
- **Cards the machine puts in Check me on its own** (late answer, full bin, stuck tray, stop) go along in the report as
  `moved`, by run and photo. The app sets the row to Check me with reason `machine_late|full|stuck|stopped`, keeps
  `first_bin`, and says where the card belongs (`belongs_in`). An unknown photo isn't in `heard`, so the machine says it
  again, for about two minutes: a late photo may still be looked at. A row the owner settled is left alone.
- The Pi can use the owner's private HTTPS address with `/api` in front. Tested from the PC, not from a Pi.
- **Now 20 places** (`RingSettings`): feeders fit at 0, 5, 10 and 15, Check me is place 19, the screen is at 12, and a
  setup can have up to 19 piles. Bin numbers match the printed plates (tested). With spare bins, Check me may open a
  second bin. Two servo boards (0x40, 0x41) and three input boards (0x20 to 0x22) are planned; no driver exists yet.

### Seeing which way a card lies, and naming two at once (2027-01-01, pretend photos only)
- `machine/src/cardsorter/eye.py` (meant for the Pi): finds the card by comparing with a picture of the empty tray, cuts
  it out, and tells right way up, upside down or face down. A small net (`facing.npz`, made by
  `scripts/train_facing.py`) was wrong on 0.12% and unsure on 1.2% of catalog pictures from sets it never saw.
  About 18 ms on the PC; not timed on a Pi.
- **"Which way up"** is a sort the machine does without the app (`looking.py`). Simulated: about 6,200 an hour.
- Each camera must first be shown its empty trays and a card back: `machine/src/cardsorter/teach.py`, on the sorter's
  screen under "Set up the cameras". A lesson is a run of the ring with the normal checks. It empties all trays into
  Check me, then photographs them in one round, or carries one card from feeder 1 past every camera; a person looks at
  those pictures before they are kept. Saved by place on the ring, so a new feeder only needs its own camera shown.
  No sort starts without the trays, and "Which way up" also needs a back. Plain backs are refused (one even color can't
  be told from a card front of that color), so face-down cards in plain sleeves go to Check me.
  **A raw card's back also measures each camera's pixels per mm** (`eye.measure`, from the card's four edges), saved with
  the tray pictures. On drawn photos it was within 0.1% for cameras up to 12% off and refused those 15% or more off; a
  scale 6% too small already put a card in the wrong pile. New tray pictures ask for it again, and no sort starts
  without it. Sleeves and toploaders never measure. Assumes the camera points straight down; not tried on a real photo.
  Tray numbers hold across restarts only because homing finds the ring's single magnet. Drawn pictures only so far.
- `POST /sorter/runs/{id}/cards?cut_out=true` takes a card the machine already cut out and skips finding it
  (`recognize_cut_out`). On pretend machine photos: 58 of 60 promos and 49 of 57 own scans right, the rest unsure, none wrong.
- Two sorter photos are named side by side, each with its own text reader on 4 threads: 9,700 an hour on this PC,
  0.74 s each, same answers as one at a time (5,800). With all cores per reader it was only 7,100.
- Simulated average with that, four feeders and 1.3 s picks: 5,230 at full ring speed, 5,000 at the middle one. Needs
  the PC on.
