# Cómo se hacen los vídeos con muñecos animados

Decidido por Carlos el 30/12/2026: 4 cortos y 2 largos al día con muñecos, todos con movimiento, también las miniaturas, siempre con el estilo de
`guiones/ESTILO_DIBUJOS.md`, muy sentimentales y revisados uno a uno. Todo es gratis: dos modelos abiertos en las máquinas de GitHub.

## El orden de la noche

1. Escribir la historia y montar su guion (`COMO_SE_ESCRIBEN.md`, apartados 1 a 3).
2. Escribir su plan en `guiones/animacion/NOMBRE.json` y subirlo a `main`. **No subir todavía el guion**: sin sus clips no puede salir.
3. `reparto` → mirar los personajes → `dibujos` → mirar todos → repetir los malos → `clips` → mirar todos → repetir los malos.
4. Poner los clips en el guion, comprobar y subirlo.
5. Con los seis listos (o los que haya), `guiones/LISTO`. Al acabar, revisar los vídeos.

Se trabaja en cadena: en cuanto esté el plan de un corto se lanza, y mientras se dibuja se escribe la siguiente historia. Primero los cortos, que salen antes.

## El plan

    {"nombre": "2026-12-31-1-relojero", "formato": "vertical",
     "personajes": {"tomas": "A kind 70-year-old man with bushy white eyebrows, round glasses, a mustard wool waistcoat over a white shirt, warm brown eyes."},
     "portada": {"quien": ["tomas"], "dibujo": "Close-up of the old man holding a pocket watch against his chest, tears in his eyes, tender smile."},
     "escenas": [{"quien": ["tomas"], "dibujo": "…", "movimiento": "…"}]}

- `nombre`: minúsculas, números y guiones, igual que el guion. `formato`: vertical (cortos) u horizontal (largos).
- `personajes`: nombre corto en minúsculas sin tildes, y en inglés edad, pelo, cejas, ojos, un rasgo y una prenda de color distinta para cada uno. Si alguien sale con dos edades, son dos
  personajes («tomas» y «tomasjoven») con los mismos rasgos. Como mucho 3 juntos en una escena; con 2 sale mejor.
- `dibujo`: en inglés, qué se ve y qué cara pone cada uno, nombrándolos por su aspecto («the old man with the mustard waistcoat»), el lugar y la luz. Planos
  cercanos: la emoción está en la cara. Ropa y lugar iguales en escenas seguidas. Sin letras, números, espejos ni manos complicadas.
- `movimiento`: en inglés, un solo gesto pequeño y la emoción («he lowers his eyes, a tear rolls down his cheek, his chin trembles»). No pedir que hablen, anden ni se den la vuelta.
- **Cortos:** una escena por frase, de 12 a 15.
- **Largos:** de 80 a 95 escenas. Cada una lleva `"hasta": N`, la última frase que cubre, contando todas las frases del vídeo desde 1. De una a tres frases por
  escena: que ninguna pase de unos 12 segundos (30 palabras) y las más cortas, en los momentos fuertes. Texto de 2.300 a 2.800 palabras: más largo no da tiempo.

## Los turnos

    gh api -X POST repos/CarlosGomezS/auto-youtube/actions/workflows/animacion.yml/dispatches -f ref=main \
      -f 'inputs[plan]=NOMBRE' -f 'inputs[fase]=dibujos' -f 'inputs[maquinas]=7' -f 'inputs[semilla]=7' -f 'inputs[solo]='

- Fases: `reparto`, `dibujos`, `clips`. Resultado: rama `dibujos-NOMBRE` (p-tomas.png, 001.png…, portada.png) y rama `clips-NOMBRE` (001.mp4…, ya alargados).
- `solo`: lo que se repite («003 011», «portada» o el nombre de un personaje), con otra semilla. Si se cambia el texto, subir antes el plan a `main`.
- **Nunca más de 14 máquinas a la vez entre todos los turnos.** La cuenta tiene 20 y las comparte con otra app de Carlos que no puede esperar. Contarlas antes de lanzar.
- Tiempos por pieza: personaje, 6 min; dibujo vertical, 10-11; dibujo horizontal, 7-8; clip horizontal, unos 7; clip vertical, unos 20. Más 3 de preparación por máquina. Cuando
  una fase falla en alguna pieza, las demás se guardan igual: mirar cuáles faltan en la rama y pedir solo esas.

## Revisar: se mira TODO

Traer la rama (`git clone -q --depth 1 -b RAMA URL carpeta`) y juntar varias en una hoja para verlas de una vez, a tamaño suficiente para ver las caras.

- **Dibujos:** ¿es el mismo personaje (pelo, ropa, edad)?, ¿la cara dice lo que dice la frase?, ¿manos, ojos y número de personas bien?, ¿lugar, hora y ropa cuadran? Un dibujo malo da un clip malo.
- **Clips:** cuatro instantes de cada uno. Que la cara no se deforme, que nadie cambie, que no aparezcan cosas ni se derrita la imagen.
- Lo que no cuadra se repite con otra semilla o con el texto más sencillo, dos veces como mucho. Si sigue mal, se usa el clip bueno de una escena vecina, o el dibujo
  quieto (`d:dibujos-NOMBRE/007.png`: el programa mueve la cámara).

## Las portadas

`portada` del plan. En el largo, los protagonistas **a la derecha y muy grandes**, con la emoción en la cara, fondo sencillo y la mitad izquierda vacía: «…on the right side of the frame,
large close-up, plain dark warm background on the left half». En el corto, la cara grande en la mitad de arriba. La frase es `miniatura` (de 2 a 5 palabras que no repiten el título, mejor lo que alguien
dijo) y la escribe el programa: nunca dentro del dibujo. En los cortos, la portada son las últimas seis décimas del vídeo, y es lo que enseñan TikTok e Instagram en el perfil.
Verlas montadas antes de dar la salida, a tamaño grande y a 320 píxeles, y repetir las que no emocionen:

    python -c "from pathlib import Path; from src.thumbnail import build_doll_cover as b; b(Path('portada.png'), 'La frase', Path('assets/fonts/Baloo2.ttf'), Path('p.jpg'), vertical=False)"

## Poner los clips y salir

    python -m src.animation poner guiones/cortos/NOMBRE.json guiones/animacion/NOMBRE.json
    python -m src.workshop comprobar

En la descripción, además de «Relato de ficción», queda dicho que los dibujos están hechos con inteligencia artificial.

## Si algo falla

Que ningún día se quede sin vídeos. A las 6:30 se decide: el corto que no tenga sus clips sale con los dibujos quietos; el largo, con los clips que haya y el resto en dibujos quietos; y si
tampoco hay dibujos, con fotos de archivo, como antes. Mejor cinco vídeos bien que seis con uno roto.

## Lo aprendido

- 30/12: «Julián y Carmen», el primero. Los dibujos con referencia mantienen muy bien a cada personaje. Falló uno de 14 (dormido con traje): decir siempre la ropa si no es la de siempre.
