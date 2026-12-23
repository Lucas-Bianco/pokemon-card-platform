import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MoverBars, SetBars } from "../components/viz";
import type { Allocation, PortfolioItem } from "../api/types";

const alloc: Allocation[] = [
  { set_id: "a", set_name: "Base", market_value: 600, cost_basis: 400, item_count: 3 },
  { set_id: "b", set_name: "Jungle", market_value: 400, cost_basis: 300, item_count: 2 },
];
const gainers: PortfolioItem[] = [
  { id: 1, card_id: "a1", card_name: "Charizard", set_id: "a", set_name: "Base", variant: "normal", quantity: 1, acquired_price: 100, acquired_at: null, condition: null, notes: null, market_price: 250, market_source: "tcg", market_source_updated_at: null, unrealized: 150, priced: true },
];

describe("SetBars", () => {
  it("lists sets by worth, largest first", () => {
    const { container } = render(<SetBars allocation={[alloc[1], alloc[0]]} />);
    expect([...container.querySelectorAll(".mover-name")].map((e) => e.textContent)).toEqual(["Base", "Jungle"]);
    expect(container.textContent).toContain("$600");
  });
  it("counts unpriced sets instead of drawing them as $0", () => {
    const { container } = render(<SetBars allocation={[alloc[0], { ...alloc[1], market_value: 0 }]} />);
    expect(container.textContent).toContain("1 set has no price yet");
    expect(container.textContent).not.toContain("$0");
  });
});

describe("MoverBars", () => {
  it("renders a mover row", () => {
    const { container } = render(<MoverBars items={gainers} kind="gainers" />);
    expect(container.textContent).toContain("Charizard");
    expect(container.textContent).toContain("$150");
  });
  it("renders an honest empty note when no movers", () => {
    const { container } = render(<MoverBars items={[]} kind="losers" />);
    expect(container.textContent).toContain("No losers yet.");
  });
});