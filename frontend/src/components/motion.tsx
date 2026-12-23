import type { Variants } from "framer-motion";

// Lists appear as they are: no staggered fade-in on every screen. The names stay
// because the list components share them; motion that answers a tap (whileTap, the
// sheets) lives with the component that is tapped.
export const staggerContainer: Variants = { hidden: {}, show: {} };
export const staggerItem: Variants = { hidden: {}, show: {} };
