# Política de privacidad de Auto YouTube

Última actualización: 27 de diciembre de 2026

Auto YouTube es una herramienta personal que crea vídeos y los sube al canal de YouTube de su propietario. No está abierta a otros usuarios.

## Qué permiso de Google usa
Solo `youtube.upload`, que permite subir vídeos y miniaturas al canal. Con él no lee correos, contactos, comentarios ni el historial del propietario.

## Qué guarda
- El permiso de acceso (*refresh token*), en los secretos cifrados de GitHub Actions.
- El identificador de cada vídeo subido, la fecha y el tema, en el archivo `state/processed.json` de este repositorio, para no repetir temas.

## Con quién se comparten los datos
Los datos de la cuenta de Google no se venden ni se usan para publicidad, ni para entrenar modelos de IA. Solo se envían a YouTube para subir los vídeos. Si el propietario activa los avisos, el enlace de cada vídeo se le envía a su propio Telegram.

Los guiones se crean a partir de información pública de YouTube, que se envía a un servicio de IA. Ese envío no incluye datos de la cuenta de Google.

El uso de la información recibida de las API de Google cumple la [Política de Datos de Usuario de los Servicios de API de Google](https://developers.google.com/terms/api-services-user-data-policy), incluidos los requisitos de uso limitado. La herramienta usa los servicios de API de YouTube; se aplica también la [Política de Privacidad de Google](https://policies.google.com/privacy).

## Cómo retirar el permiso o borrar los datos
El propietario puede retirar el acceso en [myaccount.google.com/permissions](https://myaccount.google.com/permissions) y borrar los secretos y el historial en este repositorio.

## Contacto
[Abrir una incidencia en GitHub](https://github.com/CarlosGomezS/auto-youtube/issues)
