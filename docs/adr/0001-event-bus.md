# ADR 0001 — EventBus kao jedini most između modula i GUI-ja

- Status: prihvaćeno
- Datum: 2026-11-27
- Obim: svi adapteri, core servisi i Qt korisničko sučelje

## Kontekst

Aplikacija treba da kombinuje nezavisne alate (kameru, mikrofon, native
accessibility API-jeve, skener sa jednim prekidačem) i da ih korisnik uključuje
u bilo kojoj kombinaciji. Adapteri rade u sopstvenim threadovima; Qt widgeti
smiju da se mijenjaju samo na GUI threadu. Svaki modul takođe treba da može da
radi bez ikakvog drugog modula, a novi plugin treba da se doda bez izmjene
postojećih fajlova.

## Odluka

Koristimo jedan `core.event_bus.EventBus` (thread-safe pub/sup) sa fiksnim
topicima (`voice.command`, `reader.say`, `module.toggle`, `action.execute`, …).

Pravila:

1. Adapteri nikad ne importuju drugi adapter niti PyQt6/PySide6.
2. `ui.event_bridge.QtEventBridge` jedini pretvara bus događaje u Qt signale.
3. Sve stvarne akcije idu kroz `core.action_executor.ActionExecutor`.
4. Novi servisi (audit, pomoć, privatnost, snimanje zadataka) takođe komuniciraju
   samo preko busa i registrovani su u `core.services.SERVICES`.
5. Dinamički pluginovi se otkrivaju preko entry pointa i mogu se učitati bez
   restarta, ali se aktivni moduli ne restartuju.

## Posljedice

**Pozitivno:** moduli su nezavisni i testabilni bez hardvera; nema Qt zavisnosti
u jezgru; dodavanje funkcije je dodavanje novog pretplatnika na bus; Demo režim
može da emituje identične događaje bez stvarnog ulaza.

**Negativno:** nema compile-time provjere da li postoji pretplatnik za neki
topic; zato `EventBus.warning()` i testovi integracije služe kao zamjena.
Topicovi se moraju dokumentovati u kodu i u `docs/GLOSSARY.md`.

## Alternativa koja je odbijena

Direktni pozivi adapter→adapter i Qt signale iz worker threadova. Odbijeno jer
krši nezavisnost modula, stvara hardcodirane veze između alata i dovodi do
nepredvidivih Qt grešaka.
