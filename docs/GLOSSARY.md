# Rječnik pojmova

| Pojam | Značenje u ovom projektu |
| --- | --- |
| **Adapter** | Modul koji povezuje jedan open-source alat (Vosk, MediaPipe, UIA…) s dashboardom. Ima `start()`, `stop()`, `configure(settings)` i `health()`. |
| **EventBus** | Thread-safe pub/sub magistrala. Moduli nikad ne importuju jedni druge niti Qt; šalju događaje poput `voice.command`, `reader.say`, `action.execute`. |
| **QtEventBridge** | Jedini most ka GUI-ju: preuzima sve događaje i emituje Qt signal, pa se widgeti nikad ne diraju iz worker threada. |
| **ActionExecutor** | Jedina ulazna tačka za stvarne akcije (`invoke`, `type`, `click`, `scroll`, `hotkey`). Provjerava sigurnost, suvu probu i verifikaciju. |
| **Namjera (intent)** | Akcija opisana imenom kontrole i parametrima, ne ekranskim koordinatama. Zato snimljen zadatak radi u drugoj aplikaciji sa sličnim stablom. |
| **UI stablo** | Hijerarhija kontrola aktivnog prozora iz UIA / AT-SPI / AX API-ja. Ako ne postoji, koristi se Qt/OCR fallback. |
| **Dwell** | Klik pogledom nakon zadržavanja (default 900 ms) na istoj kontroli. |
| **EAR** | Eye Aspect Ratio — omjer koji detektuje treptanje oka. |
| **Cross-modal potvrda** | Potvrda opasne akcije drugim kanalom (glas → switch/pogled). |
| **Context profil** | Snimka postavki modula vezana za ime fokusirane aplikacije; primjenjuje se automatski pri promjeni prozora. |
| **Dry run** | Režim u kome se akcije prijavljuju, ali se ne izvršavaju. |
| **Audit journal** | Append-only JSONL dnevnik događaja, izvoziv u JSONL/CSV. Briše ga samo eksplicitna privatnosna akcija. |
| **Focus mode** | Režim koji potiskuje neobavezna obavještenja čitača i pomoći. |
| **Bundle profila** | Jedan JSON koji sadrži cijelu konfiguraciju i profile po aplikacijama; može se prenijeti na drugi računar. |
| **Simulation mode** | Demo sa titlovima koji emituje iste bus događaje kao stvarni adapteri, ali ne ubacuje ulaz u druge aplikacije. |
