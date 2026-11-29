"""
jahres_jobs.py -- Jahreshoroskop als Hintergrund-Auftrag (wie analysis_jobs) + Speicher.

Gespeichert wird als JSON im privaten Supabase-Storage-Bucket "soraya-dateien"
(<owner>/<person>/jahr-<jahr>-<lang>.json) -- dafuer braucht es keine neue Tabelle.
Das PDF wird bei Bedarf aus dem JSON gerendert (pdf_druck.py).
"""
from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from datetime import date, datetime, timezone

import chart_engine as ce
import jahr as jahr_mod
import jahres_text
import limits
from supabase_client import get_person, get_supabase, person_row_to_engine_person

BUCKET = "soraya-dateien"
PHASEN = ("chart", "himmel", "schreiben", "pruefen", "speichern")
ERWARTET = 180                     # Sekunden (Schreiben + kurze Endredaktion)
AUFRAEUMEN_NACH = 30 * 60

_JOBS: dict[tuple, dict] = {}
PROTOKOLL: deque = deque(maxlen=20)        # letzte Laeufe ohne persoenliche Daten (/public/jahr-status)
TEST_ERGEBNIS: dict = {}
_TASKS: set = set()
_bucket_ok = False


def standard_jahr(heute: date | None = None) -> int:
    """Ab November geht es um das kommende Jahr, sonst um das laufende."""
    heute = heute or datetime.now(timezone.utc).date()
    return heute.year + 1 if heute.month >= 11 else heute.year


def _pfad(owner_id: str, person_id: str, jahr: int, lang: str) -> str:
    return f"{owner_id}/{person_id}/jahr-{jahr}-{lang}.json"


def _bucket():
    global _bucket_ok
    st = get_supabase().storage
    if not _bucket_ok:
        try:
            st.create_bucket(BUCKET, options={"public": False})
        except Exception:  # noqa: BLE001 -- gibt es schon
            pass
        _bucket_ok = True
    return st.from_(BUCKET)


def laden(owner_id: str, person_id: str, jahr: int, lang: str) -> dict | None:
    try:
        roh = _bucket().download(_pfad(owner_id, person_id, jahr, lang))
        return json.loads(roh)
    except Exception:  # noqa: BLE001 -- nicht vorhanden
        return None


def speichern(owner_id: str, person_id: str, jahr: int, lang: str, daten: dict) -> None:
    _bucket().upload(_pfad(owner_id, person_id, jahr, lang), json.dumps(daten, ensure_ascii=False).encode("utf-8"),
                     {"content-type": "application/json", "upsert": "true"})


def _aufraeumen() -> None:
    jetzt = time.time()
    for key, job in list(_JOBS.items()):
        if job["status"] != "laeuft" and jetzt - (job.get("ende") or jetzt) > AUFRAEUMEN_NACH:
            _JOBS.pop(key, None)


def stand(owner_id: str, person_id: str, jahr: int, lang: str) -> dict | None:
    _aufraeumen()
    job = _JOBS.get((str(owner_id), str(person_id), jahr, lang))
    if not job:
        return None
    jetzt = job.get("ende") or time.time()
    return {"status": job["status"], "phase": job["phase"], "phasen": list(PHASEN),
            "vergangen_sekunden": int(jetzt - job["start"]), "erwartet_sekunden": ERWARTET,
            "fehler": job.get("fehler")}


def erstelle_daten(person_row: dict, jahr: int, lang: str) -> tuple[dict, dict, str]:
    """(natal, fakten, fakten_text) -- deterministisch, ohne KI."""
    person = person_row_to_engine_person(person_row)
    natal = ce.compute_natal(person)
    if not natal["ok"]:
        raise RuntimeError(natal.get("error") or "Geburtshoroskop nicht berechenbar")
    fakten = jahr_mod.berechne(natal["data"], jahr)
    return natal["data"], fakten, jahr_mod.als_text(natal["data"], fakten, lang)


def kopf(person_row: dict, natal: dict) -> dict:
    """Was Titelseite und App ueber die Person zeigen."""
    b3 = natal["big_three"]
    zeit = bool((natal.get("meta") or {}).get("time_known", True))
    return {"name": person_row.get("name") or "", "geburtsdatum": str(person_row.get("birth_date") or "")[:10],
            "geburtszeit": str(person_row.get("birth_time") or "")[:5] if zeit else "",
            "geburtsort": person_row.get("birthplace") or "",
            "sonne": b3["sun"]["sign"], "mond": b3["moon"]["sign"], "aszendent": b3["ascendant"]["sign"] if zeit else "",
            "planeten": [{"name": p["name"], "sign": p["sign"], "house": p.get("house") if zeit else None}
                         for p in natal.get("points") or [] if p.get("name") in ("Sun", "Moon", "Venus", "Mars")]}


async def _lauf(key: tuple, owner_id: str, person_id: str, jahr: int, lang: str, test_row: dict | None = None) -> None:
    job = _JOBS[key]
    eintrag = {"start": datetime.now(timezone.utc).isoformat(timespec="seconds"), "lang": lang, "test": bool(test_row),
               "status": "laeuft", "schritte": {}}
    PROTOKOLL.appendleft(eintrag)
    t_phase = [time.time(), job["phase"]]

    def phase(p: str) -> None:
        eintrag["schritte"][t_phase[1]] = round(time.time() - t_phase[0])
        t_phase[0], t_phase[1] = time.time(), p
        job["phase"] = eintrag["phase"] = p

    try:
        row = {"ok": True, "data": test_row} if test_row else get_person(owner_id, person_id)
        if not row["ok"] or not row.get("data"):
            raise RuntimeError(row.get("error") or "Profil nicht gefunden.")
        natal, fakten, text = await asyncio.to_thread(erstelle_daten, row["data"], jahr, lang)
        phase("himmel")
        jahres_text.VERBRAUCH.update(ein=0, aus=0)
        inhalt = jahr_mod.begrenze_werte(await jahres_text.schreibe(text, lang, fortschritt=phase), fakten)
        eintrag["tokens"] = {**jahres_text.VERBRAUCH, "modell": jahres_text.MODEL,
                             "kosten_usd": jahres_text.kosten(jahres_text.VERBRAUCH)}
        phase("speichern")
        if test_row:
            TEST_ERGEBNIS[lang] = {"jahr": jahr, "lang": lang, "kopf": kopf(row["data"], natal), "inhalt": inhalt}
            job.update(status="fertig", phase="fertig", ende=time.time())
            eintrag.update(status="fertig", sekunden=round(job["ende"] - job["start"]))
            return
        daten = {"jahr": jahr, "lang": lang, "person_id": person_id, "kopf": kopf(row["data"], natal),
                 "inhalt": inhalt, "modell": jahres_text.MODEL,
                 "erstellt": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        await asyncio.to_thread(speichern, owner_id, person_id, jahr, lang, daten)
        job.update(status="fertig", phase="fertig", ende=time.time())
        eintrag.update(status="fertig", sekunden=round(job["ende"] - job["start"]))
    except Exception as e:  # noqa: BLE001
        if not test_row:
            limits.release(owner_id, "jahr")
            limits.release("alle", "jahr_gesamt")
        job.update(status="fehler", ende=time.time(), fehler=f"{type(e).__name__}: {e}"[:300])
        eintrag.update(status="fehler", sekunden=round(job["ende"] - job["start"]), fehler=job["fehler"])
        print(f"[Jahr] FEHLER: {job['fehler']}", flush=True)


def starten(owner_id: str, person_id: str, jahr: int, lang: str) -> dict:
    _aufraeumen()
    key = (str(owner_id), str(person_id), jahr, lang)
    laufend = _JOBS.get(key)
    if laufend and laufend["status"] == "laeuft":
        return stand(owner_id, person_id, jahr, lang)
    limits.reserve(owner_id, "jahr")
    try:
        limits.reserve("alle", "jahr_gesamt")
    except Exception:
        limits.release(owner_id, "jahr")
        raise
    _JOBS[key] = {"status": "laeuft", "phase": "chart", "start": time.time()}
    task = asyncio.get_running_loop().create_task(_lauf(key, str(owner_id), str(person_id), jahr, lang))
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)
    return stand(owner_id, person_id, jahr, lang)


TEST_PERSON = {"id": "muster", "name": "Anna", "birth_date": "1985-01-14", "birth_time": "08:30:00", "time_known": True,
               "birthplace": "Budapest", "lat": 47.4979, "lng": 19.0402, "tz_str": "Europe/Budapest"}


def test_starten(lang: str, person: dict | None = None) -> dict:
    """Probelauf mit der erfundenen Muster-Person (nichts wird gespeichert), gedeckelt ueber LIMIT_JAHR_TEST."""
    key = ("test", "muster", standard_jahr(), lang)
    laufend = _JOBS.get(key)
    if laufend and laufend["status"] == "laeuft":
        return stand("test", "muster", standard_jahr(), lang)
    limits.reserve("test", "jahr_test")
    _JOBS[key] = {"status": "laeuft", "phase": "chart", "start": time.time()}
    task = asyncio.get_running_loop().create_task(_lauf(key, "test", "muster", standard_jahr(), lang, test_row=person or TEST_PERSON))
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)
    return stand("test", "muster", standard_jahr(), lang)
