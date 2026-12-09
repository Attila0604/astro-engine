"""
sky.py
"Der Himmel heute": allgemeine Himmelsereignisse fuer die Startseite der App.

Liefert (fuer alle Nutzer gleich, kein Geburtsdatum noetig):
  - Mondphase, Beleuchtung und Mondzeichen
  - Sonnenzeichen
  - ruecklaeufige Planeten inkl. Datum, an dem sie wieder direktlaeufig werden
  - Planeten, die in den naechsten 14 Tagen rueckläufig werden
  - naechster Neumond und Vollmond

Reine Mathematik ueber die Swiss Ephemeris (pyswisseph, kommt mit kerykeion),
kein Claude-Aufruf. Das Ergebnis wird pro Stunde im Speicher gecacht.

Oeffentliche Funktion (Result-Pattern):
    sky_today(now=None) -> {"ok": True, "data": {...}}
"""

from __future__ import annotations

import math
import threading
from datetime import datetime, timedelta, timezone
from typing import Optional

import swisseph as swe

import himmelsereignisse

from chart_engine import SIGNS_DE

_SIGN_KEYS = ["Ari", "Tau", "Gem", "Can", "Leo", "Vir",
              "Lib", "Sco", "Sag", "Cap", "Aqu", "Pis"]

# Planeten, deren Ruecklaeufigkeit fuer Nutzer interessant ist
_RETRO_PLANETS = [
    (swe.MERCURY, "Merkur", "Mercury"),
    (swe.VENUS, "Venus", "Venus"),
    (swe.MARS, "Mars", "Mars"),
    (swe.JUPITER, "Jupiter", "Jupiter"),
    (swe.SATURN, "Saturn", "Saturn"),
    (swe.URANUS, "Uranus", "Uranus"),
    (swe.NEPTUNE, "Neptun", "Neptune"),
    (swe.PLUTO, "Pluto", "Pluto"),
]

_PHASES = [
    (1.85, "Neumond", "Zeit für Neuanfänge und klare Absichten."),
    (5.5, "Zunehmende Sichel", "Etwas Neues nimmt Form an."),
    (9.2, "Erstes Viertel", "Zeit zu handeln und dranzubleiben."),
    (12.9, "Zunehmender Mond", "Wachstum, Klärung, Ausrichtung."),
    (16.6, "Vollmond", "Höhepunkt: sehen, was gereift ist."),
    (20.3, "Abnehmender Mond", "Loslassen und dankbar sein."),
    (23.99, "Letztes Viertel", "Aufräumen und Klarheit schaffen."),
    (29.6, "Abnehmende Sichel", "Ruhe, Rückzug, Vorbereitung."),
]
_SYNODIC = 29.530588853

# Planeten fuer "Wo steht was" und die Winkel des Tages
_PLANETEN = [
    (swe.SUN, "Sonne", "Sun"), (swe.MOON, "Mond", "Moon"), (swe.MERCURY, "Merkur", "Mercury"),
    (swe.VENUS, "Venus", "Venus"), (swe.MARS, "Mars", "Mars"), (swe.JUPITER, "Jupiter", "Jupiter"),
    (swe.SATURN, "Saturn", "Saturn"), (swe.URANUS, "Uranus", "Uranus"), (swe.NEPTUNE, "Neptun", "Neptune"),
    (swe.PLUTO, "Pluto", "Pluto"),
]
# enge Orben (Dezember 2026): mit 8 Grad meldete der Himmel z. B. "Mars Konjunktion Jupiter" ueber zwei Zeichen hinweg
_ASPEKTE = [(0, "conjunction", 1.5), (60, "sextile", 1.5), (90, "square", 1.5), (120, "trine", 1.5), (180, "opposition", 1.5)]
_ORBIS_MOND = 4.0
_ASPEKT_KOERPER = {"Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn"}
# Herrscher je Zeichen (klassisch + modern), fuer "Herrscher rueckläufig"
_HERRSCHER = {"Ari": ["Mars"], "Tau": ["Venus"], "Gem": ["Mercury"], "Can": ["Moon"], "Leo": ["Sun"],
              "Vir": ["Mercury"], "Lib": ["Venus"], "Sco": ["Mars", "Pluto"], "Sag": ["Jupiter"],
              "Cap": ["Saturn"], "Aqu": ["Saturn", "Uranus"], "Pis": ["Jupiter", "Neptune"]}


def _planeten(jd: float) -> list[dict]:
    out = []
    for body, name, key in _PLANETEN:
        lon = _lon(jd, body)
        out.append({"planet": name, "key": key, "sign": _sign_key(lon), "sign_de": _sign_de(lon),
                    "degree": round(lon % 30, 1), "lon": round(lon, 2),
                    "retrograde": key not in ("Sun", "Moon") and _speed(jd, body) < 0})
    return out


def _aspekte(planeten: list[dict]) -> list[dict]:
    """Hauptwinkel zwischen den persoenlichen Planeten (und Jupiter/Saturn), engste zuerst."""
    p = [x for x in planeten if x["key"] in _ASPEKT_KOERPER]
    out = []
    for i in range(len(p)):
        for j in range(i + 1, len(p)):
            d = abs(p[i]["lon"] - p[j]["lon"]) % 360
            d = 360 - d if d > 180 else d
            for winkel, name, orb in _ASPEKTE:
                if "Moon" in (p[i]["key"], p[j]["key"]):
                    orb = _ORBIS_MOND
                if abs(d - winkel) <= orb:
                    out.append({"a": p[i]["key"], "b": p[j]["key"], "aspect": name, "orb": round(abs(d - winkel), 1)})
    return sorted(out, key=lambda x: x["orb"])


def _zeichen_heute(planeten: list[dict], neu: datetime, voll: datetime, now: datetime) -> list[dict]:
    """Wie stark jedes der 12 Zeichen heute angesprochen ist (Punkte + Gruende als Schluessel), staerkste zuerst.
    Gruende: moon_in / moon_opposite / moon_square / moon_trine, sun_in, <planet>_in (Merkur/Venus/Mars),
    ruler_retro:<planet>, new_moon_in / full_moon_in / full_moon_opposite (Neu-/Vollmond in 2 Tagen)."""
    pos = {x["key"]: x for x in planeten}
    idx = {k: i for i, k in enumerate(_SIGN_KEYS)}
    ergebnis = {k: {"sign": k, "sign_de": SIGNS_DE.get(k, k), "score": 0, "reasons": []} for k in _SIGN_KEYS}

    def plus(sign, punkte, grund):
        ergebnis[sign]["score"] += punkte
        ergebnis[sign]["reasons"].append(grund)

    m = idx[pos["Moon"]["sign"]]
    plus(_SIGN_KEYS[m], 5, "moon_in")
    plus(_SIGN_KEYS[(m + 6) % 12], 3, "moon_opposite")
    for d in (3, 9):
        plus(_SIGN_KEYS[(m + d) % 12], 2, "moon_square")
    for d in (4, 8):
        plus(_SIGN_KEYS[(m + d) % 12], 1, "moon_trine")
    plus(pos["Sun"]["sign"], 3, "sun_in")
    for k in ("Mercury", "Venus", "Mars"):
        plus(pos[k]["sign"], 2, f"{k.lower()}_in")
    for sign, herrscher in _HERRSCHER.items():
        for h in herrscher:
            if pos.get(h, {}).get("retrograde"):
                plus(sign, 2, f"ruler_retro:{h}")
    for wann, name in ((neu, "new_moon"), (voll, "full_moon")):
        if abs((wann - now).total_seconds()) <= 2 * 86400:
            jd = _jd(wann)
            s = idx[_sign_key(_lon(jd, swe.MOON))]
            plus(_SIGN_KEYS[s], 3, f"{name}_in")
            if name == "full_moon":
                plus(_SIGN_KEYS[(s + 6) % 12], 2, "full_moon_opposite")
    return sorted(ergebnis.values(), key=lambda x: (-x["score"], idx[x["sign"]]))

_cache_lock = threading.Lock()
_cache: dict[str, dict] = {}


def _jd(dt: datetime) -> float:
    dt = dt.astimezone(timezone.utc)
    return swe.julday(dt.year, dt.month, dt.day,
                      dt.hour + dt.minute / 60 + dt.second / 3600)


def _from_jd(jd: float) -> datetime:
    y, m, d, h = swe.revjul(jd)
    return datetime(y, m, d, tzinfo=timezone.utc) + timedelta(hours=h)


def _lon(jd: float, body: int) -> float:
    return swe.calc_ut(jd, body)[0][0]


def _speed(jd: float, body: int) -> float:
    return swe.calc_ut(jd, body)[0][3]


def _sign_key(lon: float) -> str:
    return _SIGN_KEYS[int(lon // 30) % 12]


def _sign_de(lon: float) -> str:
    key = _SIGN_KEYS[int(lon // 30) % 12]
    return SIGNS_DE.get(key, key)


def _elongation(jd: float) -> float:
    """Winkel Mond minus Sonne, 0..360 (0 = Neumond, 180 = Vollmond)."""
    return (_lon(jd, swe.MOON) - _lon(jd, swe.SUN)) % 360.0


def _next_lunation(jd_start: float, target: float) -> datetime:
    """Naechster Zeitpunkt, an dem die Elongation `target` (0 oder 180) erreicht."""
    def diff(jd):
        # vorzeichenbehafteter Abstand zur Zielelongation, -180..180
        return (_elongation(jd) - target + 180.0) % 360.0 - 180.0

    step = 0.25  # 6 Stunden
    jd = jd_start
    prev = diff(jd)
    for _ in range(int(32 / step)):
        nxt_jd = jd + step
        cur = diff(nxt_jd)
        if prev < 0 <= cur:  # Vorzeichenwechsel -> Ereignis im Intervall
            lo, hi = jd, nxt_jd
            for _ in range(30):  # Bisektion auf Sekunden genau
                mid = (lo + hi) / 2
                if diff(mid) < 0:
                    lo = mid
                else:
                    hi = mid
            return _from_jd(hi)
        jd, prev = nxt_jd, cur
    return _from_jd(jd_start + _SYNODIC)


def _station(jd_start: float, body: int, want_direct: bool, max_days: int) -> Optional[datetime]:
    """Naechster Tag, an dem der Planet die Richtung wechselt (Tagesgenauigkeit)."""
    for day in range(1, max_days + 1):
        speed = _speed(jd_start + day, body)
        if (speed >= 0) == want_direct:
            return _from_jd(jd_start + day)
    return None


def _ereignisse(tag) -> dict | None:
    try:
        return himmelsereignisse.ereignisse(tag)
    except Exception as e:  # noqa: BLE001 -- der Himmel fuer die App soll daran nie scheitern
        print(f"[Himmel] Ereignisse nicht berechnet: {type(e).__name__}: {e}", flush=True)
        return None


def _compute(now: datetime, tag=None) -> dict:
    jd = _jd(now)
    sun = _lon(jd, swe.SUN)
    moon = _lon(jd, swe.MOON)
    elong = (moon - sun) % 360.0
    age = elong / 360.0 * _SYNODIC
    illum = round((1 - math.cos(math.radians(elong))) / 2 * 100)
    phase_name, phase_text = _PHASES[-1][1], _PHASES[-1][2]
    phase_index = len(_PHASES) - 1
    for idx, (limit, name, text) in enumerate(_PHASES):
        if age < limit:
            phase_name, phase_text = name, text
            phase_index = idx
            break

    retrograde = []
    upcoming = []
    for body, name, key in _RETRO_PLANETS:
        if _speed(jd, body) < 0:
            until = _station(jd, body, want_direct=True, max_days=220)
            retrograde.append({
                "planet": name,
                "key": key,
                "until": until.date().isoformat() if until else None,
            })
        else:
            starts = _station(jd, body, want_direct=False, max_days=14)
            if starts:
                upcoming.append({"planet": name, "key": key, "from": starts.date().isoformat()})

    new_moon = _next_lunation(jd, 0.0)
    full_moon = _next_lunation(jd, 180.0)
    # gerade vergangener Neu-/Vollmond zaehlt auch (z. B. gestern Abend)
    letzter_neu = _next_lunation(jd - 3, 0.0)
    letzter_voll = _next_lunation(jd - 3, 180.0)
    planeten = _planeten(jd)

    return {
        "at_utc": now.astimezone(timezone.utc).isoformat(timespec="minutes"),
        "moon": {
            "phase": phase_name,
            "phase_index": phase_index,
            "phase_text": phase_text,
            "illumination": illum,
            "sign_de": _sign_de(moon),
            "sign": _sign_key(moon),
        },
        "sun": {"sign_de": _sign_de(sun), "sign": _sign_key(sun)},
        "retrograde": retrograde,
        "retrograde_soon": upcoming,
        "next_new_moon": new_moon.isoformat(timespec="minutes"),
        "next_full_moon": full_moon.isoformat(timespec="minutes"),
        "planets": [{k: v for k, v in x.items() if k != "lon"} for x in planeten],
        "aspects": _aspekte(planeten)[:8],
        # genaue Ereignisse mit Uhrzeit (Ortszeit Budapest) fuer den Content-Agenten
        "ereignisse": _ereignisse(tag or now.astimezone(himmelsereignisse.ORT).date()),
        "signs_today": _zeichen_heute(planeten, min(new_moon, letzter_neu, key=lambda d: abs((d - now).total_seconds())),
                                      min(full_moon, letzter_voll, key=lambda d: abs((d - now).total_seconds())), now),
    }


_tage_cache: dict[str, dict] = {}


def sky_for_day(tag) -> dict:
    """Himmel fuer einen bestimmten Tag (z. B. zum Vorplanen), Stand 06:00 UTC = 7/8 Uhr Wien.
    Eigener kleiner Cache, damit der Stunden-Cache von heute erhalten bleibt."""
    try:
        key = tag.isoformat()
        with _cache_lock:
            if key in _tage_cache:
                return {"ok": True, "data": _tage_cache[key]}
        data = _compute(datetime(tag.year, tag.month, tag.day, 6, 0, tzinfo=timezone.utc), tag)
        with _cache_lock:
            if len(_tage_cache) >= 120:
                _tage_cache.clear()
            _tage_cache[key] = data
        return {"ok": True, "data": data}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def sky_today(now: Optional[datetime] = None) -> dict:
    """Himmel heute, pro Stunde gecacht."""
    try:
        now = now or datetime.now(timezone.utc)
        key = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H")
        with _cache_lock:
            if key in _cache:
                return {"ok": True, "data": _cache[key]}
        data = _compute(now)
        with _cache_lock:
            _cache.clear()
            _cache[key] = data
        return {"ok": True, "data": data}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
