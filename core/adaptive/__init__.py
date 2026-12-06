"""NEXUS ACCESS adaptive configuration services.

The package is intentionally framework-agnostic and has no Qt dependency.
"""

from core.adaptive.capabilities import Capability, CapabilityRegistry, CapabilityState
from core.adaptive.engine import AdaptiveEngine, AdaptationProposal
from core.adaptive.profiles import ProfileValidationError, validate_profile

__all__ = [
    "AdaptiveEngine",
    "AdaptationProposal",
    "Capability",
    "CapabilityRegistry",
    "CapabilityState",
    "ProfileValidationError",
    "validate_profile",
]
