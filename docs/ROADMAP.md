# Šta još ima smisla dodati (provjereno 2026-11-27)

Ovaj fajl je rezultat pregleda koda + kratkog istraživanja dostupnih alata.
Svaka stavka ima razlog, izvor i status u odnosu na trenutnu verziju.

## Već urađeno u ovoj rundi

| Stavka | Status |
| --- | --- |
| `minimize_to_tray` je bio mrtav config ključ | `ui/tray.py`, radi i bez tray-a (graceful fallback) |
| Glas je tražio ručno pokretanje | Vosk wake-word gramatika u `modules/voice_control/adapter.py`, bez novog modela i bez interneta |
| Dva ulaza mogu izvršiti istu akciju | `core/input_arbitrator.py`, "poslednji ulaz pobeđuje" + cooldown |
| `QtFallbackBackend.clear_highlight()` je ostavljao žuti okvir | vraća originalni styleSheet |
| UIA je pretraživao ceo desktop | scope na prozor fokusa + keš od 0.5 s |
| macOS `elements()` je vraćao samo fokusirani element | BFS po AX stablu aktivne aplikacije; `describe_hovered()` preko AX hit-testa |
| Undo je pokrivao samo `type`/`scroll` | best-effort undo za `click`/`invoke` i za promenu korisničkog profila |
| `verify()` je bio previše popustljiv | zahteva dokaz promene kada postoji native tree; eksplicitno javlja kad ga nema |
| **Bug pronađen usput**: audio callback je koristio nedefinisanu promenljivu `recognizer` | sada koristi `self._recognizer` (voice bi inače pao pri prvom audio bloku) |
| `general.language` je bio mrtav ključ | `ui/localization.py` čita `.ts` u runtime-u; promena jezika u Settingsu se odmah primenjuje i vraća originalni tekst |
| `auto_start_enabled` se nije upisivao u OS | `core/autostart.py`: Windows Run / XDG autostart / launchd, samo nakon eksplicitnog Snimi u Settingsu |
| JAWS/VoiceOver su ćutali na kritične poruke | `speech.critical_fallback` vraća hitne poruke lokalnom TTS-u; NVDA/Orca zadržavaju svoj glas bez dupliranja |

## Istraživanje — šta bi bilo korisno sledeće

### 1. "Hey dashboard" bez engleskog modela — rešenje je Vosk, ne openWakeWord
- [openWakeWord](https://github.com/dscripka/openWakeWord) je Apache-2.0, lokalni ONNX wake-word engine sa odličnim modelima, ali **zvanično samo engleski**. license modela je CC-BY-NC-SA.
- [Vosk](https://alphacephei.com/vosk/) več stoji u projektu; gramatika sa `["hey dashboard"]` radi sa postojećim modelom i ne traži novi download.
- Zato je implementiran mali gramatički prepoznavač uz glavni (free-dictation) prepoznavač. Ako ikad budeš pravio englesku verziju, openWakeWord + Silero VAD je bolji akustički izbor.

### 2. JAWS / VoiceOver most — nema javnog "speak text" API-ja
- [NVDA controller client](https://github.com/nvaccess/nvda/blob/master/extras/controllerClient/readme.md) ima `nvdaController_speakText`, `cancelSpeech`, a od 2024.1 i `speakSsml` (provereno u [NVDA 2026.1 release notes](https://download.nvaccess.org/releases/2026.1beta8/documentation/changes.html)).
- Za JAWS i VoiceOver ne postoji ekvivalentan javni API. `SilentBackend` zato i dalje ćuti za obična obavještenja.
- **Urađeno:** poruke označene sa `critical: True` (hitno zaustavljanje, zaključavanje unosa, greške) vraćaju se lokalnom `pyttsx3` glasu kada je `modules.reader.critical_local_fallback` uključen. NVDA i Orca imaju prave kontrolerne puteve i ne dobijaju dupli glas. To je jedini offline način da se kritična poruka zaista čuje.

### 3. Detekcija osobe (profili bez ijednog pritiska)
- Kamera i FaceMesh već postoje za eye tracking. Lice se može mapirati u `user_profiles` bez novog hardvera.
- **Urađeno:** `core/face_profiles.py` koristi isti `GazeProcessor` sa `allow_download=False`, pa ne skida model sa mreže. Izabranih ~90 stabilnih landmarka se normalizuje u potpis; `enroll`, `recognize` i `auto_recognize` rade samo uz `consent_camera` **i** `face_profiles_enabled`.
- Kamera se otvara samo eksplicitno, indikator se uvek ugasi, jedini izlaz je `user.switch` (nikad `module.start`). Potpisi se brišu sa profilom i pri `privacy.delete_all`.
- **Ograničenje:** ovo je pogodnost za deljeni računar, ne biometrijska autentifikacija. Prag je podrazumijevano `0.95` i podesiv je; ručni izbor profila uvek ima prednost.

### 4. EAA / WCAG 2.1 AA kao kontrolni okvir
- [EAA 2025](https://getwcag.com/en/blog/1-step-by-step-guide-eaa-2025-compliance-wcag-2-1-aa-made-simple/) i [HashiCorp Helios accessibility smernice](https://helios.hashicorp.design/foundations/accessibility) naglašavaju: fokus se vraća tamo odakle je došao, fokus se "zamka" u modalima, promena stranice se najavljuje.
- Dashboard već ima `Alt+1…0`, accessible names i najavu stranice. **Urađeno u ovoj rundi:** `MainWindow._exec_modal()` vraća fokus na kontrolu koja je otvorila `SettingsDialog` ili wizard, i po Accept i po Cancel/Escape.

### 5. Međuplatformski testovi na stvarnom hardveru
- Svi testovi su offscreen. UIA performanse i AX dozvole (TCC) se ne mogu proveriti bez Windows/macOS mašine.
- **Predlog:** dodati opcioni `tests/manual/` checklista sa koracima (ne automated CI), jer kamera/mikrofon ne sme da se uključuje bez pristanka.

### 6. Lokalizacija interfejsa
- `general.language` se bira u Settings, ali nema `QTranslator` niti kompajliranog `.qm`; [Qt for Python translations](https://doc.qt.io/qtforpython-6/tutorials/basictutorial/translations.html) zahteva `lrelease` korak.
- **Urađeno bez `lrelease`:** `ui/localization.py` čita `i18n/dashboard_bs_BA.ts` direktno, prevede vidljive tekstove, combo/tab/listu i uskladi accessible names. Prelazak na engleski koristi reverznu mapu, pa se tekstovi vraćaju u original.
- Ako se ikad doda vije jezika, dovoljan je novi `i18n/dashboard_<locale>.ts`; kompajliranje u `.qm` i dalje nije obavezno jer widgeti ne koriste `tr()`.

### 7. Autostart / oporavak posle pada
- **Urađeno:** `core/autostart.py` upisuje ili briše OS unos samo kada korisnik promijeni checkbox u Settingsu i sačuva ga. Podrazumijevana vrijednost je `false` (eksplicitni opt-in).
- Pokretanje samih modula pri otvaranju dashboarda sada koristi zasebni `general.start_modules_on_launch`; `auto_start_enabled` više nema dvostruko značenje.

## Šta NE dodavati

- Cloud TTS/ASR — krši offline i privacy zahtev.
- Hardcodirane akcije za AutoCAD/Word/browser — arhitektura adaptera to već rešava preko `app_bridge`.
- Novi wake-word model za svaki jezik — Vosk gramatika je jeftinija i radi sa tim što korisnik već ima.

## Browser Companion milestone (0.1)
- [x] Permission-on-demand Chromium extension prototype.
- [x] Local page structure summary and heading/control navigation.
- [x] Optional browser speech summary and heuristic unnamed-control highlighting.
- [ ] axe-core adapter and W3C ARIA APG pattern guidance.
- [ ] Native-messaging connection to the NEXUS desktop app.
- [ ] Firefox and Safari packaging and platform validation.
