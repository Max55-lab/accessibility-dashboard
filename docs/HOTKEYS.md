# Globalne prečice — cheat sheet

Sve prečice se mogu promijeniti u **Settings → Hotkeys**. Standardne vrijednosti:

| Prečica | Akcija |
| --- | --- |
| `Alt+E` / `Alt+V` / `Alt+R` | Uključi/isključi Oči / Glas / Čitač |
| `Alt+S` / `Alt+A` / `Alt+Shift+A` | Switch / Application Bridge / App Controls |
| `Alt+C` | Pokreni 5-tačkastu kalibraciju očiju |
| `Alt+Z` | Undo posljednje akcije (radi i kad su moduli isključeni) |
| `Alt+Shift+R` | Pročitaj trenutni fokus |
| `Alt+Shift+T` | Snimi / zaustavi snimanje zadatka |
| `Alt+H` | „Šta dalje?“ — kontekstualna pomoć |
| `Alt+Shift+F` | Focus mode (manje obavještenja) |
| `Alt+Shift+D` | Demo režim sa titlovima |
| `Alt+Shift+E` | Pauziraj oči (odmor 20 s) |
| `Alt+Shift+I` | Popuni formu iz lokalnih vrijednosti |
| `Alt+Shift+P` | Sačuvaj profil za fokusiranu aplikaciju |
| `Alt+Shift+K` | Sljedeći korisnički profil (bez pokretanja uređaja) |
| `Alt+Shift+V` | Promijeni govorni most: auto → NVDA → Orca → lokalno |
| `Alt+Shift+U` | Pokreni prvu uključenu rutinu |
| `Alt+,` | Postavke |
| `Alt+Shift+Q` | Zaustavi sve module |
| `Alt+Shift+X` | Hitno zaključavanje unosa (undo i dalje radi) |

## Kretanje po samom dashboardu (lokalne Qt prečice)

Ove prečice vrijede **samo dok je dashboard fokusiran** — ne ometaju aplikaciju
kojom upravljaš. Ne nalaze se u `config.json` niti u tabeli iznad.

| Prečica | Akcija |
| --- | --- |
| `Alt+1` … `Alt+9`, `Alt+0` | Direktno na stranicu 1 … 10 |
| `Alt+Shift+1` … `Alt+Shift+9`, `Alt+Shift+0` | Direktno na stranicu 11 … 20 |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Sljedeća / prethodna stranica |
| `Tab` / `Shift+Tab` | Sljedeća / prethodna kontrola na stranici |

Svaka promjena stranice najavljuje se kroz `reader.say` (osim u focus modu),
a fokus se automatski prebacuje na prvu kontrolu nove stranice. Sve kontrole
imaju ime za čitač ekrana, labelе u formama su im `buddy`, a žuti okvir pokazuje
gdje se trenutno nalaziš.

## Glasovne komande (BS/HR/SR + EN osnovno)

`klikni <ime>`, `napiši <tekst>`, `skroluj gore/dole`, `otvori <app>`,
`prebaci na <app>`, `pročitaj`, `vrati`, `ponovi`, `šta dalje`, `šta mogu reći`,
`fokus režim`, `pročitaj naslove`, `pročitaj tabelu`, `snimi zadatak`,
`završi snimanje`, `pusti zadatak`, `popuni formu`, `nauči glas <ispravka>`,
`demo režim`, `braille`, `režim odmora`, `pokreni rutinu <ime>`, `potvrdi`,
`otkaži`, `zaustavi`.

Nove komande za profil i glas:

`prebaci na profil <ime>` / `promijeni profil <ime>` (EN: `switch to profile <ime>`),
`sačuvaj profil <ime>` (bez imena snima preko aktivnog profila),
`obriši profil <ime>`, `koristi govorni most <auto|nvda|orca|lokalno>`,
`koji glas` (EN: `which voice`).
Promjene se upisuju u `config.json` i primjenjuju istim putem kao i prečice.

Dodatne sinonime dodaj u `config.json → modules.voice.commands` (JSON lista
sa `id`, `pattern`, `description`, `action`). Patterni su regularni izrazi.

## Bezrukućno pokretanje glasa (wake word)

U **Voice Control** panelu uključi *Activate by wake word*. Vosk tada koristi
mali, lokalni gramatički prepoznavač za fraze iz polja *Wake phrases*
(standardno `hey dashboard`, `hello dashboard`) i glavni prepoznavač za
komande. Nakon fraze dashboard kaže „Slušam.“ i prihvata jednu komandu u
*narednih* `wake_timeout_s` sekundi (standardno 6). Komande sa parametrima
(`sačuvaj profil Ana`, `napiši Zdravo`) i dalje rade jer se koriste dva odvojena
prepoznavača — nema drugog modela, mikrofona ni interneta.

## Arbitraža ulaza

Ako oči i glas (ili prekidač) pošalju **istu akciju** u roku od
`general.input_cooldown_ms` (standardno 250 ms), druga akcija se odbacuje i
objavljuje se `input.suppressed`. Ponovljena komanda sa *istog* ulaza i dalje
prolazi. Postavku promijeni u **Settings → General → Input cooldown**;
vrijednost `0` isključuje arbitražu.

## Jezik, prijava i kritični glas

U **Settings → General & accessibility** sada su dostupne tri dodatne postavke:

- **Interface language** — bira `bs-BA` (podrazumijevano), `en-US` ili drugi
  jezik za koji postoji `i18n/dashboard_<locale>.ts`. Promjena se primjenjuje
  odmah po *Save*, bez `lrelease` i bez restarta.
- **Start dashboard when I log in (opt-in)** — upisuje/uklanja OS unos
  (Windows Run key, `~/.config/autostart`, launchd). Ništa se ne upisuje dok
  eksplicitno ne sačuvaš postavku; na macOSu unos stupa na snagu pri sljedećoj
  prijavi.
- **Start enabled modules when dashboard opens** — odvojena od autostarta;
  kontroliše samo module, ne i pokretanje dashboarda.

U **Screen Reader** panelu postoji **Local voice for critical messages
(JAWS/VoiceOver)**. Kada je uključen (podrazumijevano), hitne poruke — hitno
zaustavljanje, zaključan unos i greške — izgovara lokalni glas i kad je JAWS ili
VoiceOver aktivan. Obične poruke i dalje prepuštaju tim čitačima. NVDA i Orca
zadržavaju svoj glas i ne dobijaju duplikat. Kritične poruke ne potiskuje ni
*Focus mode*.

## Prepoznavanje osobe (opciono)

Na stranici **Privatnost i pristanak → Prepoznavanje lica** nalaze se dva
nezavisna prekidača:

- **Use the camera to recognise me (opt-in)** — uključuje funkciju; kamera se
  ipak ne otvara dok na istoj stranici ne dozvoliš kameru.
- **Recognise a person when the dashboard opens** — jednokratno prepoznavanje
  pri pokretanju. Samo bira profil, ne pokreće nijedan modul.

Dugmad **Enrol face for selected person**, **Recognise now** i **Forget face**
rade samo za već sačuvanu osobu. Snima se 5 okvira (podesivo), a potpis je
numerički vektor u `assets/face_profiles.json` — nema fotografije, nema mreže,
nema novog modela. Prag podudarnosti je podrazumijevano `0.95` i može se
podesiti u istom odeljku. Ako prepoznavanje pogreši, izaberi osobu ručno preko
**Saved person**; ovo nije bezbednosna autentifikacija.

Brisanje svih lokalnih podataka uklanja i `assets/face_profiles.json`, a brisanje
profila osobe uklanja i njen potpis.

## Tray ikona

Ako je *Minimize to system tray instead of quitting* uključeno, `X` minimizira
prozor, a **Open dashboard / Stop all modules / Quit** dostupni su iz ikone.
Na sistemima bez tray-a dashboard se normalno zatvara — bez greške.

## Cross-modal potvrda

Opasnu glasovnu komandu možeš potvrditi **drugim kanalom**: pritisni switch,
dwellaj pogledom ili pritisni tipku dugmeta u panelu. Postavke:
`modules.eye.cross_modal_confirm`, `modules.switch.cross_modal_confirm`.
Blokirane akcije se ne mogu potvrditi — prvo ukloni pattern iz `general.blocklist`.
