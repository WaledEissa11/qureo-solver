// button_proof.js — بيشغّل دوال الزرار الحقيقية من static/js/app.js
// مع stubs للشبكة والـDOM، ويتأكد إن الورقة الممنوعة مابتخرجش.
const fs = require('fs');
const path = process.argv[2];
const src = fs.readFileSync(path, 'utf8').split('\n');

const want = [
  'var GATE_BLOCKED_MSG=',
  'async function _serverPDF(',
  'async function dlPDF(',
  'async function dlPDFFromTask(',
  'function dlPDFFrom(',
  'function _fetchWithTimeout(',
  'function _pdfName(',
];
const picked = [];
for (const prefix of want) {
  const line = src.find(l => l.startsWith(prefix));
  if (!line) { console.error('MISSING from app.js: ' + prefix); process.exit(2); }
  picked.push(line);
}

function makeSandbox(response) {
  const log = { toasts: [], pdfs: [], saves: 0, fetches: 0 };
  const sandbox = {
    rData: { subject: 'اللغة العربية' },
    activeId: 'task-1',
    console,
    setTimeout, clearTimeout, AbortController,
    URL: { createObjectURL: () => 'blob:x', revokeObjectURL: () => {} },
    document: {
      createElement: () => ({ click() {}, remove() {}, style: {}, set href(v) {}, set download(v) {} }),
      body: { appendChild() {} },
    },
    $: () => ({ save() { log.pdfs.push('html2pdf'); } }),
    html2pdf: () => {
      const chain = {
        set() { return chain; },
        from() { log.pdfs.push('html2pdf'); return chain; },
        save() { log.pdfs.push('html2pdf'); },
      };
      return chain;
    },
    fetch: async (url) => {
      log.fetches++;
      return response(url);
    },
    _saveBlob: () => { log.saves++; },
    toast: (msg, type) => { log.toasts.push([msg, type]); },
  };
  const code = picked.join('\n') + '\nreturn {dlPDF, dlPDFFromTask, _serverPDF, GATE_BLOCKED_MSG};';
  const api = new Function(...Object.keys(sandbox), code)(...Object.values(sandbox));
  return { api, log };
}

const GATE_MSG = 'الملف لسه بيتجهز، جرّب تاني بعد شوية.';

async function run(name, response, call) {
  const { api, log } = makeSandbox(response);
  await call(api);
  return { name, log };
}

(async () => {
  const blocked = () => ({ ok: false, status: 503, blob: async () => new Blob([]) });
  const serverError = () => ({ ok: false, status: 500, blob: async () => new Blob([]) });
  const good = () => ({ ok: true, status: 200, blob: async () => new Blob(['x'.repeat(1200)]) });

  const cases = [];
  cases.push(await run('dlPDF, gate blocked', blocked, a => a.dlPDF()));
  cases.push(await run('dlPDFFromTask, gate blocked', blocked, a => a.dlPDFFromTask('task-1')));
  cases.push(await run('dlPDF, server 500', serverError, a => a.dlPDF()));
  cases.push(await run('dlPDFFromTask, server 500', serverError, a => a.dlPDFFromTask('task-1')));
  cases.push(await run('dlPDF, paper ready', good, a => a.dlPDF()));
  cases.push(await run('dlPDFFromTask, paper ready', good, a => a.dlPDFFromTask('task-1')));

  let failures = 0;
  for (const { name, log } of cases) {
    const fallbacks = log.pdfs.length;
    const toast = log.toasts.map(t => t[0]).join(' | ');
    console.log(`${name.padEnd(34)} html2pdf=${fallbacks} saves=${log.saves} toast="${toast}"`);
    const isBlocked = name.includes('blocked');
    const isReady = name.includes('ready');
    if (isBlocked && fallbacks !== 0) { console.log('  FAIL: blocked paper fell back to html2pdf'); failures++; }
    if (isBlocked && !toast.includes(GATE_MSG)) { console.log('  FAIL: no neutral message shown'); failures++; }
    if (isReady && fallbacks !== 0) { console.log('  FAIL: ready paper used the fallback'); failures++; }
    if (isReady && log.saves !== 1) { console.log('  FAIL: ready paper was not saved'); failures++; }
    if (name.includes('500') && fallbacks === 0) { console.log('  FAIL: a real network failure no longer falls back'); failures++; }
  }
  console.log(failures === 0 ? '\nALL BUTTON CASES OK' : `\n${failures} FAILURES`);
  process.exit(failures === 0 ? 0 : 1);
})();
