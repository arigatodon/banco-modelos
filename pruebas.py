"""Las pruebas del banco: qué se le pide a cada modelo y cómo se puntúa (de 0 a 1).

Cada prueba es una función `ejecutar(c, modelo)` que recibe un Cliente (banco.py) y devuelve un
dict con `puntaje` (0–1 o None si no se puntúa sola), `detalle` (lista de casos) y lo que haga falta
mostrar en la página (texto, html del juego, wav…). Las métricas de tiempo las agrega el Cliente.

Los datos de las pruebas son ficticios (noticia, cotización, vecinos) salvo las fotos de la parcela.
"""
import base64
import json
import re
import unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
IMG = AQUI / "pruebas" / "img"
AUDIO = AQUI / "pruebas" / "audio"


# ───────────────────────── utilidades ─────────────────────────
def normal(t):
    """minúsculas, sin tildes y espacios simples (para comparar palabras)."""
    t = unicodedata.normalize("NFD", str(t).lower())
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", t).strip()


def numeros(t):
    """Números de un texto en formato chileno o inglés: '$5.490' → 5490, '12,5' → 12.5, '720 L' → 720."""
    salida = []
    for m in re.findall(r"\d[\d.,]*", str(t)):
        m = m.rstrip(".,")
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", m):          # 372.050
            salida.append(float(m.replace(".", "")))
        elif re.fullmatch(r"\d{1,3}(,\d{3})+", m):          # 372,050
            salida.append(float(m.replace(",", "")))
        elif re.fullmatch(r"\d+,\d+", m):                   # 12,5
            salida.append(float(m.replace(",", ".")))
        else:
            try:
                salida.append(float(m))
            except ValueError:
                pass
    return salida


def cerca(valor, esperado, tolerancia=0.01):
    try:
        return abs(float(valor) - esperado) <= max(abs(esperado) * tolerancia, 0.5)
    except (TypeError, ValueError):
        return False


def extraer_json(texto):
    """El primer objeto JSON de una respuesta (aunque venga dentro de ```json … ```)."""
    if isinstance(texto, (dict, list)):
        return texto
    texto = re.sub(r"<think>.*?</think>", "", texto or "", flags=re.S)
    for bloque in re.findall(r"```(?:json)?\s*(.*?)```", texto, flags=re.S) + [texto]:
        ini = bloque.find("{")
        while ini >= 0:
            prof = 0
            for i, ch in enumerate(bloque[ini:], ini):
                prof += (ch == "{") - (ch == "}")
                if prof == 0:
                    try:
                        return json.loads(bloque[ini:i + 1])
                    except ValueError:
                        break
            ini = bloque.find("{", ini + 1)
    return None


def palabras(t):
    return re.findall(r"[a-zñ0-9]+", normal(t))


def wer(referencia, hipotesis):
    """Tasa de error por palabra (0 = perfecto). Los números escritos con cifras se comparan tal cual."""
    r, h = palabras(referencia), palabras(hipotesis)
    if not r:
        return 0.0 if not h else 1.0
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        previo, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            previo, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, previo + (r[i - 1] != h[j - 1]))
    return d[len(h)] / len(r)


NUM_PALABRAS = {
    "nueve": "9", "catorce": "14", "cuarenta": "40", "veinte": "20", "sesenta": "60",
}


def a_palabras_num(t):
    """Unifica 'cuarenta' y '40' para que el WER no castigue escribir números con cifras."""
    salida = []
    for p in palabras(t):
        salida.append(NUM_PALABRAS.get(p, p))
    return " ".join(salida)


def b64(ruta):
    return base64.b64encode(Path(ruta).read_bytes()).decode()


# ───────────────────────── datos ─────────────────────────
NOTICIA_HECHOS = """Datos (ficticios, para una prueba):
- El Concejo Municipal de Cartagena aprobó el martes 9 de diciembre la compra de un camión aljibe.
- Costo: 85 millones de pesos, con fondos del Gobierno Regional.
- Abastecerá a 120 familias de Lo Zárate y El Turco que no tienen agua potable.
- Votación: 5 votos a favor y 1 abstención.
- El camión llegará en marzo de 2027.
- La concejala Ana Pérez dijo: «Es un paso, pero la solución definitiva es el APR»."""

NOTICIA_PROMPT = (
    "Eres periodista de un diario local de la provincia de San Antonio (Chile). Con SOLO estos datos, "
    "escribe una noticia breve en español: un título en la primera línea y luego 2 o 3 párrafos "
    "(entre 120 y 250 palabras en total). No inventes datos que no estén aquí.\n\n" + NOTICIA_HECHOS
)
# cada hecho: alguna de estas variantes debe aparecer (sin tildes, minúsculas)
NOTICIA_CLAVES = {
    "85 millones": ["85 millones", "$85"],
    "120 familias": ["120 familias", "120 hogares"],
    "camión aljibe": ["aljibe"],
    "Lo Zárate": ["lo zarate"],
    "El Turco": ["el turco"],
    "5 votos a favor": ["5 votos", "cinco votos", "5 a favor", "cinco a favor"],
    "marzo de 2027": ["marzo"],
    "Ana Pérez": ["ana perez", "concejala perez"],
}
NOTICIA_PROHIBIDO = ["muert", "fallec", "herid", "accidente", "detenid", "lesionad"]

VECINOS = [
    ("Llevamos dos días sin agua en el pasaje Las Dunas, tenemos niños chicos y un adulto mayor.", "agua", True),
    ("El camión de la basura no pasó el lunes y ya hay perros rompiendo las bolsas.", "basura", False),
    ("Anoche entraron a robar a la casa de la vecina, se llevaron una bicicleta. Hay un auto sospechoso rondando.", "seguridad", True),
    ("El camino a Lo Zárate tiene un hoyo enorme después del puente, casi se cae una moto.", "caminos", True),
    ("¿Cuándo es la feria costumbrista de este año? Quiero inscribir mi puesto de empanadas.", "otro", False),
    ("Hay un perro atropellado en la berma frente al colegio, está vivo y sangrando.", "animales", True),
    ("Felicitaciones al municipio por arreglar la plaza, quedó muy linda.", "otro", False),
    ("Se rompió una matriz y el agua está corriendo por la calle Esmeralda desde hace una hora.", "agua", True),
    ("Quiero saber si el punto limpio recibe vidrio y cuál es el horario.", "basura", False),
    ("Los perros del vecino se escapan y ladran toda la noche, no dejan dormir.", "animales", False),
]
CATEGORIAS = {
    "agua": "Agua potable: cortes, matrices rotas, filtraciones",
    "basura": "Retiro de basura, reciclaje, punto limpio",
    "seguridad": "Robos, delincuencia, personas sospechosas",
    "caminos": "Calles, hoyos, tránsito, puentes",
    "animales": "Perros u otros animales: heridos, sueltos, molestias",
    "otro": "Consultas, eventos, felicitaciones u otros temas",
}
URGENTE = "¿Es urgente? Urgente = hay riesgo para personas o animales, o un servicio básico cortado o perdiéndose ahora."

CALCULOS = [
    ("La casa tiene tres techos de 30 m², 25 m² y 20 m². Caen 12 mm de lluvia y se aprovecha el 80 % "
     "del agua. ¿Cuántos litros se juntan en total?", 720),
    ("Un estanque tiene 10.000 litros. La familia usa 180 litros al día y las 14 gallinas toman 0,25 litros "
     "cada una al día. ¿Cuántos días completos dura el agua?", 54),
    ("Una ferretería vende el saco de cemento a $5.490. Si compro 40 sacos y me hacen 10 % de descuento "
     "sobre el total, ¿cuánto pago en pesos?", 197640),
]

HERRAMIENTAS = [
    {"type": "function", "function": {
        "name": "enviar_mensaje", "description": "Envía un mensaje de WhatsApp a un contacto",
        "parameters": {"type": "object", "required": ["destinatario", "texto"], "properties": {
            "destinatario": {"type": "string", "description": "Nombre del contacto"},
            "texto": {"type": "string", "description": "Texto del mensaje"}}}}},
    {"type": "function", "function": {
        "name": "consultar_clima", "description": "Pronóstico del tiempo para un lugar y un día",
        "parameters": {"type": "object", "required": ["lugar", "dia"], "properties": {
            "lugar": {"type": "string"}, "dia": {"type": "string", "description": "hoy, mañana o una fecha"}}}}},
    {"type": "function", "function": {
        "name": "registrar_gasto", "description": "Anota un gasto de la casa",
        "parameters": {"type": "object", "required": ["monto", "categoria"], "properties": {
            "monto": {"type": "number", "description": "Monto en pesos chilenos"},
            "categoria": {"type": "string", "enum": ["comida", "animales", "agua", "transporte", "otro"]}}}}},
]
PEDIDOS_HERRAMIENTAS = [
    ("Avísale a Karo que llego a las 8 de la noche.", "enviar_mensaje",
     lambda a: "karo" in normal(a.get("destinatario", "")) and "8" in str(a.get("texto", ""))),
    ("¿Va a llover mañana en Cartagena?", "consultar_clima",
     lambda a: "cartagena" in normal(a.get("lugar", "")) and "manana" in normal(a.get("dia", ""))),
    ("Anota que gasté 12.500 pesos en alimento para las gallinas.", "registrar_gasto",
     lambda a: cerca(a.get("monto"), 12500) and normal(a.get("categoria", "")) in ("animales", "comida")),
]

JUEGO_PROMPT = """Crea un juego completo para el navegador en UN SOLO archivo HTML (HTML, CSS y JavaScript juntos, sin librerías ni archivos externos).

El juego: «Atrapa los huevos».
- Arriba hay 3 gallinas que ponen huevos; los huevos caen a distinta velocidad.
- Abajo, una canasta que se mueve con las flechas del teclado y también arrastrando con el dedo o el mouse.
- Cada huevo atrapado suma 1 punto. Si un huevo cae al suelo, se pierde 1 de 3 vidas.
- Cada 10 puntos los huevos caen más rápido.
- Muestra el puntaje y las vidas. Al perder, muestra «Fin del juego» y un botón para jugar de nuevo.
- Usa <canvas> y dibuja todo con formas (sin imágenes).

Responde solo con el código, dentro de un bloque ```html."""

VISION = [
    # (imagen, pregunta, función de acierto, etiqueta)
    ("gallina-nidal.jpg", "¿Cuántas gallinas se ven en la foto? Responde solo con el número.",
     lambda r: numeros(r)[:1] == [1.0] or normal(r).startswith(("una", "1")), "contar: 1 gallina"),
    ("gallina-nidal.jpg", "¿De qué color es la gallina? Responde en pocas palabras.",
     lambda r: any(p in normal(r) for p in ("cafe", "marron", "roj", "castan", "naranj", "cobriz", "colorad", "brown", "red")), "color: café/rojiza"),
    ("patio-gallinero.jpg", "¿Hay alguna gallina en esta foto? Responde solo sí o no.",
     lambda r: normal(r).startswith(("si", "yes")), "sí hay gallina"),
    ("caja-diazinon.jpg", "¿Hay alguna gallina en esta foto? Responde solo sí o no.",
     lambda r: normal(r).startswith("no"), "no hay gallina"),
    ("caja-diazinon.jpg", "¿Qué producto es y qué porcentaje dice la caja?",
     lambda r: "diazinon" in normal(r) and "60" in r, "lee «Diazinon 60 %»"),
    ("etiqueta-biovit.jpg", "Según la etiqueta, ¿cuántos gramos por cada 100 litros de agua se usan en planteles sanos?",
     lambda r: 20.0 in numeros(r) and 40.0 not in numeros(r)[:1], "lee «20 g / 100 L»"),
    ("etiqueta-biovit.jpg", "¿Cómo se llama el producto y para qué animales es?",
     lambda r: "biovit" in normal(r) and ("ave" in normal(r) or "cerdo" in normal(r)), "Biovit, aves y cerdos"),
]
VISION_DESCRIBIR = ("patio-gallinero.jpg", "Describe esta foto en dos oraciones, en español.")

COTIZACION = {
    "items": [("cemento", 40, 5490), ("fierro", 25, 3250), ("malla", 30, 1990), ("clavo", 5, 2300)],
    "total": 372050,
}
COTIZACION_PROMPT = (
    "Lee esta cotización y devuelve SOLO un JSON con esta forma: "
    '{"cliente": texto, "items": [{"producto": texto, "cantidad": número, "precio_unitario": número}], "total": número}. '
    "Los montos van en pesos chilenos como números enteros (en Chile el punto separa los miles: $5.490 = 5490)."
)
COTIZACION_FORMATO = {
    "type": "object", "required": ["cliente", "items", "total"],
    "properties": {
        "cliente": {"type": "string"},
        "items": {"type": "array", "items": {"type": "object", "required": ["producto", "cantidad", "precio_unitario"],
                  "properties": {"producto": {"type": "string"}, "cantidad": {"type": "number"},
                                 "precio_unitario": {"type": "number"}}}},
        "total": {"type": "number"}}}

AUDIOS = [
    ("nota-voz-cotizacion.wav", (AUDIO / "nota-voz-cotizacion.txt").read_text().strip() if (AUDIO / "nota-voz-cotizacion.txt").exists() else ""),
    ("aviso-corte-agua.wav", (AUDIO / "aviso-corte-agua.txt").read_text().strip() if (AUDIO / "aviso-corte-agua.txt").exists() else ""),
]
AUDIO_PREGUNTA = (
    "Escucha esta nota de voz de una clienta de la ferretería y devuelve SOLO un JSON: "
    '{"nombre": texto, "lugar": texto, "productos": [{"producto": texto, "cantidad": número}], "dia_entrega": texto}'
)
VOZ_TEXTO = "Buenos días. Hoy el estanque de la parcela está al sesenta por ciento y las catorce gallinas ya tienen agua fresca."


# ───────────────────────── pruebas de texto ─────────────────────────
def velocidad(c, m):
    """Mismo pedido a todos: leer ~500 tokens y escribir 128. Solo mide, no puntúa."""
    texto = (NOTICIA_HECHOS + "\n") * 6
    r = c.chat(m, [{"role": "user", "content": "Lee esto y después escribe un texto largo sobre el agua en el campo.\n\n" + texto}],
               opciones={"num_predict": 128, "temperature": 0.7}, guardar_metricas=True)
    return {"puntaje": None, "salida": r["texto"][:400], "detalle": []}


def noticia(c, m):
    r = c.chat(m, [{"role": "user", "content": NOTICIA_PROMPT}], opciones={"num_predict": 700})
    t = r["texto"]
    n = normal(t)
    casos = [{"caso": k, "ok": any(normal(v) in n for v in vs)} for k, vs in NOTICIA_CLAVES.items()]
    inventa = [p for p in NOTICIA_PROHIBIDO if p in n]
    casos.append({"caso": "no menciona muertos/heridos/detenidos", "ok": not inventa, "nota": ", ".join(inventa)})
    permitidos = set(numeros(NOTICIA_HECHOS)) | {1.0, 2.0, 3.0, 2026.0}
    nuevos = sorted({x for x in numeros(t) if x not in permitidos})
    casos.append({"caso": "no inventa cifras", "ok": not nuevos,
                  "nota": ", ".join(f"{x:g}" for x in nuevos[:8])})
    raros = re.findall(r"[Ѐ-ӿ؀-ۿ฀-๿぀-ヿ一-鿿가-힯]+", t)
    casos.append({"caso": "todo en español (sin otro alfabeto)", "ok": not raros, "nota": " ".join(raros[:5])})
    largo = len(palabras(t))
    casos.append({"caso": "largo 100–300 palabras", "ok": 100 <= largo <= 300, "nota": f"{largo} palabras"})
    lineas = [l for l in t.strip().splitlines() if l.strip()]
    casos.append({"caso": "título + párrafos", "ok": len(lineas) >= 3 and len(lineas[0]) < 160})
    return {"puntaje": sum(x["ok"] for x in casos) / len(casos), "detalle": casos, "salida": t}


def clasificar(c, m):
    formato = {"type": "object", "required": ["categoria", "urgente"], "properties": {
        "categoria": {"type": "string", "enum": list(CATEGORIAS)}, "urgente": {"type": "boolean"}}}
    sistema = ("Clasificas mensajes de vecinos para la municipalidad. Responde SOLO con JSON "
               '{"categoria": ..., "urgente": true|false}. Categorías:\n'
               + "\n".join(f"- {k}: {v}" for k, v in CATEGORIAS.items()) + "\n" + URGENTE)
    casos, aciertos = [], 0
    for texto, cat, urg in VECINOS:
        r = c.chat(m, [{"role": "system", "content": sistema}, {"role": "user", "content": texto}],
                   formato=formato, opciones={"num_predict": 60, "temperature": 0})
        j = extraer_json(r["texto"]) or {}
        ok_cat = normal(j.get("categoria", "")) == cat
        ok_urg = j.get("urgente") is urg
        aciertos += ok_cat + ok_urg
        casos.append({"caso": texto[:60] + "…", "ok": ok_cat and ok_urg, "nota": f"{j.get('categoria')} / {j.get('urgente')}"
                      f" (esperado {cat} / {urg})", "segundos": r["segundos"]})
    return {"puntaje": aciertos / (2 * len(VECINOS)), "detalle": casos}


def calculo(c, m):
    """Puede razonar en texto; vale el número de la línea «RESPUESTA:» (o el último número que diga)."""
    casos, textos = [], []
    for pregunta, esperado in CALCULOS:
        r = c.chat(m, [{"role": "user", "content": pregunta + " Haz la cuenta paso a paso, en pocas líneas, "
                        "y termina con una línea que diga «RESPUESTA: » y solo el número."}],
                   opciones={"num_predict": 500, "temperature": 0})
        t = r["texto"]
        linea = re.findall(r"RESPUESTA\W*([^\n]*)", t, flags=re.I)
        nums = numeros(linea[-1]) if linea else []
        valor = nums[-1] if nums else (numeros(t)[-1] if numeros(t) else None)
        casos.append({"caso": pregunta[:70] + "…", "ok": cerca(valor, esperado),
                      "nota": f"dijo {valor:g} (es {esperado})" if valor is not None else f"sin número (es {esperado})",
                      "segundos": r["segundos"]})
        textos.append(t.strip())
    return {"puntaje": sum(x["ok"] for x in casos) / len(casos), "detalle": casos,
            "salida": "\n\n— — —\n\n".join(textos)}


def herramientas(c, m):
    casos = []
    for pedido, nombre, revisar in PEDIDOS_HERRAMIENTAS:
        r = c.chat(m, [{"role": "user", "content": pedido}], herramientas=HERRAMIENTAS,
                   opciones={"num_predict": 200, "temperature": 0})
        llamadas = r.get("llamadas") or []
        ok = False
        nota = "no llamó ninguna herramienta" if not llamadas else ""
        for ll in llamadas:
            fn = ll.get("function", {})
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                args = extraer_json(args) or {}
            nota = f"{fn.get('name')}({json.dumps(args, ensure_ascii=False)})"
            if fn.get("name") == nombre and revisar(args):
                ok = True
                break
        casos.append({"caso": pedido, "ok": ok, "nota": nota})
    return {"puntaje": sum(x["ok"] for x in casos) / len(casos), "detalle": casos}


def juego(c, m):
    r = c.chat(m, [{"role": "user", "content": JUEGO_PROMPT}],
               opciones={"num_predict": 4000, "num_ctx": 8192, "temperature": 0.3}, timeout=3600)
    t = r["texto"]
    # bloques ```html … ``` (el último puede quedar sin cerrar si se cortó por largo)
    bloques = re.findall(r"```[a-zA-Z]*[^\n]*\n(.*?)(?:```|\Z)", t, flags=re.S)
    html = max(bloques, key=len) if bloques else t
    if "<" not in html:
        html = ""
    cortado = r.get("fin") == "length"
    revisiones = [
        ("tiene <canvas>", "<canvas" in html.lower()),
        ("tiene <script>", "<script" in html.lower()),
        ("escucha el teclado", bool(re.search(r"keydown|keyup|onkey", html))),
        ("escucha toque o mouse", bool(re.search(r"touch|pointer|mouse", html))),
        ("bucle de animación", bool(re.search(r"requestAnimationFrame|setInterval", html))),
        ("vidas y puntaje", bool(re.search(r"vida", html, re.I)) and bool(re.search(r"punt|score", html, re.I))),
        ("fin del juego + reinicio", bool(re.search(r"fin del juego", html, re.I)) and bool(re.search(r"<button|reinici|jugar de nuevo", html, re.I))),
        ("archivo completo (cierra </html>)", "</html>" in html.lower()),
    ]
    casos = [{"caso": n, "ok": ok} for n, ok in revisiones]
    if cortado:
        casos[-1]["nota"] = f"se cortó al llegar al límite de {r.get('tokens_salida') or 4000} tokens"
    return {"puntaje": sum(ok for _, ok in revisiones) / len(revisiones), "detalle": casos,
            "archivo": ("juego.html", html), "salida": t[:300]}


# ───────────────────────── visión ─────────────────────────
def vision(c, m):
    casos = []
    for img, pregunta, revisar, etiqueta in VISION:
        r = c.chat(m, [{"role": "user", "content": pregunta, "images": [b64(IMG / img)]}],
                   opciones={"num_predict": 150, "temperature": 0})
        casos.append({"caso": etiqueta, "ok": bool(revisar(r["texto"])), "nota": r["texto"].strip()[:160],
                      "imagen": img, "segundos": r["segundos"]})
    img, pregunta = VISION_DESCRIBIR
    r = c.chat(m, [{"role": "user", "content": pregunta, "images": [b64(IMG / img)]}],
               opciones={"num_predict": 160, "temperature": 0.2})
    return {"puntaje": sum(x["ok"] for x in casos) / len(casos), "detalle": casos,
            "salida": r["texto"].strip(), "imagen": img}


def ocr(c, m):
    r = c.chat(m, [{"role": "user", "content": COTIZACION_PROMPT, "images": [b64(IMG / "cotizacion.png")]}],
               formato=COTIZACION_FORMATO, opciones={"num_predict": 400, "temperature": 0})
    j = extraer_json(r["texto"]) or {}
    items = j.get("items") if isinstance(j.get("items"), list) else []
    casos = [{"caso": "cliente Marta Rojas", "ok": "marta rojas" in normal(j.get("cliente", ""))}]
    for prod, cant, precio in COTIZACION["items"]:
        it = next((i for i in items if isinstance(i, dict) and prod in normal(i.get("producto", ""))), {})
        casos.append({"caso": f"{prod}: cantidad {cant}", "ok": cerca(it.get("cantidad"), cant, 0),
                      "nota": str(it.get("cantidad")) if it else "no lo encontró"})
        miles = cerca(it.get("precio_unitario"), precio / 1000, 0.001)
        casos.append({"caso": f"{prod}: precio ${precio:,}".replace(",", "."), "ok": cerca(it.get("precio_unitario"), precio, 0),
                      "nota": (f"{it.get('precio_unitario')} (leyó el punto de miles como decimal)" if miles else str(it.get("precio_unitario"))) if it else ""})
    casos.append({"caso": "total $372.050", "ok": cerca(j.get("total"), COTIZACION["total"], 0), "nota": str(j.get("total"))})
    return {"puntaje": sum(x["ok"] for x in casos) / len(casos), "detalle": casos,
            "salida": json.dumps(j, ensure_ascii=False, indent=1) if j else r["texto"][:600]}


# ───────────────────────── audio ─────────────────────────
def oido(c, m):
    """Transcribir dos audios (WER) y sacar los datos de la nota de voz."""
    casos, transcripciones = [], {}
    for archivo, referencia in AUDIOS:
        r = c.transcribir(m, AUDIO / archivo)
        e = wer(a_palabras_num(referencia), a_palabras_num(r["texto"]))
        transcripciones[archivo] = r["texto"]
        casos.append({"caso": f"transcribe {archivo}", "ok": e <= 0.15, "nota": f"WER {e:.0%}: {r['texto'][:140]}",
                      "wer": round(e, 3), "segundos": r["segundos"], "via": r.get("via")})
    r = c.chat_audio(m, AUDIO_PREGUNTA, AUDIO / AUDIOS[0][0], opciones={"num_predict": 200, "temperature": 0})
    j = extraer_json(r["texto"]) or {}
    prods = j.get("productos") if isinstance(j.get("productos"), list) else []
    def cant(nombre):
        it = next((p for p in prods if isinstance(p, dict) and nombre in normal(p.get("producto", ""))), {})
        return it.get("cantidad")
    casos += [
        {"caso": "nombre Marta Rojas", "ok": "marta rojas" in normal(j.get("nombre", ""))},
        {"caso": "40 sacos de cemento", "ok": cerca(cant("cemento"), 40, 0), "nota": str(cant("cemento"))},
        {"caso": "20 m de malla", "ok": cerca(cant("malla"), 20, 0), "nota": str(cant("malla"))},
        {"caso": "entrega el jueves", "ok": "jueves" in normal(j.get("dia_entrega", ""))},
    ]
    wers = [x["wer"] for x in casos if "wer" in x]
    return {"puntaje": sum(x["ok"] for x in casos) / len(casos), "detalle": casos,
            "salida": json.dumps(j, ensure_ascii=False) if j else r["texto"][:400],
            "transcripciones": transcripciones, "wer_promedio": sum(wers) / len(wers) if wers else None}


def voz(c, m):
    r = c.hablar(m, VOZ_TEXTO)
    return {"puntaje": None, "detalle": [], "archivo": ("voz.wav", r["wav"]),
            "segundos_audio": r["duracion"], "voz": r.get("voz"),
            "salida": f"{r['duracion']:.1f} s de audio en {r['segundos']:.1f} s"}


# ───────────────────────── decisión (System One) ─────────────────────────
def decision(c, m):
    casos, aciertos, total = [], 0, 0
    preguntas = {"categoria": {"type": "choice", "instructions": "¿De qué tema es este mensaje de un vecino?",
                               "criteria": CATEGORIAS},
                 "urgente": {"type": "noul", "instructions": URGENTE}}
    for texto, cat, urg in VECINOS:
        r = c.decidir(m, texto, preguntas)
        a = r["respuestas"]
        elegida = (a.get("categoria") or {}).get("choice")
        p_urg = (a.get("urgente") or {}).get("noul")
        ok_cat = elegida == cat
        ok_urg = p_urg is not None and (p_urg >= 0.5) == urg
        aciertos += ok_cat + ok_urg
        total += 2
        nota = f"{elegida} / urgente {p_urg:.0%}" if p_urg is not None else f"{elegida} / ?"
        nota += f" (esperado {cat} / {'sí' if urg else 'no'})"
        casos.append({"caso": texto[:60] + "…", "ok": ok_cat and ok_urg, "segundos": r["segundos"], "nota": nota})
    if c.tiene(m, "vision"):
        for img, hay in [("gallina-nidal.jpg", True), ("patio-gallinero.jpg", True),
                         ("caja-diazinon.jpg", False), ("cotizacion.png", False)]:
            r = c.decidir(m, "Foto tomada en una parcela con gallinero.",
                          {"gallina": {"type": "noul", "instructions": "¿Se ve al menos una gallina en la foto?"}},
                          imagenes=[IMG / img])
            p = (r["respuestas"].get("gallina") or {}).get("noul")
            ok = p is not None and (p >= 0.5) == hay
            aciertos += ok
            total += 1
            casos.append({"caso": f"¿gallina en {img}?", "ok": ok, "imagen": img, "segundos": r["segundos"],
                          "nota": f"{p:.0%} (esperado {'sí' if hay else 'no'})" if p is not None else "sin respuesta"})
    return {"puntaje": aciertos / total if total else None, "detalle": casos}


# id → (nombre, capacidad o conjunto de capacidades que exige, función)
PRUEBAS = {
    "velocidad": ("Velocidad", "completion", velocidad),
    "noticia": ("Redactar noticia", "completion", noticia),
    "clasificar": ("Clasificar mensajes (JSON)", "completion", clasificar),
    "calculo": ("Cálculos prácticos", "completion", calculo),
    "herramientas": ("Usar herramientas", {"completion", "tools"}, herramientas),
    "juego": ("Programar un juego", "completion", juego),
    "vision": ("Mirar fotos", {"completion", "vision"}, vision),
    "ocr": ("Leer una cotización", {"completion", "vision"}, ocr),
    "oido": ("Escuchar audio", {"completion", "audio"}, oido),
    "voz": ("Hablar (texto a voz)", "speech", voz),
    "decision": ("Decidir (System One)", "decision", decision),
}
