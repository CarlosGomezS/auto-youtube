# Cómo se escriben las historias a mano

> **Desde la noche del 30/12/2026 todos los vídeos van con muñecos animados** (Carlos): 4 cortos y 2 largos, miniaturas incluidas. Aquí está cómo se escriben;
> cómo se dibujan y se animan, en `guiones/COMO_SE_ANIMA.md`, que sustituye a los apartados «Las imágenes», «La miniatura del largo» y «La escena de la miniatura».
> Las fotos de archivo quedan solo como plan B.

Las historias de `guiones/*.json` (largos) y `guiones/cortos/*.json` (cortos) se usan antes que nada, por orden de nombre. Si no hay, o si
una está mal, las escribe Gemini ese día sin que nadie haga nada. Cada una se usa una sola vez. El canal se llama «Un Minuto para Sentir».

## 1. Aprender antes de escribir

    python -m src.workshop faltan
    python -m src.workshop resultados

Es la parte más importante de la noche. `resultados` da, de cada vídeo, las visitas por red, los me gusta, cuántos se quedan en vez de pasar de
largo (`se_quedan`), cuánto aguantan (`porcentaje`, `mitad_s`, y la `frase` en la que se va más gente), su texto y la apuesta que se hizo.

Con eso, poner al día `guiones/CUADERNO.md` ANTES de pensar ideas:

1. **Comprobar las apuestas** de los vídeos con más de un día: ¿acertó o falló?, ¿por qué? Separar las tres causas: el arranque (se quedan o pasan
   de largo), la historia (aguantan o se van, y en qué frase) y el corazón (me gusta, comentarios, compartidos). Una historia buena con un mal
   arranque no es una mala historia.
2. **Buscar explicaciones que compitan.** Comparar siempre el mejor con el peor de los parecidos: si los dos llevan lo mismo, esa no es la causa.
   Contar también con la suerte, la hora y que YouTube reparte a tandas.
3. **Mover las reglas** entre «sospecha» (1 o 2 vídeos), «pista» (de 3 a 5) y «regla» (6 o más, sin contraejemplos claros). Una regla que falla baja.
   Se borra lo desmentido, con una línea que diga por qué.
4. **Elegir el experimento de mañana:** una sola cosa que cambiar para salir de dudas.

Leer también `state/lecciones.json`, `state/processed.json`, `state/processed_long.json` y `guiones/`: ninguna historia puede repetirse, ni con
otro personaje. Carlos lo lee en la app, así que se escribe para él: sin tecnicismos, cada punto empieza por la idea en
negrita y sigue con en qué se apoya, y se mantienen los apartados y sus nombres. «En una frase» lleva un solo punto, lo más importante de hoy.
El cuaderno se sube a `main` como los guiones, y no pasa de unas 120 líneas: lo viejo se resume.

Cada borrador lleva una línea `apuesta:` con lo que se espera y por qué, de forma que se pueda comprobar («Se quedarán más que en el del jardinero,
porque la primera frase ya enfrenta a dos personas»). De los 4 cortos, tres aplican lo mejor que sabemos y el otro es el experimento.
De los 2 largos, igual: uno con lo mejor que sabemos y otro que pruebe otra cosa.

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

**Que se entienda a la primera (Carlos, 30/12/2026).** Le gustó más el corto del pastor, escrito por Gemini, que los de Claude de ese día: «hay algunos
que no tienen sentido». Releídos, el fallo es que dejan demasiado sin decir. Desde ahora, en cada corto:

- Una sola idea, contada en orden: qué hace, qué cree la gente, qué pasa, por qué lo hacía. Sin segundo giro ni broma final que haya que descifrar.
- El motivo se dice con todas las letras, en una frase que entendería un niño de diez años. Nada de insinuarlo.
- Siempre se sabe quién habla y de quién. Nada de «el» o «ella» si puede ser otra persona, ni diálogos seguidos sin decir quién contesta.
- Frases completas. Como mucho dos de menos de cuatro palabras, y nunca seguidas.
- **Entre corto y claro, gana claro** (Carlos: «del tamaño que tengas que hacerlos, pero que expliquen la idea bien»). Vale para los de Claude y los de Gemini.
- Antes de darlo por bueno, releerlo sin mirar el título y responder: ¿quién es quién?, ¿qué hace?, ¿por qué? Si una respuesta no está dicha en el texto, falta una frase.
- Prueba final: contar la historia en una sola frase con su porqué. Si no sale, o si hay que explicar algo, se reescribe.

**De los 4 cortos del día, 2 llevan texto de Gemini,** para comparar en igualdad. Se piden con el flujo `guion.yml` (entrada `nota`: que cada frase se
pueda ver, que se entienda a la primera, lenguaje de la calle); da hasta tres en el registro, en líneas que empiezan por `GUION `. Se elige lo mejor, se
repite si ninguno sirve, y el texto no se retoca salvo un error claro. Las imágenes se eligen a mano igual que en los demás. En `apuesta` se
pone «Texto de Gemini» o «Texto de Claude», para medir quién gusta más.

**Corto:** de 90 a 150 palabras (de 50 a 80 segundos), una frase por plano. Que dure lo que necesite la historia para entenderse, ni más ni menos: no se
recorta el porqué, y tampoco se alarga con frases que no cuentan nada. El motivo empieza a verse a los dos tercios, y la respuesta antes del final. Título de 35 a 70 caracteres; «Por qué…»
es el que mejor va, pero no en todos. De los 2 del día, 1 a lo seguro y 1 que pruebe algo distinto.

**Para que alguien pulse un largo.** Un corto le sale a la gente; un largo hay que elegirlo, así que el título y la miniatura son la mitad del
trabajo. Los largos ajenos que triunfan en canales pequeños (`resultados` los lista) comparten un mecanismo: una persona mayor, casi siempre en
primera persona, sufre una injusticia concreta de alguien de su familia, dicha con la frase exacta que le soltaron, y toma una decisión. Se quiere
saber qué hizo y si hizo bien. Usar ese mecanismo a la manera de este canal:

- Un conflicto entre dos personas que se quieren, no solo un gesto misterioso. Los dos con parte de razón. Sin villanos de telenovela, millonarios
  ni venganzas: dignidad, orgullo, perdón o un límite puesto a tiempo.
- El título lleva una situación que duele y una decisión o una pregunta, y se entiende sin saber nada más. De 55 a 75 caracteres. Escribir 15, y
  quedarse con los 3 mejores y más distintos.
- La historia cumple lo que dice el título en el primer minuto, y la pregunta grande («¿hizo bien?») aguanta hasta el último capítulo.
- Si un corto propio ha gustado mucho, el largo puede tocar el mismo nervio con otra gente, otro lugar y otra historia.
- No copiar nunca un título ni una trama ajena.

**Lo que se vio en YouTube el 29/12/2026.** Buscando historias de familia salen largos ajenos con entre 100.000 y 3 millones de visitas, algunos de
hace pocas semanas. Casi todos coinciden en esto, y los nuestros no lo tenían:

- **El título ya es la escena.** Quién le hizo qué a quién, y qué pasó después. Alguien vació una cuenta, echó a sus padres, volvió sin avisar o calló
  una herencia. Nada de «un gesto raro» ni de objetos con misterio: eso vale para el corto, que sale solo, no para el largo, que hay que elegirlo.
- **Hay algo en juego que cualquiera entiende:** la casa, el dinero, un hijo que no llama, una madre que estorba, una frase que no se puede retirar.
- **La injusticia se cuenta en el primer minuto,** con la frase exacta. Después se quiere ver qué hace quien la ha sufrido.
- **En la miniatura hay una cara grande.** Nunca una silueta lejos ni un paisaje.

**El caso que hay que tener delante.** Un canal con 46 vídeos y 3.700 suscriptores, sin cortos, tenía el 29/12/2026 largos con 1,4 millones,
509.000, 414.000 y 336.000 visitas, todos de menos de un mes. Sus 4 primeros vídeos, de otro tema, no pasaron de 195. O sea: no hace falta un canal
grande, hace falta que el título y la miniatura se entiendan de un vistazo. Lo que se repite en sus mejores:

- **Alguien vuelve, sigue o abre una puerta, y encuentra una escena que no esperaba.** Dos partes: lo que iba a hacer… y lo que vio.
- **La miniatura es esa misma escena,** con dos personas y a plena luz. Se entiende sin leer.
- **De 19 a 27 minutos.** De sus 7 vídeos con más de 150.000 visitas, 5 duran eso. Los de más de 40 se quedaron por debajo de 15.000.
- **No todos funcionan:** la mayoría se queda entre 1.000 y 10.000. Es cosa de insistir y mejorar, no de acertar a la primera.

Usar el mecanismo (volver y descubrir, seguir a alguien, una puerta que se abre), nunca sus tramas, sus millonarios ni sus títulos.

Nuestra diferencia es lo que viene después: los dos tienen parte de razón y no se busca la venganza. Conflicto fuerte por fuera, ternura por dentro.
Nunca se escribe «historia real», que es lo que hacen muchos de ellos.

**La miniatura del largo:** `miniatura` lleva de 2 a 5 palabras que NO repiten el título, mejor la frase que hizo daño («Si te vas, no vuelvas») o el
castigo («Nueve años callado»). `busqueda_miniatura` pide una cara: edad, sexo y gesto («sad elderly woman portrait»). Con el vídeo ya subido hay que
MIRAR la miniatura que ha salido. Si no se ve una cara clara y grande, se hace otra con `build_story_thumbnail`, se guarda en
`assets/miniaturas/ID.jpg` y se lanza el workflow `canal.yml` con `hacer=miniatura` y `valor=ID`.

**La escena de la miniatura** (aprobada por Carlos el 29/12; ejemplo: `assets/miniaturas/O2QDc7WGLoo.jpg`). Mejor que una cara suelta, el momento
que duele con las dos personas de la historia, a plena luz. Se dibuja gratis en GitHub, unos 26 minutos por imagen:
1. **De noche, quien escribe,** antes de dar la salida: dos versiones de cada largo, todas en UN solo turno de `portada.yml` (`escenas`, en inglés,
   separadas por `||`; el archivo 0.png es la primera, 1.png la segunda…). Apuntar en `guiones/ESCENAS.md` qué número es de qué largo y su frase.
   Como la que salió bien: «Realistic photograph, [persona principal] on the right in the foreground, close-up, face fully visible and in focus, [gesto];
   behind, in the center, [la otra persona, haciendo qué], face visible; [lugar], bright daylight, natural skin, plain wall on the left». Dos personas
   como mucho. Nada de animales, manos en primer plano, juegos ni objetos con números: ahí es donde falla. Sin niños, nombres ni gente conocida.
2. **A las 7:00, quien repasa:** traer la rama `escenas`, comprobar que es del turno de hoy y MIRAR cada imagen ampliada: cabezas, ojos, manos, dedos, brazos,
   ropa, y que edad y sexo son los de la historia. Con un solo fallo, no se usa (el 29/12 un hombre salió sin cabeza). La mejor se monta con
   `build_story_thumbnail(foto, frase, letra, destino, "Historia completa", scene=(inicio, fin))`, que recorta la foto entre esas dos posiciones (0 a 1): dentro, las dos
   personas enteras y a la izquierda sitio para la frase. Mirar el resultado grande y a 320 píxeles: ni la frase ni la hora de YouTube (abajo a la derecha) tapan una cara.
   Luego, `assets/miniaturas/ID.jpg` y `canal.yml`, como arriba.
3. **Si no hay ninguna buena o no ha terminado,** se queda la miniatura de la cara, y se dice.

**Largo:** UNA sola historia en 10 capítulos, de 2.500 a 4.500 palabras (de 16 a 30 minutos, lo que pida, sin relleno), de 140 a 200 frases de
48 palabras como mucho. En los primeros 30 segundos: el gesto raro, lo que está en juego y una promesa. Cada capítulo responde una pregunta y
abre otra; hacia la mitad, algo cambia el sentido de lo que creíamos, y queda una última vuelta para el capítulo 8 o 9. Pocos personajes, con
defectos y dinero justo, que no dicen lo que sienten a la primera. Ninguna frase ni escena repetida. Tres títulos buenos y distintos: si el
primero no arranca, el programa prueba los otros.

### El listón: pocos y muy buenos

Desde el 30/12/2026 se hacen 2 largos y 4 cortos al día (lo decidió Carlos el 29/12 por la tarde; manda siempre `ajustes.json`, aunque otra nota diga 3), y cada uno tiene que ser de verdad distinto. YouTube no paga (y puede cerrar) los canales
de vídeos en serie, con plantilla o que manipulan las emociones. Así que, cada noche:

1. **Diez ideas antes de escribir una.** Apuntar 10 para los largos y 10 para los cortos, en una frase. Tachar las que se parezcan a algo ya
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
    apuesta: Se quedarán porque la primera frase enseña algo raro que se puede ver; dudo del final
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
con más de 10 planos por medio. Nada casi negro: la gente lo ve en el móvil y a plena luz. Una noche se cuenta con una
calle o una ventana encendida, no con una silueta en negro, y como mucho 1 de cada 8 planos puede ser oscuro. Que la casa sea la de la historia:
un piso humilde no es un palacio ni una casa con torre. Al menos 1 de cada 3 planos lleva una persona. Si ninguna vale, otra búsqueda con otras palabras. O todas las frases llevan imagen, o ninguna.

## 5. Comprobar y subir

    python -m src.workshop comprobar     tiene que salir BIEN en todas
    python -m pytest -q                  tiene que pasar

Subir a `main` cada historia en cuanto esté lista, sin esperar a tenerlas todas: así, si algo se corta, lo hecho ya sirve.

## 6. Dar la salida

Cuando esté todo subido, y nunca antes, escribir la fecha y la hora en `guiones/LISTO` y subirlo a `main`. Ese cambio pone en marcha a la
vez los cortos y los largos, uno detrás de otro, hasta completar el día. Si nadie da la salida, el programa empieza solo a partir de las 11:17
(los largos, a las 14:37) con lo que haya, y Gemini escribe lo que falte. El objetivo es tener todos los vídeos del día creados, programados y revisados a las 9:00.
