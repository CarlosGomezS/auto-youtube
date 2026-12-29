'use strict';
/* Panel de Media Luz. Lee los datos del repositorio, las visitas de YouTube en directo y guarda tus decisiones en ajustes.json. */
const REPO = 'CarlosGomezS/auto-youtube', API = `https://api.github.com/repos/${REPO}`, RAW = `https://raw.githubusercontent.com/${REPO}/main`;
const REDES = { youtube: 'YouTube', tiktok: 'TikTok', instagram: 'Instagram' }, ESPANA = 'Europe/Madrid';
const FALTAN = { short: 'shorts', long: 'largos' };
const E = { panel: null, ajustes: null, copia: '', sha: null, trabajos: null, vista: 'inicio', vivo: {}, canalVivo: null, base: null, vivoHora: 0, dia: 0, comentarios: null, respuestas: {}, ingresos: null, idea: { texto: '', forma: 'short' },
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
const DIBUJO = { youtube: 'M8 5v14l11-7z', tiktok: 'M10 4h4c.3 2.600 1.800 4.200 4.500 4.500v3.600c-1.700 0-3.200-.5-4.500-1.400v4.800a5.200 5.200 0 1 1-5.200-5.200l1.200.1v3.700a1.700 1.700 0 1 0 1 1.500V4z', instagram: 'M7 4h10a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V7a3 3 0 0 1 3-3zm5 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8z' };
const sello = red => h('i', { clase: 'sello ' + red }, s('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' }, s('path', { d: DIBUJO[red], 'fill-rule': 'evenodd' })));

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
const NORMAL = { pausado: false, shorts: { youtube: 3, tiktok: 3, instagram: 3 }, largos: { youtube: 2 }, horas: { modo: 'auto', shorts: {}, largos: {} }, indicaciones: '', temas_apagados: [], horas_vistas: 0, pedidos: [], trozos: { tiktok: 2, instagram: 2 }, segunda_oportunidad: true, listas: true, canales: [] };
function completar(a) {
  a = a && typeof a === 'object' ? a : {};
  return { ...NORMAL, ...a, shorts: { ...NORMAL.shorts, ...a.shorts }, largos: { ...NORMAL.largos, ...a.largos },
    horas: { modo: a.horas?.modo === 'manual' ? 'manual' : 'auto', shorts: { ...a.horas?.shorts }, largos: { ...a.horas?.largos } }, temas_apagados: [...(a.temas_apagados || [])], pedidos: Array.isArray(a.pedidos) ? [...a.pedidos] : [], canales: Array.isArray(a.canales) ? [...a.canales] : [], trozos: { ...NORMAL.trozos, ...a.trozos } };
}
const cambiado = () => E.ajustes && JSON.stringify(E.ajustes) !== E.copia;
async function cargar() {
  const [panel, ajustes] = await Promise.all([archivo('state/panel.json').catch(() => null), cambiado() ? null : archivo('ajustes.json').catch(() => null)]);
  if (panel) { E.panel = panel; E.ingresos = await abrirIngresos(panel.audiencia?.ingresos); }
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
    E.vivoHora = Date.now(); E.fallo = ''; comentarios();
    if (['inicio', 'videos'].includes(E.vista)) pintar();
  } catch (e) { E.fallo = e.message; }
  cabecera();
}
async function comentarios() {
  if (E.comentariosHora > Date.now() - 3e5 || !E.panel?.canal.id) return;
  E.comentariosHora = Date.now();
  try {
    const canal = E.panel.canal.id, r = await fetch(`https://www.googleapis.com/youtube/v3/commentThreads?part=snippet&order=time&maxResults=30&textFormat=plainText&allThreadsRelatedToChannelId=${canal}&key=${encodeURIComponent(guardado.leer('youtube'))}`);
    if (!r.ok) return;
    E.comentarios = ((await r.json()).items || []).map(x => ({ id: x.id, video: x.snippet.videoId, respuestas: x.snippet.totalReplyCount, ...x.snippet.topLevelComment.snippet })).filter(x => x.authorChannelId?.value !== canal);
    E.respuestas = await archivo('state/respuestas.json').catch(() => null) || {};
    if (E.vista === 'inicio') pintar();
  } catch { /* sin red: se reintenta luego */ }
}
/** Los ingresos viajan cifrados porque el repositorio es público; solo se abren con tu canal de avisos. */
async function abrirIngresos(sellado) {
  const canal = guardado.leer('avisos'); if (!sellado || !canal) return null;
  try {
    const datos = Uint8Array.from(atob(sellado), c => c.charCodeAt(0)), huella = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('ingresos:' + canal));
    const clave = await crypto.subtle.importKey('raw', huella, 'AES-GCM', false, ['decrypt']);
    return JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: datos.slice(0, 12) }, clave, datos.slice(12))));
  } catch { return null; }
}
function cabecera() {
  const b = document.getElementById('directo'), on = E.vivoHora > Date.now() - 15e4;
  b.classList.toggle('on', on);
  b.lastElementChild.textContent = on ? 'En directo' : guardado.leer('youtube') ? (E.fallo ? 'Con fallo' : 'Conectando') : 'Activar directo';
  if (E.panel) {
    const H = +fecha(Date.now(), { hour: 'numeric', hourCycle: 'h23' });
    document.getElementById('canal').textContent = H < 6 ? 'Buenas noches' : H < 14 ? 'Buenos días' : H < 21 ? 'Buenas tardes' : 'Buenas noches';
    document.getElementById('fresco').textContent = on ? `Al día, ${hace(E.vivoHora)}` : `Visto ${hace(E.panel.fecha)}`;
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

// ---------- Órdenes ----------
async function lanzar(archivo, inputs, texto) {
  if (!guardado.leer('token')) { document.getElementById('hoja').close(); llevarA('llave-token'); avisar('Primero conecta tu GitHub'); return false; }
  try { await gh(`/actions/workflows/${archivo}/dispatches`, { method: 'POST', body: JSON.stringify({ ref: 'main', ...(inputs && { inputs }) }) }); avisar(texto); setTimeout(trabajos, 5000); setTimeout(cargar, 12e4); return true; }
  catch (x) { avisar(x.message); return false; }
}
const alPulsar = f => async e => { const b = e.currentTarget; b.disabled = true; try { await f(b); } finally { b.disabled = false; } };
async function pedir(pedido) {                           // se apunta en ajustes.json: si hoy no queda voz, se crea en cuanto vuelva
  if (!guardado.leer('token')) { document.getElementById('hoja').close(); llevarA('llave-token'); avisar('Primero conecta tu GitHub'); return false; }
  const id = 'ped-' + Date.now().toString(36), hay = !E.panel.voz.agotada, antes = E.ajustes.pedidos;
  E.ajustes.pedidos = [...antes, { id, ...pedido }].slice(-40);
  try { await persistir(); } catch (x) { E.ajustes.pedidos = antes; avisar(x.message); return false; }
  if (hay && !E.ajustes.pausado) await lanzar(pedido.forma === 'long' ? 'largos.yml' : 'auto_youtube.yml', { dry_run: 'false', cuando: 'programado' }, '¡Apuntado! Lo estoy creando y saldrá a su mejor hora.');
  else avisar(E.ajustes.pausado ? 'Apuntado. Se creará cuando quites la pausa.' : '¡Apuntado! Se crea en cuanto vuelva la voz, desde las 9:17.');
  pintar.forzar = true; pintar(); return true;
}
const enCola = () => E.ajustes.pedidos.filter(o => (E.panel.pedidos?.[o.id]?.estado || 'espera') === 'espera');
const textoPedido = o => o.como ? `Otro como «${mayuscula(E.panel.videos.find(v => v.id === o.como)?.title || 'uno de tus vídeos')}»` : o.idea;

// ---------- Piezas ----------
const titulo = (t, sub) => [h('h2', {}, t), sub && h('p', { clase: 'sub' }, sub)];
const nombre = red => h('span', { clase: 'nombre' }, sello(red), REDES[red]);
function notaDe(x) {
  if (x == null) return null;
  const p = Math.round((Math.exp(x) - 1) * 100);
  return h('span', { clase: 'nota ' + (p > 8 ? 'sube' : p < -8 ? 'baja' : '') }, p > 8 ? `${p} % mejor de lo normal` : p < -8 ? `${-p} % peor de lo normal` : 'Como siempre');
}
function foto(v, cifra) {
  const id = /^[\w-]{11}$/.test(v.youtube_id || '') && v.networks.youtube ? v.youtube_id : null, otras = v.form === 'long' ? ['mqdefault'] : ['oar2', 'hqdefault'];
  return h('span', { clase: 'foto' }, id && h('img', { src: `https://i.ytimg.com/vi/${id}/${otras.shift()}.jpg`, alt: '', loading: 'lazy', onerror() { const o = otras.shift(); o ? this.src = `https://i.ytimg.com/vi/${id}/${o}.jpg` : this.remove(); } }), cifra != null && h('b', {}, cifra));
}
const mayuscula = t => t.charAt(0).toUpperCase() + t.slice(1);
function cartel(v, red = 'todas', detalle = false) {
  const nueva = E.base && E.vivo[v.youtube_id] ? E.vivo[v.youtube_id].views - (E.base.videos[v.youtube_id]?.views ?? 0) : 0;
  return h('button', { clase: 'cartel' + (v.form === 'long' ? ' largo' : ''), type: 'button', onclick: () => ficha(v) }, foto(v, programado(v) ? 'Pronto' : corto(visitas(v, red))), h('strong', {}, mayuscula(v.title)),
    detalle && red === 'todas' && h('span', { clase: 'vistas' }, Object.keys(REDES).filter(r => cifras(v, r)?.views != null).map(r => h('span', {}, sello(r), corto(cifras(v, r).views)))),
    nueva > 0 && h('span', { clase: 'nota sube' }, `+${num(nueva)} ahora`), detalle && notaDe(red === 'todas' ? v.score : v.networks[red]?.mark));
}
function ficha(v) {
  const d = document.getElementById('hoja'), redes = Object.keys(REDES).filter(r => v.networks[r] || v.plan?.[r]);
  const filas = [['Visitas', 'views'], ['Me gusta', 'likes'], ['Comentarios', 'comments'], ['Compartidos', 'shares'], ['Guardados', 'saves'], ['Segundos que lo miran', 'watch']];
  const dato = (r, k) => { const n = cifras(v, r); return n?.views == null ? null : k === 'watch' && !n[k] ? null : n[k]; };
  d.replaceChildren(h('div', { clase: 'dentro' },
    h('div', { clase: 'cab' + (v.form === 'long' ? ' largo' : ''), }, h('div', { clase: 'cartel' + (v.form === 'long' ? ' largo' : '') }, foto(v)), h('div', {}, h('h2', {}, mayuscula(v.title)), notaDe(v.score) || h('span', { clase: 'nota' }, programado(v) ? 'Aún no ha salido' : 'Muy nuevo para puntuarlo'))),
    h('table', { clase: 'tabla' }, h('thead', {}, h('tr', {}, h('th', {}), redes.map(r => h('th', { 'aria-label': REDES[r] }, sello(r))))),
      h('tbody', {}, filas.map(([t, k]) => redes.some(r => dato(r, k) != null) && h('tr', {}, h('th', {}, t), redes.map(r => { const x = dato(r, k); return h('td', {}, x == null ? '–' : k === 'watch' ? x.toFixed(0) : num(x)); }))),
        h('tr', {}, h('th', {}, programado(v) ? 'Sale' : 'Salió'), redes.map(r => { const t = v.networks[r]?.sent || v.plan?.[r]; return h('td', {}, t ? [cuando(t), h('br'), horaDe(t)] : '–'); })))),
    h('div', { clase: 'pila' }, redes.map(r => { const u = seguro(cifras(v, r)?.url); return u && h('a', { clase: 'boton', href: u, target: '_blank', rel: 'noopener' }, 'Ver en ' + REDES[r]); })),
    v.piece && h('p', { clase: 'suave', style: 'margin-top:14px' }, `Es una historia de «${mayuscula(E.panel.videos.find(x => x.id === v.piece)?.title || 'un vídeo largo')}».`),
    programado(v) ? cambiarlo(v, d) : !v.piece && h('button', { clase: 'boton amarillo', style: 'margin-top:12px', type: 'button', onclick: alPulsar(async () => { if (await pedir({ forma: v.form, como: v.id })) d.close(); }) }, 'Haz otro como este'),
    aguante(v),
    v.text && [h('h3', { style: 'margin:22px 0 6px' }, 'La historia'), h('p', {}, v.text)],
    (v.field || v.sound) && h('p', { clase: 'suave', style: 'margin-top:12px' }, v.field && `Tema: ${v.field}. `, v.sound && `Música: ${v.sound}.`),
    h('button', { clase: 'boton fuerte', style: 'margin-top:20px', type: 'button', onclick: () => d.close() }, 'Cerrar')));
  d.showModal(); d.scrollTop = 0;
}

/** Cambiar el título, moverlo o cancelarlo antes de que salga. */
function cambiarlo(v, d) {
  if (E.panel.permisos?.cambiar === false && !v.piece) return h('div', { clase: 'leccion probar', style: 'margin-top:18px' }, h('h3', {}, 'Cambiar este vídeo'), h('p', {}, 'Para moverlo, cancelarlo o ponerle otro título, YouTube pide un permiso más. Se da una sola vez.'), h('button', { clase: 'boton', style: 'margin-top:12px', type: 'button', onclick() { d.close(); llevarA('permisos-youtube'); } }, 'Dar el permiso'));
  const futuras = Object.values(v.plan).filter(t => new Date(t) > Date.now()).sort(), dos = n => String(n).padStart(2, '0'), local = t => { const x = new Date(t); return `${x.getFullYear()}-${dos(x.getMonth() + 1)}-${dos(x.getDate())}T${dos(x.getHours())}:${dos(x.getMinutes())}`; };
  const tit = h('input', { type: 'text', maxlength: 100, value: mayuscula(v.title), 'aria-label': 'Título' }), hora = h('input', { type: 'datetime-local', value: local(futuras[0]), min: local(Date.now() + 9e5), 'aria-label': 'Cuándo sale' });
  const orden = (accion, valor, texto) => lanzar('cambios.yml', { accion, video: v.id, valor }, texto);
  let seguroQue = false;
  return h('div', { clase: 'cambiar' }, h('h3', {}, 'Antes de que salga'), !v.piece && h('p', { clase: 'suave' }, 'Para verlo, abre «Ver en YouTube» con la cuenta del canal.'),
    h('label', {}, 'Título', tit), h('button', { clase: 'boton', type: 'button', onclick: alPulsar(async () => { const t = tit.value.trim(); if (t.length < 3 || t === mayuscula(v.title)) return avisar('Escribe un título distinto'); if (await orden('titulo', t, 'Cambiando el título. Tarda un minuto.')) { v.title = t; d.close(); pintar(); } }) }, 'Cambiar el título'),
    h('label', {}, 'Cuándo sale', hora), h('button', { clase: 'boton', type: 'button', onclick: alPulsar(async () => { const t = new Date(hora.value); if (!(t > Date.now() + 9e5)) return avisar('Elige una hora que aún no haya pasado'); if (await orden('mover', t.toISOString(), 'Moviéndolo en todas las redes. Tarda un minuto.')) { const salto = t - new Date(futuras[0]); for (const r in v.plan) if (new Date(v.plan[r]) > Date.now()) v.plan[r] = new Date(+new Date(v.plan[r]) + salto).toISOString(); d.close(); pintar(); } }) }, 'Moverlo'),
    h('button', { clase: 'boton peligro', type: 'button', onclick: alPulsar(async b => { if (!seguroQue) { seguroQue = true; b.textContent = 'Toca otra vez para que no salga'; return; } if (await orden('cancelar', '', 'Cancelándolo. Se queda en privado en tu canal.')) { v.plan = {}; d.close(); pintar(); } }) }, 'Que no salga'));
}
/** En qué momento del vídeo se va la gente. */
function aguante(v) {
  const x = v.retencion; if (!x) return null;
  const c = x.curva || [], W = 600, A = 150, max = Math.max(1, ...c), pt = c.map((y, i) => [i / Math.max(1, c.length - 1) * W, A - y / max * (A - 12)]), dibujo = 'M' + pt.map(q => q.map(n => n.toFixed(1)).join(' ')).join('L');
  return [h('h3', { style: 'margin:24px 0 8px' }, 'Cuánto aguantan'), h('div', { clase: 'aguante' }, c.length > 3 && s('svg', { viewBox: `0 0 ${W} ${A}`, role: 'img', 'aria-label': 'Gente que sigue viendo el vídeo, del principio al final' }, s('path', { d: `${dibujo}V${A}H0Z`, fill: '#9fb0f2', opacity: .45 }), s('path', { d: dibujo, fill: 'none', stroke: 'var(--indigo)', 'stroke-width': 5, 'stroke-linejoin': 'round' })),
    x.se_quedan != null && h('p', {}, `De cada 100 personas a las que les sale, ${Math.round(x.se_quedan)} se quedan a verlo.`),
    h('p', {}, `De media lo ven ${num(x.media_s)} segundos, el ${num(x.porcentaje)} % del vídeo.`, x.pasan_del_arranque != null && ` ${Math.min(100, x.pasan_del_arranque)} de cada 100 pasan de los primeros segundos.`),
    x.caida_s != null && h('p', {}, h('b', {}, `Donde más gente se va: segundo ${num(x.caida_s)}. `), x.frase && `Justo al oír «${x.frase}…».`),
    x.suscriptores > 0 && h('p', {}, `Te ha dado ${num(x.suscriptores)} suscriptores.`))];
}

// ---------- La calle ----------
const CIELOS = [[0, '#1b2060', '#5b4fb0', 1], [7, '#5a6fd0', '#ffc2a1', 1], [9, '#6db6ff', '#d9efff', 0], [17, '#5a5fc4', '#ffab7d', 1], [19, '#2b2f86', '#b0609f', 1], [21, '#1b2060', '#5b4fb0', 1]];
function calle() {
  const H = +fecha(Date.now(), { hour: 'numeric', hourCycle: 'h23' }), [, c1, c2, noche] = CIELOS.findLast(c => H >= c[0]);
  const vids = E.panel.videos.filter(v => !programado(v)).slice(0, 34), max = Math.log(2 + Math.max(...vids.map(v => visitas(v, 'todas')), 1));
  const casas = [[4, 74, 128, 3, 3, noche ? '#ff8a7a' : '#ff9c8c'], [80, 54, 168, 2, 5, noche ? '#5d68d8' : '#7f8bf0'], [136, 80, 112, 3, 3, noche ? '#f2b84b' : '#ffcb5c'], [218, 56, 152, 2, 4, noche ? '#3fae9f' : '#5cc9b9'], [276, 74, 122, 3, 2, noche ? '#c678c9' : '#dd97df'], [352, 44, 142, 1, 1, noche ? '#5d68d8' : '#7f8bf0']];
  const suelo = 214, dib = [], huecos = [];
  for (const [x, w, a, cols, filas, color] of casas) {
    const y = suelo - a, m = (w - cols * 14) / (cols + 1);
    dib.push(s('rect', { x, y, width: w, height: a, fill: color }), s('rect', { x: x - 3, y: y - 5, width: w + 6, height: 8, rx: 2, fill: '#1f255944' }));
    for (let f = 0; f < filas; f++) for (let c = 0; c < cols; c++) huecos.push([x + m + c * (14 + m), y + 14 + f * 28]);
    dib.push(s('rect', { x: x + w / 2 - 7, y: suelo - 25, width: 14, height: 25, rx: 7, fill: '#1f2559' }), s('rect', { x: x + w / 2 - 7, y: suelo - 12, width: 14, height: 12, fill: '#1f2559' }));
  }
  const luces = huecos.map(([x, y], i) => {
    const v = vids[i], fuerza = v ? .35 + .65 * Math.log(2 + visitas(v, 'todas')) / max : 0;
    return s('g', {}, s('rect', { x, y, width: 14, height: 18, rx: 3, fill: '#2a2f70' }), ...(v ? [s('rect', { x, y, width: 14, height: 18, rx: 3, fill: '#ffe08a', opacity: fuerza.toFixed(2) }), ...(fuerza > .93 ? [s('rect', { x: x - 3, y: y - 3, width: 20, height: 24, rx: 5, fill: 'none', stroke: '#fff3c4', 'stroke-width': 1.6, opacity: .9 })] : [])] : []), s('path', { d: `M${x + 7} ${y}v18M${x - 1} ${y + 18}h16`, stroke: '#1f255966', 'stroke-width': 1.4 }));
  });
  const lienzo = s('svg', { viewBox: '0 0 400 236', role: 'img', 'aria-label': `Una calle con ${vids.length} ventanas encendidas, una por cada vídeo` },
    noche ? s('g', {}, s('circle', { cx: 352, cy: 22, r: 15, fill: '#fff3c4' }), ...[[30, 20], [96, 8], [160, 34], [206, 14], [262, 26], [310, 6], [388, 40]].map(([x, y]) => s('circle', { cx: x, cy: y, r: 1.5, fill: '#fff', opacity: .8 }))) : s('g', {}, s('circle', { cx: 352, cy: 24, r: 17, fill: '#ffd84d' }), s('path', { d: 'M18 34a10 10 0 0 1 18-6 12 12 0 0 1 22 4 8 8 0 0 1 0 14H22a7 7 0 0 1-4-12z', fill: '#fff', opacity: .9 })),
    ...dib, ...luces, s('rect', { x: 0, y: suelo, width: 400, height: 22, fill: '#1f2559' }), s('path', { d: 'M10 225h380', stroke: '#ffc93c', 'stroke-width': 2, 'stroke-dasharray': '16 14', opacity: .7 }),
    // el autobús de medianoche, su historia más querida
    s('g', { transform: 'translate(214 186)' }, s('rect', { x: 0, y: 0, width: 74, height: 30, rx: 7, fill: '#ff5d73' }), ...[6, 23, 40].map(x => s('rect', { x, y: 6, width: 14, height: 11, rx: 2.5, fill: '#ffe9ad' })), s('rect', { x: 58, y: 6, width: 11, height: 18, rx: 2.5, fill: '#bfe3ff' }), s('circle', { cx: 16, cy: 31, r: 6, fill: '#11153f' }), s('circle', { cx: 56, cy: 31, r: 6, fill: '#11153f' }), s('path', { d: 'M74 20l30-7v18z', fill: '#ffe9ad', opacity: noche ? .5 : 0 })),
    s('g', {}, s('path', { d: 'M134 214v-62q0-10 10-10h5', stroke: '#11153f', 'stroke-width': 3.4, fill: 'none', 'stroke-linecap': 'round' }), ...(noche ? [s('circle', { cx: 150, cy: 148, r: 17, fill: '#ffc93c', opacity: .32 })] : []), s('circle', { cx: 150, cy: 147, r: 5.5, fill: '#ffc93c' })));
  lienzo.addEventListener('click', e => {               // vale tocar cerca: se abre la ventana encendida más próxima
    const c = lienzo.getBoundingClientRect(), x = (e.clientX - c.left) / c.width * 400, y = (e.clientY - c.top) / c.height * 236;
    const cerca = huecos.slice(0, vids.length).map(([a, b], i) => [Math.hypot(a + 7 - x, b + 9 - y), i]).sort((a, b) => a[0] - b[0])[0];
    if (cerca && cerca[0] < 40) ficha(vids[cerca[1]]);
  });
  const hoy = Object.keys(REDES).reduce((t, r) => t + hoyGanadas(r), 0);
  return [h('section', { clase: 'calle', style: `--c1:${c1};--c2:${c2};--sobre:${noche ? '#fff' : '#1f2559'}` }, h('div', { clase: 'texto' }, h('div', { clase: 'cifra' }, num(total('todas'))), h('p', {}, 'visitas', hoy > 0 && h('span', { clase: 'hoy' }, `+${num(hoy)} hoy`))), lienzo),
    h('p', { clase: 'pie' }, 'Cada ventana encendida es un vídeo tuyo. Cuanto más brilla, más se ha visto. Tócalas.')];
}

// ---------- Inicio ----------
function inicio() {
  const p = E.panel, futuros = p.videos.flatMap(v => Object.entries(v.plan || {}).filter(([, t]) => new Date(t) > Date.now()).map(([r, t]) => ({ v, r, t }))).sort((a, b) => a.t < b.t ? -1 : 1);
  const grupos = new Map(); for (const x of futuros) grupos.set(x.v.id, [...(grupos.get(x.v.id) || []), x]);
  const dias = Object.entries(p.dias).slice(-10), sumas = dias.map(([, d]) => (d.youtube || 0) + (d.tiktok || 0) + (d.instagram || 0));
  const mejores = [...p.videos].filter(v => v.form === 'short').sort((a, b) => visitas(b, 'todas') - visitas(a, 'todas')).slice(0, 8);
  const fallos = (E.trabajos || []).filter(r => r.conclusion === 'failure' && /^(Shorts|Vídeos largos)$/.test(r.name) && Date.now() - new Date(r.created_at) < 432e5).length;
  return [calle(),
    h('div', { clase: 'redes' }, Object.keys(REDES).map(r => h('button', { clase: 'red ' + r, type: 'button', onclick: () => { E.filtro.red = r; ir('videos'); } }, sello(r), h('span', {}, REDES[r]), h('b', { clase: 'cifra' }, r !== 'youtube' && !p.resumen.short?.[r] ? '–' : corto(total(r))),
      h('small', {}, r === 'youtube' ? `${corto(E.canalVivo?.suscriptores ?? p.canal.suscriptores)} te siguen` : !p.resumen.short?.[r] ? 'Datos en camino' : 'visitas')))),
    !guardado.leer('token') && h('div', { clase: 'estreno' }, h('h2', {}, 'Ponte al mando'), h('p', {}, 'Conecta la app con tu GitHub y podrás decidir cuántos vídeos salen, a qué hora y crear uno cuando quieras.'), h('button', { clase: 'boton', type: 'button', onclick: () => llevarA('llave-token') }, 'Conectar ahora')),
    p.permisos?.subir === false && h('button', { clase: 'alerta', style: 'border:0;width:100%;text-align:left', type: 'button', onclick: () => llevarA('permisos-youtube') }, 'YouTube no deja subir vídeos: hay que arreglar el permiso. Toca para ver cómo.'),
    E.ajustes.pausado && h('p', { clase: 'alerta' }, 'El canal está en pausa. Lo que ya estaba programado sale, pero no se crea nada nuevo.'),
    p.voz.agotada ? h('p', { clase: 'alerta' }, 'Por hoy se ha acabado la voz gratis. Mañana a las 9:00 vuelve y se crean los vídeos del día.') : fallos > 0 && h('p', { clase: 'alerta' }, `${fallos === 1 ? 'Un vídeo no ha salido' : `${fallos} vídeos no han salido`} hoy a la primera. Se vuelve a intentar solo.`),
    titulo('Lo próximo que sale'),
    h('div', { clase: 'hoja' }, grupos.size ? [...grupos.values()].slice(0, 6).map(g => h('button', { clase: 'fila tocar', type: 'button', onclick: () => ficha(g[0].v) }, h('div', { clase: 'hora' }, horaDe(g[0].t)), h('div', { clase: 'crece' }, h('div', { style: 'font-weight:700' }, mayuscula(g[0].v.title)), h('div', { clase: 'junto suave' }, mayuscula(cuando(g[0].t)), g.map(x => sello(x.r)))))) : h('p', {}, 'Nada por ahora. Cada mañana, desde las 9:17, se crean los vídeos del día y aparecen aquí con su hora.')),
    enCola().length > 0 && h('div', { clase: 'hoja', style: 'margin-top:12px' }, h('h3', {}, 'Tus pedidos'), enCola().map(o => h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, h('div', { style: 'font-weight:700' }, textoPedido(o)), h('div', { clase: 'suave' }, o.forma === 'long' ? 'Vídeo largo, en cola' : 'Corto, en cola'))))),
    titulo('Tus vídeos estrella'), h('div', { clase: 'cartelera' }, mejores.map(v => cartel(v))),
    sumas.filter(Boolean).length > 1 && [titulo('Visitas de cada día'), h('div', { clase: 'hoja grafica' }, columnas(sumas, dias.map(([d]) => +d.slice(8))))],
    dicen(), dinero()];
}
function dicen() {
  if (!guardado.leer('youtube')) return [titulo('Lo que te dicen'), h('div', { clase: 'hoja' }, h('p', {}, 'Activa el directo y verás aquí los comentarios de YouTube, con una respuesta preparada para cada uno.'), h('button', { clase: 'boton', style: 'margin-top:12px', type: 'button', onclick: () => llevarA('llave-youtube') }, 'Activar'))];
  const c = E.comentarios; if (!c) return null;
  return [titulo('Lo que te dicen'), h('div', { clase: 'hoja' }, c.length ? c.slice(0, 8).map(x => { const idea = E.respuestas[x.id], v = E.panel.videos.find(y => y.youtube_id === x.video);
    return h('div', { clase: 'dicho' }, h('p', { clase: 'suave' }, `${x.authorDisplayName}, ${hace(x.publishedAt)}`, v && ` en «${mayuscula(v.title)}»`), h('p', {}, x.textDisplay), x.respuestas > 0 ? h('span', { clase: 'nota sube' }, 'Respondido') : idea && h('p', { clase: 'idea' }, idea),
      h('div', { clase: 'junto' }, idea && !x.respuestas && h('button', { clase: 'chip', type: 'button', async onclick() { try { await navigator.clipboard.writeText(idea); avisar('Copiada. Ahora toca «Responder» y pégala.'); } catch { avisar('No se ha podido copiar'); } } }, 'Copiar respuesta'), h('a', { clase: 'chip', href: `https://www.youtube.com/watch?v=${encodeURIComponent(x.video)}&lc=${encodeURIComponent(x.id)}`, target: '_blank', rel: 'noopener' }, 'Responder'))); }) : h('p', {}, 'Todavía no hay comentarios. En cuanto alguien escriba, saldrá aquí.'))];
}
function columnas(datos, letras) {
  const max = Math.max(1, ...datos), w = 640 / datos.length;
  return s('svg', { viewBox: '0 0 640 210', role: 'img', 'aria-label': 'Visitas de cada día' }, datos.map((x, i) => { const a = Math.max(8, x / max * 150); return [
    s('rect', { x: i * w + w * .14, width: w * .72, y: 176 - a, height: a, rx: Math.min(12, w * .3), fill: i === datos.length - 1 ? 'var(--coral)' : '#9fb0f2' }),
    Object.assign(s('text', { x: i * w + w / 2, y: 202, 'text-anchor': 'middle' }), { textContent: letras[i] }),
    ...(x === max ? [Object.assign(s('text', { x: i * w + w / 2, y: 166 - a, 'text-anchor': 'middle', style: 'font-weight:800;fill:var(--tinta)' }), { textContent: corto(x) })] : [])]; }));
}
function meta(texto, tengo, falta, sub) {
  const p = Math.min(100, tengo / falta * 100);
  return h('div', { clase: 'meta' }, h('div', {}, h('span', {}, texto), h('b', {}, p >= 100 ? '¡Hecho!' : `${corto(tengo)} de ${corto(falta)}`)), h('div', { clase: 'barra' }, h('i', { clase: p >= 100 ? 'ok' : '', style: `width:${Math.max(3, p)}%` })), sub && h('p', { clase: 'suave' }, sub));
}
/** Una fecha si el ritmo da; si no, cuánto haría falta. */
function cuandoCobras(subs, horasV, noventa, ritmo, medidos) {
  const hd = Object.entries(E.panel.audiencia?.horas_dia || {}).sort().slice(-14), tramo = hd.length > 1 ? (new Date(hd.at(-1)[0]) - new Date(hd[0][0])) / 864e5 : 0, hora = tramo >= 3 ? Math.max(0, (hd.at(-1)[1] - hd[0][1]) / tramo) : 0;
  const caja = (t, x) => h('div', { clase: 'cobro' }, h('h3', {}, t), h('p', {}, x));
  if (medidos < 3 && tramo < 3) return caja('Cuándo cobrarás', 'Aún es pronto para decirte una fecha. En tres o cuatro días habrá ritmo suficiente para calcularla.');
  const dias = [horasV >= 3000 || noventa >= 3e6 ? 0 : null, hora > 0 ? (3000 - horasV) / hora : null, ritmo * 90 >= 3e6 ? (3e6 - noventa) / ritmo : null].filter(x => x != null && x <= 365).map(x => Math.max(0, x));
  if (subs >= 500 && dias.length) { const d = Math.min(...dias); return caja(d < 1 ? '¡Ya puedes pedirlo!' : `Hacia ${fecha(Date.now() + d * 864e5, { month: 'long', year: 'numeric' })}`, d < 1 ? 'Cumples el primer paso de YouTube. Solicítalo en YouTube Studio, en Ingresos.' : 'Es cuando llegarías al primer paso de YouTube si sigues a este ritmo. Se recalcula cada día.'); }
  return caja('A este ritmo, todavía no', `Para el primer paso hacen falta unas ${corto(3e6 / 90)} visitas al día en los cortos, y ahora llevas ${corto(ritmo)}. O unas 8 horas vistas al día en los largos, y ahora llevas ${hora.toLocaleString('es-ES', { maximumFractionDigits: 1 })}.`);
}
function dinero() {
  const p = E.panel, subs = E.canalVivo?.suscriptores ?? p.canal.suscriptores ?? 0, medidas = p.audiencia?.horas, horasV = medidas ?? (+E.ajustes.horas_vistas || 0), cambia = Date.now() >= Date.parse('2027-02-01');
  const noventa = p.audiencia?.visitas_shorts_90 ?? p.videos.filter(v => v.form === 'short' && Date.now() - new Date(v.date) < 90 * 864e5).reduce((t, v) => t + visitas(v, 'youtube'), 0);
  const ult = Object.values(p.dias).slice(-8, -1), ritmo = ult.length >= 3 ? ult.reduce((t, d) => t + (d.youtube || 0), 0) / ult.length : 0;
  const pliegue = (red, t, abierto, ...c) => h('details', { open: abierto ? '' : null }, h('summary', {}, sello(red), t), h('div', {}, c));
  const g = E.ingresos && Object.entries(E.ingresos.dias || {}).sort(), eur = x => x.toLocaleString('es-ES', { style: 'currency', currency: 'EUR' }), ganado = d => g.slice(-d).reduce((t, [, x]) => t + x, 0), top = E.ingresos && Object.entries(E.ingresos.videos || {}).sort((a, b) => b[1] - a[1]).slice(0, 5);
  return [g?.length > 0 && [titulo('Lo que ganas', 'YouTube lo da con dos o tres días de retraso'), h('div', { clase: 'hoja' }, h('div', { clase: 'cifra', style: 'font-size:2.6rem;font-weight:800;color:var(--menta)' }, eur(ganado(30))), h('p', { clase: 'suave' }, `En los últimos 30 días. Esta semana, ${eur(ganado(7))}.`), h('div', { style: 'height:12px' }), top.map(([id, x]) => h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, mayuscula(p.videos.find(v => v.youtube_id === id)?.title || 'Un vídeo antiguo')), h('b', {}, eur(x)))))],
    titulo('Lo que falta para cobrar'), cuandoCobras(subs, horasV, noventa, ritmo, ult.length),
    pliegue('youtube', 'YouTube, primer paso', true, h('p', { clase: 'suave' }, 'Desbloquea miembros, Súper gracias y tienda. Necesitas los suscriptores y una de las otras dos.'), meta('Suscriptores', subs, 500), meta('Horas vistas en largos', horasV, 3000, medidas == null ? 'Míralas en YouTube Studio y apúntalas:' : 'Solo cuentan los vídeos que siguen públicos. YouTube va con dos o tres días de retraso.'),
      medidas == null && h('input', { type: 'number', min: 0, inputmode: 'numeric', 'aria-label': 'Horas vistas', value: horasV || '', placeholder: 'Escribe tus horas', style: 'margin-top:8px', onchange(e) { E.ajustes.horas_vistas = Math.max(0, Math.round(+e.target.value) || 0); barraGuardar(); } }),
      meta('Visitas de Shorts en 90 días', noventa, 3e6, ritmo > 0 && `Al ritmo de esta semana serían ${corto(ritmo * 90)}.`)),
    pliegue('youtube', 'YouTube, cobrar por anuncios', false, h('p', { clase: 'suave' }, 'Aquí está el dinero de verdad. ' + (cambia ? '' : 'Desde el 1 de febrero de 2027 piden el doble, así que la meta ya es la nueva.')), meta('Suscriptores', subs, 1000), meta('Horas vistas en largos', horasV, 8000, !cambia && 'Hasta el 31 de enero bastan 4.000.'), meta('Visitas de Shorts en 90 días', noventa, 20e6, !cambia && 'Hasta el 31 de enero bastan 10 millones.')),
    pliegue('tiktok', 'TikTok', false, h('p', {}, 'En España no paga por visitas. Te sirve para que te conozcan, llevar gente a YouTube y atraer marcas.')),
    pliegue('instagram', 'Instagram', false, h('p', {}, 'Los Reels no pagan por visitas. Se gana con regalos y suscripciones de tus seguidores, y con marcas.'))];
}

// ---------- Vídeos ----------
function chip(texto, on, al) { return h('button', { clase: 'chip', type: 'button', 'aria-pressed': String(on), onclick: al }, texto); }
function videos() {
  const f = E.filtro, suma = (v, k) => (f.red === 'todas' ? Object.keys(REDES) : [f.red]).reduce((t, r) => t + (cifras(v, r)?.[k] || 0), 0);
  const orden = { visitas: v => visitas(v, f.red), nota: v => (f.red === 'todas' ? v.score : v.networks[f.red]?.mark) ?? -99, recientes: v => +new Date(v.date), compartidos: v => suma(v, 'shares') + suma(v, 'saves'), gusta: v => suma(v, 'likes'), aguantan: v => Math.max(0, ...Object.values(v.networks).map(n => n.watch || 0)) }[f.orden];
  const lista = E.panel.videos.filter(v => (f.red === 'todas' || v.networks[f.red] || v.plan?.[f.red]) && (f.forma === 'todos' || v.form === f.forma)).sort((a, b) => orden(b) - orden(a)), suman = lista.reduce((t, v) => t + visitas(v, f.red), 0);
  const pon = (k, x) => () => { f[k] = x; f.ver = 24; pintar.forzar = true; pintar(); }, elegir = (k, etiqueta, ops) => h('select', { 'aria-label': etiqueta, onchange: e => pon(k, e.target.value)() }, ops.map(([v, t]) => h('option', { value: v, selected: f[k] === v ? '' : null }, t)));
  return [h('h2', { style: 'margin-top:10px' }, 'Tus vídeos'), h('div', { clase: 'chips' }, chip('Todas', f.red === 'todas', pon('red', 'todas')), Object.entries(REDES).map(([r, n]) => chip([sello(r), n], f.red === r, pon('red', r)))),
    h('div', { clase: 'par' }, elegir('forma', 'Formato', [['todos', 'Cortos y largos'], ['short', 'Solo cortos'], ['long', 'Solo largos']]), elegir('orden', 'Orden', [['visitas', 'Más vistos'], ['recientes', 'Más nuevos'], ['nota', 'Mejor puntuados'], ['gusta', 'Más me gusta'], ['compartidos', 'Más compartidos'], ['aguantan', 'Más tiempo vistos']])),
    h('p', { style: 'margin:16px 2px;font-weight:700' }, `${lista.length} vídeos, ${num(suman)} visitas`),
    ['tiktok', 'instagram'].includes(f.red) && h('p', { clase: 'alerta', style: 'margin:0 0 16px' }, `${REDES[f.red]} da sus datos con retraso. Los de los vídeos nuevos tardan en aparecer.`),
    lista.length ? h('div', { clase: 'rejilla' }, lista.slice(0, f.ver).map(v => cartel(v, f.red, true))) : h('p', { clase: 'hoja' }, 'No hay ningún vídeo así. Prueba con otro filtro.'),
    lista.length > f.ver && h('button', { clase: 'boton', style: 'margin-top:18px', type: 'button', onclick() { f.ver += 24; pintar(); } }, 'Ver más'),
    Object.keys(E.panel.listas || {}).length > 0 && [titulo('Tus listas en YouTube', 'Se llenan solas para que un vídeo lleve a otro'), h('div', { clase: 'hoja' }, Object.values(E.panel.listas).map(l => h('a', { clase: 'fila', style: 'text-decoration:none;color:inherit', href: `https://www.youtube.com/playlist?list=${encodeURIComponent(l.id)}`, target: '_blank', rel: 'noopener' }, h('div', { clase: 'crece' }, h('div', { style: 'font-weight:700' }, l.titulo), h('div', { clase: 'suave' }, `${l.videos.length} vídeos`)), h('span', { clase: 'nota' }, 'Abrir'))))]];
}

// ---------- Aprende ----------
function tirantes(datos) {
  const filas = Object.entries(datos || {}).sort((a, b) => b[1][0] - a[1][0]);
  if (!filas.length) return h('p', { clase: 'suave' }, 'Se empieza a comparar cuando los vídeos cumplen un día.');
  const max = Math.max(.2, ...filas.map(([, [a]]) => Math.abs(a)));
  return filas.slice(0, 10).map(([n, [a, c]]) => { const w = Math.abs(a) / max * 50, p = Math.round((Math.exp(a) - 1) * 100);
    return h('div', { clase: 'tira' }, h('span', {}, h('span', {}, mayuscula(n.replaceAll('_', ' '))), h('span', {}, `${p > 0 ? '+' : ''}${p} %`)), h('div', { clase: 'eje' }, h('i', { style: `width:${w}%;left:${a < 0 ? 50 - w : 50}%;background:var(--${a < 0 ? 'coral' : 'menta'})` })), h('p', { clase: 'suave', style: 'margin-top:3px' }, c === 1 ? 'Con 1 vídeo' : `Con ${c} vídeos`)); });
}
function mejora() {
  const lista = [['short', 'Cortos'], ['long', 'Largos']].map(([f, n]) => [n, (E.panel.progreso?.[f] || []).slice(-10)]).filter(([, d]) => d.length);
  if (!lista.length) return null;
  return [titulo('¿Vamos a mejor?', 'Visitas de un vídeo normal en su primer día'), h('div', { clase: 'hoja' }, lista.map(([n, dias]) => { const max = Math.max(1, ...dias.map(d => d.mediana)), hechos = dias.filter(d => d.cerrado), a = hechos.at(-2), b = hechos.at(-1);
    return h('div', { clase: 'mejora' }, h('h3', {}, n), dias.map(d => h('div', { clase: 'tira' }, h('span', {}, h('span', {}, `${mayuscula(new Date(d.dia + 'T12:00').toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric' }))}, ${d.videos === 1 ? '1 vídeo' : d.videos + ' vídeos'}`), h('b', {}, num(Math.round(d.mediana)))), h('div', { clase: 'barra' }, h('i', { style: `width:${d.mediana / max * 100}%` })), h('p', { clase: 'suave', style: 'margin-top:3px' }, d.cerrado ? `El mejor, ${num(d.mejor)}` : 'Todavía sumando'))),
      h('p', { clase: 'suave', style: 'margin-top:10px' }, a && b ? (b.mediana > a.mediana * 1.1 ? 'El último día completo fue mejor que el anterior.' : b.mediana < a.mediana * .9 ? 'El último día completo fue peor que el anterior: toca corregir.' : 'El último día completo fue parecido al anterior.') : 'Con dos días completos ya se podrá comparar.')); }))];
}
function cerebro() {
  const p = E.panel, apagados = new Set(E.ajustes.temas_apagados);
  const lecciones = [['short', 'los cortos'], ['long', 'los largos']].map(([f, n]) => { const l = p.lecciones[f];
    return l && [titulo(`Lo que funciona en ${n}`, `Sacado de ${l.videos} vídeos`), h('p', { clase: 'hoja' }, l.resumen), [['repetir', 'Más de esto'], ['evitar', 'Menos de esto'], ['probar', 'Vamos a probar']].map(([k, t]) => l[k]?.length > 0 && h('div', { clase: 'leccion ' + k }, h('h3', {}, t), h('ul', {}, l[k].map(x => h('li', {}, x)))))]; });
  return [semana(), mejora(), lecciones.some(Boolean) ? lecciones : [h('h2', { style: 'margin-top:10px' }, 'Está aprendiendo'), h('p', { clase: 'hoja' }, 'Cada mañana, antes de escribir, compara los vídeos que más gustan con los que menos, en las tres redes, y saca lecciones para los de ese día.')],
    diario(), observa(), rescates(),
    titulo('Dile algo al guionista', 'Lo tiene en cuenta en cada historia nueva'),
    h('textarea', { rows: 4, maxlength: 600, style: 'background:#fff', 'aria-label': 'Indicaciones para el guionista', placeholder: 'Más historias de amor entre gente mayor, con finales que sorprendan', value: E.ajustes.indicaciones, oninput(e) { E.ajustes.indicaciones = e.target.value; barraGuardar(); } }),
    titulo('Temas de tus historias'), h('details', {}, h('summary', {}, `${p.temas.length - apagados.size} de ${p.temas.length} encendidos`), h('div', {}, h('p', { clase: 'suave', style: 'margin-bottom:12px' }, 'Toca los que no quieras y dejarán de salir.'), h('div', { clase: 'temas' }, p.temas.map(t => chip(mayuscula(t), !apagados.has(t), () => { apagados.has(t) ? apagados.delete(t) : apagados.add(t); E.ajustes.temas_apagados = p.temas.filter(x => apagados.has(x)); pintar(); }))))),
    titulo('Qué gusta más', 'Comparado con lo normal en tu canal'),
    [['mecanismo', 'De qué va la historia', true], ['field', 'Temas'], ['titulo', 'Títulos'], ['arranque', 'Cómo empieza la historia'], ['protagonista', 'Quién protagoniza'], ['duracion', 'Cuánto dura'], ['style', 'Formas de contarlo'], ['sound', 'Músicas'], ['hora', 'A qué hora sale'], ['dia', 'Qué día sale']].map(([k, t, a]) => h('details', { open: a ? '' : null }, h('summary', {}, t), h('div', {}, tirantes(p.ventajas.short?.[k])))),
    canales(),
    p.tendencias.short?.length > 0 && [titulo('Triunfan en otros canales', 'Canales pequeños que han pegado un salto'), h('div', { clase: 'hoja' }, [...p.tendencias.short].sort((a, b) => b.vistas - a.vistas).slice(0, 8).map(t => h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, t.titulo), h('b', {}, corto(t.vistas)))))]];
}

function semana() {
  const w = E.panel.semana; if (!w) return null;
  const c = w.cifras, cambio = c.visitas_antes > 50 ? Math.round((c.visitas / c.visitas_antes - 1) * 100) : null;
  return [h('h2', { style: 'margin-top:10px' }, 'Tu semana'), h('div', { clase: 'semana' }, h('h3', {}, w.titular),
    h('div', { clase: 'trio' }, [[corto(c.visitas), 'visitas'], [(c.suscriptores > 0 ? '+' : '') + num(c.suscriptores), 'suscriptores'], [num(c.videos), 'vídeos']].map(([n, t]) => h('div', {}, h('b', { clase: 'cifra' }, n), h('span', {}, t)))),
    cambio != null && h('p', {}, cambio >= 0 ? `Un ${cambio} % más que la semana anterior.` : `Un ${-cambio} % menos que la semana anterior.`), c.dias_medidos < 7 && h('p', {}, `Solo hay ${c.dias_medidos === 1 ? 'un día medido' : c.dias_medidos + ' días medidos'}: la del domingo que viene será más fiable.`)),
    [['repetir', 'Lo bueno', w.bien], ['evitar', 'Lo malo', w.mal], ['probar', 'Lo que va a cambiar', w.cambio]].map(([k, t, x]) => x && h('div', { clase: 'leccion ' + k }, h('h3', {}, t), h('p', {}, x)))];
}
function diario() {
  const dias = [...(E.panel.diario || [])].reverse(); if (!dias.length) return null;
  const tipos = [['nuevo', 'Nuevo', 'probar'], ['confirmado', 'Confirmado', 'repetir'], ['descartado', 'Ya no lo cree', 'evitar']];
  return [titulo('Su diario', 'Lo que descubre, confirma o descarta cada día'), h('div', { clase: 'hoja' }, dias.slice(0, 8).map(d => h('div', { clase: 'dicho' }, h('p', { clase: 'suave' }, `${mayuscula(cuando(d.fecha + 'T12:00'))}, ${d.formato === 'long' ? 'largos' : 'cortos'}`),
    tipos.flatMap(([k, t, c]) => (d[k] || []).map(x => h('p', {}, h('span', { clase: 'marca ' + c }, t), ' ', x))))))];
}
function observa() {
  const o = E.panel.observa; if (!o) return null;
  const cosas = [['visitas', 'visitas, en las tres redes'], ['videos', 'vídeos con más de un día'], ['gestos', 'me gusta, compartidos y guardados'], ['comentarios', 'comentarios'], ['curvas', 'vídeos en los que sabe cuándo se va la gente'], ['horas', 'horas midiendo cuándo te ven'], ['titulos', 'títulos cambiados para comparar'], ['canales', 'canales que sigues'], ['decisiones', 'decisiones tuyas']];
  return [titulo('Todo lo que observa', 'Cada tarde lo junta y saca conclusiones'), h('div', { clase: 'mirando' }, cosas.map(([k, t]) => h('div', { clase: o[k] ? '' : 'vacio' }, h('b', { clase: 'cifra' }, corto(o[k] || 0)), h('span', {}, t))))];
}
function rescates() {
  const lista = Object.entries(E.panel.rescates || {}).sort((a, b) => a[1].fecha < b[1].fecha ? 1 : -1); if (!lista.length) return null;
  const dicho = { mejor: ['sube', 'Ha mejorado'], igual: ['', 'Sigue igual'], peor: ['baja', 'No ha servido'] };
  return [titulo('Segunda oportunidad', 'Vídeos que no arrancaban y ahora llevan otro título'), h('div', { clase: 'hoja' }, lista.slice(0, 6).map(([, x]) => { const [c, t] = dicho[x.resultado] || ['', 'Midiendo'];
    return h('div', { clase: 'dicho' }, h('p', { clase: 'suave', style: 'text-decoration:line-through' }, x.antes), h('p', { style: 'font-weight:700' }, x.despues), h('p', { clase: 'suave' }, x.porque), h('div', { clase: 'junto' }, h('span', { clase: 'nota ' + c }, t), h('span', { clase: 'suave' }, `Tenía ${num(x.visitas_antes)} visitas y ha sumado ${num(x.visitas_despues || 0)}.`))); }))];
}
function canales() {
  const a = E.ajustes, sabe = E.panel.canales || {}, campo = h('input', { type: 'text', 'aria-label': 'Canal de YouTube', placeholder: '@nombredelcanal', autocapitalize: 'off', spellcheck: 'false' });
  const sumar = () => { const m = campo.value.trim().match(/@[\w.\-·]{3,40}/); if (!m) return avisar('Escribe el nombre con @, como sale en YouTube'); if (a.canales.includes(m[0])) return avisar('Ya lo sigues'); if (a.canales.length >= 12) return avisar('Como mucho, 12 canales'); a.canales.push(m[0]); pintar.forzar = true; pintar(); };
  return [titulo('Canales que sigues', 'Aprende de lo que mejor les va, sin copiar ninguna historia'), h('div', { clase: 'hoja' }, h('div', { clase: 'sumar' }, campo, h('button', { clase: 'boton', type: 'button', onclick: sumar }, 'Añadir')),
    a.canales.map(c => { const x = sabe[c]; return h('details', { clase: 'canal' }, h('summary', {}, x?.nombre || c, x?.suscriptores > 0 && h('span', { clase: 'suave', style: 'font:500 .9rem Figtree' }, `${corto(x.suscriptores)} suscriptores`)), h('div', {},
      x?.videos?.length ? x.videos.map(v => h('a', { clase: 'fila', style: 'text-decoration:none;color:inherit;font-weight:500', href: `https://www.youtube.com/watch?v=${encodeURIComponent(v.id)}`, target: '_blank', rel: 'noopener' }, h('div', { clase: 'crece' }, v.titulo, h('div', { clase: 'suave' }, `${corto(v.vistas)} visitas, ${v.corto ? 'corto' : 'largo'}`)), h('span', { clase: 'nota sube' }, `×${v.veces.toLocaleString('es-ES')}`))) : h('p', { clase: 'suave' }, x?.error || (x ? 'Ningún vídeo suyo destaca ahora mismo.' : 'Se estudia esta noche, sobre las 19:40.')),
      h('button', { clase: 'boton peligro', style: 'margin-top:12px', type: 'button', onclick() { a.canales = a.canales.filter(y => y !== c); pintar.forzar = true; pintar(); } }, 'Dejar de seguir'))); }))];
}

// ---------- Horas ----------
function calendario() {
  const p = E.panel, a = E.ajustes, clave = t => new Intl.DateTimeFormat('en-CA', { timeZone: ESPANA }).format(new Date(t)), dias = [-2, -1, 0, 1, 2, 3, 4], el = clave(Date.now() + E.dia * 864e5), futuro = E.dia >= 0;
  const grupos = new Map();
  for (const v of p.videos) for (const r of Object.keys(REDES)) { const t = v.networks[r]?.sent || v.plan?.[r]; if (t && clave(t) === el) grupos.set(v.id, [...(grupos.get(v.id) || []), { v, r, t }]); }
  const lista = [...grupos.values()].map(g => g.sort((x, y) => x.t < y.t ? -1 : 1)).sort((x, y) => x[0].t < y[0].t ? -1 : 1), solo = a.solo?.[el] || {};
  const quiere = { short: Math.max(...Object.values({ ...a.shorts, ...solo.shorts })), long: solo.largos?.youtube ?? a.largos.youtube }, hay = f => lista.filter(g => g[0].v.form === f && !g[0].v.piece && !g[0].v.order).length;
  const faltan = futuro && !a.pausado ? [[quiere.short - hay('short'), 'corto', 'cortos'], [quiere.long - hay('long'), 'largo', 'largos']].filter(([n]) => n > 0).map(([n, u, m]) => `${n} ${n === 1 ? u : m}`) : [];
  return [h('div', { clase: 'dias' }, dias.map(d => { const t = Date.now() + d * 864e5; return h('button', { type: 'button', 'aria-pressed': String(d === E.dia), onclick() { E.dia = d; pintar.forzar = true; pintar(); } }, h('span', {}, d === 0 ? 'hoy' : fecha(t, { weekday: 'short' })), h('b', {}, fecha(t, { day: 'numeric' }))); })),
    h('div', { clase: 'hoja', style: 'margin-top:12px' }, lista.map(g => h('button', { clase: 'fila tocar', type: 'button', onclick: () => ficha(g[0].v) }, h('div', { clase: 'hora' }, horaDe(g[0].t)), h('div', { clase: 'crece' }, h('div', { style: 'font-weight:700' }, mayuscula(g[0].v.title)), h('div', { clase: 'junto suave' }, g[0].v.form === 'long' ? 'Largo' : g[0].v.piece ? 'Trozo' : 'Corto', g.map(x => sello(x.r)))))),
      faltan.length > 0 && h('p', { clase: 'suave', style: lista.length ? 'padding-top:13px' : '' }, `Por crear: ${faltan.join(' y ')}.`), !lista.length && !faltan.length && h('p', { clase: 'suave' }, futuro ? 'No hay nada previsto.' : 'Ese día no salió nada.'))];
}
function cieloDelDia(curva, marcas) {
  const max = Math.max(1, ...curva), X = m => 20 + m / 1440 * 600, pts = curva.map((v, i) => [X(i * 60 + 30), 190 - v / max * 105]);
  const linea = pts.map(([x, y], i) => { if (!i) return `M${x} ${y}`; const [a, b] = pts[i - 1], m = (a + x) / 2; return `C${m} ${b} ${m} ${y} ${x} ${y}`; }).join('');
  const paradas = [[0, '#1b2060'], [.25, '#3b3f97'], [.34, '#ff9d7a'], [.42, '#6db6ff'], [.68, '#6db6ff'], [.76, '#ff9d7a'], [.86, '#3b3f97'], [1, '#1b2060']], hay = curva.some(Boolean), ahora = fecha(Date.now(), { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).split(':');
  return h('div', { clase: 'dia' }, s('svg', { viewBox: '0 0 640 262', role: 'img', 'aria-label': 'El día, con las horas en que te ven y en que sale cada vídeo' },
    s('defs', {}, s('linearGradient', { id: 'cielo' }, paradas.map(([o, c]) => s('stop', { offset: o, 'stop-color': c })))), s('rect', { width: 640, height: 262, fill: 'url(#cielo)' }),
    ...(hay ? [s('path', { d: `${linea}V190H${pts[0][0]}Z`, fill: '#fff', opacity: .34 }), s('path', { d: linea, fill: 'none', stroke: '#fff', 'stroke-width': 4 })] : []),
    s('rect', { y: 190, width: 640, height: 72, fill: '#1f2559' }), s('path', { d: `M${X(ahora[0] * 60 + +ahora[1])} 40V190`, stroke: '#fff', 'stroke-width': 2, 'stroke-dasharray': '4 6' }),
    [0, 6, 12, 18, 24].map(i => Object.assign(s('text', { x: Math.min(590, Math.max(46, X(i * 60))), y: 250, 'text-anchor': 'middle', fill: '#fff', style: 'font:700 18px Figtree' }), { textContent: i + ' h' })),
    marcas.map(({ t, r }) => { const [a, b] = t.split(':'); return s('circle', { cx: X(a * 60 + +b), cy: { youtube: 200, tiktok: 213, instagram: 226 }[r], r: 7, fill: { youtube: '#ff5d73', tiktok: '#35d0dd', instagram: '#d38bf5' }[r], stroke: '#1f2559', 'stroke-width': 2 }); })));
}
function horas() {
  const p = E.panel, a = E.ajustes.horas, auto = a.modo !== 'manual', curva = Array.from({ length: 24 }, (_, i) => p.curva[String(i).padStart(2, '0')] || 0), pico = curva.indexOf(Math.max(...curva));
  const lasDe = (f, r) => { const c = E.ajustes[FALTAN[f]][r] || 0; if (!c) return []; if (auto) return p.horas_recomendadas[f][r] || [];
    const l = a[FALTAN[f]][r] ||= []; while (l.length < c) l.push(['13:00', '18:00', '21:00', '16:00', '11:00', '22:30'].find(x => !l.includes(x)) || '12:00'); return l.slice(0, c); };
  const cambiar = manual => { a.modo = manual ? 'manual' : 'auto'; if (manual) for (const f of ['short', 'long']) for (const r of Object.keys(p.horas_recomendadas[f])) if (!a[FALTAN[f]][r]?.length) a[FALTAN[f]][r] = [...p.horas_recomendadas[f][r]]; pintar(); };
  const marcas = ['short', 'long'].flatMap(f => Object.keys(p.horas_recomendadas[f]).flatMap(r => lasDe(f, r).map(t => ({ t, r }))));
  const fila = (f, r) => { const l = lasDe(f, r); return l.length > 0 && h('div', { clase: 'fila ' + r }, h('div', { clase: 'crece' }, nombre(r), h('div', { clase: 'horas' }, l.map((x, i) => auto ? h('b', {}, x) : h('input', { type: 'time', value: x, 'aria-label': `${REDES[r]}, vídeo ${i + 1}`, onchange(e) { if (e.target.value) { const o = a[FALTAN[f]][r]; o[i] = e.target.value; o.splice(l.length); barraGuardar(); } } }))))); };
  return [h('h2', { style: 'margin-top:10px' }, 'Calendario'), calendario(), titulo('Tu día'), cieloDelDia(curva, marcas),
    h('p', { clase: 'pie' }, p.dias_de_curva >= 7 ? `La curva es la gente viendo tus vídeos. Cuando más, sobre las ${pico}:00. Los puntos son tus publicaciones.` : 'Los puntos son tus publicaciones. La curva de cuándo te ven se va dibujando estos días.'),
    titulo('A qué hora salen'), h('label', { clase: 'hoja', style: 'display:flex;gap:14px;align-items:center' }, h('span', { clase: 'crece' }, h('h3', {}, 'Elegir las horas por mí'), h('span', { clase: 'suave' }, auto ? 'Usa las mejores horas en España y va aprendiendo de cuándo te ven a ti.' : 'Ahora mandas tú. Toca una hora para cambiarla.')), h('input', { type: 'checkbox', clase: 'interruptor', checked: auto, onchange: e => cambiar(!e.target.checked) })),
    [['short', 'Vídeos cortos'], ['long', 'Vídeos largos']].map(([f, n]) => { const filas = Object.keys(p.horas_recomendadas[f]).map(r => fila(f, r)); return [h('h3', { style: 'margin:22px 0 10px' }, n), h('div', { clase: 'hoja' }, filas.some(Boolean) ? filas : h('p', { clase: 'suave' }, 'Ahora no se publica ninguno. Cámbialo en Mando.'))]; }),
    h('p', { clase: 'pie' }, 'Los vídeos se crean por la mañana, desde las 9:17. Si pones una hora antes de las 10:00, cuenta para el día siguiente.')];
}

// ---------- Mando ----------
const ESTADO = { success: 'Hecho', failure: 'No ha salido', cancelled: 'Cancelado', skipped: 'Sin trabajo' };
const TRABAJO = { 'Shorts': 'Crear un corto', 'Vídeos largos': 'Crear un largo', 'Informe diario': 'Aprender de los vídeos', 'Shorts anteriores a otras redes': 'Repartir a TikTok e Instagram', 'Cambios desde la app': 'Cambiar un vídeo', 'Trozos de los largos': 'Sacar un trozo de un largo', 'Mejoras del día': 'Mejorar los vídeos' };
const especiales = a => Object.entries(a.solo || {}).filter(([dia]) => dia >= new Date().toLocaleDateString('sv-SE', { timeZone: 'Europe/Madrid' })).map(([dia, x]) => {
  const cortos = Math.max(...Object.values({ ...a.shorts, ...x.shorts })), largos = x.largos?.youtube ?? a.largos.youtube;
  return `Solo el ${new Date(dia + 'T12:00').toLocaleDateString('es-ES', { day: 'numeric', month: 'long' })}: ${cortos} cortos y ${largos} largos. Después, lo de siempre.`;
});
function mando() {
  const a = E.ajustes, p = E.panel, token = guardado.leer('token');
  const contador = (f, r, tope) => h('div', { clase: 'fila ' + r }, h('div', { clase: 'crece' }, nombre(r), h('div', { clase: 'moviles ' + f }, Array.from({ length: tope }, (_, i) => h('i', { clase: i < a[f][r] ? '' : 'no' })))), h('div', { clase: 'contador' },
    h('button', { type: 'button', 'aria-label': `Menos en ${REDES[r]}`, onclick() { a[f][r] = Math.max(0, a[f][r] - 1); pintar(); } }, '−'), h('output', {}, String(a[f][r])), h('button', { type: 'button', 'aria-label': `Más en ${REDES[r]}`, onclick() { a[f][r] = Math.min(tope, a[f][r] + 1); pintar(); } }, '+')));
  const voz = Math.max(...Object.values(a.shorts)) + a.largos.youtube * 3, mucho = voz > p.voz.tope * .8;
  const vivos = (E.trabajos || []).slice(0, 8);
  return [h('label', { clase: 'hoja', style: 'display:flex;gap:14px;align-items:center;margin-top:10px' }, h('span', { clase: 'crece' }, h('h3', {}, a.pausado ? 'Canal en pausa' : 'Canal en marcha'), h('span', { clase: 'suave' }, a.pausado ? 'No se crea nada nuevo.' : 'Crea y publica solo cada día.')), h('input', { type: 'checkbox', clase: 'interruptor', checked: !a.pausado, onchange(e) { a.pausado = !e.target.checked; pintar(); } })),
    ...especiales(a).map(t => h('p', { clase: 'alerta' }, t)),
    titulo('Cortos al día'), h('div', { clase: 'hoja' }, Object.keys(REDES).map(r => contador('shorts', r, 6))), titulo('Largos al día'), h('div', { clase: 'hoja' }, contador('largos', 'youtube', 3)),
    titulo('Trozos de los largos', 'Cada historia de un largo, en vertical. No gastan voz.'), h('div', { clase: 'hoja' }, contador('trozos', 'tiktok', 3), contador('trozos', 'instagram', 3), h('p', { clase: 'suave', style: 'padding-top:13px' }, p.trozos?.esperan > 0 ? `Hay ${p.trozos.esperan} historias esperando.` : 'Las primeras saldrán del próximo largo que se cree.')),
    h('div', { clase: 'hoja' }, h('div', { clase: 'meta', style: 'margin:0' }, h('div', {}, h('span', {}, 'Voz gratis que gasta tu plan'), h('b', {}, `${voz} de ${p.voz.tope}`)), h('div', { clase: 'barra' }, h('i', { clase: mucho ? 'mucho' : 'ok', style: `width:${Math.min(100, voz / p.voz.tope * 100)}%` })), h('p', { clase: 'suave' }, mucho ? 'Vas muy justo: algún día puede quedarse un vídeo sin hacer.' : 'Un corto gasta 1 y un largo 3. Llevarlo a las tres redes no gasta más.'))),
    titulo('Que lo haga solo'), h('div', { clase: 'hoja' }, [['segunda_oportunidad', 'Segunda oportunidad', 'Si un vídeo no arranca en dos días, le pone otro título.'], ['listas', 'Listas en YouTube', 'Agrupa los vídeos por tipo de historia.']].map(([k, t, x]) => h('label', { clase: 'fila' }, h('span', { clase: 'crece' }, h('b', {}, t), h('span', { clase: 'suave', style: 'display:block' }, x)), h('input', { type: 'checkbox', clase: 'interruptor', checked: a[k] !== false, onchange(e) { a[k] = e.target.checked; pintar(); } })))),
    titulo('Cuéntame una idea', 'La convierto en historia y la publico. No quita sitio a los vídeos del día.'),
    h('div', { clase: 'hoja' }, h('textarea', { rows: 3, maxlength: 500, 'aria-label': 'Tu idea', placeholder: 'Un farero jubilado y el perro que lo esperaba cada noche', value: E.idea.texto, oninput(e) { E.idea.texto = e.target.value; } }),
      h('div', { clase: 'chips', style: 'margin:12px 0;padding:0' }, [['short', 'Corto'], ['long', 'Largo']].map(([k, t]) => h('button', { clase: 'chip', style: 'background:' + (E.idea.forma === k ? '' : 'var(--cielo)'), type: 'button', 'aria-pressed': String(E.idea.forma === k), onclick() { E.idea.forma = k; pintar.forzar = true; pintar(); } }, t))),
      h('button', { clase: 'boton amarillo', type: 'button', onclick: alPulsar(async () => { const idea = E.idea.texto.trim(); if (idea.length < 8) return avisar('Cuéntame un poco más'); E.idea.texto = ''; if (!await pedir({ forma: E.idea.forma, idea })) E.idea.texto = idea; }) }, 'Crear esta historia'),
      a.pedidos.slice(-5).reverse().map(o => { const x = p.pedidos?.[o.id] || { estado: 'espera' }, v = x.video && p.videos.find(y => y.id === x.video);
        return h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, h('div', { style: 'font-weight:700' }, textoPedido(o)), x.estado === 'imposible' && h('div', { clase: 'suave' }, 'No ha salido una buena historia. Prueba a contarlo de otra forma.')), v ? h('button', { clase: 'chip', style: 'background:var(--cielo)', type: 'button', onclick: () => ficha(v) }, 'Ver') : h('span', { clase: 'nota ' + (x.estado === 'imposible' ? 'baja' : x.estado === 'hecho' ? 'sube' : '') }, { espera: 'En cola', hecho: 'Hecho', imposible: 'No salió' }[x.estado]),
          x.estado === 'espera' && h('button', { clase: 'chip', style: 'background:var(--cielo)', type: 'button', 'aria-label': 'Quitar este pedido', onclick() { a.pedidos = a.pedidos.filter(y => y.id !== o.id); pintar(); } }, 'Quitar')); })),
    titulo('Crear ahora', p.voz.agotada && 'La voz gratis de hoy se ha acabado. Vuelve a las 9:00.'),
    h('div', { clase: 'pila' }, h('button', { clase: 'boton fuerte', type: 'button', disabled: p.voz.agotada, onclick: alPulsar(() => lanzar('auto_youtube.yml', { dry_run: 'false', cuando: 'ahora' }, 'En marcha. Tu corto sale en unos 10 minutos.')) }, 'Crear un corto y publicarlo ya'),
      h('div', { clase: 'par' }, h('button', { clase: 'boton', type: 'button', disabled: p.voz.agotada, onclick: alPulsar(() => lanzar('auto_youtube.yml', { dry_run: 'false', cuando: 'programado' }, 'En marcha. Saldrá a la mejor hora libre.')) }, 'Corto a su mejor hora'), h('button', { clase: 'boton', type: 'button', disabled: p.voz.agotada, onclick: alPulsar(() => lanzar('largos.yml', { dry_run: 'false', cuando: 'ahora' }, 'En marcha. Un largo tarda más o menos una hora.')) }, 'Crear un largo')),
      h('button', { clase: 'boton', type: 'button', onclick: alPulsar(() => lanzar('pulso.yml', undefined, 'Mirando las tres redes. Listo en un minuto.')) }, 'Actualizar las visitas'),
      p.pendientes.length > 0 && h('button', { clase: 'boton', type: 'button', onclick: alPulsar(() => lanzar('replicas.yml', { cuantos: '5' }, 'Repartiendo los que faltan.')) }, `Repartir los ${p.pendientes.length} que faltan en alguna red`)),
    titulo('Qué está haciendo'),
    h('div', { clase: 'hoja' }, vivos.length ? vivos.map(r => h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, h('div', { style: 'font-weight:700' }, TRABAJO[r.name] || r.name), h('div', { clase: 'suave' }, mayuscula(hace(r.created_at)))), r.status !== 'completed' ? [h('span', { clase: 'nota sube' }, 'En ello'), token && h('button', { clase: 'chip', style: 'background:var(--cielo)', type: 'button', async onclick() { try { await gh(`/actions/runs/${r.id}/cancel`, { method: 'POST' }); avisar('Parado'); setTimeout(trabajos, 3000); } catch (x) { avisar(x.message); } } }, 'Parar')]
      : h('a', { href: seguro(r.html_url), target: '_blank', rel: 'noopener', style: 'text-decoration:none', clase: 'nota ' + (r.conclusion === 'failure' ? 'baja' : r.conclusion === 'success' ? 'sube' : '') }, ESTADO[r.conclusion] || r.conclusion))) : h('p', { clase: 'suave' }, 'Todo tranquilo.')),
    titulo('Conexiones', 'Se guardan solo en este móvil'),
    llave('token', 'GitHub', 'Para guardar cambios y crear vídeos', 'https://github.com/settings/personal-access-tokens/new', ['Pulsa «Conseguir la llave» y ponle un nombre.', 'En Repository access elige solo auto-youtube.', 'En Permissions pon Contents y Actions en «Read and write».', 'Créala, cópiala y pégala aquí.'], async v => { const r = await fetch(API, { headers: { Authorization: 'Bearer ' + v } }); if (!r.ok) throw new Error('GitHub no reconoce esa llave'); if (!(await r.json()).permissions?.push) throw new Error('Esa llave no puede escribir en auto-youtube'); }),
    llave('youtube', 'YouTube en directo', 'Para ver subir las visitas al momento', 'https://console.cloud.google.com/apis/credentials', ['Pulsa «Conseguir la llave» y entra con el Gmail del proyecto.', 'Crear credenciales, Clave de API.', 'Limítala a la web carlosgomezs.github.io y a YouTube Data API v3.', 'Cópiala y pégala aquí.'], async () => { if (E.panel.canal.id) await yt('channels', [E.panel.canal.id], 'id'); }),
    guiaAvisos(), guiaPermisos()];
}
function llave(clave, tituloL, para, enlace, pasos, probar) {
  const puesta = !!guardado.leer(clave), campo = h('input', { type: 'password', autocomplete: 'off', spellcheck: 'false', placeholder: 'Pega aquí la llave', 'aria-label': 'Llave de ' + tituloL });
  return h('details', { id: 'llave-' + clave }, h('summary', {}, tituloL, h('span', { clase: 'nota' + (puesta ? ' sube' : ''), style: 'margin:0;font-family:Figtree' }, puesta ? 'Conectado' : 'Sin conectar')), h('div', {}, h('p', { clase: 'suave' }, para), puesta ? h('button', { clase: 'boton', style: 'margin-top:12px', type: 'button', onclick() { guardado.poner(clave, ''); if (clave === 'youtube') { E.vivoHora = 0; E.vivo = {}; E.base = null; } avisar('Desconectado'); pintar(); cabecera(); } }, 'Desconectar') : [
    h('ol', { style: 'padding-left:1.2em;margin:12px 0;display:grid;gap:7px' }, pasos.map(x => h('li', {}, x))), h('div', { clase: 'pila' }, h('a', { clase: 'boton', href: enlace, target: '_blank', rel: 'noopener' }, 'Conseguir la llave'), campo, h('button', { clase: 'boton fuerte', type: 'button', async onclick() {
      const v = campo.value.trim(); if (!v) return avisar('Pega antes la llave'); guardado.poner(clave, v);
      try { await probar(v); avisar('¡Conectado!'); pintar.forzar = true; await cargar(); trabajos(); directo(); } catch (e) { guardado.poner(clave, ''); avisar(e.message); }
    } }, 'Conectar'))]));
}
const SECRETOS = `https://github.com/${REPO}/settings/secrets/actions`;
const copiar = (texto, dicho) => async () => { try { await navigator.clipboard.writeText(texto); avisar(dicho); } catch { avisar('No se ha podido copiar'); } };
const estadoDe = (x, si, no) => h('span', { clase: 'nota' + (x ? ' sube' : ''), style: 'margin:0;font-family:Figtree' }, x ? si : no);
const pasosDe = (...li) => h('ol', { clase: 'pasos' }, li.map(x => h('li', {}, x)));
function guiaAvisos() {
  let canal = guardado.leer('avisos'); const hecho = E.panel.permisos?.avisos;
  if (!canal) { canal = 'media-luz-' + [...crypto.getRandomValues(new Uint8Array(14))].map(x => (x % 36).toString(36)).join(''); if (!hecho) guardado.poner('avisos', canal); }
  const probar = h('button', { clase: 'boton fuerte', type: 'button', onclick: alPulsar(() => lanzar('pulso.yml', { probar_aviso: 'true' }, 'Te llegará en un minuto.')) }, 'Mandar un aviso de prueba');
  return h('details', { id: 'avisos-movil' }, h('summary', {}, 'Avisos en el móvil', estadoDe(hecho, 'Activados', 'Sin activar')), h('div', {}, h('p', { clase: 'suave' }, 'Cuando un vídeo se dispare, al acabar el día o si una red te necesita.'),
    hecho ? h('div', { clase: 'pila', style: 'margin-top:12px' }, probar) : [pasosDe(
      [h('span', {}, 'Instala ntfy. Es gratis y no pide cuenta.'), h('a', { clase: 'boton', href: 'https://play.google.com/store/apps/details?id=io.heckel.ntfy', target: '_blank', rel: 'noopener' }, 'Instalar ntfy')],
      [h('span', {}, 'Copia tu canal secreto. En ntfy pulsa +, pégalo y suscríbete. No se lo enseñes a nadie.'), h('button', { clase: 'boton', type: 'button', onclick: copiar(canal, 'Canal copiado') }, 'Copiar mi canal')],
      [h('span', {}, 'Crea el secreto en GitHub: de nombre pon NTFY_TOPIC y, abajo, pega el mismo canal.'), h('a', { clase: 'boton', href: SECRETOS + '/new', target: '_blank', rel: 'noopener' }, 'Abrir GitHub')],
      [h('span', {}, 'Comprueba que llega.'), probar])]));
}
const PERMISOS = ['youtube.upload', 'youtube', 'yt-analytics.readonly', 'yt-analytics-monetary.readonly'].map(x => 'https://www.googleapis.com/auth/' + x).join(' ');
function guiaPermisos() {
  const x = E.panel.permisos || {}, todo = x.cambiar && x.audiencia;
  const comprobar = h('button', { clase: 'boton fuerte', type: 'button', onclick: alPulsar(() => lanzar('pulso.yml', undefined, 'Comprobando. Mira aquí en dos minutos.')) }, 'Comprobar');
  return h('details', { id: 'permisos-youtube' }, h('summary', {}, 'Permisos de YouTube', estadoDe(todo && !x.falta_api, 'Dados', x.falta_api ? 'Falta un paso' : 'Faltan')), h('div', {}, h('p', { clase: 'suave' }, 'Para cambiar, mover o cancelar vídeos, saber en qué segundo se va la gente y contar las horas y el dinero.'),
    x.subir === false && h('p', { clase: 'alerta', style: 'margin-top:12px' }, 'Ahora mismo no se puede subir a YouTube. El Refresh token no encaja con tu ID de cliente o ha caducado: repite estos pasos.'),
    todo && !x.falta_api ? null : pasosDe(
      [h('span', {}, 'Activa la API de estadísticas, en el mismo proyecto de Google.'), h('a', { clase: 'boton', href: 'https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com', target: '_blank', rel: 'noopener' }, 'Activar la API')],
      ...(todo ? [] : [[h('span', {}, 'Copia los permisos. Luego abre OAuth Playground y, en la rueda de arriba, marca «Use your own OAuth credentials» con tu ID y tu secreto de cliente.'), h('button', { clase: 'boton', type: 'button', onclick: copiar(PERMISOS, 'Permisos copiados') }, 'Copiar los permisos'), h('a', { clase: 'boton', href: 'https://developers.google.com/oauthplayground/', target: '_blank', rel: 'noopener' }, 'Abrir OAuth Playground')],
      [h('span', {}, 'Pégalos en «Input your own scopes» y pulsa Authorize APIs. Elige tu canal y acepta todo.')],
      [h('span', {}, 'Pulsa «Exchange authorization code for tokens» y copia el Refresh token.')],
      [h('span', {}, 'En GitHub, pon ese valor en YOUTUBE_REFRESH_TOKEN, con el lápiz.'), h('a', { clase: 'boton', href: SECRETOS, target: '_blank', rel: 'noopener' }, 'Abrir los secretos')]]),
      [h('span', {}, 'Comprueba que funciona.'), comprobar])));
}
function llevarA(id) { ir('mando'); const d = document.getElementById(id); if (d) { d.open = true; d.scrollIntoView({ block: 'start' }); } }

// ---------- Guardar ----------
function barraGuardar() {
  document.querySelector('.guardar')?.remove();
  if (!cambiado()) return;
  document.body.append(h('div', { clase: 'guardar' }, h('button', { clase: 'boton fuerte', type: 'button', onclick: guardar }, 'Guardar cambios')));
}
async function guardar(e) {
  if (!guardado.leer('token')) { llevarA('llave-token'); return avisar('Para guardar, conecta antes tu GitHub'); }
  const b = e.currentTarget; b.disabled = true; b.textContent = 'Guardando…';
  try { await persistir(); avisar('¡Guardado! Se aplica desde el próximo vídeo.'); } catch (x) { avisar(x.message); }
  barraGuardar();
}
async function persistir() {
  const actual = await gh('/contents/ajustes.json?ref=main').catch(x => { if (x.codigo === 404) return null; throw x; });
  const texto = JSON.stringify(E.ajustes, null, 2) + '\n', bytes = new TextEncoder().encode(texto);
  await gh('/contents/ajustes.json', { method: 'PUT', body: JSON.stringify({ message: 'Ajustes desde el panel', branch: 'main', content: btoa(String.fromCharCode(...bytes)), ...(actual && { sha: actual.sha }) }) });
  E.copia = JSON.stringify(E.ajustes);
}

// ---------- Navegación ----------
const VISTAS = { inicio: ['Inicio', inicio, 'M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z'], videos: ['Vídeos', videos, 'M5 5h14a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM10 9.500l4.500 2.500-4.500 2.500z'], cerebro: ['Aprende', cerebro, 'M9.500 18h5M10.500 21h3M12 3a6 6 0 0 0-3.800 10.600c.8.7 1.300 1.500 1.300 2.400h5c0-.9.5-1.700 1.300-2.400A6 6 0 0 0 12 3z'], horas: ['Horas', horas, 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v4l3 2'], mando: ['Mando', mando, 'M4 8h9M19 8h1M4 16h1M11 16h9M16 5.500v5M8 13.500v5'] };
function pintar() {
  const v = document.getElementById('vista'), foco = document.activeElement, abiertos = [...v.querySelectorAll('details')].map(d => d.open), igual = v.dataset.vista === E.vista;
  if (foco && v.contains(foco) && /^(INPUT|TEXTAREA)$/.test(foco.tagName) && foco.type !== 'checkbox' && !pintar.forzar) return;   // no se borra lo que estás escribiendo
  const lado = v.querySelector('.cartelera')?.scrollLeft || 0, etiqueta = foco && v.contains(foco) && foco.getAttribute('aria-label'); pintar.forzar = false;
  v.replaceChildren(...(E.panel ? VISTAS[E.vista][1]().flat(9).filter(Boolean) : [h('p', { clase: 'hoja', style: 'margin-top:20px' }, 'Preparando tus datos. Vuelve a abrir la app en un par de minutos.')]));
  if (igual) { [...v.querySelectorAll('details')].forEach((d, i) => { if (i in abiertos) d.open = abiertos[i]; }); const c = v.querySelector('.cartelera'); if (c) c.scrollLeft = lado; if (etiqueta) [...v.querySelectorAll('[aria-label]')].find(n => n.getAttribute('aria-label') === etiqueta)?.focus({ preventScroll: true }); }
  v.dataset.vista = E.vista;
  document.getElementById('pestanas').replaceChildren(...Object.entries(VISTAS).map(([k, [t, , d]]) => h('button', { type: 'button', 'aria-current': k === E.vista ? 'page' : null, onclick: () => ir(k) }, h('span', {}, s('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' }, s('path', { d }))), t)));
  barraGuardar();
}
function ir(v) { if (!VISTAS[v]) v = 'inicio'; E.vista = v; history.replaceState(null, '', '#' + v); pintar.forzar = true; pintar(); scrollTo(0, 0); if (v === 'mando') trabajos(); }
document.getElementById('directo').addEventListener('click', () => { if (guardado.leer('youtube') && !E.fallo) return directo(); llevarA('llave-youtube'); if (E.fallo) avisar(E.fallo); });
document.getElementById('hoja').addEventListener('click', e => { if (e.target === e.currentTarget) e.currentTarget.close(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) { cargar(); directo(); } });
if (VISTAS[location.hash.slice(1)]) E.vista = location.hash.slice(1);
cargar().then(() => { directo(); trabajos(); }).catch(() => pintar());
setInterval(directo, 6e4); setInterval(() => { if (!document.hidden) cargar(); }, 3e5); setInterval(() => { if (!document.hidden && guardado.leer('token')) trabajos(); }, 45e3); setInterval(cabecera, 2e4);
