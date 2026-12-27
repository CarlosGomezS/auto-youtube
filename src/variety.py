"""Variedad real entre vídeos: estilo narrativo, voz y campo temático rotan según el historial."""
from __future__ import annotations

STYLES = {
    "pregunta": "Plantea una pregunta que parece tener respuesta obvia, demuestra que la obvia es falsa y da la buena.",
    "mito": "Arranca con algo que casi todo el mundo cree, desmóntalo pieza a pieza y explica de dónde salió la confusión.",
    "relato": "Cuenta una historia real en orden, con un personaje o lugar, tensión creciente y un giro final que lo explica todo.",
    "hipotesis": "Imagina un «qué pasaría si» y avanza en el tiempo: el primer segundo, la primera hora, un año después.",
    "pistas": "Investiga un caso como un detective: tres pistas de menor a mayor importancia y la conclusión que las une.",
    "escala": "Haz sentir la magnitud de algo con comparaciones cotidianas cada vez más grandes hasta una última que impresione.",
    "objeto": "Parte de algo que el espectador tiene en casa o hace a diario y revela lo que esconde.",
}
FIELDS = ["universo", "historia", "naturaleza", "cuerpo y mente", "tecnología", "sucesos", "geografía y océano", "vida cotidiana"]


def least_recent(options: list[str], used: list[str | None]) -> str:
    """La opción que lleva más tiempo sin usarse; `used` va de la más antigua a la más reciente."""
    last = {value: position for position, value in enumerate(used)}
    return min(options, key=lambda option: last.get(option, -1))
