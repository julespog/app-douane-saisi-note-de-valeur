#!/usr/bin/env python3
"""Extrait le texte des Notes explicatives (PDF) vers public/nesh/XX.json, lu par la recherche IA.
A relancer si les PDF changent :  python3 scripts/extraire_notes_explicatives.py   (necessite pdftotext)
Format : {"etat", "general", "positions": {"7214": "note explicative"}, "section", "legales_section",
          "legales_chapitre", "tarif": {"7214": "lignes du tarif CEMAC SH 2022 avec le droit de douane"}}
Notes legales : scripts/donnees/notes_legales_sh2022.json. Tarif : feuille "TARIF CEMAC SH 2022" (necessite openpyxl).
Les parties propres a la Suisse (les PDF viennent des douanes suisses) sont retirees."""
import json, pathlib, re, subprocess
R = pathlib.Path(__file__).resolve().parent.parent / 'public'
SRC = R / 'DOCUMENTATION S DOUANE' / 'NOTE EXPLICATIVE systeme harmonise 2022'
OUT = R / 'nesh'; OUT.mkdir(exist_ok=True)
LEG = json.loads((R.parent / 'scripts' / 'donnees' / 'notes_legales_sh2022.json').read_text(encoding='utf8'))

def lire_tarif():
    import openpyxl
    f = next((R / 'DOCUMENTATION S DOUANE' / 'Tarif des Droits et Taxes 2022').glob('*.xlsx'))
    t, pos = {}, ''
    for r in openpyxl.load_workbook(f, read_only=True)['TARIF CEMAC SH 2022'].iter_rows(min_row=2, values_only=True):
        p, code, sp, lib, dd = r[:5]
        lib = re.sub(r'\s+', ' ', str(lib or '')).strip()
        if p and re.fullmatch(r'\d{2}\.\d{2}', str(p).strip()):
            pos = str(p).strip().replace('.', ''); t[pos] = [f'{p} {lib}']
            if not code: continue
            lib = '(position entière)'
        if code and re.fullmatch(r'\d{4}\.\d{2}', str(code).strip()):
            k = str(code).strip()[:4]
            taux = f'{round(float(dd) * 100, 2):g} %' if isinstance(dd, (int, float)) else 'non indiqué'
            t.setdefault(k, []).append(f"{str(code).strip()}.{str(sp if sp is not None else '00').zfill(2)} {lib} | DD {taux}")
        elif pos and lib and not code: t[pos].append(lib)
    return {k: '\n'.join(v) for k, v in t.items()}
TARIF = lire_tarif()

def ecrire(ch, d):
    c = LEG['chapitres'][ch]
    d['section'] = c['section']
    d['legales_section'] = LEG['sections'].get(c['section'], '')
    d['legales_chapitre'] = c['notes']
    d['tarif'] = {k: v for k, v in TARIF.items() if k[:2] == ch}
    (OUT / f'{ch}.json').write_text(json.dumps(d, ensure_ascii=False, separators=(',', ':')), encoding='utf8')

def propre(lignes):
    paras, cur = [], []
    for l in lignes + ['']:
        t = re.sub(r'\s+', ' ', l).strip()
        if t:
            if cur and re.match(r'^(\d{1,2}\)|[a-zA-Z]\)|[IVX]+[.)]|-|[A-Z]\.)\s', t): paras.append(cur); cur = []
            cur.append(t)
        elif cur: paras.append(cur); cur = []
    out = []
    for p in paras:
        s = p[0]
        for t in p[1:]:
            s = s[:-1] + t if re.search(r'[a-zà-ÿ]-$', s) and re.match(r'[a-zà-ÿ]', t) else s + ' ' + t
        out.append(re.sub(r'\bn ?o(s?) (?=\d{4})', r'n°\1 ', s))
    return '\n'.join(out)

faits = set()
for f in sorted(SRC.glob('[0-9][0-9]_*.pdf')):
    if re.search(r' \(\d+\)\.pdf$', f.name): continue
    ch = f.name[:2]
    txt = subprocess.run(['pdftotext', '-layout', str(f), '-'], capture_output=True, check=True).stdout.decode('utf8')
    etats = re.findall(r'\(\s*[ÉE]tat\s*:\s*([\d.]+)\s*\)', txt)
    blocs, cle, suisse = {'general': []}, 'general', False
    for l in txt.replace('\f', '\n').split('\n'):
        t = l.strip()
        if re.search(r'\d+/\d+\s*\(\s*[ÉE]tat', t) or re.fullmatch(r'\d+/\d+', t): continue
        if re.fullmatch(r'\d{2}(\d{2})?([/ ,-]+\d{4})*', t) and len(l) - len(l.lstrip()) > 40: continue
        if re.fullmatch(r"(Notes? explicatives? suisses?|Dispositions particulières)\s*:?", t, re.I): suisse = True; continue
        m = re.match(r'^\s{0,6}(\d{2})\.?(\d{2})\.\s+(\S.*)', l)
        if m and m[1] == ch:
            k = m[1] + m[2]
            if k in blocs and k != cle and suisse: pass
            elif k not in blocs: cle, suisse = k, False; blocs[k] = []
        if not suisse: blocs[cle].append(l)
    d = {'etat': etats[-1] if etats else '', 'general': propre(blocs.pop('general')),
         'positions': {k: propre(v) for k, v in blocs.items()}}
    ecrire(ch, d)
    faits.add(ch)
# Chapitres sans PDF de notes explicatives (ex. 96) : notes legales et tarif seulement
for ch in LEG['chapitres']:
    if ch not in faits: ecrire(ch, {'etat': '', 'general': '', 'positions': {}})
