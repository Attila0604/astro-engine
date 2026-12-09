"""Genaue Himmelsereignisse fuer den Content-Agenten (Dezember 2026)."""
from datetime import date

import himmelsereignisse as h
import sky


def test_ereignisse_9_dezember_2026():
    e = h.ereignisse(date(2026, 12, 9))
    neu = next(p for p in e["phasen"] if p["phase"] == "new_moon")
    assert neu["exakt"].startswith("2026-12-09T01:5") and neu["zeichen"] == "Sag"
    assert any(p["phase"] == "full_moon" and p["exakt"].startswith("2026-12-24") and p["zeichen"] == "Can" for p in e["phasen"])
    st = {(s["planet"], s["art"]): s for s in e["stationen"]}
    assert st[("Saturn", "direkt")]["exakt"].startswith("2026-12-11") and st[("Jupiter", "rueck")]["zeichen"] == "Leo"
    assert any(i["planet"] == "Sun" and i["zeichen"] == "Cap" and i["exakt"].startswith("2026-12-21") for i in e["ingress"])
    # eng: Merkur-Mars-Quadrat ja, Mars-Jupiter (8 Grad, verschiedene Zeichen) NICHT
    paare = {(a["a"], a["b"], a["aspect"]) for a in e["aspekte"]}
    assert ("Mercury", "Mars", "square") in paare
    assert not any({a["a"], a["b"]} == {"Mars", "Jupiter"} for a in e["aspekte"])
    assert all(a["orb"] <= 1.5 for a in e["aspekte"])
    assert any(m["b"] == "Jupiter" and m["aspect"] == "trine" for m in e["mond_aspekte"])


def test_sky_liefert_ereignisse_und_enge_winkel():
    d = sky.sky_for_day(date(2026, 12, 9))["data"]
    assert d["ereignisse"]["tag"] == "2026-12-09"
    assert not any({a["a"], a["b"]} == {"Mars", "Jupiter"} for a in d["aspects"])
