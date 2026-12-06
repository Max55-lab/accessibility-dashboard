# NEXUS ACCESS Browser Companion 0.1.0

Chromium Manifest V3 extension prototype. User explicitly activates it for the current tab using `activeTab`; it does not request permanent access to every website. It provides local page structure summary, heading and control traversal, optional browser speech synthesis, and heuristic highlighting of visible controls without a detected accessible name. No network calls, telemetry, browsing history, or page-content persistence are implemented.

## Install Chrome / Edge
1. Open `chrome://extensions` or `edge://extensions`.
2. Enable Developer mode.
3. Click Load unpacked.
4. Select this folder.
5. On an ordinary webpage, click the extension icon and Enable page assistant.

Shortcuts: Alt+Shift+H previous heading; Alt+Shift+J next heading; Alt+Shift+K next visible control; Escape stops speech.

Limitations: not a full WCAG audit, screen reader, or certification. DOM scripts cannot always inspect the browser accessibility tree. PDF/internal/protected pages may block injection. Firefox and Safari packaging are not included.
