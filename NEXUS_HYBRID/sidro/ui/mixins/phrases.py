"""The phrase board: whole sentences with one press, plus the user's own."""

from __future__ import annotations

from PyQt6.QtWidgets import QPushButton

from sidro.core.phrases import clean_phrase, phrase_labels, phrase_text


class PhrasesMixin:
    """One press types a whole sentence into the app that has focus."""

    def _custom_phrases(self) -> dict:
        custom = self.store.data.get("custom_phrases")
        return dict(custom) if isinstance(custom, dict) else {}

    def _rebuild_phrases(self) -> None:
        layout = getattr(self, "phrase_layout", None)
        if layout is None:
            return
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        custom = self._custom_phrases()
        language = self._language_name()
        for index, label in enumerate(phrase_labels(custom, language)):
            button = QPushButton(label)
            button.setObjectName("Phrase")
            button.setAccessibleName(label)
            button.setToolTip(f"Types: {phrase_text(label, custom, language)}")
            button.clicked.connect(lambda _=False, phrase=label: self.use_phrase(phrase))
            layout.addWidget(button, index // 3, index % 3)

        combo = getattr(self, "phrase_remove_combo", None)
        if combo is not None:
            current = combo.currentText()
            combo.clear()
            combo.addItems(sorted(custom, key=str.lower))
            if current:
                combo.setCurrentText(current)

    def use_phrase(self, label: str) -> None:
        if self.guard.locked:
            self.phrase_status.setText("The panic lock is on, so nothing was typed.")
            return
        text = phrase_text(label, self._custom_phrases(), self._language_name())
        ok, msg = self.pointer.type_text(text + " ")
        self.phrase_status.setText(f"Typed: {text}" if ok else msg)
        self.bus.publish("phrase.typed", {"phrase": text, "ok": ok})
        if ok:
            self.record_action("Type phrase", text)
            self._cue("choose")

    def add_custom_phrase(self) -> None:
        label = clean_phrase(self.phrase_name.text())
        if not label:
            self.phrase_status.setText("Type the phrase you want on the button first.")
            return
        text = clean_phrase(self.phrase_text.text()) or label
        custom = self._custom_phrases()
        custom[label] = text
        self.store.data["custom_phrases"] = custom
        self.store.save()
        self.phrase_name.clear()
        self.phrase_text.clear()
        self._rebuild_phrases()
        self.phrase_status.setText(f"Added '{label}'.")
        self._announce(f"Added the phrase {label}.", cue="done")

    def remove_custom_phrase(self) -> None:
        label = self.phrase_remove_combo.currentText()
        custom = self._custom_phrases()
        if not label or label not in custom:
            self.phrase_status.setText("Add your own phrase first, then pick it here to remove it.")
            return
        del custom[label]
        self.store.data["custom_phrases"] = custom
        self.store.save()
        self._rebuild_phrases()
        self.phrase_status.setText(f"Removed '{label}'.")
        self._announce(f"Removed the phrase {label}.", cue="off")
