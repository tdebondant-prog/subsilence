/**
 * Subsilence · Vide tes poches : réception des scores dans ce Google Sheet.
 * Installation : voir README.md (Extensions > Apps Script, coller ce code, Déployer > Application Web, accès « Tout le monde »).
 */
const SHEET = 'Scores';
const HEAD = ['Date', 'Pseudo', 'Instagram', 'Score', 'Code gagnant', 'Durée (s)', 'Distance', 'Bâtons', 'Bande', 'Suspect'];

function sheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(SHEET);
  if (!sh) { sh = ss.insertSheet(SHEET); sh.appendRow(HEAD); sh.setFrozenRows(1); }
  return sh;
}
function json_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
function clean_(v, n) {
  let s = String(v == null ? '' : v).replace(/[\u0000-\u001f<>]/g, '').trim().slice(0, n);
  if (/^[=+\-]/.test(s)) s = "'" + s; // pas de formule injectée dans la feuille
  return s;
}
function rows_(sh) { const n = sh.getLastRow(); return n < 2 ? [] : sh.getRange(2, 1, n - 1, HEAD.length).getValues(); }
function best_(sh) {
  const best = {};
  rows_(sh).forEach(r => {
    if (r[9]) return; // scores suspects exclus du classement public
    const k = String(r[1]).toLowerCase(), sc = Number(r[3]) || 0;
    if (!best[k] || sc > best[k].score) best[k] = { name: String(r[1]).replace(/^'/, ''), score: sc };
  });
  return Object.keys(best).map(k => best[k]).sort((a, b) => b.score - a.score);
}

function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const d = JSON.parse(e.postData.contents);
    const name = clean_(d.name, 16), insta = clean_(d.insta, 31), code = clean_(d.code, 8), crew = clean_(d.crew, 80);
    const score = Math.floor(Number(d.score)), dur = Number(d.dur), dist = Number(d.dist) || 0, sticks = Math.floor(Number(d.sticks) || 0);
    if (!name || !isFinite(score) || score < 0 || !isFinite(dur) || dur <= 0) return json_({ ok: false, error: 'invalid' });
    const suspect = score > dur * 260 + 300 || dur > 3600 ? 'oui' : '';
    const sh = sheet_();
    sh.appendRow([new Date(), name, insta, score, code, Math.round(dur), Math.round(dist), sticks, crew, suspect]);
    const rank = suspect ? null : best_(sh).filter(b => b.score > score).length + 1;
    return json_({ ok: true, rank: rank });
  } catch (err) {
    return json_({ ok: false, error: 'server' });
  } finally {
    lock.releaseLock();
  }
}

function doGet(e) {
  const n = Math.max(1, Math.min(20, Number(e && e.parameter && e.parameter.top) || 10));
  return json_({ top: best_(sheet_()).slice(0, n) });
}
