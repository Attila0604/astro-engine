"""Jahreshoroskop: Himmel rechnen, Text (Claude als Attrappe), Speicher, PDF, Endpunkte."""
import asyncio
import json
import os
from datetime import date

import pytest

import chart_engine as ce
import jahr
import jahres_jobs
import jahres_text
import limits
import main
import pdf_druck

ANNA = {"name": "Anna", "year": 1985, "month": 1, "day": 14, "hour": 8, "minute": 30, "lat": 47.4979, "lng": 19.0402}
ROW = {"id": "p1", "name": "Anna", "birth_date": "1985-01-14", "birth_time": "08:30:00", "time_known": True,
       "birthplace": "Budapest, Magyarország", "lat": 47.4979, "lng": 19.0402, "tz_str": "Europe/Budapest"}


@pytest.fixture(scope="module")
def natal():
    n = ce.compute_natal(ANNA)
    assert n["ok"]
    return n["data"]


def test_himmel_2027_stimmt(natal):
    f = jahr.berechne(natal, 2027)
    fins = {(x["datum"].isoformat(), x["art"], x["typ"]) for x in f["finsternisse"]}
    assert ("2027-02-06", "sonne", "ringfoermig") in fins and ("2027-08-02", "sonne", "total") in fins
    assert any(r["planet"] == "Mercury" and r["von"].isoformat().startswith("2027-02-1") for r in f["rueckwaerts"])
    assert any(w["planet"] == "Jupiter" and w["zeichen"] == "Vir" and w["datum"].month == 7 for w in f["wechsel"])
    neu = [p for p in f["mondphasen"] if p["art"] == "neu"]
    assert neu[0]["datum"] == date(2027, 1, 7) and neu[0]["zeichen"] == "Cap" and len(f["mondphasen"]) == 25
    assert any(t["planet"] == "Jupiter" and t["ziel"] == "sun" and t["aspekt"] == "trine" for t in f["transite"])
    assert any(b["ziel"] == "ascendant" and b.get("typ") == "ringfoermig" for b in f["beruehrt"])
    # Gutachten 29.11.: Pluto im Quadrat zum Geburts-Pluto, Uranus auf dem IC, keine doppelte MC-Opposition
    assert any(t["planet"] == "Pluto" and t["ziel"] == "pluto" and t["aspekt"] == "square" for t in f["transite"])
    assert any(t["planet"] == "Uranus" and t["ziel"] == "imum_coeli" for t in f["transite"])
    assert not any(t["ziel"] == "medium_coeli" and t["aspekt"] == "opposition" for t in f["transite"])
    text = jahr.als_text(natal, f, "hu")
    assert "Vízöntő" in text and "Jupiter" in text and "Wassermann" not in text and "2027-08-02" in text


def test_ohne_geburtszeit_keine_achsen(natal):
    ohne = {**natal, "meta": {**natal["meta"], "time_known": False}}
    assert "ascendant" not in jahr.natal_punkte(ohne) and jahr.haus_von(100, ohne) is None


def _monat(i):
    return {"wort": f"Wort {i}", "himmel": "Der Mond …", "liebe": "l", "arbeit": "a", "tipp": "t", "tag": "7. Januar – Neumond",
            "werte": {"liebe": 2, "arbeit": 3, "energie": 1}}


INHALT = {"titel": "Das Jahr der Verbindung", "einleitung": "E", "themen": [{"titel": f"T{i}", "text": "x"} for i in range(3)],
          "sternstunden": [{"wann": "6. Februar", "text": "Neubeginn"}], "langsam": [{"wann": "11. Februar – 5. März", "text": ""}],
          "langsam_hinweis": "Lies alles zweimal.", "monate": [_monat(i) for i in range(12)], "schluss_titel": "S",
          "schluss": "Gute Reise."}


def test_text_zwei_durchgaenge_und_namen(monkeypatch):
    aufrufe = []

    async def fake(system, nutzer, max_tokens=32000, schema=None, effort=None):
        aufrufe.append((system, nutzer))
        if len(aufrufe) == 2:                       # Endredaktion: Korrekturliste, mit deutschem Rest
            return {"korrekturen": [{"alt": "Das Jahr der Verbindung", "neu": "A Jungfrau éve"}]}
        return json.loads(json.dumps(INHALT))

    monkeypatch.setattr(jahres_text, "_json", fake)
    phasen = []
    d = asyncio.run(jahres_text.schreibe("SKY", "hu", fortschritt=phasen.append))
    assert len(aufrufe) == 2 and "SKY DATA" in aufrufe[1][1] and "final editor" in aufrufe[1][0]
    assert phasen == ["schreiben", "pruefen"] and "Jungfrau" not in d["titel"] and "Szűz" in d["titel"]


def test_unvollstaendig_zweiter_versuch(monkeypatch):
    antworten = [{**INHALT, "monate": INHALT["monate"][:11]}, INHALT]

    async def fake(system, nutzer, max_tokens=32000, schema=None, effort=None):
        return antworten.pop(0) if schema is None else {"korrekturen": []}

    monkeypatch.setattr(jahres_text, "_json", fake)
    assert len(asyncio.run(jahres_text.schreibe("SKY", "de"))["monate"]) == 12 and not antworten


def test_pdf_jahr_und_radix(natal):
    daten = {"jahr": 2027, "lang": "de", "kopf": jahres_jobs.kopf(ROW, natal), "inhalt": INHALT}
    html = pdf_druck.jahr_html(daten)
    assert "Steinbock" in html and "Januar" in html and "Dezember" in html and "für Anna" in html
    pdf = pdf_druck.als_pdf(html)
    assert pdf[:5] == b"%PDF-" and len(pdf) > 20000
    r = pdf_druck.radix_html(jahres_jobs.kopf(ROW, natal), "## Persönlichkeit\nText **fett**.\n\nZweiter Absatz.",
                             [{"name": "Sun", "sign": "Cap", "house": 12}], "it")
    assert "<h3>Persönlichkeit</h3>" in r and "**" not in r and "Capricorno" in r
    assert pdf_druck.datum_text("1985-01-14", "hu") == "1985. január 14." and pdf_druck.datum_text("1985-01-14", "en") == "14 January 1985"


def test_standard_jahr():
    assert jahres_jobs.standard_jahr(date(2026, 11, 28)) == 2027 and jahres_jobs.standard_jahr(date(2027, 3, 1)) == 2027


class FakeStorage:
    def __init__(self):
        self.dateien = {}

    def download(self, pfad):
        if pfad not in self.dateien:
            raise RuntimeError("not found")
        return self.dateien[pfad]

    def upload(self, pfad, daten, opts=None):
        self.dateien[pfad] = daten


@pytest.fixture
def api(monkeypatch):
    from fastapi.testclient import TestClient
    st = FakeStorage()
    monkeypatch.setattr(jahres_jobs, "_bucket", lambda: st)
    monkeypatch.setattr(main, "get_person", lambda o, p: {"ok": True, "data": ROW if p == "p1" else None})
    monkeypatch.setattr(jahres_jobs, "get_person", lambda o, p: {"ok": True, "data": ROW})

    async def fake_schreibe(text, lang, fortschritt=None):
        assert "YEAR 2027" in text
        return INHALT

    monkeypatch.setattr(jahres_text, "schreibe", fake_schreibe)
    monkeypatch.setenv("JAHR_AKTIV", "1")
    main.app.dependency_overrides[main.get_current_supabase_user] = lambda: {"id": "u1"}
    limits.reset()
    with TestClient(main.app) as c:
        yield c, st
    main.app.dependency_overrides.clear()


def test_endpunkte_start_status_pdf(api, monkeypatch):
    c, st = api
    monkeypatch.setattr(jahres_jobs, "standard_jahr", lambda heute=None: 2027)
    assert c.get("/mobile/jahr/pdf?person_id=p1&lang=de").status_code == 404
    r = c.post("/mobile/jahr/start", json={"person_id": "p1", "lang": "de"}).json()
    assert r["ok"] and r["data"]["status"] == "laeuft" and r["data"]["jahr"] == 2027
    for _ in range(100):
        s = c.get("/mobile/jahr/status?person_id=p1&lang=de").json()["data"]
        if s["status"] != "laeuft":
            break
        import time
        time.sleep(0.05)
    assert s["status"] == "fertig" and s["horoskop"]["inhalt"]["titel"] == INHALT["titel"]
    assert "u1/p1/jahr-2027-de.json" in st.dateien
    again = c.post("/mobile/jahr/start", json={"person_id": "p1", "lang": "de"}).json()["data"]
    assert again["status"] == "fertig" and again["source"] == "cached"
    pdf = c.get("/mobile/jahr/pdf?person_id=p1&lang=de")
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-" and "Soraya-2027-Anna.pdf" in pdf.headers["content-disposition"]
    assert c.post("/mobile/jahr/start", json={"person_id": "x", "lang": "de"}).json()["ok"] is False
    assert c.get("/mobile/jahr/status?person_id=p1&jahr=2031").status_code == 400


def test_muster_pdf(api):
    c, _ = api
    r = c.get("/public/muster/jahr.pdf?lang=hu")
    assert r.status_code == 200 and r.content[:5] == b"%PDF-"


def test_jahr_aus_ohne_schalter(api, monkeypatch):
    c, _ = api
    monkeypatch.setenv("JAHR_AKTIV", "0")
    assert c.post("/mobile/jahr/start", json={"person_id": "p1", "lang": "de"}).json()["ok"] is False


def test_lebensphase_nach_alter_und_harte_phasen():
    """Gutachten 29.11.: Lebensmitte nur mit passendem Alter; harte Phasen nach Staerke; Punkte gedeckelt."""
    eszter = ce.compute_natal({"name": "E", "year": 1996, "month": 4, "day": 2, "hour": 21, "minute": 10,
                               "lat": 47.6875, "lng": 17.6504})["data"]
    f = jahr.berechne(eszter, 2027)
    text = " ".join(f["lebensphase"])
    assert "31" in text and "Saturn return happened last year" in text and "midlife" not in text.replace("NOT a midlife", "")
    erste = jahr.harte_phasen(f)[:3]
    assert ("Saturn", "conjunction", "sun") in [(t["planet"], t["aspekt"], t["ziel"]) for t in erste]
    assert "midlife" not in jahr.als_text(eszter, f, "hu").split("LIFE PHASE")[0].replace("never call anything else a turning point of midlife", "")
    anna = ce.compute_natal(ANNA)["data"]
    assert any("midlife" in x for x in jahr.berechne(anna, 2027)["lebensphase"])
    inhalt = {"monate": [{"werte": {"liebe": 3, "arbeit": 3, "energie": 3}} for _ in range(12)]}
    jahr.begrenze_werte(inhalt, f)
    for k in ("liebe", "arbeit", "energie"):
        assert sum(1 for m in inhalt["monate"] if m["werte"][k] == 3) <= 4
    assert inhalt["monate"][2]["werte"]["energie"] == 2          # Maerz: Saturn auf der Sonne
