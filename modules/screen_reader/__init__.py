"""ScreenReader adapter package.

Reference concepts:

* ``nvaccess/nvda`` -- Windows UI Automation focus, accessible roles/states.
* ``GNOME/orca`` -- Linux AT-SPI accessibility tree traversal and events.
* ``tollwerk/speakable`` -- lightweight, pluggable text-to-speech delivery.

Each OS backend implements the same small protocol; if no native API is
available, the Qt fallback exposes focus information from the dashboard's own
widgets so the feature is still demonstrable and testable.
"""
