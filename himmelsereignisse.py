"""
himmelsereignisse.py -- genaue Himmelsereignisse eines Tages fuer den Content-Agenten (Dezember 2026).

Grund: Der Agent bekam Aspekte mit weitem Orbis (bis 8 Grad) und ohne Uhrzeit -- die KI schrieb daraus z. B.
"Mars és Jupiter összefog", obwohl die beiden in verschiedenen Zeichen standen. Hier gibt es nur noch enge,
exakt berechnete Ereignisse mit Uhrzeit (Ortszeit Wien/Budapest, beide Europe/... mit gleicher Zeit):

  - aspekte:      Winkel zwischen Planeten (Orbis 1,5 Grad), mit exakter Uhrzeit (im Fenster +-3 Tage)
  - mond_aspekte: Winkel des Mondes zu den Planeten, die am Tag exakt werden (Orbis 4 Grad)
  - phasen:       Neumond, erstes Viertel, Vollmond, letztes Viertel in den naechsten 14 Tagen (+ gestern)
  - ingress:      Zeichenwechsel der Planeten in den naechsten 14 Tagen, des Mondes in den naechsten 2 Tagen
  - stationen:    Planeten, die in den naechsten 30 Tagen rueck- oder direktlaeufig werden

Reine Swiss Ephemeris, kein Claude-Aufruf.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import swisseph as swe

ORT = ZoneInfo("Europe/Budapest")
ZEICHEN = ["Ari", "Tau", "Gem", "Can", "Leo", "Vir", "Lib", "Sco", "Sag", "Cap", "Aqu", "Pis"]
KOERPER = [("Sun", swe.SUN), ("Moon", swe.MOON), ("Mercury", swe.MERCURY), ("Venus", swe.VENUS), ("Mars", swe.MARS),
           ("Jupiter", swe.JUPITER), ("Saturn", swe.SATURN), ("Uranus", swe.URANUS), ("Neptune", swe.NEPTUNE),
           ("Pluto", swe.PLUTO)]
ASPEKTE = {0: "conjunction", 60: "sextile", 90: "square", 120: "trine", 180: "opposition"}
ORBIS = 1.5
ORBIS_MOND = 4.0
LANGSAM = {"Uranus", "Neptune", "Pluto"}
PHASEN = {0: "new_moon", 90: "first_quarter", 180: "full_moon", 270: "last_quarter"}


def _jd(dt: datetime) -> float:
    u = dt.astimezone(timezone.utc)
    return swe.julday(u.year, u.month, u.day, u.hour + u.minute / 60 + u.second / 3600)


def _dt(jd: float) -> datetime:
    y, m, d, h = swe.revjul(jd)
    return (datetime(y, m, d, tzinfo=timezone.utc) + timedelta(hours=h)).astimezone(ORT)


def _lon(jd: float, body: int) -> float:
    return swe.calc_ut(jd, body)[0][0]


def _speed(jd: float, body: int) -> float:
    return swe.calc_ut(jd, body)[0][3]


def _wink(x: float) -> float:
    """auf -180..180"""
    return (x + 180.0) % 360.0 - 180.0


def _nullstelle(f, a: float, b: float, n: int = 40) -> float:
    fa = f(a)
    for _ in range(n):
        m = (a + b) / 2
        fm = f(m)
        if (fa < 0) == (fm < 0):
            a, fa = m, fm
        else:
            b = m
    return (a + b) / 2


def _suche(f, start: float, ende: float, schritt: float) -> list[float]:
    """Alle Nullstellen (Vorzeichenwechsel ohne Sprung) von f in [start, ende)."""
    out, t, ft = [], start, f(start)
    while t < ende:
        t2 = min(t + schritt, ende)
        f2 = f(t2)
        if (ft < 0) != (f2 < 0) and abs(ft - f2) < 90:     # kein Sprung ueber +-180
            out.append(_nullstelle(f, t, t2))
        t, ft = t2, f2
    return out


def _zeit(jd: float) -> str:
    return _dt(jd).isoformat(timespec="minutes")


def aspekte(tag: date) -> list[dict]:
    """Winkel zwischen den Planeten (ohne Mond), die am Tag im Orbis 1,5 Grad stehen, mit exakter Uhrzeit."""
    mittag = _jd(datetime.combine(tag, time(12), ORT))
    out = []
    koerper = [k for k in KOERPER if k[0] != "Moon"]
    for i in range(len(koerper)):
        for j in range(i + 1, len(koerper)):
            (na, ba), (nb, bb) = koerper[i], koerper[j]
            if na in LANGSAM and nb in LANGSAM:          # Uranus/Neptun/Pluto untereinander: Generationen-Winkel
                continue
            diff = _wink(_lon(mittag, ba) - _lon(mittag, bb))
            for winkel, name in ASPEKTE.items():
                for w in {winkel, -winkel}:
                    orb = abs(_wink(diff - w))
                    if orb > ORBIS:
                        continue
                    f = lambda jd, w=w: _wink(_wink(_lon(jd, ba) - _lon(jd, bb)) - w)   # noqa: E731
                    exakt = [x for x in _suche(f, mittag - 4, mittag + 4, 0.25)]
                    nah = min(exakt, key=lambda x: abs(x - mittag)) if exakt else None
                    out.append({"a": na, "b": nb, "aspect": name, "orb": round(orb, 2),
                                "exakt": _zeit(nah) if nah else None})
                    break
    return sorted(out, key=lambda x: x["orb"])


def mond_aspekte(tag: date) -> list[dict]:
    """Winkel des Mondes zu Sonne und Planeten, die am Tag (00-24 Uhr Ortszeit) exakt werden."""
    von = _jd(datetime.combine(tag, time(0), ORT))
    bis = von + 1
    out = []
    for nb, bb in KOERPER:
        if nb == "Moon":
            continue
        for winkel, name in ASPEKTE.items():
            for w in {winkel, -winkel}:
                f = lambda jd, w=w: _wink(_wink(_lon(jd, swe.MOON) - _lon(jd, bb)) - w)   # noqa: E731
                for x in _suche(f, von, bis, 1 / 24):
                    out.append({"a": "Moon", "b": nb, "aspect": name, "exakt": _zeit(x)})
    return sorted(out, key=lambda x: x["exakt"])


def phasen(tag: date, tage: int = 16) -> list[dict]:
    von = _jd(datetime.combine(tag - timedelta(days=1), time(0), ORT))
    out = []
    for winkel, name in PHASEN.items():
        f = lambda jd, w=winkel: _wink((_lon(jd, swe.MOON) - _lon(jd, swe.SUN)) - w)   # noqa: E731
        for x in _suche(f, von, von + tage + 2, 0.25):
            sonne, mond = _lon(x, swe.SUN), _lon(x, swe.MOON)
            out.append({"phase": name, "exakt": _zeit(x), "zeichen": ZEICHEN[int(mond // 30) % 12],
                        "sonne": ZEICHEN[int(sonne // 30) % 12]})
    return sorted(out, key=lambda x: x["exakt"])


def ingress(tag: date, tage: int = 14, mond_tage: int = 2) -> list[dict]:
    von = _jd(datetime.combine(tag, time(0), ORT))
    out = []
    for name, body in KOERPER:
        dauer = mond_tage if name == "Moon" else tage
        schritt = 1 / 24 if name == "Moon" else 0.25
        t, z = von, int(_lon(von, body) // 30)
        while t < von + dauer:
            t2 = t + schritt
            z2 = int(_lon(t2, body) // 30)
            if z2 != z:
                grenze = max(z, z2) * 30 % 360 if abs(z2 - z) == 1 else 0.0
                x = _nullstelle(lambda jd: _wink(_lon(jd, body) - grenze), t, t2)
                out.append({"planet": name, "zeichen": ZEICHEN[z2 % 12], "vorher": ZEICHEN[z % 12],
                            "rueck": _speed(x, body) < 0, "exakt": _zeit(x)})
            t, z = t2, z2
    return sorted(out, key=lambda x: x["exakt"])


def stationen(tag: date, tage: int = 30) -> list[dict]:
    von = _jd(datetime.combine(tag, time(0), ORT))
    out = []
    for name, body in KOERPER:
        if name in ("Sun", "Moon"):
            continue
        for x in _suche(lambda jd: _speed(jd, body), von, von + tage, 0.5):
            lon = _lon(x, body)
            out.append({"planet": name, "art": "direkt" if _speed(x + 1, body) > 0 else "rueck",
                        "zeichen": ZEICHEN[int(lon // 30) % 12], "grad": round(lon % 30, 1), "exakt": _zeit(x)})
    return sorted(out, key=lambda x: x["exakt"])


def ereignisse(tag: date) -> dict:
    return {"tag": tag.isoformat(), "zeitzone": "Europe/Budapest", "aspekte": aspekte(tag),
            "mond_aspekte": mond_aspekte(tag), "phasen": phasen(tag), "ingress": ingress(tag),
            "stationen": stationen(tag)}
