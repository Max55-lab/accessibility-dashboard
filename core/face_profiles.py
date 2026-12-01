"""Offline face signatures used only to pick a saved user profile.

This is a *convenience* matcher for a shared computer, not authentication.
It stores a small numeric vector per person (never an image), compares it with
cosine similarity and publishes ``user.switch`` when somebody is recognised.
Selecting a person only reapplies module *settings*: :class:`UserProfiles`
strips the ``enabled`` flag, so no camera, microphone or application is started
as a side effect of seeing a face.

Privacy rules enforced here:

* the camera is opened only after ``general.consent_camera`` **and**
  ``general.face_profiles_enabled`` are both true;
* MediaPipe is never allowed to download a model (``allow_download=False``);
* the camera-active indicator is published around every capture and always
  cleared, including on failure;
* ``clear()`` removes every signature and is called by the "delete all local
  data" action.

Bus topics::

    face.enroll     {"name"}   -> capture a few frames and save a signature
    face.recognize  {}         -> one-shot match; publishes face.result/user.switch
    face.candidate  {"name", "label", "score"} -> startup match awaiting confirmation
    face.confirm    {"name", "accepted"} -> resolve a pending startup candidate
    face.delete     {"name"}   -> forget one signature
    face.enabled    {"enabled"} -> toggle the opt-in at runtime
    face.state      payload with enabled/consent/busy/profiles/last message
    face.result     {"name", "score", "pending"}
"""

from __future__ import annotations

import json
import math
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from core.event_bus import EventBus
from core.errors import DependencyMissingError, DeviceUnavailableError
from core.services import SERVICES

Face = List[Tuple[float, float]]
Vector = List[float]

# Stable facial geometry only: face oval, brows, nose bridge/tip, eye corners
# and lips.  Iris landmarks (468+) are excluded because blinking would change
# the signature.  All indices exist in both legacy (468) and Tasks (478)
# MediaPipe landmark sets, so no model upgrade is required.
_LANDMARK_CANDIDATES: Tuple[int, ...] = (
    10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288,
    397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136,
    172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109,
    70, 63, 105, 66, 107, 336, 296, 334, 293, 300,
    168, 6, 197, 195, 5, 4, 1, 19, 94, 2, 98, 327,
    33, 133, 159, 145, 158, 153, 144, 362, 263, 386,
    374, 387, 373, 380, 381,
    61, 291, 39, 181, 0, 17, 314, 405, 321, 375, 78, 308, 95, 88, 178,
)
LANDMARK_INDICES: Tuple[int, ...] = tuple(dict.fromkeys(_LANDMARK_CANDIDATES))
NOSE_TIP = 1


def _key(name: object) -> str:
    """Use the same profile key as ``UserProfiles`` (case/space insensitive)."""

    return re.sub(r"\s+", " ", str(name or "")).strip().casefold()


def embedding(landmarks: Optional[Sequence[Tuple[float, float]]]) -> Optional[Vector]:
    """Build a translation- and scale-invariant L2-normalised signature."""

    if landmarks is None or len(landmarks) <= max(LANDMARK_INDICES):
        return None
    xs = [float(point[0]) for point in landmarks]
    ys = [float(point[1]) for point in landmarks]
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1e-6)
    centre_x, centre_y = landmarks[NOSE_TIP]
    raw: List[float] = []
    for index in LANDMARK_INDICES:
        x, y = landmarks[index]
        raw.append((float(x) - float(centre_x)) / span)
        raw.append((float(y) - float(centre_y)) / span)
    norm = math.sqrt(sum(value * value for value in raw))
    if norm < 1e-9:
        return None
    return [round(value / norm, 6) for value in raw]


def average(vectors: Sequence[Vector]) -> Optional[Vector]:
    """Average several signatures of the same person into one stable vector."""

    usable = [vector for vector in vectors if vector]
    if not usable:
        return None
    length = len(usable[0])
    if any(len(vector) != length for vector in usable):
        return None
    raw = [sum(vector[index] for vector in usable) / len(usable) for index in range(length)]
    norm = math.sqrt(sum(value * value for value in raw))
    if norm < 1e-9:
        return None
    return [value / norm for value in raw]


def similarity(left: Sequence[float], right: Sequence[float]) -> float:
    """Cosine similarity; both stored vectors are already unit length."""

    if len(left) != len(right) or not left:
        return 0.0
    return float(sum(a * b for a, b in zip(left, right)))


class FaceProfiles:
    """Local face signatures mapped to existing ``UserProfiles`` entries."""

    def __init__(
        self,
        bus: EventBus,
        config: Optional[Dict[str, Any]] = None,
        path: str | Path = "assets/face_profiles.json",
        processor: Any = None,
        camera_open: Any = None,
    ) -> None:
        self.bus = bus
        self.config = config if config is not None else {}
        self.path = Path(path).expanduser()
        if not self.path.is_absolute():
            self.path = Path(__file__).resolve().parents[1] / self.path
        self._processor = processor  # injectable for offline tests
        self._camera_open = camera_open or self._open_camera
        self._last_message = ""
        self._busy = False
        self._worker: Optional[threading.Thread] = None
        self._lock = threading.RLock()
        data = self._load()
        self.profiles: Dict[str, Dict[str, Any]] = data
        self._unsubscribe = (
            bus.subscribe("face.enroll", self._on_enroll),
            bus.subscribe("face.recognize", self._on_recognize),
            bus.subscribe("face.confirm", self._on_confirm),
            bus.subscribe("face.delete", self._on_delete),
            bus.subscribe("face.enabled", self._on_enabled),
            bus.subscribe("user.delete", self._on_user_delete),
        )
        self.publish_state()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _load(self) -> Dict[str, Dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            entries = data.get("profiles", data) if isinstance(data, dict) else {}
            if isinstance(entries, dict):
                return {
                    _key(name): {
                        "name": str(entry.get("name") or name),
                        "embedding": [
                            float(value) for value in entry.get("embedding", [])
                        ],
                        "samples": int(entry.get("samples", 0)),
                    }
                    for name, entry in entries.items()
                    if isinstance(entry, dict) and isinstance(entry.get("embedding"), list)
                }
        except (OSError, ValueError, TypeError):
            pass
        return {}

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"version": 1, "profiles": self.profiles}
            self.path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError as exc:
            self.bus.warning("Face profiles", f"Could not save face signatures: {exc}")

    # ------------------------------------------------------------------
    # Settings and status
    # ------------------------------------------------------------------
    def _general(self) -> Dict[str, Any]:
        section = self.config.get("general", {}) if isinstance(self.config, dict) else {}
        return section if isinstance(section, dict) else {}

    @property
    def enabled(self) -> bool:
        return bool(self._general().get("face_profiles_enabled", False))

    @property
    def busy(self) -> bool:
        with self._lock:
            return bool(self._busy)

    def _set_busy(self, value: bool) -> None:
        with self._lock:
            self._busy = bool(value)

    @staticmethod
    def _safe_camera_index(value: object, default: int = 0) -> int:
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return default

    def _configured_camera_index(self) -> int:
        modules = self.config.get("modules", {}) if isinstance(self.config, dict) else {}
        eye = modules.get("eye", {}) if isinstance(modules, dict) else {}
        return self._safe_camera_index(eye.get("camera_index", 0) if isinstance(eye, dict) else 0)

    def _gate(self, require_profiles: bool = False) -> str:
        """Return a user-facing reason why capture is not allowed, or ''."""

        if not self.enabled:
            return "Prepoznavanje lica nije uključeno u postavkama."
        if not self._general().get("consent_camera", False):
            return "Prvo dozvoli kameru na stranici Privatnost i pristanak."
        if require_profiles and not self.profiles:
            return "Nema snimljenih lica. Prvo snimi lice za postojeći profil."
        eye = SERVICES.get("eye")
        if eye is not None and getattr(eye, "is_running", False):
            index = self._configured_camera_index()
            eye_index = index
            settings = eye.effective_settings() if hasattr(eye, "effective_settings") else {}
            if isinstance(settings, dict):
                eye_index = self._safe_camera_index(
                    settings.get("camera_index", index), default=index
                )
            if eye_index == index:
                return (
                    "Kamera se već koristi za praćenje očiju. "
                    "Zaustavi Eye Tracking pa pokušaj ponovo."
                )
        return ""

    def state_payload(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "consent": bool(self._general().get("consent_camera", False)),
            "recognize_on_start": bool(
                self._general().get("face_recognize_on_start", False)
            ),
            "confirm_on_start": bool(
                self._general().get("face_confirm_on_start", True)
            ),
            "busy": self.busy,
            "profiles": [
                {"id": key, "name": str(entry.get("name") or key)}
                for key, entry in sorted(self.profiles.items())
            ],
            "message": self._last_message,
        }

    def publish_state(self, message: str = "", speak: bool = True) -> None:
        if message:
            self._last_message = message
        self.bus.publish("face.state", self.state_payload())
        if message and speak:
            self.bus.publish("reader.say", {"text": message})

    def _start_worker(self, action: str, target: Callable[[], None]) -> bool:
        """Run capture on a background thread so the GUI stays responsive."""

        with self._lock:
            if self._busy:
                self.publish_state("Prepoznavanje lica je već u toku.")
                return False
            self._busy = True
            self._worker = threading.Thread(
                target=self._run_worker, args=(action, target), name="FaceProfiles", daemon=True
            )
            self._worker.start()
        return True

    def _run_worker(self, action: str, target: Callable[[], None]) -> None:
        try:
            target()
        except Exception as exc:  # pragma: no cover - defensive boundary
            self.bus.error("Face profiles", f"{action} failed: {exc}", exc)
            self.publish_state(f"Greška pri prepoznavanju lica: {exc}")
        finally:
            self._set_busy(False)
            self.bus.publish("face.state", self.state_payload())

    # ------------------------------------------------------------------
    # Frame capture
    # ------------------------------------------------------------------
    @staticmethod
    def _open_camera(index: int) -> Any:
        try:
            import cv2
        except Exception as exc:
            raise DependencyMissingError(
                "opencv-python", "Run: pip install opencv-python"
            ) from exc
        import platform

        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else 0
        capture = cv2.VideoCapture(index, backend)
        if not capture.isOpened():
            capture.release()
            raise DeviceUnavailableError(
                f"webcam #{index}", "Check the camera and try another camera index."
            )
        return capture

    def _make_processor(self) -> Any:
        # Lazy import: the face feature must stay importable when MediaPipe and
        # its model are absent (the UI still shows the enrolled profile list).
        from modules.eye_tracker.camera import GazeProcessor

        eye = self.config.get("modules", {}).get("eye", {}) if isinstance(self.config, dict) else {}
        model_path = eye.get("model_path") or None if isinstance(eye, dict) else None
        return GazeProcessor(model_path=model_path, allow_download=False)

    def capture(self, count: Optional[int] = None) -> List[Face]:
        """Grab a handful of landmark sets, with the camera indicator visible."""

        reason = self._gate()
        if reason:
            self.publish_state(reason)
            return []
        general = self._general()
        wanted = int(general.get("face_samples", 5)) if count is None else max(1, int(count))
        index = self._configured_camera_index()
        processor = self._processor if self._processor is not None else self._make_processor()
        owns_processor = self._processor is None
        capture: Any = None
        faces: List[Face] = []
        self.bus.publish("privacy.indicator", {"kind": "camera", "active": True})
        try:
            capture = self._camera_open(index)
            attempts = max(wanted * 3, wanted)
            for attempt in range(attempts):  # tolerate frames without a detected face
                ok, frame = capture.read()
                if not ok:
                    break
                landmarks = processor.landmarks(frame)
                if landmarks:
                    faces.append([(float(x), float(y)) for x, y in landmarks])
                    self.publish_state(
                        f"Snimanje lica: {len(faces)}/{wanted}.", speak=False
                    )
                    if len(faces) >= wanted:
                        break
                elif attempt % 3 == 0:
                    self.publish_state(
                        f"Tražim lice… ({len(faces)}/{wanted})", speak=False
                    )
                time.sleep(0.05)
        except (DependencyMissingError, DeviceUnavailableError) as exc:
            self.publish_state(str(exc))
            return []
        except Exception as exc:  # pragma: no cover - defensive device boundary
            self.bus.error("Face profiles", f"Camera capture failed: {exc}", exc)
            self.publish_state(f"Kamera nije dostupna: {exc}")
            return []
        finally:
            self.bus.publish("privacy.indicator", {"kind": "camera", "active": False})
            if capture is not None:
                try:
                    capture.release()
                except Exception:  # pragma: no cover - fake devices may differ
                    pass
            if owns_processor and hasattr(processor, "close"):
                try:
                    processor.close()
                except Exception:  # pragma: no cover
                    pass
        if not faces:
            self.publish_state("Lice nije detektovano. Pogledaj kameru i pokušaj ponovo.")
        return faces

    # ------------------------------------------------------------------
    # Enrollment and recognition
    # ------------------------------------------------------------------
    def enroll(self, name: str, faces: Optional[List[Face]] = None) -> bool:
        key = _key(name)
        if not key:
            self.publish_state("Unesi ime postojećeg profila prije snimanja lica.")
            return False
        users = SERVICES.get("user_profiles")
        if users is not None and key not in getattr(users, "users", {}):
            self.publish_state(f"Profil '{name}' ne postoji. Prvo sačuvaj profil osobe.")
            return False
        reason = self._gate()
        if reason:
            self.publish_state(reason)
            return False
        if faces is None:
            self.publish_state(f"Snimam lice za profil {name}…", speak=False)
            faces = self.capture()
        vector = average([value for value in (embedding(face) for face in faces) if value])
        if vector is None:
            self.publish_state("Nema dovoljno lica za snimanje. Pogledaj kameru i pokušaj ponovo.")
            return False
        label = str(getattr(users, "users", {}).get(key, {}).get("name") or name)
        self.profiles[key] = {
            "name": label,
            "embedding": [round(value, 6) for value in vector],
            "samples": len(faces),
        }
        self.save()
        self.publish_state(f"Lice je snimljeno za profil {label}.")
        return True

    def recognize(self, faces: Optional[List[Face]] = None, *, confirm: bool = False) -> str:
        reason = self._gate(require_profiles=True)
        if reason:
            self.publish_state(reason)
            return ""
        if faces is None:
            self.publish_state("Tražim lice…", speak=False)
            faces = self.capture()
        vector = average([value for value in (embedding(face) for face in faces) if value])
        if vector is None:
            self.publish_state("Lice nije detektovano. Pogledaj kameru i pokušaj ponovo.")
            self.bus.publish("face.result", {"name": "", "score": 0.0, "pending": False})
            return ""
        threshold = float(self._general().get("face_match_threshold", 0.95))
        best_key, best_score = "", -1.0
        for key, entry in self.profiles.items():
            score = similarity(vector, entry.get("embedding", []))
            if score > best_score:
                best_key, best_score = key, score
        matched = bool(best_key and best_score >= threshold)
        pending = bool(
            matched and confirm and self._general().get("face_confirm_on_start", True)
        )
        score = round(best_score, 4)
        # Never announce a candidate as a match when it is below the threshold.
        self.bus.publish(
            "face.result",
            {
                "name": best_key if matched else "",
                "score": score,
                "pending": pending,
            },
        )
        if matched:
            label = str(self.profiles[best_key].get("name") or best_key)
            if pending:
                # Startup guess: ask before changing a shared computer's profile.
                self.publish_state(f"Pronađen profil {label}. Potvrdi promenu.")
                self.bus.publish(
                    "face.candidate", {"name": best_key, "label": label, "score": score}
                )
                return ""
            self.publish_state(f"Prepoznat: {label}.")
            # The only side effect: select a profile.  No module is started.
            self.bus.publish("user.switch", {"name": best_key})
            return best_key
        self.publish_state("Nepoznata osoba. Profil nije promijenjen.")
        return ""

    def auto_recognize(self, faces: Optional[List[Face]] = None) -> str:
        """Startup one-shot.  Silent unless explicitly enabled and consented."""

        if not self._general().get("face_recognize_on_start", False):
            return ""
        if self._gate(require_profiles=True):
            return ""
        if faces is not None or self._processor is not None or self._camera_open is not self._open_camera:
            # Tests pass fake frames/devices; keep them synchronous.
            return self.recognize(faces, confirm=True)
        self._start_worker("auto_recognize", lambda: self.recognize(None, confirm=True))
        return ""

    # ------------------------------------------------------------------
    # Removal and bus handlers
    # ------------------------------------------------------------------
    def delete(self, name: str) -> bool:
        key = _key(name)
        if key not in self.profiles:
            return False
        del self.profiles[key]
        self.save()
        self.publish_state("Lice je izbrisano iz ovog računara.")
        return True

    def clear(self) -> None:
        """Privacy reset: forget every signature and the last status message."""

        self.profiles.clear()
        self._last_message = ""
        self.save()
        self.publish_state()

    def _on_enroll(self, topic: str, payload: Any) -> None:
        name = payload.get("name", "") if isinstance(payload, dict) else str(payload or "")
        if not str(name).strip():
            users = SERVICES.get("user_profiles")
            active = getattr(users, "active", "") if users is not None else ""
            name = str(getattr(users, "users", {}).get(active, {}).get("name") or active)
        self._start_worker("enroll", lambda n=str(name): self.enroll(n))

    def _on_recognize(self, topic: str, payload: Any) -> None:
        self._start_worker("recognize", self.recognize)

    def _on_confirm(self, topic: str, payload: Any) -> None:
        """Apply (or discard) a startup candidate only after the user agrees."""

        if not isinstance(payload, dict):
            return
        key = _key(payload.get("name", ""))
        if key not in self.profiles:
            self.publish_state("Potvrda nije važeća. Profil nije promijenjen.")
            return
        if not bool(payload.get("accepted", False)):
            self.publish_state("Promena profila je otkazana.")
            return
        label = str(self.profiles[key].get("name") or key)
        self.publish_state(f"Prepoznat: {label}.")
        # Still only a profile selection; no module is started.
        self.bus.publish("user.switch", {"name": key})

    def _on_delete(self, topic: str, payload: Any) -> None:
        name = payload.get("name", "") if isinstance(payload, dict) else str(payload or "")
        self.delete(str(name))

    def _on_enabled(self, topic: str, payload: Any) -> None:
        value = payload.get("enabled", True) if isinstance(payload, dict) else payload
        self._general()["face_profiles_enabled"] = bool(value)
        self.publish_state(
            "Prepoznavanje lica je uključeno." if value else "Prepoznavanje lica je isključeno."
        )

    def _on_user_delete(self, topic: str, payload: Any) -> None:
        name = payload.get("name", "") if isinstance(payload, dict) else str(payload or "")
        self.delete(str(name))

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
