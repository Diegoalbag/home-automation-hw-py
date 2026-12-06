# Artefactos de diseño

Esta carpeta reúne el diseño de la Casa Domótica. Los archivos marcados como generados salen del código real (los modelos de la base de datos y `shared/sala_config.json`), así que no se editan a mano.

## Índice

| Archivo | Qué es | Origen |
|---------|--------|--------|
| `er.mmd` | Diagrama entidad-relación de las nueve tablas (Mermaid `erDiagram`) | Generado desde `backend/app/models.py` |
| `pines.md` | Tabla de pines: señal, componente, pin de la placa, GPIO o canal y estado | Generado desde `shared/sala_config.json` y `firmware/pins.py` |
| `conexiones.mmd` | Diagrama de conexiones de la placa, los sensores y la luz (Mermaid `flowchart`) | Generado desde `shared/sala_config.json` |
| `planta-sala.svg` | Croquis de planta de la Sala, sin escala | Generado desde `shared/sala_config.json` |
| `componentes.md` | Lista de componentes con cantidad, función y conexión | Escrito a mano |
| `flujo.mmd` | Flujo del sistema: sensores, firmware, sincronización, base de datos, flujo en vivo y navegador | Escrito a mano |

## Regenerar

```
uv run python tools/design_artifacts.py
```

El comando reescribe `er.mmd`, `pines.md`, `conexiones.mmd` y `planta-sala.svg`; si nada cambió en el código, los archivos quedan idénticos. Si dos señales usan el mismo GPIO, termina con un mensaje en español y sin escribir nada.

Los pines de `pines.md`, `conexiones.mmd` y `planta-sala.svg` son hoy la propuesta de la investigación de la fase 1, marcada como «propuesto, pendiente de chip-id (plan 01-05)». Cuando el plan 01-05 escriba los pines definitivos en `shared/sala_config.json` y en `firmware/pins.py`, hay que volver a generar estos archivos.

## Diseño de la maqueta

Por la decisión DEC-01, el diseño de la maqueta son las fotos de la maqueta impresa (`docs/evidence/maqueta/`, fila `F1-03-8` de `docs/pruebas/01-03.md`) más el croquis `planta-sala.svg`. No existe un modelo OpenSCAD.

## Capturas de las pantallas principales

Se toman en la comprobación humana del plan 03-03 y quedan en `docs/evidence/`:

- `docs/evidence/03-panel.png`: la casa en vivo con «Actividad reciente».
- `docs/evidence/03-alerta-abierta.png`, `03-alerta-reconocida.png` y `03-alerta-resuelta.png`: ciclo de vida de una alerta.
- `docs/evidence/03-validacion.png`: un error de validación en español.
- `docs/evidence/03-sensores.png`: el editor de sensores.
- `docs/evidence/03-historial.png`: el historial con filtros.
- `docs/evidence/03-graficas.png`: una gráfica por sensor.
- `docs/evidence/03-reporte.pdf`: el reporte guardado como PDF desde el navegador.

## Paso humano opcional: imágenes de los diagramas

Los archivos `.mmd` son texto Mermaid. Para obtener imágenes, pega el contenido de `er.mmd`, `conexiones.mmd` o `flujo.mmd` en https://mermaid.live con internet y descarga el PNG; guárdalo aquí como `docs/diseno/<nombre>.png`. Otra vía es la herramienta Mermaid CLI con `npx`, pero eso instala un paquete de npm y necesita la aprobación explícita del usuario antes; el código del proyecto nunca lo ejecuta.
