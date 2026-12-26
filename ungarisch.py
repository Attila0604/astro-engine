"""
ungarisch.py -- Ungarisch-Regeln und feste Korrekturen fuer ALLE Texte (Analyse, Horoskope, Partner, Chat, Jahr).

Bis 26.12.2026 hatte nur das Jahreshoroskop eigene Regeln; im Tageshoroskop standen Formen wie
"Skorpiószülött Vénusz", "Oroszlán-Hold" oder fehlende Artikel.
"""
from __future__ import annotations

import re

REGELN = (
    "\nHungarian specifics: "
    "A planet in a sign is written \"a Skorpióban járó Vénusz\" (sky today) or \"a Skorpióban álló Vénuszod\" (birth chart) – "
    "never \"Skorpiószülött Vénusz\", \"Oroszlán-Hold\" or \"Bak-Nap\"; \"-szülött\" is only for people. "
    "Signs with a suffix and planets take the article: \"a Bakban\", \"az Oroszlánban\", \"a Halakban\", \"a Jupiter\", "
    "\"a Szaturnusz\" (also in titles). Possessive endings must be correct: \"a Merkúrodat\", \"a Holdaddal\", "
    "\"az Aszcendenseddel\" (never \"Aszcendensededdel\"). "
    "Month and day names are lowercase inside a sentence (\"március 5. körül\", \"szerdán\"). Every sentence needs its verb. "
    "Indefinite object = indefinite conjugation (\"írj le egy tervet\", not \"írd le egy tervet\"). "
    "The birth chart is \"születési képlet\" (never \"csillagképlet\"); retrograde is \"visszafelé halad\"; the Descendant is "
    "\"a Deszcendens\"; instead of \"MC\" say \"a hivatásod\". Avoid the calque \"a hivatásod pontja\" and stiff abstract nouns "
    "(\"A haladás visszatér a munkádba\" → \"A munkádban újra haladsz\"); prefer a verb and everyday words."
)

_ORT = {"Kos": "Kosban", "Bika": "Bikában", "Ikrek": "Ikrekben", "Rák": "Rákban", "Oroszlán": "Oroszlánban",
        "Szűz": "Szűzben", "Mérleg": "Mérlegben", "Skorpió": "Skorpióban", "Nyilas": "Nyilasban", "Bak": "Bakban",
        "Vízöntő": "Vízöntőben", "Halak": "Halakban"}
_PLANETEN = r"(?:Nap|Hold|Merkúr|Vénusz|Mars|Jupiter|Szaturnusz|Uránusz|Neptunusz|Plútó)"
_B = r"(?<![\wáéíóöőúüűÁÉÍÓÖŐÚÜŰ-])"
_ZUSAMMEN = re.compile(_B + r"(?:([Aa])z? )?(" + "|".join(_ORT) + r")(?:-|[- ]?szülött )(?=" + _PLANETEN + r"(?!\w*-))")
_ARTIKEL = re.compile(_B + r"(?<!\b[aA] )(?<!\b[aA]z )(?<!\bte )(?<!\bmai )(?<!\béppen )(" + "|".join(_ORT.values()) + r")\b")
_FORMEN = {"Jupiteroddal": "Jupitereddel", "Aszcendensededdel": "Aszcendenseddel", "Aszcendensededet": "Aszcendensedet",
           "báját": "bájt", "Descendens": "Deszcendens", "csillagképleted": "születési képleted"}
# nach "pl.", "kb." usw. und nach Zahlen ("5. körül") beginnt kein neuer Satz
_SATZANFANG = re.compile(r"((?<!\d)(?<!\bpl)(?<!\bkb)(?<!\bill)(?<!\bstb)(?<!\bdr)[.!?]\s+)([a-záéíóöőúüűàèìòù])")


def _az(wort: str) -> str:
    return "az" if wort[0] in "AEIOUÁÉÍÓÖŐÚÜŰ" else "a"


def satzanfang_gross(text: str) -> str:
    """Nach dem Einsetzen von Korrekturen (z. B. "Jupiter" -> "a Jupiter") beginnt kein Satz klein."""
    return _SATZANFANG.sub(lambda m: m.group(1) + m.group(2).upper(), text)


def feinschliff(text: str) -> str:
    """Formen, die das Modell immer wieder verfehlt: Artikel, "X-Hold", Endungen, doppelter Punkt."""
    if not isinstance(text, str) or not text:
        return text

    def zusammen(m):
        ort = _ORT[m.group(2)]
        artikel = ""
        if m.group(1):
            artikel = _az(ort) + " "
            artikel = artikel.capitalize() if m.group(1) == "A" else artikel
        return f"{artikel}{ort} álló "

    text = _ZUSAMMEN.sub(zusammen, text)
    klein = re.match(r"\s*[a-záéíóöőúüű]", text) is not None
    text = _ARTIKEL.sub(lambda m: f"{_az(m.group(1))} {m.group(1)}", text)
    for alt, neu in _FORMEN.items():
        text = text.replace(alt, neu)
    text = re.sub(r"(?<!\.)\.\.(?!\.)", ".", text)
    text = satzanfang_gross(text)
    # Ein Text, der gross begann, beginnt auch nach dem Einsetzen des Artikels gross
    return text if klein else text[:1].upper() + text[1:]


def alles(wert):
    """feinschliff auf alle Texte in verschachtelten Daten."""
    if isinstance(wert, str):
        return feinschliff(wert)
    if isinstance(wert, list):
        return [alles(x) for x in wert]
    if isinstance(wert, dict):
        return {k: alles(v) for k, v in wert.items()}
    return wert
