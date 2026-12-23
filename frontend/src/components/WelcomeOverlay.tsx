import { motion } from "framer-motion";

// First-run onboarding overlay (Key mode). A brand-new user lands on a bare
// camera with no explanation of the scan → value → vault/binder loop; this
// surfaces that loop exactly once, the first time they reach Scan. Gated by
// lib/welcome.ts so it never nags, and dismissed by either the primary action
// or a Skip link — both call onDismiss (AppShell sets the flag + unmounts).
//
// The dismiss button is deliberately "Start scanning", NOT "Scan": the
// do-not-break contract requires exactly one button labeled "Scan" (the nav
// tab) across the whole app, so no other surface may reuse that label.
export default function WelcomeOverlay({ onDismiss }: { onDismiss: () => void }) {
  return (
    <div
      className="welcome-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="welcome-title"
    >
      <motion.div
        className="welcome-card"
        initial={{ opacity: 0, scale: 0.96, y: 8 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ duration: 0.18, ease: "easeOut" }}
      >
        <h2 id="welcome-title">Welcome to Card Scan</h2>
        <ol className="welcome-steps">
          <li>
            <strong>Scan a card.</strong> Line it up in the frame and tap the button.
          </li>
          <li>
            <strong>See what it is and what it sells for.</strong> If the app is not sure, it asks
            you.
          </li>
          <li>
            <strong>Add it to My cards.</strong> It goes in the next pocket of your binder.
          </li>
        </ol>

        <div className="welcome-actions">
          <button className="primary" onClick={onDismiss}>
            Start scanning
          </button>
          <button className="link" onClick={onDismiss}>
            Skip
          </button>
        </div>
      </motion.div>
    </div>
  );
}