"""The pages of the window, in sidebar order.

Each builder takes the window and fills in its widgets plus the handlers that
connect them, so ``main_window`` only has to wire the pages together.
"""

from __future__ import annotations

from sidro.ui.pages.apps import build_apps_page
from sidro.ui.pages.cognitive import build_cognitive_page
from sidro.ui.pages.display import build_display_page
from sidro.ui.pages.help import build_help_page, tutorial_text
from sidro.ui.pages.input import build_input_page
from sidro.ui.pages.reading import build_reading_page
from sidro.ui.pages.start import build_start_page
from sidro.ui.pages.tools import build_tools_page
from sidro.ui.pages.web import build_web_page

# (page key, sidebar label, builder) - the one place page order is defined.
PAGE_BUILDERS = [
    ("start", "Start here", build_start_page),
    ("input", "Hands-free input", build_input_page),
    ("apps", "Apps & windows", build_apps_page),
    ("web", "Web & browsing", build_web_page),
    ("read", "Read aloud", build_reading_page),
    ("cognitive", "Cognitive support", build_cognitive_page),
    ("display", "Display & comfort", build_display_page),
    ("tools", "External tools", build_tools_page),
    ("help", "Tutorial & help", build_help_page),
]

PAGES = {key: index for index, (key, _label, _build) in enumerate(PAGE_BUILDERS)}

__all__ = [
    "PAGE_BUILDERS",
    "PAGES",
    "build_apps_page",
    "build_cognitive_page",
    "build_display_page",
    "build_help_page",
    "build_input_page",
    "build_reading_page",
    "build_start_page",
    "build_tools_page",
    "build_web_page",
    "tutorial_text",
]
