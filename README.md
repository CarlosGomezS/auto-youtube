# Auto YouTube

Cada día, GitHub Actions cruza los vídeos de canales pequeños que rinden muy por encima de lo normal con lo más buscado en Google y las noticias del día. Elige el tema con más tirón, escribe un guion original, monta el vídeo y lo sube a tu canal.

[Política de privacidad](PRIVACIDAD.md) · [Condiciones del servicio](CONDICIONES.md)

```
.
├── .github/workflows/
│   ├── auto_youtube.yml                 Shorts: horario y lanzamiento manual
│   ├── largos.yml                       vídeos largos: horario y lanzamiento manual
│   └── generar.yml                      pasos comunes
├── assets/
│   ├── fonts/                           Anton (licencia OFL)
│   └── music/                           pon aquí tus pistas libres de derechos (opcional)
├── scripts/
│   ├── setup_oauth.py                   se ejecuta una sola vez en tu ordenador
│   └── demo_offline.py                  vídeo de prueba sin claves ni internet
├── src/
│   ├── main.py                          orquestador
│   ├── outlier_finder.py                detector y Outlier Score
│   ├── trends.py                        tendencias de Google y noticias
│   ├── topic_selector.py                elige la mejor idea del día
│   ├── themes.py                        tipos de vídeo: qué cuentan y cómo
│   ├── experiment.py                    reparte los tipos y elige al ganador
│   ├── variety.py                       rotación de estilos, voces y campos
│   ├── music_maker.py                   compone la música de cada vídeo
│   ├── script_generator.py              análisis y guion original
│   ├── llm.py                           Gemini (gratis) o Claude
│   ├── long_script.py                   guion largo por capítulos
│   ├── long_builder.py                  montaje de vídeos largos
│   ├── video_builder.py                 montaje, render y validación
│   ├── tts.py / visuals.py              adaptadores de voz y B-roll
│   ├── subtitles.py / thumbnail.py      ASS, SRT y miniatura
│   ├── notifier.py                      envío a Telegram
│   ├── uploader.py                      subida resumible
│   ├── quota.py / state_store.py        cuota e historial
│   └── config.py / logging_utils.py / media.py
├── state/                               processed.json y quota.json (los actualiza el bot)
├── tests/
├── config.yaml                          todo lo editable
├── requirements.txt
└── .env.example
```

## Coste: 0 €

| Pieza | Servicio | Si te pasas del cupo |
|---|---|---|
| Ejecución diaria | GitHub Actions, plan Free (unos 2.000 minutos al mes en repositorios privados) | se detiene |
| Guion | Gemini, plan gratuito | prueba otro modelo gratuito o espera al día siguiente |
| Voz | edge-tts | sin cupo publicado |
| Clips | Pixabay | espera a que se renueve |
| Búsqueda y subida | YouTube Data API | se detiene antes de pasarse |

Para que nadie pueda cobrarte: no pongas tarjeta en GitHub ni **actives la facturación** en los proyectos de Google. Sin método de pago, al agotarse un cupo el servicio se para.

En el plan gratuito, el texto que recibe Gemini (datos públicos del vídeo encontrado y tu guion) puede quedar sujeto a las condiciones de uso de datos de Google.

## Puesta en marcha (una sola vez)

Se puede hacer entera desde el navegador, sin instalar nada. Cada dato que copies va a un **secreto** de GitHub: Settings > Secrets and variables > Actions > New repository secret.

### 1. Repositorio
Crea un repositorio en GitHub y sube estos archivos, incluida la carpeta oculta `.github`. Tiene que ser **público** al menos hasta completar el paso 5, porque Google exige una página principal y una política de privacidad accesibles. Los secretos nunca se ven, pero el código, el historial y los vídeos de prueba sí. Después, edita `keywords` en `config.yaml`.

### 2. Dos claves gratuitas
| Dónde | Secreto |
|---|---|
| aistudio.google.com/apikey > Crear clave | `GEMINI_API_KEY` |
| pixabay.com/api/docs, con la sesión iniciada | `PIXABAY_API_KEY` |

### 3. Clave de YouTube (console.cloud.google.com)
1. Crea un proyecto y activa **YouTube Data API v3**.
2. Credenciales > Crear > **Clave de API**, restringida a YouTube Data API v3. Guárdala como `YOUTUBE_API_KEY`.

### 4. Primera prueba
Actions > **Shorts** (o **Vídeos largos**) > Run workflow, con *Generar sin subir* marcado. Al terminar, descarga el MP4 en *Artifacts*. Hasta aquí no hace falta el permiso de tu canal.

### 5. Permiso para subir a tu canal
En el mismo proyecto de Google Cloud:
1. Google Auth Platform: tipo **Externo**, con tu correo.
2. Público > **Publicar aplicación**, hasta que ponga *En producción*. Hazlo antes de seguir: en *Prueba*, el permiso caduca a los 7 días. Si el botón está desactivado, completa antes *Información de la marca* (sustituye `USUARIO`) y guarda:
   - Página principal: `https://github.com/USUARIO/auto-youtube`
   - Política de privacidad: `https://github.com/USUARIO/auto-youtube/blob/main/PRIVACIDAD.md`
   - Condiciones: `https://github.com/USUARIO/auto-youtube/blob/main/CONDICIONES.md`
   - Dominio autorizado: `github.com`

Ahora elige una vía:

**A. Desde el navegador (sirve el móvil)**
1. Credenciales > Crear > ID de cliente OAuth > **Aplicación web**. En *URI de redirección autorizados* pon `https://developers.google.com/oauthplayground`. Guarda los dos valores como `YOUTUBE_CLIENT_ID` y `YOUTUBE_CLIENT_SECRET`.
2. Abre esa misma dirección. En la rueda dentada, marca **Use your own OAuth credentials**, pega ambos valores y comprueba que *Access type* sea **Offline**.
3. En *Step 1*, pega estos cuatro permisos, separados por espacios, en el recuadro de scopes propios: `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube https://www.googleapis.com/auth/yt-analytics.readonly https://www.googleapis.com/auth/yt-analytics-monetary.readonly` (con solo el primero se sube, pero no se pueden cambiar vídeos ni leer la audiencia) y pulsa **Authorize APIs**. Elige tu canal. Si avisa de app no verificada: Configuración avanzada > Ir a la app (es la tuya).
4. En *Step 2*, pulsa **Exchange authorization code for tokens** y guarda el *Refresh token* como `YOUTUBE_REFRESH_TOKEN`.

**B. Con Python en un ordenador**
1. Crea el cliente OAuth como **App de escritorio** y descarga el JSON.
2. Ejecuta:
```bash
pip install google-auth-oauthlib
python scripts/setup_oauth.py client_secret.json
```
3. Copia los tres valores que muestra en los secretos y borra el JSON.

### Recibir cada vídeo en el móvil (opcional, gratis)
1. En Telegram, abre **@BotFather**, envía `/newbot` y sigue los pasos. Guarda el token como secreto `TELEGRAM_BOT_TOKEN`.
2. Abre tu bot nuevo y envíale «hola».
3. En el navegador, abre `https://api.telegram.org/bot<TOKEN>/getUpdates` con tu token. Guarda el número que sale en `"chat":{"id":` como `TELEGRAM_CHAT_ID`.

Te llegará cada vídeo con su título, descripción y etiquetas, se suba a YouTube o no.

### TikTok e Instagram (opcional, gratis)
Cada Short se publica también allí a través de [Buffer](https://buffer.com), cuyo plan gratuito admite tres cuentas e incluye la clave de API.
1. Crea la cuenta de TikTok y la de Instagram (esta, de tipo profesional) y conéctalas en Buffer.
2. En `publish.buffer.com/settings/api` crea una clave y guárdala como secreto `BUFFER_API_KEY`. Nada más: detecta solo las cuentas conectadas.

Si falla, el vídeo de YouTube no se ve afectado. Los largos no se replican.

### 6. Automático
No hay que activar nada: en cuanto existe el secreto `YOUTUBE_REFRESH_TOKEN`, se publica solo, en **público** (horas de España en invierno; una más en verano):

| Workflow | Qué publica | Empieza | Repesca |
|---|---|---|---|
| `largos.yml` | los largos que pida `ajustes.json` | cada dos horas, desde las 09:37 | |
| `auto_youtube.yml` | los Shorts que pida `ajustes.json` | cada hora, de 09:17 a 21:17, hasta completar el día | |
| `informe.yml` | `INFORME.md` con las visitas por tipo | 19:10 | |

Los largos necesitan el **teléfono verificado** en youtube.com/verify: sin eso, YouTube no admite vídeos de más de 15 minutos ni miniaturas propias.

| Variable (Settings > Secrets and variables > Actions > Variables) | Efecto |
|---|---|
| `DRY_RUN` = `true` | deja de subir; sigue generando los vídeos como prueba |
| `PRIVACY_STATUS` = `private` o `unlisted` | sube sin publicar |

Para pararlo del todo: Actions > entra en cada workflow > ··· > Disable workflow.

**Sobre la cantidad.** La [política de spam](https://support.google.com/youtube/answer/2801973) de YouTube prohíbe usar IA para producir en masa vídeos parecidos y puede costar la monetización o el canal. Por eso rotan el campo temático, la estructura narrativa y la música, y no se repiten temas. Aun así, cinco al día tiene más riesgo que uno: si llega un aviso, baja `max_per_day` en `config.yaml`.

### Cuándo te necesitará
GitHub te avisa por correo si una ejecución falla. Lo más probable: que Google retire el permiso del canal (repite el paso 5) o que Google cambie los modelos gratuitos (actualiza `gemini_models` en `config.yaml`).

### Cuando el canal dé dinero
Se cambia con una variable y su secreto, sin tocar el código:

| Mejora | Variable | Secreto |
|---|---|---|
| Voz más natural | `TTS_PROVIDER` = `elevenlabs` (y `elevenlabs_voice_id` en `config.yaml`) u `openai` | `ELEVENLABS_API_KEY` u `OPENAI_API_KEY` |
| Guion con Claude | `SCRIPT_PROVIDER` = `claude` (y añade `anthropic>=2.25,<3` a `requirements.txt`) | `ANTHROPIC_API_KEY` |

### Sobre la auditoría de YouTube
Entre julio de 2020 y noviembre de 2026, los vídeos subidos desde un proyecto sin auditar quedaban bloqueados en privado. El [historial de cambios de la API](https://developers.google.com/youtube/v3/revision_history) indica que esa restricción se retiró el 2 de noviembre de 2026, aunque algunas páginas de la documentación aún mostraban el aviso antiguo. Si pides `public` y el registro dice que YouTube lo ha dejado en `private`, solicita la [auditoría](https://support.google.com/youtube/contact/yt_api_form). También hace falta para ampliar la cuota.

## Cómo se puntúa

```
ratio_subs    = vistas / max(suscriptores, 100)          mínimo 5
ratio_mediana = vistas / mediana de sus últimos vídeos   mínimo 3
score         = raíz(min(ratio_subs, 1000) × min(ratio_mediana, 1000))
```
La media geométrica premia a los vídeos que destacan en los dos ratios a la vez. La mediana excluye al propio candidato y compara Shorts con Shorts si hay muestra suficiente.

## Experimento: qué tipo de vídeo funciona
El programa prueba varios tipos y acaba dedicándose al mejor (`experiment` en `config.yaml`):

**Ahora mismo solo están activos los sentimentales**: `emotivo` en Shorts e `historias` en largos (ocho historias cortas seguidas, con un plano por frase). El resto queda en reserva: basta añadirlos a `experiment.themes`.

| Shorts | Largos |
|---|---|
| `trucos`: trucos de casa | (sin largo: el material de archivo no puede enseñar los pasos) |
| `emotivo`: historias sentimentales | `relatos`: relatos emotivos, 14 min |
| `epico`: hazañas reales | `epico_largo`: documental épico, 14 min |
| `quepasaria`: ¿qué pasaría si...? | `quepasaria_largo`, 14 min |
| `miedo`: relatos y leyendas | `miedo_largo`, 14 min |
| | `dormir`: historias para dormir, unos 45 min |

En reserva: `enigmas`, `reales`, `mente`, `misterios` y `documental`.

La clasificación sale en el resumen de cada ejecución. Shorts y largos se comparan por separado. No hace falta borrar los vídeos que no funcionan: hacerlo descuenta sus horas vistas.

La **música** se compone para cada vídeo (`src/music_maker.py`): piano, cuerdas y chelo, sin derechos de terceros. Si pones pistas en `assets/music`, se usan esas.

Los relatos inventados llevan «Relato de ficción» en la descripción y nunca se presentan como historias reales. No se usan escenas ni personajes de películas: tienen derechos de autor.

## La app (panel de control)
`docs/` es una app web para el móvil: visitas de las tres redes, todos los vídeos, lo aprendido, cuándo te ve la gente y los mandos.
1. Actívala en Settings > Pages > Deploy from a branch > `main` y carpeta `/docs`. Queda en `https://carlosgomezs.github.io/auto-youtube/`.
2. Para que pueda guardar cambios y lanzar vídeos, crea una llave en github.com/settings/personal-access-tokens: solo este repositorio, con *Contents* y *Actions* en lectura y escritura. Se pega en la app (Mando > Tus llaves) y se guarda solo en ese móvil.
3. Para ver YouTube en directo, pega también la clave de YouTube.

Desde la app también se puede:
- **Pedir vídeos** («Haz otro como este» y «Cuéntame una idea»). Quedan en `pedidos`, dentro de `ajustes.json`, y se crean en cuanto hay voz, además de los del día.
- **Cambiar lo que aún no ha salido**: título, hora o que no salga (`cambios.yml` y `src/manage.py`). Si YouTube falla, no se toca ninguna red.
- **Ver cuánto aguanta la gente** cada vídeo (`src/audience.py`, con la YouTube Analytics API activada). También lo usa el aprendizaje.
- **Trozos de los largos** (`trozos.yml`, `src/pieces.py`): cada historia de un largo, en vertical, para TikTok e Instagram, con la voz ya grabada.
- **Segunda oportunidad** (`src/rescue.py`): otro título si un vídeo no arranca en dos días, y mide si ha servido.
- **Listas de reproducción** (`src/playlists.py`), **canales a seguir** (`src/followed.py`) y **resumen del domingo** (`src/weekly.py`). Los lanza cada tarde `mejoras.yml`.
- **Aprender de todo**: además de las visitas, `src/observe.py` mide el tipo de título, cómo empieza, quién protagoniza, la duración, la hora y el día, y lee comentarios, títulos cambiados y lo que decides tú. Lo que descubre cada día queda en `state/diario.json`.
- **Recibir avisos** con ntfy (secreto `NTFY_TOPIC`, `src/alerts.py`).
- **Leer comentarios** con una respuesta sugerida (`src/replies.py`); la envías tú.

El repositorio es público: los ingresos se guardan cifrados, y de los comentarios solo se guarda la respuesta sugerida.

Lo que decides se guarda en `ajustes.json`: vídeos al día por red, horas, temas apagados, indicaciones y pausa. Cada hora, los workflows miran si falta algún vídeo, lo crean y lo dejan programado para su hora (YouTube con publicación programada; TikTok e Instagram, en Buffer). `pulso.yml` lee las visitas cada 20 minutos y prepara `state/panel.json`.

## Cómo aprende
Cada día, `informe.yml` junta las visitas de YouTube, TikTok e Instagram (estas dos, a través de Buffer) y:
1. **Puntúa cada vídeo** solo por YouTube, comparándolo con lo normal del canal: visitas, me gusta, comentarios y cuánto aguanta la gente. TikTok e Instagram se miden, pero no cuentan. No juzga nada con menos de un día.
2. **Mide qué funciona**: estructura, tema y música. Desde 8 vídeos puntuados, lo que mejor va sale más a menudo, sin dejar de probar cosas nuevas.
3. **Escribe lecciones**: Gemini compara los mejores con los peores, y con lo que triunfa en otros canales, y deja qué repetir, qué evitar y qué probar. El editor y el guionista las leen antes de cada vídeo.

Todo queda en `INFORME.md`, `state/rendimiento.json` y `state/lecciones.json`.

## Cómo elige el tema
1. Reúne los mejores outliers, las tendencias de búsqueda (`trends.geo`) y los titulares (`trends.news_feeds`).
2. Consulta las visitas de los vídeos ya publicados en el canal para aprender qué funciona.
3. El modelo propone 5 ideas de campos distintos y las puntúa por interés, evitando los temas ya tratados.
4. Se escribe el guion de la mejor, con una estructura narrativa que rota; si no sale bien, se prueba la siguiente.

De las noticias aprovecha el interés, pero explica el fenómeno que hay detrás. En accidentes y catástrofes no especula sobre causas, culpables ni víctimas: no tiene forma de verificarlo.

## Cuota
Desde junio de 2026 las búsquedas (100 al día) y las subidas (100 al día) tienen contador propio; el resto comparte 10.000 unidades. Con 7 palabras clave, cada ejecución usa 7 búsquedas y, como mucho, unas 120 unidades. `state/quota.json` lleva la cuenta y el proceso se detiene antes de pasarse.

No se usa `yt-dlp`: YouTube suele bloquear las IP de centros de datos como las de GitHub y la API ya cubre todo con poca cuota. El RSS sirve para vigilar canales concretos (`seed_channels`) sin gastar.

## Límites que conviene conocer
- **Monetización.** YouTube no monetiza el contenido repetitivo, hecho con plantilla o que parezca producido en masa, ni las personas creadas con IA que tratan temas sensibles, como finanzas o salud. Un canal totalmente automático encaja de lleno en ese riesgo. Revisar cada vídeo en `private` y aportar tu criterio lo reduce.
- **Datos falsos.** El guion pasa una segunda revisión, pero el modelo no consulta fuentes. Comprueba fechas y cifras antes de publicar.
- **Plagio.** Se rechaza cualquier secuencia de 8 palabras idéntica al original y los títulos casi iguales. Sin transcripción, solo se puede comparar con la descripción.
- **Transcripciones.** Suelen fallar desde GitHub Actions; en ese caso se trabaja con título, descripción y etiquetas.
- **edge-tts** usa un servicio no oficial de Microsoft: puede dejar de funcionar y no concede una licencia comercial explícita. Para un canal monetizado, valora OpenAI o ElevenLabs.
- **Música.** Si añades pistas propias a `assets/music`, usa la Biblioteca de audio de YouTube y revisa si exigen atribución.
- **Miniaturas.** En formato largo necesitas el teléfono verificado (youtube.com/verify).

## Problemas frecuentes
| Mensaje | Solución |
|---|---|
| `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` o `YOUTUBE_REFRESH_TOKEN` no es correcto | Vuelve a copiar ese dato (paso 5) y edita el secreto |
| `Hoy no hay ningún outlier` | Baja `min_views` o `min_subs_ratio`, o añade palabras clave |
| `Ningún modelo gratuito de Gemini responde` | Se ha agotado el cupo del día: mañana vuelve a funcionar |
| `edge-tts no responde` | Relanza el trabajo o cambia `voice.provider` |
| El historial no se guarda (403 en `git push`) | Settings > Actions > General > Workflow permissions > Read and write |

## Uso en local
```bash
pip install -r requirements.txt        # y FFmpeg, fluidsynth y fluid-soundfont-gm en el sistema
python -m pytest -q
python scripts/demo_offline.py         # sin claves
cp .env.example .env                   # rellénalo
set -a; source .env; set +a; python -m src.main
```
