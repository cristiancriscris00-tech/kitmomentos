// KitMomentos dentro de Kitora: biblioteca buscable de tus vídeos. Habla con su motor local con la clave de Kitora.
(function () {
  'use strict';
  const inKitora = !!window.kitora && window.parent !== window;
  let lang = (inKitora && window.kitora.lang) || localStorage.getItem('kitmomentos.lang') || 'es';
  const S = {
    es: { free: 'Gratis', sub: 'Todos tus vídeos, buscables. En tu ordenador, sin límites.', addFolder: '📁 Añadir carpeta', addFiles: 'Añadir archivos',
      dropHint: 'o suelta aquí vídeos y audios', slowTitle: 'Indexando en segundo plano.', slowText: 'Con muchos vídeos puede tardar horas en un ordenador normal. Puedes seguir usando Kitora o cerrarlo: al abrirlo continúa donde se quedó.',
      pause: 'Pausar', resume: 'Reanudar', retry: 'Reintentar fallos', tabSearch: 'Buscar frases', tabTopic: 'Tema en varios vídeos', tabLib: 'Biblioteca',
      searchPh: 'Escribe lo que dijiste… (entre comillas, frase exacta)', topicPh: 'Un tema, por ejemplo: la OTAN', topicGo: 'Reunir lo que dije',
      topicHint: 'Reúne en orden cronológico todo lo que dijiste de un tema, con vídeo y minuto. Si tienes una IA local conectada, además marca declaraciones que se contradicen. Todas las frases son literales de tus vídeos.',
      noHits: 'No hay resultados todavía. Si aún se está indexando, vuelve a buscar luego.', empty: 'Añade una carpeta de vídeos para empezar.',
      sendTo: 'Enviar a…', folder: '📂 Carpeta', srt: 'Guardar SRT', txt: 'Guardar TXT', saved: 'Guardado en ', remove: 'Quitar de la biblioteca', contradiction: 'Posible contradicción',
      added: n => `${n} archivo(s) nuevos en cola`, noneFound: 'No hay vídeos ni audios ahí.', now: n => `Transcribiendo: ${n}`, left: n => `${n} en cola`,
      pending: 'En cola', working: 'Transcribiendo', done: 'Listo', error: 'Error', chapters: 'Capítulos', summary: 'Ideas clave', open: 'Ver', timeline: 'Cronología', thisOnly: 'Solo en este vídeo' },
    en: { free: 'Free', sub: 'All your videos, searchable. On your computer, no limits.', addFolder: '📁 Add folder', addFiles: 'Add files',
      dropHint: 'or drop videos and audio here', slowTitle: 'Indexing in the background.', slowText: 'With many videos it can take hours on a normal computer. You can keep using Kitora or close it: it picks up where it left off.',
      pause: 'Pause', resume: 'Resume', retry: 'Retry failures', tabSearch: 'Search phrases', tabTopic: 'Topic across videos', tabLib: 'Library',
      searchPh: 'Type what you said… (in quotes, exact phrase)', topicPh: 'A topic, for example: NATO', topicGo: 'Gather what I said',
      topicHint: 'Gathers everything you said about a topic in chronological order, with video and minute. With a local AI connected it also flags statements that contradict each other. Every quote is literal from your videos.',
      noHits: 'No results yet. If indexing is still running, search again later.', empty: 'Add a folder of videos to start.',
      sendTo: 'Send to…', folder: '📂 Folder', srt: 'Save SRT', txt: 'Save TXT', saved: 'Saved to ', remove: 'Remove from library', contradiction: 'Possible contradiction',
      added: n => `${n} new file(s) queued`, noneFound: 'No videos or audio there.', now: n => `Transcribing: ${n}`, left: n => `${n} queued`,
      pending: 'Queued', working: 'Transcribing', done: 'Done', error: 'Error', chapters: 'Chapters', summary: 'Key ideas', open: 'View', timeline: 'Timeline', thisOnly: 'This video only' }
  };
  const t = k => S[lang][k];
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const clock = s => { s = Math.floor(s); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(s % 60).padStart(2, '0'); };
  const msg = e => { const m = String(e && e.message || e || ''); const p = m.split('|'); return lang === 'en' && p[1] ? p[1] : p[0]; };

  let info = null;
  async function api(path, opts = {}) {
    if (!info) info = await window.__TAURI_INTERNALS__.invoke('engine_info');
    const r = await fetch(`http://127.0.0.1:${info.port}${path}`, { ...opts, headers: { 'Content-Type': 'application/json', 'X-Kitmomentos-Token': info.token } });
    const ct = r.headers.get('content-type') || '';
    const body = ct.includes('json') ? await r.json() : await r.text();
    if (!r.ok) throw new Error(body.detail || 'Error');
    return body;
  }
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b || {}) });
  const invoke = (c, a) => window.__TAURI_INTERNALS__.invoke(c, a);
  const toast = m => { const d = document.createElement('div'); d.textContent = m; d.style.cssText = 'position:fixed;bottom:16px;left:50%;transform:translateX(-50%);background:var(--kt-card-2);border:1px solid var(--kt-cyan);padding:8px 16px;border-radius:10px;z-index:9'; document.body.appendChild(d); setTimeout(() => d.remove(), 3500); };

  function applyLang() {
    document.documentElement.lang = lang;
    document.querySelectorAll('[data-i]').forEach(n => { n.textContent = t(n.dataset.i); });
    document.querySelectorAll('[data-ph]').forEach(n => { n.placeholder = t(n.dataset.ph); });
    $('lang').textContent = lang === 'es' ? 'EN' : 'ES';
    refresh();
  }

  async function addPaths(paths) {
    if (!paths || !paths.length) return;
    try { const r = await post('/add', { paths }); toast(t('added')(r.added + r.changed)); refresh(); } catch (e) { toast(msg(e)); }
  }
  async function pick(directory) {
    const sel = await invoke('plugin:dialog|open', { options: { directory, multiple: true, filters: directory ? undefined : [{ name: 'Media', extensions: ['mp4', 'mov', 'mkv', 'avi', 'webm', 'm4v', 'mp3', 'wav', 'm4a', 'flac', 'ogg', 'opus'] }] } });
    addPaths(Array.isArray(sel) ? sel : sel ? [sel] : []);
  }

  // ---- estado y «mientras esperas»
  let lastJob = 0;
  async function refresh() {
    let lib; try { lib = await api('/library'); } catch { return; }
    const st = lib.stats, total = st.pending + st.working + st.done + st.error;
    $('slow').hidden = !(st.pending || st.working || st.error);
    $('pause').textContent = lib.paused ? t('resume') : t('pause');
    $('retry').hidden = !st.error;
    $('bar').style.width = total ? Math.round(100 * (st.done + (lib.current ? (lib.media.find(m => m.id === lib.current.id) || {}).progress || 0 : 0)) / total) + '%' : '0';
    $('now').textContent = (lib.current ? t('now')(lib.current.name) + ' · ' : '') + t('left')(st.pending);
    $('live').textContent = (lib.live || []).slice(-1)[0] || '';
    if (inKitora) {
      const busy = !!(st.pending || st.working), was = refresh.busy;
      refresh.busy = busy;
      // solo mientras trabaja (y un último «listo»): así no se manda nada cuando está parado
      if (busy || was) {
        try { window.kitora.activity({ job: 'km-index', state: busy ? 'run' : 'done', progress: busy && total ? st.done / total : 1, label: 'KitMomentos', lines: (lib.live || []).slice(-3), items: [] }); } catch { /* Kitora antiguo */ }
      }
    }
    renderLib(lib.media);
    if (!total) $('results').innerHTML = `<p class="empty">${t('empty')}</p>`;
  }

  function renderLib(media) {
    if (!media.length) { $('libList').innerHTML = `<p class="empty">${t('empty')}</p>`; return; }
    $('libList').innerHTML = '<table>' + media.map(m => `<tr><td>${esc(m.name)}<br><small class="hint">${esc(m.folder)}</small></td>
      <td class="st-${m.status}">${t(m.status)}${m.status === 'working' ? ' ' + Math.round(m.progress * 100) + '%' : ''}${m.error ? '<br><small>' + esc(msg({ message: m.error })) + '</small>' : ''}</td>
      <td>${m.status === 'done' ? `<button class="btn" data-act="open" data-id="${m.id}">${t('open')}</button> <button class="btn" data-act="srt" data-id="${m.id}">${t('srt')}</button> <button class="btn" data-act="txt" data-id="${m.id}">${t('txt')}</button>` : ''}
      <button class="btn" data-act="rm" data-id="${m.id}">${t('remove')}</button></td></tr>`).join('') + '</table>';
  }

  // ---- buscar
  const mark = (text, q) => {
    const words = q.replace(/"/g, ' ').trim().split(/\s+/).filter(Boolean);
    let out = esc(text);
    words.forEach(w => { const re = new RegExp('(' + w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/./g, ch => ch) + ')', 'ig'); out = out.replace(re, '<mark>$1</mark>'); });
    return out;
  };
  const hitHtml = (h, q) => `<div class="hit"><h3>${esc(h.name)} · <span class="min">${clock(h.start)}</span></h3><div>${mark(h.text, q)}</div>
    ${h.context && h.context !== h.text ? `<div class="ctx">${esc(h.context)}</div>` : ''}
    <div class="row" data-path="${esc(h.path)}" data-start="${h.start}"><button class="btn" data-act="folder">${t('folder')}</button><span class="menu"></span></div></div>`;
  let timer = null;
  $('q').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(async () => {
    const q = $('q').value.trim();
    if (!q) { $('results').innerHTML = ''; return; }
    try { const r = await api('/search?q=' + encodeURIComponent(q)); $('results').innerHTML = r.hits.length ? r.hits.map(h => hitHtml(h, q)).join('') : `<p class="empty">${t('noHits')}</p>`; await fillTargets($('results')); } catch (e) { $('results').innerHTML = `<p class="err">${esc(msg(e))}</p>`; }
  }, 250); });

  async function fillTargets(root) {
    if (!inKitora || !window.kitora.targets) return;
    for (const row of root.querySelectorAll('.row')) {
      const menu = row.querySelector('.menu'); if (menu.dataset.done) continue; menu.dataset.done = '1';
      try { (await window.kitora.targets(row.dataset.path)).forEach(x => { const b = document.createElement('button'); b.className = 'btn'; b.dataset.act = 'send'; b.dataset.id = x.id; b.textContent = t('sendTo').replace('…', ' ') + x.name; menu.appendChild(b); }); } catch { /* sin destinos */ }
    }
  }

  // ---- tema en varios vídeos
  $('tgo').addEventListener('click', async () => {
    const q = $('tq').value.trim(); if (!q) return;
    $('tres').innerHTML = '…';
    try {
      const r = await api('/topic?q=' + encodeURIComponent(q));
      let h = '';
      if (r.notice) h += `<p class="reason">${esc(msg({ message: r.notice }))}</p>`;
      h += r.contradictions.map(c => `<div class="hit"><div class="reason">⚠ ${t('contradiction')}: ${esc(c.reason)}</div><div class="pair">${[c.a, c.b].map(x => hitHtml({ name: x.source.video, start: x.source.start, text: x.text, path: x.source.path }, q).replace('class="hit"', 'class="ctx"')).join('')}</div></div>`).join('');
      h += `<h3>${t('timeline')}</h3>` + (r.timeline.length ? r.timeline.map(x => hitHtml({ name: x.source.video + ' · ' + x.date, start: x.source.start, text: x.text, path: x.source.path }, q)).join('') : `<p class="empty">${t('noHits')}</p>`);
      $('tres').innerHTML = h; await fillTargets($('tres'));
    } catch (e) { $('tres').innerHTML = `<p class="err">${esc(msg(e))}</p>`; }
  });

  // ---- clics
  document.addEventListener('click', async ev => {
    const b = ev.target.closest('[data-act]'); if (!b) return;
    const act = b.dataset.act, id = b.dataset.id, path = b.closest('.row') && b.closest('.row').dataset.path;
    try {
      if (act === 'folder') invoke('plugin:opener|reveal_item_in_dir', { paths: [path] }).catch(() => {});
      else if (act === 'send') window.kitora.sendTo(id, [path]);
      else if (act === 'srt' || act === 'txt') { const r = await post(`/export/${id}/save?fmt=${act}`); toast(t('saved') + r.path); }
      else if (act === 'rm') { await post('/remove/' + id); refresh(); }
      else if (act === 'open') {
        const m = await api('/media/' + id);
        $('p-search').hidden = false; document.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x.dataset.tab === 'search')); $('p-topic').hidden = $('p-lib').hidden = true;
        $('results').innerHTML = `<div class="hit"><h3>${esc(m.name)}</h3><b>${t('chapters')}</b><br>${m.chapters.map(c => `<span class="min">${clock(c.start)}</span> ${esc(c.title)}`).join('<br>')}<br><br><b>${t('summary')}</b><br>${m.summary.map(s => `<span class="min">${clock(s.start)}</span> ${esc(s.text)}`).join('<br>')}</div>`;
      }
    } catch (e) { toast(msg(e)); }
  });
  document.querySelectorAll('.tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x === b));
    ['search', 'topic', 'lib'].forEach(n => { $('p-' + n).hidden = n !== b.dataset.tab; });
  }));
  $('addFolder').addEventListener('click', () => pick(true));
  $('addFiles').addEventListener('click', () => pick(false));
  $('pause').addEventListener('click', async () => { const s = $('pause').textContent === t('pause'); await post('/queue/' + (s ? 'pause' : 'resume')); refresh(); });
  $('retry').addEventListener('click', async () => { await post('/queue/retry'); refresh(); });
  $('lang').addEventListener('click', () => { lang = lang === 'es' ? 'en' : 'es'; localStorage.setItem('kitmomentos.lang', lang); applyLang(); });

  if (inKitora) {
    window.kitora.onFiles(paths => addPaths(paths || []));
    window.kitora.onEvent((n, v) => { if (n === 'lang') { lang = v === 'en' ? 'en' : 'es'; applyLang(); } });
  }
  applyLang();
  setInterval(refresh, 3000);
})();
