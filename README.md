# Banco de modelos chicos

**Tablero con los resultados, las respuestas y los juegos para jugar: https://arigatodon.github.io/banco-modelos/**
(26 modelos en un notebook i7-1165G7 de 16 GB sin tarjeta gráfica, 12-dic-2026, más 3 el 14-dic; y los mejores en un Rock 5B+).
Para verlo en local: `./servir.py` y abrir http://127.0.0.1:8775. Licencia MIT.

Prueba los modelos nuevos de Ollama de **≤ 6B parámetros** (o «efectivos» e2b/e4b) con las tareas que
usamos de verdad, y muestra los resultados en una página con tabla, gráficos, los juegos para jugar,
los audios para escuchar y estrellas para poner tu nota.

Pensado para correr en el **Rock 5B+** (32 GB, 4×A76 + 4×A55, solo CPU); también corre en el portátil.

## Las pruebas (`pruebas.py`)

| id | Qué mide | Cómo se puntúa |
|---|---|---|
| `velocidad` | carga, lectura y escritura (t/s) | solo mide |
| `noticia` | redactar una noticia con datos dados (ficticios) | hechos presentes, no inventa cifras ni muertos, largo, idioma |
| `clasificar` | 10 mensajes de vecinos → JSON (categoría + urgente) | aciertos |
| `calculo` | agua de lluvia, días de estanque, precio con descuento | resultado exacto (±1 %) |
| `herramientas` | 3 pedidos → llamada a función correcta | función + argumentos |
| `juego` | «Atrapa los huevos» en un solo HTML | revisiones del código; jugarlo en la página |
| `vision` | 4 fotos reales de la parcela (gallinas, etiquetas) | respuesta esperada |
| `ocr` | cotización de ferretería (imagen) → JSON | cliente, ítems, total |
| `oido` | transcribir 2 audios + datos de una nota de voz | WER ≤ 15 % y campos |
| `voz` | leer una frase en español | velocidad; la nota la pones tú |
| `decision` | modelos System One (`/v1/systemone`): mismos 10 mensajes + ¿hay gallina? | aciertos |

Cada modelo hace solo las pruebas de sus capacidades (`/api/show`). Los audios de entrada se
generaron con Piper (voces es_MX y es_ES, el aviso con ruido de fondo); las fotos son de
`casa/parcela-lozarate/animales/fotos` reducidas a 640 px.

## Modelos (`modelos.json`)

Candidatos GGUF de ≤ 6B publicados en Ollama entre jun y dic de 2026, más dos de referencia que ya
usamos (gemma3:4b, granite4.1:3b). **Quedan fuera los paquetes MLX** (safetensors nvfp4/mxfp8:
phonon, molmo3, pplx-decider-flash, strands-decider, autotrust-jev, d1:2b): Ollama solo trae MLX
para Mac y para Linux x86 con CUDA, y en el Rock fallan con «MLX runtime is not available».
De qwen3-vl se usa `2b-instruct`: el tag `2b` es la variante que razona y, aunque se le pida
`think:false`, gasta todos los tokens pensando antes de responder.

## Uso

```bash
./banco.py --equipo portatil                       # todo lo instalado del catálogo
./banco.py --modelos qwen3.5:4b --pruebas juego    # una prueba de un modelo
./servir.py                                        # página en http://localhost:8775
```

Los resultados quedan en `resultados/<equipo>/<modelo>/` (un JSON por prueba, `juego.html`, `voz.wav`)
y `resultados/<equipo>/resumen.json`. Una prueba hecha no se repite salvo con `--rehacer`.

Después de correr: `./revisar_juegos.py resultados/<equipo>` abre cada juego en Chromium sin red
(aprieta «Jugar», Espacio y flechas), guarda `juego.png` y suma al puntaje si arranca y si se mueve.
Las conclusiones escritas a mano van en `resultados/<equipo>/informe.json` (`titulo`, `bajada`,
`usos[]` con `tarea/usar/por_que/alternativa/evitar`, `avisos[]`) y la página las muestra arriba.
Primera pasada completa: portátil, 12-dic-2026 (26 modelos, ~4 h).

## En el Rock

```bash
MODELOS=lfm3-omni,qwen3.5:4b rock/desplegar.sh   # copia todo, Ollama 0.40.17 del banco (:11510), página (:8775); reutiliza esos modelos si ya están
ssh usuario@mi-rock 'cd ~/banco-modelos && OLLAMA_BIN=~/ollama-0.40.17/bin/ollama OLLAMA_HOST=127.0.0.1:11510 nohup ./bajar-modelos.sh > bajar.log 2>&1 &'
ssh usuario@mi-rock '~/banco-modelos/rock/correr.sh --modelos lfm3-omni,qwen3.5:4b'   # corre y espera a los que se están bajando
rock/traer-resultados.sh     # copia los resultados al portátil
```

- Página: **http://mi-rock:8775** (se actualiza sola cada minuto mientras corre).
- Servicios de usuario: `ollama-banco` (127.0.0.1:11510, modelos en `~/models/ollama-banco`) y
  `banco-web` (:8775). El banco corre como `banco-correr` (`systemd-run`), log en `~/banco-modelos/banco.log`.
- No toca el Ollama del sistema (:11434, agent-btc) ni el de LFM3 (:11500, lfm3-web y el Diario).
  Los modelos que ya estaban se reutilizan con enlaces duros (`rock/reutilizar.py`).
- Los d1 nuevos (d1-2B, d1-Omni-2B) se prueban en sus `llama-server` de `ia/lfm3-omni` (:8771, :8772).
- Se usan 4 hilos (`--hilos 4`): con 8 entran los núcleos A55 y la generación se desploma.
- Cada resultado guarda la carga del Rock al empezar (`carga_sistema`): agent-btc puede estar usando CPU.

## Seguridad

El HTML de los juegos lo escribieron los modelos: la página lo corre en un `iframe` con
`sandbox="allow-scripts"` y el servidor lo entrega con `Content-Security-Policy: sandbox allow-scripts`,
así que no puede tocar la página ni guardar notas.
