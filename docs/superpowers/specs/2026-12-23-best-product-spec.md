# Card Scan: product spec

Date: 2026-12-23. Status: **direction set by Lucas the same day** (see Decisions). Items marked *Built* are in the code.

## The goal

Point a phone at a card, get the right card and a price you can trust, and always know what you own, what it is worth
and where it is.

"Best" here means four things we can measure: it is never confidently wrong, its prices are from today, adding a card
takes seconds, and your data is yours. It does not mean the longest feature list.

## Where it stands (checked 2026-12-23)

| Area | Result | Verdict |
|---|---|---|
| Live app | Home page, install files and data all answer, from the PC and through the phone's address | Working |
| Backend reads | 46 of 50 read endpoints returned data; the other 4 correctly refused a made-up test value | Working |
| Screens | All 17 open at phone size with no errors and no sideways scroll (newest code, on a test copy) | Working |
| Tests | 1,066 backend and 496 frontend pass | Working |
| Database | Integrity check clean, no broken links between records, no missing scan photos | Working |
| Safety | A write from another website is refused (403) | Working |
| Backup and restore | A copy of a real backup restored in full. Restore is built but not live | Works, not live |
| Recognition | 47 labelled scans: 33 answered, all 33 right. 13 "not sure", 1 not found. Right card in the top 3 for 45 | Good, small sample |
| Speed | Half of scans take under 0.62 s on the PC, 95% under 1.02 s | Good |
| **Prices** | **The source stopped updating on 2026-10-15.** 2 of 5 test requests also failed | **Broken upstream** |
| **Price history** | Prices were saved on only 4 days, so there is no useful chart | **Weak** |
| **eBay features** | Card deals, sealed deals and sold prices have no eBay key, so they show nothing | **Not connected** |
| Catalog | 50 of 20,776 cards cannot be scanned: their pictures no longer exist at the source (48 are McDonald's promos) | Small gap |
| Printings | No holding has had its printing confirmed yet, so a reverse holo may carry the regular price | Needs Lucas |
| Tap targets | Retail prices, now Sealed products, had 48 controls under 36 px. *Fixed 2026-12-25* | Good |

Not checked: the real phone camera, a real binder page, and push alerts reaching the phone.

33 right out of 33 is not proof of perfection. With a sample that small the true error rate could still be about 9%.
Many labels also came from confirming the app's own answer, which makes hard cards under-represented.

## The rivals

| App | What it does well | Where we can win |
|---|---|---|
| Collectr | 4.9 stars from about 73,000 ratings; raw, graded and sealed; 200,000+ products; price alerts | Unlimited scans and export cost $7.99 a month or $59.99 a year. Reviews complain about the scan limit and missing cards |
| Dex, PokeCardex, Eyevo | Pokemon-focused; some work offline, some cover Japanese cards | Free limits, or export behind payment |
| FoilSnap | Claims to detect foil | iPhone only |

We already have free unlimited scans, free export, and "not sure" instead of a wrong guess. We are behind on fresh
prices, price charts, graded values, offline use and Japanese cards.

Sources: [Collectr on the App Store](https://apps.apple.com/us/app/id1603892248);
[Eyevo's comparison](https://eyevotcg.com/blog/best-pokemon-card-scanner-apps-2026/), written by a competitor, so its
claims are unverified.

## Rules that do not change

1. Never confidently wrong. Unsure means showing choices.
2. Never invent a price. No price shows as a dash and is left out of totals.
3. Every price shows its source and date. Dollars and euros are never mixed.
4. Photos and collections stay on the owner's device unless they choose otherwise.
5. Nothing is deleted without a way back.

## The plan

Each stage ships alone and is useful alone. A stage is finished when its measures pass, not when its code is written.

### Stage 1: prices you can trust (first)

Everything about value rests on this, and it is the one thing broken today.

- **1.1 New main price source: TCGdex.** *Built.* It relays TCGplayer dollars and Cardmarket euros and needs no key. Tested
  today: all 43 holdings matched; 40 had a price dated today; 5 of the 7 with no price gained one. In 200 random cards
  from the sets that match directly, 188 had a December price and 10 had no dollar price.
  - Built as a second `PriceProvider`, still saved with source `tcgplayer`, plus a record of who relayed it.
  - Checked against the whole catalog: 20,560 of 20,776 cards matched on number and name before spelling fixes
    ("LV.X", "★"). A match counts only when both agree. Otherwise there is no price from this source.
  - The current source stays as the fallback. The newest dated price wins; two sources are never averaged.
  - If both fail for 3 days, the app says so.
- **1.2 A daily price check** for owned, wanted and watched cards. *Built.* It runs inside the app on the PC and catches
  up when the PC was off.
- **1.3 Value over time**, once there are at least 7 days of prices. Gaps show as gaps.
- **1.4 A daily automatic backup**, only when something of yours changed, or after a week. *Built.* It stops at 3 GB and
  says so. Backups are never deleted automatically.
- **1.5 Price alerts that work without eBay.** *Built.* A price target now goes by the daily market price.
- **1.6 A second copy of each backup on the Raspberry Pi**, so a dead PC drive loses nothing. Needs a yes.

**Done when:** at least 95% of priced holdings are under 3 days old for 14 days in a row; no wrong card in a 200-card
mapping check; every price still shows its source and date.

**Risk:** TCGdex publishes no usage terms on its pricing page. It is fine to try for personal use, but the terms must
be settled before Stage 5. TCGCSV, updated daily, is the backup plan.

### Stage 2: scanning you can trust

- **2.1 A bigger answer key.** Label the 68 waiting scans in Check old scans, then add new ones, up to 200. Include
  hard cards: sleeves, glare, foils, old sets, promos.
- **2.2 Test the binder page for real**, then fix what fails.
- **2.0 The second look.** *Built 2026-12-25.* Every scan is lined up with the official pictures, and the
  printed number or name must agree. Answered scans went from 71 to 103 of 119, with no wrong answer found. It
  also handles cards in a hand, upside down or without a clear outline.
- **2.3 Corner close-up.** *Less needed since 2.0: what is left is mostly true twins and very blurry photos.* When the app is unsure, ask for a close photo of the number instead of a longer list.
- **2.4 Ask regular or reverse holo while the card is in hand**, only when the set has both. No guessing from a photo.
  *Built: asked right after the card is added, and skipping it is fine.*
- **2.5 The 50 missing cards:** find pictures elsewhere, or tell the user plainly that they cannot be scanned.
- **2.6 Look-alike list:** precompute cards with near-identical art, so the app knows when to ask for the number.

**Done when:** zero confident mistakes on 200 labelled scans; the app answers at least 85% without asking (70% today);
a nine-card page gets at least 8 right and none confidently wrong. Showing under 1% error with real confidence takes
about 300 confident answers, so we do not claim that before then.

### Stage 3: the best place to keep a collection

- **3.1 Graded cards.** Company, grade and certificate number, valued by grade. Until a graded price source is
  connected, the owner types the value.
- **3.2 Faster adding.** *Built 2026-12-25 as Stack; the 60-second target is not yet measured on a phone.* Keep the camera open and add card after card, with undo. Target: 10 cards in 60 seconds.
- **3.3 What changed.** One weekly summary: biggest moves, new alerts, sets nearly finished.
- **3.4 Trade check.** *Built 2026-12-25.* Two sides, the total of each, and the difference, with price dates.
- **3.5 Insurance list.** A printable list with photos, values and dates.
- **3.6 Offline.** The collection opens with no connection, clearly marked with its last update. Scans wait in a queue.
- **3.8 Sealed products.** *Built 2026-12-25.* All 3,009 English sealed products on TCGplayer, prices updated daily,
  and purchases valued. Not covered: Japanese products, store prices, sealed in the collection total.
- **3.7 Tidy up.** Larger controls on Retail prices (*done*), a short help page, and a README that no longer implies sold prices
  are connected.

**Done when:** 10 cards are added in under 60 seconds on a real phone; the collection opens offline; every control is
at least 44 px tall.

### Stage 4: buying and selling

The eBay screens, buttons and sales blocks are hidden until this stage (`features.ebay`). *Built.*

- **4.1 Connect eBay.** Lucas makes the developer account and key. Listings come first. Whether real sold prices are
  available to a new key must be checked before promising them.
- **4.2 Deal alerts** for wanted cards, with postage in the comparison.
- **4.3 Sell helper.** What it fetched recently, fees taken off, and how strong the evidence is. Never a forecast.

**Done when:** in 50 checked alerts, at least 45 are the right card, printing and condition.

### The bulk sorter (alongside stages 2 to 4)

Lucas may connect the app to his card sorter: a feeder, a fixed camera and gates that drop each card in a bin.

- **The app decides, the machine moves.** The sorter sends one photo and gets back one bin and the reason. Motors and
  sensors stay in the sorter's own code.
- **One new call:** a photo and a rule set in; bin, card, price with its date, and reason out. A card is never decided
  twice: each photo carries its own id, so a retry gets the same answer.
- **Rules chosen in the app:** by set, by value (for example, over $1), by type, or "keep or bulk".
- **When unsure, the "check me" bin.** So do unpriced cards when sorting by value. Never a guess.
- **A run log:** every card, its photo and its bin, with one tap to add the run to the collection.
- **Speed:** recognition takes about 0.6 s a card today, so the feeder will probably be the limit. Not tested on a
  machine yet.
- **Before building:** what the sorter has now (camera, controller, number of bins) and which rule matters most.

**Done when:** 200 cards run with none confidently in the wrong bin, and at most 15% in "check me".

### Where it runs

The app stays on the PC for now, because recognition uses its graphics card. The Pi has room (48 GB free, about 6 GB of
free memory), so its first job is holding backup copies. Moving the whole app there would let it work with the PC off;
that needs a speed test of recognition on the Pi first.

### Stage 5: other people can use it (optional)

Only if Lucas wants it to be a public product. It changes how the app is built, so it is its own project.

- Recognition on the phone, or a hosted server. Today it needs Lucas's PC to be on.
- Accounts, sync, privacy policy, deleting an account, support, and hosting costs.
- Written permission or clear terms for prices and card images, and a check on using the Pokemon name.
- Japanese cards, then other games. Each needs its own catalog and its own accuracy test.

**Go or no-go:** ten collectors use it for a month and at least six are still scanning in week four.

## What we will not build

- A grade predicted from a photo, or a "real or fake" verdict. Earlier tests here did not support either.
- Price predictions.
- A feed, a marketplace or random packs.

## Decisions

1. **Who is it for?** Decided: mainly Lucas, but usable by others, and possibly driving the bulk sorter. So nothing may
   depend on his PC's paths or accounts, and setup must be written down.
2. **Daily jobs:** Decided: yes, with a few GB to work in.
3. **eBay:** Decided: hidden until Stage 4.
4. **Open:** keep a second copy of the backups on the Pi?

## Things only Lucas can do

Label the 68 old scans, answer the 21 printing questions, photograph one binder page, enter the grade and value of any
graded card, and keep one backup off this PC.
