import os
import html
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# ============ CONFIGURACIÓN ============
# "MX": no se muestran canales (ESPN no da datos oficiales de México).
# "US": se muestran los canales que ESPN reporta para cada evento (solo EE. UU.).
PAIS = "MX"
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

# Solo para Champions: peso de cada club para elegir el "mejor partido" del día.
# Se suma el peso de los dos equipos. Edita la lista a tu gusto.
CLUBES_TOP = {
    "Real Madrid": 5, "Barcelona": 5, "Bayern": 5, "Manchester City": 5, "Liverpool": 5,
    "Arsenal": 5, "Paris Saint-Germain": 5, "PSG": 5, "Inter": 4, "Atlético": 4,
    "Atletico": 4, "Chelsea": 4, "Juventus": 4, "Milan": 4, "Dortmund": 4,
    "Manchester United": 4, "Tottenham": 3, "Napoli": 3, "Newcastle": 3,
    "Leverkusen": 3, "Benfica": 3, "Porto": 3, "Atalanta": 3, "Sporting": 2,
    "Aston Villa": 2, "Ajax": 2,
}
# =======================================


def puntaje_partido(nombre):
    return sum(v for k, v in CLUBES_TOP.items() if k in nombre)


hoy = datetime.now(TZ).date()
fin = hoy + timedelta(days=DIAS_ADELANTE)

filas = []       # (datetime, liga, nombre, canal, etiqueta)
champions = []   # (puntaje, datetime, liga, nombre, canal)


def canales_api(evento):
    """Canales que reporta ESPN para ese evento (solo datos de EE. UU.)."""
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


def elegir_canal(evento=None):
    """Devuelve el canal solo si hay dato oficial; si no, cadena vacía."""
    if evento and PAIS == "US":
        return canales_api(evento)
    return ""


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
                canal = elegir_canal(e)
                if es_champions:
                    champions.append((puntaje_partido(nombre), dt, liga, nombre, canal))
                else:
                    filas.append((dt, liga, nombre, canal, ""))

# Champions: el mejor partido de cada día.
# Si juega el Barcelona, su partido va como principal y se agrega el 2º mejor del día.
for d in sorted({c[1].date() for c in champions}):
    del_dia = sorted(
        [c for c in champions if c[1].date() == d],
        key=lambda c: (-c[0], c[1].timestamp()),
    )
    barca = [c for c in del_dia if "barcelona" in c[3].lower()]
    if barca:
        principal = barca[0]
        resto = [c for c in del_dia if c is not principal]
        elegidos = [(principal, "⭐ Principal (Barcelona)")]
        if resto:
            elegidos.append((resto[0], "2º mejor partido del día"))
    else:
        elegidos = [(del_dia[0], "⭐ Mejor partido del día")]
    for c, etiqueta in elegidos:
        filas.append((c[1], c[2], c[3], c[4], etiqueta))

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
                    filas.append((dt, "f1", f'{etiqueta}: {c["raceName"]}', "", ""))
except Exception as exc:
    print(f"Error con F1: {exc}")

filas = sorted(set(filas), key=lambda f: f[0])
DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def armar_mensaje():
    if not filas:
        return f"📅 <b>Agenda deportiva</b>\nNo hay eventos de tus equipos del {hoy:%d/%m} al {fin:%d/%m}."
    partes = [f"📅 <b>Agenda deportiva</b> ({hoy:%d/%m} – {fin:%d/%m})"]
    for d in sorted({f[0].date() for f in filas}):
        etiqueta_dia = f"{DIAS[d.weekday()]} {d:%d/%m/%Y}" + (" (HOY)" if d == hoy else "")
        partes.append(f"\n<b>📆 {etiqueta_dia}</b>")
        for dt, liga, nombre, canal, etiqueta in [f for f in filas if f[0].date() == d]:
            partes.append(f"🕐 {dt:%H:%M} · {html.escape(nombre)} <i>({NOMBRES.get(liga, liga)})</i>")
            if etiqueta:
                partes.append(f"   {etiqueta}")
            if canal:
                partes.append(f"📺 {html.escape(canal)}")
    return "\n".join(partes)


def enviar_telegram(texto):
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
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
