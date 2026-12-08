import os
import re
import logging
import requests
import unicodedata
from pathlib import Path
from flask import Flask, request, jsonify

try:
    import psycopg2
except ImportError:  # sin psycopg2 el bot sigue funcionando, solo no guarda en la base
    psycopg2 = None

app = Flask(__name__)

# Consola compacta: ocultamos los accesos HTTP repetitivos de Flask/Werkzeug.
# Los eventos importantes se imprimen con mensajes claros más abajo.
logging.getLogger("werkzeug").setLevel(logging.ERROR)

def log_evento(tipo, detalle=""):
    hora = __import__("datetime").datetime.now().strftime("%H:%M:%S")
    linea = f"[{hora}] {tipo}"
    if detalle:
        linea += f" | {detalle}"
    print(linea, flush=True)

# =========================================================
# CONFIGURACION
# =========================================================
# Seguridad:
# - Revoca el token que estaba en el archivo anterior, porque quedó expuesto.
# - Guarda el token nuevo en la variable de entorno WHATSAPP_TOKEN.
# - No compartas el token en capturas ni mensajes.
TOKEN = os.environ.get("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "1396723693530591")
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "daniel_2026_bot")

GYM_NAME = "MARQ'S GYM & SPORTS"
GYM_ADDRESS = (
    "C. Tierra Colorada 29, Tierra Nueva, Azcapotzalco, "
    "02130, Ciudad de México, CDMX"
)
# Coordenadas del gym (verificadas por geocodificación de la dirección):
# 19.5002, -99.20119. WhatsApp no permite poner una imagen/logo en el pin
# de ubicación: el pin es el estándar de mapas, con nombre y dirección.
GYM_LATITUDE = 19.5002
GYM_LONGITUDE = -99.20119
GYM_MAPS_URL = "https://www.google.com/maps/search/?api=1&query=19.5002,-99.20119"
# Redes sociales del gym (links que el usuario puede tocar en WhatsApp).
GYM_INSTAGRAM = "https://www.instagram.com/marqsgymsports/"
GYM_FACEBOOK = "https://www.facebook.com/marqsgymsports"

# Este número queda editable para la futura administración por WhatsApp.
# Se guarda sin + ni espacios. Para agregar/cambiarlo, edita esta lista.
# En esta primera demo todavía NO hay comandos administrativos activos.
ASSETS_DIR = Path(__file__).resolve().parent / "marqs_assets"
# Cambia este nombre para elegir qué imagen aparece al abrir el menú principal.
# El archivo debe estar dentro de la carpeta marqs_assets.
IMAGEN_MENU = "logo.jpg"  # Cambia aquí la imagen inicial si quieres probar otra
MENSAJE_BIENVENIDA = """✨ ¡Te ayudamos a cumplir tu propósito este 2026! ✨
En nuestro gimnasio no solo entrenas, también disfrutas de una experiencia completa:
• Clases Zumba, Strong, Movility para mejorar tu flexibilidad y reducir el estrés.
• Entrenamientos funcionales, Box, Kick boxing, Taekwondo para chicos y grandes.
• Step, Abdomen y Pole dance para quemar calorías de forma divertida.
• Tenemos programas personalizados con nuestros instructores y rutinas adaptadas a tus objetivos.
• Contamos con regaderas y lockers.
💳 Además tenemos promociones especiales:
¡Entrena sin preocuparte por el pago! Aprovecha nuestras facilidades:
En pagos trimestral, semestral y anual en tu membresía del gimnasio a 3, 6 y 12 meses sin intereses con tarjetas participantes.
👉 Es momento de invertir en tu salud y transformar tu energía.
¡Ven y vive la experiencia fitness completa en MARQ'S GYM
#GymLife #EntrenaConNosotros #BienestarTotal #MesesSinIntereses #marqsgymsports #ElRosario #Azcapotzalco #ElRosario"""
MEDIA_IDS = {}  # cache en memoria de IDs de imágenes subidas a Meta

ADMIN_NUMBERS = {
    n.strip() for n in os.environ.get("ADMIN_NUMBERS", "").split(",") if n.strip()
}  # Números autorizados para la futura versión admin, solo por variable de entorno (nunca en el código público).

# Horarios reales compartidos por el gym el 2026-12-08, transcritos tal
# cual de la hoja impresa. Las clases tachadas en la hoja no se cargan.
# Formato: día, hora inicial, hora final, nombre de clase e instructor.
GYM_HOURS = "lunes a viernes de 06:00 a 22:00 hrs y sábados de 06:00 a 14:00 hrs"
GYM_INFO_PHONE = "55-29-14-41-02"
CLASS_SCHEDULE = [
    ("lunes", "08:30", "10:30", "Box (Roberto)"),
    ("martes", "08:30", "10:30", "Box (Roberto)"),
    ("miercoles", "08:30", "10:30", "Box (Roberto)"),
    ("jueves", "08:30", "10:30", "Box (Roberto)"),
    ("viernes", "08:30", "10:30", "Box (Roberto)"),

    ("miercoles", "09:30", "11:30", "Kick Boxing (Trini)"),
    ("viernes", "09:30", "11:30", "Kick Boxing (Trini)"),
    ("jueves", "10:00", "11:30", "Pole Dance (Ma. Luisa)"),
    ("sabado", "09:00", "10:30", "Pole Dance (Ma. Luisa)"),

    ("lunes", "17:00", "18:00", "Pole Dance Kids (Ma. Luisa)"),
    ("lunes", "17:00", "18:00", "Yoga (Adriana)"),
    ("miercoles", "17:00", "18:00", "Yoga (Adriana)"),
    ("viernes", "17:00", "18:00", "Tabatas (Lupita)"),

    ("lunes", "18:00", "19:00", "G.A.P. (Lupita)"),
    ("martes", "18:00", "19:00", "Aerobox (Lupita)"),
    ("lunes", "18:00", "19:00", "Box (Roberto)"),
    ("martes", "18:00", "19:00", "Box (Roberto)"),
    ("miercoles", "18:00", "19:00", "Box (Roberto)"),
    ("jueves", "18:00", "19:00", "Box (Roberto)"),
    ("viernes", "18:00", "19:00", "Box (Roberto)"),

    ("lunes", "19:00", "20:00", "Box (Roberto)"),
    ("martes", "19:00", "20:00", "Box (Roberto)"),
    ("miercoles", "19:00", "20:00", "Box (Roberto)"),
    ("jueves", "19:00", "20:00", "Box (Roberto)"),
    ("viernes", "19:00", "20:00", "Box (Roberto)"),

    ("lunes", "20:00", "21:00", "Kick Boxing (Enrique)"),
    ("martes", "20:00", "21:00", "Taekwondo (Daniela/Cecilia)"),
    ("miercoles", "20:00", "21:00", "Kick Boxing (Enrique)"),
    ("jueves", "20:00", "21:00", "Taekwondo (Daniela/Cecilia)"),
    ("viernes", "20:00", "21:00", "Taekwondo (Daniela/Cecilia)"),

    ("lunes", "20:00", "21:30", "Pole Dance (Leslie)"),
    ("martes", "20:00", "21:30", "Pole Dance (Ma. Luisa)"),
    ("miercoles", "20:00", "21:30", "Pole Dance (Leslie)"),
    ("jueves", "20:00", "21:30", "Pole Dance (Ma. Luisa)"),

    ("lunes", "21:00", "22:00", "Kick Boxing (Enrique)"),
    ("miercoles", "21:00", "22:00", "Kick Boxing (Enrique)"),
]

# Precios reales compartidos por el gym el 2026-12-08. Ya no hay una
# sección separada de membresías: el precio se muestra dentro de cada
# actividad. El paquete tachado de la hoja no se carga y Cross Training
# aparece como próximamente, sin precios.
ACTIVIDADES_INFO = {
    "act_gym": {
        "nombre": "Gym",
        "precio": "Visita: $60.00\nMensualidad: $449.00",
        "imagen": "actividad_gym.jpg",
    },
    "act_gym_aerobicas": {
        "nombre": "Gym + Clases Aeróbicas",
        "precio": "12 clases\nClase o visita: $50.00\nMensualidad: $750.00",
        "imagen": "actividad_gym_aerobicas.jpg",
    },
    "act_zumba_aerobox": {
        "nombre": "Zumba o Aerobox",
        "precio": "12 clases, 3 por semana\nClase o visita: $50.00\nMensualidad: $450.00",
        "imagen": "actividad_zumba_aerobox.jpg",
    },
    "act_box": {
        "nombre": "Box",
        "precio": "Clase o visita: $60.00\nPago por semana: $220.00\nMensualidad: $650.00",
        "imagen": "demo_actividad_box.jpg",
    },
    "act_kickboxing": {
        "nombre": "Kick Boxing",
        "precio": "Clase o visita: $70.00\nMensualidad: $600.00",
        "imagen": "demo_actividad_kickboxing.jpg",
    },
    "act_pole": {
        "nombre": "Pole Dance",
        "precio": "Clase o visita: $150.00\nMensualidad: $800.00\nSábados: clase o visita $150.00, mensualidad $500.00",
        "imagen": "demo_actividad_pole.jpg",
    },
    "act_taekwondo": {
        "nombre": "Taekwondo",
        "precio": "Clase o visita: $40.00\nMensualidad: $350.00",
        "imagen": "demo_actividad_taekwondo.jpg",
    },
    "act_yoga": {
        "nombre": "Yoga",
        "precio": "Clase o visita: $120.00\nMensualidad: $800.00",
        "imagen": "demo_actividad_yoga.jpg",
    },
    "act_pole_kids": {
        "nombre": "Pole Dance Kids",
        "precio": "Precio por confirmar en recepción.",
        "imagen": "actividad_pole_kids.jpg",
    },
    "act_cross": {
        "nombre": "Cross Training",
        "precio": "Próximamente.",
        "imagen": "actividad_cross.jpg",
    },
    "act_funcional": {
        "nombre": "Entrenamiento funcional",
        "precio": "Precio por confirmar en recepción.",
        "imagen": "demo_actividad_funcional.jpg",
    },
}
ACTIVIDAD_IDS = {item_id: info["nombre"] for item_id, info in ACTIVIDADES_INFO.items()}
ACTIVIDAD_POR_NOMBRE = {info["nombre"]: info for info in ACTIVIDADES_INFO.values()}

DAY_LABELS = {
    "lunes": "Lunes",
    "martes": "Martes",
    "miercoles": "Miércoles",
    "jueves": "Jueves",
    "viernes": "Viernes",
    "sabado": "Sábado",
    "domingo": "Domingo",
}
DAY_ORDER = {day: i for i, day in enumerate(DAY_LABELS)}

def normalizar_numero(to):
    numero = str(to or "").strip().replace("+", "").replace(" ", "").replace("-", "")
    # Ajuste que ya funcionó en este proyecto para los wa_id mexicanos con 521.
    if numero.startswith("521") and len(numero) == 13:
        numero = "52" + numero[3:]
    return numero

def normalizar_texto(texto):
    texto = str(texto or "").lower().strip()
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[¿?¡!.,;:]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()

# Conversación temporal por número. Se reinicia si se detiene el programa.
ESTADOS_CONVERSACION = {}
ACTIVIDAD_SELECCIONADA = {}  # actividad elegida por cada usuario durante la demo

# Base de datos en la nube (Supabase, Postgres, plan gratis):
# cada mensaje que llega se guarda en la tabla "mensajes" (wamid, teléfono,
# fecha, tipo, texto, opción) y el teléfono en "contactos" (primera/última
# vez, total de mensajes). Así Dan puede ver quién le escribe sin revisar
# los registros de Render. La conexión va en la variable de entorno
# DATABASE_URL (secreto en Render, nunca en el código). Si no hay base
# configurada o falla, el bot sigue contestando igual, solo no guarda.
DATABASE_URL = os.environ.get("DATABASE_URL", "")


def _db_conectar():
    if not psycopg2 or not DATABASE_URL:
        return None
    return psycopg2.connect(DATABASE_URL, sslmode="require", connect_timeout=5)


def _db_ya_registrado(wamid):
    """True si el wamid ya está en la tabla mensajes (deduplicación persistente:
    sobrevive a reinicios, a diferencia de la lista en memoria)."""
    if not wamid:
        return False
    conn = None
    try:
        conn = _db_conectar()
        if conn is None:
            return False
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM mensajes WHERE wamid = %s", (wamid,))
            return cur.fetchone() is not None
    except Exception as exc:
        log_evento("ERROR DB", f"al revisar wamid: {exc}")
        return False
    finally:
        if conn is not None:
            conn.close()


def _db_registrar(wamid, telefono, tipo, texto, opcion=""):
    """Guarda el mensaje entrante y actualiza el contacto. Devuelve True si
    se guardó; False si no hay base o falló (el bot sigue funcionando)."""
    conn = None
    try:
        conn = _db_conectar()
        if conn is None:
            return False
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO mensajes (wamid, telefono, tipo, texto, opcion)"
                " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (wamid) DO NOTHING",
                (wamid, telefono, tipo, texto, opcion),
            )
            cur.execute(
                "INSERT INTO contactos (telefono) VALUES (%s)"
                " ON CONFLICT (telefono) DO UPDATE"
                " SET ultima_vez = now(), total_mensajes = contactos.total_mensajes + 1",
                (telefono,),
            )
        conn.commit()
        log_evento("DB GUARDADO", f"de={telefono} | id={wamid or '-'}")
        return True
    except Exception as exc:
        log_evento("ERROR DB", f"al guardar: {exc}")
        return False
    finally:
        if conn is not None:
            conn.close()


# Deduplicación por ID de mensaje de WhatsApp (wamid): Meta a veces reenvía
# el mismo mensaje y sin esto el bot lo contesta otra vez como si fuera nuevo
# (eso explica los "hola" repetidos del 2026-11-15). Solo vive en memoria:
# se reinicia si el servicio se detiene o se duerme (Render Free), así que un
# reenvío después de un reinicio podría contestarse una vez más. Se guardan
# como máximo los últimos 500 IDs.
from collections import deque as _deque

_MENSAJES_PROCESADOS = set()
_MENSAJES_ORDEN = _deque()


def _mensaje_ya_procesado(mensaje_id):
    """True si este wamid ya se contestó; si es nuevo, lo registra y da False.
    Los mensajes sin ID no se deduplican (compatibilidad con pruebas viejas)."""
    if not mensaje_id:
        return False
    if mensaje_id in _MENSAJES_PROCESADOS:
        return True
    _MENSAJES_PROCESADOS.add(mensaje_id)
    _MENSAJES_ORDEN.append(mensaje_id)
    while len(_MENSAJES_PROCESADOS) > 500:
        _MENSAJES_PROCESADOS.discard(_MENSAJES_ORDEN.popleft())
    return False


def texto_precio_actividad(nombre):
    """Precio real de una actividad, para mostrarlo dentro de la actividad."""
    info = ACTIVIDAD_POR_NOMBRE.get(nombre)
    if not info:
        return "Precio por confirmar en recepción."
    return info["precio"]


def menu_principal():
    return (
        f"💚 *{GYM_NAME}*\n\n"
        "¡Entrena con energía, aprende la técnica y alcanza tus objetivos! 💪\n\n"
        "¿Qué te gustaría consultar?\n\n"
        "1️⃣ *Actividades, precios y horarios*\n"
        "2️⃣ *Ver promociones* 🎉\n"
        "3️⃣ *Ubicación* 📍\n"
        "4️⃣ *Ayúdame a elegir una clase*\n\n"
        "Escribe el número o cuéntame qué necesitas."
    )


def menu_seguimiento():
    return (
        "¿Qué te gustaría hacer ahora? 😊\n"
        "1️⃣ Ver otro día de clases\n"
        "2️⃣ Preguntar por una actividad\n"
        "3️⃣ Ver ubicación\n"
        "4️⃣ Volver al menú principal\n\n"
        "Puedes escribir tu pregunta directamente."
    )


def horario_completo():
    lines = ["📅 *Horario semanal de clases*"]
    for day in DAY_LABELS:
        items = sorted(
            [row for row in CLASS_SCHEDULE if row[0] == day],
            key=lambda row: (row[1], row[2], row[3])
        )
        if items:
            lines.append(f"\n*{DAY_LABELS[day]}*")
            for _, start, end, name in items:
                lines.append(f"• {start}–{end}: {name}")
    lines.append(
        f"\n🕕 Horario del gym: {GYM_HOURS}.\n"
        "⚠️ Los horarios pueden cambiar; confirma el vigente con recepción antes de asistir.\n\n"
        + menu_seguimiento()
    )
    return "\n".join(lines)


def horario_dia(day):
    items = sorted(
        [row for row in CLASS_SCHEDULE if row[0] == day],
        key=lambda row: (row[1], row[2], row[3])
    )
    if not items:
        return (
            f"📅 No tengo clases registradas para {DAY_LABELS.get(day, day)} en el horario del gym.\n"
            "Los horarios pueden cambiar; confirma con recepción.\n\n" + menu_seguimiento()
        )
    lines = [f"📅 *Clases del {DAY_LABELS[day]}*"]
    for _, start, end, name in items:
        lines.append(f"• {start}–{end}: {name}")
    lines.append(
        "\n⚠️ Los horarios pueden cambiar; confirma el vigente con recepción antes de asistir.\n\n"
        + menu_seguimiento()
    )
    return "\n".join(lines)


def detectar_dia(texto):
    # normalizar_texto ya elimina acentos; acepta frases como "el miercoles".
    aliases = {
        "lunes": "lunes", "martes": "martes", "miercoles": "miercoles",
        "jueves": "jueves", "viernes": "viernes", "sabado": "sabado",
        "domingo": "domingo",
    }
    for palabra, dia in aliases.items():
        if re.search(rf"\b{palabra}\b", texto):
            return dia
    return None


def parece_pregunta_clases(texto):
    terminos = (
        "clase", "clases", "horario", "horarios", "actividad", "actividades",
        "entrenar", "entrenamiento", "que hay", "que tienen", "que puedo hacer",
        "hay box", "hay pole", "hay zumba", "kickboxing", "kick boxing", "pole dance", "taekwondo",
        "zumba", "tabata", "tabatas", "aerobox", "gap", "g a p", "yoga", "cross training",
        "clases aerobicas", "gym", "box"
    )
    return any(term in texto for term in terminos)



def detectar_actividad(texto):
    """Detecta la actividad mencionada y devuelve su nombre del catálogo."""
    aliases = {
        "Pole Dance Kids": ("pole dance kids", "pole kids", "p dance kids", "baile kids"),
        "Gym + Clases Aeróbicas": ("gym clases aerobicas", "gym + clases aerobicas", "clases aerobicas"),
        "Zumba o Aerobox": ("zumba o aerobox", "zumba", "aerobox", "aero box"),
        "Kick Boxing": ("kick boxing", "kickboxing"),
        "Pole Dance": ("pole dance", "pole"),
        "Cross Training": ("cross training", "cross"),
        "Entrenamiento funcional": ("entrenamiento funcional", "funcional"),
        "Taekwondo": ("taekwondo", "tae kwon do"),
        "Yoga": ("yoga",),
        "G.A.P.": ("g a p", "gap"),
        "Tabatas": ("tabatas", "tabata"),
        "Box": ("boxeo",),
        "Gym": ("gym", "gimnasio"),
        "baile": ("baile", "bailar", "danza"),
    }
    # Prioriza nombres compuestos para que "pole dance kids" no se tome
    # como Pole Dance y "aerobox" no se tome como Box.
    for actividad in ("Pole Dance Kids", "Gym + Clases Aeróbicas", "Zumba o Aerobox",
                      "Kick Boxing", "Pole Dance", "Cross Training",
                      "Entrenamiento funcional", "Taekwondo", "Yoga",
                      "G.A.P.", "Tabatas", "Box", "Gym", "baile"):
        if any(re.search(rf"\b{re.escape(alias)}\b", texto) for alias in aliases[actividad]):
            return actividad
    if re.search(r"\bbox\b", texto):
        return "Box"
    return None


def _coincide_actividad(nombre_clase, actividad):
    """True si una clase del horario pertenece a la actividad elegida."""
    clase = normalizar_texto(nombre_clase)
    if actividad == "Box":
        return clase.startswith("box ")
    if actividad == "Kick Boxing":
        return clase.startswith("kick boxing")
    if actividad == "Pole Dance":
        return clase.startswith("pole dance") and "kids" not in clase
    if actividad == "Pole Dance Kids":
        return clase.startswith("pole dance kids")
    if actividad == "Gym + Clases Aeróbicas":
        return clase.startswith(("g a p", "aerobox", "tabatas"))
    if actividad == "Zumba o Aerobox":
        return clase.startswith(("zumba", "aerobox"))
    if actividad in {"G.A.P.", "Tabatas"}:
        return clase.startswith(normalizar_texto(actividad))
    return clase.startswith(normalizar_texto(actividad))


def filtrar_por_hora(items, texto):
    """Filtra clases por franja o por una hora mencionada."""
    if any(x in texto for x in ("por la manana", "en la manana", "por la mañana")):
        return [r for r in items if int(r[1][:2]) < 12], "por la mañana"
    if any(x in texto for x in ("por la tarde", "en la tarde")):
        return [r for r in items if 12 <= int(r[1][:2]) < 20], "por la tarde"
    if any(x in texto for x in ("por la noche", "en la noche", "noche")):
        return [r for r in items if int(r[1][:2]) >= 19], "por la noche"

    # Ejemplos aceptados: "despues de las siete", "después de las 7", "a las 19:00".
    m = re.search(r"\bdespues de las?\s+(\d{1,2})(?::(\d{2}))?", texto)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2) or 0)
        # Si dice 1 a 6 sin indicar formato de 24 h, se interpreta como tarde/noche.
        if hh <= 6:
            hh += 12
        target = hh * 60 + mm
        return [r for r in items if int(r[1][:2]) * 60 + int(r[1][3:]) >= target], f"después de las {m.group(1)}"

    m = re.search(r"\b(?:a las?|tipo)\s+(\d{1,2})(?::(\d{2}))?", texto)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2) or 0)
        if hh <= 6:
            hh += 12
        target = hh * 60 + mm
        def incluye_hora(r):
            inicio = int(r[1][:2]) * 60 + int(r[1][3:])
            fin = int(r[2][:2]) * 60 + int(r[2][3:])
            return inicio <= target < fin
        return [r for r in items if incluye_hora(r)], f"alrededor de las {m.group(1)}"
    return items, ""


def respuesta_busqueda_clases(texto, day=None):
    """Consulta por actividad, día y/o hora sin exigir una frase exacta."""
    actividad = detectar_actividad(texto)
    if actividad == "Gym":
        return (f"🏋️ *Gym*\n💰 {texto_precio_actividad('Gym')}\n"
                f"🕕 Horario del gym: {GYM_HOURS}.\n\n" + menu_seguimiento())
    if actividad == "Cross Training":
        return ("🏋️ *Cross Training*\nPróximamente.\n\n" + menu_seguimiento())

    items = [r for r in CLASS_SCHEDULE if not day or r[0] == day]
    if actividad:
        if actividad == "baile":
            items = [r for r in items if any(x in normalizar_texto(r[3]) for x in ("zumba", "pole dance", "aerobox", "tabatas", "g a p"))]
        else:
            items = [r for r in items if _coincide_actividad(r[3], actividad)]

    items, filtro_hora = filtrar_por_hora(items, texto)
    if not items:
        foco = actividad or "clases"
        dia_txt = f" del {DAY_LABELS[day]}" if day else ""
        hora_txt = f" {filtro_hora}" if filtro_hora else " en ese horario"
        return (f"No encuentro {foco}{dia_txt}{hora_txt} en el horario del gym. 🙏\n"
                "Podemos revisar otro día u horario, o confirmar con recepción.\n\n" + menu_seguimiento())

    titulo = "🔎 *Opciones encontradas"
    if actividad:
        titulo += f" de {actividad}"
    if day:
        titulo += f" del {DAY_LABELS[day]}"
    if filtro_hora:
        titulo += f" {filtro_hora}"
    lines = [titulo + "*"]
    if actividad in ACTIVIDAD_POR_NOMBRE:
        lines.append(f"💰 {texto_precio_actividad(actividad)}")
    for d, start, end, name in sorted(items, key=lambda r: (DAY_ORDER.get(r[0], 99), r[1], r[3])):
        etiqueta_dia = f"{DAY_LABELS[d]} " if not day else ""
        lines.append(f"• {etiqueta_dia}{start}–{end}: {name}")
    lines.append("\n⚠️ Los horarios pueden cambiar; confirma el vigente con recepción antes de asistir.\n\n" + menu_seguimiento())
    return "\n".join(lines)

def respuesta_promociones():
    ESTADO = "promociones"
    return (
        "🎉 *¡Promociones de MARQ'S GYM & SPORTS!*\n\n"
        "Confirma vigencia, requisitos y disponibilidad directamente en recepción.\n\n"
        "1️⃣ Promoción para estudiantes\n"
        "2️⃣ Renueva y comparte\n"
        "3️⃣ Promoción de yoga\n"
        "4️⃣ Ver todas las promociones\n"
        "5️⃣ Volver al menú\n\n"
        "Escribe el número de la promoción que quieres ver."
    )

def responder(mensaje, remitente=""):
    texto = normalizar_texto(mensaje)
    estado = ESTADOS_CONVERSACION.get(remitente, "inicio")

    # Menú de promociones: las palabras van a promos en cualquier estado,
    # pero el número 2 solo es "promociones" en el menú principal (inicio/menu).
    # En seguimiento, 2 = actividad; en promociones, 2 = ver la 2a promo.
    if texto in {"promociones", "ver promociones", "promo", "promos", "ofertas"} and estado in {"inicio", "menu", "seguimiento", "promociones"}:
        ESTADOS_CONVERSACION[remitente] = "promociones"
        return respuesta_promociones()
    if texto == "2" and estado in {"inicio", "menu"}:
        ESTADOS_CONVERSACION[remitente] = "promociones"
        return respuesta_promociones()

    if estado == "promociones" and texto in {"1", "2", "3", "4"}:
        ESTADOS_CONVERSACION[remitente] = "promociones"
        claves = {"1": "promo_estudiantes.jpg", "2": "promo_renueva_comparte.jpg", "3": "promo_yoga.jpg"}
        if texto == "4":
            return "PROMO_TODAS"
        return "PROMO_IMAGEN:" + claves[texto]

    if estado == "promociones" and texto in {"5", "menu", "inicio", "volver"}:
        ESTADOS_CONVERSACION[remitente] = "menu"
        return menu_principal()

    saludos = {"hola", "holi", "buenas", "buenos dias", "buenas tardes", "buenas noches", "menu", "inicio", "ayuda", "opciones", "0"}
    if texto in saludos or any(texto.startswith(s + " ") for s in ("hola", "buenas tardes", "buenos dias")):
        ESTADOS_CONVERSACION[remitente] = "menu"
        return menu_principal()

    if texto in {"volver", "menu principal", "regresar"}:
        ESTADOS_CONVERSACION[remitente] = "menu"
        return menu_principal()

    # Las opciones numéricas dependen del menú que el cliente está viendo.
    # Menú principal: 2 promociones, 3 ubicación, 4 ayúdame a elegir.
    # Seguimiento: 2 actividad, 3 ubicación, 4 menú principal.
    if estado in {"menu", "inicio"} and texto in {"3", "4"}:
        if texto == "3":
            texto = "ubicacion"
        elif texto == "4":
            texto = "ayudame a elegir"
    elif estado == "seguimiento" and texto in {"2", "3", "4"}:
        if texto == "2":
            texto = "preguntar por una actividad"
        elif texto == "3":
            texto = "ubicacion"
        elif texto == "4":
            ESTADOS_CONVERSACION[remitente] = "menu"
            return menu_principal()

    # Opciones numéricas: se interpretan según el contexto y también desde el menú.
    if texto == "1" and estado in {"inicio", "menu", "seguimiento", "esperando_dia"}:
        ESTADOS_CONVERSACION[remitente] = "esperando_dia"
        return (
            "¡Vamos a encontrar un horario para ti! 📅\n"
            "¿Qué día te interesa? Puedes escribir lunes, martes, miércoles, jueves, viernes o sábado.\n\n"
            "Si prefieres, escribe *todos* para ver el horario semanal."
        )
    if texto in {"todos", "toda la semana", "horario completo", "semana completa"}:
        ESTADOS_CONVERSACION[remitente] = "seguimiento"
        return horario_completo()

    day = detectar_dia(texto)
    actividad = detectar_actividad(texto)
    menciona_hora = any(x in texto for x in ("manana", "tarde", "noche", "despues de las", "a las", "tipo")) or bool(re.search(r"\b\d{1,2}:\d{2}\b", texto))

    # Ya no hay sección de membresías: si preguntan precio de una actividad,
    # se responde directo en esa actividad; si no dicen cuál, se les pide elegir.
    _pide_precio = texto in {"mensualidad", "mensualidades", "pagos", "precio", "precios", "tarifas", "costos", "inscripcion", "inscripciones"} or any(
        phrase in texto for phrase in ("cuanto cuesta", "cuanto cobran", "precio de", "costo de", "formas de pago", "como me inscribo", "quiero inscribirme", "cuanto es la mensualidad", "cuanto cuesta entrenar")
    )
    if _pide_precio:
        ESTADOS_CONVERSACION[remitente] = "seguimiento"
        if actividad in ACTIVIDAD_POR_NOMBRE:
            return f"💰 *{actividad}*\n{texto_precio_actividad(actividad)}\n\n" + menu_seguimiento()
        if actividad in {"G.A.P.", "Tabatas"}:
            return (f"💰 *{actividad}* forma parte de las clases aeróbicas.\n"
                    f"Gym + Clases Aeróbicas: {texto_precio_actividad('Gym + Clases Aeróbicas')}\n\n" + menu_seguimiento())
        return "ELEGIR_ACTIVIDAD_PRECIO"

    # Búsqueda más específica primero: actividad + día y/o hora.
    if actividad and (day or menciona_hora):
        ESTADOS_CONVERSACION[remitente] = "seguimiento"
        return respuesta_busqueda_clases(texto, day)

    if day and (parece_pregunta_clases(texto) or estado == "esperando_dia" or texto == day):
        ESTADOS_CONVERSACION[remitente] = "seguimiento"
        if menciona_hora:
            return respuesta_busqueda_clases(texto, day)
        return horario_dia(day)

    # Si pregunta por una actividad sin especificar día, muestra sus horarios semanales.
    if actividad and parece_pregunta_clases(texto):
        ESTADOS_CONVERSACION[remitente] = "seguimiento"
        return respuesta_busqueda_clases(texto)

    # Si solo indica una franja u hora, se muestran las clases que coinciden.
    if menciona_hora and parece_pregunta_clases(texto):
        ESTADOS_CONVERSACION[remitente] = "seguimiento"
        return respuesta_busqueda_clases(texto, day)

    if texto in {"redes", "redes sociales", "instagram", "facebook", "siguenos", "síguenos", "sigueme", "sígueme"} or any(
        phrase in texto for phrase in ("redes sociales", "tu instagram", "tu facebook", "donde los sigo")
    ):
        ESTADOS_CONVERSACION[remitente] = "seguimiento"
        return (
            f"💚 ¡Síguenos en nuestras redes! 📲\n\n"
            f"Instagram: {GYM_INSTAGRAM}\n"
            f"Facebook: {GYM_FACEBOOK}\n\n"
            + menu_seguimiento()
        )

    if texto in {"direccion", "ubicacion", "mapa", "como llego", "donde estan", "donde queda", "donde se ubican"} or any(
        phrase in texto for phrase in ("direccion del gimnasio", "ubicacion del gimnasio", "como llego al gimnasio", "donde esta el gimnasio", "donde queda el gym", "comparteme la ubicacion")
    ):
        ESTADOS_CONVERSACION[remitente] = "seguimiento"
        # Centinela: receive_message() lo convierte en pin de ubicación
        # nativo de WhatsApp (enviar_ubicacion) + lista de seguimiento.
        return "UBICACION_PIN"

    if texto == "preguntar por una actividad":
        ESTADOS_CONVERSACION[remitente] = "orientacion"
        return (
            "¿Qué actividad te interesa? 🥊\n"
            "Puedes escribir Gym, Box, Kick Boxing, Zumba, Aerobox, Pole Dance, Taekwondo, Yoga u otra clase.\n\n"
            "Al elegirla te muestro su precio y, si me dices el día, también su horario."
        )

    # Orientación guiada sin afirmar recomendaciones médicas ni inventar detalles.
    if texto == "4" or any(term in texto for term in ("ayudame a elegir", "que clase me recomiendas", "recomiendame una clase", "soy principiante", "quiero empezar", "quiero bajar de peso", "quiero aprender defensa", "quiero bailar")):
        ESTADOS_CONVERSACION[remitente] = "orientacion"
        return (
            "¡Claro! 💚 Para orientarte mejor, dime qué te interesa más:\n"
            "1️⃣ Box o kickboxing\n"
            "2️⃣ Baile y acondicionamiento\n"
            "3️⃣ Pole Dance\n"
            "4️⃣ Taekwondo\n"
            "5️⃣ Aún no estoy seguro/a\n\n"
            "Después podemos revisar su precio, días y horarios."
        )

    if estado == "orientacion" and texto in {"1", "2", "3", "4", "5"}:
        interes = {
            "1": "Box o kickboxing", "2": "baile y acondicionamiento",
            "3": "Pole Dance", "4": "Taekwondo", "5": "explorar las opciones"
        }[texto]
        ESTADOS_CONVERSACION[remitente] = "esperando_dia"
        return (
            f"¡Perfecto! 💪 Revisemos opciones de *{interes}*.\n"
            "¿Qué día te queda mejor: lunes, martes, miércoles, jueves, viernes o sábado?\n"
            "También puedes escribir *todos* para ver la semana completa."
        )

    if parece_pregunta_clases(texto):
        ESTADOS_CONVERSACION[remitente] = "seguimiento"
        if day:
            return horario_dia(day)
        return horario_completo()

    if any(term in texto for term in ("gracias", "muchas gracias", "te agradezco")):
        ESTADOS_CONVERSACION[remitente] = "seguimiento"
        return "¡Con gusto! 💚 ¿Te ayudo con actividades, horarios o ubicación? Escribe *menu* para ver las opciones."

    if any(term in texto for term in ("adios", "hasta luego", "nos vemos", "bye")):
        ESTADOS_CONVERSACION[remitente] = "inicio"
        return "¡Hasta pronto! 💚 ¡Te esperamos en MARQ'S GYM & SPORTS! Cuando quieras, escribe *hola* para continuar."

    ESTADOS_CONVERSACION[remitente] = "menu"
    return (
        "Soy el asistente de MARQ'S GYM & SPORTS y solo te puedo ayudar con temas del gym: "
        "actividades, horarios, promociones, ubicación y redes sociales. 😊\n\n" + menu_principal()
    )

def enviar_imagen(to, nombre_archivo, caption=""):
    """Sube la imagen local a Meta (si no está cacheada) y la envía por WhatsApp."""
    if not TOKEN:
        log_evento("ERROR DE CONFIGURACION", "falta WHATSAPP_TOKEN")
        return False
    ruta = ASSETS_DIR / nombre_archivo
    if not ruta.exists():
        log_evento("ERROR DE ARCHIVO", f"no existe {ruta}")
        return False
    try:
        media_id = MEDIA_IDS.get(nombre_archivo)
        if not media_id:
            upload_url = f"https://graph.facebook.com/v23.0/{PHONE_NUMBER_ID}/media"
            headers = {"Authorization": f"Bearer {TOKEN}"}
            with ruta.open("rb") as imagen:
                resp = requests.post(upload_url, headers=headers,
                    data={"messaging_product": "whatsapp"},
                    files={"file": (ruta.name, imagen, "image/jpeg")}, timeout=30)
            if resp.status_code != 200:
                log_evento("ERROR AL SUBIR IMAGEN", f"HTTP {resp.status_code} | {resp.text[:500]}")
                return False
            media_id = resp.json().get("id")
            MEDIA_IDS[nombre_archivo] = media_id
        payload = {"messaging_product": "whatsapp", "recipient_type": "individual",
                   "to": normalizar_numero(to), "type": "image",
                   "image": {"id": media_id}}
        if caption:
            payload["image"]["caption"] = caption
        url = f"https://graph.facebook.com/v23.0/{PHONE_NUMBER_ID}/messages"
        resp = requests.post(url, headers={"Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json"}, json=payload, timeout=20)
        if resp.status_code == 200:
            log_evento("IMAGEN ENVIADA", f"archivo={nombre_archivo} | para={normalizar_numero(to)}")
            return True
        log_evento("ERROR DE META IMAGEN", f"HTTP {resp.status_code} | {resp.text[:500]}")
        return False
    except requests.RequestException as exc:
        log_evento("ERROR DE CONEXION IMAGEN", str(exc))
        return False

def enviar_botones(to, texto, botones):
    """Envía un mensaje interactivo de WhatsApp con hasta 3 botones."""
    if not TOKEN:
        log_evento("ERROR DE CONFIGURACION", "falta WHATSAPP_TOKEN")
        return False
    url = f"https://graph.facebook.com/v23.0/{PHONE_NUMBER_ID}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": normalizar_numero(to),
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": texto},
            "action": {"buttons": [
                {"type": "reply", "reply": {"id": item[0], "title": item[1]}}
                for item in botones[:3]
            ]}
        }
    }
    try:
        resp = requests.post(url, headers={"Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json"}, json=payload, timeout=20)
        if resp.status_code == 200:
            log_evento("BOTONES ENVIADOS", f"para={normalizar_numero(to)}")
            return True
        log_evento("ERROR META BOTONES", f"HTTP {resp.status_code} | {resp.text[:600]}")
        return False
    except requests.RequestException as exc:
        log_evento("ERROR CONEXION BOTONES", str(exc))
        return False


def enviar_lista(to, texto, boton, filas, titulo_seccion="Opciones"):
    """Envía una lista interactiva (la lista que se abre al tocar Opciones)."""
    if not TOKEN:
        log_evento("ERROR DE CONFIGURACION", "falta WHATSAPP_TOKEN")
        return False
    url = f"https://graph.facebook.com/v23.0/{PHONE_NUMBER_ID}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": normalizar_numero(to),
        "type": "interactive",
        "interactive": {
            "type": "list",
            "body": {"text": texto},
            "action": {
                "button": boton,
                "sections": [{
                    "title": titulo_seccion,
                    "rows": [
                        {"id": item[0], "title": item[1], **({"description": item[2]} if len(item) > 2 and item[2] else {})}
                        for item in filas
                    ]
                }]
            }
        }
    }
    try:
        resp = requests.post(url, headers={"Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json"}, json=payload, timeout=20)
        if resp.status_code == 200:
            log_evento("LISTA INTERACTIVA ENVIADA", f"para={normalizar_numero(to)}")
            return True
        log_evento("ERROR META LISTA", f"HTTP {resp.status_code} | {resp.text[:600]}")
        return False
    except requests.RequestException as exc:
        log_evento("ERROR CONEXION LISTA", str(exc))
        return False


def enviar_ubicacion(to):
    """Envía el pin de ubicación del gym (mapa nativo de WhatsApp).

    Al tocarlo, el usuario ve el mapa y puede pedir la ruta para llegar.
    WhatsApp no permite personalizar el pin con una imagen o logo: el pin
    es el estándar, con el nombre y la dirección del gym.
    """
    if not TOKEN:
        log_evento("ERROR DE CONFIGURACION", "falta WHATSAPP_TOKEN")
        return False
    url = f"https://graph.facebook.com/v23.0/{PHONE_NUMBER_ID}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": normalizar_numero(to),
        "type": "location",
        "location": {
            "latitude": GYM_LATITUDE,
            "longitude": GYM_LONGITUDE,
            "name": GYM_NAME,
            "address": GYM_ADDRESS,
        },
    }
    try:
        resp = requests.post(url, headers={"Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json"}, json=payload, timeout=20)
        if resp.status_code == 200:
            log_evento("UBICACION ENVIADA", f"para={normalizar_numero(to)}")
            return True
        log_evento("ERROR META UBICACION", f"HTTP {resp.status_code} | {resp.text[:600]}")
        return False
    except requests.RequestException as exc:
        log_evento("ERROR CONEXION UBICACION", str(exc))
        return False


def enviar_menu_principal(to):
    texto = (f"💚 *{GYM_NAME}*\n\n"
             "¡Entrena con energía, aprende la técnica y alcanza tus objetivos! 💪\n\n"
             "¿Qué te gustaría consultar?")
    return enviar_lista(to, texto, "Opciones", [
        ("menu_actividades", "Actividades y precios"),
        ("menu_promos", "Ver promociones"),
        ("menu_ubicacion", "Ubicación"),
        ("menu_redes", "Redes sociales"),
    ])


def enviar_menu_info(to):
    return enviar_lista(to, "¿Qué información necesitas? 📍", "Opciones", [
        ("menu_actividades", "Actividades y precios"),
        ("info_ubicacion", "Ubicación"),
        ("info_elegir", "Elegir una clase"),
        ("info_redes", "Redes sociales"),
        ("volver_menu", "Menú principal"),
    ])



def enviar_lista_seguimiento(to):
    return enviar_lista(to, "¿Qué te gustaría consultar ahora? 😊", "Opciones", [
        ("follow_clases", "Clases y horarios"),
        ("follow_actividad", "Preguntar por actividad"),
        ("follow_ubicacion", "Ubicación"),
        ("follow_redes", "Redes sociales"),
        ("volver_menu", "Menú principal"),
    ], "Más opciones")



def enviar_lista_actividades(to, pagina=1):
    """Lista de actividades con su precio al elegirla (máx. 10 filas)."""
    if pagina == 2:
        filas = [
            ("act_cross", "Cross Training", "Próximamente"),
            ("act_funcional", "Entrenamiento funcional"),
            ("act_otra_actividad", "Ver actividades"),
            ("act_menu", "Menú principal"),
        ]
        texto = "Más actividades. Elige una para ver su precio y horarios."
    else:
        filas = [
            ("act_gym", "Gym", "Visita $60 · Mensualidad $449"),
            ("act_gym_aerobicas", "Gym + Clases Aeróbicas", "Clase/visita $50 · Mensualidad $750"),
            ("act_zumba_aerobox", "Zumba o Aerobox", "Clase/visita $50 · Mensualidad $450"),
            ("act_box", "Box", "Visita $60 · Semana $220 · Mes $650"),
            ("act_kickboxing", "Kick Boxing", "Clase/visita $70 · Mensualidad $600"),
            ("act_pole", "Pole Dance", "Clase/visita $150 · Mensualidad $800"),
            ("act_taekwondo", "Taekwondo", "Clase/visita $40 · Mensualidad $350"),
            ("act_yoga", "Yoga", "Clase/visita $120 · Mensualidad $800"),
            ("act_pole_kids", "Pole Dance Kids"),
            ("act_mas", "Más actividades"),
        ]
        texto = "¿Qué actividad te interesa? Elige una para ver su precio y horarios."
    return enviar_lista(to, texto, "Elegir actividad", filas, "Actividades")

# =========================================================
# WEBHOOK META
# =========================================================
@app.route("/webhook", methods=["GET"])
def verify_webhook():
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")
    if mode == "subscribe" and token == VERIFY_TOKEN and challenge:
        log_evento("WEBHOOK VERIFICADO", "Meta completó la verificación")
        return challenge, 200
    return "Forbidden", 403

@app.route("/webhook", methods=["POST"])
def receive_message():
    data = request.get_json(silent=True) or {}
    try:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})

                for status in value.get("statuses", []):
                    estado = status.get("status", "desconocido")
                    destinatario = status.get("recipient_id", "desconocido")
                    if estado == "failed":
                        errores = status.get("errors", [])
                        detalle = str(errores[0].get("title") or errores[0].get("message") or errores[0]) if errores else "sin detalle"
                        log_evento("ERROR DE ENTREGA", f"destinatario={destinatario} | {detalle}")
                    elif estado in {"sent", "delivered", "read"}:
                        log_evento("ESTADO WHATSAPP", f"{estado} | destinatario={destinatario}")

                for message in value.get("messages", []):
                    sender = message.get("from", "")
                    tipo_mensaje = message.get("type", "desconocido")
                    mensaje_id = message.get("id", "")
                    if _mensaje_ya_procesado(mensaje_id):
                        log_evento("MENSAJE DUPLICADO IGNORADO", f"de={sender} | id={mensaje_id}")
                        continue
                    seleccion_id = ""
                    if tipo_mensaje == "interactive":
                        interactive = message.get("interactive", {})
                        reply = interactive.get("button_reply", {}) or interactive.get("list_reply", {})
                        seleccion_id = reply.get("id", "")
                        # IDs de listas convertidos a entradas internas del flujo existente.
                        ids_a_texto = {
                            "menu_clases": "actividades",
                            "menu_actividades": "actividades",
                            **ACTIVIDAD_IDS,
                            "act_otra": "Otra actividad",
                            "act_mas": "Más actividades",
                            "act_horarios": "Ver horarios",
                            "act_promocion": "Ver promoción",
                            "act_otra_actividad": "Elegir otra actividad",
                            "menu_membresias": "precios",
                            "menu_promos": "2",
                            "menu_ubicacion": "ubicacion",
                            "menu_elegir": "ayudame a elegir",
                            "menu_info": "mas informacion",
                            "menu_redes": "redes sociales",
                            "info_precios": "precios",
                            "info_ubicacion": "ubicacion",
                            "info_elegir": "ayudame a elegir",
                            "volver_menu": "menu principal",
                            "follow_clases": "1",
                            "follow_actividad": "preguntar por una actividad",
                            "follow_precios": "precios",
                            "follow_ubicacion": "ubicacion",
                            "day_lunes": "lunes",
                            "day_martes": "martes",
                            "day_miercoles": "miercoles",
                            "day_jueves": "jueves",
                            "day_viernes": "viernes",
                            "day_sabado": "sabado",
                            "day_todos": "todos",
                            "promo_estudiantes": "1",
                            "promo_renueva": "2",
                            "promo_yoga": "3",
                            "promo_todas": "4",
                            "promo_volver": "5",
                            "interes_box": "1",
                            "interes_baile": "2",
                            "interes_pole": "3",
                            "interes_taekwondo": "4",
                            "interes_no_se": "5",
                        }
                        incoming_text = ids_a_texto.get(seleccion_id, reply.get("title", "")).strip()
                    elif tipo_mensaje == "text":
                        incoming_text = message.get("text", {}).get("body", "").strip()
                    else:
                        log_evento("MENSAJE OMITIDO", f"tipo={tipo_mensaje} | remitente={sender}")
                        continue

                    texto_norm = normalizar_texto(incoming_text)
                    log_evento("MENSAJE RECIBIDO", f"de={sender} | texto={incoming_text!r} | id={mensaje_id or '-'}")

                    # Registro en la base en la nube + deduplicación persistente:
                    # si el wamid ya está guardado, es un reenvío de Meta y no
                    # se contesta otra vez, aunque el servicio se haya reiniciado.
                    if mensaje_id and _db_ya_registrado(mensaje_id):
                        log_evento("MENSAJE DUPLICADO IGNORADO (DB)", f"de={sender} | id={mensaje_id}")
                        continue
                    _db_registrar(mensaje_id, sender, tipo_mensaje, incoming_text, seleccion_id)

                    # Saludo o regreso al menú principal: imagen configurable + lista principal.
                    if texto_norm in {"hola", "holi", "buenas", "buenos dias", "buenas tardes", "buenas noches", "menu", "inicio", "ayuda", "opciones", "0", "menu principal"}:
                        ESTADOS_CONVERSACION[sender] = "menu"
                        if texto_norm not in {"menu", "inicio", "opciones", "0", "menu principal"}:
                            enviar_imagen(sender, IMAGEN_MENU, MENSAJE_BIENVENIDA)
                        enviar_menu_principal(sender)
                        continue

                    # Abrir la lista de actividades: ahí mismo va el precio
                    # de cada actividad, sin sección separada de membresías.
                    if seleccion_id in {"menu_clases", "menu_actividades", "menu_membresias", "info_precios", "follow_precios"} or texto_norm in {"actividades", "clases y horarios"}:
                        ESTADOS_CONVERSACION[sender] = "seleccion_actividad"
                        enviar_lista_actividades(sender)
                        continue

                    # Al elegir una actividad se muestra directo su precio
                    # real y después se ofrecen sus horarios.
                    if seleccion_id in ACTIVIDAD_IDS:
                        actividad = ACTIVIDAD_IDS[seleccion_id]
                        ACTIVIDAD_SELECCIONADA[sender] = actividad
                        ESTADOS_CONVERSACION[sender] = "actividad_elegida"
                        info = ACTIVIDADES_INFO[seleccion_id]
                        activity_image = info.get("imagen")
                        texto_actividad = f"💚 *{actividad}*\n💰 {info['precio']}"
                        if activity_image and (ASSETS_DIR / activity_image).is_file():
                            enviar_imagen(sender, activity_image, texto_actividad)
                        else:
                            send_whatsapp_message(sender, texto_actividad)

                        enviar_lista(
                            sender,
                            f"¿Qué te gustaría hacer después de conocer {actividad}?",
                            "Continuar",
                            [
                                ("act_horarios", "Ver horarios"),
                                ("act_otra_actividad", "Otra actividad"),
                                ("act_menu", "Menú principal"),
                            ],
                            "Siguiente paso"
                        )
                        continue

                    if seleccion_id == "act_mas":
                        ESTADOS_CONVERSACION[sender] = "seleccion_actividad"
                        enviar_lista_actividades(sender, pagina=2)
                        continue

                    if seleccion_id in {"act_otra", "act_otra_actividad"}:
                        ESTADOS_CONVERSACION[sender] = "seleccion_actividad"
                        enviar_lista_actividades(sender)
                        continue

                    if seleccion_id == "act_menu":
                        ESTADOS_CONVERSACION[sender] = "menu"
                        enviar_menu_principal(sender)
                        continue

                    if seleccion_id == "act_horarios":
                        actividad = ACTIVIDAD_SELECCIONADA.get(sender, "")
                        if actividad in {"Gym", "Cross Training"}:
                            if actividad == "Gym":
                                send_whatsapp_message(sender, f"🕕 *Horario del gym:* {GYM_HOURS}.")
                            else:
                                send_whatsapp_message(sender, "🏋️ *Cross Training:* próximamente.")
                            enviar_lista(sender, "¿Qué quieres hacer ahora?", "Continuar", [
                                ("act_otra_actividad", "Otra actividad"),
                                ("act_menu", "Menú principal"),
                            ], "Siguiente paso")
                            continue
                        # Solo se ofrecen los días en que esa actividad
                        # realmente tiene clase en el horario cargado.
                        dias_actividad = sorted(
                            {r[0] for r in CLASS_SCHEDULE if _coincide_actividad(r[3], actividad)},
                            key=lambda d: DAY_ORDER.get(d, 99),
                        )
                        if not dias_actividad:
                            send_whatsapp_message(
                                sender,
                                f"No tengo horarios cargados de {actividad}. Confirma el horario vigente en recepción."
                            )
                            enviar_lista(sender, "¿Qué quieres hacer ahora?", "Continuar", [
                                ("act_otra_actividad", "Otra actividad"),
                                ("act_menu", "Menú principal"),
                            ], "Siguiente paso")
                            continue
                        filas_dias = [
                            (f"hor_dia_{dia}", DAY_LABELS[dia]) for dia in dias_actividad
                        ] + [
                            ("hor_todos", "Todos los horarios"),
                            ("act_otra_actividad", "Otra actividad"),
                            ("act_menu", "Menú principal"),
                        ]
                        enviar_lista(
                            sender,
                            f"¿Qué horarios de {actividad} quieres consultar?",
                            "Elegir horario",
                            filas_dias,
                            "Días y horarios"
                        )
                        continue

                    # Respuesta al selector de día o a "Todos los horarios".
                    horarios_dias = {
                        "hor_dia_lunes": "lunes",
                        "hor_dia_martes": "martes",
                        "hor_dia_miercoles": "miercoles",
                        "hor_dia_jueves": "jueves",
                        "hor_dia_viernes": "viernes",
                        "hor_dia_sabado": "sabado",
                    }
                    if seleccion_id in horarios_dias or seleccion_id == "hor_todos":
                        actividad = ACTIVIDAD_SELECCIONADA.get(sender, "")
                        if actividad == "Gym":
                            matches = []
                        elif actividad == "Cross Training":
                            matches = []
                        else:
                            matches = [r for r in CLASS_SCHEDULE if _coincide_actividad(r[3], actividad)]

                        if seleccion_id in horarios_dias:
                            dia = horarios_dias[seleccion_id]
                            matches = [r for r in matches if r[0] == dia]

                        if matches:
                            if seleccion_id == "hor_todos":
                                lines = [f"📅 *Todos los horarios de {actividad}*"]
                            else:
                                dia_label = DAY_LABELS.get(horarios_dias[seleccion_id], horarios_dias[seleccion_id].title())
                                lines = [f"📅 *Horarios de {actividad} — {dia_label}*"]
                            for d, start, end, name in sorted(matches, key=lambda r: (DAY_ORDER.get(r[0], 99), r[1])):
                                lines.append(f"• {DAY_LABELS.get(d, d.title())}: {start}–{end} ({name})")
                            lines.append("\n⚠️ Los horarios pueden cambiar; confirma el vigente en recepción.")
                            send_whatsapp_message(sender, "\n".join(lines))
                        else:
                            if seleccion_id in horarios_dias:
                                dia_label = DAY_LABELS.get(horarios_dias[seleccion_id], horarios_dias[seleccion_id].title())
                                detalle = f" para {dia_label}"
                            else:
                                detalle = ""
                            if actividad == "Gym":
                                mensaje_horario = f"🕕 *Horario del gym:* {GYM_HOURS}."
                            elif actividad == "Cross Training":
                                mensaje_horario = "🏋️ *Cross Training:* próximamente."
                            else:
                                mensaje_horario = (
                                    f"No tengo clases de {actividad}{detalle} en el horario del gym. "
                                    "Confirma el horario vigente en recepción."
                                )
                            send_whatsapp_message(sender, mensaje_horario)

                        enviar_lista(sender, "¿Qué quieres hacer ahora?", "Continuar", [
                            ("act_horarios", "Consultar otro día"),
                            ("act_otra_actividad", "Otra actividad"),
                            ("act_menu", "Menú principal"),
                        ], "Siguiente paso")
                        continue

                    if seleccion_id == "act_promocion":
                        actividad = ACTIVIDAD_SELECCIONADA.get(sender, "")
                        activity_image = ACTIVIDAD_POR_NOMBRE.get(actividad, {}).get("imagen")
                        if activity_image and (ASSETS_DIR / activity_image).is_file():
                            enviar_imagen(sender, activity_image, f"💚 *{actividad}*\n💰 {texto_precio_actividad(actividad)}")
                        else:
                            send_whatsapp_message(sender, f"💚 *{actividad}*\n💰 {texto_precio_actividad(actividad)}")
                        enviar_lista(sender, "¿Qué quieres hacer ahora?", "Opciones", [
                            ("act_horarios", "Ver horarios"),
                            ("act_otra_actividad", "Elegir otra actividad"),
                            ("act_menu", "Menú principal"),
                        ], "Continuar")
                        continue

                    # El "2" escrito solo abre promos desde el menú principal
                    # (inicio/menu); en seguimiento 2 = actividad y en
                    # promociones 2 = ver la 2a promo.
                    _promo_por_numero = texto_norm == "2" and ESTADOS_CONVERSACION.get(sender) in {"inicio", "menu"}
                    _promo_por_palabra = texto_norm in {"promociones", "ver promociones", "promo", "promos", "ofertas"} and ESTADOS_CONVERSACION.get(sender) in {"inicio", "menu", "seguimiento", "promociones"}
                    if seleccion_id == "menu_promos" or _promo_por_numero or _promo_por_palabra:
                        ESTADOS_CONVERSACION[sender] = "promociones"
                        send_whatsapp_message(sender, "🎉 *Promociones de MARQ'S GYM & SPORTS*\nTe enviaré la imagen de la promoción que elijas. Confirma vigencia y requisitos en recepción.")
                        enviar_lista(sender, "Selecciona la promoción que quieres ver.", "Ver opciones", [
                            ("promo_estudiantes", "Promoción estudiantes"),
                            ("promo_renueva", "Renueva y comparte"),
                            ("promo_yoga", "Promoción de yoga"),
                            ("promo_todas", "Ver todas"),
                            ("promo_volver", "Menú principal")
                        ], "Promociones")
                        continue

                    if seleccion_id == "menu_elegir" or texto_norm in {"ayudame a elegir", "que clase me recomiendas", "recomiendame una clase"}:
                        ESTADOS_CONVERSACION[sender] = "orientacion"
                        send_whatsapp_message(sender, "¡Claro! 💚 ¿Qué tipo de actividad te interesa más?")
                        enviar_lista(sender, "Elige el tipo de actividad.", "Elegir actividad", [
                            ("interes_box", "Box o kickboxing"),
                            ("interes_baile", "Baile y fitness"),
                            ("interes_pole", "Pole Dance"),
                            ("interes_taekwondo", "Taekwondo"),
                            ("interes_no_se", "Aún no lo sé")
                        ], "Actividades")
                        continue

                    if seleccion_id == "menu_info":
                        enviar_menu_info(sender)
                        continue

                    if seleccion_id == "menu_ubicacion" or seleccion_id == "info_ubicacion":
                        ESTADOS_CONVERSACION[sender] = "seguimiento"
                        if not enviar_ubicacion(sender):
                            send_whatsapp_message(sender, f"📍 *{GYM_NAME}*\n{GYM_ADDRESS}\n\nÁbrelo en Google Maps: {GYM_MAPS_URL}")
                        enviar_lista_seguimiento(sender)
                        continue

                    if seleccion_id in {"menu_redes", "info_redes", "follow_redes"}:
                        ESTADOS_CONVERSACION[sender] = "seguimiento"
                        send_whatsapp_message(sender, f"💚 ¡Síguenos en nuestras redes! 📲\n\nInstagram: {GYM_INSTAGRAM}\nFacebook: {GYM_FACEBOOK}")
                        enviar_lista_seguimiento(sender)
                        continue

                    if seleccion_id == "info_elegir":
                        ESTADOS_CONVERSACION[sender] = "orientacion"
                        send_whatsapp_message(sender, "¡Claro! 💚 ¿Qué tipo de actividad te interesa más?")
                        enviar_lista(sender, "Elige el tipo de actividad.", "Elegir actividad", [
                            ("interes_box", "Box o kickboxing"), ("interes_baile", "Baile y fitness"),
                            ("interes_pole", "Pole Dance"), ("interes_taekwondo", "Taekwondo"),
                            ("interes_no_se", "Aún no lo sé")
                        ], "Actividades")
                        continue

                    # Procesar la selección de promoción: las respuestas se mantienen como IDs.
                    if seleccion_id in {"promo_estudiantes", "promo_renueva", "promo_yoga", "promo_todas"}:
                        promo_files = {
                            "promo_estudiantes": "promo_estudiantes.jpg",
                            "promo_renueva": "promo_renueva_comparte.jpg",
                            "promo_yoga": "promo_yoga.jpg",
                        }
                        if seleccion_id == "promo_todas":
                            for nombre in ("promo_estudiantes.jpg", "promo_renueva_comparte.jpg", "promo_yoga.jpg"):
                                if not (ASSETS_DIR / nombre).is_file():
                                    log_evento("ERROR DE PROMOCION", f"falta archivo {ASSETS_DIR / nombre}")
                                else:
                                    enviar_imagen(sender, nombre)
                        else:
                            nombre = promo_files[seleccion_id]
                            if not (ASSETS_DIR / nombre).is_file():
                                log_evento("ERROR DE PROMOCION", f"falta archivo {ASSETS_DIR / nombre}")
                                send_whatsapp_message(sender, "No encontré la imagen de esa promoción en la carpeta marqs_assets. Revisa que el archivo exista y vuelve a intentarlo.")
                            else:
                                enviar_imagen(sender, nombre)
                        enviar_lista(sender, "¿Quieres ver otra promoción o regresar al menú?", "Opciones", [
                            ("promo_estudiantes", "Promoción estudiantes"),
                            ("promo_renueva", "Renueva y comparte"),
                            ("promo_yoga", "Promoción de yoga"),
                            ("promo_todas", "Ver todas"),
                            ("promo_volver", "Menú principal")
                        ], "Promociones")
                        continue

                    if seleccion_id == "promo_volver":
                        ESTADOS_CONVERSACION[sender] = "menu"
                        enviar_menu_principal(sender)
                        continue

                    # Una selección de día o actividad se traduce al flujo de respuestas existente.
                    reply_text = responder(incoming_text, sender)

                    # Cualquier respuesta de horarios que incluya el menú de seguimiento
                    # se divide en texto informativo + lista interactiva de continuación.
                    if "¿Qué te gustaría hacer ahora?" in reply_text:
                        reply_text = reply_text.split("¿Qué te gustaría hacer ahora?", 1)[0].rstrip()
                        if reply_text:
                            send_whatsapp_message(sender, reply_text)
                        enviar_lista_seguimiento(sender)
                        continue

                    if reply_text.startswith("PROMO_IMAGEN:"):
                        nombre = reply_text.split(":", 1)[1]
                        enviar_imagen(sender, nombre)
                        enviar_lista(sender, "¿Quieres ver otra promoción?", "Opciones", [
                            ("promo_estudiantes", "Promoción estudiantes"),
                            ("promo_renueva", "Renueva y comparte"),
                            ("promo_yoga", "Promoción de yoga"),
                            ("promo_todas", "Ver todas"),
                            ("promo_volver", "Menú principal")
                        ], "Promociones")
                        continue
                    if reply_text == "PROMO_TODAS":
                        for nombre in ("promo_estudiantes.jpg", "promo_renueva_comparte.jpg", "promo_yoga.jpg"):
                            enviar_imagen(sender, nombre)
                        enviar_lista(sender, "Confirma vigencia y requisitos en recepción.", "Opciones", [
                            ("promo_estudiantes", "Promoción estudiantes"),
                            ("promo_renueva", "Renueva y comparte"),
                            ("promo_yoga", "Promoción de yoga"),
                            ("promo_todas", "Ver todas"),
                            ("promo_volver", "Menú principal")
                        ], "Promociones")
                        continue

                    # Ubicación por texto ("ubicacion", "3" en frío/seguimiento,
                    # "donde queda", etc.): pin nativo + lista de seguimiento.
                    if reply_text == "UBICACION_PIN":
                        if not enviar_ubicacion(sender):
                            send_whatsapp_message(sender, f"📍 *{GYM_NAME}*\n{GYM_ADDRESS}\n\nÁbrelo en Google Maps: {GYM_MAPS_URL}")
                        enviar_lista_seguimiento(sender)
                        continue

                    if reply_text == "ELEGIR_ACTIVIDAD_PRECIO":
                        ESTADOS_CONVERSACION[sender] = "seleccion_actividad"
                        send_whatsapp_message(sender, "💰 El precio va directo en cada actividad. Elige la que te interesa:")
                        enviar_lista_actividades(sender)
                        continue

                    # Convertir prompts de texto numerados a listas interactivas.
                    if "¿Qué día te interesa?" in reply_text or "Puedes escribir lunes" in reply_text:
                        send_whatsapp_message(sender, "¡Vamos a encontrar un horario para ti! 📅")
                        enviar_lista(sender, "¿Qué día te interesa?", "Elegir día", [
                            ("day_lunes", "Lunes"), ("day_martes", "Martes"),
                            ("day_miercoles", "Miércoles"), ("day_jueves", "Jueves"),
                            ("day_viernes", "Viernes"), ("day_sabado", "Sábado"),
                            ("day_todos", "Ver toda la semana")
                        ], "Días")
                        continue

                    if "¿Qué actividad te interesa?" in reply_text:
                        ESTADOS_CONVERSACION[sender] = "seleccion_actividad"
                        enviar_lista_actividades(sender)
                        continue

                    # Fallback: nunca volver a mostrar números como menú.
                    if "¿Qué te gustaría consultar?" in reply_text or "Escribe el número" in reply_text:
                        # La respuesta fuera de tema trae un texto antes del menú;
                        # si lo descartáramos, el cliente solo vería el menú sin
                        # saber que el bot solo atiende temas del gym.
                        if reply_text.startswith("Soy el asistente de MARQ'S GYM"):
                            intro = reply_text.split("💚 *MARQ'S GYM & SPORTS*", 1)[0].strip()
                            if intro:
                                send_whatsapp_message(sender, intro)
                        enviar_menu_principal(sender)
                        continue

                    enviado = send_whatsapp_message(sender, reply_text)
                    if enviado:
                        log_evento("RESPUESTA ENVIADA", f"para={normalizar_numero(sender)}")
                    else:
                        log_evento("RESPUESTA NO ENVIADA", f"para={normalizar_numero(sender)} | revisa el error anterior")

    except Exception as exc:
        log_evento("ERROR PROCESANDO EVENTO", repr(exc))

    return jsonify({"status": "ok"}), 200

def send_whatsapp_message(to, message):
    if not TOKEN:
        log_evento("ERROR DE CONFIGURACION", "falta la variable de entorno WHATSAPP_TOKEN")
        return False

    url = f"https://graph.facebook.com/v23.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json",
    }
    recipient = normalizar_numero(to)
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
        "type": "text",
        "text": {"preview_url": False, "body": message},
    }
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=20)
        if response.status_code == 200:
            return True
        # En error sí conservamos el código y el detalle que devuelve Meta.
        log_evento("ERROR DE META", f"HTTP {response.status_code} | {response.text[:700]}")
        return False
    except requests.RequestException as exc:
        log_evento("ERROR DE CONEXION CON META", str(exc))
        return False

@app.route("/")
def home():
    return "Bot de WhatsApp de MARQ'S GYM & SPORTS funcionando."


# Panel del gym (/panel): quién escribe al bot y qué pregunta.
# Lo ve el dueño del gym (y cada cliente que compre un bot, con su propia
# clave) desde el teléfono, sin instalar nada. La clave va en la variable
# de entorno PANEL_PASSWORD (secreto en Render, nunca en el código).
# Sin clave configurada o con clave incorrecta, no se muestra ningún dato.
PANEL_PASSWORD = os.environ.get("PANEL_PASSWORD", "")


def _panel_datos():
    """Lee los totales y los últimos mensajes de Supabase. Si no hay base
    o falla, devuelve ceros y listas vacías (el panel sigue cargando)."""
    actividades = [info["nombre"] for info in ACTIVIDADES_INFO.values()]
    datos = {"total": 0, "contactos": 0, "hoy": 0, "ultimos": [], "top": [], "por_dia": [],
             "por_actividad": [(a, 0) for a in actividades]}
    conn = None
    try:
        conn = _db_conectar()
        if conn is None:
            return datos
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM mensajes")
            datos["total"] = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM contactos")
            datos["contactos"] = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM mensajes WHERE fecha >= now() - interval '24 hours'")
            datos["hoy"] = cur.fetchone()[0]
            cur.execute(
                "SELECT fecha, telefono, tipo, texto, opcion FROM mensajes"
                " ORDER BY fecha DESC LIMIT 50"
            )
            datos["ultimos"] = cur.fetchall()
            cur.execute(
                "SELECT telefono, total_mensajes, ultima_vez FROM contactos"
                " ORDER BY total_mensajes DESC LIMIT 10"
            )
            datos["top"] = cur.fetchall()
            cur.execute(
                "SELECT date(fecha AT TIME ZONE 'America/Mexico_City') AS dia, COUNT(*)"
                " FROM mensajes WHERE fecha >= now() - interval '7 days'"
                " GROUP BY dia ORDER BY dia"
            )
            datos["por_dia"] = cur.fetchall()
            # Actividades más consultadas: cuenta los mensajes que eligieron
            # una actividad, ya sea por botón (opcion act_*) o por texto.
            # Todas las del catálogo salen siempre, aunque sea en 0.
            casos = " ".join(
                f"WHEN opcion = '{item_id}' THEN '{info['nombre'].replace(chr(39), chr(39)*2)}'"
                for item_id, info in ACTIVIDADES_INFO.items()
            )
            nombres = ", ".join(
                "'" + info["nombre"].replace("'", "''") + "'"
                for info in ACTIVIDADES_INFO.values()
            )
            cur.execute(
                "SELECT act, COUNT(*) FROM ("
                f" SELECT CASE {casos} "
                " WHEN texto = 'Kickboxing' THEN 'Kick Boxing' "
                f" WHEN texto IN ({nombres}) THEN texto "
                " ELSE NULL END AS act FROM mensajes"
                ") s WHERE act IS NOT NULL GROUP BY act"
            )
            conteo = dict(cur.fetchall())
            datos["por_actividad"] = [(a, conteo.get(a, 0)) for a in actividades]
            datos["por_actividad"].sort(key=lambda x: -x[1])
    except Exception as exc:
        log_evento("ERROR DB PANEL", str(exc))
    finally:
        if conn is not None:
            conn.close()
    return datos


@app.route("/panel", methods=["GET", "POST"])
def panel():
    import html as _html
    clave = request.values.get("clave", "")
    if not PANEL_PASSWORD:
        return ("<h1>Panel no configurado</h1>"
                "<p>Falta la clave del panel (PANEL_PASSWORD en Render).</p>"), 503
    if clave != PANEL_PASSWORD:
        error = "<p style='color:#b00'>Clave incorrecta.</p>" if clave else ""
        return (f"<html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
                f"<title>Panel - {GYM_NAME}</title></head><body style='font-family:sans-serif;max-width:480px;margin:40px auto;padding:0 16px'>"
                f"<h1>💚 Panel {GYM_NAME}</h1>{error}"
                "<form method='post'><label>Clave del panel<br>"
                "<input type='password' name='clave' style='width:100%;padding:10px;margin:8px 0'></label><br>"
                "<button style='padding:10px 20px'>Entrar</button></form></body></html>")
    d = _panel_datos()
    max_dia = max([n for _, n in d["por_dia"]], default=0) or 1
    barras = "".join(
        f"<div>{dia} — {n} mensaje(s)</div>"
        f"<div style='background:#22c55e;height:14px;width:{max(4, int(n * 100 / max_dia))}%;margin:2px 0 8px'></div>"
        for dia, n in d["por_dia"]
    ) or "<p>Sin mensajes en los últimos 7 días.</p>"
    max_act = max([n for _, n in d["por_actividad"]], default=0) or 1
    barras_act = "".join(
        f"<div>{_html.escape(a)} — {n}</div>"
        f"<div style='background:#2563eb;height:16px;width:{max(4, int(n * 100 / max_act))}%;margin:2px 0 8px'></div>"
        for a, n in d["por_actividad"]
    ) or "<p>Sin consultas de actividades todavía.</p>"
    filas = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _html.escape(str(f)[:16]), _html.escape(str(t)),
            _html.escape(str(x or "")[:80]), _html.escape(str(o or "")))
        for f, t, _tipo, x, o in d["ultimos"]
    ) or "<tr><td colspan='4'>Aún no hay mensajes guardados.</td></tr>"
    top = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _html.escape(str(t)), n, _html.escape(str(u)[:16]))
        for t, n, u in d["top"]
    ) or "<tr><td colspan='3'>Sin contactos todavía.</td></tr>"
    return (f"<html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>Panel - {GYM_NAME}</title></head><body style='font-family:sans-serif;max-width:900px;margin:20px auto;padding:0 16px;line-height:1.5'>"
            f"<h1>💚 Panel {GYM_NAME}</h1>"
            f"<p><b>{d['total']}</b> mensajes en total · <b>{d['contactos']}</b> personas distintas · "
            f"<b>{d['hoy']}</b> en las últimas 24 h</p>"
            "<h2>Últimos 7 días</h2>" + barras +
            "<h2>Actividades más consultadas</h2>" + barras_act +
            "<h2>Quién más escribe</h2><table border='1' cellpadding='6' cellspacing='0'>"
            "<tr><th>Número</th><th>Mensajes</th><th>Última vez</th></tr>" + top + "</table>"
            "<h2>Últimos mensajes</h2><table border='1' cellpadding='6' cellspacing='0'>"
            "<tr><th>Fecha</th><th>Número</th><th>Mensaje</th><th>Opción</th></tr>" + filas + "</table>"
            "</body></html>")

@app.route("/privacy")
def privacy():
    return """<html><head><meta charset="utf-8"><title>Política de Privacidad - MARQ'S GYM & SPORTS</title></head><body style="font-family:sans-serif;max-width:800px;margin:40px auto;padding:0 20px;line-height:1.6">
<h1>Política de Privacidad - MARQ'S GYM &amp; SPORTS</h1>
<p><strong>Última actualización:</strong> 14 de noviembre de 2026</p>
<p>MARQ'S GYM &amp; SPORTS, ubicado en C. Tierra Colorada 29, Tierra Nueva, Azcapotzalco, 02130, Ciudad de México, CDMX, opera un chatbot de WhatsApp para atender consultas sobre horarios, actividades, precios, promociones y ubicación del gimnasio.</p>
<h2>Datos que recopilamos</h2>
<p>Cuando usted escribe al chatbot por WhatsApp, recibimos su número de teléfono y los mensajes que envía, a través de la API de WhatsApp de Meta. No solicitamos contraseñas, datos bancarios ni información sensible.</p>
<h2>Uso de los datos</h2>
<p>Usamos su número y sus mensajes únicamente para responder a sus consultas, mostrarle horarios, precios y promociones, y atenderle en recepción. No vendemos ni compartimos sus datos con terceros, salvo con Meta / WhatsApp, que procesa los mensajes como proveedor del servicio de mensajería.</p>
<p>El número, la fecha y el contenido de los mensajes se guardan en una base de datos segura en la nube (Supabase) para llevar el registro de atención y mejorar el servicio. Solo el personal del gimnasio tiene acceso a ese registro.</p>
<h2>Conservación y derechos</h2>
<p>Los mensajes se conservan solo el tiempo necesario para atender su consulta. Usted puede pedir que dejemos de escribirle escribiendo "baja" o contactando a recepción del gimnasio, y puede solicitar la eliminación de su conversación.</p>
<h2>Contacto</h2>
<p>Para cualquier duda sobre esta política, acuda a recepción de MARQ'S GYM &amp; SPORTS, C. Tierra Colorada 29, Tierra Nueva, Azcapotzalco, 02130, Ciudad de México, CDMX, o escriba por WhatsApp al +52 56 4869 1745.</p>
</body></html>"""

@app.route("/terms")
def terms():
    return """<html><head><meta charset="utf-8"><title>Condiciones del Servicio - MARQ'S GYM & SPORTS</title></head><body style="font-family:sans-serif;max-width:800px;margin:40px auto;padding:0 20px;line-height:1.6">
<h1>Condiciones del Servicio - MARQ'S GYM &amp; SPORTS</h1>
<p>El chatbot de WhatsApp de MARQ'S GYM &amp; SPORTS ofrece información de referencia sobre horarios, actividades, precios y promociones. Los horarios y precios pueden cambiar; confirme vigencia y requisitos en recepción del gimnasio, en C. Tierra Colorada 29, Tierra Nueva, Azcapotzalco, 02130, Ciudad de México, CDMX.</p>
<p>El servicio se presta tal cual, sin garantía de disponibilidad continua. Para dudas, escriba al +52 56 4869 1745.</p>
</body></html>"""

if __name__ == "__main__":
    log_evento("BOT INICIADO", f"{GYM_NAME} V9 ACTIVIDADES | puerto 5000")
    if not TOKEN:
        log_evento("ADVERTENCIA", "WHATSAPP_TOKEN no está configurado")
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
