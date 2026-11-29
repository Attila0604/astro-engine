"""
jahres_text.py -- Text des Jahreshoroskops (zwei Claude-Aufrufe).

1. Schreiben: aus den gerechneten Jahresdaten (jahr.als_text) ein strukturiertes Jahreshoroskop (JSON).
2. Muttersprachliche Endredaktion: liest alles wie eine muttersprachliche Astrologin, prueft jede Aussage gegen
   die Daten (Datum, Zeichen, Planet), die Logik und die Sprache -- und gibt dasselbe JSON verbessert zurueck.
Danach letzte Sicherung: keine deutschen Zeichen-/Planetennamen in en/hu/it.

Railway: JAHR_MODEL (Standard = ANALYSIS_MODEL wie die Tiefen-Analyse), JAHR_EFFORT / JAHR_EFFORT_REDAKTION (Standard low,
wie die Analyse) -- Wunsch Attila 29.11.: aehnlicher Tokenverbrauch wie die grosse Analyse.
Die Endredaktion liefert nur eine Korrekturliste (alt -> neu) statt alles neu -- das spart Minuten.
"""
from __future__ import annotations

import json
import os
import time

import re as _re

import namen
from agents import ANALYSIS_MODEL, _get_client, norm_lang, with_lang

MODEL = os.environ.get("JAHR_MODEL") or ANALYSIS_MODEL
EFFORT = os.environ.get("JAHR_EFFORT", "medium")
EFFORT_REDAKTION = os.environ.get("JAHR_EFFORT_REDAKTION", "low")
# Preise je 1 Mio. Tokens (Eingabe, Ausgabe) -- nur fuers Protokoll
PREISE = {"claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0), "claude-haiku-5-5": (0.1, 0.5)}
VERBRAUCH = {"ein": 0, "aus": 0}          # zaehlt alle Aufrufe; jahres_jobs setzt vor jedem Lauf zurueck


def kosten(verbrauch: dict) -> float:
    ein, aus = PREISE.get(MODEL, (4.0, 20.0))
    return round((verbrauch["ein"] * ein + verbrauch["aus"] * aus) / 1_000_000, 3)
SPRACHE = {"de": "German", "en": "English", "hu": "Hungarian", "it": "Italian"}

_EINTRAG = {"type": "object", "properties": {"titel": {"type": "string"}, "text": {"type": "string"}},
            "required": ["titel", "text"], "additionalProperties": False}
_ZEIT = {"type": "object", "properties": {"wann": {"type": "string"}, "text": {"type": "string"}},
         "required": ["wann", "text"], "additionalProperties": False}
_WERTE = {"type": "object", "properties": {k: {"type": "integer", "enum": [1, 2, 3]} for k in ("liebe", "arbeit", "energie")},
          "required": ["liebe", "arbeit", "energie"], "additionalProperties": False}
_MONAT = {"type": "object", "properties": {
    "wort": {"type": "string"}, "himmel": {"type": "string"}, "liebe": {"type": "string"}, "arbeit": {"type": "string"},
    "tipp": {"type": "string"}, "tag": {"type": "string"}, "bezug": {"type": "string"}, "werte": _WERTE},
    "required": ["wort", "himmel", "bezug", "liebe", "arbeit", "tipp", "tag", "werte"], "additionalProperties": False}
SCHEMA = {"type": "object", "properties": {
    "titel": {"type": "string"}, "einleitung": {"type": "string"}, "portrait": _EINTRAG,
    "themen": {"type": "array", "items": _EINTRAG}, "sternstunden": {"type": "array", "items": _ZEIT},
    "langsam": {"type": "array", "items": _ZEIT}, "langsam_hinweis": {"type": "string"},
    "monate": {"type": "array", "items": _MONAT}, "schluss_titel": {"type": "string"}, "schluss": {"type": "string"}},
    "required": ["titel", "einleitung", "portrait", "themen", "sternstunden", "langsam", "langsam_hinweis", "monate",
                 "schluss_titel", "schluss"], "additionalProperties": False}


def _system_schreiben(lang: str) -> str:
    s = SPRACHE[lang]
    return f"""You are Soraya, a warm, wise and precise astrologer. You write a PERSONAL yearly horoscope in {s} for one
woman or man, addressed informally ("you"), from the computed sky data you receive. It becomes a beautiful PDF and an app page.

WHAT MATTERS MOST, in this order (if two rules conflict, the higher one wins):
1. TRUE. Use only the given data. Every date, sign, planet and event you mention must appear in the data exactly like
   that. Invent nothing (no aspects, dates, eclipses, numbers, quotes). Interpret, but never state something as a
   fact that the data does not contain. Describe tendencies and chances, never fixed events (no "you will meet X").
2. LOGICAL. Each statement follows from its reason in the sky, and the reason fits (Moon = feelings, home, family;
   Sun = vitality, self, recognition; Mercury = talks, contracts, thinking; Venus = love, beauty, pleasure, money
   spent on joy; Mars = drive, courage, conflicts; Jupiter = luck, growth, generosity; Saturn = patience,
   responsibility, structure, maturing; Uranus = surprise, change, freedom; Neptune = dreams, intuition, also
   confusion; Pluto = deep transformation). Harmonious contacts (trine, sextile) ease; tense ones (square,
   opposition) challenge; conjunctions intensify. A month's ratings must match its text. No contradictions between
   the overview, the highlights and the months.
3. NATIVE LANGUAGE. Write as a native {s} author writes for her readers – never translated, never stiff, never
   kitschy. Simple, common words, natural word order, flawless grammar and spelling. Prefer short, clear sentences.
4. UNDERSTANDABLE WITHOUT KNOWLEDGE. No jargon in the text: never the words square, trine, sextile, opposition,
   conjunction, transit, MC, house numbers – nor their translations (e.g. Hungarian kvadrát, trigon, szextil,
   oppozíció, együttállás, tranzit). Write "career point" as e.g. your calling / your career. Say it in everyday words: "puts your patience to the test",
   "supports", "stands opposite", "meets". "Retrograde" may appear once, explained ("moves backwards").
5. POSITIVE AND CONCRETE. Honest but encouraging: a challenge always comes with its meaning and a way through.
   Every tip is a small, concrete action. No health, legal or financial promises.

STRUCTURE (JSON):
- "titel": the theme of the year, max. 8 words (e.g. "The year of connection and fulfilment").
- "einleitung": 2–3 sentences: the big picture of the year.
- "portrait": "Your chart in brief": "titel" max. 6 words, "text" 6–8 sentences: what THIS person's Sun sign, Moon sign
  and Ascendant mean together, planets in the 1st house (e.g. Venus and Mars close to the Ascendant shape charisma and
  love), plus the tightest birth-chart aspect (e.g. Sun meeting Jupiter), in everyday words –
  and one sentence on how this colours the year ahead. This is the most personal part: no sentence that fits everyone.
- "themen": exactly 3 big themes: "titel" max. 4 words, "text" 2–3 sentences naming the real planet and period.
- "sternstunden": 3–5 best moments: "wann" = a date or period in natural {s} form (e.g. a day and month name),
  "text" max. 14 words.
- "langsam": 3–5 times to slow down: FIRST the personal tense phases from the data (e.g. Saturn challenging the Sun,
  Neptune challenging Mercury), then at most ONE entry for all Mercury retrograde periods together. "wann" like above,
  "text" max. 16 words; "langsam_hinweis": one sentence of advice for these times (may be "").
- "monate": exactly 12, January to December. "wort": the word of the month (1–2 words). "himmel": 1–2 sentences,
  what happens in the sky this month for THIS person, in everyday words, with dates from the data; mention EVERY
  eclipse of that month (also the subtle ones) and ALL transits marked "exact this month". "bezug": exactly one sentence
  that ties the month to the birth chart, built on the natal point that is actually touched this month (IC = home,
  Moon = feelings …). Vary how these sentences begin – at most 3 may start the same way (e.g. "Because …", "In your
  chart …", "For you this matters because …"). "liebe", "arbeit" (work
  and money): 2 sentences each, specific to this month's sky and this chart – never advice that fits anyone. "tipp": one concrete thing to do. "tag": the key day of the month
  from the data, "date – short reason" (max. 8 words). "werte": 1–3 for love, work, energy (3 = especially
  favourable), honest: at most 4 months per category get 3; a month with a hard phase on the Sun or Mars never gets
  energy 3. A month with both good and tense influences shows both sides in the
  text and gets at most 2 where the tension lies ("tailwind, but not everything is easy yet").
- Life-stage statements (midlife, maturity, new cycle) ONLY as written in LIFE PHASE – they depend on the age.
- Natal planets always with the possessive (Hungarian "a Jupiteredet", "a Neptunuszodat"; English "your Jupiter"),
  transiting planets without it – so the reader never thinks two current planets are meant.
- Big life themes from the data must not be missing: a turning point of midlife (outer planet to its own natal
  place), a planet meeting the IC (home, family, a move) or the Descendant (partnership), and every eclipse.
- Planets in the transits are named with their meaning, never as a riddle ("Jupiter meets your Jupiter" is not
  understandable): e.g. "Jupiter strengthens your natural optimism", "Saturn tests your sense of duty".
- A planet that forms an angle to its OWN birth position does not return there: say it "forms a tense angle with
  its birth position" – never "reaches its birth place".
- Retrograde: use one wording consistently ("moves backwards (retrograde)") and give the date it moves forward again
  exactly as in the data. Never repeat the same phrase in two months.
- Vary the verbs: never use the same verb for a planet effect more than 3 times in the whole text. Alternatives:
  supports, strengthens, favours, opens doors, brings tailwind / tests, challenges, slows down, puts pressure on,
  brings tension, asks for patience (in the target language, natural).
- "schluss_titel" max. 6 words, "schluss" 2 sentences: a warm send-off into the year.
Write all dates in the natural {s} way, never ISO format. Month names in the middle of a sentence follow the
grammar of the language (Hungarian and Italian: lowercase, e.g. "március 5. körül", "il 5 marzo"). Month names are shown by the app – do not repeat them
at the start of "himmel"."""


def _system_redaktion(lang: str) -> str:
    s = SPRACHE[lang]
    return f"""You are the final editor of a personal yearly horoscope in {s}: a native {s} author and an expert
astrologer at the same time. You receive the sky data (the only facts) and the finished text as JSON.

Go through EVERY field and fix:
1. FACTS: every date, sign, planet and event must match the data exactly. Correct wrong dates, signs or planets;
   remove what the data does not support.
2. LOGIC: the reason from the sky must fit the statement; ratings must fit the month text; overview, highlights and
   months must not contradict each other; no promises of fixed events.
3. LANGUAGE: it must read as if a native {s} author had written it from the start – natural word choice, flawless
   grammar, spelling and accents, no calques, no kitsch, no stiff or bookish phrases, no repetition of the same word
   in neighbouring sentences. Replace jargon (square, trine, opposition, conjunction, transit, house numbers) with
   everyday words.
Keep the meaning, the length and the warm, encouraging tone. Answer ONLY with a list of corrections: "alt" = the exact
passage copied character for character from the JSON text (a few words up to a whole sentence), "neu" = the corrected
passage. At most 40 corrections; an empty list if everything is right."""


KORREKTUR_SCHEMA = {"type": "object", "properties": {"korrekturen": {"type": "array", "items": {
    "type": "object", "properties": {"alt": {"type": "string"}, "neu": {"type": "string"}},
    "required": ["alt", "neu"], "additionalProperties": False}}}, "required": ["korrekturen"], "additionalProperties": False}


_SATZANFANG = _re.compile(r"((?<!\d)[.!?…]\s+)([a-záéíóöőúüűàèìòù])")


def satzanfang_gross(text: str) -> str:
    """Nach dem Einsetzen von Korrekturen (z. B. "Jupiter" -> "a Jupiter") beginnt kein Satz klein."""
    return _SATZANFANG.sub(lambda m: m.group(1) + m.group(2).upper(), text)


def korrigieren(wert, korrekturen: list) -> tuple:
    """Wendet alt->neu auf alle Texte im JSON an. Gibt (neuer Wert, Anzahl) zurueck."""
    n = 0

    def ersetze(x):
        nonlocal n
        if isinstance(x, str):
            for k in korrekturen:
                alt, neu = (k or {}).get("alt"), (k or {}).get("neu")
                if isinstance(alt, str) and isinstance(neu, str) and len(alt.strip()) >= 3 and alt != neu and alt in x:
                    x = x.replace(alt, neu)
                    n += 1
            return satzanfang_gross(x)
        if isinstance(x, list):
            return [ersetze(y) for y in x]
        if isinstance(x, dict):
            return {k: ersetze(v) for k, v in x.items()}
        return x

    return ersetze(wert), n


async def _json(system: str, nutzer: str, max_tokens: int = 32000, schema: dict | None = None,
                effort: str | None = None) -> dict:
    kw = {"extra_body": {"thinking": {"type": "adaptive"},
                         "output_config": {"effort": effort or EFFORT,
                                           "format": {"type": "json_schema", "schema": schema or SCHEMA}}}}
    async with _get_client().messages.stream(model=MODEL, max_tokens=max_tokens, system=system,
                                             messages=[{"role": "user", "content": nutzer}], **kw) as stream:
        antwort = await stream.get_final_message()
    u = getattr(antwort, "usage", None)
    if u:
        VERBRAUCH["ein"] += int(getattr(u, "input_tokens", 0) or 0)
        VERBRAUCH["aus"] += int(getattr(u, "output_tokens", 0) or 0)
    if antwort.stop_reason == "refusal":
        raise RuntimeError("Claude hat abgelehnt")
    if antwort.stop_reason == "max_tokens":
        raise RuntimeError("Antwort zu lang (max_tokens)")
    text = "".join(b.text for b in antwort.content if b.type == "text")
    return json.loads(text)


import re as _re

_FACHWORT = _re.compile(r"\b(kvadrát\w*|négyszög\w*|trigon\w*|szextil\w*|oppozíció\w*|együttáll\w*|tranzit\w*|MC-\w*|"
                        r"square\w*|trines?|sextiles?|opposition|conjunction\w*|transit\w*|"
                        r"quadrat\w*|sextil\w*|konjunktion|aspekt\w*|quadratur\w*|trigono|sestil\w*|"
                        r"opposizion\w*|congiunzion\w*)\b", _re.IGNORECASE)
_HU_HINWEIS = ("\nHungarian specifics: month names are lowercase inside a sentence (\"március 5. körül\", "
               "\"november 25. és 29. között\"); every sentence needs its verb; indefinite object = indefinite conjugation "
               "(\"írj le egy tervet\", not \"írd le egy tervet\"); penumbral lunar eclipse = \"félárnyékos holdfogyatkozás\"; "
               "retrograde = \"visszafelé halad\" consistently; zodiac signs with a suffix take the article: \"a Bakban\", "
               "\"az Oroszlánban\", \"a Halakban\" (never \"Bakban\" alone); planets too: \"a Jupiter\", \"a Szaturnusz\". "
               "Possessive endings must be correct (\"a Merkúrodat\", \"a Holdaddal\"). Correct forms: \"az Aszcendenseddel\" (never \"Aszcendensededdel\"), \"bájt\" (accusative of báj); planet names take \"a\" also in titles (\"A Szaturnusz és a napi munka\"); do not overuse \"pont/pontja\". No \"MC\": say \"a hivatásod\"; the Descendant is \"a Deszcendens\" (or better: \"a kapcsolataid pontja\").")


def fachwoerter(d) -> list[str]:
    """Fachwoerter, die im Text nichts verloren haben (fuer die Endredaktion)."""
    return sorted({m.group(0) for m in _FACHWORT.finditer(json.dumps(d, ensure_ascii=False))})


def pruefe(d: dict) -> list[str]:
    """Formale Pruefung (ohne KI): Anzahl Monate, Themen, Werte."""
    fehler = []
    if len(d.get("monate") or []) != 12:
        fehler.append(f"{len(d.get('monate') or [])} statt 12 Monate")
    if len(d.get("themen") or []) != 3:
        fehler.append("nicht genau 3 Themen")
    if not d.get("sternstunden"):
        fehler.append("keine Sternstunden")
    return fehler


_HU_JEGYEK = ["Kosban", "Bikában", "Ikrekben", "Rákban", "Oroszlánban", "Szűzben", "Mérlegben", "Skorpióban", "Nyilasban",
              "Bakban", "Vízöntőben", "Halakban"]
_HU_ARTIKEL = _re.compile(r"(?<![\wáéíóöőúüű])(?<!\ba )(?<!\bA )(?<!\baz )(?<!\bAz )(" + "|".join(_HU_JEGYEK) + r")\b")
_HU_FORMEN = {"Jupiteroddal": "Jupitereddel", "Aszcendensededdel": "Aszcendenseddel", "Aszcendensededet": "Aszcendensedet",
              "báját": "bájt"}


def hu_feinschliff(text: str) -> str:
    """Feste ungarische Formen, die das Modell immer wieder verfehlt: Artikel vor dem Zeichen ("a Kosban"), Endungen."""
    def artikel(m):
        wort = m.group(1)
        return ("az " if wort[0] in "AEIOUÁÉÍÓÖŐÚÜŰ" else "a ") + wort
    text = _HU_ARTIKEL.sub(artikel, text)
    for alt, neu in _HU_FORMEN.items():
        text = text.replace(alt, neu)
    text = satzanfang_gross(text)
    return text[:1].upper() + text[1:] if text[:2] in ("a ", "az") and text[:3] in ("a K", "a B", "a R", "a S", "a N",
                                                                                     "a V", "a H", "a M", "az ") else text


def _hu_alles(wert):
    if isinstance(wert, str):
        return hu_feinschliff(wert)
    if isinstance(wert, list):
        return [_hu_alles(x) for x in wert]
    if isinstance(wert, dict):
        return {k: _hu_alles(v) for k, v in wert.items()}
    return wert


def _namen_sichern(wert, lang: str):
    if isinstance(wert, str):
        return namen.ersetze_namen(wert, lang)
    if isinstance(wert, list):
        return [_namen_sichern(x, lang) for x in wert]
    if isinstance(wert, dict):
        return {k: _namen_sichern(v, lang) for k, v in wert.items()}
    return wert


async def schreibe(fakten_text: str, lang: str, fortschritt=None) -> dict:
    """Jahreshoroskop schreiben + Endredaktion. Gibt das fertige JSON zurueck."""
    lang = norm_lang(lang)

    def phase(p):
        if fortschritt:
            fortschritt(p)

    phase("schreiben")
    t0 = time.time()
    entwurf = await _json(with_lang(_system_schreiben(lang) + (_HU_HINWEIS if lang == 'hu' else ''), lang), fakten_text)
    print(f"[Jahr] Schreiben {lang}: {time.time() - t0:.0f} s", flush=True)
    fehler = pruefe(entwurf)
    if fehler:                                   # ein zweiter Versuch mit Hinweis
        entwurf = await _json(with_lang(_system_schreiben(lang) + (_HU_HINWEIS if lang == 'hu' else ''), lang),
                              fakten_text + "\n\nYour first draft had these problems, avoid them: " + "; ".join(fehler))
        if pruefe(entwurf):
            raise RuntimeError("Jahreshoroskop unvollstaendig: " + "; ".join(pruefe(entwurf)))
    phase("pruefen")
    fertig = entwurf
    try:
        t0 = time.time()
        fach = fachwoerter(entwurf)
        zusatz = (f"\n\nJARGON FOUND – replace every one of these with everyday words: {', '.join(fach)}" if fach else "")
        k = await _json(with_lang(_system_redaktion(lang) + (_HU_HINWEIS if lang == "hu" else ""), lang),
                        f"SKY DATA:\n{fakten_text}\n\nTEXT (JSON):\n{json.dumps(entwurf, ensure_ascii=False)}{zusatz}",
                        max_tokens=12000, schema=KORREKTUR_SCHEMA, effort=EFFORT_REDAKTION)
        fertig, n = korrigieren(entwurf, k.get("korrekturen") or [])
        print(f"[Jahr] Redaktion {lang}: {n} Korrekturen in {time.time() - t0:.0f} s", flush=True)
    except Exception as e:  # noqa: BLE001 -- dann bleibt der (schon gute) Entwurf
        print(f"[Jahr] Redaktion fehlgeschlagen: {type(e).__name__}: {e}", flush=True)
    if lang == "hu":
        fertig = _hu_alles(fertig)
    return _namen_sichern(fertig, lang) if lang != "de" else fertig
