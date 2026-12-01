"""PyQt6 dashboard UI.

UI code subscribes to the framework-agnostic event bus through
:class:`ui.event_bridge.QtEventBridge`; adapters are never imported here by
concrete class, only passed in as ``ModuleBase`` instances.
"""
