import json
import logging
import random
import sqlite3
import hashlib
from datetime import datetime
from pathlib import Path

from serpapi import GoogleSearch
from google import genai
from google.genai import types

from config.settings import settings
from services.m365_mailer import M365Mailer

# ---------------------------------------------------------
# LOGGING
# ---------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
LOGS_DIR = BASE_DIR / "logs"
LOGS_DIR.mkdir(exist_ok=True)

log_filename = LOGS_DIR / f"agent_{datetime.now().strftime('%Y-%m-%d')}.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_filename, encoding="utf-8"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

client = genai.Client(api_key=settings.GEMINI_API_KEY)
mailer = M365Mailer()

# ---------------------------------------------------------
# 1. BASE DE DATOS & DEDUPLICACIÓN
# ---------------------------------------------------------
def init_db():
    conn = sqlite3.connect(settings.DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS noticias_newsletter (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url_hash TEXT UNIQUE NOT NULL,
            titulo_original TEXT NOT NULL,
            fuente TEXT,
            url_original TEXT NOT NULL,
            eje_tematico TEXT,
            puntaje_relevancia INTEGER NOT NULL,
            contenido_cio TEXT,
            contenido_publico TEXT,
            contenido_clevel TEXT,
            enviado_newsletter BOOLEAN DEFAULT 0,
            fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

def generar_hash_url(url: str) -> str:
    return hashlib.sha256(url.encode('utf-8')).hexdigest()

def noticia_existe(url_hash: str) -> bool:
    conn = sqlite3.connect(settings.DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM noticias_newsletter WHERE url_hash = ?", (url_hash,))
    existe = cursor.fetchone() is not None
    conn.close()
    return existe

# ---------------------------------------------------------
# 2. INGESTA DE NOTICIAS CON SERPAPI
# ---------------------------------------------------------
QUERY_HISTORY_PATH = BASE_DIR / "config" / "query_history.json"

def cargar_queries() -> list[str]:
    """Carga las queries temáticas desde config/queries.txt."""
    queries_path = BASE_DIR / "config" / "queries.txt"
    if not queries_path.exists():
        log.warning("No se encontró config/queries.txt. Usando query por defecto.")
        return ["gobernanza de datos empresas transformacion digital"]
    return [l.strip() for l in queries_path.read_text(encoding="utf-8").splitlines() if l.strip()]

def cargar_historial_queries() -> list[str]:
    """Devuelve las últimas 2 queries usadas."""
    if QUERY_HISTORY_PATH.exists():
        try:
            return json.loads(QUERY_HISTORY_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return []

def guardar_historial_queries(queries_usadas: list[str]):
    """Persiste las últimas 2 queries para excluirlas en la próxima ejecución."""
    QUERY_HISTORY_PATH.write_text(
        json.dumps(queries_usadas, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

def obtener_noticias_serpapi() -> list:
    todas_las_queries = cargar_queries()
    usadas_antes = cargar_historial_queries()

    # Excluir las últimas 2 queries usadas
    disponibles = [q for q in todas_las_queries if q not in usadas_antes]

    # Si todas fueron usadas recientemente (pool pequeño), reiniciar
    if len(disponibles) < 2:
        log.info("Historial reiniciado — todas las queries habían sido usadas.")
        disponibles = todas_las_queries

    queries_hoy = random.sample(disponibles, min(2, len(disponibles)))
    guardar_historial_queries(queries_hoy)
    log.info(f"Temas de hoy: {queries_hoy}")
    log.info(f"Temas excluidos (usados antes): {usadas_antes}")

    todas_las_noticias = []
    urls_vistas = set()

    params_base = {
        "engine": "google_news",
        "hl": "es",
        "tbs": settings.SEARCH_TIME_RANGE,
        "api_key": settings.SERPAPI_KEY
    }

    for query in queries_hoy:
        try:
            results = GoogleSearch({**params_base, "q": query}).get_dict()
            noticias = results.get("news_results", [])
            nuevas = 0
            for n in noticias:

                url = n.get("link") or n.get("url", "")
                if url and url not in urls_vistas:
                    urls_vistas.add(url)
                    todas_las_noticias.append(n)
                    nuevas += 1
            log.info(f"   🔍 '{query[:45]}' → {nuevas} nuevas")
        except Exception as e:
            log.error(f"Error en query '{query[:40]}': {e}")

    log.info(f"🔎 SerpApi devolvió {len(todas_las_noticias)} noticias únicas en total.")
    return todas_las_noticias

# ---------------------------------------------------------
# 3. FILTRADO BATCH Y REDACCIÓN CON GEMMA
# ---------------------------------------------------------
def evaluar_lote_noticias(lote_noticias: list) -> list:
    items_texto = ""
    for idx, item in enumerate(lote_noticias):
        items_texto += f"ID: {idx}\nTitulo: {item.get('title')}\nSnippet: {item.get('snippet')}\n---\n"

    user_prompt = settings.PROMPT_FILTRO.format(noticias_texto=items_texto)

    try:
        response = client.models.generate_content(
            model=settings.GEMMA_MODEL_NAME,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.1
            )
        )
        res_json = json.loads(response.text)
        evaluaciones = res_json.get("evaluaciones", [])

        aprobadas = []
        for ev in evaluaciones:
            idx = ev.get("id")
            puntaje = ev.get("puntaje", 0)
            if idx is None or not isinstance(idx, int):
                continue
            if puntaje >= settings.UMBRAL_PUNTAJE and idx < len(lote_noticias):
                item = lote_noticias[idx].copy()
                item["puntaje"] = puntaje
                item["eje"] = ev.get("eje", "General")
                aprobadas.append(item)
        return aprobadas
    except Exception as e:
        log.error(f"Error evaluando lote con Gemma: {e}")
        return []

def redactar_noticia_perfiles(noticia: dict) -> dict | None:
    user_prompt = settings.PROMPT_REDACTOR.format(
        eje=noticia.get('eje', 'General'),
        titulo=noticia.get('title', 'Sin título'),
        snippet=noticia.get('snippet') or noticia.get('description') or noticia.get('summary', 'Sin descripción disponible'),
        url=noticia.get('link') or noticia.get('url', '#')
    )

    try:
        response = client.models.generate_content(
            model=settings.GEMMA_MODEL_NAME,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.3
            )
        )
        redaccion = json.loads(response.text)
        # Validar estructura mínima esperada
        if not any(k in redaccion for k in ("cio", "publico", "clevel")):
            log.warning(f"Redacción sin perfiles válidos para: {noticia.get('title', '')[:50]}")
            return None
        return redaccion
    except Exception as e:
        log.error(f"Error redactando '{noticia.get('title', '')[:50]}': {e}")
        return None

def guardar_noticia(noticia: dict, redaccion: dict):
    url = noticia.get('link') or noticia.get('url', '')
    titulo = noticia.get('title', 'Sin título')
    if not url:
        log.warning(f"Noticia sin URL, no se guarda: {titulo[:50]}")
        return

    url_hash = generar_hash_url(url)
    fuente_raw = noticia.get('source', {})
    fuente = fuente_raw.get('name', 'Google News') if isinstance(fuente_raw, dict) else str(fuente_raw or 'Google News')

    conn = sqlite3.connect(settings.DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO noticias_newsletter (
                url_hash, titulo_original, fuente, url_original,
                eje_tematico, puntaje_relevancia, contenido_cio,
                contenido_publico, contenido_clevel
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            url_hash, titulo, fuente, url,
            noticia.get('eje', 'General'),
            noticia.get('puntaje', 0),
            json.dumps(redaccion.get('cio', {}), ensure_ascii=False),
            json.dumps(redaccion.get('publico', {}), ensure_ascii=False),
            json.dumps(redaccion.get('clevel', {}), ensure_ascii=False)
        ))
        conn.commit()
        log.info(f"   💾 Guardada: '{titulo[:50]}'")
    except sqlite3.IntegrityError:
        log.warning(f"Noticia duplicada, omitida: '{titulo[:50]}'")
    finally:
        conn.close()

# ---------------------------------------------------------
# 4. ARMADO Y ENVÍO DEL NEWSLETTER
# ---------------------------------------------------------
def despachar_boletin_m365(perfil_target: str = "clevel", max_articulos: int = 4):
    conn = sqlite3.connect(settings.DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, titulo_original, url_original, eje_tematico,
               contenido_cio, contenido_publico, contenido_clevel
        FROM noticias_newsletter
        WHERE enviado_newsletter = 0 AND puntaje_relevancia >= ?
        ORDER BY fecha_creacion DESC
        LIMIT ?
    """, (settings.UMBRAL_PUNTAJE, max_articulos))
    filas = cursor.fetchall()
    conn.close()

    if not filas:
        log.info("ℹ️ No hay noticias aprobadas pendientes por enviar.")
        return

    # Cargar plantilla HTML con ruta absoluta
    template_path = BASE_DIR / "templates" / "newsletter.html"
    plantilla_base = template_path.read_text(encoding="utf-8")

    bloques_html = ""
    indice_html = ""
    ids_procesados = []
    now = datetime.now()
    MESES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    fecha_hoy = f"{now.day} de {MESES_ES[now.month - 1]} de {now.year}"

    for fila in filas:
        noticia_id, titulo, url, eje, c_cio, c_pub, c_clevel = fila
        raw = c_cio if perfil_target == "cio" else c_pub if perfil_target == "publico" else c_clevel
        try:
            data = json.loads(raw)
        except Exception:
            log.warning(f"JSON de redacción corrupto para id={noticia_id}, omitiendo.")
            continue

        titular = data.get('titular', titulo)
        descripcion = data.get('descripcion') or data.get('resumen', '')
        eje_display = eje or "Análisis de Entorno"

        # Entrada en el índice
        indice_html += f"""
        <table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:6px;">
          <tr>
            <td width="14" valign="top" style="font-size:13px;color:#4d9fff;padding-top:1px;">&bull;</td>
            <td style="font-size:13px;line-height:1.5;">
              <a href="{url}" target="_blank" style="color:#4d9fff;text-decoration:none;">{titular}</a>
            </td>
          </tr>
        </table>"""

        # Bloque de artículo
        bloques_html += f"""
        <tr><td style="padding-bottom:36px;">
          <!-- Eje temático como título de sección -->
          <p style="margin:0 0 14px;font-size:20px;font-weight:700;color:#e8ecf5;letter-spacing:-0.2px;">{eje_display}</p>

          <!-- Título del artículo -->
          <p style="margin:0 0 12px;font-size:16px;font-weight:700;color:#c8d0e0;line-height:1.35;">{titular}</p>

          <!-- Descripción editorial -->
          <p style="margin:0 0 14px;font-size:14px;line-height:1.7;color:#8896b0;">{descripcion}</p>

          <!-- Leer más -->
          <a href="{url}" target="_blank"
             style="font-size:12px;font-weight:700;letter-spacing:1px;text-transform:uppercase;
                    color:#4d9fff;text-decoration:none;">
            LEER M&Aacute;S &rsaquo;
          </a>

          <!-- Separador -->
          <table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:28px;">
            <tr><td style="border-top:1px solid #2e3450;font-size:0;">&nbsp;</td></tr>
          </table>
        </td></tr>"""

        ids_procesados.append(noticia_id)

    if not ids_procesados:
        log.warning("No se generaron bloques HTML válidos.")
        return

    # Envolver bloques en tabla para el template
    bloques_tabla = f'<table width="100%" cellpadding="0" cellspacing="0" border="0">{bloques_html}</table>'

    html_final = (
        plantilla_base
        .replace("{{BLOQUES_NOTICIAS}}", bloques_tabla)
        .replace("{{INDICE_NOTICIAS}}", indice_html)
        .replace("{{FECHA}}", fecha_hoy)
        .replace("{{N_ARTICULOS}}", str(len(ids_procesados)))
    )

    destinatarios = [
        e.strip() for e in settings.RECIPIENT_EMAIL.split(",")
        if e.strip() and "@" in e
    ]
    asunto = f"Álgebra Labs | Vigilancia Tecnológica — {fecha_hoy}"

    exito = mailer.enviar_newsletter_html(destinatarios, asunto, html_final)

    if exito:
        conn = sqlite3.connect(settings.DB_PATH)
        cursor = conn.cursor()
        for nid in ids_procesados:
            cursor.execute("UPDATE noticias_newsletter SET enviado_newsletter = 1 WHERE id = ?", (nid,))
        conn.commit()
        conn.close()
        log.info(f"✅ Newsletter enviado a {len(destinatarios)} destinatarios con {len(ids_procesados)} artículo(s).")
    else:
        log.error("❌ Fallo en el envío del newsletter. Las noticias quedan pendientes para el próximo envío.")

# ---------------------------------------------------------
# FLUJO PRINCIPAL
# ---------------------------------------------------------
if __name__ == "__main__":
    init_db()
    log.info("🚀 Iniciando Agente de Noticias de Álgebra Labs...")

    # 1. Ingesta
    noticias_raw = obtener_noticias_serpapi()

    # 2. Deduplicación
    noticias_nuevas = [
        n for n in noticias_raw
        if n.get('link') and not noticia_existe(generar_hash_url(n['link']))
    ]
    log.info(f"📥 Noticias recibidas: {len(noticias_raw)} | Nuevas a procesar: {len(noticias_nuevas)}")

    if noticias_nuevas:
        # 3. Limitar al pool máximo (aleatorio para rotar variedad)
        if len(noticias_nuevas) > settings.MAX_NOTICIAS:
            random.shuffle(noticias_nuevas)
            noticias_nuevas = noticias_nuevas[:settings.MAX_NOTICIAS]
            log.info(f"✂️  Pool limitado a {settings.MAX_NOTICIAS} noticias para análisis.")

        # 4. Filtrado en lotes
        BATCH_SIZE = settings.BATCH_SIZE
        noticias_aprobadas = []
        for i in range(0, len(noticias_nuevas), BATCH_SIZE):
            lote = noticias_nuevas[i:i + BATCH_SIZE]
            log.info(f"  ── Evaluando Lote {i//BATCH_SIZE + 1} ({len(lote)} noticias)...")
            aprobadas = evaluar_lote_noticias(lote)
            noticias_aprobadas.extend(aprobadas)

        log.info(f"🎯 Noticias aprobadas (puntaje >= {settings.UMBRAL_PUNTAJE}): {len(noticias_aprobadas)}")

        # 5. Redacción — top 4 por puntaje
        noticias_a_redactar = sorted(noticias_aprobadas, key=lambda n: n.get('puntaje', 0), reverse=True)[:4]
        log.info(f"✍️  Redactando las {len(noticias_a_redactar)} noticias mejor puntuadas...")
        for noticia in noticias_a_redactar:
            log.info(f"   → [{noticia.get('puntaje', '?')}/10] '{noticia.get('title', 'Sin título')[:50]}'")
            redaccion = redactar_noticia_perfiles(noticia)
            if redaccion:
                guardar_noticia(noticia, redaccion)
            else:
                log.warning(f"   ⚠️ Redacción fallida, noticia omitida.")

    # 6. Envío de Boletín
    despachar_boletin_m365(perfil_target="clevel", max_articulos=4)
    log.info("✅ Proceso finalizado.")