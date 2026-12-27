'use strict';
/* Panel de Media Luz. Lee los datos del repositorio, las visitas de YouTube en directo y guarda tus decisiones en ajustes.json. */
const REPO = 'CarlosGomezS/auto-youtube', API = `https://api.github.com/repos/${REPO}`, RAW = `https://raw.githubusercontent.com/${REPO}/main`;
const REDES = { youtube: 'YouTube', tiktok: 'TikTok', instagram: 'Instagram' }, ESPANA = 'Europe/Madrid';
const FALTAN = { short: 'shorts', long: 'largos' };
const E = { panel: null, ajustes: null, copia: '', sha: null, trabajos: null, vista: 'inicio', vivo: {}, canalVivo: null, base: null, vivoHora: 0,
  filtro: { red: 'todas', forma: 'todos', orden: 'visitas', ver: 25 } };

// ---------- Utilidades ----------
const guardado = {
  leer(k) { try { return localStorage.getItem('medialuz.' + k) || ''; } catch { return ''; } },
  poner(k, v) { try { v ? localStorage.setItem('medialuz.' + k, v) : localStorage.removeItem('medialuz.' + k); } catch { /* modo privado */ } },
};
function h(etiqueta, props = {}, ...hijos) {           // todo el texto entra como texto: nada de HTML ajeno
  const n = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === 'clase') n.className = v; else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else if (k === 'value' || k === 'checked' || k === 'disabled') n[k] = v; else n.setAttribute(k, v);
  }
  n.append(...hijos.flat(9).filter(x => x != null && x !== false));
  return n;
}
function s(etiqueta, props = {}, ...hijos) {
  const n = document.createElementNS('http://www.w3.org/2000/svg', etiqueta);
  for (const [k, v] of Object.entries(props)) n.setAttribute(k, v);
  n.append(...hijos.flat(9)); return n;
}
const num = x => x == null ? '·' : Math.round(x).toLocaleString('es-ES', { useGrouping: 'always' });
const corto = x => x == null ? '·' : x < 10000 ? num(x) : new Intl.NumberFormat('es-ES', { notation: 'compact', maximumFractionDigits: 1 }).format(x);
const fecha = (d, o) => new Intl.DateTimeFormat('es-ES', { timeZone: ESPANA, ...o }).format(new Date(d));
const horaDe = d => fecha(d, { hour: '2-digit', minute: '2-digit' });
const diaDe = d => fecha(d, { year: 'numeric', month: '2-digit', day: '2-digit' });
function cuando(d) {
  const hoy = diaDe(Date.now()), man = diaDe(Date.now() + 864e5), ayer = diaDe(Date.now() - 864e5), x = diaDe(d);
  return x === hoy ? 'hoy' : x === man ? 'mañana' : x === ayer ? 'ayer' : fecha(d, { weekday: 'short', day: 'numeric', month: 'short' });
}
function hace(d) {
  const m = Math.max(0, Math.round((Date.now() - new Date(d)) / 6e4));
  return m < 1 ? 'ahora mismo' : m < 60 ? `hace ${m} min` : m < 1440 ? `hace ${Math.round(m / 60)} h` : `hace ${Math.round(m / 1440)} días`;
}
const seguro = u => /^https:\/\/(youtu\.be|www\.youtube\.com|(www\.)?tiktok\.com|www\.instagram\.com|github\.com)\//.test(u || '') ? u : null;
let quitar;
function avisar(texto) { const a = document.getElementById('aviso'); a.textContent = texto; a.className = 'ver'; clearTimeout(quitar); quitar = setTimeout(() => a.className = '', 4200); }
const punto = red => h('i', { clase: 'punto ' + red });

// ---------- Datos ----------
async function gh(ruta, opciones = {}) {
  const token = guardado.leer('token');
  const r = await fetch(API + ruta, { cache: 'no-store', ...opciones, headers: { Accept: 'application/vnd.github+json', ...(token && { Authorization: 'Bearer ' + token }), ...opciones.headers } });
  if (r.ok) return r.status === 204 ? null : r.headers.get('content-type')?.includes('json') ? r.json() : r.text();
  const e = new Error({ 401: 'La llave de GitHub no vale o ha caducado', 403: 'GitHub no lo permite: revisa los permisos de la llave, o espera unos minutos', 404: 'GitHub no lo encuentra: revisa los permisos de la llave', 409: 'Alguien ha cambiado los ajustes a la vez; vuelve a intentarlo' }[r.status] || `GitHub responde ${r.status}`);
  e.codigo = r.status; throw e;
}
async function archivo(ruta) {                          // con llave, lo último; sin ella, la copia pública (puede ir 5 minutos por detrás)
  if (guardado.leer('token')) {
    try { const t = await gh(`/contents/${ruta}?ref=main`, { headers: { Accept: 'application/vnd.github.raw+json' } }); return typeof t === 'string' ? JSON.parse(t) : t; } catch (e) { if (e.codigo === 404) return null; }
  }
  const r = await fetch(`${RAW}/${ruta}?t=${Math.floor(Date.now() / 6e4)}`, { cache: 'no-store' });
  return r.ok ? r.json() : null;
}
const NORMAL = { pausado: false, shorts: { youtube: 3, tiktok: 3, instagram: 3 }, largos: { youtube: 2 }, horas: { modo: 'auto', shorts: {}, largos: {} }, indicaciones: '', temas_apagados: [], horas_vistas: 0 };
function completar(a) {
  a = a && typeof a === 'object' ? a : {};
  return { ...NORMAL, ...a, shorts: { ...NORMAL.shorts, ...a.shorts }, largos: { ...NORMAL.largos, ...a.largos },
    horas: { modo: a.horas?.modo === 'manual' ? 'manual' : 'auto', shorts: { ...a.horas?.shorts }, largos: { ...a.horas?.largos } }, temas_apagados: [...(a.temas_apagados || [])] };
}
const cambiado = () => E.ajustes && JSON.stringify(E.ajustes) !== E.copia;
async function cargar() {
  const [panel, ajustes] = await Promise.all([archivo('state/panel.json').catch(() => null), cambiado() ? null : archivo('ajustes.json').catch(() => null)]);
  if (panel) E.panel = panel;
  if (ajustes || !E.ajustes) { E.ajustes = completar(ajustes); E.copia = JSON.stringify(E.ajustes); }
  pintar(); cabecera();
}
async function trabajos() {
  try { E.trabajos = (await gh('/actions/runs?per_page=30')).workflow_runs.filter(r => r.name !== 'Pulso' && r.name !== 'Comprobar Buffer' && !/pages/i.test(r.name)); }
  catch { E.trabajos = E.trabajos || []; }
  if (['inicio', 'mando'].includes(E.vista)) pintar();
}

// ---------- Directo ----------
async function yt(recurso, ids, partes) {
  const r = await fetch(`https://www.googleapis.com/youtube/v3/${recurso}?part=${partes}&id=${ids.join(',')}&key=${encodeURIComponent(guardado.leer('youtube'))}`, { cache: 'no-store' });
  if (!r.ok) throw new Error(r.status === 403 ? 'Google rechaza la clave o se ha acabado la cuota de hoy' : 'La clave de YouTube no funciona');
  return (await r.json()).items || [];
}
async function directo() {
  if (!guardado.leer('youtube') || !E.panel || document.hidden) return cabecera();
  try {
    const ids = E.panel.videos.filter(v => v.youtube_id).slice(0, 50).map(v => v.youtube_id);
    const [videos, canal] = await Promise.all([ids.length ? yt('videos', ids, 'statistics') : [], E.panel.canal.id ? yt('channels', [E.panel.canal.id], 'statistics') : []]);
    for (const v of videos) E.vivo[v.id] = { views: +v.statistics.viewCount || 0, likes: +v.statistics.likeCount || 0, comments: +v.statistics.commentCount || 0 };
    if (canal[0]) E.canalVivo = { suscriptores: +canal[0].statistics.subscriberCount, visitas: +canal[0].statistics.viewCount };
    E.base ??= { hora: Date.now(), videos: structuredClone(E.vivo) };
    E.vivoHora = Date.now(); E.fallo = '';
    if (['inicio', 'videos'].includes(E.vista)) pintar();
  } catch (e) { E.fallo = e.message; }
  cabecera();
}
function cabecera() {
  const b = document.getElementById('directo'), on = E.vivoHora > Date.now() - 15e4;
  b.classList.toggle('on', on);
  b.lastElementChild.textContent = on ? 'En directo' : guardado.leer('youtube') ? (E.fallo ? 'Con fallo' : 'Conectando') : 'Activar directo';
  if (E.panel) {
    document.getElementById('canal').textContent = E.panel.canal.nombre || 'Media Luz';
    document.getElementById('fresco').textContent = on ? `YouTube ${hace(E.vivoHora)}` : `Datos de ${hace(E.panel.fecha)}`;
  }
}
/** Cifras de un vídeo en una red, con lo último que se sepa. */
function cifras(v, red) {
  const n = v.networks[red];
  if (red === 'youtube' && E.vivo[v.youtube_id]) return { ...n, ...E.vivo[v.youtube_id], url: n?.url || 'https://youtu.be/' + v.youtube_id };
  return n;
}
const visitas = (v, red) => red === 'todas' ? Object.keys(REDES).reduce((t, r) => t + (cifras(v, r)?.views || 0), 0) : cifras(v, red)?.views || 0;
const total = red => E.panel.videos.reduce((t, v) => t + visitas(v, red), 0);
const programado = v => Object.values(v.plan || {}).some(t => new Date(t) > Date.now());
function hoyGanadas(red) {
  const clave = new Intl.DateTimeFormat('en-CA', { timeZone: ESPANA }).format(new Date()), base = E.panel.dias[clave]?.[red] || 0;
  if (red !== 'youtube' || !E.vivoHora) return base;
  return base + E.panel.videos.reduce((t, v) => t + Math.max(0, (E.vivo[v.youtube_id]?.views || 0) - (v.networks.youtube?.views ?? 0)), 0);
}

// ---------- Piezas ----------
const titulo = (t, sub) => h('div', {}, h('h2', {}, t), sub && h('p', { clase: 'suave', style: 'margin:-6px 0 12px' }, sub));
function notaDe(x) {
  if (x == null) return h('span', { clase: 'suave' }, 'pronto para juzgarlo');
  const p = Math.round((Math.exp(x) - 1) * 100);
  return h('span', { clase: 'nota ' + (p > 8 ? 'sube' : p < -8 ? 'baja' : '') }, p > 8 ? `▲ ${p} % sobre lo normal` : p < -8 ? `▼ ${-p} % bajo lo normal` : '● en lo normal');
}
function miniatura(v) {
  if (!/^[\w-]{11}$/.test(v.youtube_id || '') || !v.networks.youtube) return h('span', { clase: 'hueco' });
  return h('img', { src: `https://i.ytimg.com/vi/${v.youtube_id}/${v.form === 'long' ? 'mqdefault' : 'oar2'}.jpg`, alt: '', loading: 'lazy', onerror() { if (!this.dataset.otra) { this.dataset.otra = 1; this.src = `https://i.ytimg.com/vi/${v.youtube_id}/mqdefault.jpg`; } else this.replaceWith(h('span', { clase: 'hueco' })); } });
}
function tarjeta(v, red) {
  const subida = v.date, nueva = E.base && E.vivo[v.youtube_id] ? E.vivo[v.youtube_id].views - (E.base.videos[v.youtube_id]?.views ?? 0) : 0;
  return h('button', { clase: 'video' + (v.form === 'long' ? ' largo' : ''), type: 'button', onclick: () => ficha(v) }, miniatura(v),
    h('span', {}, h('h3', {}, v.title),
      h('span', { clase: 'datos' }, Object.keys(REDES).filter(r => v.networks[r] && (red === 'todas' || red === r)).map(r => h('span', {}, punto(r), corto(cifras(v, r).views)))),
      h('span', { clase: 'datos suave' }, programado(v) ? 'Programado' : `${v.form === 'long' ? 'Largo' : 'Short'} · ${cuando(subida)}`, notaDe(red === 'todas' ? v.score : v.networks[red]?.mark),
        nueva > 0 && h('b', { clase: 'nota sube' }, `+${num(nueva)} desde que has abierto`))));
}
function ficha(v) {
  const d = document.getElementById('hoja'), redes = Object.keys(REDES).filter(r => v.networks[r] || v.plan?.[r]);
  const filas = [['Visitas', 'views'], ['Me gusta', 'likes'], ['Comentarios', 'comments'], ['Compartidos', 'shares'], ['Guardados', 'saves'], ['Segundos vistos de media', 'watch']];
  d.replaceChildren(h('h2', { style: 'margin-top:0' }, v.title), h('p', {}, notaDe(v.score)),
    h('table', { clase: 'tabla' }, h('thead', {}, h('tr', {}, h('th', {}), redes.map(r => h('th', {}, punto(r), REDES[r])))),
      h('tbody', {}, filas.map(([t, k]) => redes.some(r => cifras(v, r)?.[k] != null && !(k === 'watch' && !cifras(v, r)[k])) && h('tr', {}, h('th', {}, t), redes.map(r => { const x = cifras(v, r)?.views == null ? null : cifras(v, r)[k]; return h('td', {}, x == null ? '·' : k === 'watch' ? (x ? x.toFixed(1).replace('.', ',') : '·') : num(x)); }))),
        h('tr', {}, h('th', {}, 'Publicado'), redes.map(r => { const t = v.networks[r]?.sent || v.plan?.[r]; return h('td', {}, t ? `${cuando(t)} ${horaDe(t)}` : '·'); })))),
    h('div', { clase: 'par' }, redes.map(r => { const u = seguro(cifras(v, r)?.url); return u && h('a', { clase: 'boton', href: u, target: '_blank', rel: 'noopener', style: 'text-align:center;text-decoration:none' }, 'Ver en ' + REDES[r]); })),
    h('p', { clase: 'suave', style: 'margin:16px 0 6px' }, ['Tema: ' + (v.field || 'sin dato'), v.style && 'estructura: ' + v.style.replaceAll('_', ' '), v.sound && 'música: ' + v.sound].filter(Boolean).join(' · ')),
    v.text && h('p', {}, v.text), h('button', { clase: 'boton', style: 'margin-top:18px', type: 'button', onclick: () => d.close() }, 'Cerrar'));
  d.showModal(); d.scrollTop = 0;
}
function columnas(datos, { alto = 130, color = 'var(--vela)', etiquetas, marca } = {}) {
  const max = Math.max(1, ...datos), w = 640 / datos.length;
  return s('svg', { viewBox: `0 0 640 ${alto + 20}`, role: 'img' }, datos.map((x, i) => [
    s('rect', { x: i * w + w * .12, width: w * .76, y: alto - Math.max(2, x / max * (alto - 16)), height: Math.max(2, x / max * (alto - 16)), rx: 4, fill: marca?.(i) ? 'var(--bien)' : color, opacity: x ? 1 : .25 }),
    ...(etiquetas?.[i] ? [Object.assign(s('text', { x: i * w + w / 2, y: alto + 16, 'text-anchor': 'middle', style: 'font-size:17px' }), { textContent: etiquetas[i] })] : [])]));
}

// ---------- Inicio ----------
function inicio() {
  const p = E.panel, hoy = Object.keys(REDES).reduce((t, r) => t + hoyGanadas(r), 0);
  const futuros = p.videos.flatMap(v => Object.entries(v.plan || {}).filter(([, t]) => new Date(t) > Date.now()).map(([r, t]) => ({ v, r, t }))).sort((a, b) => a.t < b.t ? -1 : 1);
  const grupos = [...Map.groupBy ? Map.groupBy(futuros, x => x.v.id).values() : futuros.map(x => [x])].slice(0, 6);
  const dias = Object.entries(p.dias).slice(-14), sumas = dias.map(([, d]) => (d.youtube || 0) + (d.tiktok || 0) + (d.instagram || 0));
  const mejores = [...p.videos].sort((a, b) => visitas(b, 'todas') - visitas(a, 'todas')).slice(0, 4);
  const fallos = (E.trabajos || []).filter(r => r.conclusion === 'failure' && Date.now() - new Date(r.created_at) < 864e5 / 2);
  return [
    h('section', { clase: 'hero' }, h('div', { clase: 'cifra' }, num(total('todas'))), h('p', {}, 'visitas en las tres redes', hoy > 0 && [' · ', h('b', {}, `+${num(hoy)} hoy`)])),
    h('div', { clase: 'redes' }, Object.keys(REDES).map(r => h('button', { clase: 'red', type: 'button', onclick: () => { E.filtro.red = r; ir('videos'); } }, h('span', {}, punto(r), REDES[r]),
      h('span', { clase: 'cifra' }, r === 'instagram' && !p.resumen.short?.instagram ? '·' : corto(total(r))), h('small', {}, r === 'youtube' ? `${num(E.canalVivo?.suscriptores ?? p.canal.suscriptores)} suscriptores` : r === 'instagram' && !p.resumen.short?.instagram ? 'aún sin datos' : `+${num(hoyGanadas(r))} hoy`)))),
    E.ajustes.pausado && h('p', { clase: 'alerta' }, 'El canal está en pausa: no se crean vídeos nuevos. Lo ya programado sí sale.'),
    fallos.length > 0 && h('p', { clase: 'alerta' }, `${fallos.length === 1 ? 'Ha fallado un trabajo' : `Han fallado ${fallos.length} trabajos`} en las últimas horas. `, p.voz.agotada ? 'La voz gratuita de hoy se ha acabado; se renueva a las 9:00.' : 'Mira el detalle en Mando.'),
    titulo('Lo próximo que sale'),
    h('div', { clase: 'bloque' }, grupos.length ? grupos.map(g => h('div', { clase: 'fila' }, h('div', { clase: 'hora' }, horaDe(g[0].t)), h('div', { clase: 'crece' }, h('div', {}, g[0].v.title), h('div', { clase: 'suave' }, cuando(g[0].t), ' · ', g.map(x => [punto(x.r), ' '])))))
      : h('p', { clase: 'suave' }, 'Nada programado todavía. Cada mañana, desde las 9:17, se crean los vídeos del día y quedan aquí con su hora.')),
    titulo('Los que mejor van'), h('div', { clase: 'bloque' }, mejores.map(v => tarjeta(v, 'todas'))),
    sumas.some(Boolean) && [titulo('Visitas ganadas cada día'), h('div', { clase: 'bloque' }, columnas(sumas, { etiquetas: dias.map(([d]) => d.slice(8)) }))],
    dinero(),
  ];
}
function meta(nombre, tengo, falta, sub) {
  const p = Math.min(100, tengo / falta * 100);
  return h('div', { style: 'margin-top:14px' }, h('div', { style: 'display:flex;justify-content:space-between;gap:12px' }, h('span', {}, nombre), h('b', { style: 'white-space:nowrap' }, p >= 100 ? 'Conseguido' : `${corto(tengo)} de ${corto(falta)}`)), h('div', { clase: 'barra' }, h('i', { style: `width:${Math.max(1, p)}%` })), sub && h('p', { clase: 'suave' }, sub));
}
function dinero() {
  const p = E.panel, subs = E.canalVivo?.suscriptores ?? p.canal.suscriptores ?? 0, horas = +E.ajustes.horas_vistas || 0, cambia = Date.now() >= Date.parse('2027-02-01');
  const noventa = p.videos.filter(v => v.form === 'short' && Date.now() - new Date(v.date) < 90 * 864e5).reduce((t, v) => t + visitas(v, 'youtube'), 0);
  const ult = Object.values(p.dias).slice(-8, -1), ritmo = ult.length >= 3 ? ult.reduce((t, d) => t + (d.youtube || 0), 0) / ult.length : 0;
  return [titulo('Camino a cobrar', 'Lo que pide cada plataforma'),
    h('div', { clase: 'bloque' }, h('h3', {}, punto('youtube'), 'YouTube: primer nivel'), h('p', { clase: 'suave' }, 'Miembros del canal, Súper gracias y tienda. Hacen falta 500 suscriptores y una de las otras dos.'),
      meta('Suscriptores', subs, 500), meta('Horas vistas en largos (un año)', horas, 3000, 'Este dato solo lo ves tú, en YouTube Studio. Apúntalo aquí:'),
      h('input', { type: 'number', min: 0, inputmode: 'numeric', 'aria-label': 'Horas vistas', value: horas || '', placeholder: 'Horas vistas según Studio', style: 'margin-top:8px', onchange(e) { E.ajustes.horas_vistas = Math.max(0, Math.round(+e.target.value) || 0); barraGuardar(); } }),
      meta('Visitas de Shorts en 90 días', noventa, 3e6, ritmo ? `Al ritmo de esta semana, en 90 días serían unas ${corto(ritmo * 90)}.` : 'El ritmo se calcula con tres días de datos.')),
    h('div', { clase: 'bloque' }, h('h3', {}, punto('youtube'), 'YouTube: anuncios'), h('p', { clase: 'suave' }, 'Aquí está el dinero de verdad. 1.000 suscriptores y una de las otras dos.' + (cambia ? '' : ' Desde el 1 de febrero de 2027 se pide el doble de horas y de visitas; por eso la meta ya es la nueva.')),
      meta('Suscriptores', subs, 1000), meta('Horas vistas en largos (un año)', horas, 8000, cambia ? '' : 'Hasta el 31 de enero bastan 4.000.'), meta('Visitas de Shorts en 90 días', noventa, 20e6, cambia ? '' : 'Hasta el 31 de enero bastan 10 millones.')),
    h('div', { clase: 'bloque' }, h('h3', {}, punto('tiktok'), 'TikTok'), h('p', {}, 'En España no paga por visitas. Sirve para que te conozcan, llevar gente a YouTube y atraer marcas.')),
    h('div', { clase: 'bloque' }, h('h3', {}, punto('instagram'), 'Instagram'), h('p', {}, 'Los Reels no pagan por visitas. Se gana con regalos y suscripciones de seguidores, y con marcas.'))];
}

// ---------- Vídeos ----------
function chip(texto, on, al) { return h('button', { clase: 'chip', type: 'button', 'aria-pressed': String(on), onclick: al }, texto); }
function videos() {
  const f = E.filtro, orden = { visitas: v => visitas(v, f.red), nota: v => (f.red === 'todas' ? v.score : v.networks[f.red]?.mark) ?? -99, recientes: v => new Date(v.date), compartidos: v => suma(v, 'shares') + suma(v, 'saves'), gusta: v => suma(v, 'likes'), aguantan: v => Math.max(0, ...Object.values(v.networks).map(n => n.watch || 0)) }[f.orden];
  const suma = (v, k) => (f.red === 'todas' ? Object.keys(REDES) : [f.red]).reduce((t, r) => t + (cifras(v, r)?.[k] || 0), 0);
  const lista = E.panel.videos.filter(v => (f.red === 'todas' || v.networks[f.red] || v.plan?.[f.red]) && (f.forma === 'todos' || v.form === f.forma)).sort((a, b) => orden(b) - orden(a));
  const con = lista.filter(v => visitas(v, f.red)), pon = (k, x) => () => { f[k] = x; f.ver = 25; pintar(); };
  return [titulo('Todos tus vídeos'),
    h('div', { clase: 'chips' }, chip('Todas', f.red === 'todas', pon('red', 'todas')), Object.entries(REDES).map(([r, n]) => chip([punto(r), n], f.red === r, pon('red', r)))),
    h('div', { clase: 'par' }, h('select', { 'aria-label': 'Formato', onchange: e => pon('forma', e.target.value)() }, [['todos', 'Shorts y largos'], ['short', 'Solo Shorts'], ['long', 'Solo largos']].map(([v, t]) => h('option', { value: v, selected: f.forma === v ? '' : null }, t))),
      h('select', { 'aria-label': 'Orden', onchange: e => pon('orden', e.target.value)() }, [['visitas', 'Más vistos'], ['nota', 'Mejor nota'], ['recientes', 'Más recientes'], ['gusta', 'Más me gusta'], ['compartidos', 'Más compartidos'], ['aguantan', 'Más tiempo vistos']].map(([v, t]) => h('option', { value: v, selected: f.orden === v ? '' : null }, t)))),
    h('p', { clase: 'suave', style: 'margin:14px 0' }, `${lista.length} vídeos · ${num(lista.reduce((t, v) => t + visitas(v, f.red), 0))} visitas`, con.length > 0 && ` · ${num(lista.reduce((t, v) => t + visitas(v, f.red), 0) / con.length)} de media`),
    f.red !== 'youtube' && E.panel.buffer_fecha && h('p', { clase: 'suave', style: 'margin-bottom:14px' }, `TikTok e Instagram: datos de ${hace(E.panel.buffer_fecha)}. Buffer los actualiza por tandas y los vídeos nuevos tardan en aparecer.`),
    h('div', { clase: 'bloque' }, lista.length ? lista.slice(0, f.ver).map(v => tarjeta(v, f.red)) : h('p', { clase: 'suave' }, 'No hay vídeos con este filtro.')),
    lista.length > f.ver && h('button', { clase: 'boton', style: 'margin-top:12px', type: 'button', onclick() { f.ver += 25; pintar(); } }, 'Ver más')];
}

// ---------- Cerebro ----------
function tirantes(datos) {
  const filas = Object.entries(datos || {}).sort((a, b) => b[1][0] - a[1][0]);
  if (!filas.length) return h('p', { clase: 'suave' }, 'Aún no hay vídeos con más de un día para comparar.');
  const max = Math.max(.2, ...filas.map(([, [a]]) => Math.abs(a)));
  return filas.slice(0, 12).map(([n, [a, c]]) => { const w = Math.abs(a) / max * 50, p = Math.round((Math.exp(a) - 1) * 100);
    return h('div', { clase: 'tira' }, h('span', {}, h('span', {}, n.replaceAll('_', ' ')), h('span', { clase: 'suave' }, `${p > 0 ? '+' : ''}${p} % · ${c} ${c === 1 ? 'vídeo' : 'vídeos'}`)), h('div', { clase: 'eje' }, h('i', { style: `width:${w}%;left:${a < 0 ? 50 - w : 50}%;background:var(--${a < 0 ? 'mal' : 'bien'})` }))); });
}
function cerebro() {
  const p = E.panel, bloques = [];
  for (const [f, n] of [['short', 'Shorts'], ['long', 'Vídeos largos']]) {
    const l = p.lecciones[f];
    bloques.push(titulo(`Lo aprendido: ${n}`, l && `Con ${l.videos} vídeos, ${cuando(l.date + 'T12:00:00Z')}`), h('div', { clase: 'bloque' }, l ? [h('p', {}, l.resumen), [['repetir', 'Repetir'], ['evitar', 'Evitar'], ['probar', 'Probar']].map(([k, t]) => l[k]?.length > 0 && [h('h3', { style: 'margin-top:16px' }, t), h('ul', { clase: 'lista' }, l[k].map(x => h('li', {}, x)))])]
      : h('p', { clase: 'suave' }, 'Las primeras lecciones salen cuando haya al menos cuatro vídeos con un día de vida. Se escriben cada tarde, comparando los mejores con los peores.')));
  }
  const apagados = new Set(E.ajustes.temas_apagados);
  return [bloques,
    titulo('Dile algo al guionista', 'Lo leerá antes de escribir cada vídeo'),
    h('div', { clase: 'bloque' }, h('textarea', { rows: 4, maxlength: 600, 'aria-label': 'Indicaciones para el guionista', placeholder: 'Por ejemplo: más historias de amor entre gente mayor y finales que sorprendan', value: E.ajustes.indicaciones, oninput(e) { E.ajustes.indicaciones = e.target.value; barraGuardar(); } })),
    titulo('Temas', 'Toca para quitar los que no quieras'),
    h('div', { clase: 'temas' }, p.temas.map(t => chip(t, !apagados.has(t), () => { apagados.has(t) ? apagados.delete(t) : apagados.add(t); E.ajustes.temas_apagados = p.temas.filter(x => apagados.has(x)); pintar(); }))),
    [['field', 'Qué temas gustan más'], ['style', 'Qué estructuras funcionan'], ['sound', 'Qué música acompaña mejor']].map(([k, t]) => [titulo(t, 'En Shorts, respecto a lo normal del canal'), h('div', { clase: 'bloque' }, tirantes(p.ventajas.short?.[k]))]),
    p.tendencias.short?.length > 0 && [titulo('Lo que triunfa en otros canales', 'Canales pequeños que han pegado un salto'), h('div', { clase: 'bloque' }, [...p.tendencias.short].sort((a, b) => b.vistas - a.vistas).slice(0, 8).map(t => h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, t.titulo), h('b', {}, corto(t.vistas)))))]];
}

// ---------- Horas ----------
function horas() {
  const p = E.panel, a = E.ajustes.horas, auto = a.modo !== 'manual', curva = Array.from({ length: 24 }, (_, i) => p.curva[String(i).padStart(2, '0')] || 0);
  const pico = curva.indexOf(Math.max(...curva)), hay = curva.reduce((x, y) => x + y, 0);
  const cambiar = manual => { a.modo = manual ? 'manual' : 'auto'; if (manual) for (const f of ['short', 'long']) for (const r of Object.keys(p.horas_recomendadas[f])) if (!a[FALTAN[f]][r]?.length) a[FALTAN[f]][r] = [...p.horas_recomendadas[f][r]]; pintar(); };
  const editor = (f, r) => {
    const cuantos = E.ajustes[FALTAN[f]][r] || 0; if (!cuantos) return null;
    if (auto) return h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, h('div', {}, punto(r), REDES[r]), h('div', { clase: 'horas' }, (p.horas_recomendadas[f][r] || []).map(x => h('b', {}, x)))));
    const lista = a[FALTAN[f]][r] ||= [];
    while (lista.length < cuantos) lista.push(['13:00', '18:00', '21:00', '16:00', '11:00', '22:30'].find(x => !lista.includes(x)) || '12:00');
    return h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, h('div', {}, punto(r), REDES[r]), h('div', { clase: 'horas' }, lista.slice(0, cuantos).map((x, i) => h('input', { type: 'time', value: x, 'aria-label': `${REDES[r]}, vídeo ${i + 1}`, onchange(e) { if (e.target.value) { lista[i] = e.target.value; lista.splice(cuantos); barraGuardar(); } } })))));
  };
  return [titulo('Cuándo te ve la gente', 'Visitas ganadas a cada hora en YouTube'),
    h('div', { clase: 'bloque' }, columnas(curva, { etiquetas: curva.map((_, i) => i % 3 ? '' : i + 'h'), marca: i => hay && i === pico }),
      h('p', { clase: 'suave', style: 'margin-top:12px' }, p.dias_de_curva < 14 ? `${p.dias_de_curva ? `Llevamos ${p.dias_de_curva} ${p.dias_de_curva === 1 ? 'día' : 'días'} midiendo.` : 'Acabamos de empezar a medir.'} Va ganando peso cada día y desde las dos semanas cuenta del todo.` : `Tu mejor momento es sobre las ${pico}:00.`)),
    titulo('A qué hora se publica'),
    h('div', { clase: 'bloque' }, h('label', { clase: 'fila' }, h('span', { clase: 'crece' }, h('b', {}, 'Horas inteligentes'), h('span', { clase: 'suave', style: 'display:block' }, auto ? 'Elige la app con los picos en España, tu audiencia y cómo les ha ido a los vídeos de cada hora.' : 'Mandas tú: pon las horas que quieras.')), h('input', { type: 'checkbox', clase: 'interruptor', checked: auto, onchange: e => cambiar(!e.target.checked) }))),
    [['short', 'Shorts'], ['long', 'Vídeos largos']].map(([f, n]) => h('div', { clase: 'bloque' }, h('h3', { style: 'margin-bottom:12px' }, n), Object.keys(p.horas_recomendadas[f]).map(r => editor(f, r)), !Object.keys(p.horas_recomendadas[f]).some(r => E.ajustes[FALTAN[f]][r]) && h('p', { clase: 'suave' }, 'Ahora mismo no se publica ninguno.'))),
    h('p', { clase: 'suave', style: 'margin-top:14px' }, 'Los vídeos se crean por la mañana, sobre las 9:17, y quedan programados. Una hora anterior a las 10:00 se cumple al día siguiente.')];
}

// ---------- Mando ----------
const ESTADO = { success: 'Hecho', failure: 'Ha fallado', cancelled: 'Cancelado', skipped: 'Sin trabajo' };
function mando() {
  const a = E.ajustes, p = E.panel, token = guardado.leer('token');
  const contador = (f, r, tope) => h('div', { clase: 'fila' }, h('span', { clase: 'crece' }, punto(r), REDES[r]), h('div', { clase: 'contador' },
    h('button', { type: 'button', 'aria-label': `Menos en ${REDES[r]}`, onclick() { a[f][r] = Math.max(0, a[f][r] - 1); pintar(); } }, '−'), h('output', {}, String(a[f][r])),
    h('button', { type: 'button', 'aria-label': `Más en ${REDES[r]}`, onclick() { a[f][r] = Math.min(tope, a[f][r] + 1); pintar(); } }, '+')));
  const voz = Math.max(...Object.values(a.shorts)) + a.largos.youtube * 3;
  const lanzar = (archivo, inputs, texto) => async e => {
    if (!token) return avisar('Primero conecta tu llave, más abajo');
    const b = e.currentTarget; b.disabled = true;
    try { await gh(`/actions/workflows/${archivo}/dispatches`, { method: 'POST', body: JSON.stringify({ ref: 'main', inputs }) }); avisar(texto); setTimeout(trabajos, 5000); } catch (x) { avisar(x.message); } finally { b.disabled = false; }
  };
  const vivos = (E.trabajos || []).slice(0, 12);
  return [titulo('Cuántos al día'),
    h('div', { clase: 'bloque' }, h('h3', { style: 'margin-bottom:12px' }, 'Shorts y Reels'), Object.keys(REDES).map(r => contador('shorts', r, 6))),
    h('div', { clase: 'bloque' }, h('h3', { style: 'margin-bottom:12px' }, 'Vídeos largos'), contador('largos', 'youtube', 3)),
    h('div', { clase: 'bloque' }, h('div', { style: 'display:flex;justify-content:space-between' }, h('span', {}, 'Voz gratis que necesita ese plan'), h('b', {}, `${voz} de ${p.voz.tope} al día`)), h('div', { clase: 'barra' }, h('i', { style: `width:${Math.min(100, voz / p.voz.tope * 100)}%${voz > p.voz.tope * .8 ? ';background:var(--mal)' : ''}` })),
      h('p', { clase: 'suave' }, `Un Short gasta 1 y un largo, 3. El mismo vídeo va a las tres redes sin gastar más. Hoy: ${p.voz.usadas} usadas${p.voz.agotada ? ' y agotada hasta las 9:00' : ''}.`)),
    h('div', { clase: 'bloque' }, h('label', { clase: 'fila' }, h('span', { clase: 'crece' }, h('b', {}, 'Canal en marcha'), h('span', { clase: 'suave', style: 'display:block' }, a.pausado ? 'En pausa: no se crea nada nuevo.' : 'Crea y publica solo, cada día.')), h('input', { type: 'checkbox', clase: 'interruptor', checked: !a.pausado, onchange(e) { a.pausado = !e.target.checked; pintar(); } }))),
    titulo('Hacer algo ya'),
    h('div', { style: 'display:grid;gap:10px' },
      h('button', { clase: 'boton fuerte', type: 'button', disabled: p.voz.agotada, onclick: lanzar('auto_youtube.yml', { dry_run: 'false', cuando: 'ahora' }, 'Creando un Short. Sale en unos 10 minutos.') }, 'Crear un Short y publicarlo ahora'),
      h('div', { clase: 'par' }, h('button', { clase: 'boton', type: 'button', disabled: p.voz.agotada, onclick: lanzar('auto_youtube.yml', { dry_run: 'false', cuando: 'programado' }, 'Creando un Short para su mejor hora libre.') }, 'Short a su mejor hora'),
        h('button', { clase: 'boton', type: 'button', disabled: p.voz.agotada, onclick: lanzar('largos.yml', { dry_run: 'false', cuando: 'ahora' }, 'Creando un vídeo largo. Tarda más o menos una hora.') }, 'Vídeo largo ahora')),
      h('button', { clase: 'boton', type: 'button', onclick: lanzar('pulso.yml', undefined, 'Leyendo las tres redes. Vuelve en un minuto.') }, 'Actualizar las estadísticas'),
      p.pendientes.length > 0 && h('button', { clase: 'boton', type: 'button', onclick: lanzar('replicas.yml', { cuantos: '5' }, 'Repartiendo los pendientes.') }, `Repartir ${p.pendientes.length} que ${p.pendientes.length === 1 ? 'falta' : 'faltan'} en alguna red`),
      p.voz.agotada && h('p', { clase: 'suave' }, 'La voz gratuita de hoy se ha acabado. Vuelve a las 9:00.')),
    titulo('Qué está haciendo'),
    h('div', { clase: 'bloque' }, vivos.length ? vivos.map(r => h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, h('div', {}, r.name), h('div', { clase: 'suave' }, hace(r.created_at))), r.status !== 'completed' ? [h('b', { clase: 'nota sube' }, 'Trabajando'), token && h('button', { clase: 'chip', type: 'button', async onclick() { try { await gh(`/actions/runs/${r.id}/cancel`, { method: 'POST' }); avisar('Cancelado'); setTimeout(trabajos, 3000); } catch (x) { avisar(x.message); } } }, 'Parar')]
      : h('a', { href: seguro(r.html_url), target: '_blank', rel: 'noopener', clase: r.conclusion === 'failure' ? 'nota baja' : 'suave' }, ESTADO[r.conclusion] || r.conclusion))) : h('p', { clase: 'suave' }, 'Sin actividad reciente, o GitHub pide esperar unos minutos.')),
    titulo('Tus llaves', 'Se guardan solo en este móvil. Nunca se suben al repositorio.'),
    llave('token', 'Llave de GitHub', 'Para guardar ajustes y lanzar vídeos', 'github_pat_…', async v => { const r = await fetch(API, { headers: { Authorization: 'Bearer ' + v } }); if (!r.ok) throw new Error('GitHub no reconoce esa llave'); if (!(await r.json()).permissions?.push) throw new Error('Esa llave no puede escribir en auto-youtube'); }),
    llave('youtube', 'Clave de YouTube', 'Para ver las visitas en directo', 'AIza…', async () => { if (E.panel.canal.id) await yt('channels', [E.panel.canal.id], 'id'); })];
}
function llave(nombre, tituloL, para, ejemplo, probar) {
  const puesta = !!guardado.leer(nombre), campo = h('input', { type: 'password', autocomplete: 'off', spellcheck: 'false', placeholder: puesta ? 'Guardada' : ejemplo, 'aria-label': tituloL });
  return h('div', { clase: 'bloque', id: 'llave-' + nombre }, h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, h('b', {}, tituloL), h('div', { clase: 'suave' }, para)), h('span', { clase: puesta ? 'nota sube' : 'suave' }, puesta ? 'Conectada' : 'Sin conectar')), campo,
    h('div', { clase: 'par', style: 'margin-top:10px' }, h('button', { clase: 'boton', type: 'button', async onclick() {
      const v = campo.value.trim(); if (!v) return avisar('Pega antes la llave');
      const antes = guardado.leer(nombre); guardado.poner(nombre, v);
      try { await probar(v); avisar('Conectada'); await cargar(); trabajos(); directo(); } catch (e) { guardado.poner(nombre, antes); avisar(e.message); }
    } }, 'Conectar'), h('button', { clase: 'boton', type: 'button', disabled: !puesta, onclick() { guardado.poner(nombre, ''); if (nombre === 'youtube') { E.vivoHora = 0; E.vivo = {}; } avisar('Borrada de este móvil'); pintar(); cabecera(); } }, 'Quitar')));
}

// ---------- Guardar ----------
function barraGuardar() {
  document.querySelector('.guardar')?.remove();
  if (!cambiado()) return;
  document.body.append(h('div', { clase: 'guardar' }, h('button', { clase: 'boton fuerte', type: 'button', onclick: guardar }, 'Guardar los cambios')));
}
async function guardar(e) {
  if (!guardado.leer('token')) { ir('mando'); document.getElementById('llave-token')?.scrollIntoView({ behavior: 'smooth', block: 'center' }); return avisar('Para guardar, conecta tu llave de GitHub'); }
  const b = e.currentTarget; b.disabled = true; b.textContent = 'Guardando…';
  try {
    const actual = await gh('/contents/ajustes.json?ref=main').catch(x => { if (x.codigo === 404) return null; throw x; });
    const texto = JSON.stringify(E.ajustes, null, 2) + '\n', bytes = new TextEncoder().encode(texto);
    await gh('/contents/ajustes.json', { method: 'PUT', body: JSON.stringify({ message: 'Ajustes desde el panel', branch: 'main', content: btoa(String.fromCharCode(...bytes)), ...(actual && { sha: actual.sha }) }) });
    E.copia = JSON.stringify(E.ajustes); avisar('Guardado. Se aplica desde el próximo vídeo.');
  } catch (x) { avisar(x.message); }
  barraGuardar();
}

// ---------- Navegación ----------
const VISTAS = { inicio: ['Inicio', inicio, 'M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z'], videos: ['Vídeos', videos, 'M4 5h16v14H4zM10 9l5 3-5 3z'], cerebro: ['Cerebro', cerebro, 'M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10c1 1 1 2 1 3h6c0-1 0-2 1-3a6 6 0 0 0-4-10z'], horas: ['Horas', horas, 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2'], mando: ['Mando', mando, 'M4 7h10M18 7h2M4 17h2M10 17h10M16 4v6M8 14v6'] };
function pintar() {
  const v = document.getElementById('vista'), foco = document.activeElement;
  if (foco && v.contains(foco) && /^(INPUT|TEXTAREA)$/.test(foco.tagName) && foco.type !== 'checkbox' && !pintar.forzar) return;   // no se borra lo que estás escribiendo
  pintar.forzar = false;
  v.replaceChildren(...(E.panel ? VISTAS[E.vista][1]().flat(9).filter(Boolean) : [h('p', { style: 'padding:40px 0' }, 'Aún no hay datos. Si acabas de estrenar el panel, espera unos minutos y vuelve a abrirlo.')]));
  document.getElementById('pestanas').replaceChildren(...Object.entries(VISTAS).map(([k, [t, , d]]) => h('button', { type: 'button', 'aria-current': k === E.vista ? 'page' : null, onclick: () => ir(k) }, s('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' }, s('path', { d })), t)));
  barraGuardar();
}
function ir(v) { if (!VISTAS[v]) v = 'inicio'; E.vista = v; history.replaceState(null, '', '#' + v); pintar.forzar = true; pintar(); scrollTo(0, 0); if (v === 'mando') trabajos(); }
document.getElementById('directo').addEventListener('click', () => { if (guardado.leer('youtube') && !E.fallo) return directo(); ir('mando'); document.getElementById('llave-youtube')?.scrollIntoView({ behavior: 'smooth', block: 'center' }); if (E.fallo) avisar(E.fallo); });
document.getElementById('hoja').addEventListener('click', e => { if (e.target === e.currentTarget) e.currentTarget.close(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) { cargar(); directo(); } });
if (VISTAS[location.hash.slice(1)]) E.vista = location.hash.slice(1);
cargar().then(() => { directo(); trabajos(); }).catch(() => pintar());
setInterval(directo, 6e4); setInterval(() => { if (!document.hidden) cargar(); }, 3e5); setInterval(() => { if (!document.hidden && guardado.leer('token')) trabajos(); }, 45e3); setInterval(cabecera, 2e4);
