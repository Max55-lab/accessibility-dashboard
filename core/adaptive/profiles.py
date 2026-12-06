"""Versioned profile validation for adaptive accessibility settings."""

from __future__ import annotations

import math
import re
from copy import deepcopy
from typing import Any, Dict


class ProfileValidationError(ValueError):
    """Raised when a profile is malformed or contains unsafe settings."""


_SECRET_KEYS = {"password", "passwd", "token", "secret", "api_key", "apikey", "recovery_key"}
_ALLOWED_RISKS = {"low", "medium", "high"}


def _validate_json_value(value: Any, path: str, depth: int = 0) -> None:
    if depth > 12:
        raise ProfileValidationError(f"{path}: nesting limit exceeded")
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ProfileValidationError(f"{path}: non-finite numbers are not allowed")
        return
    if isinstance(value, list):
        if len(value) > 500:
            raise ProfileValidationError(f"{path}: list is too large")
        for index, item in enumerate(value):
            _validate_json_value(item, f"{path}[{index}]", depth + 1)
        return
    if isinstance(value, dict):
        if len(value) > 500:
            raise ProfileValidationError(f"{path}: object is too large")
        for key, item in value.items():
            key_text = str(key)
            if key_text.casefold() in _SECRET_KEYS:
                raise ProfileValidationError(f"{path}.{key_text}: credentials/secrets must not be stored in profiles")
            _validate_json_value(item, f"{path}.{key_text}", depth + 1)
        return
    raise ProfileValidationError(f"{path}: unsupported value type {type(value).__name__}")


def _validate_module_settings(settings: Any, path: str) -> Dict[str, Dict[str, Any]]:
    if not isinstance(settings, dict):
        raise ProfileValidationError(f"{path} must be an object")
    clean: Dict[str, Dict[str, Any]] = {}
    for module_id, values in settings.items():
        module_name = str(module_id).strip()
        if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", module_name):
            raise ProfileValidationError(f"{path}: invalid module id {module_id!r}")
        if not isinstance(values, dict):
            raise ProfileValidationError(f"{path}.{module_name} must be an object")
        if "enabled" in values:
            raise ProfileValidationError(
                f"{path}.{module_name}.enabled is forbidden: selecting a profile must never start a device or module"
            )
        _validate_json_value(values, f"{path}.{module_name}")
        clean[module_name] = deepcopy(values)
    return clean


def validate_profile(profile: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and return a defensive, normalized copy of a v1 profile."""
    if not isinstance(profile, dict):
        raise ProfileValidationError("profile must be an object")
    version = profile.get("schema_version", 1)
    if version != 1:
        raise ProfileValidationError(f"unsupported schema_version: {version!r}")
    profile_id = str(profile.get("profile_id", "")).strip()
    name = str(profile.get("name", "")).strip()
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", profile_id):
        raise ProfileValidationError("profile_id must contain 1-80 letters, numbers, '.', '_' or '-'")
    if not name or len(name) > 100:
        raise ProfileValidationError("name must contain 1-100 characters")

    preferences = profile.get("preferences", {})
    if not isinstance(preferences, dict):
        raise ProfileValidationError("preferences must be an object")
    _validate_json_value(preferences, "preferences")

    enabled_capabilities = profile.get("enabled_capabilities", [])
    if not isinstance(enabled_capabilities, list) or any(not isinstance(item, str) or not item.strip() for item in enabled_capabilities):
        raise ProfileValidationError("enabled_capabilities must be a list of non-empty capability ids")
    if len(set(enabled_capabilities)) != len(enabled_capabilities):
        raise ProfileValidationError("enabled_capabilities must not contain duplicates")

    module_settings = _validate_module_settings(profile.get("module_settings", {}), "module_settings")
    rules = profile.get("context_rules", [])
    if not isinstance(rules, list):
        raise ProfileValidationError("context_rules must be a list")
    if len(rules) > 100:
        raise ProfileValidationError("context_rules contains too many rules")
    normalized_rules = []
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise ProfileValidationError(f"context_rules[{index}] must be an object")
        app_contains = str(rule.get("app_contains", "")).strip().casefold()
        if not app_contains:
            raise ProfileValidationError(f"context_rules[{index}].app_contains is required")
        risk = str(rule.get("risk", "medium")).lower()
        if risk not in _ALLOWED_RISKS:
            raise ProfileValidationError(f"context_rules[{index}].risk must be low, medium or high")
        rule_settings = _validate_module_settings(rule.get("module_settings", {}), f"context_rules[{index}].module_settings")
        normalized_rules.append({
            "id": str(rule.get("id") or f"rule-{index + 1}"),
            "app_contains": app_contains,
            "approved": bool(rule.get("approved", False)),
            "risk": risk,
            "module_settings": rule_settings,
        })

    requires_confirmation = profile.get("requires_confirmation", True)
    if not isinstance(requires_confirmation, bool):
        raise ProfileValidationError("requires_confirmation must be a boolean")

    normalized = {
        "schema_version": 1,
        "profile_id": profile_id,
        "name": name,
        "preferences": deepcopy(preferences),
        "enabled_capabilities": list(enabled_capabilities),
        "module_settings": module_settings,
        "context_rules": normalized_rules,
        "requires_confirmation": requires_confirmation,
    }
    _validate_json_value(normalized, "profile")
    return normalized
