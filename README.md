# porownanie-paliw — interaktywny dashboard porównania paliw

Standalone pipeline generujący jednostronicową, interaktywną stronę HTML
(`porownanie_paliw.html`, ~1,6 MB) z porównaniem 6 paliw (ON, ON+H₂, ON+LPG,
OR, OR+H₂, OR+LPG) na bazie **czterech źródeł danych pomiarowych**:

| Źródło | Skąd | Oś X | Co mierzy |
|---|---|---|---|
| **MultiEcuScan** | hamownia — interfejs EOBD/OBD‑II silnika | czas [s] | parametry sterowania silnikiem (~26 sygnałów: RPM, dawki, kąty wtrysku, MAF, EGR…) |
| **AVL Indicom**  | indykator — czujnik ciśnienia w cylindrze | cykl [-] | parametry indykowane (IMEP, p_max, (dp/dα)_max, n_AVL) |
| **Analizator spalin** | Hermann — odczyt z LCD wyciągnięty z nagrań filmowych | czas [s] | stężenia CO, HC, CO₂, O₂, NOₓ, λ (1 Hz, 12–16 próbek/punkt obciążenia). **Tylko ON+H₂ i OR+H₂** (analizator filmowano w jednym dniu badań). |
| **Hamownia DimSport** | protokół z hamowni — CSV po konwersji z PDF | nr próby [-] | obroty, prędkość pojazdu, moment, moc, T powietrza (4–5 prób × 5 obciążeń × 6 paliw) |

URL dla użytkownika:
http://10.161.239.182:8765/projekty/przyst-zr-nap-d-spal-pal-odn/analysis/porownanie-paliw/porownanie_paliw.html

---

## Struktura folderu

```
porownanie-paliw/
├── README.md                       # ten plik
├── _watcher.py                     # pętla auto-regeneracji (4,5 kB)
├── _gen_porownanie_paliw.py        # generator HTML (~134 kB; konsumuje dane_zrodlowe/, emituje porownanie_paliw.html)
├── _font_reg.b64                   # FL Pismo Techniczne (regular) base64 – wszyte w HTML jako @font-face
├── _font_poch.b64                  # FL Pismo Techniczne Pochyle (italic) base64 – j.w.
├── dane_zrodlowe/                  # KOPIA źródeł z input/ (struktura folderów zachowana)
│   ├── Lab_1/                      # zarchiwizowane PDFy, .docx — generator NIE używa
│   └── Lab_2/
│       ├── 06-05-2026 paliwa ciekłe/AVL indicom/*.txt                  # AVL paliwa ciekłe (ON, OR)
│       ├── 27-05-2026 paliwa ciekłe+gazowe/AVL indicom/*.txt           # AVL paliwa gazowe (+H₂, +LPG)
│       ├── 27-05-2026 paliwa ciekłe+gazowe/Analizator - filmy/         # NEW: analizator spalin Hermann
│       │   ├── *_odczyty.csv     # szeregi 1 Hz (CO/HC/CO₂/O₂/NOₓ/λ) — generator je czyta
│       │   └── *_srednia.csv     # pochodna (mean per film) — generator NIE czyta, można podmienić
│       ├── Pliki z MultiEcuScan/{ON,ON+H2,ON+LPG,OR,OR+H2,OR+LPG}/*.csv  # EOBD (UTF-16, TAB)
│       └── Pliki z hamowni/
│           └── csv/<paliwo>.csv                               # NEW: hamownia DimSport (po konwersji z PDF)
└── porownanie_paliw.html           # WYJŚCIE — regenerowane przez _gen_*.py
```

`input/` projektu jest archiwum oryginałów — generator z niego NIE czyta.

---

## Czym jest watcher

**Watcher** (potocznie „obserwator plików") = program-demon, który w pętli sprawdza
katalog z danymi i — gdy zauważy zmianę (modyfikacja / dodanie / usunięcie pliku) —
automatycznie uruchamia inny program (tu: generator HTML). Dzięki temu nie musisz
ręcznie pamiętać o regeneracji po każdej podmianie surowych danych.

Tutejszy `_watcher.py` jest implementacją **polling** (skanowanie co `--interval`
sekund), nie `inotify` — działa wszędzie, ale „karmi" CPU co 2 s. Dla 68 plików
.csv/.txt to jest <1 % rdzenia, więc nieistotne.

Mechanizm:

1. Zbiera **sygnaturę** każdego śledzonego pliku: `(mtime_ns, size)` →
   skrót SHA-1 całego zestawu.
2. Co `INTERVAL` sekund przelicza i porównuje z poprzednią sygnaturą.
3. Gdy się różni — czeka `DEBOUNCE` sekund i sprawdza ponownie, żeby NIE złapać
   pliku w trakcie zapisu (np. edytor zapisuje po kawałku, kopia rsync).
4. Drukuje listę zmian (`+` dodane, `-` usunięte, `~` zmodyfikowane) i odpala
   `python3 _gen_porownanie_paliw.py`.

Pętla kończy się Ctrl+C.

---

## Pytanie kontrolne: czy podmiana pliku .txt aktualizuje dashboard?

**Tak — jeśli watcher chodzi.** Sekwencja (przykład dla pliku AVL):

1. Wgrywasz nowy `ON 0 Nm excel.txt` do
   `dane_zrodlowe/Lab_2/06-05-2026 paliwa ciekłe/AVL indicom/` (np. przez serwer
   plików — drag & drop nadpisze stary).
2. Watcher w ciągu 2 s wykryje zmianę `mtime`/`size`, odczeka 1,5 s na
   stabilizację, wyprintuje `~ Lab_2/06-05-2026 paliwa ciekłe/AVL indicom/ON 0 Nm excel.txt`
   i uruchomi generator.
3. Po ~13 s `porownanie_paliw.html` jest nadpisany. Wystarczy F5 w przeglądarce.

Analogicznie podmieniasz `*_odczyty.csv` w katalogu `Analizator - filmy/` — watcher
łapie też zmiany `.csv` w katalogu analizatora.

**Bez watchera** (tylko ręcznie):

```bash
python3 analysis/porownanie-paliw/_gen_porownanie_paliw.py
```

---

## Uruchamianie

Z głównego folderu projektu:

```bash
cd /mnt/data/sprawozdania/projekty/przyst-zr-nap-d-spal-pal-odn

# Pętla — zostaw odpalone na czas pracy z danymi:
python3 analysis/porownanie-paliw/_watcher.py

# Jednorazowa regeneracja (np. po ręcznych zmianach, do CI):
python3 analysis/porownanie-paliw/_watcher.py --once

# Wolniejszy polling — gdy edytujesz duże pliki i nie chcesz fałszywych triggerów:
python3 analysis/porownanie-paliw/_watcher.py --interval 5 --debounce 3
```

Parametry CLI watchera:

| Flaga | Domyślnie | Znaczenie |
|---|---|---|
| `--interval N` | 2 s | jak często skanować katalog danych |
| `--debounce N` | 1,5 s | pauza po wykryciu zmiany — czeka aż system się ustabilizuje (edytor / sync) |
| `--once` | — | jedna regeneracja i koniec (bez pętli) |

Brak `--interval`/`--debounce` ⇒ defaulty. Ctrl+C kończy pętlę czysto.

---

## Co dokładnie czyta generator

| Sygnał | Źródło | Format |
|---|---|---|
| RPM, M_e, M_e,zad, czas wtrysku, dawka, korekta itp. (EOBD ~ 60 parametrów) | `dane_zrodlowe/Lab_2/Pliki z MultiEcuScan/<paliwo>/*<obc>.csv` | UTF-16, separator TAB, kropka jako separator dziesiętny po normalizacji |
| p_c(α), p_i, p_c,max, (dp/dα)_max, n_AVL (indykator) | `dane_zrodlowe/Lab_2/.../AVL indicom/*.txt` | Latin-1, format AVL Indicom (nagłówek + bloki danych) |
| CO, HC, CO₂, O₂, NOₓ, λ (analizator spalin Hermann; ON+H₂, OR+H₂, 5 obciążeń) | `dane_zrodlowe/Lab_2/.../Analizator - filmy/*_odczyty.csv` | UTF-8, separator `,`, kropka jako separator dziesiętny; szereg czasowy 1 Hz |
| n_silnika, v_pojazdu, M_obr, P_eff, T_powietrza (hamownia DimSport; 6 paliw × 5 obciążeń × 4–5 prób) | `dane_zrodlowe/Lab_2/Pliki z hamowni/csv/<paliwo>.csv` | UTF-8, separator `,`; kolumny `opor_nm,obr_min,km_h,moment_nm,moc_kw,t_powietrza_c,proba`. Generator splituje plik po `opor_nm` → 5 obciążeń. |

Generator buduje:

1. JSON danych (osadzony inline w `<script>` — strona jest „samowystarczalna").
2. Strona Chart.js z:
   - przyciskami wyboru paliw / obciążeń,
   - przełącznikiem AVL ⇄ MES,
   - eksportem PNG/ZIP,
   - widokiem wykresów dostosowanych (multi-parametr, ±σ),
   - własnym fontem FL Pismo Techniczne (wszyty base64 z `_font_*.b64`).

Wynik ląduje OBOK generatora: `porownanie-paliw/porownanie_paliw.html`.

---

## Plan, gdy coś się sypie

1. **Watcher nic nie wykrywa** → sprawdź, czy plik faktycznie wszedł do
   `dane_zrodlowe/` (a nie do `input/`); sprawdź uprawnienia odczytu.
2. **Generator pada na nowym pliku** → patrzeć w stdout watchera; najczęściej to
   plik z inną sygnaturą AVL (np. wersja oprogramowania zmieniła kolumny) —
   wtedy trzeba dotknąć `_gen_porownanie_paliw.py` (parser AVL ~linie 200–260).
3. **HTML pusty / brak serii** → włącz w przeglądarce konsolę DevTools (F12) —
   generator emituje warningi w bloku „Sanity OK" na końcu konsoli, brak
   którejś sekcji to czerwony alert.

---

## Czego pipeline NIE robi

- **Nie modyfikuje `input/`** — to surowe oryginały (chronione przez zwyczaj, nie chmod).
- **Nie korzysta z Lab_1** — Lab_1 ma tylko PDFy i protokoły do sprawozdania.
- **Nie generuje statycznych PNG-ów do sprawozdania** — to robi `scripts/wykres_*.py`
  (siedem osobnych skryptów piszących do `Sprawozdanie/Wykresy wybrane/`).
- **Nie wstawia danych do DOCX** — od tego jest `export_wtryskiwanie.py`.

## Licencja

Copyright (c) 2026 Karol Furtak. **Wszelkie prawa zastrzeżone.** Użycie komercyjne, kopiowanie, rozpowszechnianie i modyfikowanie wyłącznie za pisemną zgodą autora — szczegóły w pliku [LICENSE](LICENSE).
