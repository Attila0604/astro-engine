"""
jahr.py -- der Himmel eines ganzen Jahres fuer eine Person (Jahreshoroskop, Wunsch Attila 28.11.2026).

Alles hier ist gerechnet, nichts geraten (Swiss Ephemeris ueber pyswisseph, das kerykeion mitbringt):
  - Transite der langsamen Planeten (Jupiter, Saturn, Uranus, Neptun, Pluto) zum Geburtshoroskop,
    mit Zeitraum und genauestem Tag
  - Zeichenwechsel von Jupiter und Saturn, Haus des Jupiters/Saturns (nur mit Geburtszeit)
  - rueckwaertse Phasen (Merkur, Venus, Mars, Jupiter, Saturn)
  - Neu- und Vollmonde, Finsternisse; was davon einen persoenlichen Punkt beruehrt
  - Venus und Mars je Monat (Zeichen)
Daraus entsteht ein Text fuer Claude (jahres_text), in dem die Namen schon in der Zielsprache stehen.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import swisseph as swe

import namen

ZEICHEN = ["Ari", "Tau", "Gem", "Can", "Leo", "Vir", "Lib", "Sco", "Sag", "Cap", "Aqu", "Pis"]
PLANETEN = {"Sun": swe.SUN, "Moon": swe.MOON, "Mercury": swe.MERCURY, "Venus": swe.VENUS, "Mars": swe.MARS,
            "Jupiter": swe.JUPITER, "Saturn": swe.SATURN, "Uranus": swe.URANUS, "Neptune": swe.NEPTUNE,
            "Pluto": swe.PLUTO}
LANGSAM = ["Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"]
# Orbis je transitierendem Planeten (Grad): eng genug, dass es wirklich "dran" ist
ORBIS = {"Jupiter": 1.5, "Saturn": 1.5, "Uranus": 1.0, "Neptune": 1.0, "Pluto": 1.0}
ASPEKTE = {0: "conjunction", 60: "sextile", 90: "square", 120: "trine", 180: "opposition"}
NATAL_ZIELE = ["sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "pluto",
               "ascendant", "medium_coeli"]
ACHSEN = ("ascendant", "medium_coeli", "descendant", "imum_coeli")
RUECKLAEUFIG = ["Mercury", "Venus", "Mars", "Jupiter", "Saturn"]


def _flags() -> int:
    return swe.FLG_SWIEPH | swe.FLG_SPEED


def _jd(d: date, stunde: float = 12.0) -> float:
    return swe.julday(d.year, d.month, d.day, stunde)


def _datum(jd: float) -> date:
    y, m, d, _ = swe.revjul(jd)
    return date(y, m, d)


def laenge(jd: float, planet: str) -> tuple[float, float]:
    """(ekliptikale Laenge, Geschwindigkeit Grad/Tag)."""
    werte, _ = swe.calc_ut(jd, PLANETEN[planet], _flags())
    return werte[0] % 360, werte[3]


def zeichen_von(lon: float) -> str:
    return ZEICHEN[int(lon // 30) % 12]


def _abstand(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def _tage(jahr: int) -> list[date]:
    d, ende, out = date(jahr, 1, 1), date(jahr, 12, 31), []
    while d <= ende:
        out.append(d)
        d += timedelta(days=1)
    return out


def natal_punkte(natal: dict) -> dict[str, float]:
    """Schluessel (sun, moon, ..., ascendant) -> Laenge. Ohne Geburtszeit keine Achsen."""
    zeit = (natal.get("meta") or {}).get("time_known", True)
    out = {}
    for p in natal.get("points") or []:
        key = str(p.get("name") or "").lower()
        if key in NATAL_ZIELE and (zeit or key not in ("ascendant", "medium_coeli")):
            out[key] = float(p["abs_pos"])
    if zeit:
        b3 = (natal.get("big_three") or {}).get("ascendant")
        if b3 and "ascendant" not in out:
            out["ascendant"] = float(b3["abs_pos"])
        if "ascendant" in out:
            out["descendant"] = (out["ascendant"] + 180) % 360      # Partnerschaft
        if "medium_coeli" in out:
            out["imum_coeli"] = (out["medium_coeli"] + 180) % 360   # Zuhause, Familie, Wurzeln
    return out


def _zaehlt(ziel: str, art: str) -> bool:
    """Achsen: Opposition zu AC/MC ist die Begegnung mit DC/IC (wird dort gezaehlt); DC/IC nur als Begegnung."""
    if ziel in ("descendant", "imum_coeli"):
        return art == "conjunction"
    if ziel in ("ascendant", "medium_coeli"):
        return art != "opposition"
    return True


def transite(jahr: int, punkte: dict[str, float]) -> list[dict]:
    """Zeitraeume, in denen ein langsamer Planet einen Geburtspunkt eng beruehrt."""
    tage = _tage(jahr)
    out = []
    for pl in LANGSAM:
        lons = [laenge(_jd(d), pl)[0] for d in tage]
        for ziel, nl in punkte.items():
            for winkel, art in ASPEKTE.items():
                if not _zaehlt(ziel, art):
                    continue
                lauf = None
                for d, lon in zip(tage, lons):
                    orb = abs(_abstand(lon, nl) - winkel)
                    if orb <= ORBIS[pl]:
                        if lauf is None:
                            lauf = {"planet": pl, "aspekt": art, "ziel": ziel, "von": d, "bis": d, "exakt": d, "orb": orb}
                        else:
                            lauf["bis"] = d
                            if orb < lauf["orb"]:
                                lauf["exakt"], lauf["orb"] = d, orb
                    elif lauf is not None:
                        out.append(lauf)
                        lauf = None
                if lauf is not None:
                    out.append(lauf)
    out.sort(key=lambda t: t["von"])
    return out


def rueckwaerts(jahr: int) -> list[dict]:
    tage = _tage(jahr)
    out = []
    for pl in RUECKLAEUFIG:
        lauf = None
        for d in tage:
            lon, v = laenge(_jd(d), pl)
            if v < 0:
                if lauf is None:
                    lauf = {"planet": pl, "von": d, "bis": d, "zeichen": zeichen_von(lon)}
                lauf["bis"] = d
            elif lauf is not None:
                out.append(lauf)
                lauf = None
        if lauf is not None:
            out.append(lauf)
    out.sort(key=lambda r: r["von"])
    return out


def zeichenwechsel(jahr: int, planeten=("Jupiter", "Saturn", "Uranus", "Neptune")) -> list[dict]:
    tage = _tage(jahr)
    out = []
    for pl in planeten:
        vorher = zeichen_von(laenge(_jd(tage[0] - timedelta(days=1)), pl)[0])
        for d in tage:
            z = zeichen_von(laenge(_jd(d), pl)[0])
            if z != vorher:
                out.append({"planet": pl, "datum": d, "zeichen": z})
                vorher = z
    out.sort(key=lambda w: w["datum"])
    return out


def _sonne_mond(jd: float) -> float:
    return (laenge(jd, "Moon")[0] - laenge(jd, "Sun")[0]) % 360


def mondphasen(jahr: int) -> list[dict]:
    """Neu- und Vollmonde (auf die Stunde genau, Datum in UTC)."""
    out = []
    jd, ende = _jd(date(jahr, 1, 1), 0), _jd(date(jahr + 1, 1, 1), 0)
    schritt = 0.25
    vorher = _sonne_mond(jd)
    while jd < ende:
        jetzt = _sonne_mond(jd + schritt)
        for ziel, art in ((0.0, "neu"), (180.0, "voll")):
            a, b = (vorher - ziel) % 360, (jetzt - ziel) % 360
            if a > 300 and b < 60:                      # Uebergang ueber das Ziel
                lo, hi = jd, jd + schritt
                for _ in range(30):
                    mid = (lo + hi) / 2
                    if (_sonne_mond(mid) - ziel) % 360 > 180:
                        lo = mid
                    else:
                        hi = mid
                lon = laenge(hi, "Moon")[0]
                out.append({"art": art, "datum": _datum(hi), "jd": hi, "laenge": lon, "zeichen": zeichen_von(lon)})
        vorher = jetzt
        jd += schritt
    return out


def finsternisse(jahr: int) -> list[dict]:
    out = []
    start, ende = _jd(date(jahr, 1, 1), 0), _jd(date(jahr + 1, 1, 1), 0)
    jd = start
    while True:
        ret, tret = swe.sol_eclipse_when_glob(jd, swe.FLG_SWIEPH, 0)
        if tret[0] >= ende:
            break
        art = ("total" if ret & swe.ECL_TOTAL else "ringfoermig" if ret & swe.ECL_ANNULAR
               else "hybrid" if ret & swe.ECL_ANNULAR_TOTAL else "partiell")
        lon = laenge(tret[0], "Sun")[0]
        out.append({"art": "sonne", "typ": art, "datum": _datum(tret[0]), "laenge": lon, "zeichen": zeichen_von(lon)})
        jd = tret[0] + 20
    jd = start
    while True:
        ret, tret = swe.lun_eclipse_when(jd, swe.FLG_SWIEPH, 0)
        if tret[0] >= ende:
            break
        art = "total" if ret & swe.ECL_TOTAL else "partiell" if ret & swe.ECL_PARTIAL else "halbschatten"
        lon = laenge(tret[0], "Moon")[0]
        out.append({"art": "mond", "typ": art, "datum": _datum(tret[0]), "laenge": lon, "zeichen": zeichen_von(lon)})
        jd = tret[0] + 20
    out.sort(key=lambda f: f["datum"])
    return out


def haus_von(lon: float, natal: dict) -> int | None:
    """Placidus-Haus einer Laenge (nur mit Geburtszeit)."""
    if not (natal.get("meta") or {}).get("time_known", True):
        return None
    spitzen = [float(h["cusp_abs_pos"]) for h in natal.get("houses") or []]
    if len(spitzen) != 12:
        return None
    for i in range(12):
        a, b = spitzen[i], spitzen[(i + 1) % 12]
        if (lon - a) % 360 < (b - a) % 360:
            return i + 1
    return None


PERSOENLICH = ("sun", "moon", "mercury", "venus", "mars")
_GEWICHT = {"Saturn": 3, "Pluto": 3, "Neptune": 2, "Uranus": 2}


def harte_phasen(fakten: dict) -> list[dict]:
    """Harte persoenliche Phasen nach Staerke: Saturn/Pluto vor Neptun/Uranus, Begegnung auf Sonne/Mond/Merkur/Venus/Mars
    zaehlt so hart wie Quadrat/Opposition, Sonne und Mond zuerst."""
    out = []
    for t in fakten["transite"]:
        if t["planet"] not in _GEWICHT or t["ziel"] == t["planet"].lower():
            continue
        hart = t["aspekt"] in ("square", "opposition") or (t["aspekt"] == "conjunction" and t["ziel"] in PERSOENLICH)
        if not hart or t["ziel"] not in PERSOENLICH + ("jupiter", "ascendant", "medium_coeli", "imum_coeli", "descendant"):
            continue
        gewicht = _GEWICHT[t["planet"]] + (2 if t["ziel"] in ("sun", "moon") else 1 if t["ziel"] in PERSOENLICH else 0) \
            + (1 if t["aspekt"] == "conjunction" else 0)
        out.append({**t, "gewicht": gewicht})
    out.sort(key=lambda t: (-t["gewicht"], t["von"]))
    return out


def _rand(t: dict, jahr: int) -> str:
    """Ein Transit, der am Jahresrand abgeschnitten ist, ist dort noch nicht (oder nicht mehr) exakt."""
    if t["exakt"] == date(jahr, 12, 31) and t["bis"] == date(jahr, 12, 31):
        return " (still approaching at year end – exact only next year: say 'comes closer', not 'reaches')"
    if t["exakt"] == date(jahr, 1, 1) and t["von"] == date(jahr, 1, 1):
        return " (already separating – it was exact in the previous year)"
    return ""


def _min_abstand(planet: str, ziel: float, winkel: float, von: date, bis: date) -> float:
    d, best = von, 999.0
    while d <= bis:
        best = min(best, abs(_abstand(laenge(_jd(d), planet)[0], ziel) - winkel))
        d += timedelta(days=5)
    return best


def lebensphase(natal: dict, jahr: int) -> list[str]:
    """Lebensphasen nur aus Alter UND echter Stellung (Gutachten 29.11.: 'Lebensmitte mit 31?')."""
    try:
        geburt = int(str((natal.get("meta") or {}).get("local_datetime") or "")[:4])
    except ValueError:
        return []
    alter = jahr - geburt
    nat = {str(p.get("name")): float(p["abs_pos"]) for p in natal.get("points") or []}
    jan, dez = date(jahr, 1, 1), date(jahr, 12, 31)
    vorjahr = date(jahr - 1, 1, 1)
    out = [f"Age in {jahr}: {alter}."]
    if "Saturn" in nat:
        jetzt = _min_abstand("Saturn", nat["Saturn"], 0, jan, dez)
        vorher = _min_abstand("Saturn", nat["Saturn"], 0, vorjahr, jan - timedelta(days=1))
        if jetzt <= 6:
            out.append(f"Saturn return this year (age {alter}): growing fully into adult life / a new stage of maturity.")
        elif vorher <= 6:
            out.append(f"The Saturn return happened last year: {jahr} is the first year after it – building on new, more "
                       "mature foundations.")
    if "Uranus" in nat:
        if 38 <= alter <= 44 and _min_abstand("Uranus", nat["Uranus"], 180, jan, dez) <= 5:
            out.append("Uranus opposite its birth position: the classic midlife awakening (around 40–42).")
        if alter in range(19, 23) or alter in range(60, 65):
            if _min_abstand("Uranus", nat["Uranus"], 90, jan, dez) <= 5:
                out.append("Uranus square its birth position: a phase of breaking free and becoming independent.")
        if alter in range(26, 31) or alter in range(54, 59):
            if _min_abstand("Uranus", nat["Uranus"], 120, jan, dez) <= 5:
                out.append("Uranus trine its birth position: a light phase of freedom and doing things your own way – "
                           "NOT a midlife turning point.")
    if 35 <= alter <= 50:
        for pl in ("Neptune", "Pluto"):
            if pl in nat and _min_abstand(pl, nat[pl], 90, jan, dez) <= 3:
                out.append(f"{pl} square its birth position: part of the midlife transition (around 36–45): old roles "
                           "and dreams are re-examined.")
    if "Jupiter" in nat and _min_abstand("Jupiter", nat["Jupiter"], 0, jan, dez) <= 5:
        out.append("Jupiter return (every 12 years): the start of a new growth cycle.")
    return out


def begrenze_werte(inhalt: dict, fakten: dict, max_drei: int = 4) -> dict:
    """Punkte ehrlich halten: Monate mit harten Transiten bekommen in der betroffenen Rubrik hoechstens 2,
    und je Rubrik gibt es hoechstens max_drei Monate mit 3 Punkten (die mit den wenigsten harten Einfluessen)."""
    harte = harte_phasen(fakten)
    jahr = fakten["jahr"]

    def aktiv(m: int) -> list[dict]:
        anfang = date(jahr, m, 1)
        ende = (date(jahr, m + 1, 1) if m < 12 else date(jahr + 1, 1, 1)) - timedelta(days=1)
        return [t for t in harte if t["von"] <= ende and t["bis"] >= anfang]

    rubrik = {"energie": ("sun", "mars", "ascendant"), "liebe": ("venus", "moon", "descendant", "imum_coeli"),
              "arbeit": ("medium_coeli", "mercury", "sun", "jupiter")}
    monate = inhalt.get("monate") or []
    for i, m in enumerate(monate[:12]):
        w = m.get("werte") or {}
        a = aktiv(i + 1)
        for k, ziele in rubrik.items():
            if w.get(k) == 3 and any(t["ziel"] in ziele for t in a):
                w[k] = 2
        m["werte"] = w
    for k in rubrik:
        drei = [i for i, m in enumerate(monate[:12]) if (m.get("werte") or {}).get(k) == 3]
        if len(drei) > max_drei:
            drei.sort(key=lambda i: len(aktiv(i + 1)))
            for i in drei[max_drei:]:
                monate[i]["werte"][k] = 2
    return inhalt


def berechne(natal: dict, jahr: int) -> dict:
    """Alle Fakten des Jahres fuer diese Person."""
    punkte = natal_punkte(natal)
    phasen = mondphasen(jahr)
    fins = finsternisse(jahr)
    beruehrt = []                       # Mondphasen / Finsternisse auf einem Geburtspunkt
    for e in phasen + fins:
        orb_max = 5.0 if e in fins else 3.0
        for ziel, nl in punkte.items():
            if _abstand(e["laenge"], nl) <= orb_max:
                beruehrt.append({**{k: v for k, v in e.items() if k != "jd"}, "ziel": ziel,
                                 "orb": round(_abstand(e["laenge"], nl), 1)})
    haeuser_jahr = []
    for pl in ("Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"):
        abschnitte, vorher = [], None
        for d in _tage(jahr)[::3]:
            h = haus_von(laenge(_jd(d), pl)[0], natal)
            if h is None:
                break
            if h != vorher:
                abschnitte.append({"haus": h, "von": d})
                vorher = h
        if abschnitte:
            haeuser_jahr.append({"planet": pl, "abschnitte": abschnitte})
    monate = []
    for m in range(1, 13):
        mitte = _jd(date(jahr, m, 15))
        eintrag = {"monat": m}
        for pl in ("Venus", "Mars", "Jupiter", "Saturn"):
            lon = laenge(mitte, pl)[0]
            eintrag[pl] = {"zeichen": zeichen_von(lon), "haus": haus_von(lon, natal)}
        monate.append(eintrag)
    return {
        "jahr": jahr,
        "zeit_bekannt": bool((natal.get("meta") or {}).get("time_known", True)),
        "transite": transite(jahr, punkte),
        "rueckwaerts": rueckwaerts(jahr),
        "wechsel": zeichenwechsel(jahr),
        "mondphasen": [{k: v for k, v in p.items() if k != "jd"} for p in phasen],
        "finsternisse": fins,
        "beruehrt": beruehrt,
        "monate": monate,
        "haeuser_jahr": haeuser_jahr,
        "lebensphase": lebensphase(natal, jahr),
    }


# ---------------------------------------------------------------------------
# Text fuer Claude (Namen in der Zielsprache, Beschriftung englisch = fuer alle Sprachen gleich)
# ---------------------------------------------------------------------------
_ZIEL_NAMEN = {"ascendant": "Ascendant", "medium_coeli": "Medium_Coeli"}
# Was ein Geburtspunkt im Leben bedeutet (damit der Text nicht "der Jupiter den Jupiter" sagt)
BEDEUTUNG = {"sun": "core self, vitality, recognition", "moon": "feelings, needs, home, family",
             "mercury": "thinking, talks, contracts", "venus": "love, beauty, pleasure, money for joy",
             "mars": "drive, courage, conflicts", "jupiter": "sense of luck, growth, optimism",
             "saturn": "sense of duty, structure, maturity", "uranus": "need for freedom, sudden change",
             "neptune": "dreams, intuition, ideals", "pluto": "deep inner power, transformation", "ascendant": "self-image, how you come across",
             "medium_coeli": "career and calling", "descendant": "partnerships, close relationships",
             "imum_coeli": "home, family, roots (possible move or change at home)"}
HAUS = {1: "self, appearance", 2: "money, values", 3: "communication, siblings, short trips", 4: "home, family",
        5: "love affairs, joy, creativity, children", 6: "daily work, health routines", 7: "partnership, marriage, "
        "close cooperation", 8: "shared money, intimacy, deep change", 9: "travel, studies, beliefs",
        10: "career, reputation", 11: "friends, networks, hopes", 12: "retreat, inner life, rest"}
_FINSTERNIS = {"total": "total", "ringfoermig": "annular", "hybrid": "hybrid", "partiell": "partial",
               "halbschatten": "penumbral"}


# Aspekte in Alltagsworten (die Fachwoerter landeten sonst im Text)
_WIE = {"conjunction": "meets (strong, intensifying)", "sextile": "supports gently (harmonious)",
        "trine": "supports strongly (harmonious)", "square": "challenges (tense)",
        "opposition": "stands opposite (tense, about balance with others)"}


def _p(key: str, lang: str) -> str:
    return namen.planet(_ZIEL_NAMEN.get(key, key[:1].upper() + key[1:]), lang)


def _ziel(key: str, lang: str) -> str:
    """Geburtspunkt mit Bedeutung, z. B. 'natal Jupiter (= sense of luck, growth, optimism)'."""
    name = {"medium_coeli": "MC", "descendant": "Descendant", "imum_coeli": "IC"}.get(key) or _p(key, lang)
    return f"natal {name} (= {BEDEUTUNG.get(key, '')})"


_GROSS = {"Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto", "Ascendant",
          "Medium_Coeli"}


def geburts_aspekte(natal: dict, n: int = 6) -> list[dict]:
    """Die engsten Hauptaspekte des Geburtshoroskops (ohne Mondknoten/Lilith)."""
    out = [a for a in natal.get("aspects") or [] if a.get("p1") in _GROSS and a.get("p2") in _GROSS
           and a.get("type") in ("conjunction", "opposition", "square", "trine", "sextile") and float(a.get("orb") or 9) <= 3]
    return out[:n]


def _z(key: str, lang: str) -> str:
    return namen.zeichen(key, lang)


def _d(d: date) -> str:
    return d.isoformat()


def als_text(natal: dict, fakten: dict, lang: str) -> str:
    b3 = natal["big_three"]
    zeilen = [f"YEAR {fakten['jahr']} – sky data for this person (computed with the Swiss Ephemeris; the ONLY facts you may use)."]
    zeilen.append(f"Birth chart: {_p('sun', lang)} in {_z(b3['sun']['sign'], lang)}, {_p('moon', lang)} in "
                  f"{_z(b3['moon']['sign'], lang)}" + (f", {_p('ascendant', lang)} in {_z(b3['ascendant']['sign'], lang)}"
                                                       if fakten["zeit_bekannt"] else " (birth time unknown: no ascendant, no houses)") + ".")
    for key, punkt in (("sun", b3["sun"]), ("moon", b3["moon"])):
        if fakten["zeit_bekannt"] and punkt.get("house"):
            zeilen.append(f"Natal {_p(key, lang)} in house {punkt['house']} ({HAUS.get(punkt['house'], '')}).")
    asp = geburts_aspekte(natal)
    if asp:
        zeilen.append("Tightest aspects in the birth chart (use them to make the text personal): " + "; ".join(
            f"{_p(a['p1'].lower(), lang) if a['p1'] in _GROSS else a['p1']} {_WIE[a['type']].split(' (')[0]} "
            f"{_p(a['p2'].lower(), lang)} (orb {a['orb']}°)" for a in asp) + ".")
    weitere = [p for p in natal.get("points") or [] if str(p.get("name")).lower() in ("mercury", "venus", "mars", "jupiter", "saturn")]
    if weitere:
        zeilen.append("Other natal planets: " + ", ".join(f"{_p(str(p['name']).lower(), lang)} in {_z(p['sign'], lang)}"
                                                          + (f" (house {p['house']})" if fakten["zeit_bekannt"] and p.get("house") else "")
                                                          for p in weitere) + ".")
    zeilen.append("\nTRANSITS of the slow planets to the birth chart (period; exact = strongest day):")
    for t in fakten["transite"]:
        if t["ziel"] == t["planet"].lower() and t["aspekt"] != "conjunction":
            wie = f"forms a {_WIE[t['aspekt']].split(' (')[1].rstrip(')')} {t['aspekt']} angle to ITS OWN birth position (it does NOT return there)"
            zeilen.append(f"- {_d(t['von'])} to {_d(t['bis'])} (exact {_d(t['exakt'])}): {_p(t['planet'].lower(), lang)} {wie}"
                          + _rand(t, fakten["jahr"]) + " – what it means for her/his age: see LIFE PHASE")
            continue
        zeilen.append(f"- {_d(t['von'])} to {_d(t['bis'])} (exact {_d(t['exakt'])}): {_p(t['planet'].lower(), lang)} "
                      f"{_WIE[t['aspekt']]} the {_ziel(t['ziel'], lang)}" + _rand(t, fakten["jahr"]))
    if not fakten["transite"]:
        zeilen.append("- (none within a tight orb – a calmer year)")
    zeilen.append("\nSIGN CHANGES:")
    for w in fakten["wechsel"]:
        zeilen.append(f"- {_d(w['datum'])}: {_p(w['planet'].lower(), lang)} enters {_z(w['zeichen'], lang)}")
    zeilen.append("\nRETROGRADE PERIODS:")
    for r in fakten["rueckwaerts"]:
        zeilen.append(f"- {_p(r['planet'].lower(), lang)}: retrograde from {_d(r['von'])}, moves forward again from "
                      f"{_d(r['bis'] + timedelta(days=1))} (starts in {_z(r['zeichen'], lang)})")
    zeilen.append("\nECLIPSES:")
    for f in fakten["finsternisse"]:
        zeilen.append(f"- {_d(f['datum'])}: {_FINSTERNIS[f['typ']]} {'solar' if f['art'] == 'sonne' else 'lunar'} eclipse in "
                      f"{_z(f['zeichen'], lang)}" + (" (subtle)" if f["typ"] == "halbschatten" else ""))
    zeilen.append("\nNEW AND FULL MOONS:")
    for p in fakten["mondphasen"]:
        zeilen.append(f"- {_d(p['datum'])}: {'new moon' if p['art'] == 'neu' else 'full moon'} in {_z(p['zeichen'], lang)}")
    if fakten["beruehrt"]:
        zeilen.append("\nPERSONAL HITS (a lunation or eclipse on a point of the birth chart):")
        for b in fakten["beruehrt"]:
            was = (f"{_FINSTERNIS[b['typ']]} {'solar' if b['art'] == 'sonne' else 'lunar'} eclipse" if "typ" in b
                   else ("new moon" if b["art"] == "neu" else "full moon"))
            zeilen.append(f"- {_d(b['datum'])}: {was} in {_z(b['zeichen'], lang)} close to the {_ziel(b['ziel'], lang)}")
    spann = harte_phasen(fakten)
    if spann:
        zeilen.append("\nPERSONAL HARD PHASES, strongest first (the times to slow down; the ones marked MUST belong in the "
                      "slow-down list; Mercury retrograde only as one extra entry):")
        for i, t in enumerate(spann):
            wie = "presses on / weighs on" if t["aspekt"] == "conjunction" else "challenges"
            zeilen.append(f"- {'MUST ' if i < 4 else ''}{_d(t['von'])} to {_d(t['bis'])}: {_p(t['planet'].lower(), lang)} {wie} "
                          f"the {_ziel(t['ziel'], lang)}")
    if fakten.get("lebensphase"):
        zeilen.append("\nLIFE PHASE (computed from the age – the ONLY life-stage statements you may make; never call "
                      "anything else a turning point of midlife):")
        zeilen += [f"- {x}" for x in fakten["lebensphase"]]
    if fakten.get("haeuser_jahr"):
        zeilen.append("\nSLOW PLANETS BY HOUSE THIS YEAR (the red threads of the year – use them, e.g. Saturn's house for work and money):")
        for h in fakten["haeuser_jahr"]:
            zeilen.append(f"- {_p(h['planet'].lower(), lang)}: " + ", then ".join(
                f"house {x['haus']} ({HAUS.get(x['haus'], '')}) from {_d(x['von'])}" for x in h["abschnitte"]))
    if fakten["zeit_bekannt"]:
        zeilen.append("\nHouses are Placidus houses of THIS birth chart: interpret a planet by its house topic, not only by its sign.")
    zeilen.append("\nMONTH BY MONTH (position on the 15th):")
    for m in fakten["monate"]:
        teile = []
        for pl in ("Venus", "Mars", "Jupiter", "Saturn"):
            e = m[pl]
            teile.append(f"{_p(pl.lower(), lang)} in {_z(e['zeichen'], lang)}"
                         + (f" (house {e['haus']}: {HAUS.get(e['haus'], '')})" if e["haus"] else ""))
        exakt = [t for t in fakten["transite"] if t["exakt"].month == m["monat"] and t["von"].year == fakten["jahr"]]
        zeilen.append(f"- month {m['monat']:02d}: " + ", ".join(teile)
                      + ("; exact this month (name ALL of them in this month's text): " + "; ".join(
                          f"{_d(t['exakt'])} {_p(t['planet'].lower(), lang)} {t['aspekt']} natal {t['ziel']}" for t in exakt)
                         if exakt else ""))
    return "\n".join(zeilen)


def heute_utc() -> date:
    return datetime.now(timezone.utc).date()
