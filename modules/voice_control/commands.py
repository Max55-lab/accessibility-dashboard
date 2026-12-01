"""Customisable spoken-command registry (regex + keyword matching).

Design borrowed from Talon Voice: a command is a regex pattern plus a named
handler, so users can edit ``config.json`` to add languages, synonyms or app
names without touching Python.  Unicode ``\\w`` works for Latin and Cyrillic
Serbian text.
"""

from __future__ import annotations

import re
import webbrowser
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


@dataclass
class CommandContext:
    """Passed to handlers so they can trigger actions without importing modules."""

    bus: Any
    actions: Dict[str, Callable[..., None]] = field(default_factory=dict)

    def act(self, name: str, *args: Any) -> None:
        handler = self.actions.get(name)
        if handler:
            handler(*args)
        else:
            self.bus.publish("action.request", {"name": name, "args": args})


@dataclass
class Command:
    command_id: str
    pattern: str
    description: str = ""
    action: str = ""
    enabled: bool = True
    compiled: Optional[re.Pattern[str]] = field(default=None, init=False, repr=False)

    def prepare(self) -> None:
        self.compiled = re.compile(self.pattern, re.IGNORECASE | re.UNICODE)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.command_id,
            "pattern": self.pattern,
            "description": self.description,
            "action": self.action,
            "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Command":
        cmd = cls(
            command_id=str(data.get("id", data.get("pattern", "custom"))),
            pattern=str(data.get("pattern", "")),
            description=str(data.get("description", "")),
            action=str(data.get("action", "")),
            enabled=bool(data.get("enabled", True)),
        )
        if cmd.pattern:
            cmd.prepare()
        return cmd


# Built-in command phrases cover the examples in the brief and are still fully
# overridable from config.json.  ``TYPE``/``OPEN`` capture free text.
BUILTIN_COMMANDS: tuple[Dict[str, str], ...] = (
    # Specific commands with a captured target must precede the bare "click".
    {"id": "click_named", "pattern": r"^(?:klikni|klik|click|aktiviraj|press|klicken|cliquez|haga clic)\s+(?P<target>.+)$", "description": "Activate a control by its accessible name", "action": "click_named"},
    # Must precede "open": "pokreni rutinu" would otherwise be parsed as an app name.
    {"id": "run_routine", "pattern": r"^(?:pokreni rutinu|pusti rutinu|run routine|start routine)\s*(?P<text>.*)$", "description": "Run a saved local routine", "action": "run_routine"},
    # These must precede "focus": "prebaci na profil Ana" would otherwise be
    # parsed as a request to focus an app named "profil Ana".
    {"id": "user_switch", "pattern": r"^(?:prebaci na profil|promijeni profil|promeni profil|switch (?:to )?profile|user profile)\s+(?P<target>.+)$", "description": "Activate a saved person's settings", "action": "user_switch"},
    {"id": "user_save", "pattern": r"^(?:sačuvaj profil|sacuvaj profil|zapamti korisnika|save profile)\s*(?P<target>.*)$", "description": "Save current settings for a person", "action": "user_save"},
    {"id": "user_delete", "pattern": r"^(?:obriši profil|obrisi profil|delete profile)\s+(?P<target>.+)$", "description": "Delete a saved person", "action": "user_delete"},
    {"id": "speech_delegate", "pattern": r"^(?:koristi govorni most|govorni most|use speech bridge|speech bridge)\s+(?P<target>.+)$", "description": "Route speech to NVDA/Orca or keep it local", "action": "speech_delegate"},
    {"id": "speech_status", "pattern": r"\b(koji glas|which voice|status govora|speech status)\b", "description": "Announce which voice owns announcements", "action": "speech_status"},
    {"id": "click", "pattern": r"\b(klikni|klik|click|klicken|cliquez|haga clic)\b", "description": "Left click", "action": "click"},
    {"id": "right_click", "pattern": r"\b(desni klik|right click)\b", "description": "Right click", "action": "right_click"},
    {"id": "double_click", "pattern": r"\b(dupli klik|double click)\b", "description": "Double click", "action": "double_click"},
    {"id": "scroll_down", "pattern": r"\b(skroluj dole|scroll down|down|défiler vers le bas|desplazar hacia abajo)\b", "description": "Scroll down", "action": "scroll_down"},
    {"id": "scroll_up", "pattern": r"\b(skroluj gore|scroll up|up|défiler vers le haut|desplazar hacia arriba)\b", "description": "Scroll up", "action": "scroll_up"},
    {"id": "type", "pattern": r"^(?:napiši|napisite|type|schreiben|écrivez|escriba)\s+(?P<text>.+)$", "description": "Type dictated text", "action": "type_text"},
    {"id": "open", "pattern": r"^(?:otvori|open|pokreni|launch|öffnen|ouvrir|abrir)\s+(?P<target>.+)$", "description": "Open any app from the OS inventory or a URL", "action": "open"},
    {"id": "focus", "pattern": r"^(?:prebaci na|switch to|fokusiraj|focus)\s+(?P<target>.+)$", "description": "Focus an already running application", "action": "focus"},
    {"id": "rescan", "pattern": r"\b(osveži aplikacije|refresh apps|rescan apps)\b", "description": "Rescan installed applications", "action": "rescan"},
    {"id": "read_screen", "pattern": r"\b(pročitaj ekran|read screen|šta je na ekranu)\b", "description": "Announce controls in the active window", "action": "read_screen"},
    {"id": "undo", "pattern": r"\b(vrati|undo|poništi poslednje|rückgängig|annuler|deshacer)\b", "description": "Undo the last action in any module", "action": "undo"},
    {"id": "replay_task", "pattern": r"^(?:pusti zadatak|replay task|ponovi zadatak)\s*(?P<text>.*)$", "description": "Replay a recorded task", "action": "replay_task"},
    {"id": "redo", "pattern": r"\b(ponovi|redo)\b", "description": "Redo the last undone action", "action": "redo"},
    {"id": "confirm", "pattern": r"\b(potvrdi|confirm|da)\b", "description": "Confirm a guarded action", "action": "confirm"},
    {"id": "cancel", "pattern": r"\b(otkaži|cancel|ne)\b", "description": "Cancel a guarded action", "action": "cancel"},
    {"id": "toggle_eye", "pattern": r"\b(uključi oči|toggle eye|eye tracking)\b", "description": "Toggle eye tracking", "action": "toggle:eye"},
    {"id": "toggle_voice", "pattern": r"\b(uključi glas|toggle voice|voice control)\b", "description": "Toggle voice control", "action": "toggle:voice"},
    {"id": "toggle_reader", "pattern": r"\b(čitač ekrana|screen reader)\b", "description": "Toggle screen reader", "action": "toggle:reader"},
    {"id": "toggle_switch", "pattern": r"\b(prekidač|switch access)\b", "description": "Toggle switch access", "action": "toggle:switch"},
    {"id": "stop", "pattern": r"\b(zaustavi|stop listening|prestani)\b", "description": "Stop voice listening", "action": "stop"},
    # --- extended use cases -------------------------------------------------
    {"id": "what_next", "pattern": r"\b(šta dalje|sta dalje|what next|was nun|que faire|qué sigue)\b", "description": "Suggest the next action", "action": "what_next"},
    {"id": "what_can_i_say", "pattern": r"\b(šta mogu reći|sta mogu reci|what can i say|was kann ich sagen|que puis-je dire|qué puedo decir)\b", "description": "Dynamic help: available commands and controls", "action": "what_can_i_say"},
    {"id": "focus_mode", "pattern": r"\b(fokus režim|focus mode|režim fokusa)\b", "description": "Toggle focus mode (fewer announcements)", "action": "focus_mode"},
    {"id": "read_headings", "pattern": r"\b(pročitaj naslove|read headings|naslovi|headings)\b", "description": "Announce headings only", "action": "read_headings"},
    {"id": "read_table", "pattern": r"^(?:pročitaj tabelu|read table|tabela|table)\s*(?P<target>.*)$", "description": "Read a table row by row", "action": "read_table"},
    {"id": "record_task", "pattern": r"^(?:snimi zadatak|record task|započni snimanje)\s*(?P<text>.*)$", "description": "Start recording the current task", "action": "record_task"},
    {"id": "stop_recording", "pattern": r"\b(završi snimanje|stop recording|sačuvaj zadatak|save task)\b", "description": "Save the recorded task", "action": "stop_recording"},
    {"id": "fill_form", "pattern": r"\b(popuni formu|fill form|popuni obrazac)\b", "description": "Fill labelled fields from local data", "action": "fill_form"},
    {"id": "learn_voice", "pattern": r"^(?:nauči glas|learn my voice|ispravi)\s*(?P<text>.+)$", "description": "Teach a correction for misheard speech", "action": "learn_voice"},
    {"id": "demonstration", "pattern": r"\b(demo režim|demo mode|pokreni demonstraciju)\b", "description": "Start captioned demonstration mode", "action": "demonstration"},
    {"id": "braille", "pattern": r"\b(braille|brajevu Gumicu|braille output)\b", "description": "Send the focused element to a braille display", "action": "braille"},
    {"id": "rest_mode", "pattern": r"\b(režim odmora|rest mode|pauziraj oči)\b", "description": "Pause eye tracking to rest your eyes", "action": "rest_mode"},
)


class CommandRegistry:
    """Ordered list of commands with first-match-wins resolution."""

    def __init__(self, commands: Optional[Sequence[Dict[str, Any]]] = None) -> None:
        self.commands: List[Command] = []
        self.load(commands if commands is not None else BUILTIN_COMMANDS)

    def load(self, definitions: Sequence[Dict[str, Any]]) -> None:
        self.commands = []
        for definition in definitions:
            try:
                self.register(Command.from_dict(definition))
            except re.error as exc:
                # A malformed user regex must not prevent the app from starting.
                continue

    def register(self, command: Command) -> None:
        if not command.pattern:
            return
        command.prepare()
        self.commands.append(command)

    def remove(self, command_id: str) -> None:
        self.commands = [c for c in self.commands if c.command_id != command_id]

    def set_enabled(self, command_id: str, enabled: bool) -> None:
        for command in self.commands:
            if command.command_id == command_id:
                command.enabled = enabled

    def match(self, text: str) -> Optional[Tuple[Command, re.Match[str]]]:
        for command in self.commands:
            if not command.enabled or command.compiled is None:
                continue
            found = command.compiled.search(text)
            if found:
                return command, found
        return None

    def to_config(self) -> List[Dict[str, Any]]:
        return [command.to_dict() for command in self.commands]

    def phrases_for_grammar(self, limit: int = 200) -> List[str]:
        """Return literal phrases for Vosk's optional grammar constraint.

        Patterns with captures are skipped because they cannot be expressed as
        a fixed grammar; free dictation still works when grammar is disabled.
        """

        phrases: List[str] = []
        for command in self.commands:
            pattern = command.pattern
            if any(ch in pattern for ch in "()[]{}*+?\\|"):
                continue
            phrase = pattern.replace("\\b", " ").replace("^", "").replace("$", "")
            phrase = " ".join(phrase.split())
            if phrase:
                phrases.append(phrase.lower())
            if len(phrases) >= limit:
                break
        return phrases


def default_actions(bus: Any) -> Dict[str, Callable[..., None]]:
    """Build the OS-level actions used by built-in commands.

    Kept in one place so third-party commands can reuse them via
    ``context.act("scroll_down")``.
    """

    def mouse_action(method: str, *args: Any) -> None:
        # Mouse actions go through the shared executor so dry-run, emergency
        # lock and verification apply to voice commands exactly like to gaze.
        # The executor has one "scroll" action with a signed amount, whereas the
        # spoken commands use two phrases -- translate between them here.
        kind = "scroll" if method in ("scroll_up", "scroll_down") else method
        kwargs = {"amount": 1 if method == "scroll_up" else -1} if kind == "scroll" else {}
        bus.publish(
            "action.execute",
            {"kind": kind, "module": "voice", "kwargs": kwargs},
        )

    def type_text(text: str = "") -> None:
        bus.publish(
            "action.execute",
            {"kind": "type", "module": "voice", "kwargs": {"text": text}, "description": text},
        )

    def request(name: str, *args: Any) -> None:
        """Route app-level actions to the bridge instead of hardcoding apps."""

        bus.publish("action.request", {"name": name, "args": args})

    def open_target(target: str = "") -> None:
        cleaned = re.sub(r"^(the|to)\s+", "", target, flags=re.IGNORECASE).strip()
        if cleaned.startswith(("http://", "https://", "www.")):
            # URLs need no inventory lookup; everything else goes to app_bridge.
            webbrowser.open(cleaned if not cleaned.startswith("www.") else "https://" + cleaned)
            return
        request("open", cleaned)

    actions: Dict[str, Callable[..., None]] = {
        "click": lambda: mouse_action("click"),
        "right_click": lambda: mouse_action("right_click"),
        "double_click": lambda: mouse_action("double_click"),
        "scroll_up": lambda: mouse_action("scroll_up"),
        "scroll_down": lambda: mouse_action("scroll_down"),
        "type_text": type_text,
        "open": open_target,
        "focus": lambda target="": request("focus", target),
        "rescan": lambda: request("rescan"),
        "click_named": lambda target="": bus.publish("ui.invoke", {"name": target}),
        "run_routine": lambda name="": bus.publish("routine.run", {"name": name or ""}),
        # Profile and speech-bridge commands are pure bus requests: main.py
        # owns config.json and applies them, so voice and hotkeys share a path.
        "user_switch": lambda target="": bus.publish("user.switch", {"name": target.strip()}),
        "user_save": lambda target="": bus.publish("user.save", {"name": target.strip()}),
        "user_delete": lambda target="": bus.publish("user.delete", {"name": target.strip()}),
        "speech_delegate": lambda target="": bus.publish(
            "speech.delegate", {"delegate": target.strip()}
        ),
        "speech_status": lambda: bus.publish("speech.status.request", {}),
        "read_screen": lambda: bus.publish("ui.read_screen", {}),
        "undo": lambda: bus.publish("ui.undo", {}),
        "redo": lambda: bus.publish("ui.redo", {}),
        "confirm": lambda: bus.publish("safety.confirmed", {}),
        "cancel": lambda: bus.publish("safety.cancelled", {}),
        "what_next": lambda: bus.publish("help.what_next", {}),
        "what_can_i_say": lambda: bus.publish("help.what_next", {}),
        "focus_mode": lambda: bus.publish("help.focus_mode.toggle", {}),
        "read_headings": lambda: bus.publish("reader.read_headings", {}),
        "read_table": lambda target="": bus.publish("reader.read_table", {"name": target}),
        "record_task": lambda name="": bus.publish("task.record", {"command": "start", "name": name or "task"}),
        "stop_recording": lambda: bus.publish("task.record", {"command": "stop"}),
        "replay_task": lambda name="": bus.publish("task.replay", {"name": name or "task"}),
        "fill_form": lambda: bus.publish("form.fill", {}),
        "learn_voice": lambda text="": bus.publish("voice.learn_request", {"text": text}),
        "demonstration": lambda: bus.publish("simulation.start", {}),
        "braille": lambda: bus.publish("reader.braille", {}),
        "rest_mode": lambda: bus.publish("module.toggle", {"module": "eye"}),
    }
    return actions


def _is_windows() -> bool:
    import platform

    return platform.system() == "Windows"
