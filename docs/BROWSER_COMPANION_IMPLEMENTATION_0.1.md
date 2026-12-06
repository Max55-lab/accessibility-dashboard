# Browser Companion 0.1

Separate Chromium Manifest V3 extension under `integrations/browser_companion/`. Uses explicit active-tab activation and a Shadow DOM toolbar. It provides local page structure summary, heading/control navigation, browser speech synthesis, and heuristic unnamed-control highlighting. It makes no network calls and stores no page content.

A browser extension is the correct boundary for inspecting web DOM and ARIA semantics; the desktop PyQt application cannot generically inspect arbitrary browser tabs. A narrowly scoped native-messaging bridge is a later milestone, not implemented.

Not implemented: axe-core/Lighthouse adapters, native messaging, Firefox/Safari packaging, complete ARIA APG guidance, full screen-reader behavior, or browser accessibility-tree inspection.
