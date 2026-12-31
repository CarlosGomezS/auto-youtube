# Cómo se hacen los vídeos con muñecos animados

Decidido por Carlos el 30/12/2026: 4 cortos y 2 largos al día con muñecos, todos con movimiento, también las miniaturas, siempre con el estilo de
`guiones/ESTILO_DIBUJOS.md`, muy sentimentales y revisados uno a uno.
**Reglas suyas:** los personajes cambian en cada historia, pero el tipo de muñeco es siempre el mismo; TODO con movimiento, sin mezclar escenas quietas y animadas; se revisa todo
antes de que se publique, y si algo falla se retoca solo esa escena, no el vídeo entero.
**Gestos sencillos, lo justo y necesario:** UN gesto por escena (una mirada, una sonrisa, una lágrima, un parpadeo). Boca cerrada, sin movimientos raros, siempre en HD. Ante la duda, menos.
**Revisar fotograma a fotograma, con mucho detalle, y no equivocarse en nada grave** (Carlos, 30/12, «es una regla»). Lo grave (ojos, manos, bocas, caras que cambian) se repite siempre. Cuando está bien, se sube
directamente, sin preguntarle.
 Todo es gratis: dos modelos abiertos en las máquinas de GitHub.

## El orden de la noche

1. Escribir la historia y montar su guion (`COMO_SE_ESCRIBEN.md`, apartados 1 a 3).
2. Escribir su plan en `guiones/animacion/NOMBRE.json` y subirlo a `main`. **No subir todavía el guion**: sin sus clips no puede salir.
3. `reparto` → mirar los personajes → `dibujos` → mirar todos → repetir los malos → `clips` → mirar todos → repetir los malos.
4. Poner los clips en el guion, comprobar y subirlo.
5. Con los seis listos (o los que haya), `guiones/LISTO`. Al acabar, revisar los vídeos.

Se trabaja en cadena: en cuanto esté el plan de un corto se lanza, y mientras se dibuja se escribe la siguiente historia. Primero los cortos, que salen antes. **Ninguna máquina para los
largos (ni dibujos ni clips) mientras a los 4 cortos les falte algo por dibujar o animar:** el 31/12 se mezclaron y a las 6:30 solo había dos cortos montados.

## El plan

    {"nombre": "2026-12-31-1-relojero", "formato": "vertical",
     "personajes": {"tomas": "A kind 70-year-old man with bushy white eyebrows, round glasses, a mustard wool waistcoat over a white shirt, warm brown eyes."},
     "portada": {"quien": ["tomas"], "dibujo": "Close-up of the old man holding a pocket watch against his chest, tears in his eyes, tender smile."},
     "escenas": [{"quien": ["tomas"], "dibujo": "…", "movimiento": "…"}]}

- `nombre`: minúsculas, números y guiones, igual que el guion. `formato`: vertical (cortos) u horizontal (largos).
- `personajes`: nombre corto en minúsculas sin tildes, y en inglés edad, pelo, cejas, ojos, un rasgo y una prenda de color distinta para cada uno. Si alguien sale con dos edades, son dos
  personajes («tomas» y «tomasjoven») con los mismos rasgos. Como mucho 3 juntos en una escena; con 2 sale mejor.
- `modelo` (opcional): de quién se copia el TIPO de muñeco: `{"matilde": "carmen", "andres": "julian"}`. Son `julian` (por defecto), `carmen` y `lucia`, los de `assets/personajes/`. El
  30/12, sin modelo, salieron más realistas, con la cabeza pequeña: no valen. Al mirar el reparto, ponerlos al lado de Julián: misma familia, pero otra persona.
- `dibujo`: en inglés, qué se ve y qué cara pone cada uno, nombrándolos por su aspecto («the old man with the mustard waistcoat»), el lugar y la luz. **Planos cercanos de caras, de
  pecho para arriba, y las manos fuera de plano** («chest up, no hands visible»): la emoción está en la cara, y las manos es lo que se deshace. Los objetos, en un bolsillo o apoyados, no en la mano.
  Boca cerrada («closed-mouth smile»), los dos ojos visibles y diciendo hacia dónde miran. Una o dos personas. Ropa y lugar iguales en escenas seguidas. Sin letras, números ni espejos.
- `movimiento`: en inglés, expresivo pero pequeño, solo de la cara: mirada que baja, sonrisa que crece, barbilla que tiembla, ojos brillantes, respirar. No pedir parpadeos: es lo que peor hace, y alguno sale solo. Nada de hablar, andar, girarse,
  mover las manos o los brazos, coger ni dar cosas.
  Las lágrimas, ya en el dibujo («tears on her cheeks»), no cayendo: el clip va y vuelve, y subirían.
- **Cortos:** una escena por frase, de 12 a 15.
- **Largos:** de 50 a 60 escenas. Cada una lleva `"hasta": N`, la última frase que cubre, contando todas las frases del vídeo desde 1. De una a tres frases por
  escena: que ninguna pase de unos 20 segundos (50 palabras) y las más cortas, en los momentos fuertes. Texto de 2.300 a 2.800 palabras: más largo no da tiempo.

## Los turnos

    gh api -X POST repos/CarlosGomezS/auto-youtube/actions/workflows/animacion.yml/dispatches -f ref=main \
      -f 'inputs[plan]=NOMBRE' -f 'inputs[fase]=dibujos' -f 'inputs[maquinas]=7' -f 'inputs[semilla]=7' -f 'inputs[solo]='

- Fases: `reparto`, `dibujos`, `clips`. Resultado: rama `dibujos-NOMBRE` (p-tomas.png, 001.png…, portada.png) y rama `clips-NOMBRE` (001.mp4…, ya alargados).
- `solo`: lo que se repite («003 011», «portada» o el nombre de un personaje), con otra semilla. Si se cambia el texto, subir antes el plan a `main`.
- **Nunca más de 14 máquinas a la vez entre todos los turnos.** La cuenta tiene 20 y las comparte con otra app de Carlos que no puede esperar. Contarlas antes de lanzar.
- Tiempos por pieza: personaje, 11 min; dibujo, 10-11; clip, unos 13 con la mejora de nitidez (desde el 31/12 a las 6:50 son de 17 fotogramas; con 33 eran 35 minutos) (se anima a 704x1280 o 1280x704: por debajo de ese tamaño el modelo deforma ojos, bocas y manos). Más 3 de preparación por máquina. Cuando
  una fase falla en alguna pieza, las demás se guardan igual: mirar cuáles faltan en la rama y pedir solo esas.

## Revisar: se mira TODO

Traer la rama (`git clone -q --depth 1 -b RAMA URL carpeta`) y juntar varias en una hoja para verlas de una vez, a tamaño suficiente para ver las caras.

- **Dibujos:** ¿es el mismo personaje (pelo, ropa, edad)?, ¿la cara dice lo que dice la frase?, ¿manos, ojos y número de personas bien?, ¿lugar, hora y ropa cuadran? Un dibujo malo da un clip malo.
- **Clips:** ocho instantes de cada uno, y las CARAS AMPLIADAS (recorte de cada cara a 300 píxeles o más; en hojas pequeñas los fallos no se ven, y el 30/12 se colaron). Uno por uno:
  ¿las dos pupilas están y miran al mismo sitio, sin ojos en blanco ni bizcos?, ¿la boca y los dientes son normales y no bailan?, ¿las manos no aparecen, desaparecen ni se funden?, ¿sale algo nuevo en el fondo?
  Con un solo fallo no vale. Si solo fallan unos fotogramas (un párpado a medias, el final), se salva quitándolos:
  `python -m src.animation retocar clips/007-crudo.mp4 clips/007.mp4 "3 4 26-32"`, y se vuelve a subir la rama con el arreglado.
  **El arreglo que mejor queda (Julián y Carmen, 31/12):** casi todos los clips empiezan perfectos y abren la boca a partir del fotograma 9 o 10. Mirar los 12 primeros uno a uno, contar los que
  salen antes de que abra la boca o empiece a parpadear, y `python -m src.animation suavizar clips/005-crudo.mp4 clips/005.mp4 8`. Queda callado, natural y fluido, y no hay que repetir nada: bastan 5.
  En Julián se arreglaron así 8 de 14. Los que están bien enteros (risas, miradas) se dejan como están.
  Mirar también TODOS los fotogramas seguidos de los ojos en un parpadeo: Carlos vio una pupila transparente que en la hoja no se notaba.
- Lo que no cuadra se repite con otra semilla o con el texto más sencillo, dos veces como mucho. Si sigue mal, se alarga el clip bueno de la
  escena de al lado para que cubra esa frase. Nunca un dibujo quieto.

**Cuentas de la noche:** 4 cortos (unas 52 escenas) son unas 3 h con 14 máquinas; los 2 largos (unas 110), unas 5 h más. Por eso los cortos van primero y los largos acaban por la mañana: salen a las 18:10 y a las 21:10.
Todo debe estar programado a las 15:00 como muy tarde.

## Las portadas

`portada` del plan. En el largo, los protagonistas **a la derecha y muy grandes**, con la emoción en la cara, fondo sencillo y la mitad izquierda vacía: «…on the right side of the frame,
large close-up, plain dark warm background on the left half». En el corto, la cara grande en la mitad de arriba. La frase es `miniatura` (de 2 a 5 palabras que no repiten el título, mejor lo que alguien
dijo) y la escribe el programa: nunca dentro del dibujo. En los cortos, la portada son las últimas seis décimas del vídeo, y es lo que enseñan TikTok e Instagram en el perfil.
Verlas montadas antes de dar la salida, a tamaño grande y a 320 píxeles, y repetir las que no emocionen:

    python -c "from pathlib import Path; from src.thumbnail import build_doll_cover as b; b(Path('portada.png'), 'La frase', Path('assets/fonts/Baloo2.ttf'), Path('p.jpg'), vertical=False)"

## Poner los clips y salir

    python -m src.animation poner guiones/cortos/NOMBRE.json guiones/animacion/NOMBRE.json
    python -m src.workshop comprobar

**Ensayo antes de subir.** Con el guion ya en `main`, se monta sin publicar y se mira entero:

    gh api -X POST repos/CarlosGomezS/auto-youtube/actions/workflows/auto_youtube.yml/dispatches -f ref=main \
      -F 'inputs[dry_run]=true' -f 'inputs[cuando]=ahora' -f 'inputs[guion]=NOMBRE'        (largos.yml para los largos)

Deja en la rama `revision-short` o `revision-long` hojas con un fotograma cada 3 o 12 segundos, con sus subtítulos, y la portada. Se comprueba que cada imagen cuadra con lo que se dice, y se retoca
solo la escena que falle. La voz queda guardada: el definitivo no la vuelve a pedir. Van de uno en uno; mientras se monta uno, se revisa el anterior. Cada turno pisa la rama: LEEME.txt dice de cuál es.
Cuando los seis están bien, `guiones/LISTO`. Y al acabar, un último vistazo a las hojas de cada definitivo: están programados y sin publicar, así que todavía se puede cancelar.

En la descripción, además de «Relato de ficción», queda dicho que los dibujos están hechos con inteligencia artificial.

## Si algo falla

El objetivo son las 9:00, pero lo que manda es la hora de salida (si nadie da la salida, el programa empieza solo a las 11:17 con los cortos y a las 17:37 con los largos, y lo que falte lo inventa Gemini con fotos: hay que ir por delante): el primer corto sale sobre las 13:00 y los largos, a las 18:10 y 21:10. Si algo se retrasa, se termina por la mañana. Nunca se
rellena con dibujos quietos: antes, menos escenas y cada clip cubriendo más frases. Solo si a las 11:30 un corto (o a las 15:00 un largo) no tiene arreglo, ese vídeo va entero con fotos de archivo, y se dice.

## Lo aprendido

- 30/12: «Julián y Carmen», el primero. Los dibujos con referencia mantienen muy bien a cada personaje. Falló uno de 14 (dormido con traje): decir siempre la ropa si no es la de siempre.
- 30/12, 21:43: Carlos vio Julián y Carmen y le encantan los muñecos, pero no los fallos: ojos que se van, manos que desaparecen, bocas y gestos raros, poca nitidez. Pidió que estén «en todo momento en HD», naturales y
  expresivos. Causas: animar a 512x896, clips largos (65 fotogramas) y pedir gestos con las manos. Por eso las reglas de arriba.
- 31/12: con dos planes de 89 y 84 escenas, los largos no caben en la noche. De 50 a 60 como mucho.
- 31/12: con 17 fotogramas en vez de 33, las dos escenas de prueba salieron enteras bien, con la boca cerrada, y en 13 minutos. Es lo normal desde ahora, sin poner nada en el plan.
- 31/12: en «La factura», la gente del fondo de la escena 2 sale con cara de persona real, no de muñeco. En `dibujo` no poner gente de fondo («no other people»), o decir que son muñecos iguales.
