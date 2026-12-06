# NEXUS ACCESS — Increment v4: Browser Companion

Date: 2026-12-05

## Delivered

- Added `integrations/browser_companion/`, a Chromium Manifest V3 extension prototype.
- Uses `activeTab` and `scripting`; it does not request permanent access to all websites.
- Requires the user to activate the assistant for the current tab.
- Provides a local page summary, heading navigation, visible interactive-control navigation, browser speech synthesis, and heuristic highlighting of controls without a detected accessible name.
- Uses Shadow DOM to reduce collisions with website CSS.
- No network calls, telemetry, browsing-history collection, or persistence of page text are implemented.
- Added installation instructions and implementation/roadmap notes.

## Validation performed

- Extension manifest parses as JSON: passed.
- `node --check` for `content.js` and `popup.js`: passed.
- Python `compileall` across core, modules, UI, tests, tools and `main.py`: passed.
- Selected non-Qt Python tests: **112 passed, 4 skipped**.
- A broader selected run reported 151 passed, 4 skipped and 6 failures in Qt-dependent test cases because PyQt6 is absent from this Linux sandbox. Five additional Qt-dependent test modules cannot be collected without PyQt6.
- ZIP integrity is checked after packaging.

## Not verified

- Actual Chrome/Edge extension loading and interaction in a desktop browser.
- Firefox or Safari extension packaging.
- axe-core, Lighthouse, Accessibility Insights, or native-messaging integration.
- Connection from browser extension to the PyQt desktop application.
- Windows/macOS/Linux end-to-end behavior, screen-reader interoperability, or assistive-technology testing.

## Security and accessibility notes

The page-name scan is heuristic: page scripts cannot inspect every accessible name available through the browser accessibility tree. A clean scan is not proof of WCAG conformance. Speech synthesis voice locality depends on browser/OS configuration. The extension does not bypass browser, site, or operating-system restrictions.

## Install

Chrome/Edge: open `chrome://extensions` or `edge://extensions`, enable Developer mode, choose Load unpacked, and select `integrations/browser_companion`. On a normal webpage, click the extension icon and then **Enable page assistant**.
