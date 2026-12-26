"""
zeitraum.py -- der echte Himmel der naechsten 7 bzw. 30 Tage fuer eine Person (Wochen- und Monatshoroskop, Chat).

Grund (26.12.2026): Woche und Monat beruhten nur auf dem Himmel im Moment des Aufrufs; was "am Wochenende" oder
"Ende des Monats" kommt, war geraten. Hier ist jeder Tag gerechnet (Swiss Ephemeris, Ortszeit Wien/Budapest):
  - Transite, die im Zeitraum exakt werden (mit Datum), und langsame, die ihn begleiten
  - Neu-/Vollmond und Viertel, Zeichenwechsel, Stationen, rueckwaertslaufende Planeten
  - fuer die Woche: in welchem Zeichen der Mond an welchem Tag steht
Ohne Geburtszeit fehlen Achsen und Haeuser, und der Geburtsmond (bis zu 7 Grad unsicher) bekommt keine Daten.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import himmelsereignisse as he
import jahr
import namen

TAGE = {"weekly": 7, "monthly": 30}
SCHNELL = {"weekly": ["Sun", "Mercury", "Venus", "Mars"], "monthly": ["Sun", "Venus", "Mars"]}
HOECHSTENS = {"weekly": 9, "monthly": 14}
_KOERPER = dict(he.KOERPER)
_PHASE = {"new_moon": "new moon", "first_quarter": "first quarter moon", "full_moon": "full moon",
          "last_quarter": "last quarter moon"}
_RANG = {"sun": 0, "moon": 0, "ascendant": 0, "venus": 1, "mars": 1, "mercury": 1, "medium_coeli": 1,
         "descendant": 1, "imum_coeli": 1}


def _start(tag: date) -> float:
    return he._jd(datetime.combine(tag, time(0), he.ORT))


def _tag(jd: float) -> date:
    return he._dt(jd).date()


def punkte(natal: dict) -> dict[str, float]:
    p = jahr.natal_punkte(natal)
    if not (natal.get("meta") or {}).get("time_known", True):
        p.pop("moon", None)
    return p


def _transite(p: dict, von: date, tage: int, schnell: list[str]) -> list[dict]:
    a, e = _start(von), _start(von + timedelta(days=tage))
    out = []
    for pl in schnell + jahr.LANGSAM:
        body = _KOERPER[pl]
        for ziel, nl in p.items():
            for winkel, art in jahr.ASPEKTE.items():
                if not jahr._zaehlt(ziel, art):
                    continue
                treffer, nah = [], None
                for w in {winkel, -winkel}:
                    f = lambda jd, w=w: he._wink(he._lon(jd, body) - nl - w)   # noqa: E731
                    treffer += he._suche(f, a, e, 0.5)
                    if pl in jahr.LANGSAM:
                        o1, o2 = abs(f(a)), abs(f(e))
                        if min(o1, o2) <= jahr.ORBIS[pl] and (nah is None or min(o1, o2) < min(nah)):
                            nah = (o1, o2)
                if treffer:
                    out.append({"planet": pl, "aspekt": art, "ziel": ziel, "tage": sorted({_tag(x) for x in treffer}),
                                "orb": 0.0, "lage": "exakt"})
                elif nah:
                    out.append({"planet": pl, "aspekt": art, "ziel": ziel, "tage": [], "orb": round(min(nah), 2),
                                "lage": "staerker" if nah[1] < nah[0] else "schwaecher"})
    return out


def berechne(natal: dict, von: date, tage: int, zeitraum: str = "weekly") -> dict:
    """Alle Himmelsdaten des Zeitraums [von, von + tage)."""
    p = punkte(natal)
    bis = von + timedelta(days=tage - 1)
    im = lambda iso: von.isoformat() <= iso[:10] <= bis.isoformat()   # noqa: E731
    alle = _transite(p, von, tage, SCHNELL[zeitraum])
    # Auswahl nach Gewicht (langsam vor schnell, persoenliche Punkte zuerst), Ausgabe nach Datum
    alle.sort(key=lambda t: (0 if t["planet"] in jahr.LANGSAM else 1, _RANG.get(t["ziel"], 2), t["orb"]))
    transite = alle[:HOECHSTENS[zeitraum]]
    transite.sort(key=lambda t: (t["tage"][0] if t["tage"] else date.min, t["orb"]))

    phasen = []
    for ph in he.phasen(von, tage):
        if not im(ph["exakt"]):
            continue
        lon = he._lon(he._jd(datetime.fromisoformat(ph["exakt"])), _KOERPER["Moon"])
        nah = [z for z, nl in p.items() if abs(he._wink(lon - nl)) <= 3] if ph["phase"] in ("new_moon", "full_moon") else []
        phasen.append({**ph, "haus": jahr.haus_von(lon, natal), "beruehrt": nah})

    a = _start(von)
    return {
        "von": von, "bis": bis, "zeitraum": zeitraum, "zeit_bekannt": (natal.get("meta") or {}).get("time_known", True),
        "transite": transite, "phasen": phasen,
        "wechsel": [w for w in he.ingress(von, tage, mond_tage=0) if im(w["exakt"])],
        "stationen": [s for s in he.stationen(von, tage) if im(s["exakt"])],
        "rueck": [pl for pl in jahr.RUECKLAEUFIG if he._speed(a, _KOERPER[pl]) < 0],
        "mond": _mond_tage(von, tage) if tage <= 10 else [],
    }


def _mond_tage(von: date, tage: int) -> list[dict]:
    """Mondzeichen je Tag; bei einem Wechsel am Tag zusaetzlich das neue Zeichen mit Uhrzeit."""
    wechsel = {w["exakt"][:10]: w for w in he.ingress(von, 0, mond_tage=tage) if w["planet"] == "Moon"}
    out = []
    for i in range(tage):
        d = von + timedelta(days=i)
        w = wechsel.get(d.isoformat())
        out.append({"tag": d, "zeichen": he.ZEICHEN[int(he._lon(_start(d), _KOERPER["Moon"]) // 30) % 12],
                    "dann": w["zeichen"] if w else None, "um": w["exakt"][11:16] if w else None})
    return out


def _d(d: date) -> str:
    return f"{d:%a} {d.isoformat()}"


def als_text(natal: dict, f: dict, lang: str) -> str:
    """Datenblock fuer Claude: Beschriftung englisch, Namen in der Zielsprache."""
    pl = lambda k: namen.planet(k, lang)      # noqa: E731
    z = lambda k: namen.zeichen(k, lang)      # noqa: E731
    b3 = natal["big_three"]
    zeit = f["zeit_bekannt"]
    zeilen = [f"PERIOD: {_d(f['von'])} to {_d(f['bis'])}. Everything below is computed for these days – the ONLY facts you may use.",
              f"Birth chart: {pl('Sun')} in {z(b3['sun']['sign'])}, {pl('Moon')} in {z(b3['moon']['sign'])}"
              + (f", {pl('Ascendant')} in {z(b3['ascendant']['sign'])}." if zeit
                 else ". Birth time unknown: never mention an ascendant, houses or the MC.")]
    zeilen.append("\nTRANSITS to the birth chart, in order of date:")
    for t in f["transite"]:
        wann = (" and ".join(_d(x) for x in t["tage"]) + " (exact)" if t["lage"] == "exakt"
                else "whole period, " + ("getting stronger" if t["lage"] == "staerker" else "fading"))
        zeilen.append(f"- {wann}: {pl(t['planet'])} {jahr._WIE[t['aspekt']]} the {jahr._ziel(t['ziel'], lang)}")
    if not f["transite"]:
        zeilen.append("- (none – a calm period without big themes)")
    if f["phasen"]:
        zeilen.append("\nMOON PHASES:")
        for p in f["phasen"]:
            zeilen.append(f"- {_d(date.fromisoformat(p['exakt'][:10]))}: {_PHASE[p['phase']]} in {z(p['zeichen'])}"
                          + (f", in the area of {jahr.HAUS[p['haus']]}" if p["haus"] and p["phase"] in ("new_moon", "full_moon") else "")
                          + "".join(f"; touches the {jahr._ziel(x, lang)}" for x in p["beruehrt"]))
    if f["mond"]:
        zeilen.append("\nMOON SIGN DAY BY DAY:")
        for m in f["mond"]:
            zeilen.append(f"- {_d(m['tag'])}: {z(m['zeichen'])}" + (f", from {m['um']} {z(m['dann'])}" if m["dann"] else ""))
    if f["wechsel"] or f["stationen"] or f["rueck"]:
        zeilen.append("\nOTHER SKY EVENTS:")
        for w in f["wechsel"]:
            zeilen.append(f"- {_d(date.fromisoformat(w['exakt'][:10]))}: {pl(w['planet'])} enters {z(w['zeichen'])}")
        for s in f["stationen"]:
            zeilen.append(f"- {_d(date.fromisoformat(s['exakt'][:10]))}: {pl(s['planet'])} "
                          + ("moves forward again" if s["art"] == "direkt" else "starts moving backwards (retrograde)"))
        if f["rueck"]:
            zeilen.append("- moving backwards (retrograde) at the start of the period: " + ", ".join(pl(x) for x in f["rueck"]))
    return "\n".join(zeilen)
