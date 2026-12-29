# Cómo se escriben las historias a mano

Las historias de `guiones/*.json` (largos) y `guiones/cortos/*.json` (cortos) se usan antes que nada, por orden de nombre. Si no hay, o si
una está mal, las escribe Gemini ese día sin que nadie haga nada. Cada una se usa una sola vez. El canal se llama «Un Minuto para Sentir».

## 1. Mirar qué falta y qué está funcionando

    python -m src.workshop faltan

Antes de escribir, leer `state/lecciones.json` (lo aprendido), `state/rendimiento.json` (visitas, tiempo visto y nota de cada vídeo) y los textos y
giros de `state/processed.json`, `state/processed_long.json` y `guiones/`: ninguna historia puede repetirse, ni con otro personaje.

## 2. La historia

- Solo historias sentimentales, inventadas y realistas, en castellano de España. Son «Relato de ficción»: nunca «historia real».
- Lo que mejor funciona: alguien HACE algo raro a la vista de todos, una y otra vez, que parece una manía o un desprecio, y al final se
  entiende que cuidaba de alguien. Lo que peor: un objeto escondido en un cajón y una nota que lo explica.
- La primera frase cumple ya lo que promete el título. Cada frase abre una duda o la responde.
- Detalles concretos y gestos, no adjetivos. Frases que se puedan ver: casi cada una nombra algo que se puede filmar.
- El final consuela, sin moraleja, sin frases de taza y sin pedir suscripciones ni «me gusta».
- Tiene que cuadrar: edades, tiempos, quién sabía qué. Sin violencia, suicidio, abusos, tragedias reales, consejos médicos ni menores en peligro.
- Variar de verdad: protagonistas, relaciones, lugares, oficios y gestos distintos entre sí y a los últimos días. No siempre madres ni muertes.
- Al acabar, releer como alguien que se aburre: ¿en qué frase pasaría al siguiente vídeo? Esa se quita o se cambia por algo que pase.
- Se lee en voz alta: sin guiones de diálogo, comillas, paréntesis, siglas ni símbolos; los números, en letra.

**Corto:** de 90 a 115 palabras, de 9 a 12 frases, una por plano, y la respuesta antes del final. Título de 35 a 70 caracteres; «Por qué…»
es el que mejor va, pero no en todos. De los 2 del día, 1 a lo seguro y 1 que pruebe algo distinto.

**Largo:** UNA sola historia en 10 capítulos, de 2.500 a 4.500 palabras (de 16 a 30 minutos, lo que pida, sin relleno), de 140 a 200 frases de
48 palabras como mucho. En los primeros 30 segundos: el gesto raro, lo que está en juego y una promesa. Cada capítulo responde una pregunta y
abre otra; hacia la mitad, algo cambia el sentido de lo que creíamos, y queda una última vuelta para el capítulo 8 o 9. Pocos personajes, con
defectos y dinero justo, que no dicen lo que sienten a la primera. Ninguna frase ni escena repetida. Tres títulos buenos y distintos: si el
primero no arranca, el programa prueba los otros.

### El listón: pocos y muy buenos

Desde el 30/12/2026 se hace 1 largo y 2 cortos al día, para que cada uno sea de verdad distinto. YouTube no paga (y puede cerrar) los canales
de vídeos en serie, con plantilla o que manipulan las emociones. Así que, cada noche:

1. **Diez ideas antes de escribir una.** Apuntar 10 para el largo y 10 para los cortos, en una frase. Tachar las que se parezcan a algo ya
   contado, las que se adivinen a la mitad y las que solo busquen la lágrima. Escribir la mejor, no la primera.
2. **La prueba del vecino.** ¿Se la contaría alguien a un amigo mañana, en una frase? Si no, no vale.
3. **Nada de molde.** Mirar los últimos 10 vídeos y cambiar al menos tres cosas: quién cuenta la historia, la edad y el oficio del protagonista,
   el lugar, la época del año, cómo empieza la primera frase, el tipo de final y la emoción (también ternura, humor, orgullo, alivio o rabia).
   No todo gesto raro esconde un sacrificio, ni todo final es una revelación.
4. **Verdad.** Dos o tres detalles que solo sabría quien lo ha vivido: un oficio bien contado, una comida, una costumbre de pueblo, una frase
   que dice la gente. Los personajes se equivocan y quieren cosas que chocan.
5. **Dos correcciones enteras,** en vueltas separadas: en la primera, quitar todo lo que no haga falta y lo que ya se supone; en la segunda,
   leer en voz alta y arreglar lo que suene a escrito, a máquina o a frase bonita.
6. **Nota.** Puntuar de 1 a 10 el arranque, la intriga, la sorpresa, la verdad y el final. Si algo baja de 8, se reescribe esa parte. Si la idea no
   da para más, se cambia de idea.

Si Carlos ha dejado ideas o recuerdos suyos en `guiones/IDEAS_DE_CARLOS.md`, van primero: es lo que más distingue al canal. Se cambian los nombres
y cualquier dato que permita reconocer a alguien, y se siguen contando como relato de ficción.

## 3. El borrador

Un archivo de texto por historia, llamado `AAAA-MM-DD-1-palabra.txt`, fuera del repositorio. Primero los datos, uno por línea (`\n` es un salto
de línea); después `---`; después una frase por línea con su búsqueda de imagen en inglés, de 2 a 4 palabras y literal.

    tema: camisa tendida cada lunes
    angulo: Tiende una camisa para que un vecino solo sepa que hay alguien
    titulos: Título principal | Segundo título | Tercer título
    descripcion: Frase que engancha.\n\nDe qué va.\n\n¿Pregunta sencilla?\n#uno #dos #tres
    etiquetas: historias emotivas, relato corto, abuelas (de 10 a 12)
    miniatura: Hasta cuatro palabras
    campo: vecinos
    estilo: gesto
    ---
    Cada lunes, mi abuela tendía una camisa que no era de nadie.|white shirt clothesline

`estilo`, en los cortos: lo que haya en EMOTIVE_STYLES de `src/themes.py`; en los largos: secreto, ausencia, segunda_oportunidad u otro del
tema «novela». Los largos llevan además `busqueda_miniatura` (inglés), `aspecto` (protagonista, inglés) y `mundo` (personajes con edad, lugar,
época del año y objetos), un título por capítulo (`# Título | Resumen de una frase`) y una pausa al final de cada línea: nada, `s` (corta) o
`l` (larga, para los golpes): `Era ciego.|old man closed eyes|l`.

    python -m src.workshop montar /ruta/2026-12-30-1-camisa.txt

## 4. Las imágenes

Se eligen a mano mirando candidatas de Pixabay. La clave está solo en los secretos de GitHub, así que las busca GitHub en la rama `muestras`:

    git clone -q --branch muestras --single-branch URL_DEL_REPO /tmp/muestras
    python -m src.workshop pedir /tmp/muestras guiones/A.json guiones/cortos/B.json
    (en /tmp/muestras) git add -A, commit y push a muestras; esperar de 3 a 15 minutos al commit «Miniaturas de prueba» y git pull

Quedan `fotos/cand-01.jpg`, `cand-02.jpg`…: a la izquierda y a la derecha de cada fila, un plano con 5 candidatas y su frase debajo. Hay que
MIRAR todas las hojas y apuntar la mejor de cada plano en un archivo por historia:

    1:3;2:1,4;3:30.2;4:=v98824

Plano 1, candidata 3. Plano 2, dos seguidas (si la frase es larga). Plano 3, la candidata 2 del plano 30. Plano 4, un identificador concreto.

    python -m src.workshop poner guiones/A.json /tmp/muestras/fotos/candidatos.json elecciones.txt

La imagen tiene que enseñar lo que dice la frase, ser una foto o un vídeo real (nada de dibujos, 3D, IA ni fondos verdes) y no contradecir la
historia: edad, época del año, día o noche. Manos, espaldas, objetos y lugares antes que caras. Sin marcas, sin
carteles ni camisetas con letras. En los vídeos (v) la miniatura es solo un instante: ante la duda, mejor una foto (i). No repetir en un corto; en un largo,
con más de 10 planos por medio. Si ninguna vale, otra búsqueda con otras palabras. O todas las frases llevan imagen, o ninguna.

## 5. Comprobar y subir

    python -m src.workshop comprobar     tiene que salir BIEN en todas
    python -m pytest -q                  tiene que pasar

Subir a `main` cada historia en cuanto esté lista, sin esperar a tenerlas todas: así, si algo se corta, lo hecho ya sirve.

## 6. Dar la salida

Cuando esté todo subido, y nunca antes, escribir la fecha y la hora en `guiones/LISTO` y subirlo a `main`. Ese cambio pone en marcha a la
vez los cortos y los largos, uno detrás de otro, hasta completar el día. Si nadie da la salida, el programa empieza solo a partir de las 4:00
con lo que haya, y Gemini escribe lo que falte. El objetivo es tener todos los vídeos del día creados y programados a las 5:00.
