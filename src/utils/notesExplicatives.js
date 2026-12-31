// Lecture des Notes explicatives du SH intégrées à l'application (public/nesh/XX.json,
// générés par scripts/extraire_notes_explicatives.py) pour la recherche IA.

const MAX_POSITIONS = 5;
const MAX_CHARS_POSITION = 5000;
const MAX_CHARS_GENERAL = 1500;
const MAX_CHARS_LEGAL_CHAPITRE = 18000; // en pratique : jamais coupées, une seule ligne manquante peut fausser le classement
const MAX_CHARS_LEGAL_SECTION = 6000;
const MAX_CHARS_TOTAL = 75000; // limite la taille (et le coût) de la demande envoyée à l'IA

const cache = {};
const loadChapter = async (ch) => {
  if (!cache[ch]) {
    const res = await fetch(`/nesh/${ch}.json`);
    if (!res.ok) throw new Error(`nesh ${ch}: ${res.status}`);
    cache[ch] = await res.json();
  }
  return cache[ch];
};

const normalize = (s) => String(s).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

// Raccourcit un texte trop long : garde le début, puis les exclusions et les
// paragraphes qui parlent du produit, dans l'ordre d'origine.
export const condense = (text, query, max) => {
  if (text.length <= max) return text;
  const words = [...new Set(normalize(query).split(/[^a-z0-9]+/).filter(w => w.length > 3))].map(w => w.slice(0, 7));
  const paras = text.split('\n').map((p, i) => {
    const n = normalize(p);
    const score = (i < 6 ? 100 - i : 0)
      + (/exclu|ne compren|ne couvre|ne sont pas|releve/.test(n) ? 5 : 0)
      + (/on considere|on entend|sont considere|\d (millimetres|mm|cm|kg|%)/.test(n) ? 4 : 0) // définitions et seuils
      + words.filter(w => n.includes(w)).length * 8;
    return { p, i, score };
  });
  const kept = new Set();
  let size = 0;
  for (const x of [...paras].sort((a, b) => b.score - a.score || a.i - b.i)) {
    if (size + x.p.length + 6 > max) continue;
    kept.add(x.i); size += x.p.length + 6;
  }
  let out = '', prev = -1;
  paras.forEach(({ p, i }) => {
    if (!kept.has(i)) return;
    out += (i > prev + 1 ? '[…]\n' : '') + p + '\n';
    prev = i;
  });
  return out.trim();
};

// Positions à 4 chiffres trouvées dans la réponse de l'IA (JSON {"positions": [...]})
export const parsePositions = (text) => {
  const list = String(text || '').match(/\[[^\]]*\]/);
  const found = (list ? list[0] : '').match(/\d{2}\.?\d{2}/g) || [];
  return [...new Set(found.map(p => p.replace('.', '')))].slice(0, MAX_POSITIONS);
};

// Renvoie { texte, lues, absentes } : notes légales, notes explicatives et lignes du tarif
// des positions demandées. « lues » ne compte que les notes explicatives (NESH).
export const readNotesExplicatives = async (positions, query) => {
  const lues = [], absentes = [], blocs = [], vus = new Set();
  let total = 0;
  for (const pos of positions) {
    const ch = pos.slice(0, 2);
    const num = `${ch}.${pos.slice(2)}`;
    try {
      const d = await loadChapter(ch);
      const nesh = d.positions?.[pos], tarif = d.tarif?.[pos];
      if (!nesh && !tarif) { absentes.push(pos); continue; }
      const parts = [];
      if (d.legales_section && !vus.has(`S${d.section}`)) parts.push(`[NOTES LÉGALES de la Section ${d.section}, extraits]\n${condense(d.legales_section, query, MAX_CHARS_LEGAL_SECTION)}`);
      if (d.legales_chapitre && !vus.has(ch)) parts.push(`[NOTES LÉGALES du Chapitre ${ch}, extraits]\n${condense(d.legales_chapitre, query, MAX_CHARS_LEGAL_CHAPITRE)}`);
      if (d.general && !vus.has(ch)) parts.push(`[Chapitre ${ch} – Considérations générales des notes explicatives, extraits]\n${condense(d.general, query, MAX_CHARS_GENERAL)}`);
      if (tarif) parts.push(`[TARIF CEMAC SH 2022 – n° ${num}]\n${tarif}`);
      if (nesh) parts.push(`[NESH du n° ${num} – état au ${d.etat}]\n${condense(nesh, query, MAX_CHARS_POSITION)}`);
      const bloc = parts.join('\n\n');
      if (total + bloc.length > MAX_CHARS_TOTAL) { absentes.push(pos); continue; }
      vus.add(ch); vus.add(`S${d.section}`);
      total += bloc.length;
      blocs.push(bloc);
      (nesh ? lues : absentes).push(pos);
    } catch (e) {
      console.warn('Note explicative illisible :', pos, e.message);
      absentes.push(pos);
    }
  }
  return { texte: blocs.join('\n\n'), lues, absentes };
};
