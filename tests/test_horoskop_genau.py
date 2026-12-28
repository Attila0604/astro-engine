"""26.12.2026: nichts Geratenes ohne Geburtszeit, Woche/Monat aus echten Tagesdaten, ungarische Formen, Chat."""
import asyncio
import json
from datetime import date
from types import SimpleNamespace as NS

import agents
import analysis
import chart_engine as ce
import chat
import horoscope
import jahr
import public_content
import swisseph as swe
import ungarisch
import zeitraum

MIT = {"name": "Anna", "year": 1985, "month": 7, "day": 12, "hour": 8, "minute": 30, "lat": 46.6, "lng": 11.1}
OHNE = {k: v for k, v in MIT.items() if k not in ("hour", "minute")}
ACHSEN = ("Aszendent", "Aszcendens", "Ascendant", "Medium Coeli", "Deszcendens", "Haus ", "house ")


def _daten(text):
    """Text ohne die Zeile, die das Erwaehnen verbietet."""
    return "\n".join(z for z in text.split("\n") if "UNBEKANNT" not in z and "UNKNOWN" not in z and "unknown" not in z
                     and "unbekannt" not in z)


def test_chart_text_ohne_geburtszeit():
    n = ce.compute_natal(OHNE)["data"]
    for lang in ("de", "hu", "en"):
        t = agents.chart_to_text(n, lang=lang)
        assert not any(a in _daten(t) for a in ACHSEN), t
    mit = agents.chart_to_text(ce.compute_natal(MIT)["data"], lang="hu")
    assert "Aszcendens in Oroszlán" in mit and "house" in mit


def test_mond_wechseltag_nennt_beide_zeichen():
    for tag in range(1, 28):
        n = ce.compute_natal({**OHNE, "day": tag})["data"]
        if n["meta"]["moon_signs"]:
            assert " or " in agents.chart_to_text(n, lang="hu").split("\n")[2]
            return
    raise AssertionError("kein Wechseltag gefunden")


def test_transite_und_partner_ohne_achsen():
    namen_ = {a["natal"] for a in ce.compute_transits(OHNE, "2026-12-26")["data"]["aspects_to_natal"]}
    assert not namen_ & ce.ACHSEN
    andere = {**MIT, "year": 1988, "month": 2, "day": 3}
    d = ce.compute_synastry(OHNE, andere)["data"]
    assert not {a["p1"] for a in d["aspects"]} & ce.ACHSEN and {a["p2"] for a in d["aspects"]} & ce.ACHSEN
    assert d["score"]["value"] == sum(x["points"] for x in d["score"]["breakdown"])


def test_analyse_auftrag_ohne_geburtszeit():
    for lang in ("de", "hu"):
        for dom in agents.DOMAINS:
            s = agents._domain_system(dom, lang, False)
            assert "Haus " not in s and "house" not in s and "Aszendent" not in s and "Ascendant" not in s
        s = analysis._synthesis_system(lang, False)
        assert "Aszendent" not in s and "Ascendant" not in s
    assert "Ascendant" in analysis._synthesis_system("hu")


def test_zeitraum_daten_stimmen():
    n = ce.compute_natal(MIT)["data"]
    p = zeitraum.punkte(n)
    f = zeitraum.berechne(n, date(2026, 12, 26), 30, "monthly")
    exakt = [t for t in f["transite"] if t["tage"]]
    assert len(exakt) >= 5
    for t in exakt:
        for d in t["tage"]:
            assert f["von"] <= d <= f["bis"]
            winkel = next(w for w, a in jahr.ASPEKTE.items() if a == t["aspekt"])
            lon = swe.calc_ut(zeitraum._start(d) + 0.5, jahr.PLANETEN[t["planet"]])[0][0]
            assert abs(abs(jahr._abstand(lon, p[t["ziel"]])) - winkel) < 1.0
    assert [x["exakt"][:10] for x in f["phasen"] if x["phase"] == "full_moon"] == ["2027-01-22"]
    ohne = zeitraum.als_text(ce.compute_natal(OHNE)["data"], zeitraum.berechne(
        ce.compute_natal(OHNE)["data"], date(2026, 12, 26), 30, "monthly"), "hu")
    assert "natal Hold" not in ohne and "in the area of" not in ohne and "Aszcendens" not in ohne


def test_horoskop_woche_nutzt_tage_und_tag_nicht(monkeypatch):
    gesehen = []

    async def fake(system, user, max_tokens, model=None):
        gesehen.append((system, user))
        return json.dumps({"text": "Az Oroszlán-Hold ma segít..", "tipp": "x"}, ensure_ascii=False)
    monkeypatch.setattr(horoscope, "_call_claude", fake)

    async def leer(*a, **k):
        return '{"korrekturen": []}'
    monkeypatch.setattr(agents, "_call_claude", leer)
    for per in ("daily", "weekly", "monthly"):
        r = asyncio.run(horoscope.generate_horoscope(OHNE, per, None, "hu"))
        assert r["ok"], r
        assert r["data"]["text"] == "Az Oroszlánban álló Hold ma segít."
        assert r["data"]["transits_used"]
        assert ("PERIOD:" in gesehen[-1][1]) == (per != "daily")
        assert not any(a in _daten(gesehen[-1][1]) for a in ACHSEN)
    r = asyncio.run(horoscope.generate_horoscope(MIT, "weekly", "2026-12-26", "de"))
    assert r["ok"] and "2026-12-26" in gesehen[-1][1]


def test_ungarische_formen():
    f = ungarisch.feinschliff
    assert f("A Skorpiószülött Vénusz segít.") == "A Skorpióban álló Vénusz segít."
    assert f("Ma az Oroszlán-Hold melegít, a Bak-Nap kitart.") == "Ma az Oroszlánban álló Hold melegít, a Bakban álló Nap kitart."
    assert f("A te Rák-Holdad érzékeny.") == "A te Rákban álló Holdad érzékeny."
    assert f("Vénusz Skorpióban jár.") == "Vénusz a Skorpióban jár."
    assert f("Szép képet.. Ma jó.") == "Szép képet. Ma jó."
    assert f("Várj… és figyelj, pl. a szívedre.") == "Várj… és figyelj, pl. a szívedre."
    assert f("Március 5. körül lassíts.") == "Március 5. körül lassíts."
    assert f("A Nap-Hold kapcsolat jó.") == "A Nap-Hold kapcsolat jó."
    assert f("Az Ikrek szülötte vagy.") == "Az Ikrek szülötte vagy."
    assert "Skorpióban járó" in agents.with_lang("x", "hu") and "Skorpióban járó" not in agents.with_lang("x", "it")


def test_zwoelf_zeichen_zwoelf_themen():
    for tag in ("2026-12-26", "2026-12-27"):
        texte = {public_content._eigener_blick(s, tag) for s in public_content.SIGN_KEYS}
        assert len({t.split("\n")[1] for t in texte}) == 12 and len({t.split("\n")[2] for t in texte}) == 12


def test_chat_denken_und_werkzeug_in_der_sprache(monkeypatch):
    denken = NS(type="thinking", thinking="", signature="sig")
    werkzeug = NS(type="tool_use", id="t1", name="get_transits", input={"days": 7})
    antworten = [NS(content=[denken, werkzeug], stop_reason="tool_use"),
                 NS(content=[NS(type="text", text="A Bak-Nap ma segít.")], stop_reason="end_turn")]
    anfragen = []

    async def create(**kw):
        anfragen.append({**kw, "messages": list(kw["messages"])})
        return antworten[len(anfragen) - 1]
    monkeypatch.setattr(chat, "_get_client", lambda: NS(messages=NS(create=create)))
    r = asyncio.run(chat.chat_turn(OHNE, [], [], "Mikor jó randizni?", lang="hu"))
    assert r["ok"] and r["data"]["reply"] == "A Bakban álló Nap ma segít."
    m = anfragen[1]["messages"]
    assert m[1]["content"][0] is denken                       # Denk-Block unveraendert zurueck
    daten = m[2]["content"][0]["content"]
    assert "PERIOD:" in daten and "Szaturnusz" in daten and "Jungfrau" not in daten
    assert anfragen[0]["max_tokens"] > 1500                   # Platz fuers Mitdenken


def test_chat_werkzeuge_alle_sprachen():
    anna, ben = MIT, {**OHNE, "name": "Ben", "year": 1988}
    for lang in ("de", "en", "hu", "it"):
        for name, args in (("get_transits", {}), ("get_transits", {"date": "2027-01-05", "days": 30}),
                           ("get_synastry", {"person": "Ben"}), ("get_person_chart", {"person": "Ben"})):
            r = chat._exec_tool(name, args, anna, [ben], lang)
            assert r["ok"], (name, r)
            if lang == "hu":
                assert not [x for x in ("Jungfrau", "Sonne", "Aszendent", "Löwe") if x in json.dumps(r, ensure_ascii=False)]
    assert chat._exec_tool("get_transits", {"date": "morgen", "days": 7}, anna, [], "hu")["ok"] is False
    assert chat._exec_tool("get_synastry", {"person": "Zoe"}, anna, [], "hu")["ok"] is False


def test_chat_deutsche_reste_werden_korrigiert(monkeypatch):
    antworten = [NS(content=[NS(type="text", text="Ma a Hold segít, und figyelj a szívedre.")], stop_reason="end_turn")]

    async def create(**kw):
        return antworten[0]
    lektorat_aufrufe = []

    async def claude(system, text, **kw):
        lektorat_aufrufe.append(text)
        return '{"korrekturen": [{"alt": "segít, und figyelj", "neu": "segít, és figyelj"}]}'
    monkeypatch.setattr(chat, "_get_client", lambda: NS(messages=NS(create=create)))
    import agents
    monkeypatch.setattr(agents, "_call_claude", claude)
    r = asyncio.run(chat.chat_turn(OHNE, [], [], "Mi vár ma rám?", lang="hu"))
    assert r["ok"] and "und" not in r["data"]["reply"].split() and "és figyelj" in r["data"]["reply"]
    assert len(lektorat_aufrufe) == 1


def test_chat_ohne_reste_kein_lektorat(monkeypatch):
    async def create(**kw):
        return NS(content=[NS(type="text", text="Ma a Hold segít, figyelj a szívedre.")], stop_reason="end_turn")

    async def claude(*a, **kw):
        raise AssertionError("kein Lektorat noetig")
    monkeypatch.setattr(chat, "_get_client", lambda: NS(messages=NS(create=create)))
    import agents
    monkeypatch.setattr(agents, "_call_claude", claude)
    r = asyncio.run(chat.chat_turn(OHNE, [], [], "Mi vár ma rám?", lang="hu"))
    assert r["ok"]
