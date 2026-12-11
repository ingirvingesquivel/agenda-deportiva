import os
import html
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# ============ CONFIGURACIÓN ============
PAIS = "MX"                      # "MX" = canales de México, "US" = canales de EE. UU.
TZ = ZoneInfo("America/Mexico_City")   # tu zona horaria (ej. "America/Chicago" para Texas)
DIAS_ADELANTE = 7
EQUIPOS = ["Guadalajara", "Chivas", "Puebla", "Barcelona", "Patriots", "Mexico"]

# (deporte, liga) en la API de ESPN
FUENTES = [
    ("soccer", "mex.1"),
    ("soccer", "esp.1"),
    ("soccer", "esp.copa_del_rey"),
    ("soccer", "uefa.champions"),
    ("soccer", "fifa.friendly"),
    ("soccer", "fifa.world"),
    ("soccer", "concacaf.gold"),
    ("soccer", "concacaf.nations.league"),
    ("football", "nfl"),
]
NOMBRES = {
    "uefa.champions": "Champions", "esp.1": "LaLiga", "mex.1": "Liga MX", "nfl": "NFL",
    "esp.copa_del_rey": "Copa del Rey", "fifa.friendly": "Amistoso", "fifa.world": "Mundial",
    "concacaf.gold": "Copa Oro", "concacaf.nations.league": "Liga de Naciones", "f1": "F1",
}
# Mayor número = más prioridad para elegir el "mejor partido del día"
PRIORIDAD = {"uefa.champions": 5, "fifa.world": 5, "esp.1": 4, "nfl": 4, "f1": 4, "mex.1": 3}

# Canales HABITUALES por competencia (los derechos cambian y, en varias ligas,
# el canal depende de cada partido. Por eso se muestran como referencia).
CANALES = {
    "MX": {
        "mex.1": "Varía por partido: Prime Video, Azteca 7 / FOX One, TUDN / ViX o Canal 5",
        "esp.1": "Sky Sports / Sky+ / izzi (a veces Canal 5)",
        "uefa.champions": "Max / TNT Sports (algunos en FOX One o Disney+)",
        "nfl": "NFL Game Pass (DAZN); según el juego: FOX One, ESPN / Disney+, Canal 5 / ViX",
    },
    "US": {
        "mex.1": "Varía: TUDN, Univision, Telemundo / Peacock, ViX, FOX Deportes",
        "esp.1": "ESPN / ESPN+",
        "uefa.champions": "Paramount+ / CBS Sports / ViX",
    },
}
SIN_DATO = "Por confirmar (revisa tu app de TV)"

# Para elegir el mejor partido de Champions de cada día se suma el peso de los dos equipos.
# Edita la lista a tu gusto (5 = gran favorito, 0 = sin peso). Barcelona siempre gana el día.
CLUBES_TOP = {
    "Barcelona": 10, "Real Madrid": 5, "Bayern": 5, "Manchester City": 5, "Liverpool": 5,
    "Arsenal": 5, "Paris Saint-Germain": 5, "PSG": 5, "Inter": 4, "Atlético": 4,
    "Atletico": 4, "Chelsea": 4, "Juventus": 4, "Milan": 4, "Dortmund": 4,
    "Manchester United": 4, "Tottenham": 3, "Napoli": 3, "Newcastle": 3,
    "Leverkusen": 3, "Benfica": 3, "Porto": 3, "Atalanta": 3, "Sporting": 2,
    "Aston Villa": 2, "Ajax": 2,
}


def puntaje_partido(nombre):
    return sum(v for k, v in CLUBES_TOP.items() if k in nombre)
# =======================================

hoy = datetime.now(TZ).date()
fin = hoy + timedelta(days=DIAS_ADELANTE)
rango = f"{hoy:%Y%m%d}-{fin:%Y%m%d}"

filas = []  # (datetime, liga, nombre, canal)
champions = []  # (puntaje, datetime, liga, nombre, canal)


def canales_api(evento):
    """Canales que reporta ESPN (normalmente de EE. UU.)."""
    comp = (evento.get("competitions") or [{}])[0]
    nombres = []
    for b in comp.get("broadcasts", []):
        nombres += b.get("names", [])
    for g in comp.get("geoBroadcasts", []):
        n = (g.get("media") or {}).get("shortName")
        if n:
            nombres.append(n)
    vistos = []
    for n in nombres:
        if n and n not in vistos:
            vistos.append(n)
    return ", ".join(vistos)


def elegir_canal(liga, evento=None):
    fijo = CANALES.get(PAIS, {}).get(liga)
    api = canales_api(evento) if (evento and PAIS == "US") else ""
    if api and fijo:
        return f"{api} · {fijo}"
    return api or fijo or SIN_DATO


dias_rango = [hoy + timedelta(days=i) for i in range(DIAS_ADELANTE + 1)]

for deporte, liga in FUENTES:
    # Se consulta día por día porque es más confiable que pedir un rango completo
    eventos, ids_vistos = [], set()
    for dia in dias_rango:
        url = f"https://site.api.espn.com/apis/site/v2/sports/{deporte}/{liga}/scoreboard"
        try:
            resp = requests.get(
                url,
                params={"dates": f"{dia:%Y%m%d}", "limit": 300},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=20,
            )
            data = resp.json()
        except Exception as exc:
            print(f"Error con {liga} {dia}: {exc}")
            continue
        for e in data.get("events", []):
            if e.get("id") not in ids_vistos:
                ids_vistos.add(e.get("id"))
                eventos.append(e)

    print(f"[diagnóstico] {liga}: {len(eventos)} eventos entre {hoy} y {fin}")
    if eventos:
        print("   ejemplos:", " | ".join(e.get("name", "") for e in eventos[:4]))

    for e in eventos:
        nombre = e.get("name", "")
        es_champions = liga == "uefa.champions"
        if es_champions or any(t.lower() in nombre.lower() for t in EQUIPOS):
            dt = datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(TZ)
            if hoy <= dt.date() <= fin:
                canal = elegir_canal(liga, e)
                if es_champions:
                    champions.append((puntaje_partido(nombre), dt, liga, nombre, canal))
                else:
                    filas.append((dt, liga, nombre, canal))

# De Champions solo el mejor partido de cada día
for d in {c[1].date() for c in champions}:
    del_dia = [c for c in champions if c[1].date() == d]
    mejor_champions = max(del_dia, key=lambda c: (c[0], -c[1].timestamp()))
    filas.append(mejor_champions[1:])

# Fórmula 1: clasificación y Gran Premio
try:
    f1 = requests.get("https://api.jolpi.ca/ergast/f1/current.json", timeout=20).json()
    for c in f1["MRData"]["RaceTable"]["Races"]:
        sesiones = {
            "Clasificación": c.get("Qualifying"),
            "Gran Premio": {"date": c["date"], "time": c.get("time")},
        }
        for etiqueta, s in sesiones.items():
            if s and s.get("time"):
                dt = datetime.fromisoformat(f'{s["date"]}T{s["time"]}'.replace("Z", "+00:00")).astimezone(TZ)
                if hoy <= dt.date() <= fin:
                    filas.append((dt, "f1", f'{etiqueta}: {c["raceName"]}', elegir_canal("f1")))
except Exception as exc:
    print(f"Error con F1: {exc}")

filas = sorted(set(filas))
DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def armar_mensaje():
    if not filas:
        return f"📅 <b>Agenda deportiva</b>\nNo hay eventos de tus equipos del {hoy:%d/%m} al {fin:%d/%m}."
    partes = [f"📅 <b>Agenda deportiva</b> ({hoy:%d/%m} – {fin:%d/%m})"]
    for d in sorted({f[0].date() for f in filas}):
        del_dia = [f for f in filas if f[0].date() == d]
        mejor = max(del_dia, key=lambda f: PRIORIDAD.get(f[1], 1))
        etiqueta = f"{DIAS[d.weekday()]} {d:%d/%m/%Y}" + (" (HOY)" if d == hoy else "")
        partes.append(f"\n<b>📆 {etiqueta}</b>")
        for fila in del_dia:
            dt, liga, nombre, canal = fila
            estrella = " ⭐" if fila == mejor else ""
            partes.append(f"🕐 {dt:%H:%M} · {html.escape(nombre)} <i>({NOMBRES.get(liga, liga)})</i>{estrella}")
            partes.append(f"📺 {html.escape(canal)}")
    partes.append("\n⭐ = mejor partido del día")
    partes.append("ℹ️ Los canales son los habituales; en Liga MX, Champions y NFL pueden cambiar por partido.")
    return "\n".join(partes)


def enviar_telegram(texto):
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    print(
        "[diagnóstico] token: longitud", len(token), "| tiene ':'", ":" in token,
        "| chat_id: longitud", len(chat_id), "| es número", chat_id.lstrip("-").isdigit(),
    )
    if not token or not chat_id:
        raise SystemExit("Faltan los secretos TELEGRAM_TOKEN y/o TELEGRAM_CHAT_ID (o están vacíos).")
    if ":" not in token:
        raise SystemExit("El valor de TELEGRAM_TOKEN no parece un token (debe tener la forma 123456:ABC...).")
    if not chat_id.lstrip("-").isdigit():
        raise SystemExit("El valor de TELEGRAM_CHAT_ID debe ser solo un número.")
    bloques, actual = [], ""
    for linea in texto.split("\n"):
        if len(actual) + len(linea) + 1 > 3800:
            bloques.append(actual)
            actual = ""
        actual += linea + "\n"
    bloques.append(actual)
    for b in bloques:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": b, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=20,
        )
        r.raise_for_status()


if __name__ == "__main__":
    mensaje = armar_mensaje()
    print(mensaje)
    enviar_telegram(mensaje)
