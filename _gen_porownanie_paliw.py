#!/usr/bin/env python3
# Interaktywne porównanie N dowolnych serii pomiarowych:
#   - MultiEcuScan (parametry sterowania silnikiem vs. czas)
#   - AVL Indicom  (parametry indykowane vs. numer cyklu)
# UI w standardzie rysunku technicznego (FL Pismo Techniczne, czarne osie, jasnoszare gridy).
# Każdy wykres: zoom (scroll/pinch/drag), ↺ Reset widoku, × Ukryj, 💾 Zapis PNG hi-res w wybranej
# proporcji (gotowe do wstawienia w docx). Stan w localStorage.
# Wynik: analysis/porownanie_paliw.html (Chart.js, standalone).
#
# ============================================================================
# STAŁE REGUŁY UI/RESPONSYWNOŚCI/TOUCH (NIE USUWAJ — incydenty z czerwca 2026):
# ============================================================================
# (1) ZAWSZE wstaw `<meta name="viewport" content="width=device-width, initial-scale=1">`
#     w <head>. Bez tego przeglądarka udaje desktop 980px, więc przy zoom +
#     na ekranie dotykowym/wąskim — prawa kolumna grid'a UCIEKA POZA EKRAN
#     i nie da się jej zobaczyć ani scrollem poziomym (overflow-x:hidden).
# (2) Grid wykresów MUSI używać `repeat(auto-fit, minmax(<min>px, 1fr))`
#     zamiast `repeat(2, 1fr)` + media query. auto-fit sam zwija do 1 kolumny
#     gdy nie ma miejsca na 2 — działa przy zoom, dotyku i obrocie urządzenia.
# (3) Każdy <canvas> Chart.js z włączonym zoom pluginem MUSI mieć
#     `touch-action: none` — inaczej pinch zoomuje stronę, nie wykres.
# (4) Globalnie: `*,*::before,*::after { box-sizing: border-box }` +
#     `html,body { max-width:100%; overflow-x:hidden }` — zabezpieczenie
#     przed niespodziewanym horizontal-scroll od pojedynczego za-szerokiego dziecka.
# (5) `.card { min-width: 0 }` — bez tego grid-item z canvas-em w środku
#     ROZPYCHA kolumnę i znów łamie wrap.
# (6) Tap-targety: dla `@media (pointer:coarse)` powiększyć przyciski do
#     min 36×36 px i czcionkę do ≥14 px. Standardowe 11-12 px nie nadają się
#     na palec.
# (7) Pasek kontrolny `position: sticky; top:0` — przy długim grid wykresów
#     przyciski globalne muszą zostać w zasięgu kciuka.
# (8) Oś X każdej skali typu 'linear' (Chart.js) MUSI mieć `bounds:'data'` +
#     `offset:false`. Domyślne `bounds:'ticks'` wydłuża oś do następnej
#     okrągłej działki POZA max(x) danych — w praktyce zostawia pusty pas
#     ~1/6 szerokości wykresu po prawej. `bounds:'data'` przycina oś do
#     rzutu najdłuższej krzywej na oś x i automatycznie poprawia czytelność.
#     Dotyczy WSZYSTKICH wykresów w aplikacji (MES vs t, AVL vs cykl).
# (9) „Zapisz wszystkie" MUSI pakować PNG-i do JEDNEGO .zip (JSZip), nigdy
#     N kolejnych <a download> klików. Pierwszy klik zużywa user-gesture token,
#     drugi i kolejne Chrome/Edge cicho odrzucają. 500 ms setTimeout NIE pomaga
#     (Chrome 113+ gating jest gesture-based, nie czasowy). Jeden plik = jeden
#     token = ZAWSZE działa. Fallback: gdy JSZip offline → osobne pobrania
#     z gap 700 ms i toast informujący użytkownika.
# (10) Wygładzanie (smoothing) ZAWSZE per-źródło, nigdy globalnie. MultiEcuScan
#     i AVL mają zupełnie różne charakterystyki sygnału (MES = regularne próbki
#     ECU ~1 Hz, AVL = 200+ cykli z jitter cyklowym). Globalny smoothing zniekształca
#     MES (gładzi już-gładkie). Toggle musi mieć granularność per-źródło,
#     nieparzyste okno (centrowanie), domyślnie 5, zakres 3..21. Wymóg: toggle
#     w UI, NIE w obszarze drukowanym (klasa drop-on-print → @media print display:none).
# (11) Wykres niestandardowy multi-parametr: WSZYSTKIE parametry MUSZĄ pochodzić
#     z TEGO SAMEGO źródła (oś X = czas LUB cykl — mieszanie nie ma sensu fizycznego).
#     Parametry grupowane po jednostce → 1 oś Y na unikalną jednostkę (max 4).
#     Pierwsza oś rysuje siatkę poziomą, kolejne NIE (siatki różnych skal nakładają
#     się chaotycznie). Tylko PIERWSZY parametr w buildCustomDatasets pisze
#     annotacje granic obciążeń (inaczej duplikaty 2-3-4×).
# (12) Instrukcja/legenda u góry MUSI być gridem chip+opis (jedna zasada per
#     wiersz, 140 px chip + opis), nigdy zlepionym akapitem 6 zdań. Akapit
#     czyta się wolno, użytkownik gubi „gdzie była ta informacja o zielonych
#     etykietach". Grid = jedno spojrzenie wystarczy.
# (13) State w localStorage MUSI mieć bump-version w kluczu przy każdej zmianie
#     schemy (v2 → v3). Bez tego stary state z brakującymi polami (avlSmooth,
#     customCharts) wczytany do nowego kodu wywoli undefined-property errors
#     dopiero przy interakcji. Bump = guarantee czystego startu.
# ============================================================================

import os, json, glob, sys, re

LAB2 = os.path.join(os.path.dirname(__file__), 'dane_zrodlowe', 'Lab_2')
BASE_MES = os.path.join(LAB2, 'Pliki z MultiEcuScan')
AVL_DIRS = [
    os.path.join(LAB2, '06-05-2026 paliwa ciekłe',         'AVL indicom'),
    os.path.join(LAB2, '27-05-2026 paliwa ciekłe+gazowe', 'AVL indicom'),
]
# Analizator spalin (Hermann) — szeregi czasowe 1 Hz wyciągnięte z nagrań LCD.
# Pliki: <paliwo> <obc>_odczyty.csv, format UTF-8, separator ',' (kropka jako sep. dziesiętny).
GAS_DIRS = [
    os.path.join(LAB2, '27-05-2026 paliwa ciekłe+gazowe', 'Analizator - filmy'),
]
# Hamownia DimSport — 6 plików <paliwo>.csv z kolumnami:
#   opor_nm,obr_min,km_h,moment_nm,moc_kw,t_powietrza_c,proba
# Pojedynczy plik zawiera 4–5 prób × 5 obciążeń → split po opor_nm na 5 segmentów.
# Oś X = numer próby (1..N) w danym punkcie pracy.
HAM_DIRS = [
    os.path.join(LAB2, 'Pliki z hamowni', 'csv'),
]

GROUPS = ['ON', 'ON+H2', 'ON+LPG', 'OR', 'OR+H2', 'OR+LPG']
LOADS  = ['0Nm', '20Nm', '40Nm', '60Nm', '80Nm']

# AVL: PRZYJAZNE nazwy parametrów (suffix "(AVL)" odróżnia od MultiEcuScan)
AVL_COL_MAP = {
    # raw_header → (display_name, display_unit)
    'IMEP1': ('IMEP (AVL)',           'MPa'),
    'PMAX1': ('p_max (AVL)',          'MPa'),
    'RMAX1': ('(dp/dα)_max (AVL)',    'MPa/°OWK'),
    'SPEED': ('Obroty silnika (AVL)', 'obr/min'),
}

# Analizator spalin: nazwy kolumn z plików _odczyty.csv → przyjazna nazwa (z suffixem
# „(Analizator)" odróżniającym od innych źródeł) + jednostka.
GAS_COL_MAP = {
    'CO_%vol':    ('CO (Analizator)',   '%vol'),
    'HC_ppmMet':  ('HC (Analizator)',   'ppmMet'),
    'CO2_%vol':   ('CO₂ (Analizator)',  '%vol'),
    'O2_%vol':    ('O₂ (Analizator)',   '%vol'),
    'NOx_ppmvol': ('NOₓ (Analizator)',  'ppmvol'),
    'lambda':     ('λ (Analizator)',    '-'),
}

# Hamownia DimSport: nazwy kolumn z plików <paliwo>.csv → przyjazna nazwa
# (suffix „(Hamownia)" odróżnia od innych źródeł) + jednostka.
HAM_COL_MAP = {
    'obr_min':       ('Obroty silnika (Hamownia)',         'obr/min'),
    'km_h':          ('Prędkość pojazdu (Hamownia)',       'km/h'),
    'moment_nm':     ('Moment obrotowy (Hamownia)',        'N·m'),
    'moc_kw':        ('Moc efektywna (Hamownia)',          'kW'),
    't_powietrza_c': ('Temperatura powietrza (Hamownia)',  '°C'),
}


def read_csv_utf16(path):
    raw = open(path, 'rb').read().decode('utf-16', errors='replace')
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    header = [c.strip().strip('"') for c in lines[0].split('\t')]
    units  = [c.strip().strip('"') for c in lines[1].split('\t')]
    # Ostatnia kolumna to TAG (string) — odrzucamy
    n_num = len(header) - 1
    rows = []
    for ln in lines[2:]:
        parts = ln.split('\t')
        try:
            row = [float(parts[i].strip().strip('"')) for i in range(n_num)]
            rows.append(row)
        except (ValueError, IndexError):
            continue
    return header[:n_num], units[:n_num], rows


def find_file_mes(group, load):
    folder = os.path.join(BASE_MES, group)
    cands = glob.glob(os.path.join(folder, f'*{load}.csv'))
    return cands[0] if cands else None


def read_avl_txt(path):
    """AVL Indicom export: TAB-separated ASCII, comma decimal.
       Linia 1 = nagłówki kolumn, linia 2 = jednostki, dalej liczby.
       Ostatnia kolumna zwykle pusta (trailing TAB) — odrzucamy.
    """
    raw = open(path, 'rb').read().decode('latin-1', errors='replace')
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    if len(lines) < 3:
        return [], [], []
    header = [c.strip() for c in lines[0].split('\t')]
    units  = [c.strip() for c in lines[1].split('\t')]
    # odfiltruj puste/trailing
    keep_idx = [i for i, h in enumerate(header) if h]
    header = [header[i] for i in keep_idx]
    units  = [units[i]  for i in keep_idx]
    rows = []
    for ln in lines[2:]:
        parts = ln.split('\t')
        try:
            row = []
            for i in keep_idx:
                row.append(float(parts[i].strip().replace(',', '.')))
            rows.append(row)
        except (ValueError, IndexError):
            continue
    return header, units, rows


def read_gas_csv(path):
    """Plik _odczyty.csv analizatora spalin:
       header: t_sekundy,CO_%vol,HC_ppmMet,CO2_%vol,O2_%vol,NOx_ppmvol,lambda
       UTF-8, separator ',', kropka jako sep. dziesiętny.
       Zwraca (header[1:], rows: list[ list[float] ]) — bez czasu (osobno).
    """
    raw = open(path, 'r', encoding='utf-8', errors='replace').read()
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    if len(lines) < 2:
        return [], [], []
    header = [c.strip() for c in lines[0].split(',')]
    t = []
    rows = []
    for ln in lines[1:]:
        parts = [c.strip() for c in ln.split(',')]
        if len(parts) < len(header):
            continue
        try:
            t.append(float(parts[0]))
            rows.append([float(parts[i]) for i in range(1, len(header))])
        except ValueError:
            continue
    return header[1:], t, rows


def read_ham_csv(path):
    """Plik <paliwo>.csv hamowni DimSport. Kolumny:
       opor_nm, obr_min, km_h, moment_nm, moc_kw, t_powietrza_c, proba
       Plik zawiera 4–5 prób × 5 obciążeń. Splitujemy po opor_nm na 5 segmentów.
       Zwracamy dict load_str → {'proby': [int], 'cols': {raw_col → [float]}}
       Pliki agregaty (hamownia_all, hamownia_srednie) NIE są wczytywane —
       generator buduje agregaty sam (widok słupkowy mean/max/min).
    """
    raw = open(path, 'r', encoding='utf-8', errors='replace').read()
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    if len(lines) < 2:
        return {}
    header = [c.strip() for c in lines[0].split(',')]
    if 'opor_nm' not in header or 'proba' not in header:
        return {}
    i_opor  = header.index('opor_nm')
    i_proba = header.index('proba')
    # kolumny danych = wszystko poza opor_nm i proba, w kolejności pliku
    data_cols = [(i, h) for i, h in enumerate(header) if h not in ('opor_nm', 'proba')]
    out = {}
    for ln in lines[1:]:
        parts = [c.strip() for c in ln.split(',')]
        if len(parts) < len(header):
            continue
        try:
            opor  = int(float(parts[i_opor]))
            proba = int(float(parts[i_proba]))
            vals  = [float(parts[i]) for i, _ in data_cols]
        except ValueError:
            continue
        load = f'{opor}Nm'
        if load not in out:
            out[load] = {'proby': [], 'cols': {h: [] for _, h in data_cols}}
        out[load]['proby'].append(proba)
        for (_, h), v in zip(data_cols, vals):
            out[load]['cols'][h].append(v)
    return out


def parse_ham_filename(fname):
    """Mapuje '<paliwo>.csv' → group. Pliki zbiorcze są pomijane."""
    stem = re.sub(r'\.[^.]+$', '', fname).strip()
    if stem.lower() in ('hamownia_all', 'hamownia_srednie'):
        return None
    norm = re.sub(r'\s+', '', stem.replace('%', '').lower())
    has_or  = norm.startswith('or')
    has_on  = norm.startswith('on') and not has_or
    has_h2  = 'h2'  in norm
    has_lpg = 'lpg' in norm
    if has_or:    base = 'OR'
    elif has_on:  base = 'ON'
    else: return None
    if has_h2:    return f'{base}+H2'
    elif has_lpg: return f'{base}+LPG'
    else:         return base


def parse_gas_filename(fname):
    """Mapuje '<paliwo> <obc> Nm_odczyty.csv' → (group, load).
       Akceptuje też 'OR10hex H2 0 _odczyty.csv' (z luźną spacją zamiast Nm).
    """
    stem = re.sub(r'\.[^.]+$', '', fname).strip()
    stem = re.sub(r'_odczyty$', '', stem, flags=re.I).strip()
    m = re.search(r'(\d+)\s*(?:Nm)?\s*$', stem)
    if not m:
        return None, None
    load = f'{int(m.group(1))}Nm'
    head = stem[:m.start()].strip()
    head_norm = head.replace('%', '').lower()
    head_norm = re.sub(r'\s+', ' ', head_norm).strip()
    has_or  = 'or10hex' in head_norm or head_norm.startswith('or ')
    has_h2  = bool(re.search(r'\bh2\b',  head_norm))
    has_lpg = bool(re.search(r'\blpg\b', head_norm))
    if has_or:
        base = 'OR'
    elif head_norm.startswith('on'):
        base = 'ON'
    else:
        return None, None
    if has_h2:    group = f'{base}+H2'
    elif has_lpg: group = f'{base}+LPG'
    else:         group = base
    return group, load


def parse_avl_filename(fname):
    """Mapuje nazwę pliku AVL → (group, load) w taksonomii MES.
       Akceptuje: 'ON 0 Nm excel.txt', 'OR10%hex 20 Nm excel.txt',
                  'ON H2 40 Nm.txt', 'OR10hex LPG 60 Nm.txt',
                  'OR10hex H2 0 .MOV/.txt' itp.
    """
    stem = re.sub(r'\.[^.]+$', '', fname).strip()
    stem = re.sub(r'\s*excel\s*$', '', stem, flags=re.I).strip()
    # Wyłuskaj „<N> Nm" lub „<N>" przed końcem (z opcjonalnym Nm)
    m = re.search(r'(\d+)\s*(?:Nm)?\s*$', stem)
    if not m:
        return None, None
    load = f'{int(m.group(1))}Nm'
    head = stem[:m.start()].strip()
    head_norm = head.replace('%', '').lower()
    head_norm = re.sub(r'\s+', ' ', head_norm).strip()
    # OR10hex / OR10%hex → OR
    has_or  = 'or10hex' in head_norm or head_norm.startswith('or ')
    has_h2  = bool(re.search(r'\bh2\b',  head_norm))
    has_lpg = bool(re.search(r'\blpg\b', head_norm))
    if has_or:
        base = 'OR'
    elif head_norm.startswith('on'):
        base = 'ON'
    else:
        return None, None
    if has_h2:   group = f'{base}+H2'
    elif has_lpg: group = f'{base}+LPG'
    else:        group = base
    return group, load


# ---- Wczytanie MultiEcuScan ---------------------------------------------
# dataset[g][L] = {'t', 'params',                                    # MES (czas)
#                  'avl_cycles', 'avl_params',                       # AVL (cykl)
#                  'gas_t',      'gas_params',                       # Analizator spalin (czas)
#                  'ham_proba',  'ham_params'}                       # Hamownia (nr próby)
dataset = {}
all_params_mes = {} # name → unit  (parametry MES)
all_params_avl = {} # name → unit  (parametry AVL)
all_params_gas = {} # name → unit  (parametry analizatora spalin)
all_params_ham = {} # name → unit  (parametry hamowni DimSport)

for g in GROUPS:
    dataset[g] = {}
    for L in LOADS:
        path = find_file_mes(g, L)
        if not path:
            print(f'BRAK MES: {g}/{L}', file=sys.stderr)
            continue
        hdr, un, rows = read_csv_utf16(path)
        if not rows:
            continue
        t = [r[0] for r in rows]
        params = {}
        for i in range(1, len(hdr)):
            name = hdr[i]
            params[name] = {'unit': un[i], 'data': [r[i] for r in rows]}
            all_params_mes.setdefault(name, un[i])
        dataset[g][L] = {'t': t, 'params': params,
                          'avl_cycles': None, 'avl_params': {},
                          'gas_t': None,     'gas_params': {},
                          'ham_proba': None, 'ham_params': {}}
        print(f'  OK MES {g}/{L}: {len(t)} próbek, {len(params)} parametrów')

# ---- Wczytanie AVL Indicom ----------------------------------------------
avl_count = 0
for avl_dir in AVL_DIRS:
    if not os.path.isdir(avl_dir):
        print(f'BRAK katalogu AVL: {avl_dir}', file=sys.stderr)
        continue
    for fname in sorted(os.listdir(avl_dir)):
        if not fname.lower().endswith('.txt'):
            continue
        g, L = parse_avl_filename(fname)
        if g is None or g not in GROUPS or L not in LOADS:
            print(f'  ? AVL nieznane: {fname} → ({g}, {L})', file=sys.stderr)
            continue
        path = os.path.join(avl_dir, fname)
        hdr, un, rows = read_avl_txt(path)
        if not rows:
            print(f'  ? AVL brak danych: {fname}', file=sys.stderr)
            continue
        try:
            cyc_idx = hdr.index('Cycle')
        except ValueError:
            print(f'  ? AVL brak kolumny Cycle: {fname}', file=sys.stderr)
            continue
        cycles = [int(r[cyc_idx]) for r in rows]
        avl_params = {}
        for i, h in enumerate(hdr):
            if i == cyc_idx:
                continue
            if h not in AVL_COL_MAP:
                continue
            disp_name, disp_unit = AVL_COL_MAP[h]
            avl_params[disp_name] = {'unit': disp_unit,
                                      'data': [r[i] for r in rows]}
            all_params_avl.setdefault(disp_name, disp_unit)
        # zabezpieczenie: jeśli MES dla tego (g,L) nie istnieje, utwórz pusty kontener
        if L not in dataset[g]:
            dataset[g][L] = {'t': [], 'params': {},
                              'avl_cycles': None, 'avl_params': {},
                              'gas_t': None,     'gas_params': {},
                              'ham_proba': None, 'ham_params': {}}
        dataset[g][L]['avl_cycles'] = cycles
        dataset[g][L]['avl_params'] = avl_params
        avl_count += 1
        print(f'  OK AVL {g}/{L}: {len(cycles)} cykli, {len(avl_params)} parametrów  [{fname}]')
print(f'  Razem AVL: {avl_count} plików')

# ---- Wczytanie Analizator spalin (Hermann) -------------------------------
gas_count = 0
for gas_dir in GAS_DIRS:
    if not os.path.isdir(gas_dir):
        print(f'BRAK katalogu Analizator: {gas_dir}', file=sys.stderr)
        continue
    for fname in sorted(os.listdir(gas_dir)):
        # czytamy WYŁĄCZNIE szeregi czasowe (_odczyty.csv); _srednia.csv to pochodna
        if not fname.lower().endswith('_odczyty.csv'):
            continue
        g, L = parse_gas_filename(fname)
        if g is None or g not in GROUPS or L not in LOADS:
            print(f'  ? GAS nieznane: {fname} → ({g}, {L})', file=sys.stderr)
            continue
        path = os.path.join(gas_dir, fname)
        hdr, t, rows = read_gas_csv(path)
        if not rows:
            print(f'  ? GAS brak danych: {fname}', file=sys.stderr)
            continue
        gas_params = {}
        for i, h in enumerate(hdr):
            if h not in GAS_COL_MAP:
                continue
            disp_name, disp_unit = GAS_COL_MAP[h]
            gas_params[disp_name] = {'unit': disp_unit,
                                      'data': [r[i] for r in rows]}
            all_params_gas.setdefault(disp_name, disp_unit)
        if L not in dataset[g]:
            dataset[g][L] = {'t': [], 'params': {},
                              'avl_cycles': None, 'avl_params': {},
                              'gas_t': None,     'gas_params': {},
                              'ham_proba': None, 'ham_params': {}}
        dataset[g][L]['gas_t']      = t
        dataset[g][L]['gas_params'] = gas_params
        gas_count += 1
        print(f'  OK GAS {g}/{L}: {len(t)} próbek, {len(gas_params)} parametrów  [{fname}]')
print(f'  Razem GAS: {gas_count} plików')

# ---- Wczytanie Hamownia DimSport -----------------------------------------
# Pojedynczy plik <paliwo>.csv → wszystkie obciążenia (split po opor_nm). Każdy
# segment ląduje w `dataset[g][L]` jako 'ham_proba' (oś X) + 'ham_params'.
ham_count = 0
for ham_dir in HAM_DIRS:
    if not os.path.isdir(ham_dir):
        print(f'BRAK katalogu Hamownia: {ham_dir}', file=sys.stderr)
        continue
    for fname in sorted(os.listdir(ham_dir)):
        if not fname.lower().endswith('.csv'):
            continue
        g = parse_ham_filename(fname)
        if g is None or g not in GROUPS:
            # Pliki agregaty (hamownia_all/srednie) trafiają tu jako None — milcząco pomijamy.
            continue
        path = os.path.join(ham_dir, fname)
        per_load = read_ham_csv(path)
        if not per_load:
            print(f'  ? HAM brak danych: {fname}', file=sys.stderr)
            continue
        for L, blk in per_load.items():
            if L not in LOADS:
                print(f'  ? HAM nieznane obciążenie: {fname} → {L}', file=sys.stderr)
                continue
            ham_params = {}
            for raw_col, (disp_name, disp_unit) in HAM_COL_MAP.items():
                arr = blk['cols'].get(raw_col)
                if arr is None:
                    continue
                ham_params[disp_name] = {'unit': disp_unit, 'data': arr}
                all_params_ham.setdefault(disp_name, disp_unit)
            if L not in dataset[g]:
                dataset[g][L] = {'t': [], 'params': {},
                                  'avl_cycles': None, 'avl_params': {},
                                  'gas_t': None,     'gas_params': {},
                                  'ham_proba': None, 'ham_params': {}}
            dataset[g][L]['ham_proba']  = blk['proby']
            dataset[g][L]['ham_params'] = ham_params
            ham_count += 1
            print(f'  OK HAM {g}/{L}: {len(blk["proby"])} prób, {len(ham_params)} parametrów  [{fname}]')
print(f'  Razem HAM: {ham_count} bloków (paliwo×obciążenie)')

# ---- Kolejność parametrów na pasku --------------------------------------
PARAM_ORDER_MES = [
    'Obroty silnika', 'Zużycie paliwa', 'Prędkość pojazdu',
    'Korekta wtrysku (cylinder 1)', 'Korekta wtrysku (cylinder 2)',
    'Korekta wtrysku (cylinder 3)', 'Korekta wtrysku (cylinder 4)',
    'Całkowita ilość paliwa', 'Oczekiwana ilość paliwa',
    'Dawka paliwa wtrysku (pilot)', 'Dawka paliwa wtrysku (pre)',
    'Dawka paliwa wtrysku (MAIN)', 'Dawka paliwa wtrysku (after)',
    'Dawka paliwa wtrysku (post)',
    'Kąt wyprzedzenia wtrysku (pilot)', 'Kąt wyprzedzenia wtrysku (pre)',
    'Kąt wyprzedzenia wtrysku (MAIN)', 'Kąt wyprzedzenia wtrysku (after)',
    'Kąt wyprzedzenia wtrysku (post)',
    'Czas wtrysku (pilot)', 'Czas wtrysku (pre)', 'Czas wtrysku (MAIN)',
    'Czas wtrysku (after)', 'Czas wtrysku (post)',
    'Masa powietrza zasysanego', 'Oczekiwana masa powietrza',
    'Ciśnienie doładowania', 'Oczekiwane ciśnienie doładowania',
    'Otwarcie zaworu EGR',
    'Zmierzone ciśnienie paliwa', 'Oczekiwane ciśnienie paliwa',
    'Temperatura silnika', 'Pozycja pedału przyspieszenia',
]
for k in all_params_mes:
    if k not in PARAM_ORDER_MES:
        PARAM_ORDER_MES.append(k)

PARAM_ORDER_AVL = ['IMEP (AVL)', 'p_max (AVL)', '(dp/dα)_max (AVL)', 'Obroty silnika (AVL)']
for k in all_params_avl:
    if k not in PARAM_ORDER_AVL:
        PARAM_ORDER_AVL.append(k)

PARAM_ORDER_GAS = ['CO (Analizator)', 'HC (Analizator)', 'CO₂ (Analizator)',
                   'O₂ (Analizator)', 'NOₓ (Analizator)', 'λ (Analizator)']
for k in all_params_gas:
    if k not in PARAM_ORDER_GAS:
        PARAM_ORDER_GAS.append(k)

PARAM_ORDER_HAM = ['Obroty silnika (Hamownia)', 'Prędkość pojazdu (Hamownia)',
                   'Moment obrotowy (Hamownia)', 'Moc efektywna (Hamownia)',
                   'Temperatura powietrza (Hamownia)']
for k in all_params_ham:
    if k not in PARAM_ORDER_HAM:
        PARAM_ORDER_HAM.append(k)

PARAMS = (
    [{'name': n, 'unit': all_params_mes[n], 'source': 'mes',
      'x_label': 'Czas [s]', 'x_unit': 's'}
     for n in PARAM_ORDER_MES if n in all_params_mes]
    +
    [{'name': n, 'unit': all_params_avl[n], 'source': 'avl',
      'x_label': 'Cykl [-]', 'x_unit': '-'}
     for n in PARAM_ORDER_AVL if n in all_params_avl]
    +
    [{'name': n, 'unit': all_params_gas[n], 'source': 'gas',
      'x_label': 'Czas [s]', 'x_unit': 's'}
     for n in PARAM_ORDER_GAS if n in all_params_gas]
    +
    [{'name': n, 'unit': all_params_ham[n], 'source': 'ham',
      'x_label': 'Numer próby [-]', 'x_unit': '-'}
     for n in PARAM_ORDER_HAM if n in all_params_ham]
)

payload = {
    'groups': GROUPS,
    'loads': LOADS,
    'params': PARAMS,
    'data': dataset,
}

# ---- Osadzony font FL Pismo Techniczne (woff2 base64) -------------------
HERE = os.path.dirname(__file__)
FONT_REG  = open(os.path.join(HERE, '_font_reg.b64'),  'r').read().strip()
FONT_POCH = open(os.path.join(HERE, '_font_poch.b64'), 'r').read().strip()

HTML = r"""<!DOCTYPE html><html lang="pl"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<!-- only light: zapobiega inwersji wstrzykiwanej przez przeglądarki dark-mode
     (czarne osie i jasnoszare gridy zaprojektowane na białe tło rysunku
     technicznego — reguła § 8.6 SKILL.md wykresy-interaktywne). -->
<meta name="color-scheme" content="only light">
<title>Przystosowanie źródeł napędu do spalania paliw odnawialnych - wykresy</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-zoom@2.0.1/dist/chartjs-plugin-zoom.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-annotation@3.0.1/dist/chartjs-plugin-annotation.min.js"></script>
<!-- JSZip — pakujemy „zapisz wszystkie" do JEDNEGO pliku .zip, bo przeglądarki
     blokują N kolejnych programowych pobrań (po pierwszym tracony jest user-gesture
     token i Chrome/Edge cicho zrzucają resztę). Jeden download = jeden token = działa. -->
<script src="https://cdn.jsdelivr.net/npm/jszip@3.10.1/dist/jszip.min.js"></script>
<style>
 /* ---- FL Pismo Techniczne (woff2 osadzone) ----------------------------
    UWAGA — reguła "font ALBO atrybut, nigdy oba" (lekcja [2026-06-10/iter.7]):
    FL Pismo Techniczne Pochyle to OSOBNY krój z gotowymi pochyłymi glifami,
    nie wariant italic. Jeśli ustawimy jednocześnie font-family pochyłej rodziny
    i font-style:italic, przeglądarka nakłada SYNTETYCZNE pochylenie na już-pochyły
    glif → "podwójna kursywa", nieczytelne. Dlatego rejestrujemy obie rodziny
    jako style:normal i przełączamy się przez FONT-FAMILY, nigdy przez italic.
    Analogia do funkcji _italic_to_pochyle w eksporterze DOCX. */
 @font-face{
   font-family:'FL Pismo Techniczne';
   font-style:normal; font-weight:400;
   src:url(data:font/woff2;base64,__FONT_REG__) format('woff2');
 }
 @font-face{
   font-family:'FL Pismo Techniczne Pochyle';
   font-style:normal; font-weight:400;
   src:url(data:font/woff2;base64,__FONT_POCH__) format('woff2');
 }
 /* Fallback alias — gdyby gdziekolwiek przemknął się font-style:italic na FL
    Pismo Techniczne, podstawia się rodzina Pochyle (nie syntetyczne italic
    z generycznego "monospace" — efekt byłby gorszy niż brak kursywy). */
 @font-face{
   font-family:'FL Pismo Techniczne';
   font-style:italic; font-weight:400;
   src:url(data:font/woff2;base64,__FONT_POCH__) format('woff2');
 }

 /* ---- Standard rysunku technicznego ---------------------------------- */
 :root{
   --ink:#000; --ink-soft:#222; --paper:#fff; --paper-soft:#fafafa;
   --rule:#000; --grid:#cccccc; --grid-soft:#e6e6e6;
   --accent:#000;
 }
 *,*::before,*::after{box-sizing:border-box}
 html,body{font-family:'FL Pismo Techniczne','DejaVu Sans Mono',monospace;color:var(--ink);
           max-width:100%;overflow-x:hidden}
 body{margin:12px;background:var(--paper-soft)}
 h1{font-size:20px;margin:6px 0;letter-spacing:.5px;border-bottom:1px solid var(--rule);
    padding-bottom:4px}
 /* Instrukcja-grid: chip (etykieta) z lewej, opis z prawej. Każdy wiersz w gridzie
    o stałej szerokości chipa → wszystkie opisy ustawione w jednej kolumnie. */
 .legend{font-size:12px;color:var(--ink-soft);margin:2px 0 10px;
         display:grid;grid-template-columns:auto;gap:3px;
         background:var(--paper);border:1px solid var(--rule);padding:8px 10px}
 .legend-row{display:grid;grid-template-columns:140px 1fr;gap:10px;align-items:baseline}
 .legend-chip{display:inline-block;background:#000;color:#fff;padding:2px 8px;
              font-size:10px;letter-spacing:.6px;font-weight:700;text-align:center;
              text-transform:uppercase}
 .legend kbd{font-family:inherit;font-size:10px;padding:1px 5px;border:1px solid var(--rule);
             background:#fafafa;border-radius:0}
 .lg-green {color:#006400}
 .lg-yellow{color:#a06000}
 .lg-grey  {color:#999}
 .controls{background:var(--paper);border:1px solid var(--rule);border-radius:0;
           padding:10px;margin-bottom:12px;box-shadow:none}
 .series-row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:6px}
 .series-row .tag{display:inline-block;min-width:78px;font-weight:700;padding:3px 8px;
                  border:1px solid var(--rule);color:#fff;text-align:center;font-size:12px;
                  letter-spacing:.5px}
 .controls select{font-family:inherit;font-size:13px;padding:3px 6px;
                  border:1px solid var(--rule);border-radius:0;
                  background:var(--paper);min-width:120px}
 .controls label{font-size:12px;color:var(--ink-soft);display:inline-flex;align-items:center;gap:5px}
 .btn-mini{font-family:inherit;font-size:11px;padding:2px 8px;border:1px solid var(--rule);
           background:var(--paper);border-radius:0;cursor:pointer;line-height:1.2}
 .btn-mini:hover{background:#eee}
 .btn-mini.danger{color:#a00;border-color:#a00}
 .btn-mini.danger:hover{background:#ffe8e8}
 .head{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;
       font-size:13px;font-weight:700;color:var(--ink);margin:10px 0 4px;gap:8px;
       letter-spacing:.4px}
 button{font-family:inherit;font-size:12px;padding:3px 10px;margin:0 4px 0 0;cursor:pointer;
        border:1px solid var(--rule);background:var(--paper);border-radius:0}
 button:hover{background:#eee}
 .row{display:flex;flex-wrap:wrap;gap:6px;margin-top:4px}
 label.chk{display:inline-flex;align-items:center;font-size:12px;
           padding:3px 8px;border:1px solid var(--rule);border-radius:0;
           background:var(--paper);cursor:pointer;user-select:none;gap:5px}
 label.chk input{margin:0}
 label.chk.off{opacity:.5}
 label.chk.all-avail{border:2px solid #006400;background:#eaf6ea;font-weight:700}
 label.chk.all-avail.off{background:#eef3ee}
 label.chk.partial{border:1px dashed #a06000;background:#fff7e0}
 label.chk.partial.off{background:#faf3df}
 label.chk.unavail{opacity:.35;background:#eee;cursor:not-allowed;
                    text-decoration:line-through;pointer-events:none}
 .miss{font-size:10px;color:#a06000;margin-left:3px;font-style:italic}
 /* Auto-fit: 2 kolumny gdy zmieści się ≥560px na kolumnę, inaczej 1 kolumna.
    Działa przy zoom przeglądarki, na ekranach dotykowych i w wąskich oknach. */
 .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(560px,1fr));
       gap:14px;width:100%;max-width:100%}
 .card{background:var(--paper);border:1px solid var(--rule);border-radius:0;padding:10px 10px 8px;
       box-shadow:none;position:relative;min-width:0;max-width:100%}
 .card h2{font-size:13px;margin:0 0 6px 0;color:var(--ink);padding-right:130px;
          letter-spacing:.4px;font-weight:700;
          border-bottom:1px solid var(--rule);padding-bottom:3px}
 /* Jednostka w tytule wykresu — font Pochyle zamiast atrybutu italic
    (lekcja 2.14 — "font ALBO atrybut, nigdy oba"). */
 .card h2 .ph{font-family:'FL Pismo Techniczne Pochyle','FL Pismo Techniczne',monospace;
              font-style:normal;font-weight:400;color:#444}
 .card h2 .fuels{font-style:normal;font-weight:400;color:#444;letter-spacing:0;font-size:11px;
                 display:block;margin-top:2px}
 .card .icon-btn{position:absolute;top:8px;background:var(--paper);
                 border:1px solid var(--rule);font-size:13px;line-height:1;
                 color:var(--ink);cursor:pointer;padding:3px 6px;border-radius:0;
                 font-family:inherit;font-weight:400}
 .card .icon-btn:hover{background:#eee}
 .card .close-btn{right:8px;font-size:14px;border-color:#a00;color:#a00}
 .card .close-btn:hover{background:#ffe8e8}
 .card .reset-btn{right:38px}
 .card .save-btn{right:72px}
 .card .print-btn{right:106px}
 /* touch-action:none — chartjs-plugin-zoom przejmuje pinch/pan; bez tego przeglądarka
    porywa gest i zoomuje całą stronę zamiast wykresu */
 .card canvas{height:280px !important;max-width:100%;touch-action:none}
 .nodata{font-size:11px;color:#666;text-align:center;padding:60px 0;font-style:italic}
 /* Stats pod wykresem — GRID o stałych kolumnach.
    Każda seria = jeden wiersz, kolumny wyrównane między wszystkimi wykresami:
    swatch | label | śr | min | max+jednostka. tabular-nums = liczby
    w monospace-szerokości aby średnie/min/max ustawiały się idealnie pod sobą. */
 .stats{font-size:11px;color:var(--ink-soft);margin:4px 0 0;
        display:grid;
        grid-template-columns:22px max-content max-content max-content 1fr;
        column-gap:14px;row-gap:2px;align-items:baseline;
        border-top:1px dashed var(--grid);padding-top:4px;
        font-variant-numeric:tabular-nums}
 .stats b{color:var(--ink)}
 .stats .swatch{display:inline-block;width:18px;height:2px;
                align-self:center;justify-self:start;border:0}
 .global-tools{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:11px;
               color:var(--ink-soft)}
 .global-tools select{font-family:inherit;font-size:11px;padding:2px 4px;
                      border:1px solid var(--rule);background:var(--paper);border-radius:0}
 /* Pasek kontrolny — sticky aby zostawał widoczny przy długim grid */
 .controls{position:sticky;top:0;z-index:10}

 /* Ekrany dotykowe / rysik (telefon, tablet, panel dotykowy):
    większe tap-targety i czcionka, by paluch trafił w przycisk.
    pointer:coarse = urządzenie bez kursora myszy */
 @media (pointer:coarse){
   button, .btn-mini, .card .icon-btn, label.chk, .controls select,
   .global-tools select, .global-tools button{
     min-height:36px;min-width:36px;font-size:14px;padding:6px 12px}
   .card h2{font-size:15px;padding-right:170px}
   .card .icon-btn{font-size:16px;padding:6px 10px;top:6px}
   .card .close-btn{right:6px}
   .card .reset-btn{right:48px}
   .card .save-btn{right:90px}
   .card .print-btn{right:132px}
   label.chk{font-size:14px}
 }

 /* Bardzo wąskie viewporty (telefon w pionie, mocny zoom przeglądarki):
    1 kolumna gwarantowana, mniejsze marginesy, krótsza wysokość wykresu */
 @media (max-width:640px){
   body{margin:6px}
   .card{padding:8px 8px 6px}
   .card canvas{height:240px !important}
   .card h2{padding-right:140px;font-size:12px}
 }

 /* ── Pasek narzędzi zaawansowanych (wygładzanie AVL + custom chart) ────
    Wizualnie odrobinę słabszy niż główny pasek, ale wciąż w sticky-controls.
    .drop-on-print → ukryte w @media print, bo eksport/druk to warstwa pasywna. */
 .adv-bar{display:flex;flex-wrap:wrap;gap:14px;align-items:center;
          margin-top:8px;padding:6px 0 0;border-top:1px dashed var(--grid);
          font-size:12px;color:var(--ink-soft)}
 .adv-toggle{display:inline-flex;align-items:center;gap:6px;font-size:12px}
 .adv-sep{color:#a06000;font-weight:700}
 @media print{ .drop-on-print{display:none !important} }

 /* ── Wykresy niestandardowe ─────────────────────────────────────────────
    Karty wykresów custom mieszają się z normalnymi w gridzie. Wyróżnia
    je czarno-szara obwódka i czarny chip CUSTOM (zgodnie ze stylem
    rysunku technicznego — brak kolorów akcentowych). Edytor (chipsy +
    radio + input tytułu) ukrywany w wydruku (drop-on-print). */
 .card.custom{border-left:3px solid #000}
 .card.custom h2 .custom-mark{display:inline-block;background:#000;color:#fff;
   font-size:9px;letter-spacing:.5px;font-weight:700;padding:1px 6px;margin-right:6px;
   vertical-align:middle;text-transform:uppercase}
 /* Słupkowy: ta sama paleta dyskretnych chipów, lewa kreska zaakcentowana
    podwójną linią (rysunek techniczny — odróżnia od custom-chart). */
 .card.bar-view{border-left:4px double #000}
 .card.bar-view h2 .bar-mark{display:inline-block;background:#000;color:#fff;
   font-size:9px;letter-spacing:.5px;font-weight:700;padding:1px 6px;margin-right:6px;
   vertical-align:middle;text-transform:uppercase}
 @media print{ .card.bar-view h2 .bar-mark{display:none} }
 .custom-editor{font-size:11px;color:var(--ink-soft);margin:4px 0 8px;
   padding:6px 8px;background:#f7f7f7;border:1px dashed #888}
 .custom-editor .row{display:flex;flex-wrap:wrap;gap:5px;margin:3px 0;align-items:center}
 .custom-editor label.chip{display:inline-flex;align-items:center;gap:4px;
   padding:2px 7px;border:1px solid var(--rule);background:var(--paper);
   cursor:pointer;font-size:11px;user-select:none}
 .custom-editor label.chip.off{opacity:.45}
 .custom-editor label.chip.unavail{opacity:.3;background:#eee;cursor:not-allowed;
   text-decoration:line-through;pointer-events:none}
 .custom-editor input[type="text"]{font-family:inherit;font-size:12px;
   padding:2px 6px;border:1px solid var(--rule);background:var(--paper);
   border-radius:0;width:60%;max-width:340px}
 .custom-editor .src-pick label{margin-right:8px;font-size:11px}
 .custom-editor .src-pick input{margin:0 3px 0 0}
 @media print{
   .card.custom h2 .custom-mark{display:none}
   .custom-editor{display:none}
 }

 /* Offscreen kontener do renderu hi-res */
 #exportStage{position:absolute;left:-99999px;top:0;width:0;height:0;overflow:hidden}

 /* Toast */
 #toast{position:fixed;bottom:18px;left:50%;transform:translateX(-50%);
        background:var(--ink);color:#fff;padding:8px 14px;font-size:12px;
        border-radius:0;opacity:0;transition:opacity .2s;pointer-events:none;
        font-family:inherit;letter-spacing:.4px;z-index:1000}
 #toast.show{opacity:.95}
</style></head><body>

<h1>Przystosowanie źródeł napędu do spalania paliw odnawialnych - wykresy</h1>

<!-- Instrukcja: GRID chip+opis zamiast zlepionego akapitu.
     Każda zasada w osobnym wierszu (tag z lewej, treść z prawej) — paluch i oko trafia
     w jednym przebiegu. Wynik: czytelne na 640×480 konsoli i na monitorze, drukowalne
     (cała sekcja .legend ma class drop-on-print = display:none w @media print). -->
<div class="legend drop-on-print">
 <div class="legend-row"><span class="legend-chip">Serie</span><span>Dodawaj/usuwaj A, B, C, … (max 8) — paleta kolorów + dash-pattern rozróżnia je w trybie B&amp;W.</span></div>
 <div class="legend-row"><span class="legend-chip">Parametry</span><span><b>MultiEcuScan</b> (oś X = czas) ‖ <b>AVL Indicom</b> (oś X = nr cyklu) ‖ <b>Analizator spalin</b> (oś X = czas) ‖ <b>Hamownia DimSport</b> (oś X = nr próby). <span class="lg-green">●</span> dostępny we wszystkich seriach · <span class="lg-yellow">●</span> brak w niektórych (lista nazw paliw, których brak) · <span class="lg-grey">●</span> brak wszędzie. Uwaga: dane analizatora spalin są nagrane TYLKO dla par dual-fuel <b>ON+H2</b> i <b>OR+H2</b> (1 dzień badań, 27‑05‑2026) — dla pozostałych 4 paliw etykieta będzie zawsze pokazywać „(brak: ON, ON+LPG, OR, OR+LPG)".</span></div>
 <div class="legend-row"><span class="legend-chip">Sterowanie</span><span>Scroll / pinch = zoom · drag = pan · dwuklik = reset · <kbd>×</kbd> ukrywa wykres · <kbd>↺</kbd> reset · <kbd>💾</kbd> PNG · <kbd>🖨️</kbd> druk.</span></div>
 <div class="legend-row"><span class="legend-chip">Stan</span><span>Serie + zaznaczone parametry + wykresy niestandardowe są zapamiętywane (localStorage) — odświeżenie nie kasuje.</span></div>
 <div class="legend-row"><span class="legend-chip">Eksport</span><span><kbd>💾 Zapisz wszystkie</kbd> pakuje wszystkie wykresy do <b>jednego pliku .zip</b> (omija blokadę „multiple downloads" w Chrome/Edge). <kbd>💾</kbd> na karcie zapisuje pojedynczy PNG. Format/proporcja: select powyżej.</span></div>
 <div class="legend-row"><span class="legend-chip">„Wszystkie obciążenia"</span><span>Konkatenacja segmentów 0 → 20 → 40 → 60 → 80 N·m, granice = linie kropkowane.</span></div>
 <div class="legend-row"><span class="legend-chip">Wykres XY</span><span>W <kbd>+ Wykres niestandardowy</kbd> wybierz w polu <b>Oś X</b> dowolny parametr z aktywnego źródła — wtedy zamiast krzywej w czasie powstanie <b>scatter</b> paramY(paramX), np. <i>dawka MAIN</i> w funkcji <i>obrotów silnika</i>, <i>EGR</i> w funkcji <i>ciśnienia doładowania</i>, AVL <i>p_max</i> w funkcji <i>IMEP</i>. Pary (x, y) parowane po indeksie próbki.</span></div>
 <div class="legend-row"><span class="legend-chip">Widok słupkowy</span><span>Checkbox <kbd>Widok słupkowy</kbd> dodaje obok każdego widocznego wykresu liniowego <b>wykres słupkowy zgrupowany</b>: 6 grup paliw na osi X &times; 5 słupków obciążeń per grupa. Każdy słupek = <b>śr/maks/min</b> (do wyboru) z całego przebiegu (paliwo, obciążenie). Ułatwia odczyt KONKRETNYCH wartości i porównanie paliw przy tym samym obciążeniu. <kbd>×</kbd> na karcie ukrywa POJEDYNCZY słupkowy; <kbd>↺ ukryte</kbd> przywraca wszystkie.</span></div>
</div>

<div class="controls">
 <div id="seriesList"></div>
 <div class="series-row" style="margin-top:4px">
   <button class="btn-mini" id="addSeries">+ Dodaj serię</button>
   <button class="btn-mini" id="resetState" style="margin-left:auto">Wyczyść zapamiętany stan</button>
 </div>

 <div class="head">
   <span>Widoczne parametry
     <span style="font-weight:400;color:#666;font-size:11px;font-style:italic">
       (kliknij etykietę aby pokazać/ukryć; × na wykresie też ukrywa)</span></span>
   <span class="global-tools">
     <button onclick="toggleAll(true)">Zaznacz wspólne</button>
     <button onclick="toggleAll(false)">Odznacz wszystkie</button>
     <button onclick="resetZooms()">↺ Reset zoom (wszystkie)</button>
     <span style="border-left:1px solid var(--rule);padding-left:8px">
       Eksport PNG:
       <select id="exportFormat" title="Proporcja wykresu przy zapisie">
         <option value="1600x1000">1600×1000  16:10 (standard A4)</option>
         <option value="2000x1250">2000×1250  16:10 (HiRes)</option>
         <option value="1600x800">1600×800  2:1 (szeroki)</option>
         <option value="1600x1200">1600×1200  4:3 (kwadratowy)</option>
         <option value="2400x1500">2400×1500  16:10 (druk 300dpi)</option>
       </select>
       <button onclick="saveAllCharts()" title="Zapisz wszystkie widoczne wykresy jako JEDEN plik .zip (omija blokadę „multiple downloads")">💾 Zapisz wszystkie (ZIP)</button>
       <button onclick="printAllCharts()" title="Drukuj wszystkie widoczne wykresy (każdy na osobnej stronie, orientacja auto)">🖨️ Drukuj wszystkie</button>
       <label style="margin-left:6px;font-size:11px;color:#444"
              title="Mnożnik wielkości czcionek w PNG przygotowanym do druku ORAZ eksportu (💾 pojedynczy, ZIP wszystkie). Większy = bardziej czytelne fonty po dopasowaniu strony do A4, kosztem mniejszego obszaru wykresu. Podgląd ekranowy bez zmian.">
         Mnożnik fontów (druk + eksport):
         <input type="number" id="printFontMul" min="1" max="4" step="0.25" value="2"
                style="width:54px;font-family:inherit;font-size:11px;padding:1px 4px;border:1px solid var(--rule)">×
       </label>
     </span>
   </span>
 </div>
 <div class="row" id="chkrow"></div>

 <!-- Pasek narzędzi zaawansowanych: wygładzanie AVL + nowy wykres niestandardowy.
      Cała sekcja ma class drop-on-print (nie pojawia się na wydruku, bo to UI). -->
 <div class="adv-bar drop-on-print">
   <label class="adv-toggle">
     <input type="checkbox" id="avlSmoothChk">
     <b>Wygładź krzywe AVL</b>
     <span style="color:#666;font-size:11px;font-style:italic">— metoda:
       <select id="avlSmoothMethod" title="Sposób wygładzania szeregu cyklowego AVL" style="font-family:inherit;font-size:11px;padding:1px 4px;border:1px solid var(--rule)">
         <option value="ma">średnia krocząca</option>
         <option value="median">medianowe</option>
         <option value="savgol">Savitzky–Golay</option>
       </select>
       , okno n = <input id="avlSmoothN" type="number" min="3" max="21" step="2" value="5" style="width:42px;font-family:inherit;font-size:11px;padding:1px 4px;border:1px solid var(--rule)">
       <span id="avlSavgolBox" style="display:none">, rząd k = <input id="avlSmoothK" type="number" min="1" max="5" step="1" value="2" style="width:34px;font-family:inherit;font-size:11px;padding:1px 4px;border:1px solid var(--rule)"></span>.
       Działa tylko na parametry AVL Indicom — dane MES bez zmian.</span>
   </label>
   <span class="adv-sep">‖</span>
   <label class="adv-toggle">
     <b>Tryb wykresów:</b>
     <select id="barViewMode" title="Wybór rodzaju wykresów wyświetlanych dla każdego parametru" style="margin-left:4px">
       <option value="off">liniowy</option>
       <option value="with">liniowy + słupkowy</option>
       <option value="only">tylko słupkowy</option>
     </select>
     <span style="color:#666;font-size:11px;font-style:italic">— słupkowy: porównanie paliw &times; obciążeń (6 grup &times; 5 słupków). Wartość:
       <select id="barAggregate" title="Sposób agregacji wartości parametru w jednym punkcie pracy (paliwo, obciążenie)">
         <option value="mean">średnia</option>
         <option value="max">maks.</option>
         <option value="min">min.</option>
       </select>
       z całego przebiegu (paliwo, obciążenie).
     </span>
     <button class="btn-mini" id="barViewShowAll" title="Przywróć wszystkie indywidualnie ukryte (×) słupkowe" style="margin-left:6px">↺ ukryte (×)</button>
   </label>
   <span class="adv-sep">‖</span>
   <button class="btn-mini" id="addCustomChart" title="Wykres z dowolnymi parametrami na jednym układzie (multi-osi Y)">+ Wykres niestandardowy (multi-parametr)</button>
 </div>
</div>

<div class="grid" id="grid"></div>
<div id="exportStage"></div>
<div id="toast"></div>

<script>
const DATA = __PAYLOAD__;
const STORAGE_KEY = 'porownanie_paliw_state_v10';  // v10: persistencja `printFontMul` (mnożnik fontów — druk + eksport PNG/ZIP od 2026-06-19)

// ---- Domyślny font Chart.js → FL Pismo Techniczne ----------------------
Chart.defaults.font.family = '"FL Pismo Techniczne","DejaVu Sans Mono",monospace';
Chart.defaults.font.size = 12;
Chart.defaults.color = '#000';
Chart.defaults.borderColor = '#000';

// ---- Formatowanie liczb (PN-EN ISO — separator dziesiętny = PRZECINEK) --
// Stosowane w: tickach osi X/Y, tooltipach, statystykach pod wykresem, hi-res
// meta. Spójność z `wykresy-techniczne` (sekcja 2 SKILL.md: przecinek dziesiętny
// formatuj `('%.2f' % v).replace('.', ',')`).
// digits=null → auto: liczby całkowite bez .0, |v|<10 → 3, |v|<100 → 2,
// inaczej 1; >1e4 lub <1e-3 → notacja naukowa (z 'e' → '·10^').
function fmtNum(v, digits){
  if (v == null || !isFinite(v)) return '';
  if (typeof digits === 'number'){
    return v.toFixed(digits).replace('.', ',');
  }
  const a = Math.abs(v);
  if (a === 0) return '0';
  if (a >= 1e5 || a < 1e-3){
    // notacja inżynierska, czytelna dla rysunku technicznego
    return v.toExponential(2).replace('.', ',').replace('e', '·10^');
  }
  let d = 1;
  if (a < 1)    d = 3;
  else if (a < 10)  d = 2;
  else if (a < 100) d = 1;
  else d = 0;
  return v.toFixed(d).replace('.', ',');
}

// Paleta dla maks. 8 serii (zachowane do rozróżnienia linii)
const PALETTE = [
  {color:'#1f77b4', dark:'#155a8a'},  // A
  {color:'#d62728', dark:'#a01717'},  // B
  {color:'#2ca02c', dark:'#1f7a1f'},  // C
  {color:'#ff7f0e', dark:'#cc640a'},  // D
  {color:'#9467bd', dark:'#704790'},  // E
  {color:'#8c564b', dark:'#603a32'},  // F
  {color:'#e377c2', dark:'#b15a98'},  // G
  {color:'#17becf', dark:'#0e8794'},  // H
];
// Styl linii dla rysunku technicznego (powielany cyklicznie)
const DASH_PATTERNS = [[], [6,3], [2,3], [8,3,2,3], [4,2], [10,3,2,3,2,3], [12,4], [3,3]];
const KEYS = ['A','B','C','D','E','F','G','H'];

// Stan
let series = [
  {key:'A', group:'OR',    load:'0Nm'},
  {key:'B', group:'OR+H2', load:'0Nm'},
];
const visible = {};
DATA.params.forEach(p => visible[p.name] = false);
visible['Zużycie paliwa'] = true;

// Wygładzanie AVL — wybór metody + okno n (nieparzyste, 3..21).
// Aktywne tylko dla parametrów AVL. Dane MES (oś t) nigdy nie są wygładzane,
// bo MES jest sterowane probkowaniem ECU i punkty są już regularne; AVL natomiast
// dostaje 200+ cykli z dużym jitter cyklowym i krzywe są mało czytelne.
//   method = 'ma'     — średnia krocząca centrowana (filtr dolnoprzepustowy FIR
//                       z prostokątnym oknem; tłumi szum, wygładza wzgórza)
//   method = 'median' — filtr medianowy (odporny na outliery / pojedyncze piki,
//                       zachowuje krawędzie schodkowe lepiej niż MA)
//   method = 'savgol' — Savitzky–Golay (lokalne dopasowanie wielomianu rzędu k
//                       metodą najmniejszych kwadratów; zachowuje wysokie pochodne
//                       i amplitudy lokalnych ekstremów lepiej niż MA)
// polyorder ma znaczenie TYLKO dla savgol; warunek k < n.
const avlSmooth = {enabled:false, method:'ma', window:5, polyorder:2};

// Wykresy niestandardowe (multi-parametr, multi-Y).
// Struktura: [{id, title, source:'mes'|'avl'|'gas'|'ham', params:[name1, name2, ...]}]
// Render w tym samym gridzie co wykresy standardowe, z odróżnieniem (lewa
// zielona ramka + chip „CUSTOM"). Brak limitu liczby — sensownie do 5 paramów.
let customCharts = [];
let customSeq = 1;

// Widok słupkowy (paliwo × obciążenie) — równoległa warstwa do wykresów liniowych.
// Dla każdego WIDOCZNEGO parametru tworzona jest dodatkowa karta z bar-chartem:
// 6 grup paliw na osi X × 5 słupków obciążeń per grupa. Każdy słupek = AGREGAT
// (śr/min/max) parametru z przebiegu czasowego dla pary (paliwo, obciążenie).
// Cel: szybko czytelne CIENIE „która kombinacja jest największa/najmniejsza".
// Niezależny od `series` w panelu serii — używa CAŁEGO dostępnego datasetu.
//   barViewMode   — 'off'  (tylko liniowe — default)
//                 | 'with' (liniowe + słupkowe — para line+bar per parametr)
//                 | 'only' (tylko słupkowe — bez liniowych)
//   barAggregate  — 'mean' | 'max' | 'min' (jeden tryb dla wszystkich słupkowych).
//   barViewHidden — per-parametr hide ({name → true}); × na karcie ukrywa pojedynczy
//                   słupkowy bez wyłączania całego widoku.
let barViewMode = 'off';
let barAggregate = 'mean';
const barViewHidden = {};
function barShown(){ return barViewMode === 'with' || barViewMode === 'only'; }
function lineHidden(){ return barViewMode === 'only'; }

// Mnożnik fontów dla DRUKU (NIE dla eksportu PNG/ZIP ani podglądu ekranowego).
// Problem: PNG-i renderowane do druku są dopasowywane do A4 przez `object-fit:
// contain`. Gdy proporcja PNG-a jest „szersza" niż A4 (1.60 vs A4=1.414),
// przeglądarka skaluje obraz w dół, RAZEM z fontami, które przestają być czytelne.
// Rozwiązanie: dla druku mnożymy `scale` w renderHiRes*` przez `printFontMul`,
// więc wszystkie elementy tekstowe (i grubości linii / paddingi proporcjonalne)
// rosną. Chart.js auto-zmniejsza plotArea, by zmieścić większe etykiety.
// Domyślnie 2.0 → fonty po dopasowaniu do A4 są ≈2× większe niż dotychczas.
let printFontMul = 2.0;
function currentPrintFontMul(){
  const el = document.getElementById('printFontMul');
  let v = el ? parseFloat(el.value) : printFontMul;
  if (!Number.isFinite(v)) v = 2.0;
  return Math.max(1.0, Math.min(4.0, v));
}

// LocalStorage
function saveState(){
  try{
    localStorage.setItem(STORAGE_KEY, JSON.stringify({
      series: series.map(s => ({key:s.key, group:s.group, load:s.load})),
      visible: visible,
      avlSmooth: {enabled: avlSmooth.enabled, method: avlSmooth.method,
                  window: avlSmooth.window, polyorder: avlSmooth.polyorder},
      customCharts: customCharts,
      barViewMode: barViewMode,
      barAggregate: barAggregate,
      barViewHidden: barViewHidden,
      printFontMul: printFontMul,
    }));
  } catch(e){}
}
function loadState(){
  try{
    const s = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
    if (!s) return;
    if (Array.isArray(s.series) && s.series.length){
      series = s.series
        .filter(x => x && DATA.groups.includes(x.group))
        .map((x,i) => ({key: KEYS[i] || ('S'+i),
                        group: x.group,
                        load: DATA.loads.includes(x.load) || x.load==='__ALL__' ? x.load : '0Nm'}));
      if (!series.length) series = [{key:'A',group:'OR',load:'0Nm'}];
    }
    if (s.visible && typeof s.visible === 'object'){
      DATA.params.forEach(p => {
        if (typeof s.visible[p.name] === 'boolean') visible[p.name] = s.visible[p.name];
      });
    }
    if (s.avlSmooth && typeof s.avlSmooth === 'object'){
      avlSmooth.enabled = !!s.avlSmooth.enabled;
      const w = parseInt(s.avlSmooth.window, 10);
      if (Number.isFinite(w) && w >= 3 && w <= 21) avlSmooth.window = (w % 2 === 0) ? w+1 : w;
      if (s.avlSmooth.method === 'ma' || s.avlSmooth.method === 'median' || s.avlSmooth.method === 'savgol'){
        avlSmooth.method = s.avlSmooth.method;
      }
      const k = parseInt(s.avlSmooth.polyorder, 10);
      if (Number.isFinite(k) && k >= 1 && k <= 5) avlSmooth.polyorder = k;
    }
    // Tryb wykresów: nowy klucz `barViewMode` ('off'|'with'|'only'); back-compat dla starego
    // booleana `showBarView` (true → 'with', false/undef → 'off').
    if (s.barViewMode === 'off' || s.barViewMode === 'with' || s.barViewMode === 'only'){
      barViewMode = s.barViewMode;
    } else if (typeof s.showBarView === 'boolean'){
      barViewMode = s.showBarView ? 'with' : 'off';
    }
    if (s.barAggregate === 'mean' || s.barAggregate === 'max' || s.barAggregate === 'min'){
      barAggregate = s.barAggregate;
    }
    if (s.barViewHidden && typeof s.barViewHidden === 'object'){
      Object.keys(s.barViewHidden).forEach(k => {
        if (s.barViewHidden[k] === true) barViewHidden[k] = true;
      });
    }
    // Mnożnik fontów (druk) — clamp 1..4, fallback 2.0.
    const pfm = parseFloat(s.printFontMul);
    if (Number.isFinite(pfm)) printFontMul = Math.max(1.0, Math.min(4.0, pfm));
    if (Array.isArray(s.customCharts)){
      customCharts = s.customCharts
        .filter(c => c && typeof c.title === 'string'
                  && (c.source === 'mes' || c.source === 'avl' || c.source === 'gas' || c.source === 'ham')
                  && Array.isArray(c.params))
        .map(c => {
          const id = (c.id && /^cc\d+$/.test(c.id)) ? c.id : ('cc' + (customSeq++));
          const m = /^cc(\d+)$/.exec(id);
          if (m) customSeq = Math.max(customSeq, parseInt(m[1],10) + 1);
          // xParam: null | string. Musi być parametrem z tego samego źródła.
          // Stary state (v3) bez tego pola = null = oś czas/cykl jak dotychczas.
          let xp = null;
          if (typeof c.xParam === 'string' && c.xParam &&
              DATA.params.some(p => p.name === c.xParam && p.source === c.source)){
            xp = c.xParam;
          }
          return {id, title: c.title.substring(0,80),
                  source: c.source,
                  xParam: xp,
                  params: c.params.filter(n => typeof n === 'string'
                    && DATA.params.some(p => p.name === n && p.source === c.source))};
        });
    }
  } catch(e){}
}
loadState();

// ---- Filtry wygładzania AVL --------------------------------------------
// Trzy metody do wyboru — wszystkie zwracają tablicę tej samej długości co
// wejście, używają OKIEN TRUNCATED na brzegach (zero NaN-ów na końcach, jeśli
// jest jakikolwiek prawidłowy próbka w oknie). NaN/null = luka, pomijana.
//
// (1) smoothMA — średnia krocząca centrowana, klasyczny FIR z prostokątnym
//     oknem. Niska złożoność, dobrze tłumi szum biały, ale ROZMYWA krawędzie
//     i obniża amplitudę ekstremów.
function smoothMA(arr, win){
  const n = arr.length;
  if (!n) return arr;
  const half = Math.floor(win/2);
  const out = new Array(n);
  for (let i = 0; i < n; i++){
    let sum = 0, cnt = 0;
    const lo = Math.max(0, i - half);
    const hi = Math.min(n - 1, i + half);
    for (let j = lo; j <= hi; j++){
      const v = arr[j];
      if (v == null || !isFinite(v)) continue;
      sum += v; cnt++;
    }
    out[i] = cnt ? sum / cnt : NaN;
  }
  return out;
}

// (2) smoothMedian — filtr medianowy w centrowanym oknie. Odporny na outliery
//     (pojedyncze piki cyklowe AVL, gdzie 1 cykl jest 5× wyższy niż sąsiednie
//     — średnia by je „rozsmarowała"), zachowuje krawędzie schodkowe.
function smoothMedian(arr, win){
  const n = arr.length;
  if (!n) return arr;
  const half = Math.floor(win/2);
  const out = new Array(n);
  for (let i = 0; i < n; i++){
    const lo = Math.max(0, i - half);
    const hi = Math.min(n - 1, i + half);
    const buf = [];
    for (let j = lo; j <= hi; j++){
      const v = arr[j];
      if (v == null || !isFinite(v)) continue;
      buf.push(v);
    }
    if (!buf.length){ out[i] = NaN; continue; }
    buf.sort((a,b) => a-b);
    const m = buf.length;
    out[i] = (m % 2) ? buf[(m-1) >> 1]
                     : 0.5 * (buf[m/2 - 1] + buf[m/2]);
  }
  return out;
}

// (3) smoothSavGol — Savitzky–Golay: lokalne dopasowanie wielomianu stopnia k
//     metodą najmniejszych kwadratów do okna 2m+1 punktów wokół i. Zachowuje
//     wysokie pochodne (lepiej dla wykresów z lokalnymi ekstremami — np. krzywa
//     dp/dα(α)). Współczynniki h_j liczone na bieżąco — okno może mieć dziurę
//     (NaN/null) i brzegi truncated. k musi spełniać k < n_okna.
//
// Implementacja: dla każdego punktu i budujemy macierz Vandermonde'a A
// (rozmiar w × (k+1)), liczymy normalne równania (A^T A) c = A^T y → c[0].
// To jest wartość wielomianu w środku okna (po centrowaniu osi x na 0).
// Dla małych k i w (≤ 21) koszt jest pomijalny.
function _solveLinSys(A, b){
  // Eliminacja Gaussa z częściowym pivotingiem. A jest n×n, b ma długość n.
  const n = A.length;
  // Kopia, żeby nie psuć oryginałów
  const M = A.map(r => r.slice());
  const v = b.slice();
  for (let i = 0; i < n; i++){
    // pivot
    let mx = Math.abs(M[i][i]), pi = i;
    for (let r = i+1; r < n; r++){
      if (Math.abs(M[r][i]) > mx){ mx = Math.abs(M[r][i]); pi = r; }
    }
    if (mx < 1e-12) return null;  // osobliwa
    if (pi !== i){ [M[i], M[pi]] = [M[pi], M[i]]; [v[i], v[pi]] = [v[pi], v[i]]; }
    // eliminacja
    for (let r = i+1; r < n; r++){
      const f = M[r][i] / M[i][i];
      for (let c = i; c < n; c++) M[r][c] -= f * M[i][c];
      v[r] -= f * v[i];
    }
  }
  // back-substitution
  const x = new Array(n);
  for (let i = n-1; i >= 0; i--){
    let s = v[i];
    for (let c = i+1; c < n; c++) s -= M[i][c] * x[c];
    x[i] = s / M[i][i];
  }
  return x;
}
function smoothSavGol(arr, win, k){
  const n = arr.length;
  if (!n) return arr;
  const half = Math.floor(win/2);
  const out = new Array(n);
  for (let i = 0; i < n; i++){
    const lo = Math.max(0, i - half);
    const hi = Math.min(n - 1, i + half);
    // dane okna: (t, y) z t = j - i (centrowane na bieżącym punkcie)
    const ts = [], ys = [];
    for (let j = lo; j <= hi; j++){
      const v = arr[j];
      if (v == null || !isFinite(v)) continue;
      ts.push(j - i);
      ys.push(v);
    }
    const m = ts.length;
    const kEff = Math.min(k, m - 1);  // k < liczba próbek w oknie
    if (m === 0){ out[i] = NaN; continue; }
    if (kEff < 1){ out[i] = ys[0]; continue; }
    // Macierz normalna A^T A i wektor A^T y dla bazy [1, t, t^2, ..., t^k]
    const sz = kEff + 1;
    const ATA = Array.from({length: sz}, () => new Array(sz).fill(0));
    const ATy = new Array(sz).fill(0);
    // precompute sumy potęg t do rzędu 2k (do A^T A)
    const Sp = new Array(2*kEff + 1).fill(0);
    const Sy = new Array(kEff + 1).fill(0);
    for (let q = 0; q < m; q++){
      let tp = 1;
      for (let p = 0; p <= 2*kEff; p++){ Sp[p] += tp; tp *= ts[q]; }
      let tp2 = 1;
      for (let p = 0; p <= kEff; p++){ Sy[p] += ys[q] * tp2; tp2 *= ts[q]; }
    }
    for (let a = 0; a <= kEff; a++){
      for (let b = 0; b <= kEff; b++){
        ATA[a][b] = Sp[a + b];
      }
      ATy[a] = Sy[a];
    }
    const c = _solveLinSys(ATA, ATy);
    // wartość wielomianu w t=0 to po prostu c[0]
    out[i] = (c && isFinite(c[0])) ? c[0] : ys[Math.floor(m/2)];
  }
  return out;
}

// Aplikuje wygładzanie do tablicy {x,y} (AVL). Zwraca NOWĄ tablicę.
// Dispatcher: wybiera filtr na podstawie avlSmooth.method.
function applyAvlSmoothing(xyArr){
  if (!avlSmooth.enabled || !xyArr || !xyArr.length) return xyArr;
  const win = (avlSmooth.window % 2 === 0) ? avlSmooth.window + 1 : avlSmooth.window;
  if (win < 3) return xyArr;
  const ys = xyArr.map(p => p.y);
  let ys2;
  if (avlSmooth.method === 'median'){
    ys2 = smoothMedian(ys, win);
  } else if (avlSmooth.method === 'savgol'){
    const k = Math.max(1, Math.min(5, avlSmooth.polyorder|0 || 2));
    ys2 = smoothSavGol(ys, win, k);
  } else {
    ys2 = smoothMA(ys, win);
  }
  return xyArr.map((p, i) => ({x: p.x, y: ys2[i]}));
}

// ---- UI: lista serii ---------------------------------------------------
const seriesList = document.getElementById('seriesList');
const chkrow = document.getElementById('chkrow');
const grid = document.getElementById('grid');

function colorOf(idx){ return PALETTE[idx % PALETTE.length].color; }
function darkOf(idx){  return PALETTE[idx % PALETTE.length].dark;  }
function dashOf(idx){  return DASH_PATTERNS[idx % DASH_PATTERNS.length]; }

// Etykieta paliw/obciążeń do tytułu wykresu (np. "OR @ 0Nm · OR+H2 @ 0Nm").
// Gdy wszystkie serie mają to samo obciążenie → kompaktuje do "OR · OR+H2 @ 0Nm".
function seriesShortLabel(){
  if (!series.length) return '';
  const loadDisp = l => l === '__ALL__' ? 'wszystkie' : l;
  const loads = new Set(series.map(s => s.load));
  if (loads.size === 1){
    const fuels = series.map(s => s.group).join(' · ');
    return `${fuels} @ ${loadDisp(series[0].load)}`;
  }
  return series.map(s => `${s.group} @ ${loadDisp(s.load)}`).join(' · ');
}

function renderSeriesList(){
  seriesList.innerHTML = '';
  series.forEach((s, idx) => {
    const row = document.createElement('div');
    row.className = 'series-row';
    row.innerHTML =
      `<span class="tag" style="background:${colorOf(idx)}">Seria ${s.key}</span>` +
      `<label>Paliwo: <select data-role="grp" data-i="${idx}"></select></label>` +
      `<label>Obciążenie: <select data-role="load" data-i="${idx}"></select></label>` +
      `<span class="stat" data-i="${idx}" style="font-size:11px;color:#666;font-style:italic"></span>` +
      (series.length > 1
        ? `<button class="btn-mini danger" data-role="rm" data-i="${idx}" title="Usuń serię">−</button>`
        : '');
    seriesList.appendChild(row);

    const gSel = row.querySelector('select[data-role="grp"]');
    const lSel = row.querySelector('select[data-role="load"]');
    DATA.groups.forEach(g => gSel.add(new Option(g, g)));
    lSel.add(new Option('— wszystkie (konkatenacja) —', '__ALL__'));
    DATA.loads.forEach(L => lSel.add(new Option(L, L)));
    gSel.value = s.group;
    lSel.value = s.load;
    gSel.addEventListener('change', e => { series[idx].group = e.target.value; saveState(); rebuild(); });
    lSel.addEventListener('change', e => { series[idx].load  = e.target.value; saveState(); rebuild(); });
    const rm = row.querySelector('button[data-role="rm"]');
    if (rm) rm.addEventListener('click', () => {
      series.splice(idx, 1);
      series.forEach((s, i) => s.key = KEYS[i] || ('S'+i));
      saveState(); renderSeriesList(); rebuild();
    });
  });
}

document.getElementById('addSeries').addEventListener('click', () => {
  if (series.length >= KEYS.length) {
    alert('Maksymalnie ' + KEYS.length + ' serii.');
    return;
  }
  const next = {key: KEYS[series.length], group: 'ON', load: '0Nm'};
  series.push(next);
  saveState(); renderSeriesList(); rebuild();
});
document.getElementById('resetState').addEventListener('click', () => {
  if (!confirm('Wyczyścić zapamiętany stan i wrócić do A/B = OR / OR+H2 @ 0 N·m?')) return;
  localStorage.removeItem(STORAGE_KEY);
  series = [{key:'A',group:'OR',load:'0Nm'},{key:'B',group:'OR+H2',load:'0Nm'}];
  DATA.params.forEach(p => visible[p.name] = false);
  visible['Zużycie paliwa'] = true;
  avlSmooth.enabled = false; avlSmooth.method = 'ma'; avlSmooth.window = 5; avlSmooth.polyorder = 2;
  customCharts = []; customSeq = 1;
  barViewMode = 'off'; barAggregate = 'mean';
  printFontMul = 2.0;
  Object.keys(barViewHidden).forEach(k => delete barViewHidden[k]);
  const pfmReset = document.getElementById('printFontMul'); if (pfmReset) pfmReset.value = '2';
  document.getElementById('avlSmoothChk').checked = false;
  document.getElementById('avlSmoothN').value = 5;
  const sm = document.getElementById('avlSmoothMethod'); if (sm) sm.value = 'ma';
  const sk = document.getElementById('avlSmoothK');      if (sk) sk.value = 2;
  const sb = document.getElementById('avlSavgolBox');    if (sb) sb.style.display = 'none';
  const bvMode = document.getElementById('barViewMode');   if (bvMode) bvMode.value = 'off';
  const bvAgg  = document.getElementById('barAggregate');  if (bvAgg)  bvAgg.value  = 'mean';
  renderSeriesList(); rebuildChkRow(); rebuild();
});

// ---- Pasek narzędzi zaawansowanych ------------------------------------
(function bindAdvBar(){
  const cb  = document.getElementById('avlSmoothChk');
  const inp = document.getElementById('avlSmoothN');
  const sel = document.getElementById('avlSmoothMethod');
  const inK = document.getElementById('avlSmoothK');
  const box = document.getElementById('avlSavgolBox');
  cb.checked = avlSmooth.enabled;
  inp.value  = avlSmooth.window;
  sel.value  = avlSmooth.method;
  inK.value  = avlSmooth.polyorder;
  // Pokazujemy rząd k tylko gdy metoda = Savitzky–Golay (dla MA / median bez znaczenia).
  function updateSavgolBoxVisibility(){
    box.style.display = (avlSmooth.method === 'savgol') ? 'inline' : 'none';
  }
  updateSavgolBoxVisibility();
  cb.addEventListener('change', e => {
    avlSmooth.enabled = e.target.checked;
    saveState(); rebuild();
  });
  sel.addEventListener('change', e => {
    const v = e.target.value;
    if (v === 'ma' || v === 'median' || v === 'savgol') avlSmooth.method = v;
    updateSavgolBoxVisibility();
    if (avlSmooth.enabled) { saveState(); rebuild(); }
    else saveState();
  });
  inp.addEventListener('input', e => {
    let v = parseInt(e.target.value, 10);
    if (!Number.isFinite(v)) v = 5;
    v = Math.max(3, Math.min(21, v));
    if (v % 2 === 0) v += 1;  // wymuś nieparzyste — okno centrowane
    avlSmooth.window = v;
    if (avlSmooth.enabled) { saveState(); rebuild(); }
    else saveState();
  });
  inK.addEventListener('input', e => {
    let v = parseInt(e.target.value, 10);
    if (!Number.isFinite(v)) v = 2;
    v = Math.max(1, Math.min(5, v));
    avlSmooth.polyorder = v;
    if (avlSmooth.enabled && avlSmooth.method === 'savgol'){ saveState(); rebuild(); }
    else saveState();
  });
  document.getElementById('addCustomChart').addEventListener('click', addCustomChart);

  // Tryb wykresów (3-stanowy select) — off / with / only + agregat + przywróć ukryte
  const bvMode = document.getElementById('barViewMode');
  const bvAgg  = document.getElementById('barAggregate');
  const bvAll  = document.getElementById('barViewShowAll');
  bvMode.value = barViewMode;
  bvAgg.value  = barAggregate;
  bvMode.addEventListener('change', e => {
    const v = e.target.value;
    if (v === 'off' || v === 'with' || v === 'only') barViewMode = v;
    saveState(); rebuild();
  });
  bvAgg.addEventListener('change', e => {
    const v = e.target.value;
    if (v === 'mean' || v === 'max' || v === 'min') barAggregate = v;
    if (barShown()) { saveState(); rebuild(); }
    else saveState();
  });
  bvAll.addEventListener('click', () => {
    Object.keys(barViewHidden).forEach(k => delete barViewHidden[k]);
    saveState();
    if (barShown()) rebuild();
    showToast('Przywrócono ukryte słupkowe.');
  });

  // Mnożnik fontów (druk) — pole liczbowe w pasku eksportu PNG; persyst do localStorage.
  // NIE wymaga rebuild() — wpływa tylko na renderHiRes* wywoływane przy `printChart` /
  // `printAllCharts`, nie na wykresy ekranowe.
  const pfmInp = document.getElementById('printFontMul');
  if (pfmInp){
    pfmInp.value = printFontMul;
    pfmInp.addEventListener('input', e => {
      let v = parseFloat(e.target.value);
      if (!Number.isFinite(v)) v = 2.0;
      v = Math.max(1.0, Math.min(4.0, v));
      printFontMul = v;
      saveState();
    });
  }
})();

// ---- UI: lista parametrów ----------------------------------------------
function rebuildChkRow(){
  chkrow.innerHTML = '';
  let lastSrc = null;
  DATA.params.forEach(p => {
    // separator między blokami źródeł
    if (lastSrc !== null && p.source !== lastSrc){
      const sep = document.createElement('span');
      sep.style.cssText = 'display:inline-flex;align-items:center;padding:3px 8px;'
                         +'font-size:11px;font-weight:700;letter-spacing:.5px;'
                         +'color:#a06000;border-left:2px solid #a06000;margin:0 2px';
      sep.textContent = (p.source === 'avl')
        ? '‖ AVL Indicom (oś X = cykl)'
        : (p.source === 'gas')
          ? '‖ Analizator spalin (oś X = czas)'
          : (p.source === 'ham')
            ? '‖ Hamownia DimSport (oś X = nr próby)'
            : '‖ MultiEcuScan (oś X = czas)';
      chkrow.appendChild(sep);
    }
    lastSrc = p.source;

    const lab = document.createElement('label');
    lab.className = 'chk';
    lab.dataset.param = p.name;
    lab.dataset.source = p.source || 'mes';
    lab.innerHTML = `<input type="checkbox" data-name="${p.name}">`
                  + `<span class="lbl">${p.name} [${p.unit}]</span>`
                  + `<span class="miss"></span>`;
    const cb = lab.querySelector('input');
    cb.checked = !!visible[p.name];
    lab.classList.toggle('off', !cb.checked);
    cb.addEventListener('change', e => {
      visible[p.name] = e.target.checked;
      lab.classList.toggle('off', !e.target.checked);
      saveState();
      rebuild();
    });
    chkrow.appendChild(lab);
  });
}
rebuildChkRow();

function toggleAll(onCommonOnly){
  DATA.params.forEach(p => {
    const lab = document.querySelector(`label.chk[data-param="${CSS.escape(p.name)}"]`);
    if (!lab) return;
    const cb = lab.querySelector('input');
    if (onCommonOnly){
      const avail = paramAvailableInAll(p.name);
      if (!avail) return;
      cb.checked = true; visible[p.name] = true; lab.classList.remove('off');
    } else {
      cb.checked = false; visible[p.name] = false; lab.classList.add('off');
    }
  });
  saveState();
  rebuild();
}

// ---- Budowa serii (z konkatenacją obciążeń) ----------------------------
// Cztery wymiary x:
//   - 'mes' → oś = czas [s]
//   - 'avl' → oś = numer cyklu [-]
//   - 'gas' → oś = czas [s]  (analizator spalin, niezależny zegar od MES)
//   - 'ham' → oś = numer próby [-]  (hamownia DimSport, 4–5 prób per obciążenie)
// Każdy parametr trzyma własną tablicę {x,y} i własne granice (jeśli __ALL__).
function buildSeries(group, load){
  if (!DATA.data[group]) return null;
  // wynik:
  //   data[name]     = [{x,y}, ...]  (null jeśli parametr nieobecny)
  //   boundaries[src]= [x0, x1, ...] (granice obciążeń per źródło) lub null
  //   labels[src]    = ['0Nm', ...]  lub null
  //   paramsAvail    = Set nazw parametrów dostępnych w tej serii
  const out = {data: {}, paramsAvail: new Set(),
               boundaries: {mes: null, avl: null, gas: null, ham: null},
               labels:     {mes: null, avl: null, gas: null, ham: null},
               nSamples:   {mes: 0,    avl: 0,    gas: 0,    ham: 0}};

  if (load === '__ALL__'){
    // ---- per źródło wykonujemy konkatenację z offsetem ----
    const offsets = {mes: 0, avl: 0, gas: 0, ham: 0};
    out.boundaries.mes = [0];
    out.boundaries.avl = [0];
    out.boundaries.gas = [0];
    out.boundaries.ham = [0];
    out.labels.mes = [];
    out.labels.avl = [];
    out.labels.gas = [];
    out.labels.ham = [];
    // przygotuj puste tablice
    DATA.params.forEach(p => { out.data[p.name] = []; });
    for (const L of DATA.loads){
      const seg = DATA.data[group][L];
      if (!seg) continue;
      // MES
      const tArr = seg.t || [];
      const segT = tArr.map(v => v + offsets.mes);
      if (segT.length){
        for (const k in seg.params) out.paramsAvail.add(k);
        DATA.params.forEach(p => {
          if (p.source !== 'mes') return;
          const arr = seg.params && seg.params[p.name] ? seg.params[p.name].data : null;
          for (let i=0; i<segT.length; i++){
            out.data[p.name].push({x: segT[i], y: arr ? arr[i] : null});
          }
        });
        out.labels.mes.push(L);
        offsets.mes += tArr[tArr.length-1] + 1.0;
        out.boundaries.mes.push(offsets.mes);
        out.nSamples.mes += segT.length;
      }
      // AVL
      const cyc = seg.avl_cycles || null;
      if (cyc && cyc.length){
        const segC = cyc.map(v => v + offsets.avl);
        for (const k in (seg.avl_params || {})) out.paramsAvail.add(k);
        DATA.params.forEach(p => {
          if (p.source !== 'avl') return;
          const arr = seg.avl_params && seg.avl_params[p.name] ? seg.avl_params[p.name].data : null;
          for (let i=0; i<segC.length; i++){
            out.data[p.name].push({x: segC[i], y: arr ? arr[i] : null});
          }
        });
        out.labels.avl.push(L);
        offsets.avl += cyc[cyc.length-1] + 1;
        out.boundaries.avl.push(offsets.avl);
        out.nSamples.avl += segC.length;
      }
      // Analizator spalin (gas) — szereg czasowy 1 Hz, niezależny zegar od MES
      const gasT = seg.gas_t || null;
      if (gasT && gasT.length){
        const segG = gasT.map(v => v + offsets.gas);
        for (const k in (seg.gas_params || {})) out.paramsAvail.add(k);
        DATA.params.forEach(p => {
          if (p.source !== 'gas') return;
          const arr = seg.gas_params && seg.gas_params[p.name] ? seg.gas_params[p.name].data : null;
          for (let i=0; i<segG.length; i++){
            out.data[p.name].push({x: segG[i], y: arr ? arr[i] : null});
          }
        });
        out.labels.gas.push(L);
        offsets.gas += gasT[gasT.length-1] + 1.0;
        out.boundaries.gas.push(offsets.gas);
        out.nSamples.gas += segG.length;
      }
      // Hamownia DimSport (ham) — oś X = nr próby (1..N) w danym punkcie pracy.
      // Konkatenujemy z offsetem: każdy segment startuje od ostatniej próby + 1
      // poprzedniego segmentu, dzięki czemu próbki nie nakładają się na osi X.
      const hamP = seg.ham_proba || null;
      if (hamP && hamP.length){
        const segH = hamP.map(v => v + offsets.ham);
        for (const k in (seg.ham_params || {})) out.paramsAvail.add(k);
        DATA.params.forEach(p => {
          if (p.source !== 'ham') return;
          const arr = seg.ham_params && seg.ham_params[p.name] ? seg.ham_params[p.name].data : null;
          for (let i=0; i<segH.length; i++){
            out.data[p.name].push({x: segH[i], y: arr ? arr[i] : null});
          }
        });
        out.labels.ham.push(L);
        offsets.ham += hamP[hamP.length-1] + 1.0;
        out.boundaries.ham.push(offsets.ham);
        out.nSamples.ham += segH.length;
      }
    }
    // jeśli źródło nie wystąpiło — zeruj granice
    if (!out.labels.mes.length){ out.boundaries.mes = null; out.labels.mes = null; }
    if (!out.labels.avl.length){ out.boundaries.avl = null; out.labels.avl = null; }
    if (!out.labels.gas.length){ out.boundaries.gas = null; out.labels.gas = null; }
    if (!out.labels.ham.length){ out.boundaries.ham = null; out.labels.ham = null; }
    return out;
  }

  // ---- pojedyncze obciążenie ----
  const seg = DATA.data[group][load];
  if (!seg) return null;
  // MES
  if (seg.params){
    for (const k in seg.params) out.paramsAvail.add(k);
  }
  // AVL
  if (seg.avl_params){
    for (const k in seg.avl_params) out.paramsAvail.add(k);
  }
  // Analizator spalin
  if (seg.gas_params){
    for (const k in seg.gas_params) out.paramsAvail.add(k);
  }
  // Hamownia DimSport
  if (seg.ham_params){
    for (const k in seg.ham_params) out.paramsAvail.add(k);
  }
  DATA.params.forEach(p => {
    if (p.source === 'mes'){
      const arr = seg.params && seg.params[p.name] ? seg.params[p.name].data : null;
      out.data[p.name] = arr ? (seg.t || []).map((tv, i) => ({x: tv, y: arr[i]})) : null;
    } else if (p.source === 'avl'){
      const arr = seg.avl_params && seg.avl_params[p.name] ? seg.avl_params[p.name].data : null;
      const cyc = seg.avl_cycles || null;
      out.data[p.name] = (arr && cyc) ? cyc.map((cv, i) => ({x: cv, y: arr[i]})) : null;
    } else if (p.source === 'gas'){
      const arr = seg.gas_params && seg.gas_params[p.name] ? seg.gas_params[p.name].data : null;
      const gasT = seg.gas_t || null;
      out.data[p.name] = (arr && gasT) ? gasT.map((tv, i) => ({x: tv, y: arr[i]})) : null;
    } else if (p.source === 'ham'){
      const arr = seg.ham_params && seg.ham_params[p.name] ? seg.ham_params[p.name].data : null;
      const hamP = seg.ham_proba || null;
      out.data[p.name] = (arr && hamP) ? hamP.map((pv, i) => ({x: pv, y: arr[i]})) : null;
    } else {
      out.data[p.name] = null;
    }
  });
  out.nSamples.mes = (seg.t || []).length;
  out.nSamples.avl = (seg.avl_cycles || []).length;
  out.nSamples.gas = (seg.gas_t || []).length;
  out.nSamples.ham = (seg.ham_proba || []).length;
  return out;
}

let curSeries = [];
const charts = [];          // ekranowe Chart instances
const chartMeta = [];       // {paramName, paramUnit, datasets, ann}

function paramAvailableInAll(name){
  if (!curSeries.length) return false;
  return curSeries.every(cs => cs && cs.paramsAvail.has(name));
}
function paramAvailableInAny(name){
  return curSeries.some(cs => cs && cs.paramsAvail.has(name));
}
// Lista NAZW PALIW (deduplicated, w kolejności widocznej w panelu serii) — dużo
// czytelniejsza niż surowe litery serii. Np. dla 6 serii A–F z paliwami
// (ON, ON+H2, ON+LPG, OR, OR+H2, OR+LPG) i parametru obecnego tylko dla
// par dual-fuel z H₂ etykieta brzmi „(brak: ON, ON+LPG, OR, OR+LPG)" zamiast
// nieczytelnego „(brak: A, C, D, F)".
function missingIn(name){
  const seen = new Set();
  const fuels = [];
  curSeries.forEach((cs, i) => {
    if (!cs || !cs.paramsAvail.has(name)){
      const g = series[i].group;
      if (!seen.has(g)){ seen.add(g); fuels.push(g); }
    }
  });
  return fuels;
}

function updateChkAvailability(){
  DATA.params.forEach(p => {
    const lab = document.querySelector(`label.chk[data-param="${CSS.escape(p.name)}"]`);
    if (!lab) return;
    const cb = lab.querySelector('input');
    const missEl = lab.querySelector('.miss');
    lab.classList.remove('unavail', 'all-avail', 'partial');
    missEl.textContent = '';
    if (!paramAvailableInAny(p.name)){
      lab.classList.add('unavail');
      if (cb.checked){ cb.checked = false; visible[p.name] = false; lab.classList.add('off'); }
    } else if (paramAvailableInAll(p.name)){
      lab.classList.add('all-avail');
    } else {
      lab.classList.add('partial');
      const miss = missingIn(p.name);
      if (miss.length) missEl.textContent = `(brak: ${miss.join(', ')})`;
    }
  });
}

function rangeOf(arr){
  let mn=Infinity, mx=-Infinity, n=0, s=0;
  for (const p of arr){
    if (p.y == null || !isFinite(p.y)) continue;
    if (p.y < mn) mn = p.y; if (p.y > mx) mx = p.y;
    s += p.y; n++;
  }
  return {min:n?mn:NaN, max:n?mx:NaN, mean:n?s/n:NaN, n};
}

function buildAnnotations(serIdx, cs, scale, src){
  scale = scale || 1;
  if (!cs || !cs.boundaries) return {};
  const bs = cs.boundaries[src];
  const lb = cs.labels[src];
  if (!bs || !lb) return {};
  const ann = {};
  const col = colorOf(serIdx), dark = darkOf(serIdx);
  bs.slice(1,-1).forEach((b,i) => {
    ann[`v${serIdx}_${i}`] = {type:'line', xMin:b, xMax:b,
      borderColor: '#444', borderWidth:0.6*scale, borderDash:[3*scale,3*scale],
      drawTime:'beforeDatasetsDraw'};
  });
  lb.forEach((lab, i) => {
    const xc = 0.5*(bs[i] + bs[i+1]);
    ann[`l${serIdx}_${i}`] = {type:'label', xValue: xc, yAdjust: (-2 + serIdx*12)*scale,
      content: series[serIdx].key + ':' + lab, position:'start',
      yScaleID:'y', yValue:'max',
      font:{size:9*scale, family:'"FL Pismo Techniczne","DejaVu Sans Mono",monospace'},
      color: dark,
      backgroundColor:'rgba(255,255,255,0.92)',
      borderColor:'#222', borderWidth:0.5*scale,
      padding:{top:1*scale,bottom:1*scale,left:3*scale,right:3*scale}};
  });
  return ann;
}

// ---- Styl rysunku technicznego (opcje Chart.js) ------------------------
function rtScaleOptions(p, scale){
  scale = scale || 1;
  const fontFam     = '"FL Pismo Techniczne","DejaVu Sans Mono",monospace';
  // Pochyle: osobny krój z gotowymi pochyłymi glifami.
  // Atrybut style:'italic' NIE jest ustawiany — inaczej Chart.js doda syntetyczne
  // pochylenie na już-pochyły glif (podwójna kursywa, nieczytelne).
  const fontFamPoch = '"FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace';
  const xLabel = p.x_label || 'Czas [s]';
  return {
    x: {
      type:'linear',
      // bounds:'data' — oś kończy się DOKŁADNIE na max(x) danych;
      // domyślne 'ticks' wydłużało oś do następnej okrągłej działki,
      // przez co po prawej zostawała pusta przestrzeń (~1/6 obszaru).
      bounds:'data',
      offset:false,
      title:{display:true, text:xLabel,
             font:{family:fontFam, size:12*scale, weight:'bold'},
             color:'#000'},
      grid:{color:'#cccccc', lineWidth:0.5*scale, drawTicks:true,
            tickColor:'#000', tickLength:5*scale},
      border:{color:'#000', width:1*scale},
      ticks:{color:'#000', font:{family:fontFam, size:10*scale},
             maxRotation:0, autoSkipPadding:8*scale,
             callback: function(v){ return fmtNum(v); }}
    },
    y: {
      // Jednostka w pisowni pochyłej (norma PN-EN ISO) — font Pochyle, BEZ italic.
      title:{display:true, text:p.unit,
             font:{family:fontFamPoch, size:12*scale, weight:'bold'},
             color:'#000'},
      grid:{color:'#cccccc', lineWidth:0.5*scale, drawTicks:true,
            tickColor:'#000', tickLength:5*scale},
      border:{color:'#000', width:1*scale},
      ticks:{color:'#000', font:{family:fontFam, size:10*scale},
             callback: function(v){ return fmtNum(v); }}
    }
  };
}
function rtPluginOptions(ann, p, scale, withZoom){
  scale = scale || 1;
  const fontFam = '"FL Pismo Techniczne","DejaVu Sans Mono",monospace';
  const opts = {
    // padding=20*scale → spory odstęp między opisami w legendzie u góry.
    // Chart.js stosuje 'padding' jako odstęp poziomy MIĘDZY pozycjami legendy
    // i pionowy między wierszami; ≥18 px daje wyraźnie oddzielone etykiety
    // nawet przy dłuższych podpisach typu "A: ON+H2 @ 20Nm".
    legend:{display:true, position:'top',
            labels:{boxWidth:18*scale, boxHeight:2*scale, color:'#000',
                    font:{family:fontFam, size:11*scale}, padding:20*scale,
                    usePointStyle:false}},
    tooltip:{mode:'nearest', intersect:false,
      titleFont:{family:fontFam, size:11*scale},
      bodyFont:{family:fontFam, size:11*scale},
      callbacks:{
        title: items => {
          const xv = items[0].parsed.x;
          return (p.source === 'avl')
            ? `cykl = ${fmtNum(xv, 0)}`
            : (p.source === 'ham')
              ? `próba = ${fmtNum(xv, 0)}`
              : `t = ${fmtNum(xv, 2)} s`;
        },
        label: c => `${c.dataset.label}: ${fmtNum(c.parsed.y, 3)} ${p.unit}`
      }},
    annotation:{ annotations: ann }
  };
  if (withZoom){
    opts.zoom = {pan:{enabled:true, mode:'x'},
                 zoom:{wheel:{enabled:true}, pinch:{enabled:true}, mode:'x'}};
  }
  return opts;
}

function buildDatasets(p, scale){
  scale = scale || 1;
  const datasets = [];
  const ann = {};
  curSeries.forEach((cs, i) => {
    if (!cs) return;
    let raw = cs.data[p.name];
    if (!raw) return;
    // Wygładzanie AVL — TYLKO dla parametrów ze źródła 'avl' i gdy włączone.
    // smoothMA jest centrowane, więc widmo punktów x się nie przesuwa.
    if (p.source === 'avl' && avlSmooth.enabled){
      raw = applyAvlSmoothing(raw);
    }
    const filtered = raw.filter(d => d.y != null && isFinite(d.y));
    if (!filtered.length) return;
    const lab = `${series[i].key}: ${series[i].group} / ${series[i].load}`;
    datasets.push({
      label: lab, data: filtered,
      borderColor: colorOf(i), backgroundColor: colorOf(i),
      borderWidth: 1.5*scale, pointRadius: 0, tension: 0,
      borderDash: dashOf(i)
    });
    Object.assign(ann, buildAnnotations(i, cs, scale, p.source));
  });
  return {datasets, ann};
}

// ============================================================
// ──  Widok słupkowy (paliwo × obciążenie) ────────────────────
// ============================================================
// Dla każdego widocznego parametru — dodatkowa karta typu 'bar' z 6 grupami
// (paliwa) na osi X i 5 słupkami obciążeń per grupa. Każdy słupek = agregat
// (śr/min/max) z przebiegu czasowego dla pary (paliwo, obciążenie).
// Słupki niezależne od `series` z panelu serii — używają CAŁEGO datasetu, więc
// porównanie jest globalne dla danego parametru.

// Agregacja jednej kolumny (tablicy próbek czasowych) → liczba.
// Filtruje null/NaN; gdy nic nie zostaje — zwraca NaN.
function aggregateValue(arr, mode){
  if (!arr || !arr.length) return NaN;
  let mn = Infinity, mx = -Infinity, s = 0, n = 0;
  for (const v of arr){
    if (v == null || !isFinite(v)) continue;
    if (v < mn) mn = v;
    if (v > mx) mx = v;
    s += v; n++;
  }
  if (!n) return NaN;
  if (mode === 'max') return mx;
  if (mode === 'min') return mn;
  return s / n;
}

// Etykieta agregatu PL — używana w tytułach kart, hi-res i tooltipach.
function barAggLabel(){
  return ({mean:'średnia', max:'wartość maksymalna', min:'wartość minimalna'})[barAggregate] || 'średnia';
}

// Buduje datasety bar-chartu dla parametru `p`:
//   labels    = DATA.groups (6 paliw)
//   datasets  = 5 (po jednym na obciążenie); data = 6 liczb (po jednej na paliwo).
// Każdy słupek = aggregateValue(seg.params[p.name].data, barAggregate)
// (lub avl_params dla AVL). Brakujące kombinacje → null (Chart.js zostawia lukę).
function buildBarDatasets(p, scale){
  scale = scale || 1;
  const labels = DATA.groups.slice();
  const datasets = [];
  DATA.loads.forEach((L, lIdx) => {
    const data = labels.map(G => {
      const seg = DATA.data[G] && DATA.data[G][L];
      if (!seg) return null;
      let arr = null;
      if (p.source === 'mes' && seg.params && seg.params[p.name]){
        arr = seg.params[p.name].data;
      } else if (p.source === 'avl' && seg.avl_params && seg.avl_params[p.name]){
        arr = seg.avl_params[p.name].data;
      } else if (p.source === 'gas' && seg.gas_params && seg.gas_params[p.name]){
        arr = seg.gas_params[p.name].data;
      } else if (p.source === 'ham' && seg.ham_params && seg.ham_params[p.name]){
        arr = seg.ham_params[p.name].data;
      }
      if (!arr) return null;
      const v = aggregateValue(arr, barAggregate);
      return isFinite(v) ? v : null;
    });
    datasets.push({
      label: L,
      data: data,
      backgroundColor: colorOf(lIdx),
      borderColor: '#000',
      borderWidth: 0.8 * scale,
      borderSkipped: false,
      // categoryPercentage/barPercentage — kontrola wąskości grup. Dajemy lekkie
      // luzy by 5 słupków obok siebie się nie zlewało (rysunek techniczny czytelny B&W).
      categoryPercentage: 0.85,
      barPercentage: 0.92,
    });
  });
  return {labels, datasets};
}

function rtBarScaleOptions(p, scale){
  scale = scale || 1;
  const fontFam     = '"FL Pismo Techniczne","DejaVu Sans Mono",monospace';
  const fontFamPoch = '"FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace';
  return {
    x: {
      type: 'category',
      title: {display:true, text:'Paliwo',
              font:{family:fontFam, size:12*scale, weight:'bold'}, color:'#000'},
      grid: {color:'transparent', drawTicks:true,
             tickColor:'#000', tickLength:5*scale},
      border: {color:'#000', width:1*scale},
      ticks: {color:'#000', font:{family:fontFam, size:11*scale},
              autoSkip:false, maxRotation:0}
    },
    y: {
      // Jednostka w Pochyle (PN-EN ISO) — font-family, NIE style:'italic'.
      title:{display:true, text:p.unit,
             font:{family:fontFamPoch, size:12*scale, weight:'bold'},
             color:'#000'},
      grid:{color:'#cccccc', lineWidth:0.5*scale, drawTicks:true,
            tickColor:'#000', tickLength:5*scale},
      border:{color:'#000', width:1*scale},
      ticks:{color:'#000', font:{family:fontFam, size:10*scale},
             callback: function(v){ return fmtNum(v); }},
      beginAtZero: true,
    }
  };
}

function rtBarPluginOptions(p, scale){
  scale = scale || 1;
  const fontFam = '"FL Pismo Techniczne","DejaVu Sans Mono",monospace';
  return {
    legend:{display:true, position:'top',
            labels:{boxWidth:14*scale, boxHeight:10*scale, color:'#000',
                    font:{family:fontFam, size:11*scale}, padding:14*scale,
                    usePointStyle:false}},
    tooltip:{mode:'index', intersect:false,
      titleFont:{family:fontFam, size:11*scale},
      bodyFont:{family:fontFam, size:11*scale},
      callbacks:{
        title: items => items[0].label,
        label: c => {
          if (c.parsed.y == null) return `${c.dataset.label}: brak`;
          return `${c.dataset.label}: ${fmtNum(c.parsed.y, 3)} ${p.unit}`;
        }
      }},
    annotation:{ annotations: {} }
  };
}

// Renderuje JEDNĄ kartę słupkową do gridu. Wpina event handlery.
function createBarChartCard(p){
  const card = document.createElement('div');
  card.className = 'card bar-view';
  card.dataset.barParam = p.name;

  // Header: × Ukryj (tylko ten słupkowy), 💾 Save, 🖨 Print + chip SŁUPKI
  card.innerHTML =
      `<button class="icon-btn close-btn" title="Ukryj ten słupkowy (× = tylko ten parametr; globalnie wyłącz w „Tryb wykresów: liniowy")">×</button>`
    + `<button class="icon-btn save-btn"  title="Zapisz PNG w wybranej rozdzielczości">💾</button>`
    + `<button class="icon-btn print-btn" title="Drukuj wykres (orientacja auto wg proporcji)">🖨️</button>`
    + `<h2><span class="bar-mark">SŁUPKI</span>${p.name} <span class="ph">[${p.unit}]</span>`
    + `<span class="fuels">— paliwo &times; obciążenie · ${barAggLabel()}</span></h2>`
    + `<canvas></canvas>`
    + `<div class="stats"></div>`;
  grid.appendChild(card);

  card.querySelector('.close-btn').addEventListener('click', () => {
    barViewHidden[p.name] = true;
    saveState();
    rebuild();
  });

  const {labels, datasets} = buildBarDatasets(p, 1);
  // Jeśli wszystkie 30 wartości to null → brak danych
  const anyVal = datasets.some(ds => ds.data.some(v => v != null && isFinite(v)));
  if (!anyVal){
    card.querySelector('canvas').remove();
    card.querySelector('.save-btn').remove();
    card.querySelector('.print-btn').remove();
    const nd = document.createElement('div'); nd.className='nodata';
    nd.textContent = '— parametr niedostępny w żadnej kombinacji paliwo × obciążenie —';
    card.appendChild(nd);
    return;
  }

  // Statystyki: dla każdego obciążenia (datasetu) — śr/min/max po 6 paliwach.
  const sBox = card.querySelector('.stats');
  sBox.style.gridTemplateColumns = '22px max-content max-content max-content 1fr';
  datasets.forEach(ds => {
    const ys = ds.data.filter(v => v != null && isFinite(v));
    if (!ys.length){
      sBox.innerHTML += `<span class="swatch" style="background:${ds.backgroundColor};height:8px"></span>`
        + `<b>${ds.label}:</b><span>—</span><span>—</span><span>—</span>`;
      return;
    }
    const mn = Math.min(...ys), mx = Math.max(...ys);
    const mean = ys.reduce((s,v)=>s+v,0) / ys.length;
    sBox.innerHTML += `<span class="swatch" style="background:${ds.backgroundColor};height:8px;border:0.5px solid #000"></span>`
      + `<b>${ds.label}:</b>`
      + `<span>śr ${fmtNum(mean, 3)}</span>`
      + `<span>min ${fmtNum(mn, 3)}</span>`
      + `<span>max ${fmtNum(mx, 3)} ${p.unit}</span>`;
  });

  const ctx = card.querySelector('canvas').getContext('2d');
  const ch = new Chart(ctx, {
    type: 'bar',
    data: { labels, datasets },
    options: {
      animation: false,
      responsive: true, maintainAspectRatio: false,
      scales: rtBarScaleOptions(p, 1),
      plugins: rtBarPluginOptions(p, 1)
    }
  });
  // Marker, by renderAnyHiRes / dispatch wiedział że to bar chart.
  ch._barView = true;

  card.querySelector('.save-btn').addEventListener('click', ev => {
    ev.stopPropagation();
    saveChart(ch, p);
  });
  card.querySelector('.print-btn').addEventListener('click', ev => {
    ev.stopPropagation();
    printChart(ch, p);
  });
  charts.push(ch);
  chartMeta.push({chart: ch, param: p, kind: 'bar'});
}

// ============================================================
// ──  Wykresy niestandardowe (multi-parametr, multi-Y) ─────────
// ============================================================
// Model: customCharts = [{id, title, source, params:[name1,...]}]
// • source = 'mes' | 'avl' | 'gas' — wszystkie parametry w jednym wykresie MUSZĄ
//   pochodzić z tego samego źródła (oś X = czas/cykl, mieszanie jest fizycznie bezsensowne).
//   gas (Analizator spalin) ma własny zegar 1 Hz, niezależny od MES.
// • params grupowane po jednostce → jedna oś Y na jednostkę (max 4 osie: lewa,
//   prawa, lewa-offset, prawa-offset). Chart.js sam układa wiele osi tej samej
//   strony obok siebie.
// • Każda kombinacja (seria × parametr) = osobny dataset:
//     kolor = colorOf(serIdx)       (rozróżnia serie)
//     dash  = dashOf(paramIdx)      (rozróżnia parametry)

function addCustomChart(){
  const id = 'cc' + (customSeq++);
  customCharts.push({id, title: 'Nowy wykres', source: 'mes', params: [], xParam: null});
  saveState();
  rebuild();
  // przewinięcie do nowego wykresu (jest na końcu gridu)
  setTimeout(() => {
    const last = grid.querySelector('.card.custom:last-of-type');
    if (last) last.scrollIntoView({behavior:'smooth', block:'center'});
  }, 50);
}

function removeCustomChart(id){
  if (!confirm('Usunąć ten wykres niestandardowy?')) return;
  customCharts = customCharts.filter(c => c.id !== id);
  saveState();
  rebuild();
}

function toggleCustomParam(id, name){
  const c = customCharts.find(x => x.id === id);
  if (!c) return;
  const p = DATA.params.find(p => p.name === name);
  if (!p || p.source !== c.source) return;
  const i = c.params.indexOf(name);
  if (i >= 0) c.params.splice(i, 1);
  else c.params.push(name);
  saveState();
  rebuild();
}

function setCustomSource(id, src){
  const c = customCharts.find(x => x.id === id);
  if (!c || (src !== 'mes' && src !== 'avl' && src !== 'gas' && src !== 'ham')) return;
  if (c.source === src) return;
  c.source = src;
  c.params = c.params.filter(n => DATA.params.some(p => p.name === n && p.source === src));
  // Tryb XY: oś X musi być parametrem z aktywnego źródła — po zmianie zerujemy.
  c.xParam = null;
  saveState();
  rebuild();
}

// Tryb XY: ustaw parametr osi X (lub null = oś czas/cykl jak dotychczas).
// Walidacja: musi być parametrem z tego samego źródła co wykres.
function setCustomXParam(id, name){
  const c = customCharts.find(x => x.id === id);
  if (!c) return;
  if (!name){ c.xParam = null; }
  else {
    const p = DATA.params.find(p => p.name === name && p.source === c.source);
    if (!p) return;
    c.xParam = name;
  }
  saveState();
  rebuild();
}

// Zwraca listę {id, side, unit, paramNames, idx} — porządek wstawiania = porządek paramów
function customAxesFor(custom){
  const params = custom.params
    .map(n => DATA.params.find(p => p.name === n && p.source === custom.source))
    .filter(Boolean);
  const axes = [];
  const unitToIdx = {};
  for (const p of params){
    if (unitToIdx[p.unit] === undefined){
      const idx = axes.length;
      const id = (idx === 0) ? 'y' : ('y' + idx);
      const side = (idx % 2 === 0) ? 'left' : 'right';
      axes.push({id, side, unit: p.unit, paramNames: [], idx, params: []});
      unitToIdx[p.unit] = idx;
    }
    axes[unitToIdx[p.unit]].paramNames.push(p.name);
    axes[unitToIdx[p.unit]].params.push(p);
  }
  return {axes, unitToIdx, params};
}

function buildCustomDatasets(custom, scale){
  scale = scale || 1;
  const datasets = [];
  const ann = {};
  // Tryb XY: oś X = wybrany parametr z tego samego źródła.
  // Para (x_i, y_i) bierzemy po SPÓLNYM INDEKSIE próbki — to działa, bo wszystkie
  // parametry w obrębie jednego źródła są próbkowane synchronicznie (ECU dla MES,
  // nr cyklu dla AVL). Boundary-annotacje obciążeń w XY są bezsensowne (granice
  // dotyczą osi czasu, nie osi paramX), więc pomijamy.
  const xParamName = (custom.xParam &&
    DATA.params.some(p => p.name === custom.xParam && p.source === custom.source))
    ? custom.xParam : null;
  const xParamObj  = xParamName ? DATA.params.find(p => p.name === xParamName) : null;

  // W XY nie chcemy mieć paramY === paramX (krzywa identycznościowa) — pomijamy.
  const effectiveParams = customAxesFor(
    xParamName ? {...custom, params: custom.params.filter(n => n !== xParamName)}
               : custom);
  const {axes, unitToIdx, params} = effectiveParams;

  params.forEach((p, pIdx) => {
    curSeries.forEach((cs, sIdx) => {
      if (!cs) return;
      let rawY = cs.data[p.name];
      if (!rawY) return;
      let filtered;
      if (xParamName){
        // Tryb XY — łączymy indeksowo z osią X = paramX
        const rawX = cs.data[xParamName];
        if (!rawX) return;
        const n = Math.min(rawX.length, rawY.length);
        const arr = [];
        for (let i = 0; i < n; i++){
          const xv = rawX[i] ? rawX[i].y : null;
          const yv = rawY[i] ? rawY[i].y : null;
          if (xv == null || !isFinite(xv) || yv == null || !isFinite(yv)) continue;
          arr.push({x: xv, y: yv});
        }
        filtered = arr;
      } else {
        // Domyślnie — oś X = czas/cykl, krzywa-w-czasie
        if (p.source === 'avl' && avlSmooth.enabled){
          rawY = applyAvlSmoothing(rawY);
        }
        filtered = rawY.filter(d => d.y != null && isFinite(d.y));
      }
      if (!filtered.length) return;
      const lab = `${series[sIdx].key} · ${p.name}`;
      const ds = {
        label: lab, data: filtered,
        borderColor: colorOf(sIdx),
        backgroundColor: colorOf(sIdx),
        borderWidth: 1.4*scale, pointRadius: 0, tension: 0,
        borderDash: dashOf(pIdx),
        yAxisID: axes[unitToIdx[p.unit]].id,
        _paramName: p.name, _paramUnit: p.unit,
      };
      if (xParamName){
        // Scatter: 1000+ punktów rozsianych w przestrzeni paramX×paramY.
        // showLine:false aby nie łączyć linią chronologiczną (zygzak), pointRadius>0.
        ds.showLine = false;
        ds.pointRadius = 1.6 * scale;
        ds.pointHoverRadius = 3 * scale;
        ds.borderWidth = 0;
      }
      datasets.push(ds);
      // boundary-annotacje obciążeń: TYLKO w trybie czasowym (XY ich nie ma)
      if (pIdx === 0 && !xParamName){
        Object.assign(ann, buildAnnotations(sIdx, cs, scale, custom.source));
      }
    });
  });
  return {datasets, ann, axes, params, xParamObj};
}

function customScaleOptions(custom, axes, scale, xParamObj){
  scale = scale || 1;
  const fontFam     = '"FL Pismo Techniczne","DejaVu Sans Mono",monospace';
  const fontFamPoch = '"FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace';
  // Tryb XY: oś X = paramX (nazwa + jednostka jak w standardowych wykresach,
  // gdzie X to "Czas [s]" / "Cykl [-]"). W stylu rysunku technicznego nazwa
  // parametru w prostym kroju, [jednostka] w Pochyle — Chart.js niestety
  // nie umie mieszać fontów w jednym title.text, więc cały tytuł rysowany
  // jednym fontem (jak dotychczas dla "Czas [s]").
  const xLabel = xParamObj
    ? `${xParamObj.name} [${xParamObj.unit}]`
    : ((custom.source === 'avl') ? 'Cykl [-]'
       : (custom.source === 'ham') ? 'Numer próby [-]'
       : 'Czas [s]');
  const scales = {
    x: {
      type:'linear', bounds:'data', offset:false,
      title:{display:true, text:xLabel,
             font:{family:fontFam, size:12*scale, weight:'bold'},
             color:'#000'},
      grid:{color:'#cccccc', lineWidth:0.5*scale, drawTicks:true,
            tickColor:'#000', tickLength:5*scale},
      border:{color:'#000', width:1*scale},
      ticks:{color:'#000', font:{family:fontFam, size:10*scale},
             maxRotation:0, autoSkipPadding:8*scale,
             callback: function(v){ return fmtNum(v); }}
    }
  };
  axes.forEach((ax, i) => {
    // Tytuł osi Y custom-chart: TYLKO [jednostka] w kroju Pochyle (PN-EN ISO).
    // Nazwy parametrów NIE są w tytule osi — są już w legendzie u góry
    // ("A · Kąt wyprzedzenia wtrysku" itd.), powtarzanie ich tutaj rozciąga
    // tytuł osi do nieczytelnej długości (kompresja Chart.js przy 2-3 osiach
    // multi-Y). Reguła § 2.14 SKILL.md: tytuł osi = same [unit].
    scales[ax.id] = {
      type:'linear',
      position: ax.side,
      title:{display:true,
             text: `[${ax.unit}]`,
             font:{family:fontFamPoch, size:12*scale, weight:'bold'},
             color:'#000'},
      // Tylko pierwsza oś rysuje siatkę poziomą — inaczej rysunek się rozsypuje
      // (siatki różnych osi na różnych skalach nakładają się chaotycznie).
      grid:{color: i === 0 ? '#cccccc' : 'transparent',
            lineWidth:0.5*scale, drawTicks:true,
            tickColor:'#000', tickLength:5*scale},
      border:{color:'#000', width:1*scale},
      ticks:{color:'#000', font:{family:fontFam, size:10*scale},
             callback: function(v){ return fmtNum(v); }}
    };
  });
  return scales;
}

function customPluginOptions(ann, custom, scale, withZoom, xParamObj){
  scale = scale || 1;
  const fontFam = '"FL Pismo Techniczne","DejaVu Sans Mono",monospace';
  const opts = {
    legend:{display:true, position:'top',
            labels:{boxWidth:18*scale, boxHeight:2*scale, color:'#000',
                    font:{family:fontFam, size:11*scale}, padding:20*scale,
                    usePointStyle:false}},
    tooltip:{mode:'nearest', intersect:false,
      titleFont:{family:fontFam, size:11*scale},
      bodyFont:{family:fontFam, size:11*scale},
      callbacks:{
        title: items => {
          const xv = items[0].parsed.x;
          if (xParamObj) return `${xParamObj.name} = ${fmtNum(xv, 3)} ${xParamObj.unit}`;
          return (custom.source === 'avl')
            ? `cykl = ${fmtNum(xv, 0)}`
            : (custom.source === 'ham')
              ? `próba = ${fmtNum(xv, 0)}`
              : `t = ${fmtNum(xv, 2)} s`;
        },
        label: c => {
          const u = c.dataset._paramUnit || '';
          return `${c.dataset.label}: ${fmtNum(c.parsed.y, 3)} ${u}`;
        }
      }},
    annotation:{ annotations: ann }
  };
  if (withZoom){
    opts.zoom = {pan:{enabled:true, mode:'x'},
                 zoom:{wheel:{enabled:true}, pinch:{enabled:true}, mode:'x'}};
  }
  return opts;
}

// Renderuje JEDNĄ kartę custom-chart do gridu. Wpina event handlery.
function createCustomChartCard(custom){
  const card = document.createElement('div');
  card.className = 'card custom';
  card.dataset.ccId = custom.id;

  const safeTitle = (custom.title || 'Wykres niestandardowy').replace(/[<>&"]/g,
    c => ({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;'}[c]));

  // Header: × Usuń, ↺ Reset, 💾 Save, 🖨 Print + tytuł + chip CUSTOM
  card.innerHTML =
      `<button class="icon-btn close-btn" title="Usuń wykres">×</button>`
    + `<button class="icon-btn reset-btn" title="Reset widoku">↺</button>`
    + `<button class="icon-btn save-btn"  title="Zapisz PNG">💾</button>`
    + `<button class="icon-btn print-btn" title="Drukuj wykres">🖨️</button>`
    + `<h2><span class="custom-mark">${custom.xParam ? 'CUSTOM XY' : 'CUSTOM'}</span>`
    + `<span class="custom-title-display">${safeTitle}</span></h2>`
    + `<div class="custom-editor"></div>`
    + `<canvas></canvas>`
    + `<div class="stats"></div>`;
  grid.appendChild(card);

  // Editor: tytuł + źródło + chipsy parametrów
  const editor = card.querySelector('.custom-editor');
  const row1 = document.createElement('div'); row1.className = 'row';
  // Select „Oś X": domyślne (czas/cykl) lub dowolny parametr z aktywnego źródła.
  // Gdy wybrany — tryb XY: scatter `paramY(paramX)` zamiast `paramY(czas)`.
  const xDef = (custom.source === 'avl') ? 'cykl [-]'
             : (custom.source === 'ham') ? 'nr próby [-]'
             : 'czas [s]';
  // (gas i mes używają osi czasu; etykieta „czas [s]" jest dla obu poprawna)
  const xOpts = [`<option value="">— domyślne (${xDef}) —</option>`]
    .concat(DATA.params.filter(p => p.source === custom.source)
      .map(p => `<option value="${p.name.replace(/"/g,'&quot;')}"`
        + (custom.xParam === p.name ? ' selected' : '')
        + `>${p.name} [${p.unit}]</option>`))
    .join('');
  row1.innerHTML =
      `<label>Tytuł: <input type="text" class="cc-title" value="${safeTitle}" maxlength="80"></label>`
    + `<span class="src-pick" style="margin-left:10px">Źródło:`
    +   ` <label><input type="radio" name="src_${custom.id}" value="mes" ${custom.source==='mes'?'checked':''}>MultiEcuScan</label>`
    +   ` <label><input type="radio" name="src_${custom.id}" value="avl" ${custom.source==='avl'?'checked':''}>AVL Indicom</label>`
    +   ` <label><input type="radio" name="src_${custom.id}" value="gas" ${custom.source==='gas'?'checked':''}>Analizator spalin</label>`
    +   ` <label><input type="radio" name="src_${custom.id}" value="ham" ${custom.source==='ham'?'checked':''}>Hamownia</label>`
    + `</span>`
    + `<label style="margin-left:10px" title="Tryb XY: rozrzut paramY w funkcji wybranego paramX (zamiast w funkcji czasu/cyklu). Punkty (x_i, y_i) parowane po indeksie próbki — zsynchronizowane dla danego źródła.">Oś X: `
    +   `<select class="cc-xparam">${xOpts}</select></label>`;
  editor.appendChild(row1);

  const row2 = document.createElement('div'); row2.className = 'row';
  // chipsy: parametry z aktywnego źródła
  const srcParams = DATA.params.filter(p => p.source === custom.source);
  srcParams.forEach(p => {
    const lab = document.createElement('label');
    lab.className = 'chip';
    const checked = custom.params.indexOf(p.name) >= 0;
    const avail = curSeries.some(cs => cs && cs.paramsAvail.has(p.name));
    if (!avail) lab.classList.add('unavail');
    if (!checked) lab.classList.add('off');
    lab.innerHTML = `<input type="checkbox" ${checked?'checked':''} ${avail?'':'disabled'}>`
                  + `<span>${p.name} [${p.unit}]</span>`;
    const cb = lab.querySelector('input');
    cb.addEventListener('change', () => toggleCustomParam(custom.id, p.name));
    row2.appendChild(lab);
  });
  editor.appendChild(row2);

  // Edycja tytułu — bez rebuild (kosztowne), tylko update DOM + state
  const titleInput = row1.querySelector('.cc-title');
  titleInput.addEventListener('input', e => {
    const c = customCharts.find(x => x.id === custom.id);
    if (!c) return;
    c.title = e.target.value.substring(0,80);
    card.querySelector('.custom-title-display').textContent = c.title || 'Wykres niestandardowy';
    saveState();
  });

  // Źródło — pełny rebuild (zmieniają się dostępne parametry)
  row1.querySelectorAll('input[type=radio]').forEach(r => {
    r.addEventListener('change', e => setCustomSource(custom.id, e.target.value));
  });
  // Oś X (tryb XY) — pełny rebuild
  const xSel = row1.querySelector('.cc-xparam');
  if (xSel) xSel.addEventListener('change', e => setCustomXParam(custom.id, e.target.value));

  card.querySelector('.close-btn').addEventListener('click', () => removeCustomChart(custom.id));

  // Brak parametrów → komunikat zamiast wykresu
  if (!custom.params.length){
    card.querySelector('canvas').remove();
    card.querySelector('.save-btn').remove();
    card.querySelector('.reset-btn').remove();
    card.querySelector('.print-btn').remove();
    const nd = document.createElement('div');
    nd.className = 'nodata';
    nd.textContent = '— wybierz parametry powyżej, aby zobaczyć krzywe —';
    card.appendChild(nd);
    return;
  }

  // Buduj datasety i osie
  const {datasets, ann, axes, params, xParamObj} = buildCustomDatasets(custom, 1);
  if (!datasets.length){
    card.querySelector('canvas').remove();
    card.querySelector('.save-btn').remove();
    card.querySelector('.reset-btn').remove();
    card.querySelector('.print-btn').remove();
    const nd = document.createElement('div');
    nd.className = 'nodata';
    nd.textContent = '— wybrane parametry nie są dostępne w żadnej z serii —';
    card.appendChild(nd);
    return;
  }

  // Statystyki — wiersz na każdy dataset (seria × parametr)
  const sBox = card.querySelector('.stats');
  // 5 kolumn jak w standard, ale label dłuższy → zezwól na auto-rozszerzenie
  sBox.style.gridTemplateColumns = '22px max-content max-content max-content 1fr';
  datasets.forEach(ds => {
    const r = rangeOf(ds.data);
    const dashCss = (ds.borderDash && ds.borderDash.length)
      ? `border-top:2px dashed ${ds.borderColor}` : `background:${ds.borderColor}`;
    const u = ds._paramUnit || '';
    sBox.innerHTML += `<span class="swatch" style="${dashCss}"></span>`
      + `<b>${ds.label}:</b>`
      + `<span>śr ${fmtNum(r.mean, 3)}</span>`
      + `<span>min ${fmtNum(r.min, 3)}</span>`
      + `<span>max ${fmtNum(r.max, 3)} ${u}</span>`;
  });

  const ctx = card.querySelector('canvas').getContext('2d');
  const ch = new Chart(ctx, {
    type: 'line',
    data: { datasets },
    options: {
      animation:false, parsing:false, normalized:true,
      responsive:true, maintainAspectRatio:false,
      scales: customScaleOptions(custom, axes, 1, xParamObj),
      plugins: customPluginOptions(ann, custom, 1, true, xParamObj)
    }
  });
  card.addEventListener('dblclick', ev => {
    if (ev.target.closest('.icon-btn')) return;
    if (ev.target.closest('.custom-editor')) return;
    ch.resetZoom();
  });
  card.querySelector('.reset-btn').addEventListener('click', ev => {
    ev.stopPropagation(); ch.resetZoom();
  });
  card.querySelector('.save-btn').addEventListener('click', ev => {
    ev.stopPropagation();
    saveChart(ch, null, {custom});
  });
  card.querySelector('.print-btn').addEventListener('click', ev => {
    ev.stopPropagation();
    printChart(ch, null, {custom});
  });
  charts.push(ch);
  chartMeta.push({chart: ch, param: null, custom: custom, kind: 'custom'});
}

function rebuild(){
  curSeries = series.map(s => buildSeries(s.group, s.load));
  updateChkAvailability();

  curSeries.forEach((cs, i) => {
    const el = seriesList.querySelector(`.stat[data-i="${i}"]`);
    if (!el) return;
    if (!cs) { el.textContent = 'brak danych'; return; }
    const parts = [];
    if (cs.nSamples.mes) parts.push(`${cs.nSamples.mes} próbek MES`);
    if (cs.nSamples.avl) parts.push(`${cs.nSamples.avl} cykli AVL`);
    if (cs.nSamples.gas) parts.push(`${cs.nSamples.gas} próbek Analizator`);
    if (cs.nSamples.ham) parts.push(`${cs.nSamples.ham} prób Hamownia`);
    el.textContent = parts.length ? parts.join(' · ') : 'brak danych';
  });

  charts.forEach(c => c.destroy()); charts.length = 0;
  chartMeta.length = 0;
  grid.innerHTML = '';

  DATA.params.forEach(p => {
    if (!visible[p.name]) return;

    // Tryb „tylko słupkowe" — pomijamy budowanie wykresu liniowego;
    // tworzymy wyłącznie kartę słupkową (jeśli nie jest ukryta indywidualnie).
    if (lineHidden()){
      if (!barViewHidden[p.name]) createBarChartCard(p);
      return;
    }

    const card = document.createElement('div'); card.className = 'card';
    card.innerHTML = `<button class="icon-btn close-btn" title="Ukryj wykres">×</button>`
                   + `<button class="icon-btn reset-btn" title="Reset widoku">↺</button>`
                   + `<button class="icon-btn save-btn"  title="Zapisz PNG w wybranej rozdzielczości">💾</button>`
                   + `<button class="icon-btn print-btn" title="Drukuj wykres (orientacja auto wg proporcji)">🖨️</button>`
                   + `<h2>${p.name} <span class="ph">[${p.unit}]</span>`
                   + `<span class="fuels">— ${seriesShortLabel()}</span></h2>`
                   + `<canvas></canvas>`
                   + `<div class="stats"></div>`;
    grid.appendChild(card);

    card.querySelector('.close-btn').addEventListener('click', () => {
      visible[p.name] = false;
      const cb = document.querySelector(`input[data-name="${CSS.escape(p.name)}"]`);
      if (cb){
        cb.checked = false;
        cb.closest('label.chk').classList.add('off');
      }
      saveState();
      rebuild();
    });

    const {datasets, ann} = buildDatasets(p, 1);

    if (!datasets.length){
      card.querySelector('canvas').remove();
      card.querySelector('.save-btn').remove();
      card.querySelector('.reset-btn').remove();
      card.querySelector('.print-btn').remove();
      const nd = document.createElement('div'); nd.className='nodata';
      nd.textContent = '— parametr niedostępny w żadnej z wybranych serii —';
      card.appendChild(nd);
      return;
    }

    const sBox = card.querySelector('.stats');
    // Emitujemy 5 KOMÓREK grida na serię (NIE wrapujemy w <span>),
    // dzięki czemu kolumny śr/min/max wyrównują się DOKŁADNIE jedna-pod-drugą
    // we wszystkich wierszach (i pomiędzy wykresami przy tych samych seriach).
    datasets.forEach((ds, idx) => {
      const r = rangeOf(ds.data);
      const dashCss = (ds.borderDash && ds.borderDash.length)
        ? `border-top:2px dashed ${ds.borderColor}` : `background:${ds.borderColor}`;
      sBox.innerHTML += `<span class="swatch" style="${dashCss}"></span>`
        + `<b>${ds.label.split(':')[0]}:</b>`
        + `<span>śr ${fmtNum(r.mean, 3)}</span>`
        + `<span>min ${fmtNum(r.min, 3)}</span>`
        + `<span>max ${fmtNum(r.max, 3)} ${p.unit}</span>`;
    });

    const ctx = card.querySelector('canvas').getContext('2d');
    const ch = new Chart(ctx, {
      type: 'line',
      data: { datasets },
      options: {
        animation: false, parsing: false, normalized: true,
        responsive: true, maintainAspectRatio: false,
        scales: rtScaleOptions(p, 1),
        plugins: rtPluginOptions(ann, p, 1, true)
      }
    });
    card.addEventListener('dblclick', ev => {
      if (ev.target.closest('.icon-btn')) return;
      ch.resetZoom();
    });
    card.querySelector('.reset-btn').addEventListener('click', ev => {
      ev.stopPropagation();
      ch.resetZoom();
    });
    card.querySelector('.save-btn').addEventListener('click', ev => {
      ev.stopPropagation();
      saveChart(ch, p);
    });
    card.querySelector('.print-btn').addEventListener('click', ev => {
      ev.stopPropagation();
      printChart(ch, p);
    });
    charts.push(ch);
    chartMeta.push({chart: ch, param: p, kind: 'standard'});

    // Widok słupkowy — bezpośrednio za wykresem liniowym danego parametru.
    // Grid `auto-fit, minmax(560px, 1fr)`: para line+bar zwykle ląduje obok
    // siebie na szerokim ekranie, na wąskim — pod sobą. Ukryty pojedynczo (×)
    // przez `barViewHidden[p.name]`, globalnie — przez select `barViewMode`.
    if (barShown() && !barViewHidden[p.name]){
      createBarChartCard(p);
    }
  });

  // Wykresy niestandardowe — zawsze na końcu gridu, w kolejności dodawania.
  customCharts.forEach(custom => createCustomChartCard(custom));

  if (!grid.children.length){
    grid.innerHTML = '<div style="grid-column:1/-1;text-align:center;color:#666;'
                   + 'font-size:13px;padding:30px;font-style:italic">Zaznacz parametry powyżej, aby zobaczyć wykresy.</div>';
  }
}

function resetZooms(){ charts.forEach(c => c.resetZoom()); }

// ---- Eksport hi-res ----------------------------------------------------
function showToast(msg, ms){
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.remove('show'), ms || 1800);
}
function safeFilename(s){
  return s.replace(/[\\/:*?"<>|]+/g,'_')
          .replace(/\s+/g,'_')
          .replace(/[ąĄ]/g,'a').replace(/[ćĆ]/g,'c').replace(/[ęĘ]/g,'e')
          .replace(/[łŁ]/g,'l').replace(/[ńŃ]/g,'n').replace(/[óÓ]/g,'o')
          .replace(/[śŚ]/g,'s').replace(/[źŹżŻ]/g,'z')
          .substring(0,120);
}
function currentExportSize(){
  const v = document.getElementById('exportFormat').value;  // "WxH"
  const [w,h] = v.split('x').map(Number);
  return {w, h};
}
function exportSeriesLabel(){
  return series.map(s => `${s.key}-${s.group}-${s.load}`).join('_');
}

async function renderHiResChart(ch, p, w, h, fontMul){
  // Skala fontów wg szerokości (referencja 1000 px → 1.0).
  // `fontMul` (≥1) zwiększa skalę globalnie — działa zarówno w ścieżce DRUKU,
  // jak i w eksporcie PNG (💾 pojedynczy, ZIP wszystkie). Default 1.0 gdy
  // niepodany. Mnożymy `scale` globalnie: Chart.js sam zmniejszy plotArea pod
  // większe etykiety, a tytuł / meta na canvasie też skalują się tymi samymi `*scale`.
  fontMul = (typeof fontMul === 'number' && fontMul > 0) ? fontMul : 1.0;
  const scale = Math.max(1, Math.min(2.5, w/1000)) * fontMul;
  const stage = document.getElementById('exportStage');
  const host = document.createElement('div');
  host.style.cssText = `width:${w}px;height:${h}px;background:#fff;padding:20px;box-sizing:border-box`;
  // Ramka rysunku technicznego (zewnętrzna)
  host.style.border = '2px solid #000';
  // Nagłówek wykresu
  const title = document.createElement('div');
  title.style.cssText = `font-family:'FL Pismo Techniczne',monospace;font-size:${14*scale}px;`
                      + `font-weight:700;letter-spacing:.4px;color:#000;`
                      + `border-bottom:1px solid #000;padding:0 0 ${4*scale}px 0;margin-bottom:${6*scale}px;
                         display:flex;justify-content:space-between;align-items:baseline`;
  const ts = new Date();
  const dt = ts.getFullYear()+'-'+String(ts.getMonth()+1).padStart(2,'0')+'-'+String(ts.getDate()).padStart(2,'0')
           + ' ' + String(ts.getHours()).padStart(2,'0')+':'+String(ts.getMinutes()).padStart(2,'0');
  const srcLblHost = (p.source === 'avl') ? 'AVL Indicom'
                   : (p.source === 'gas') ? 'Analizator spalin'
                   : (p.source === 'ham') ? 'Hamownia DimSport'
                   : 'MultiEcuScan';
  const fuelLbl = seriesShortLabel();
  // [unit] i timestamp w kroju Pochyle (font-family, NIE font-style:italic)
  title.innerHTML = `<span>${p.name} <span style="font-family:'FL Pismo Techniczne Pochyle','FL Pismo Techniczne',monospace;font-weight:400">[${p.unit}]</span>`
                  + (fuelLbl ? ` <span style="font-weight:400;color:#444;font-size:${11*scale}px">- ${fuelLbl}</span>` : '')
                  + `</span>`
                  + `<span style="font-size:${10*scale}px;font-weight:400;color:#444;font-family:'FL Pismo Techniczne Pochyle','FL Pismo Techniczne',monospace">${srcLblHost} · ${dt}</span>`;
  host.appendChild(title);

  // Zbuduj datasety NA POCZĄTKU — potrzebne do obliczenia wysokości meta
  // (1 wiersz na serię, zamiast horizontal-flow-wrap).
  const {datasets: _dsForMeta} = buildDatasets(p, scale);
  const nMeta = Math.max(1, _dsForMeta.length);
  const metaRowH = 14*scale;
  const metaH = Math.ceil(nMeta * metaRowH + 12*scale); // +12 = padding + linia rozdz.

  // Anti-kolizja tytułu (lewo: name+unit, prawo: źródło+timestamp).
  // Linia tytułu na finalCanvas zawiera tylko name+unit+prawo (fuelLbl jest
  // tylko w podglądzie HTML, nie w PNG). Jeśli prawy bok wszedłby na lewy —
  // przenosimy go do 2. linii (regresja § 2.22).
  const _mctx = document.createElement('canvas').getContext('2d');
  _mctx.font = `700 ${14*scale}px "FL Pismo Techniczne","DejaVu Sans Mono",monospace`;
  const _nameW = _mctx.measureText(`${p.name}  `).width;
  _mctx.font = `700 ${14*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  const _unitW = _mctx.measureText(`[${p.unit}]`).width;
  _mctx.font = `400 ${10*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  const _twR = _mctx.measureText(`${srcLblHost} · ${dt}`).width;
  const _MIN_GAP = 18*scale;
  const _titleCollides = ((w - 22 - _twR) < (22 + _nameW + _unitW + _MIN_GAP));
  const _extraTitleH = _titleCollides ? Math.ceil(14*scale) : 0;

  // Canvas
  const cnv = document.createElement('canvas');
  cnv.width = w - 44;       // border 2*2 + padding 20*2
  cnv.height = Math.max(120, h - 60 - metaH - _extraTitleH);  // +ew. 2. linia tytułu
  cnv.style.cssText = `width:${cnv.width}px;height:${cnv.height}px;display:block`;
  host.appendChild(cnv);

  // Meta serii
  const meta = document.createElement('div');
  meta.style.cssText = `font-family:'FL Pismo Techniczne',monospace;font-size:${10*scale}px;`
                     + `color:#000;margin-top:${4*scale}px;border-top:1px dashed #888;padding-top:${3*scale}px;
                        display:flex;gap:${12*scale}px;flex-wrap:wrap`;
  const {datasets} = buildDatasets(p, scale);
  datasets.forEach((ds) => {
    const r = rangeOf(ds.data);
    const sw = (ds.borderDash && ds.borderDash.length)
      ? `border-top:${2*scale}px dashed ${ds.borderColor};width:${18*scale}px;`
      : `background:${ds.borderColor};width:${18*scale}px;height:${2*scale}px;`;
    meta.innerHTML += `<span><span style="display:inline-block;${sw};vertical-align:middle;margin-right:${4*scale}px"></span>`
      + `<b>${ds.label}:</b> śr ${fmtNum(r.mean, 3)}, min ${fmtNum(r.min, 3)}, max ${fmtNum(r.max, 3)} ${p.unit}</span>`;
  });
  host.appendChild(meta);
  stage.appendChild(host);

  // Aktualny zakres X/Y z wykresu ekranowego (zachowuje zoom)
  const xS = ch.scales.x, yS = ch.scales.y;
  const xMin = xS.min, xMax = xS.max, yMin = yS.min, yMax = yS.max;

  const {datasets: dsHi, ann: annHi} = buildDatasets(p, scale);
  const scaleOpts = rtScaleOptions(p, scale);
  scaleOpts.x.min = xMin; scaleOpts.x.max = xMax;
  scaleOpts.y.min = yMin; scaleOpts.y.max = yMax;
  const newCh = new Chart(cnv.getContext('2d'), {
    type:'line',
    data:{datasets: dsHi},
    options:{
      animation:false, parsing:false, normalized:true,
      responsive:false, maintainAspectRatio:false,
      devicePixelRatio: 1,
      scales: scaleOpts,
      plugins: rtPluginOptions(annHi, p, scale, false)
    }
  });
  // Daj fontowi się załadować
  if (document.fonts && document.fonts.ready) {
    try { await document.fonts.ready; } catch(e){}
  }
  await new Promise(r => requestAnimationFrame(() => r()));
  newCh.update('none');

  // Renderuj cały kontener do PNG za pomocą html2canvas-like trick:
  // używamy SVG foreignObject → blob URL → drawImage → png.
  const finalCanvas = document.createElement('canvas');
  finalCanvas.width = w; finalCanvas.height = h;
  const fctx = finalCanvas.getContext('2d');
  fctx.fillStyle = '#fff'; fctx.fillRect(0,0,w,h);

  // Zewnętrzna ramka rysunku technicznego
  fctx.strokeStyle = '#000'; fctx.lineWidth = 2;
  fctx.strokeRect(1, 1, w-2, h-2);

  // Tytuł — nazwa parametru i jednostka.
  // Jednostka w kroju Pochyle (PN-EN ISO). W canvas-ie 2D nie da się stylizować
  // pojedynczego segmentu w fillText — rysujemy nazwę normalnie, jednostkę
  // OSOBNYM fillText-em z odrębnym fontem (kursor x liczony po szerokości nazwy).
  const padX = 22, padY = 22;
  fctx.fillStyle = '#000';
  fctx.font = `700 ${14*scale}px "FL Pismo Techniczne","DejaVu Sans Mono",monospace`;
  fctx.textBaseline = 'top';
  const nameTxt = `${p.name}  `;
  fctx.fillText(nameTxt, padX, padY);
  const nameW = fctx.measureText(nameTxt).width;
  fctx.font = `700 ${14*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  fctx.fillText(`[${p.unit}]`, padX + nameW, padY);
  fctx.font = `400 ${10*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  const srcLbl = (p.source === 'avl') ? 'AVL Indicom'
              : (p.source === 'gas') ? 'Analizator spalin'
              : (p.source === 'ham') ? 'Hamownia DimSport'
              : 'MultiEcuScan';
  const dtTxt = `${srcLbl} · ${dt}`;
  const tw = fctx.measureText(dtTxt).width;
  // Linia pod tytułem — pozycja zależy od kolizji (regresja § 2.22).
  let titleBaseY;
  if (_titleCollides) {
    const secondY = padY + 14*scale + 4*scale;
    fctx.fillText(dtTxt, w - padX - tw, secondY);
    titleBaseY = secondY + 10*scale + 4*scale;
  } else {
    fctx.fillText(dtTxt, w - padX - tw, padY + 3);
    titleBaseY = padY + 14*scale + 4*scale;
  }
  fctx.beginPath(); fctx.moveTo(padX, titleBaseY); fctx.lineTo(w - padX, titleBaseY);
  fctx.lineWidth = 1; fctx.stroke();

  // Wklej canvas wykresu
  const cxOff = padX;
  const cyOff = titleBaseY + 6*scale;
  fctx.drawImage(cnv, cxOff, cyOff);

  // Meta serii pod wykresem — JEDEN WIERSZ NA SERIĘ, kolumny wyrównane:
  // swatch | label | śr | min | max+unit. Numery rysowane przy stałych x,
  // tak aby między różnymi wykresami (przy tych samych seriach) kolumny
  // ustawiały się identycznie pod sobą.
  const metaY = cyOff + cnv.height + 6*scale;
  fctx.beginPath();
  fctx.setLineDash([4,3]);
  fctx.moveTo(padX, metaY); fctx.lineTo(w-padX, metaY); fctx.stroke();
  fctx.setLineDash([]);
  fctx.font = `400 ${10*scale}px "FL Pismo Techniczne","DejaVu Sans Mono",monospace`;

  // Wyznacz szerokość kolumny label = max szerokości etykiety
  let maxLabW = 0;
  for (const ds of datasets){
    const w1 = fctx.measureText(`${ds.label}:`).width;
    if (w1 > maxLabW) maxLabW = w1;
  }
  // Szerokość kolumny numerycznej — z zapasem na "-000,000 unit"
  // (przecinek zamiast kropki — separator dziesiętny PN-EN ISO)
  const numColW = fctx.measureText(`max -000,000 ${p.unit}`).width + 18*scale;
  const swW    = 22*scale;
  const colGap = 14*scale;
  const xSwatch = padX;
  const xLabel  = xSwatch + swW + colGap;
  const xMean   = xLabel + maxLabW + colGap;
  const xColMin = xMean + numColW;
  const xColMax = xColMin + numColW;

  let cy = metaY + 6*scale;
  const lineH = metaRowH;
  for (const ds of datasets){
    const r = rangeOf(ds.data);
    // Swatch
    fctx.strokeStyle = ds.borderColor; fctx.fillStyle = ds.borderColor;
    fctx.lineWidth = 2*scale;
    if (ds.borderDash && ds.borderDash.length){
      fctx.setLineDash(ds.borderDash.map(v => v*scale));
      fctx.beginPath();
      fctx.moveTo(xSwatch, cy+5*scale); fctx.lineTo(xSwatch + swW - 4*scale, cy+5*scale); fctx.stroke();
      fctx.setLineDash([]);
    } else {
      fctx.fillRect(xSwatch, cy+4*scale, swW - 4*scale, 2*scale);
    }
    fctx.fillStyle = '#000';
    fctx.fillText(`${ds.label}:`,                       xLabel, cy);
    fctx.fillText(`śr ${fmtNum(r.mean, 3)}`,            xMean,  cy);
    fctx.fillText(`min ${fmtNum(r.min, 3)}`,            xColMin, cy);
    fctx.fillText(`max ${fmtNum(r.max, 3)} ${p.unit}`,  xColMax, cy);
    cy += lineH;
    if (cy > h - padY) break;
  }

  newCh.destroy();
  stage.removeChild(host);
  return finalCanvas;
}

// canvas.toBlob → Promise (toBlob jest callback-API; bez opakowania
// nie da się dobrze await-ować pobierania w pętli "zapisz wszystkie").
function canvasToBlobAsync(canvas, type='image/png', quality=1.0){
  return new Promise((resolve, reject) => {
    canvas.toBlob(b => b ? resolve(b) : reject(new Error('toBlob zwrócił null')), type, quality);
  });
}

// Wymusza pobranie blobu jako plik. Element <a> dodawany do DOM
// (niektóre przeglądarki ignorują .click() na odłączonym węźle).
function triggerDownload(blob, filename){
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = filename;
  a.style.display = 'none';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

// Dispatcher: standardowy vs custom-chart vs bar-view. Zwraca {canvas, label}
// (label = baza nazwy pliku). Marker `ch._barView` ustawiony w `createBarChartCard`.
// `opts.fontMul` — mnożnik fontów. Default 1.0; ścieżki druku ORAZ eksportu
// PNG (💾 pojedynczy, ZIP wszystkie) propagują tu wartość z `printFontMul`.
async function renderAnyHiRes(ch, p, custom, w, h, opts){
  opts = opts || {};
  const fm = (typeof opts.fontMul === 'number' && opts.fontMul > 0) ? opts.fontMul : 1.0;
  if (custom){
    const canvas = await renderHiResCustomChart(ch, custom, w, h, fm);
    return {canvas, label: custom.title || 'wykres_niestandardowy'};
  }
  if (ch && ch._barView){
    const canvas = await renderHiResBarChart(ch, p, w, h, fm);
    const tag = ({mean:'sr', max:'max', min:'min'})[barAggregate] || 'sr';
    return {canvas, label: `${p.name}__slupki_${tag}`};
  }
  const canvas = await renderHiResChart(ch, p, w, h, fm);
  return {canvas, label: p.name};
}

async function saveChart(ch, p, opts={}){
  const {w, h} = currentExportSize();
  const silent = !!opts.silent;
  const custom = opts.custom || null;
  // [2026-06-19] `fontMul` propagowany też do eksportu PNG (pojedynczy + ZIP).
  // Poprzednio działał tylko w ścieżce druku — co dawało wrażenie, że suwak
  // „nic nie robi" przy „Zapisz wszystkie".
  const fontMul = (typeof opts.fontMul === 'number' && opts.fontMul > 0)
                  ? opts.fontMul : currentPrintFontMul();
  if (!silent) showToast(`Renderowanie ${w}×${h} (fonty ×${fontMul})…`);
  try{
    const {canvas, label} = await renderAnyHiRes(ch, p, custom, w, h, {fontMul});
    const blob = await canvasToBlobAsync(canvas, 'image/png', 1.0);
    const fname = `${safeFilename(label)}__${safeFilename(exportSeriesLabel())}__${w}x${h}.png`;
    triggerDownload(blob, fname);
    if (!silent) showToast(`Zapisano: ${fname}`);
    return {fname, blob};
  } catch(e){
    console.error(e);
    if (!silent) showToast('Błąd zapisu: ' + e.message, 3500);
    throw e;
  }
}

// [2026-06-10/iter.6] „Zapisz wszystkie" → JEDEN plik .zip.
// Tło: po pierwszym programowym .click() na <a download> token user-gesture jest
// skonsumowany. Drugie i kolejne pobrania Chrome/Edge zostaje cicho zablokowane
// (a Firefox pyta o pozwolenie raz). 500 ms delay nie pomaga, bo Chrome 113+
// gating nie patrzy na czas. Bezpieczne rozwiązanie: spakować WSZYSTKIE PNG w
// JSZip i pobrać JEDEN plik = JEDEN gesture token = ZAWSZE działa.
async function saveAllCharts(){
  if (!chartMeta.length){ showToast('Brak wykresów do zapisu.'); return; }
  if (typeof JSZip === 'undefined'){
    showToast('JSZip nie załadowany (offline?) — zapisuję pojedynczo.', 3500);
    return saveAllChartsFallback();
  }
  const {w, h} = currentExportSize();
  const fontMul = currentPrintFontMul();
  const snapshot = chartMeta.slice();
  const n = snapshot.length;
  showToast(`Renderowanie ${n}× ${w}×${h} (fonty ×${fontMul}) → ZIP…`, 4000);
  const zip = new JSZip();
  let ok = 0;
  const ts = new Date();
  const stamp = ts.getFullYear() + String(ts.getMonth()+1).padStart(2,'0')
              + String(ts.getDate()).padStart(2,'0') + '_'
              + String(ts.getHours()).padStart(2,'0') + String(ts.getMinutes()).padStart(2,'0');
  for (let i = 0; i < n; i++){
    const {chart, param, custom} = snapshot[i];
    const label = custom ? (custom.title || 'wykres_niestandardowy') : param.name;
    showToast(`(${i+1}/${n}) ${label}…`, 1500);
    try {
      const {canvas} = await renderAnyHiRes(chart, param, custom, w, h, {fontMul});
      const blob = await canvasToBlobAsync(canvas, 'image/png', 1.0);
      const fname = `${String(i+1).padStart(2,'0')}__${safeFilename(label)}__${w}x${h}.png`;
      zip.file(fname, blob);
      ok++;
    } catch(e){ console.error('saveAll', label, e); }
  }
  if (!ok){ showToast('Nic nie udało się zrenderować.', 3500); return; }
  showToast('Pakowanie ZIP…', 2000);
  try{
    const zblob = await zip.generateAsync({type: 'blob', compression: 'DEFLATE',
                                           compressionOptions:{level:6}});
    const zname = `porownanie_paliw__${safeFilename(exportSeriesLabel())}__${stamp}.zip`;
    triggerDownload(zblob, zname);
    showToast(`Zapisano ZIP: ${zname} (${ok}/${n} plików, ${(zblob.size/1024/1024).toFixed(1)} MB)`, 4500);
  } catch(e){
    console.error(e);
    showToast('Błąd pakowania ZIP: ' + e.message, 3500);
  }
}

// Awaryjne (gdy JSZip nie wczytał się) — zapis pojedynczo z gap-em.
async function saveAllChartsFallback(){
  const {w, h} = currentExportSize();
  const fontMul = currentPrintFontMul();
  const snapshot = chartMeta.slice();
  const n = snapshot.length;
  let ok = 0;
  for (let i = 0; i < n; i++){
    const {chart, param, custom} = snapshot[i];
    const label = custom ? (custom.title || 'wykres_niestandardowy') : param.name;
    showToast(`(${i+1}/${n}) ${label}…`, 1500);
    try { await saveChart(chart, param, {silent: true, custom, fontMul}); ok++; }
    catch(e){ console.error('saveAllFallback', label, e); }
    await new Promise(r => setTimeout(r, 700));
  }
  showToast(`Zapisano ${ok}/${n} plików (kolejno).`, 3500);
}

// ---- Druk ---------------------------------------------------------------
// Renderujemy wykres do canvasu hi-res, robimy data-URL i osadzamy w nowym
// oknie z CSS @page (orientacja auto wg proporcji). Po onload → window.print().
function pageOrientationFor(w, h){
  // Poziomo, gdy szerokość większa od wysokości; pionowo gdy odwrotnie.
  // Próg 1.05 (mała histereza) — dokładnie kwadrat traktujemy jak portrait.
  return (w / h >= 1.05) ? 'landscape' : 'portrait';
}
async function printChart(ch, p, opts={}){
  const custom = opts.custom || null;
  const {w, h} = currentExportSize();
  const orient = pageOrientationFor(w, h);
  const fontMul = currentPrintFontMul();
  showToast(`Przygotowanie wydruku (${orient === 'landscape' ? 'poziomo' : 'pionowo'}, fonty ×${fontMul})…`);
  try{
    const {canvas, label} = await renderAnyHiRes(ch, p, custom, w, h, {fontMul});
    const dataUrl = canvas.toDataURL('image/png', 1.0);
    openPrintWindow([{title: label, unit: custom ? '' : p.unit, dataUrl, orient}]);
  } catch(e){
    console.error(e);
    showToast('Błąd drukowania: ' + e.message, 3500);
  }
}
async function printAllCharts(){
  if (!chartMeta.length){ showToast('Brak wykresów do druku.'); return; }
  const {w, h} = currentExportSize();
  const orient = pageOrientationFor(w, h);
  const fontMul = currentPrintFontMul();
  showToast(`Renderowanie ${chartMeta.length} wykresów do druku (fonty ×${fontMul})…`, 4000);
  const pages = [];
  for (const {chart, param, custom} of chartMeta){
    await new Promise(r => setTimeout(r, 30));
    try{
      const {canvas, label} = await renderAnyHiRes(chart, param, custom, w, h, {fontMul});
      pages.push({title: label, unit: custom ? '' : param.unit,
                  dataUrl: canvas.toDataURL('image/png', 1.0), orient});
    } catch(e){ console.error('print', (custom?custom.title:param.name), e); }
  }
  if (!pages.length){ showToast('Nic do druku.'); return; }
  openPrintWindow(pages);
}

// ============================================================
// ── Hi-res render wykresu CUSTOM (multi-Y) ────────────────────
// ============================================================
// Identyczny szkielet co renderHiResChart, ale używa custom-helperów (multi-osi Y)
// i meta-statystyki obejmują {seria × parametr} → ds._paramUnit decyduje o jednostce.
async function renderHiResCustomChart(ch, custom, w, h, fontMul){
  // `fontMul` — patrz uwaga w `renderHiResChart`.
  fontMul = (typeof fontMul === 'number' && fontMul > 0) ? fontMul : 1.0;
  const scale = Math.max(1, Math.min(2.5, w/1000)) * fontMul;
  const stage = document.getElementById('exportStage');
  const host = document.createElement('div');
  host.style.cssText = `width:${w}px;height:${h}px;background:#fff;padding:20px;box-sizing:border-box`;
  host.style.border = '2px solid #000';
  const title = document.createElement('div');
  title.style.cssText = `font-family:'FL Pismo Techniczne',monospace;font-size:${14*scale}px;`
                      + `font-weight:700;letter-spacing:.4px;color:#000;`
                      + `border-bottom:1px solid #000;padding:0 0 ${4*scale}px 0;margin-bottom:${6*scale}px;
                         display:flex;justify-content:space-between;align-items:baseline`;
  const ts = new Date();
  const dt = ts.getFullYear()+'-'+String(ts.getMonth()+1).padStart(2,'0')+'-'+String(ts.getDate()).padStart(2,'0')
           + ' ' + String(ts.getHours()).padStart(2,'0')+':'+String(ts.getMinutes()).padStart(2,'0');
  const srcLblHost = (custom.source === 'avl') ? 'AVL Indicom'
                   : (custom.source === 'gas') ? 'Analizator spalin'
                   : (custom.source === 'ham') ? 'Hamownia DimSport'
                   : 'MultiEcuScan';
  const fuelLbl = seriesShortLabel();
  const safeT = (custom.title || 'Wykres niestandardowy').replace(/[<>&]/g, c => ({'<':'&lt;','>':'&gt;','&':'&amp;'}[c]));
  title.innerHTML = `<span>${safeT}`
                  + (fuelLbl ? ` <span style="font-weight:400;color:#444;font-size:${11*scale}px">- ${fuelLbl}</span>` : '')
                  + `</span>`
                  + `<span style="font-size:${10*scale}px;font-weight:400;color:#444;font-family:'FL Pismo Techniczne Pochyle','FL Pismo Techniczne',monospace">${srcLblHost} · ${dt}</span>`;
  host.appendChild(title);

  // Datasety + osie (+ xParamObj dla trybu XY)
  const {datasets, ann, axes, xParamObj} = buildCustomDatasets(custom, scale);
  const nMeta = Math.max(1, datasets.length);
  const metaRowH = 14*scale;
  const metaH = Math.ceil(nMeta * metaRowH + 12*scale);

  // Anti-kolizja tytułu (lewo: tytuł, prawo: źródło+timestamp) — regresja § 2.22.
  const _mctx = document.createElement('canvas').getContext('2d');
  _mctx.font = `700 ${14*scale}px "FL Pismo Techniczne","DejaVu Sans Mono",monospace`;
  const _titleW = _mctx.measureText(custom.title || 'Wykres niestandardowy').width;
  _mctx.font = `400 ${10*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  const _twR = _mctx.measureText(`${srcLblHost} · ${dt}`).width;
  const _MIN_GAP = 18*scale;
  const _titleCollides = ((w - 22 - _twR) < (22 + _titleW + _MIN_GAP));
  const _extraTitleH = _titleCollides ? Math.ceil(14*scale) : 0;

  const cnv = document.createElement('canvas');
  cnv.width = w - 44;
  cnv.height = Math.max(120, h - 60 - metaH - _extraTitleH);
  cnv.style.cssText = `width:${cnv.width}px;height:${cnv.height}px;display:block`;
  host.appendChild(cnv);
  stage.appendChild(host);

  // Zachowaj aktualny zoom z wykresu ekranowego
  const xS = ch.scales.x;
  const xLo = xS.min, xHi = xS.max;
  const scaleOpts = customScaleOptions(custom, axes, scale, xParamObj);
  scaleOpts.x.min = xLo; scaleOpts.x.max = xHi;

  const newCh = new Chart(cnv.getContext('2d'), {
    type:'line',
    data:{datasets},
    options:{
      animation:false, parsing:false, normalized:true,
      responsive:false, maintainAspectRatio:false,
      devicePixelRatio: 1,
      scales: scaleOpts,
      plugins: customPluginOptions(ann, custom, scale, false, xParamObj)
    }
  });
  if (document.fonts && document.fonts.ready) {
    try { await document.fonts.ready; } catch(e){}
  }
  await new Promise(r => requestAnimationFrame(() => r()));
  newCh.update('none');

  // Złożenie do finalCanvas z ramką
  const finalCanvas = document.createElement('canvas');
  finalCanvas.width = w; finalCanvas.height = h;
  const fctx = finalCanvas.getContext('2d');
  fctx.fillStyle = '#fff'; fctx.fillRect(0,0,w,h);
  fctx.strokeStyle = '#000'; fctx.lineWidth = 2;
  fctx.strokeRect(1, 1, w-2, h-2);
  const padX = 22, padY = 22;
  fctx.fillStyle = '#000';
  fctx.font = `700 ${14*scale}px "FL Pismo Techniczne","DejaVu Sans Mono",monospace`;
  fctx.textBaseline = 'top';
  fctx.fillText(custom.title || 'Wykres niestandardowy', padX, padY);
  fctx.font = `400 ${10*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  const dtTxt = `${srcLblHost} · ${dt}`;
  const tw = fctx.measureText(dtTxt).width;
  // Pozycja prawego napisu — zależna od kolizji (regresja § 2.22).
  let titleBaseY;
  if (_titleCollides) {
    const secondY = padY + 14*scale + 4*scale;
    fctx.fillText(dtTxt, w - padX - tw, secondY);
    titleBaseY = secondY + 10*scale + 4*scale;
  } else {
    fctx.fillText(dtTxt, w - padX - tw, padY + 3);
    titleBaseY = padY + 14*scale + 4*scale;
  }
  fctx.beginPath(); fctx.moveTo(padX, titleBaseY); fctx.lineTo(w - padX, titleBaseY);
  fctx.lineWidth = 1; fctx.stroke();

  const cxOff = padX;
  const cyOff = titleBaseY + 6*scale;
  fctx.drawImage(cnv, cxOff, cyOff);

  // Meta: wiersz na każdy dataset, kolumny stałe — jak w standardowym.
  const metaY = cyOff + cnv.height + 6*scale;
  fctx.beginPath();
  fctx.setLineDash([4,3]);
  fctx.moveTo(padX, metaY); fctx.lineTo(w-padX, metaY); fctx.stroke();
  fctx.setLineDash([]);
  fctx.font = `400 ${10*scale}px "FL Pismo Techniczne","DejaVu Sans Mono",monospace`;

  let maxLabW = 0;
  for (const ds of datasets){
    const w1 = fctx.measureText(`${ds.label}:`).width;
    if (w1 > maxLabW) maxLabW = w1;
  }
  // Dla custom jednostka różni się per dataset → szerokość kolumny dla najdłuższej jednostki
  let maxUnit = '';
  for (const ds of datasets) if ((ds._paramUnit||'').length > maxUnit.length) maxUnit = ds._paramUnit;
  const numColW = fctx.measureText(`max -000,000 ${maxUnit}`).width + 18*scale;
  const swW    = 22*scale;
  const colGap = 14*scale;
  const xSwatch = padX;
  const xLabel  = xSwatch + swW + colGap;
  const xMean   = xLabel + maxLabW + colGap;
  const xColMin = xMean + numColW;
  const xColMax = xColMin + numColW;

  let cy = metaY + 6*scale;
  const lineH = metaRowH;
  for (const ds of datasets){
    const r = rangeOf(ds.data);
    const u = ds._paramUnit || '';
    fctx.strokeStyle = ds.borderColor; fctx.fillStyle = ds.borderColor;
    fctx.lineWidth = 2*scale;
    if (ds.borderDash && ds.borderDash.length){
      fctx.setLineDash(ds.borderDash.map(v => v*scale));
      fctx.beginPath();
      fctx.moveTo(xSwatch, cy+5*scale); fctx.lineTo(xSwatch + swW - 4*scale, cy+5*scale); fctx.stroke();
      fctx.setLineDash([]);
    } else {
      fctx.fillRect(xSwatch, cy+4*scale, swW - 4*scale, 2*scale);
    }
    fctx.fillStyle = '#000';
    fctx.fillText(`${ds.label}:`,                  xLabel, cy);
    fctx.fillText(`śr ${fmtNum(r.mean, 3)}`,       xMean,  cy);
    fctx.fillText(`min ${fmtNum(r.min, 3)}`,       xColMin, cy);
    fctx.fillText(`max ${fmtNum(r.max, 3)} ${u}`,  xColMax, cy);
    cy += lineH;
    if (cy > h - padY) break;
  }

  newCh.destroy();
  stage.removeChild(host);
  return finalCanvas;
}

// ============================================================
// ── Hi-res render wykresu SŁUPKOWEGO (paliwo × obciążenie) ───
// ============================================================
// Identyczny szkielet co renderHiResChart, ale z barami i bez zoom-state.
// Bar chart ma 5 datasetów (obciążenia) × 6 punktów (paliwa). Statystyki: dla
// każdego datasetu (obciążenia) — śr/min/max po 6 paliwach.
async function renderHiResBarChart(ch, p, w, h, fontMul){
  // `fontMul` — patrz uwaga w `renderHiResChart`.
  fontMul = (typeof fontMul === 'number' && fontMul > 0) ? fontMul : 1.0;
  const scale = Math.max(1, Math.min(2.5, w/1000)) * fontMul;
  const stage = document.getElementById('exportStage');
  const host = document.createElement('div');
  host.style.cssText = `width:${w}px;height:${h}px;background:#fff;padding:20px;box-sizing:border-box`;
  host.style.border = '2px solid #000';

  // Tytuł
  const title = document.createElement('div');
  title.style.cssText = `font-family:'FL Pismo Techniczne',monospace;font-size:${14*scale}px;`
                      + `font-weight:700;letter-spacing:.4px;color:#000;`
                      + `border-bottom:1px solid #000;padding:0 0 ${4*scale}px 0;margin-bottom:${6*scale}px;
                         display:flex;justify-content:space-between;align-items:baseline`;
  const ts = new Date();
  const dt = ts.getFullYear()+'-'+String(ts.getMonth()+1).padStart(2,'0')+'-'+String(ts.getDate()).padStart(2,'0')
           + ' ' + String(ts.getHours()).padStart(2,'0')+':'+String(ts.getMinutes()).padStart(2,'0');
  const srcLblHost = (p.source === 'avl') ? 'AVL Indicom'
                   : (p.source === 'gas') ? 'Analizator spalin'
                   : (p.source === 'ham') ? 'Hamownia DimSport'
                   : 'MultiEcuScan';
  const aggLbl = barAggLabel();
  // [unit] w Pochyle (font-family, NIE style:'italic')
  title.innerHTML = `<span>${p.name} <span style="font-family:'FL Pismo Techniczne Pochyle','FL Pismo Techniczne',monospace;font-weight:400">[${p.unit}]</span>`
                  + ` <span style="font-weight:400;color:#444;font-size:${11*scale}px">- słupki: paliwo × obciążenie · ${aggLbl}</span>`
                  + `</span>`
                  + `<span style="font-size:${10*scale}px;font-weight:400;color:#444;font-family:'FL Pismo Techniczne Pochyle','FL Pismo Techniczne',monospace">${srcLblHost} · ${dt}</span>`;
  host.appendChild(title);

  // Datasety
  const {labels, datasets} = buildBarDatasets(p, scale);
  const nMeta = datasets.length;
  const metaRowH = 14*scale;
  const metaH = Math.ceil(nMeta * metaRowH + 12*scale);

  // Anti-kolizja tytułu (lewo: name+unit+podtytuł, prawo: źródło+timestamp).
  // Mierzymy szerokości UPFRONT, by zarezerwować dodatkową wysokość w cnv,
  // gdy prawy bok nie zmieści się i trafi na 2. linię (regresja § 2.22).
  const _mctx = document.createElement('canvas').getContext('2d');
  _mctx.font = `700 ${14*scale}px "FL Pismo Techniczne","DejaVu Sans Mono",monospace`;
  const _nameW = _mctx.measureText(`${p.name}  `).width;
  _mctx.font = `700 ${14*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  const _unitW = _mctx.measureText(`[${p.unit}]  `).width;
  _mctx.font = `400 ${11*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  const _subW = _mctx.measureText(`- słupki: paliwo × obciążenie · ${aggLbl}`).width;
  _mctx.font = `400 ${10*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  const _twR = _mctx.measureText(`${srcLblHost} · ${dt}`).width;
  const _MIN_GAP = 18*scale;
  const _titleCollides = ((w - 22 - _twR) < (22 + _nameW + _unitW + _subW + _MIN_GAP));
  const _extraTitleH = _titleCollides ? Math.ceil(14*scale) : 0;

  const cnv = document.createElement('canvas');
  cnv.width = w - 44;
  cnv.height = Math.max(120, h - 60 - metaH - _extraTitleH);
  cnv.style.cssText = `width:${cnv.width}px;height:${cnv.height}px;display:block`;
  host.appendChild(cnv);
  stage.appendChild(host);

  const newCh = new Chart(cnv.getContext('2d'), {
    type: 'bar',
    data: { labels, datasets },
    options: {
      animation: false,
      responsive: false, maintainAspectRatio: false,
      devicePixelRatio: 1,
      scales: rtBarScaleOptions(p, scale),
      plugins: rtBarPluginOptions(p, scale)
    }
  });
  if (document.fonts && document.fonts.ready) {
    try { await document.fonts.ready; } catch(e){}
  }
  await new Promise(r => requestAnimationFrame(() => r()));
  newCh.update('none');

  // Złożenie do finalCanvas z ramką (analogicznie do renderHiResChart)
  const finalCanvas = document.createElement('canvas');
  finalCanvas.width = w; finalCanvas.height = h;
  const fctx = finalCanvas.getContext('2d');
  fctx.fillStyle = '#fff'; fctx.fillRect(0,0,w,h);
  fctx.strokeStyle = '#000'; fctx.lineWidth = 2;
  fctx.strokeRect(1, 1, w-2, h-2);

  const padX = 22, padY = 22;
  fctx.fillStyle = '#000';
  fctx.font = `700 ${14*scale}px "FL Pismo Techniczne","DejaVu Sans Mono",monospace`;
  fctx.textBaseline = 'top';
  const nameTxt = `${p.name}  `;
  fctx.fillText(nameTxt, padX, padY);
  const nameW = fctx.measureText(nameTxt).width;
  fctx.font = `700 ${14*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  const unitTxt = `[${p.unit}]  `;
  fctx.fillText(unitTxt, padX + nameW, padY);
  const unitW = fctx.measureText(unitTxt).width;
  // Podtytuł — typ widoku + agregat — kursywa (font Pochyle, NIE atrybut italic)
  fctx.font = `400 ${11*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  fctx.fillText(`- słupki: paliwo × obciążenie · ${aggLbl}`, padX + nameW + unitW, padY + 2*scale);
  // Prawy róg — źródło + timestamp. Jeśli wszedłby na podtytuł — 2. linia (regresja § 2.22).
  fctx.font = `400 ${10*scale}px "FL Pismo Techniczne Pochyle","FL Pismo Techniczne",monospace`;
  const dtTxt = `${srcLblHost} · ${dt}`;
  const tw = fctx.measureText(dtTxt).width;
  let titleBaseY;
  if (_titleCollides) {
    const secondY = padY + 14*scale + 4*scale;
    fctx.fillText(dtTxt, w - padX - tw, secondY);
    titleBaseY = secondY + 10*scale + 4*scale;
  } else {
    fctx.fillText(dtTxt, w - padX - tw, padY + 3);
    titleBaseY = padY + 14*scale + 4*scale;
  }
  fctx.beginPath(); fctx.moveTo(padX, titleBaseY); fctx.lineTo(w - padX, titleBaseY);
  fctx.lineWidth = 1; fctx.stroke();

  const cxOff = padX;
  const cyOff = titleBaseY + 6*scale;
  fctx.drawImage(cnv, cxOff, cyOff);

  // Meta: 5 wierszy (po jednym na obciążenie), kolumny stałe.
  const metaY = cyOff + cnv.height + 6*scale;
  fctx.beginPath();
  fctx.setLineDash([4,3]);
  fctx.moveTo(padX, metaY); fctx.lineTo(w-padX, metaY); fctx.stroke();
  fctx.setLineDash([]);
  fctx.font = `400 ${10*scale}px "FL Pismo Techniczne","DejaVu Sans Mono",monospace`;

  let maxLabW = 0;
  for (const ds of datasets){
    const w1 = fctx.measureText(`${ds.label}:`).width;
    if (w1 > maxLabW) maxLabW = w1;
  }
  const numColW = fctx.measureText(`max -000,000 ${p.unit}`).width + 18*scale;
  const swW    = 22*scale;
  const colGap = 14*scale;
  const xSwatch = padX;
  const xLabel  = xSwatch + swW + colGap;
  const xMean   = xLabel + maxLabW + colGap;
  const xColMin = xMean + numColW;
  const xColMax = xColMin + numColW;

  let cy = metaY + 6*scale;
  const lineH = metaRowH;
  for (const ds of datasets){
    const ys = ds.data.filter(v => v != null && isFinite(v));
    // Swatch — prostokąt z konturem (rysunek techniczny)
    fctx.fillStyle = ds.backgroundColor;
    fctx.fillRect(xSwatch, cy+2*scale, swW - 4*scale, 8*scale);
    fctx.strokeStyle = '#000'; fctx.lineWidth = 0.5*scale;
    fctx.strokeRect(xSwatch, cy+2*scale, swW - 4*scale, 8*scale);
    fctx.fillStyle = '#000';
    fctx.fillText(`${ds.label}:`, xLabel, cy);
    if (ys.length){
      const mn = Math.min(...ys), mx = Math.max(...ys);
      const mean = ys.reduce((s,v)=>s+v,0) / ys.length;
      fctx.fillText(`śr ${fmtNum(mean, 3)}`,            xMean,  cy);
      fctx.fillText(`min ${fmtNum(mn, 3)}`,             xColMin, cy);
      fctx.fillText(`max ${fmtNum(mx, 3)} ${p.unit}`,   xColMax, cy);
    } else {
      fctx.fillText('—', xMean, cy);
      fctx.fillText('—', xColMin, cy);
      fctx.fillText('— (brak danych)', xColMax, cy);
    }
    cy += lineH;
    if (cy > h - padY) break;
  }

  newCh.destroy();
  stage.removeChild(host);
  return finalCanvas;
}

function openPrintWindow(pages){
  // Wszystkie strony mają tę samą orientację (z aktualnego selecta proporcji).
  const orient = pages[0].orient;
  const win = window.open('', '_blank');
  if (!win){ showToast('Pop-up zablokowany — zezwól na okna pop-up.', 3500); return; }
  // Złożenie HTML — każdy wykres na osobnej stronie.
  const imgs = pages.map(pg => {
    const safeTitle = pg.title.replace(/[<>&"]/g, c => ({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;'}[c]));
    const safeUnit  = pg.unit.replace(/[<>&"]/g, c => ({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;'}[c]));
    return `<section class="page"><img src="${pg.dataUrl}" alt="${safeTitle}"></section>`;
  }).join('\n');
  const html = `<!DOCTYPE html><html lang="pl"><head>
<meta charset="utf-8"><title>Wydruk — Przystosowanie źródeł napędu do spalania paliw odnawialnych</title>
<style>
  @page { size: A4 ${orient}; margin: 8mm; }
  html, body { margin:0; padding:0; background:#fff; }
  body { font-family: sans-serif; }
  .page {
    width: 100%;
    height: 100vh;
    display: flex;
    align-items: center;
    justify-content: center;
    page-break-after: always;
    box-sizing: border-box;
  }
  .page:last-child { page-break-after: auto; }
  .page img {
    max-width: 100%;
    max-height: 100%;
    width: auto;
    height: auto;
    object-fit: contain;
    display: block;
  }
  @media screen {
    body { background:#444; padding:20px; }
    .page { background:#fff; height:auto; margin:0 auto 20px; padding:8mm;
            box-shadow:0 2px 10px rgba(0,0,0,.4); max-width:1200px; }
    .toolbar { position:sticky; top:0; background:#222; color:#fff;
               padding:8px 14px; margin:-20px -20px 20px;
               font-family:sans-serif; font-size:13px;
               display:flex; gap:10px; align-items:center; }
    .toolbar button { font-size:13px; padding:4px 12px; cursor:pointer; }
  }
  @media print { .toolbar { display:none !important; } body { padding:0; background:#fff; } .page { box-shadow:none; margin:0; padding:0; } }
</style>
</head><body>
<div class="toolbar">
  <span>Podgląd wydruku — ${pages.length} ${pages.length === 1 ? 'wykres' : 'wykresy/-ów'} · A4 ${orient === 'landscape' ? 'poziomo' : 'pionowo'}</span>
  <button onclick="window.print()">🖨️ Drukuj</button>
  <button onclick="window.close()">Zamknij</button>
</div>
${imgs}
<script>
  window.addEventListener('load', () => {
    // Krótki delay aby obrazy się rozłożyły, potem auto-print.
    setTimeout(() => { try { window.focus(); window.print(); } catch(e){} }, 300);
  });
<\/script>
</body></html>`;
  win.document.open();
  win.document.write(html);
  win.document.close();
}

renderSeriesList();
rebuild();
</script>
</body></html>
"""

html = (HTML
        .replace('__FONT_REG__',  FONT_REG)
        .replace('__FONT_POCH__', FONT_POCH)
        .replace('__PAYLOAD__',   json.dumps(payload, ensure_ascii=False)))

# ---------- Sanity-check'i regresji (lekcje 2.9 / 2.10 / 2.14) ----------
# § 2.9 / § 8.9 — kolizja `const xMin` w jednej funkcji JS:
n_xmin = html.count("const xMin")
n_xmax = html.count("const xMax")
assert n_xmin <= 6 and n_xmax <= 6, \
    f'Regresja § 2.9: duplikat const xMin/xMax (xmin={n_xmin}, xmax={n_xmax})'
# § 2.10 / § 8.11 — JSZip + ZIP zamiast N kolejnych pobrań:
assert 'jszip' in html.lower(),     'Brak <script JSZip>'
assert 'JSZip()' in html,           'Brak `new JSZip()`'
assert 'generateAsync' in html,     'Brak `zip.generateAsync`'
assert 'saveAllChartsFallback' in html, 'Brak fallback-u offline'
assert 'canvasToBlobAsync' in html,     'Brak Promise-wrapped toBlob'
# § 2.14 / § 8.14 — jednostki w Pochyle, NIGDY przez style:'italic'.
# Sprawdzamy CZYNNE użycie (klucz w obiekcie opcji Chart.js) — pomijamy komentarze
# z literalnym tekstem "style:'italic'" (np. opisem zakazu w komentarzu JS).
import re as _re
_italic_uses = [m.group(0) for m in
                _re.finditer(r"(?<!NIE jest ustawiany — inaczej Chart\.js doda syntetyczne).{0,40}\bstyle\s*:\s*['\"]italic['\"]", html)]
# Prostsze: zlicz wystąpienia w opcjach Chart.js (klucz `font:` … `style:`):
_n_chartjs_italic = len(_re.findall(r"font\s*:\s*\{[^}]*\bstyle\s*:\s*['\"]italic['\"][^}]*\}", html))
assert _n_chartjs_italic == 0, \
    f"Regresja § 2.14: znaleziono {_n_chartjs_italic} wystąpień font:{{...style:'italic'}} (Pochyle przez font-family)"
# § 2.15 — info o ZIP w legendzie (widoczna bez hovera):
assert 'jednego pliku .zip' in html or 'jednego pliku  .zip' in html, \
    'Regresja § 2.15: brak widocznej informacji o ZIP w legendzie u góry'
# § 2.16 — kolory custom-chart czarno-szare:
assert '#006400}' not in html.replace(' ', '') or html.count('#006400') <= 3, \
    'Regresja § 2.16: zbyt wiele zielonych akcentów (#006400) — custom-chart musi być czarno-szary'
# § 2.17 (NEW 2026-06-10) — widok słupkowy: toggle, agregat, funkcje, render hi-res.
# Bez tych haków poprzednie wersje pliku nie miały widoku słupkowego;
# regresja = brak któregoś z tych identyfikatorów.
assert 'id="barViewMode"'      in html, 'Regresja § 2.17: brak selecta trybu wykresów (off/with/only)'
assert 'value="off"'           in html, 'Regresja § 2.20: brak opcji „liniowy" (off) w trybie wykresów'
assert 'value="with"'          in html, 'Regresja § 2.20: brak opcji „liniowy + słupkowy" (with) w trybie wykresów'
assert 'value="only"'          in html, 'Regresja § 2.20: brak opcji „tylko słupkowy" (only) w trybie wykresów'
assert 'id="barAggregate"'     in html, 'Regresja § 2.17: brak selecta agregatu (śr/maks/min)'
assert 'createBarChartCard'    in html, 'Regresja § 2.17: brak funkcji createBarChartCard'
assert 'renderHiResBarChart'   in html, 'Regresja § 2.17: brak hi-res rendera słupkowego'
assert 'buildBarDatasets'      in html, 'Regresja § 2.17: brak buildBarDatasets'
assert 'barViewHidden'         in html, 'Regresja § 2.17: brak per-param hide (×)'
assert 'lineHidden()'          in html, 'Regresja § 2.20: brak helpera lineHidden() (tryb „tylko słupkowy")'
assert 'barShown()'            in html, 'Regresja § 2.20: brak helpera barShown()'
assert 'STORAGE_KEY = \'porownanie_paliw_state_v10\'' in html, \
    'Regresja § 2.21: STORAGE_KEY nie podbity do v10 (persystencja `printFontMul`)'

# § 2.21 (NEW 2026-06-19) — mnożnik fontów dla druku ORAZ eksportu PNG (input + persyst + propagacja do renderHiRes*).
# Bez tego druk PNG-a na A4 ma fonty radykalnie zmniejszone (object-fit: contain).
# § 2.21+ (2026-06-19 wieczór) — mnożnik propagowany RÓWNIEŻ do `saveChart()` i
# `saveAllCharts()` / `…Fallback()`, żeby ZIP też miał powiększone fonty.
assert 'id="printFontMul"'        in html, 'Regresja § 2.21: brak inputu `printFontMul` w pasku eksportu'
assert 'currentPrintFontMul'      in html, 'Regresja § 2.21: brak helpera currentPrintFontMul()'
assert 'fontMul'                  in html, 'Regresja § 2.21: brak propagacji `fontMul` w pipeline druku'
assert 'opts.fontMul'             in html, 'Regresja § 2.21: brak `opts.fontMul` w renderAnyHiRes'
assert 'Mnożnik fontów (druk + eksport)' in html, 'Regresja § 2.21: brak etykiety „Mnożnik fontów (druk + eksport)"'
# saveChart / saveAllCharts MUSZĄ wołać currentPrintFontMul() i przekazywać `{fontMul}`
# do renderAnyHiRes. Wycinamy substring między nagłówkiem saveChart a saveAllCharts.
_save_chart_block = html.split('async function saveChart(ch, p, opts={})', 1)[1].split('async function saveAllCharts(', 1)[0]
assert 'currentPrintFontMul()'    in _save_chart_block, 'Regresja § 2.21+: saveChart() nie pobiera currentPrintFontMul()'
assert '{fontMul}'                in _save_chart_block, 'Regresja § 2.21+: saveChart() nie przekazuje `{fontMul}` do renderAnyHiRes'
_save_all_block = html.split('async function saveAllCharts(', 1)[1].split('async function saveAllChartsFallback(', 1)[0]
assert 'currentPrintFontMul()'    in _save_all_block, 'Regresja § 2.21+: saveAllCharts() nie pobiera currentPrintFontMul()'
assert '{fontMul}'                in _save_all_block, 'Regresja § 2.21+: saveAllCharts() nie przekazuje `{fontMul}` do renderAnyHiRes'

# § 2.19 (NEW 2026-06-19) — czwarte źródło 'ham' (hamownia DimSport, oś X = nr próby)
assert 'Hamownia DimSport' in html,                          'Regresja § 2.19: brak etykiety źródła Hamownia DimSport'
assert "source === 'ham'"  in html,                          'Regresja § 2.19: brak gałęzi source==="ham" w JS'
assert 'ham_proba'         in html,                          'Regresja § 2.19: brak ham_proba w payloadzie/dostępie do danych'
assert 'ham_params'        in html,                          'Regresja § 2.19: brak ham_params w payloadzie/dostępie do danych'
assert 'value="ham"'       in html,                          'Regresja § 2.19: brak radio Hamownia w edytorze custom-chartu'
# Lista paliw zamiast liter serii w „(brak: …)":
assert "fuels.push(g)"     in html,                          'Regresja § 2.19: missingIn() musi zwracać nazwy paliw (dedup), nie litery'

# § 2.18 (NEW 2026-06-18) — dropdown metod wygładzania AVL: 3 metody (MA / median / Savitzky-Golay)
assert 'id="avlSmoothMethod"' in html, 'Regresja § 2.18: brak selecta metody wygładzania'
assert 'smoothMedian'         in html, 'Regresja § 2.18: brak funkcji smoothMedian'
assert 'smoothSavGol'         in html, 'Regresja § 2.18: brak funkcji smoothSavGol'
assert 'id="avlSmoothK"'      in html, 'Regresja § 2.18: brak inputu rzędu Savitzky-Golay'
assert 'avlSavgolBox'         in html, 'Regresja § 2.18: brak kontenera rzędu k (toggle widoczności)'

# § 2.22 (NEW 2026-06-19) — anti-kolizja tytułu w eksportowanych PNG-ach.
# Wcześniej dla parametrów hamowni („Temperatura powietrza (Hamownia)" itp.) prawy
# napis „Hamownia DimSport · timestamp" zachodził na podtytuł „- słupki: paliwo ×
# obciążenie · średnia". Fix: upfront pomiar szerokości w 3 funkcjach renderujących
# (line / custom / bar) → flaga `_titleCollides` → 2. linia + rezerwacja `_extraTitleH`
# w cnv.height (żeby chart się nie obciął na dole).
assert html.count('_titleCollides') >= 6, \
    'Regresja § 2.22: brak flagi _titleCollides w 3 funkcjach renderujących (line/custom/bar)'
assert html.count('_extraTitleH') >= 6, \
    'Regresja § 2.22: brak rezerwacji _extraTitleH w cnv.height (3 funkcje renderujące)'
assert 'h - 60 - metaH - _extraTitleH' in html, \
    'Regresja § 2.22: _extraTitleH NIE odejmowane od cnv.height — chart obetnie się na dole'

out_html = os.path.join(os.path.dirname(__file__), 'porownanie_paliw.html')
open(out_html, 'w', encoding='utf-8').write(html)
print(f'\nHTML: {out_html}  ({os.path.getsize(out_html)/1024:.0f} kB)')
print(f'Sanity OK: const-collisions (§ 2.9), JSZip (§ 2.10/§ 2.11), no italic on Pochyle (§ 2.14), ZIP info (§ 2.15), custom mono (§ 2.16), bar-view (§ 2.17), smoothing-methods (§ 2.18), ham-source (§ 2.19), title-anti-collision (§ 2.22)')
