'use strict';
/* Panel de Un Minuto para Sentir. Lee los datos del repositorio, las visitas de YouTube en directo y guarda tus decisiones en ajustes.json. */
const REPO = 'CarlosGomezS/auto-youtube', API = `https://api.github.com/repos/${REPO}`, RAW = `https://raw.githubusercontent.com/${REPO}/main`;
const REDES = { youtube: 'YouTube', tiktok: 'TikTok', instagram: 'Instagram' }, ESPANA = 'Europe/Madrid';
const FALTAN = { short: 'shorts', long: 'largos' };
const E = { panel: null, ajustes: null, copia: '', sha: null, trabajos: null, vista: 'inicio', parte: 'cuaderno', abiertos: {}, cuaderno: null, vivo: {}, canalVivo: null, base: null, vivoHora: 0, dia: 0, comentarios: null, respuestas: {}, ingresos: null, idea: { texto: '', forma: 'short' },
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
/** Desplegable que recuerda si estaba abierto. */
const pliegue = (clave, resumen, dentro, { cuenta, abierto = false } = {}) => h('details', { 'data-k': clave, open: abierto ? '' : null }, h('summary', {}, h('span', {}, resumen), cuenta != null && h('span', { clase: 'cuenta' }, String(cuenta))), h('div', {}, dentro));
/** Un texto largo enseña su primera frase; el resto, al tocar. */
function resumido(clave, texto) {
  const t = String(texto || '').trim(), corte = t.search(/[.!?]\s/), i = corte > 20 ? corte + 1 : -1;
  return i < 0 || t.length < 130 ? h('p', { clase: 'fila' }, t) : pliegue(clave, t.slice(0, i), h('p', {}, t.slice(i).trim()));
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
    horas: { modo: a.horas?.modo === 'manual' ? 'manual' : 'auto', reparto: a.horas?.reparto === 'mitad' ? 'mitad' : 'libre', shorts: { ...a.horas?.shorts }, largos: { ...a.horas?.largos } }, temas_apagados: [...(a.temas_apagados || [])], pedidos: Array.isArray(a.pedidos) ? [...a.pedidos] : [], canales: Array.isArray(a.canales) ? [...a.canales] : [], trozos: { ...NORMAL.trozos, ...a.trozos } };
}
async function texto(ruta) {
  if (guardado.leer('token')) { try { const t = await gh(`/contents/${ruta}?ref=main`, { headers: { Accept: 'application/vnd.github.raw+json' } }); if (typeof t === 'string') return t; } catch { /* se prueba con la copia pública */ } }
  const r = await fetch(`${RAW}/${ruta}?t=${Math.floor(Date.now() / 6e4)}`, { cache: 'no-store' }); return r.ok ? r.text() : null;
}
/** El cuaderno es un texto con apartados y puntos: {apartado: [{lema, resto}]}. */
function leerCuaderno(t) {
  const partes = {}; let parte = null, punto = null;
  for (const linea of (t || '').split('\n')) {
    const cab = linea.match(/^## (.+)/), ini = linea.match(/^(?:- |\d+\. )(.+)/);
    if (cab) { parte = partes[cab[1].trim()] = []; punto = null; }
    else if (!parte) continue;
    else if (ini) parte.push(punto = { t: ini[1] });
    else if (!linea.trim()) punto = null;
    else if (punto) punto.t += ' ' + linea.trim();
    else parte.push(punto = { t: linea.trim() });
  }
  for (const k in partes) partes[k] = partes[k].map(({ t }) => { const m = t.match(/^\*\*(.+?)\*\*\s*(.*)$/); return m ? { lema: m[1].replace(/[.:]$/, ''), resto: m[2] } : { lema: '', resto: t }; });
  return partes;
}
const cambiado = () => E.ajustes && JSON.stringify(E.ajustes) !== E.copia;
async function cargar() {
  const [panel, ajustes] = await Promise.all([archivo('state/panel.json').catch(() => null), cambiado() ? null : archivo('ajustes.json').catch(() => null)]);
  if (panel) { E.panel = panel; E.ingresos = await abrirIngresos(panel.audiencia?.ingresos); }
  if (ajustes || !E.ajustes) { E.ajustes = completar(ajustes); E.copia = JSON.stringify(E.ajustes); }
  pintar(); cabecera();
  texto('guiones/CUADERNO.md').then(t => { if (t && t !== E.cuadernoTexto) { E.cuadernoTexto = t; E.cuaderno = leerCuaderno(t); if (['inicio', 'cerebro'].includes(E.vista)) pintar(); } }).catch(() => {});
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
  else avisar(E.ajustes.pausado ? 'Apuntado. Se creará cuando quites la pausa.' : '¡Apuntado! Se crea en cuanto vuelva la voz, a partir de las 9:00.');
  pintar.forzar = true; pintar(); return true;
}
const enCola = () => E.ajustes.pedidos.filter(o => (E.panel.pedidos?.[o.id]?.estado || 'espera') === 'espera');
const textoPedido = o => o.como ? `Otro como «${mayuscula(E.panel.videos.find(v => v.id === o.como)?.title || 'uno de tus vídeos')}»` : o.idea;

// ---------- Piezas ----------
const titulo = (t, sub) => [h('h2', {}, t), sub && h('p', { clase: 'sub' }, sub)];
const nombre = red => h('span', { clase: 'nombre' }, sello(red), REDES[red]);
function notaDe(x, breve) {
  if (x == null) return null;
  const p = Math.round((Math.exp(x) - 1) * 100);
  if (breve) return h('span', { clase: 'nota ' + (p > 8 ? 'sube' : p < -8 ? 'baja' : ''), 'aria-label': `${p} % frente a lo normal` }, p > 8 ? `+${num(p)} %` : p < -8 ? `${p} %` : 'Normal');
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
    nueva > 0 && h('span', { clase: 'nota sube' }, `+${num(nueva)} ahora`), detalle && notaDe(red === 'todas' ? v.score : v.networks[red]?.mark, true));
}
/** Dónde ha acertado o fallado: el principio, la historia y la emoción, frente a lo normal del canal. */
function causas(v) {
  if (programado(v)) return null;
  const y = x => cifras(x, 'youtube'), medidas = [
    ['El principio', 'se quedan en vez de pasar de largo', x => x.retencion?.se_quedan, 100],
    ['La historia', 'del vídeo ven de media', x => x.retencion?.porcentaje, 100],
    ['La emoción', 'de cada 100 le dan a me gusta', x => y(x)?.views >= 40 ? y(x).likes / y(x).views * 100 : null, 8]];
  const media = l => { const o = l.filter(x => x != null).sort((a, b) => a - b); return o.length >= 4 ? o[o.length >> 1] : null; };
  const filas = medidas.map(([t, que, dato, tope]) => { const x = dato(v), m = media(E.panel.videos.filter(o => o.form === v.form && !programado(o)).map(dato)), n = k => k.toLocaleString('es-ES', { maximumFractionDigits: tope < 50 ? 1 : 0 });
    if (x == null) return h('div', { clase: 'causa' }, h('div', {}, h('b', {}, t), h('span', { clase: 'suave' }, 'Aún sin datos')));
    const r = m ? x / m : 1;
    return h('div', { clase: 'causa' }, h('div', {}, h('b', {}, t), m && h('span', { clase: 'nota ' + (r > 1.12 ? 'sube' : r < .88 ? 'baja' : ''), style: 'margin:0' }, r > 1.12 ? 'Mejor que tus otros' : r < .88 ? 'Peor que tus otros' : 'Como tus otros')),
      h('div', { clase: 'barra' }, h('i', { clase: r > 1.12 ? 'ok' : r < .88 ? 'mucho' : '', style: `width:${Math.min(100, x / tope * 100)}%` }), m && h('u', { style: `left:${Math.min(100, m / tope * 100)}%` })), h('p', { clase: 'suave' }, tope < 50 ? `${n(x)} ${que}` : `${n(x)} % ${que}`)); });
  return pliegue('causas', 'Por qué ha ido así', [h('div', { clase: 'causas' }, filas), h('p', { clase: 'suave', style: 'margin-top:10px' }, 'La raya marca lo normal en tu canal. YouTube tarda dos o tres días en dar los dos primeros.')], { abierto: true });
}
function ficha(v) {
  const d = document.getElementById('hoja'), redes = Object.keys(REDES).filter(r => v.networks[r] || v.plan?.[r]), largo = v.form === 'long' ? ' largo' : '';
  const filas = [['Visitas', 'views'], ['Me gusta', 'likes'], ['Comentarios', 'comments'], ['Compartidos', 'shares'], ['Guardados', 'saves'], ['Segundos vistos', 'watch']];
  const dato = (r, k) => { const n = cifras(v, r); return n?.views == null ? null : k === 'watch' && !n[k] ? null : n[k]; };
  d.replaceChildren(h('div', { clase: 'dentro' },
    h('div', { clase: 'cab' + largo }, h('div', { clase: 'cartel' + largo }, foto(v)), h('div', {}, h('h2', {}, mayuscula(v.title)), notaDe(v.score) || h('span', { clase: 'nota' }, programado(v) ? 'Aún no ha salido' : 'Muy nuevo para puntuarlo'))),
    h('table', { clase: 'tabla' }, h('thead', {}, h('tr', {}, h('th', {}), redes.map(r => h('th', { 'aria-label': REDES[r] }, sello(r))))),
      h('tbody', {}, filas.map(([t, k]) => redes.some(r => dato(r, k) != null) && h('tr', {}, h('th', {}, t), redes.map(r => { const x = dato(r, k); return h('td', {}, x == null ? '–' : k === 'watch' ? x.toFixed(0) : num(x)); }))),
        h('tr', {}, h('th', {}, programado(v) ? 'Sale' : 'Salió'), redes.map(r => { const t = v.networks[r]?.sent || v.plan?.[r]; return h('td', {}, t ? [cuando(t), h('br'), horaDe(t)] : '–'); })))),
    h('div', { clase: 'enlaces' }, redes.map(r => { const u = seguro(cifras(v, r)?.url); return u && h('a', { clase: 'boton', href: u, target: '_blank', rel: 'noopener', 'aria-label': 'Ver en ' + REDES[r] }, h('span', { clase: 'nombre' }, sello(r), 'Ver')); })),
    h('div', { style: 'height:5px' }), causas(v),
    v.apuesta && pliegue('apuesta', 'La apuesta que se hizo', h('p', {}, v.apuesta)),
    aguante(v),
    v.text && pliegue('historia', v.form === 'long' ? 'De qué va la historia' : 'La historia', h('p', { clase: 'cuento' }, v.text)),
    (v.field || v.sound || v.piece) && pliegue('detalles', 'Tema y música', h('p', {}, v.field && `Tema: ${v.field}. `, v.sound && `Música: ${v.sound}. `, v.piece && `Es una historia de «${mayuscula(E.panel.videos.find(x => x.id === v.piece)?.title || 'un vídeo largo')}».`)),
    programado(v) ? cambiarlo(v, d) : !v.piece && h('button', { clase: 'boton amarillo', style: 'margin-top:12px', type: 'button', onclick: alPulsar(async () => { if (await pedir({ forma: v.form, como: v.id })) d.close(); }) }, 'Haz otro como este'),
    h('button', { clase: 'boton', style: 'margin-top:8px', type: 'button', onclick: () => d.close() }, 'Cerrar')));
  recordar(d); d.showModal(); d.scrollTop = 0;
}
/** Cambiar el título, moverlo o cancelarlo antes de que salga. */
function cambiarlo(v, d) {
  if (E.panel.permisos?.cambiar === false && !v.piece) return h('div', { clase: 'alerta' }, h('h3', {}, 'Cambiar este vídeo'), h('p', {}, 'Para moverlo, cancelarlo o ponerle otro título, YouTube pide un permiso más. Se da una sola vez.'), h('button', { clase: 'boton', style: 'margin-top:12px', type: 'button', onclick() { d.close(); llevarA('permisos-youtube'); } }, 'Dar el permiso'));
  const futuras = Object.values(v.plan).filter(t => new Date(t) > Date.now()).sort(), dos = n => String(n).padStart(2, '0'), local = t => { const x = new Date(t); return `${x.getFullYear()}-${dos(x.getMonth() + 1)}-${dos(x.getDate())}T${dos(x.getHours())}:${dos(x.getMinutes())}`; };
  const tit = h('input', { type: 'text', maxlength: 100, value: mayuscula(v.title), 'aria-label': 'Título' }), hora = h('input', { type: 'datetime-local', value: local(futuras[0]), min: local(Date.now() + 9e5), 'aria-label': 'Cuándo sale' });
  const orden = (accion, valor, texto) => lanzar('cambios.yml', { accion, video: v.id, valor }, texto);
  let seguroQue = false;
  return pliegue('cambiar', 'Cambiar antes de que salga', h('div', { clase: 'cambiar' }, !v.piece && h('p', { clase: 'suave' }, 'Para verlo, abre «Ver en YouTube» con la cuenta del canal.'),
    h('label', {}, 'Título', tit), h('button', { clase: 'boton', type: 'button', onclick: alPulsar(async () => { const t = tit.value.trim(); if (t.length < 3 || t === mayuscula(v.title)) return avisar('Escribe un título distinto'); if (await orden('titulo', t, 'Cambiando el título. Tarda un minuto.')) { v.title = t; d.close(); pintar(); } }) }, 'Cambiar el título'),
    h('label', {}, 'Cuándo sale', hora), h('button', { clase: 'boton', type: 'button', onclick: alPulsar(async () => { const t = new Date(hora.value); if (!(t > Date.now() + 9e5)) return avisar('Elige una hora que aún no haya pasado'); if (await orden('mover', t.toISOString(), 'Moviéndolo en todas las redes. Tarda un minuto.')) { const salto = t - new Date(futuras[0]); for (const r in v.plan) if (new Date(v.plan[r]) > Date.now()) v.plan[r] = new Date(+new Date(v.plan[r]) + salto).toISOString(); d.close(); pintar(); } }) }, 'Moverlo'),
    h('button', { clase: 'boton peligro', type: 'button', onclick: alPulsar(async b => { if (!seguroQue) { seguroQue = true; b.textContent = 'Toca otra vez para que no salga'; return; } if (await orden('cancelar', '', 'Cancelándolo. Se queda en privado en tu canal.')) { v.plan = {}; d.close(); pintar(); } }) }, 'Que no salga')));
}
/** En qué momento del vídeo se va la gente. */
function aguante(v) {
  const x = v.retencion; if (!x) return null;
  const c = x.curva || [], W = 600, A = 150, max = Math.max(1, ...c), pt = c.map((y, i) => [i / Math.max(1, c.length - 1) * W, A - y / max * (A - 12)]), dibujo = 'M' + pt.map(q => q.map(n => n.toFixed(1)).join(' ')).join('L');
  return pliegue('aguante', 'Cuándo se va la gente', h('div', { clase: 'aguante' }, c.length > 3 && s('svg', { viewBox: `0 0 ${W} ${A}`, role: 'img', 'aria-label': 'Gente que sigue viendo el vídeo, del principio al final' }, s('path', { d: `${dibujo}V${A}H0Z`, fill: 'var(--acento)', opacity: .18 }), s('path', { d: dibujo, fill: 'none', stroke: 'var(--acento)', 'stroke-width': 4, 'stroke-linejoin': 'round' })),
    x.se_quedan != null && h('p', {}, `De cada 100 personas a las que les sale, ${Math.round(x.se_quedan)} se quedan a verlo.`),
    h('p', {}, `De media lo ven ${num(x.media_s)} segundos, el ${num(x.porcentaje)} % del vídeo.`, x.pasan_del_arranque != null && ` ${Math.min(100, x.pasan_del_arranque)} de cada 100 pasan de los primeros segundos.`),
    x.caida_s != null && h('p', {}, h('b', {}, `Donde más gente se va: segundo ${num(x.caida_s)}. `), x.frase && `Justo al oír «${x.frase}…».`),
    x.suscriptores > 0 && h('p', {}, `Te ha dado ${num(x.suscriptores)} suscriptores.`)));
}

// ---------- La portada ----------
/** El vídeo que más se está viendo, con la historia pasando debajo como en sus subtítulos. */
function portada() {
  const salidos = E.panel.videos.filter(v => !programado(v) && visitas(v, 'todas') > 0), nuevos = salidos.filter(v => Date.now() - new Date(v.date) < 3 * 864e5);
  const v = (nuevos.length ? nuevos : salidos).sort((a, b) => visitas(b, 'todas') - visitas(a, 'todas'))[0]; if (!v) return null;
  const palabras = (v.text || v.title).split(/\s+/).slice(0, 60), trozos = []; let t = [];
  for (const p of palabras) { t.push(p); if (t.length === 6 || /[.,;:?!]$/.test(p)) { trozos.push(t); t = []; } } if (t.length) trozos.push(t);
  const sub = h('span', { clase: 'subtitulo', 'aria-hidden': 'true' }); let i = 0, j = 0;
  const paso = () => { sub.replaceChildren(h('span', {}, trozos[i].map((p, k) => [k ? ' ' : '', k === j ? h('em', {}, p) : p]))); if (++j >= trozos[i].length) { j = 0; i = (i + 1) % trozos.length; } };
  clearInterval(portada.reloj); paso(); if (!matchMedia('(prefers-reduced-motion: reduce)').matches) portada.reloj = setInterval(() => sub.isConnected ? document.hidden || paso() : clearInterval(portada.reloj), 380);
  const me = Object.keys(REDES).reduce((n, r) => n + (cifras(v, r)?.likes || 0), 0);
  return h('button', { clase: 'portada', type: 'button', onclick: () => ficha(v) }, foto(v), h('span', { clase: 'arriba' }, 'Lo que más se está viendo'), sub,
    h('span', { clase: 'datos' }, h('strong', {}, mayuscula(v.title)), h('span', {}, h('b', {}, num(visitas(v, 'todas'))), h('small', {}, ` visitas y ${num(me)} me gusta`))));
}
// ---------- Inicio ----------
function filaDe(g, salio) {
  const v = g[0].v;
  return h('button', { clase: 'fila tocar' + (salio ? ' salio' : ''), type: 'button', onclick: () => ficha(v) }, h('div', { clase: 'hora' }, horaDe(g[0].t)), h('div', { clase: 'crece' }, h('div', { clase: 'fuerte-t' }, mayuscula(v.title)),
    h('div', { clase: 'junto suave' }, v.form === 'long' ? 'Largo' : v.piece ? 'Trozo' : 'Corto', g.map(x => sello(x.r)), salio && visitas(v, 'todas') > 0 && `${num(visitas(v, 'todas'))} visitas`)), salio && h('span', { clase: 'nota sube', style: 'margin:0' }, 'Publicado'));
}
const claveDia = t => new Intl.DateTimeFormat('en-CA', { timeZone: ESPANA }).format(new Date(t));
function delDia(el) {
  const grupos = new Map();
  for (const v of E.panel.videos) for (const r of Object.keys(REDES)) { const t = v.networks[r]?.sent || v.plan?.[r]; if (t && claveDia(t) === el) grupos.set(v.id, [...(grupos.get(v.id) || []), { v, r, t }]); }
  return [...grupos.values()].map(g => g.sort((x, y) => x.t < y.t ? -1 : 1)).sort((x, y) => x[0].t < y[0].t ? -1 : 1);
}
function descubierto() {
  const c = E.cuaderno; if (!c) return null;
  const uno = c['En una frase']?.[0], lema = uno ? uno.lema || uno.resto : (c.Reglas?.find(x => x.lema) || c.Pistas?.find(x => x.lema))?.lema; if (!lema) return null;
  return [titulo('Lo último que ha aprendido'), h('button', { clase: 'descubierto', type: 'button', onclick() { E.parte = 'cuaderno'; ir('cerebro'); } }, h('span', { clase: 'cuento' }, lema), h('span', { clase: 'suave' }, uno?.lema && uno.resto ? uno.resto + ' ' : '', h('b', {}, 'Ver el cuaderno')))];
}
function inicio() {
  const p = E.panel, hoy = delDia(claveDia(Date.now())), manana = delDia(claveDia(Date.now() + 864e5)), pasado = g => g.every(x => new Date(x.t) <= Date.now());
  const dias = Object.entries(p.dias).slice(-10), sumas = dias.map(([, d]) => (d.youtube || 0) + (d.tiktok || 0) + (d.instagram || 0));
  const mejores = [...p.videos].filter(v => v.form === 'short').sort((a, b) => visitas(b, 'todas') - visitas(a, 'todas')).slice(0, 8);
  const fallos = (E.trabajos || []).filter(r => r.conclusion === 'failure' && /^(Shorts|Vídeos largos)$/.test(r.name) && Date.now() - new Date(r.created_at) < 432e5).length;
  return [portada(),
    h('div', { clase: 'redes' }, Object.keys(REDES).map(r => h('button', { clase: 'red ' + r, type: 'button', onclick: () => { E.filtro.red = r; ir('videos'); } }, nombre(r), h('b', { clase: 'cifra' }, r !== 'youtube' && !p.resumen.short?.[r] ? '–' : corto(total(r))),
      h('small', {}, hoyGanadas(r) > 0 ? `+${corto(hoyGanadas(r))} hoy` : r !== 'youtube' && !p.resumen.short?.[r] ? 'En camino' : 'visitas')))),
    h('p', { clase: 'pie' }, `${num(E.canalVivo?.suscriptores ?? p.canal.suscriptores)} suscriptores en YouTube.`),
    !guardado.leer('token') && h('div', { clase: 'estreno' }, h('h2', {}, 'Ponte al mando'), h('p', { clase: 'suave' }, 'Conecta tu GitHub para cambiar cuántos vídeos salen, a qué hora y pedir historias.'), h('button', { clase: 'boton fuerte', type: 'button', onclick: () => llevarA('llave-token') }, 'Conectar')),
    p.permisos?.subir === false && h('button', { clase: 'alerta', type: 'button', onclick: () => llevarA('permisos-youtube') }, 'YouTube no deja subir vídeos: hay que arreglar el permiso. Toca para ver cómo.'),
    E.ajustes.pausado && h('p', { clase: 'alerta' }, 'El canal está en pausa. Lo que ya estaba programado sale, pero no se crea nada nuevo.'),
    fallos > 0 && !hoy.length && h('p', { clase: 'alerta' }, `${fallos === 1 ? 'Un vídeo no ha salido' : `${fallos} vídeos no han salido`} a la primera. Se vuelve a intentar solo.`),
    titulo('Hoy'), h('div', { clase: 'hoja' }, hoy.length ? hoy.map(g => filaDe(g, pasado(g))) : h('p', { clase: 'suave' }, 'Todavía nada. Los vídeos del día se crean de madrugada y aparecen aquí con su hora.')),
    manana.length > 0 ? pliegue('manana', 'Mañana', manana.map(g => filaDe(g)), { cuenta: manana.length }) : hoy.length > 0 && h('p', { clase: 'pie' }, 'Los de mañana se escriben y se montan esta noche.'),
    enCola().length > 0 && pliegue('pedidos', 'Tus pedidos', enCola().map(o => h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, h('div', { clase: 'fuerte-t' }, textoPedido(o)), h('div', { clase: 'suave' }, o.forma === 'long' ? 'Vídeo largo, en cola' : 'Corto, en cola')))), { cuenta: enCola().length }),
    descubierto(),
    titulo('Los que más han gustado'), h('div', { clase: 'cartelera' }, mejores.map(v => cartel(v))),
    sumas.filter(Boolean).length > 1 && [titulo('Visitas de cada día'), h('div', { clase: 'hoja grafica' }, columnas(sumas, dias.map(([d]) => +d.slice(8))))],
    dicen(), dinero()];
}
function dicen() {
  if (!guardado.leer('youtube')) return [titulo('Lo que te dicen'), h('div', { clase: 'hoja' }, h('p', {}, 'Activa el directo y verás aquí los comentarios de YouTube, con una respuesta preparada para cada uno.'), h('button', { clase: 'boton', style: 'margin-top:12px', type: 'button', onclick: () => llevarA('llave-youtube') }, 'Activar'))];
  const c = E.comentarios; if (!c) return null;
  return [titulo('Lo que te dicen'), c.length ? h('div', { clase: 'hoja' }, c.slice(0, 8).map(x => { const idea = E.respuestas[x.id], v = E.panel.videos.find(y => y.youtube_id === x.video);
    return pliegue('com-' + x.id, x.textDisplay.length > 90 ? x.textDisplay.slice(0, 88).trimEnd() + '…' : x.textDisplay, h('div', { clase: 'dicho' }, h('p', { clase: 'suave' }, `${x.authorDisplayName}, ${hace(x.publishedAt)}`, v && ` en «${mayuscula(v.title)}»`), x.textDisplay.length > 90 && h('p', {}, x.textDisplay), x.respuestas > 0 ? h('span', { clase: 'nota sube' }, 'Respondido') : idea && h('p', { clase: 'idea' }, idea),
      h('div', { clase: 'junto' }, idea && !x.respuestas && h('button', { clase: 'chip', type: 'button', async onclick() { try { await navigator.clipboard.writeText(idea); avisar('Copiada. Ahora toca «Responder» y pégala.'); } catch { avisar('No se ha podido copiar'); } } }, 'Copiar respuesta'), h('a', { clase: 'chip', href: `https://www.youtube.com/watch?v=${encodeURIComponent(x.video)}&lc=${encodeURIComponent(x.id)}`, target: '_blank', rel: 'noopener' }, 'Responder')))); })) : h('p', { clase: 'hoja suave' }, 'Todavía no hay comentarios. En cuanto alguien escriba, saldrá aquí.')];
}
function columnas(datos, letras) {
  const max = Math.max(1, ...datos), w = 640 / datos.length;
  return s('svg', { viewBox: '0 0 640 210', role: 'img', 'aria-label': 'Visitas de cada día' }, datos.map((x, i) => { const a = Math.max(8, x / max * 150); return [
    s('rect', { x: i * w + w * .14, width: w * .72, y: 176 - a, height: a, rx: Math.min(12, w * .3), fill: i === datos.length - 1 ? 'var(--acento)' : 'var(--raya)' }),
    Object.assign(s('text', { x: i * w + w / 2, y: 202, 'text-anchor': 'middle' }), { textContent: letras[i] }),
    ...(x === max ? [Object.assign(s('text', { x: i * w + w / 2, y: 166 - a, 'text-anchor': 'middle', style: 'font-weight:650;fill:var(--tinta)' }), { textContent: corto(x) })] : [])]; }));
}
function meta(texto, tengo, falta, sub) {
  const p = Math.min(100, tengo / falta * 100);
  return h('div', { clase: 'meta' }, h('div', {}, h('span', {}, texto), h('b', {}, p >= 100 ? '¡Hecho!' : `${corto(tengo)} de ${corto(falta)}`)), h('div', { clase: 'barra' }, h('i', { clase: p >= 100 ? 'ok' : '', style: `width:${Math.max(3, p)}%` })), sub && h('p', { clase: 'suave' }, sub));
}
/** Una fecha si el ritmo da; si no, cuánto haría falta. */
function cuandoCobras(subs, horasV, noventa, ritmo, medidos) {
  const hd = Object.entries(E.panel.audiencia?.horas_dia || {}).sort().slice(-14), tramo = hd.length > 1 ? (new Date(hd.at(-1)[0]) - new Date(hd[0][0])) / 864e5 : 0, hora = tramo >= 3 ? Math.max(0, (hd.at(-1)[1] - hd[0][1]) / tramo) : 0;
  const caja = (t, x) => h('div', { clase: 'cobro' }, h('h3', {}, t), h('p', { clase: 'suave' }, x));
  if (medidos < 3 && tramo < 3) return caja('Cuándo cobrarás', 'Aún es pronto para decirte una fecha. En tres o cuatro días habrá ritmo suficiente para calcularla.');
  const dias = [horasV >= 3000 || noventa >= 3e6 ? 0 : null, hora > 0 ? (3000 - horasV) / hora : null, ritmo * 90 >= 3e6 ? (3e6 - noventa) / ritmo : null].filter(x => x != null && x <= 365).map(x => Math.max(0, x));
  if (subs >= 500 && dias.length) { const d = Math.min(...dias); return caja(d < 1 ? '¡Ya puedes pedirlo!' : `Hacia ${fecha(Date.now() + d * 864e5, { month: 'long', year: 'numeric' })}`, d < 1 ? 'Cumples el primer paso de YouTube. Solicítalo en YouTube Studio, en Ingresos.' : 'Es cuando llegarías al primer paso de YouTube si sigues a este ritmo. Se recalcula cada día.'); }
  return caja('A este ritmo, todavía no', `Para el primer paso hacen falta unas ${corto(3e6 / 90)} visitas al día en los cortos, y ahora llevas ${corto(ritmo)}. O unas 8 horas vistas al día en los largos, y ahora llevas ${hora.toLocaleString('es-ES', { maximumFractionDigits: 1 })}.`);
}
function dinero() {
  const p = E.panel, subs = E.canalVivo?.suscriptores ?? p.canal.suscriptores ?? 0, medidas = p.audiencia?.horas, horasV = medidas ?? (+E.ajustes.horas_vistas || 0), cambia = Date.now() >= Date.parse('2027-02-01');
  const noventa = p.audiencia?.visitas_shorts_90 ?? p.videos.filter(v => v.form === 'short' && Date.now() - new Date(v.date) < 90 * 864e5).reduce((t, v) => t + visitas(v, 'youtube'), 0);
  const ult = Object.values(p.dias).slice(-8, -1), ritmo = ult.length >= 3 ? ult.reduce((t, d) => t + (d.youtube || 0), 0) / ult.length : 0;
  const plegar = (red, t, abierto, ...c) => pliegue('dinero-' + t, h('span', { clase: 'nombre' }, sello(red), t), c, { abierto });
  const g = E.ingresos && Object.entries(E.ingresos.dias || {}).sort(), eur = x => x.toLocaleString('es-ES', { style: 'currency', currency: 'EUR' }), ganado = d => g.slice(-d).reduce((t, [, x]) => t + x, 0), top = E.ingresos && Object.entries(E.ingresos.videos || {}).sort((a, b) => b[1] - a[1]).slice(0, 5);
  return [g?.length > 0 && [titulo('Lo que ganas', 'YouTube lo da con dos o tres días de retraso'), h('div', { clase: 'hoja' }, h('div', { clase: 'cifra', style: 'font-size:2rem;font-weight:650;color:var(--menta)' }, eur(ganado(30))), h('p', { clase: 'suave' }, `En los últimos 30 días. Esta semana, ${eur(ganado(7))}.`), h('div', { style: 'height:12px' }), top.map(([id, x]) => h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, mayuscula(p.videos.find(v => v.youtube_id === id)?.title || 'Un vídeo antiguo')), h('b', {}, eur(x)))))],
    titulo('Lo que falta para cobrar'), cuandoCobras(subs, horasV, noventa, ritmo, ult.length),
    plegar('youtube', 'YouTube, primer paso', false, h('p', { clase: 'suave' }, 'Desbloquea miembros, Súper gracias y tienda. Necesitas los suscriptores y una de las otras dos.'), meta('Suscriptores', subs, 500), meta('Horas vistas en largos', horasV, 3000, medidas == null ? 'Míralas en YouTube Studio y apúntalas:' : 'Solo cuentan los vídeos que siguen públicos. YouTube va con dos o tres días de retraso.'),
      medidas == null && h('input', { type: 'number', min: 0, inputmode: 'numeric', 'aria-label': 'Horas vistas', value: horasV || '', placeholder: 'Escribe tus horas', style: 'margin-top:8px', onchange(e) { E.ajustes.horas_vistas = Math.max(0, Math.round(+e.target.value) || 0); barraGuardar(); } }),
      meta('Visitas de Shorts en 90 días', noventa, 3e6, ritmo > 0 && `Al ritmo de esta semana serían ${corto(ritmo * 90)}.`)),
    plegar('youtube', 'YouTube, cobrar por anuncios', false, h('p', { clase: 'suave' }, 'Aquí está el dinero de verdad. ' + (cambia ? '' : 'Desde el 1 de febrero de 2027 piden el doble, así que la meta ya es la nueva.')), meta('Suscriptores', subs, 1000), meta('Horas vistas en largos', horasV, 8000, !cambia && 'Hasta el 31 de enero bastan 4.000.'), meta('Visitas de Shorts en 90 días', noventa, 20e6, !cambia && 'Hasta el 31 de enero bastan 10 millones.')),
    plegar('tiktok', 'TikTok', false, h('p', {}, 'En España no paga por visitas. Te sirve para que te conozcan, llevar gente a YouTube y atraer marcas.')),
    plegar('instagram', 'Instagram', false, h('p', {}, 'Los Reels no pagan por visitas. Se gana con regalos y suscripciones de tus seguidores, y con marcas.'))];
}

// ---------- Vídeos ----------
function chip(texto, on, al) { return h('button', { clase: 'chip', type: 'button', 'aria-pressed': String(on), onclick: al }, texto); }
function videos() {
  const f = E.filtro, suma = (v, k) => (f.red === 'todas' ? Object.keys(REDES) : [f.red]).reduce((t, r) => t + (cifras(v, r)?.[k] || 0), 0);
  const orden = { visitas: v => visitas(v, f.red), nota: v => (f.red === 'todas' ? v.score : v.networks[f.red]?.mark) ?? -99, recientes: v => +new Date(v.date), compartidos: v => suma(v, 'shares') + suma(v, 'saves'), gusta: v => suma(v, 'likes'), aguantan: v => Math.max(0, ...Object.values(v.networks).map(n => n.watch || 0)) }[f.orden];
  const lista = E.panel.videos.filter(v => (f.red === 'todas' || v.networks[f.red] || v.plan?.[f.red]) && (f.forma === 'todos' || v.form === f.forma)).sort((a, b) => orden(b) - orden(a)), suman = lista.reduce((t, v) => t + visitas(v, f.red), 0);
  const pon = (k, x) => () => { f[k] = x; f.ver = 24; pintar.forzar = true; pintar(); }, elegir = (k, etiqueta, ops) => h('select', { 'aria-label': etiqueta, onchange: e => pon(k, e.target.value)() }, ops.map(([v, t]) => h('option', { value: v, selected: f[k] === v ? '' : null }, t)));
  return [h('h2', { style: 'margin-top:8px' }, 'Tus vídeos'), h('div', { clase: 'chips' }, chip('Todas', f.red === 'todas', pon('red', 'todas')), Object.entries(REDES).map(([r, n]) => chip([sello(r), n], f.red === r, pon('red', r)))),
    h('div', { clase: 'par' }, elegir('forma', 'Formato', [['todos', 'Cortos y largos'], ['short', 'Solo cortos'], ['long', 'Solo largos']]), elegir('orden', 'Orden', [['visitas', 'Más vistos'], ['recientes', 'Más nuevos'], ['nota', 'Mejor puntuados'], ['gusta', 'Más me gusta'], ['compartidos', 'Más compartidos'], ['aguantan', 'Más tiempo vistos']])),
    h('p', { clase: 'suave', style: 'margin:12px 2px' }, `${lista.length} vídeos, ${num(suman)} visitas. El porcentaje compara con lo normal en tu canal.`),
    ['tiktok', 'instagram'].includes(f.red) && h('p', { clase: 'alerta', style: 'margin:0 0 16px' }, `${REDES[f.red]} da sus datos con retraso. Los de los vídeos nuevos tardan en aparecer.`),
    lista.length ? h('div', { clase: 'rejilla' }, lista.slice(0, f.ver).map(v => cartel(v, f.red, true))) : h('p', { clase: 'hoja' }, 'No hay ningún vídeo así. Prueba con otro filtro.'),
    lista.length > f.ver && h('button', { clase: 'boton', style: 'margin-top:18px', type: 'button', onclick() { f.ver += 24; pintar(); } }, 'Ver más'),
    Object.keys(E.panel.listas || {}).length > 0 && [pliegue('listas', 'Tus listas en YouTube', Object.values(E.panel.listas).map(l => h('a', { clase: 'fila', style: 'text-decoration:none;color:inherit', href: `https://www.youtube.com/playlist?list=${encodeURIComponent(l.id)}`, target: '_blank', rel: 'noopener' }, h('div', { clase: 'crece' }, h('div', { clase: 'fuerte-t' }, l.titulo), h('div', { clase: 'suave' }, `${l.videos.length} vídeos`)), h('span', { clase: 'nota' }, 'Abrir'))), { cuenta: Object.keys(E.panel.listas).length })]];
}

// ---------- Aprende ----------
function tirantes(datos) {
  const filas = Object.entries(datos || {}).sort((a, b) => b[1][0] - a[1][0]);
  if (!filas.length) return h('p', { clase: 'suave' }, 'Se empieza a comparar cuando los vídeos cumplen un día.');
  const max = Math.max(.2, ...filas.map(([, [a]]) => Math.abs(a)));
  return filas.slice(0, 10).map(([n, [a, c]]) => { const w = Math.abs(a) / max * 50, p = Math.round((Math.exp(a) - 1) * 100);
    return h('div', { clase: 'tira' }, h('span', {}, h('span', {}, mayuscula(n.replaceAll('_', ' '))), h('span', {}, `${p > 0 ? '+' : ''}${p} %`)), h('div', { clase: 'eje' }, h('i', { style: `width:${w}%;left:${a < 0 ? 50 - w : 50}%;background:var(--${a < 0 ? 'rojo' : 'menta'})` })), h('p', { clase: 'suave', style: 'margin-top:3px' }, c === 1 ? 'Con 1 vídeo' : `Con ${c} vídeos`)); });
}
function mejora() {
  const lista = [['short', 'Cortos'], ['long', 'Largos']].map(([f, n]) => [n, (E.panel.progreso?.[f] || []).slice(-10)]).filter(([, d]) => d.length);
  if (!lista.length) return null;
  return [titulo('¿Vamos a mejor?', 'Visitas de un vídeo normal en su primer día'), h('div', { clase: 'hoja' }, lista.map(([n, dias]) => { const max = Math.max(1, ...dias.map(d => d.mediana)), hechos = dias.filter(d => d.cerrado), a = hechos.at(-2), b = hechos.at(-1);
    return h('div', { clase: 'mejora' }, h('h3', { style: 'margin-bottom:8px' }, n), dias.slice(-5).map(d => h('div', { clase: 'tira' }, h('span', {}, h('span', {}, `${mayuscula(new Date(d.dia + 'T12:00').toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric' }))}, ${d.videos === 1 ? '1 vídeo' : d.videos + ' vídeos'}`), h('b', {}, num(Math.round(d.mediana)))), h('div', { clase: 'barra' }, h('i', { style: `width:${d.mediana / max * 100}%` })), h('p', { clase: 'suave', style: 'margin-top:3px' }, d.cerrado ? `El mejor, ${num(d.mejor)}` : 'Todavía sumando'))),
      h('p', { clase: 'suave', style: 'margin-top:10px' }, a && b ? (b.mediana > a.mediana * 1.1 ? 'El último día completo fue mejor que el anterior.' : b.mediana < a.mediana * .9 ? 'El último día completo fue peor que el anterior: toca corregir.' : 'El último día completo fue parecido al anterior.') : 'Con dos días completos ya se podrá comparar.')); }))];
}
const APARTADOS = [['Reglas', 'Ya es seguro', 'repetir'], ['Pistas', 'Va cogiendo fuerza', 'repetir'], ['Sospechas', 'Hay que comprobarlo', 'probar'], ['Dudas que hay que resolver', 'Lo que se va a probar', 'probar'], ['Descartado', 'Era falso', 'evitar']];
function cuaderno() {
  const c = E.cuaderno; if (!c) return h('p', { clase: 'hoja suave' }, 'Abriendo el cuaderno.');
  const punto = (k, x, i) => x.lema ? (x.resto ? pliegue(`cua-${k}-${i}`, x.lema, h('p', {}, x.resto)) : h('p', { clase: 'fila' }, x.lema)) : resumido(`cua-${k}-${i}`, x.resto);
  const apuestas = E.panel.videos.filter(v => v.apuesta), uno = c['En una frase']?.[0];
  return [uno && h('div', { clase: 'descubierto', style: 'margin-top:10px' }, h('span', { clase: 'cuento' }, uno.lema || uno.resto), uno.lema && uno.resto && h('span', { clase: 'suave' }, uno.resto)),
    h('p', { clase: 'pie' }, 'Lo pone al día Claude cada noche, antes de escribir las historias. Toca cada idea para ver en qué se apoya.'),
    APARTADOS.map(([k, sub, clase]) => c[k]?.length > 0 && [h('h2', {}, k === 'Dudas que hay que resolver' ? 'Dudas' : k, ' ', h('span', { clase: 'marca ' + clase, style: 'font-size:.85rem;letter-spacing:0;vertical-align:2px' }, sub)), h('div', { clase: 'hoja' }, c[k].map((x, i) => punto(k, x, i)))]),
    titulo('Apuestas', 'Qué se esperaba de cada historia y qué ha pasado'),
    h('div', { clase: 'hoja' }, apuestas.length ? apuestas.slice(0, 12).map(v => pliegue('ap-' + v.id, mayuscula(v.title), [h('p', {}, v.apuesta), h('div', { clase: 'junto', style: 'margin-top:8px' }, programado(v) ? h('span', { clase: 'nota' }, 'Aún no ha salido') : [notaDe(v.score) || h('span', { clase: 'nota' }, 'Midiendo'), h('span', { clase: 'suave' }, `${num(visitas(v, 'todas'))} visitas`)], h('button', { clase: 'chip', type: 'button', onclick: () => ficha(v) }, 'Ver el vídeo'))]))
      : [c['Apuestas pendientes de comprobar']?.map((x, i) => punto('pend', x, i)), h('p', { clase: 'suave fila' }, 'Las historias de esta noche serán las primeras que lleven su apuesta escrita.')]),
    diario()];
}
function medido() {
  const p = E.panel;
  return [semana(), mejora(),
    [['short', 'cortos'], ['long', 'largos']].map(([f, n]) => { const l = p.lecciones[f]; return l && [titulo(`Lo que dicen los datos de los ${n}`, l.videos ? `Con ${l.videos} vídeos` : 'Aún sin datos propios suficientes'), h('div', { clase: 'hoja' }, pliegue('res-' + f, 'En resumen', h('p', {}, l.resumen)), [['repetir', 'Más de esto'], ['evitar', 'Menos de esto'], ['probar', 'Por probar']].map(([k, t]) => l[k]?.length > 0 && pliegue(`lec-${f}-${k}`, h('span', { clase: 'marca ' + k }, t), h('ul', { clase: 'lista' }, l[k].map(x => h('li', {}, x))), { cuenta: l[k].length })))]; }),
    titulo('Qué gusta más', 'Comparado con lo normal en tu canal'),
    h('div', { clase: 'hoja' }, [['mecanismo', 'De qué va la historia', true], ['field', 'Temas'], ['titulo', 'Títulos'], ['arranque', 'Cómo empieza'], ['protagonista', 'Quién protagoniza'], ['duracion', 'Cuánto dura'], ['style', 'Formas de contarlo'], ['sound', 'Músicas'], ['hora', 'A qué hora sale'], ['dia', 'Qué día sale']].map(([k, t, a]) => pliegue('ven-' + k, t, tirantes(p.ventajas.short?.[k]), { abierto: a, cuenta: Object.keys(p.ventajas.short?.[k] || {}).length || null }))),
    rescates(), observa(),
    titulo('Triunfan en otros canales', 'Canales pequeños que han pegado un salto. Se aprende el mecanismo, nunca se copia.'),
    h('div', { clase: 'hoja' }, [['long', 'Largos'], ['short', 'Cortos']].map(([f, n]) => { const l = [...(p.tendencias[f] || [])].filter(t => f === 'short' || t.duracion >= 600).sort((a, b) => b.vistas - a.vistas).slice(0, 8); return l.length > 0 && pliegue('ten-' + f, n, l.map(t => h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, t.titulo), h('b', {}, corto(t.vistas)))), { cuenta: l.length }); }))];
}
function guiar() {
  const p = E.panel, apagados = new Set(E.ajustes.temas_apagados);
  return [titulo('Dile algo al guionista', 'Lo tiene en cuenta en cada historia nueva'),
    h('textarea', { rows: 4, maxlength: 600, 'aria-label': 'Indicaciones para el guionista', placeholder: 'Más historias de amor entre gente mayor, con finales que sorprendan', value: E.ajustes.indicaciones, oninput(e) { E.ajustes.indicaciones = e.target.value; barraGuardar(); } }),
    titulo('Temas de tus historias'), pliegue('temas', 'Encendidos', [h('p', { clase: 'suave', style: 'margin-bottom:10px' }, 'Toca los que no quieras y dejarán de salir.'), h('div', { clase: 'temas' }, p.temas.map(t => chip(mayuscula(t), !apagados.has(t), () => { apagados.has(t) ? apagados.delete(t) : apagados.add(t); E.ajustes.temas_apagados = p.temas.filter(x => apagados.has(x)); pintar(); })))], { cuenta: `${p.temas.length - apagados.size} de ${p.temas.length}` }),
    canales()];
}
function cerebro() {
  const partes = { cuaderno: ['Cuaderno', cuaderno], datos: ['Datos', medido], guiar: ['Guiar', guiar] };
  return [h('div', { clase: 'partes' }, Object.entries(partes).map(([k, [t]]) => h('button', { type: 'button', 'aria-pressed': String(E.parte === k), onclick() { E.parte = k; pintar.forzar = true; pintar(); } }, t))), partes[E.parte][1]()];
}

function semana() {
  const w = E.panel.semana; if (!w) return null;
  const c = w.cifras, cambio = c.visitas_antes > 50 ? Math.round((c.visitas / c.visitas_antes - 1) * 100) : null;
  return [titulo('Tu semana'), h('div', { clase: 'hoja' }, h('p', { clase: 'cuento' }, w.titular),
    h('div', { clase: 'trio' }, [[corto(c.visitas), 'visitas'], [(c.suscriptores > 0 ? '+' : '') + num(c.suscriptores), 'suscriptores'], [num(c.videos), 'vídeos']].map(([n, t]) => h('div', {}, h('b', { clase: 'cifra' }, n), h('span', {}, t)))),
    h('p', { clase: 'suave', style: 'margin:8px 0 14px' }, cambio != null && (cambio >= 0 ? `Un ${cambio} % más que la semana anterior. ` : `Un ${-cambio} % menos que la semana anterior. `), c.dias_medidos < 7 && `Solo hay ${c.dias_medidos === 1 ? 'un día medido' : c.dias_medidos + ' días medidos'}: la del domingo que viene será más fiable.`),
    [['repetir', 'Lo bueno', w.bien], ['evitar', 'Lo malo', w.mal], ['probar', 'Lo que va a cambiar', w.cambio]].map(([k, t, x]) => x && pliegue('sem-' + k, h('span', { clase: 'marca ' + k }, t), h('p', {}, x))))];
}
function diario() {
  const dias = [...(E.panel.diario || [])].reverse(); if (!dias.length) return null;
  const tipos = [['nuevo', 'Nuevo', 'probar'], ['confirmado', 'Confirmado', 'repetir'], ['descartado', 'Ya no lo cree', 'evitar']];
  return [titulo('Día a día', 'Lo que descubre, confirma o descarta el análisis automático'), h('div', { clase: 'hoja' }, dias.slice(0, 10).map(d => pliegue(`dia-${d.fecha}-${d.formato}`, `${mayuscula(cuando(d.fecha + 'T12:00'))}, ${d.formato === 'long' ? 'largos' : 'cortos'}`,
    h('div', { style: 'display:grid;gap:9px' }, tipos.flatMap(([k, t, c]) => (d[k] || []).map(x => h('p', {}, h('span', { clase: 'marca ' + c }, t), ' ', x)))), { cuenta: tipos.reduce((n, [k]) => n + (d[k] || []).length, 0) })))];
}
function observa() {
  const o = E.panel.observa; if (!o) return null;
  const cosas = [['visitas', 'visitas, en las tres redes'], ['videos', 'vídeos con más de un día'], ['gestos', 'me gusta, compartidos y guardados'], ['comentarios', 'comentarios'], ['curvas', 'vídeos en los que sabe cuándo se va la gente'], ['horas', 'horas midiendo cuándo te ven'], ['titulos', 'títulos cambiados para comparar'], ['canales', 'canales que sigues'], ['decisiones', 'decisiones tuyas']];
  return pliegue('observa', 'En qué se fija', h('div', { clase: 'mirando' }, cosas.map(([k, t]) => h('div', { clase: o[k] ? '' : 'vacio' }, h('b', { clase: 'cifra' }, corto(o[k] || 0)), h('span', {}, t)))));
}
function rescates() {
  const lista = Object.entries(E.panel.rescates || {}).sort((a, b) => a[1].fecha < b[1].fecha ? 1 : -1); if (!lista.length) return null;
  const dicho = { mejor: ['sube', 'Ha mejorado'], igual: ['', 'Sigue igual'], peor: ['baja', 'No ha servido'] };
  return [titulo('Segunda oportunidad', 'Vídeos que no arrancaban y ahora llevan otro título'), h('div', { clase: 'hoja' }, lista.slice(0, 6).map(([, x]) => { const [c, t] = dicho[x.resultado] || ['', 'Midiendo'];
    return h('div', { clase: 'dicho' }, h('p', { clase: 'suave', style: 'text-decoration:line-through' }, x.antes), h('p', { clase: 'fuerte-t' }, x.despues), h('p', { clase: 'suave' }, x.porque), h('div', { clase: 'junto' }, h('span', { clase: 'nota ' + c }, t), h('span', { clase: 'suave' }, `Tenía ${num(x.visitas_antes)} visitas y ha sumado ${num(x.visitas_despues || 0)}.`))); }))];
}
function canales() {
  const a = E.ajustes, sabe = E.panel.canales || {}, campo = h('input', { type: 'text', 'aria-label': 'Canal de YouTube', placeholder: '@nombredelcanal', autocapitalize: 'off', spellcheck: 'false' });
  const sumar = () => { const m = campo.value.trim().match(/@[\w.\-·]{3,40}/); if (!m) return avisar('Escribe el nombre con @, como sale en YouTube'); if (a.canales.includes(m[0])) return avisar('Ya lo sigues'); if (a.canales.length >= 12) return avisar('Como mucho, 12 canales'); a.canales.push(m[0]); pintar.forzar = true; pintar(); };
  return [titulo('Canales que sigues', 'Aprende de lo que mejor les va, sin copiar ninguna historia'), h('div', { clase: 'hoja' }, h('div', { clase: 'sumar' }, campo, h('button', { clase: 'boton', type: 'button', onclick: sumar }, 'Añadir')),
    a.canales.map(c => { const x = sabe[c]; return h('details', { 'data-k': 'canal-' + c }, h('summary', {}, h('span', {}, x?.nombre || c), x?.suscriptores > 0 && h('span', { clase: 'cuenta' }, corto(x.suscriptores))), h('div', {},
      x?.videos?.length ? x.videos.map(v => h('a', { clase: 'fila', style: 'text-decoration:none;color:inherit', href: `https://www.youtube.com/watch?v=${encodeURIComponent(v.id)}`, target: '_blank', rel: 'noopener' }, h('div', { clase: 'crece' }, v.titulo, h('div', { clase: 'suave' }, `${corto(v.vistas)} visitas, ${v.corto ? 'corto' : 'largo'}`)), h('span', { clase: 'nota sube' }, `×${v.veces.toLocaleString('es-ES')}`))) : h('p', { clase: 'suave' }, x?.error || (x ? 'Ningún vídeo suyo destaca ahora mismo.' : 'Se estudia esta noche.')),
      h('button', { clase: 'boton peligro', style: 'margin-top:12px', type: 'button', onclick() { a.canales = a.canales.filter(y => y !== c); pintar.forzar = true; pintar(); } }, 'Dejar de seguir'))); }))];
}

// ---------- Horas ----------
function calendario() {
  const a = E.ajustes, dias = [-2, -1, 0, 1, 2, 3, 4], el = claveDia(Date.now() + E.dia * 864e5), futuro = E.dia >= 0;
  const lista = delDia(el), solo = a.solo?.[el] || {};
  const quiere = { short: Math.max(...Object.values({ ...a.shorts, ...solo.shorts })), long: solo.largos?.youtube ?? a.largos.youtube }, hay = f => lista.filter(g => g[0].v.form === f && !g[0].v.piece && !g[0].v.order).length;
  const faltan = futuro && !a.pausado ? [[quiere.short - hay('short'), 'corto', 'cortos'], [quiere.long - hay('long'), 'largo', 'largos']].filter(([n]) => n > 0).map(([n, u, m]) => `${n} ${n === 1 ? u : m}`) : [];
  return [h('div', { clase: 'dias' }, dias.map(d => { const t = Date.now() + d * 864e5; return h('button', { type: 'button', 'aria-pressed': String(d === E.dia), onclick() { E.dia = d; pintar.forzar = true; pintar(); } }, h('span', {}, d === 0 ? 'hoy' : fecha(t, { weekday: 'short' })), h('b', {}, fecha(t, { day: 'numeric' }))); })),
    h('div', { clase: 'hoja', style: 'margin-top:12px' }, lista.map(g => filaDe(g, g.every(x => new Date(x.t) <= Date.now()))),
      faltan.length > 0 && h('p', { clase: 'suave', style: lista.length ? 'padding-top:13px' : '' }, `Por crear: ${faltan.join(' y ')}.`), !lista.length && !faltan.length && h('p', { clase: 'suave' }, futuro ? 'No hay nada previsto.' : 'Ese día no salió nada.'))];
}
function curvaDelDia(curva, marcas) {
  const max = Math.max(1, ...curva), X = m => 20 + m / 1440 * 600, pts = curva.map((v, i) => [X(i * 60 + 30), 130 - v / max * 105]), hay = curva.some(Boolean), ahora = fecha(Date.now(), { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).split(':');
  const linea = pts.map(([x, y], i) => { if (!i) return `M${x} ${y}`; const [a, b] = pts[i - 1], m = (a + x) / 2; return `C${m} ${b} ${m} ${y} ${x} ${y}`; }).join('');
  return h('div', { clase: 'hoja dia' }, s('svg', { viewBox: '0 0 640 212', role: 'img', 'aria-label': 'El día, con las horas en que te ven y en que sale cada vídeo' },
    ...(hay ? [s('path', { d: `${linea}V130H${pts[0][0]}Z`, fill: 'var(--oro)', opacity: .16 }), s('path', { d: linea, fill: 'none', stroke: 'var(--oro)', 'stroke-width': 3 })] : []),
    s('path', { d: 'M20 130H620', stroke: 'var(--raya)', 'stroke-width': 2 }), s('path', { d: `M${X(ahora[0] * 60 + +ahora[1])} 14V180`, stroke: 'var(--tinta2)', 'stroke-width': 1.5, 'stroke-dasharray': '3 5' }),
    [0, 6, 12, 18, 24].map(i => Object.assign(s('text', { x: Math.min(598, Math.max(36, X(i * 60))), y: 206, 'text-anchor': 'middle' }), { textContent: i + ' h' })),
    marcas.map(({ t, r }) => { const [a, b] = t.split(':'); return s('circle', { cx: X(a * 60 + +b), cy: { youtube: 145, tiktok: 159, instagram: 173 }[r], r: 5.5, fill: `var(--${{ youtube: 'yt', tiktok: 'tt', instagram: 'ig' }[r]})` }); })));
}
/** Lo que pasa cada noche sin que nadie toque nada, y si hoy ya ha pasado. */
function noche() {
  const H = +fecha(Date.now(), { hour: 'numeric', hourCycle: 'h23' }), hechos = E.panel.videos.filter(v => claveDia(v.date) === claveDia(Date.now()) && !v.piece).length;
  return h('div', { clase: 'hoja' }, h('ol', { clase: 'noche' }, [['0:00', 'Aprende y escribe', 'Mira qué ha gustado y por qué, pone al día el cuaderno y escribe las historias del día con sus imágenes.'], ['3:00', 'Monta los vídeos', 'Graba la voz, pone la música y los subtítulos y los deja programados.'], ['5:00', 'Todo listo', H >= 5 ? (hechos ? `Hoy se han creado ${hechos === 1 ? 'un vídeo' : hechos + ' vídeos'}.` : 'Hoy todavía no hay ninguno.') : 'Es la hora a la que deben estar todos.'], ['7:00', 'Repaso', 'Si falta algo, busca el fallo y lo vuelve a intentar.']].map(([t, x, y]) => h('li', {}, h('b', {}, t), h('div', {}, h('div', { clase: 'fuerte-t' }, x), h('p', { clase: 'suave' }, y))))));
}
function horas() {
  const p = E.panel, a = E.ajustes.horas, auto = a.modo !== 'manual', mitad = a.reparto === 'mitad', reco = p.horas_reparto?.[a.reparto] || p.horas_recomendadas, curva = Array.from({ length: 24 }, (_, i) => p.curva[String(i).padStart(2, '0')] || 0), pico = curva.indexOf(Math.max(...curva));
  const lasDe = (f, r) => { const c = E.ajustes[FALTAN[f]][r] || 0; if (!c) return []; if (auto) return reco[f]?.[r] || [];
    const l = a[FALTAN[f]][r] ||= []; while (l.length < c) l.push(['11:00', '18:00', '13:00', '20:00', '16:00', '22:30'].find(x => !l.includes(x)) || '12:00'); return l.slice(0, c); };
  const cambiar = manual => { a.modo = manual ? 'manual' : 'auto'; if (manual) for (const f of ['short', 'long']) for (const r of Object.keys(p.horas_recomendadas[f])) if ((a[FALTAN[f]][r]?.length || 0) < (E.ajustes[FALTAN[f]][r] || 0)) a[FALTAN[f]][r] = [...(reco[f]?.[r] || [])]; pintar(); };
  const marcas = ['short', 'long'].flatMap(f => Object.keys(p.horas_recomendadas[f]).flatMap(r => lasDe(f, r).map(t => ({ t, r }))));
  const fila = (f, r) => { const l = lasDe(f, r); return l.length > 0 && h('div', { clase: 'fila ' + r }, h('div', { clase: 'crece' }, nombre(r), h('div', { clase: 'horas' }, l.map((x, i) => [i === 0 || (x >= '15:00') !== (l[i - 1] >= '15:00') ? h('span', { clase: 'suave', style: 'flex-basis:100%' }, x < '15:00' ? 'Por la mañana' : 'Por la tarde') : null, auto ? h('b', {}, x) : h('input', { type: 'time', value: x, 'aria-label': `${REDES[r]}, vídeo ${i + 1}`, onchange(e) { if (e.target.value) { const o = a[FALTAN[f]][r]; o[i] = e.target.value; o.splice(l.length); barraGuardar(); } } })]).flat()))); };
  return [h('h2', { style: 'margin-top:8px' }, 'Calendario'), calendario(), titulo('Cada noche, sola'), noche(), titulo('Cuándo te ven'), curvaDelDia(curva, marcas),
    h('p', { clase: 'pie' }, p.dias_de_curva >= 7 ? `La curva es la gente viendo tus vídeos. Cuando más, sobre las ${pico}:00. Los puntos son tus publicaciones.` : 'Los puntos son tus publicaciones. La curva de cuándo te ven se va dibujando estos días.'),
    titulo('A qué hora salen'), h('label', { clase: 'hoja opcion' }, h('span', { clase: 'crece' }, h('h3', {}, 'Elegir las horas por mí'), h('span', { clase: 'suave' }, auto ? 'Usa las mejores horas en España y va aprendiendo de cuándo te ven a ti.' : 'Ahora mandas tú. Toca una hora para cambiarla.')), h('input', { type: 'checkbox', clase: 'interruptor', checked: auto, onchange: e => cambiar(!e.target.checked) })),
    auto && h('label', { clase: 'hoja opcion' }, h('span', { clase: 'crece' }, h('h3', {}, 'Mitad por la mañana, mitad por la tarde'), h('span', { clase: 'suave' }, mitad ? 'Así se comprueba qué rato funciona mejor.' : 'Ahora van a las mejores horas, sean cuando sean.')), h('input', { type: 'checkbox', clase: 'interruptor', checked: mitad, onchange(e) { a.reparto = e.target.checked ? 'mitad' : 'libre'; barraGuardar(); pintar(); } })),
    [['short', 'Vídeos cortos'], ['long', 'Vídeos largos']].map(([f, n]) => { const filas = Object.keys(p.horas_recomendadas[f]).map(r => fila(f, r)); return pliegue('hor-' + f, n, filas.some(Boolean) ? filas : h('p', { clase: 'suave' }, 'Ahora no se publica ninguno. Cámbialo en Mando.'), { abierto: true }); }),
    h('p', { clase: 'pie' }, 'Los vídeos se crean de madrugada, así que puedes elegir cualquier hora desde las 9:00.')];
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
  const contador = (f, r, tope) => h('div', { clase: 'fila ' + r }, h('div', { clase: 'crece' }, nombre(r)), h('div', { clase: 'contador' },
    h('button', { type: 'button', 'aria-label': `Menos en ${REDES[r]}`, onclick() { a[f][r] = Math.max(0, a[f][r] - 1); pintar(); } }, '−'), h('output', {}, String(a[f][r])), h('button', { type: 'button', 'aria-label': `Más en ${REDES[r]}`, onclick() { a[f][r] = Math.min(tope, a[f][r] + 1); pintar(); } }, '+')));
  const voz = Math.max(...Object.values(a.shorts)) + a.largos.youtube * 5, mucho = voz > p.voz.tope * .8;
  const vivos = (E.trabajos || []).slice(0, 8);
  return [h('label', { clase: 'hoja opcion', style: 'margin-top:8px' }, h('span', { clase: 'crece' }, h('h3', {}, a.pausado ? 'Canal en pausa' : 'Canal en marcha'), h('span', { clase: 'suave' }, a.pausado ? 'No se crea nada nuevo.' : 'Crea y publica solo cada día.')), h('input', { type: 'checkbox', clase: 'interruptor', checked: !a.pausado, onchange(e) { a.pausado = !e.target.checked; pintar(); } })),
    ...especiales(a).map(t => h('p', { clase: 'alerta' }, t)),
    titulo('Vídeos al día'), h('div', { clase: 'hoja' }, h('p', { clase: 'suave', style: 'padding-bottom:8px' }, 'Cortos'), Object.keys(REDES).map(r => contador('shorts', r, 6)), h('p', { clase: 'suave', style: 'padding:12px 0 0' }, 'Largos'), contador('largos', 'youtube', 3)),
    h('div', { clase: 'hoja' }, h('div', { clase: 'meta', style: 'margin:0' }, h('div', {}, h('span', {}, 'Voz gratis que gasta tu plan'), h('b', {}, `${voz} de ${p.voz.tope}`)), h('div', { clase: 'barra' }, h('i', { clase: mucho ? 'mucho' : 'ok', style: `width:${Math.min(100, voz / p.voz.tope * 100)}%` })), h('p', { clase: 'suave' }, mucho ? 'Vas muy justo: algún día puede quedarse un vídeo sin hacer.' : 'Un corto gasta 1 y un largo 5. Llevarlo a las tres redes no gasta más.'))),
    titulo('Cuéntame una idea', 'La convierto en historia y la publico. No quita sitio a los vídeos del día.'),
    h('div', { clase: 'hoja' }, h('textarea', { rows: 3, maxlength: 500, 'aria-label': 'Tu idea', placeholder: 'Un farero jubilado y el perro que lo esperaba cada noche', value: E.idea.texto, oninput(e) { E.idea.texto = e.target.value; } }),
      h('div', { clase: 'chips', style: 'margin:12px 0;padding:0' }, [['short', 'Corto'], ['long', 'Largo']].map(([k, t]) => h('button', { clase: 'chip', type: 'button', 'aria-pressed': String(E.idea.forma === k), onclick() { E.idea.forma = k; pintar.forzar = true; pintar(); } }, t))),
      h('button', { clase: 'boton amarillo', type: 'button', onclick: alPulsar(async () => { const idea = E.idea.texto.trim(); if (idea.length < 8) return avisar('Cuéntame un poco más'); E.idea.texto = ''; if (!await pedir({ forma: E.idea.forma, idea })) E.idea.texto = idea; }) }, 'Crear esta historia'),
      a.pedidos.slice(-5).reverse().map(o => { const x = p.pedidos?.[o.id] || { estado: 'espera' }, v = x.video && p.videos.find(y => y.id === x.video);
        return h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, h('div', { clase: 'fuerte-t' }, textoPedido(o)), x.estado === 'imposible' && h('div', { clase: 'suave' }, 'No ha salido una buena historia. Prueba a contarlo de otra forma.')), v ? h('button', { clase: 'chip', type: 'button', onclick: () => ficha(v) }, 'Ver') : h('span', { clase: 'nota ' + (x.estado === 'imposible' ? 'baja' : x.estado === 'hecho' ? 'sube' : '') }, { espera: 'En cola', hecho: 'Hecho', imposible: 'No salió' }[x.estado]),
          x.estado === 'espera' && h('button', { clase: 'chip', type: 'button', 'aria-label': 'Quitar este pedido', onclick() { a.pedidos = a.pedidos.filter(y => y.id !== o.id); pintar(); } }, 'Quitar')); })),
    titulo('Crear ahora', p.voz.agotada && 'La voz gratis de hoy se ha acabado. Vuelve a las 9:00.'),
    h('div', { clase: 'pila' }, h('button', { clase: 'boton fuerte', type: 'button', disabled: p.voz.agotada, onclick: alPulsar(() => lanzar('auto_youtube.yml', { dry_run: 'false', cuando: 'ahora' }, 'En marcha. Tu corto sale en unos 10 minutos.')) }, 'Crear un corto y publicarlo ya'),
      h('div', { clase: 'par' }, h('button', { clase: 'boton', type: 'button', disabled: p.voz.agotada, onclick: alPulsar(() => lanzar('auto_youtube.yml', { dry_run: 'false', cuando: 'programado' }, 'En marcha. Saldrá a la mejor hora libre.')) }, 'Corto a su mejor hora'), h('button', { clase: 'boton', type: 'button', disabled: p.voz.agotada, onclick: alPulsar(() => lanzar('largos.yml', { dry_run: 'false', cuando: 'ahora' }, 'En marcha. Un largo tarda más o menos una hora.')) }, 'Crear un largo')),
      h('button', { clase: 'boton', type: 'button', onclick: alPulsar(() => lanzar('pulso.yml', undefined, 'Mirando las tres redes. Listo en un minuto.')) }, 'Actualizar las visitas'),
      p.pendientes.length > 0 && h('button', { clase: 'boton', type: 'button', onclick: alPulsar(() => lanzar('replicas.yml', { cuantos: '5' }, 'Repartiendo los que faltan.')) }, `Repartir los ${p.pendientes.length} que faltan en alguna red`)),
    pliegue('haciendo', 'Qué está haciendo', vivos.length ? vivos.map(r => h('div', { clase: 'fila' }, h('div', { clase: 'crece' }, h('div', { clase: 'fuerte-t' }, TRABAJO[r.name] || r.name), h('div', { clase: 'suave' }, mayuscula(hace(r.created_at)))), r.status !== 'completed' ? [h('span', { clase: 'nota sube' }, 'En ello'), token && h('button', { clase: 'chip', type: 'button', async onclick() { try { await gh(`/actions/runs/${r.id}/cancel`, { method: 'POST' }); avisar('Parado'); setTimeout(trabajos, 3000); } catch (x) { avisar(x.message); } } }, 'Parar')]
      : h('a', { href: seguro(r.html_url), target: '_blank', rel: 'noopener', style: 'text-decoration:none', clase: 'nota ' + (r.conclusion === 'failure' ? 'baja' : r.conclusion === 'success' ? 'sube' : '') }, ESTADO[r.conclusion] || r.conclusion))) : h('p', { clase: 'suave' }, 'Todo tranquilo.'), { cuenta: vivos.some(r => r.status !== 'completed') ? 'En ello' : 'Tranquilo' }),
    titulo('Más ajustes'),
    pliegue('solo', 'Que lo haga solo', [['segunda_oportunidad', 'Segunda oportunidad', 'Si un vídeo no arranca en dos días, le pone otro título.'], ['listas', 'Listas en YouTube', 'Agrupa los vídeos por tipo de historia.']].map(([k, t, x]) => h('label', { clase: 'fila' }, h('span', { clase: 'crece' }, h('b', {}, t), h('span', { clase: 'suave', style: 'display:block' }, x)), h('input', { type: 'checkbox', clase: 'interruptor', checked: a[k] !== false, onchange(e) { a[k] = e.target.checked; pintar(); } })))),
    pliegue('trozos', 'Trozos de los largos', [h('p', { clase: 'suave' }, 'Partes de un largo en vertical, para TikTok e Instagram. No gastan voz.'), contador('trozos', 'tiktok', 3), contador('trozos', 'instagram', 3)], { cuenta: a.trozos.tiktok + a.trozos.instagram ? 'Encendidos' : 'Apagados' }),
    titulo('Conexiones', 'Se guardan solo en este móvil'),
    llave('token', 'GitHub', 'Para guardar cambios y crear vídeos', 'https://github.com/settings/personal-access-tokens/new', ['Pulsa «Conseguir la llave» y ponle un nombre.', 'En Repository access elige solo auto-youtube.', 'En Permissions pon Contents y Actions en «Read and write».', 'Créala, cópiala y pégala aquí.'], async v => { const r = await fetch(API, { headers: { Authorization: 'Bearer ' + v } }); if (!r.ok) throw new Error('GitHub no reconoce esa llave'); if (!(await r.json()).permissions?.push) throw new Error('Esa llave no puede escribir en auto-youtube'); }),
    llave('youtube', 'YouTube en directo', 'Para ver subir las visitas al momento', 'https://console.cloud.google.com/apis/credentials', ['Pulsa «Conseguir la llave» y entra con el Gmail del proyecto.', 'Crear credenciales, Clave de API.', 'Limítala a la web carlosgomezs.github.io y a YouTube Data API v3.', 'Cópiala y pégala aquí.'], async () => { if (E.panel.canal.id) await yt('channels', [E.panel.canal.id], 'id'); }),
    guiaAvisos(), guiaPermisos()];
}
function llave(clave, tituloL, para, enlace, pasos, probar) {
  const puesta = !!guardado.leer(clave), campo = h('input', { type: 'password', autocomplete: 'off', spellcheck: 'false', placeholder: 'Pega aquí la llave', 'aria-label': 'Llave de ' + tituloL });
  return h('details', { id: 'llave-' + clave }, h('summary', {}, h('span', {}, tituloL), h('span', { clase: 'nota' + (puesta ? ' sube' : ''), style: 'margin:0 0 0 auto' }, puesta ? 'Conectado' : 'Sin conectar')), h('div', {}, h('p', { clase: 'suave' }, para), puesta ? h('button', { clase: 'boton', style: 'margin-top:12px', type: 'button', onclick() { guardado.poner(clave, ''); if (clave === 'youtube') { E.vivoHora = 0; E.vivo = {}; E.base = null; } avisar('Desconectado'); pintar(); cabecera(); } }, 'Desconectar') : [
    h('ol', { style: 'padding-left:1.2em;margin:12px 0;display:grid;gap:7px' }, pasos.map(x => h('li', {}, x))), h('div', { clase: 'pila' }, h('a', { clase: 'boton', href: enlace, target: '_blank', rel: 'noopener' }, 'Conseguir la llave'), campo, h('button', { clase: 'boton fuerte', type: 'button', async onclick() {
      const v = campo.value.trim(); if (!v) return avisar('Pega antes la llave'); guardado.poner(clave, v);
      try { await probar(v); avisar('¡Conectado!'); pintar.forzar = true; await cargar(); trabajos(); directo(); } catch (e) { guardado.poner(clave, ''); avisar(e.message); }
    } }, 'Conectar'))]));
}
const SECRETOS = `https://github.com/${REPO}/settings/secrets/actions`;
const copiar = (texto, dicho) => async () => { try { await navigator.clipboard.writeText(texto); avisar(dicho); } catch { avisar('No se ha podido copiar'); } };
const estadoDe = (x, si, no) => h('span', { clase: 'nota' + (x ? ' sube' : ''), style: 'margin:0 0 0 auto' }, x ? si : no);
const pasosDe = (...li) => h('ol', { clase: 'pasos' }, li.map(x => h('li', {}, x)));
function guiaAvisos() {
  let canal = guardado.leer('avisos'); const hecho = E.panel.permisos?.avisos;
  if (!canal) { canal = 'un-minuto-' + [...crypto.getRandomValues(new Uint8Array(14))].map(x => (x % 36).toString(36)).join(''); if (!hecho) guardado.poner('avisos', canal); }
  const probar = h('button', { clase: 'boton fuerte', type: 'button', onclick: alPulsar(() => lanzar('pulso.yml', { probar_aviso: 'true' }, 'Te llegará en un minuto.')) }, 'Mandar un aviso de prueba');
  return h('details', { id: 'avisos-movil' }, h('summary', {}, h('span', {}, 'Avisos en el móvil'), estadoDe(hecho, 'Activados', 'Sin activar')), h('div', {}, h('p', { clase: 'suave' }, 'Cuando un vídeo se dispare, al acabar el día o si una red te necesita.'),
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
  return h('details', { id: 'permisos-youtube' }, h('summary', {}, h('span', {}, 'Permisos de YouTube'), estadoDe(todo && !x.falta_api, 'Dados', x.falta_api ? 'Falta un paso' : 'Faltan')), h('div', {}, h('p', { clase: 'suave' }, 'Para cambiar, mover o cancelar vídeos, saber en qué segundo se va la gente y contar las horas y el dinero.'),
    x.subir === false && h('p', { clase: 'alerta', style: 'margin-top:12px' }, 'Ahora mismo no se puede subir a YouTube. El Refresh token no encaja con tu ID de cliente o ha caducado: repite estos pasos.'),
    todo && !x.falta_api ? null : pasosDe(
      [h('span', {}, 'Activa la API de estadísticas, en el mismo proyecto de Google.'), h('a', { clase: 'boton', href: 'https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com', target: '_blank', rel: 'noopener' }, 'Activar la API')],
      ...(todo ? [] : [[h('span', {}, 'Copia los permisos. Luego abre OAuth Playground y, en la rueda de arriba, marca «Use your own OAuth credentials» con tu ID y tu secreto de cliente.'), h('button', { clase: 'boton', type: 'button', onclick: copiar(PERMISOS, 'Permisos copiados') }, 'Copiar los permisos'), h('a', { clase: 'boton', href: 'https://developers.google.com/oauthplayground/', target: '_blank', rel: 'noopener' }, 'Abrir OAuth Playground')],
      [h('span', {}, 'Pégalos en «Input your own scopes» y pulsa Authorize APIs. Elige tu canal y acepta todo.')],
      [h('span', {}, 'Pulsa «Exchange authorization code for tokens» y copia el Refresh token.')],
      [h('span', {}, 'En GitHub, pon ese valor en YOUTUBE_REFRESH_TOKEN, con el lápiz.'), h('a', { clase: 'boton', href: SECRETOS, target: '_blank', rel: 'noopener' }, 'Abrir los secretos')]]),
      [h('span', {}, 'Comprueba que funciona.'), comprobar])));
}
function llevarA(id) { ir('mando'); const d = document.getElementById(id); if (d) { d.open = E.abiertos[id] = true; d.scrollIntoView({ block: 'start' }); } }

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
function recordar(raiz) {
  for (const d of raiz.querySelectorAll('details')) { const k = d.dataset.k || d.id; if (!k) continue; if (k in E.abiertos) d.open = E.abiertos[k]; d.addEventListener('toggle', () => { E.abiertos[k] = d.open; }); }
}
function pintar() {
  const v = document.getElementById('vista'), foco = document.activeElement, igual = v.dataset.vista === E.vista;
  if (foco && v.contains(foco) && /^(INPUT|TEXTAREA)$/.test(foco.tagName) && foco.type !== 'checkbox' && !pintar.forzar) return;   // no se borra lo que estás escribiendo
  const lado = v.querySelector('.cartelera')?.scrollLeft || 0, etiqueta = foco && v.contains(foco) && foco.getAttribute('aria-label'); pintar.forzar = false;
  v.replaceChildren(...(E.panel ? VISTAS[E.vista][1]().flat(9).filter(Boolean) : [h('p', { clase: 'hoja', style: 'margin-top:20px' }, 'Preparando tus datos. Vuelve a abrir la app en un par de minutos.')]));
  recordar(v);
  if (igual) { const c = v.querySelector('.cartelera'); if (c) c.scrollLeft = lado; if (etiqueta) [...v.querySelectorAll('[aria-label]')].find(n => n.getAttribute('aria-label') === etiqueta)?.focus({ preventScroll: true }); }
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
