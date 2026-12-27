"""
supabase_client.py
Supabase-Anbindung fuer Soraya.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from supabase import Client, create_client

_SUPABASE: Optional[Client] = None


def _ok(data: Any = None) -> dict:
    return {"ok": True, "data": data}


def _err(msg: str) -> dict:
    return {"ok": False, "error": msg}


def _response_data(resp) -> Any:
    return getattr(resp, "data", None)


def get_supabase() -> Client:
    global _SUPABASE
    if _SUPABASE is None:
        url = os.environ.get("SUPABASE_URL")
        key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        if not url:
            raise RuntimeError("SUPABASE_URL ist nicht gesetzt.")
        if not key:
            raise RuntimeError("SUPABASE_SERVICE_ROLE_KEY ist nicht gesetzt.")
        _SUPABASE = create_client(url, key)
    return _SUPABASE


def db_health() -> dict:
    try:
        resp = get_supabase().table("profiles").select("id").limit(1).execute()
        return _ok({
            "service": "supabase",
            "connected": True,
            "profiles_checked": len(_response_data(resp) or []),
        })
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def _birth_date_from_person(person: dict) -> str:
    return date(int(person["year"]), int(person["month"]), int(person["day"])).isoformat()


def _birth_time_from_person(person: dict) -> Optional[str]:
    if person.get("hour") is None:
        return None
    hour = int(person.get("hour") or 0)
    minute = int(person.get("minute") or 0)
    return f"{hour:02d}:{minute:02d}:00"


def _target_date_from_iso(value: Optional[str]) -> str:
    if not value:
        return datetime.now(timezone.utc).date().isoformat()
    return str(value)[:10]


def _parse_birth_date(value: str) -> tuple[int, int, int]:
    d = date.fromisoformat(str(value)[:10])
    return d.year, d.month, d.day


def _parse_birth_time(value: Optional[str], time_known: bool) -> tuple[Optional[int], Optional[int]]:
    if not time_known or not value:
        return None, None
    parts = str(value).split(":")
    return int(parts[0]), int(parts[1])


def person_row_to_engine_person(row: dict) -> dict:
    year, month, day = _parse_birth_date(row["birth_date"])
    hour, minute = _parse_birth_time(row.get("birth_time"), bool(row.get("time_known", True)))
    return {
        "name": row.get("name") or "Unbenannt",
        "year": year,
        "month": month,
        "day": day,
        "hour": hour,
        "minute": minute,
        "birthplace": row.get("birthplace"),
        "lat": row.get("lat"),
        "lng": row.get("lng"),
        "tz_str": row.get("tz_str"),
    }


def create_person(owner_id: str, person: dict, *, chart_json: Optional[dict] = None,
                  is_self: bool = False, relation: Optional[str] = None) -> dict:
    try:
        payload = {
            "owner_id": owner_id,
            "name": person.get("name") or "Unbenannt",
            "is_self": is_self,
            "relation": relation,
            "birth_date": _birth_date_from_person(person),
            "birth_time": _birth_time_from_person(person),
            "time_known": bool(person.get("hour") is not None),
            "birthplace": person.get("birthplace") or person.get("resolved_place"),
            "lat": person.get("lat"),
            "lng": person.get("lng"),
            "tz_str": person.get("tz_str"),
            "chart_json": chart_json,
        }

        # Stabilitaet: Das eigene Profil soll nicht dupliziert werden.
        # Es existiert genau EIN Self-Profil: das neueste wird aktualisiert,
        # eventuelle alte Duplikate (aus frueheren Speichervorgaengen) werden geloescht.
        if is_self:
            existing_resp = (get_supabase()
                             .table("people")
                             .select("id,created_at")
                             .eq("owner_id", owner_id)
                             .eq("is_self", True)
                             .order("created_at", desc=True)
                             .execute())
            existing_rows = _response_data(existing_resp) or []
            if existing_rows:
                person_id = existing_rows[0]["id"]  # neuestes behalten
                # alte Duplikate entfernen, damit Laden/Speichern immer dasselbe Profil treffen
                old_ids = [r["id"] for r in existing_rows[1:] if r.get("id")]
                for old_id in old_ids:
                    try:
                        (get_supabase().table("people")
                         .delete()
                         .eq("owner_id", owner_id)
                         .eq("id", old_id)
                         .execute())
                    except Exception:
                        pass
                update_payload = {k: v for k, v in payload.items() if k != "owner_id"}
                resp = (get_supabase()
                        .table("people")
                        .update(update_payload)
                        .eq("owner_id", owner_id)
                        .eq("id", person_id)
                        .execute())
                rows = _response_data(resp) or []
                return _ok(rows[0] if rows else {**payload, "id": person_id})

        resp = get_supabase().table("people").insert(payload).execute()
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def get_people(owner_id: str) -> dict:
    try:
        resp = (get_supabase()
                .table("people")
                .select("*")
                .eq("owner_id", owner_id)
                .order("created_at", desc=False)
                .execute())
        return _ok(_response_data(resp) or [])
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def get_person(owner_id: str, person_id: str) -> dict:
    try:
        resp = (get_supabase()
                .table("people")
                .select("*")
                .eq("owner_id", owner_id)
                .eq("id", person_id)
                .limit(1)
                .execute())
        rows = _response_data(resp) or []
        if not rows:
            return _err("Person nicht gefunden. Bitte owner_id und person_id pruefen.")
        return _ok(rows[0])
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def delete_person(owner_id: str, person_id: str) -> dict:
    """Loescht EINE weitere Person (nie das eigene Profil) samt Vergleichen, Horoskopen und Analysen."""
    person = get_person(owner_id, person_id)
    if not person["ok"]:
        return person
    row = person["data"]
    if row.get("is_self") or str(row.get("relation") or "").lower() == "self":
        return _err("Das eigene Profil kann hier nicht geloescht werden.")
    try:
        sb = get_supabase()
        for table, spalte in (("synastries", "person_a_id"), ("synastries", "person_b_id"), ("horoscopes", "person_id"),
                              ("analyses", "person_id"), ("invites", "person_id")):
            sb.table(table).delete().eq("owner_id", owner_id).eq(spalte, person_id).execute()
        sb.table("people").delete().eq("owner_id", owner_id).eq("id", person_id).execute()
        return _ok({"person_id": person_id})
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def get_latest_analysis(owner_id: str, person_id: str, lang: str = "de") -> dict:
    """Liest die neueste gespeicherte Analyse (in dieser Sprache), damit Claude-Kosten nicht doppelt entstehen."""
    try:
        resp = (get_supabase()
                .table("analyses")
                .select("*")
                .eq("owner_id", owner_id)
                .eq("person_id", person_id)
                .eq("lang", lang)
                .order("created_at", desc=True)
                .limit(1)
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def save_analysis(owner_id: str, person_id: str, analysis_result: dict, lang: str = "de") -> dict:
    try:
        data = analysis_result.get("data", analysis_result)
        payload = {
            "owner_id": owner_id,
            "person_id": person_id,
            "reading": data.get("reading") or "",
            "sections": data.get("sections"),
            "model": data.get("model"),
            "lang": lang,
        }
        resp = get_supabase().table("analyses").insert(payload).execute()
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


HOROSCOPE_DETAIL_FIELDS = ("fokus", "liebe", "beruf", "ritual", "affirmation")


def get_cached_horoscope(owner_id: str, person_id: str, period: str, since_date: str,
                         lang: str = "de") -> dict:
    """
    Kostenbremse: liefert ein bereits erzeugtes Horoskop fuer denselben Zeitraum
    (daily = heute, weekly = diese Woche, monthly = dieser Monat) oder None.
    Nur Zeilen mit details zaehlen, damit alle Felder angezeigt werden koennen.
    """
    try:
        resp = (get_supabase()
                .table("horoscopes")
                .select("*")
                .eq("owner_id", owner_id)
                .eq("person_id", person_id)
                .eq("period", period)
                .eq("lang", lang)
                .gte("target_date", since_date)
                .not_.is_("details", "null")
                .order("target_date", desc=True)
                .limit(1)
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def save_horoscope(owner_id: str, person_id: str, horoscope_result: dict,
                   *, target_date: Optional[str] = None) -> dict:
    try:
        data = horoscope_result.get("data", horoscope_result)
        payload = {
            "owner_id": owner_id,
            "person_id": person_id,
            "period": data.get("period", "daily"),
            "target_date": target_date or _target_date_from_iso(data.get("at_utc")),
            "stimmung": data.get("stimmung"),
            "body": data.get("text"),
            "tipp": data.get("tipp"),
            "transits_used": data.get("transits_used"),
            "model": data.get("model"),
            # Zusatzfelder, damit ein gecachtes Horoskop vollstaendig angezeigt wird.
            "details": {k: data.get(k) for k in HOROSCOPE_DETAIL_FIELDS},
            "lang": data.get("lang") or "de",
        }
        resp = (get_supabase()
                .table("horoscopes")
                .upsert(payload, on_conflict="person_id,period,target_date,lang")
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def save_synastry(owner_id: str, person_a_id: str, person_b_id: str,
                  synastry_result: dict, *, reading: Optional[str] = None) -> dict:
    try:
        data = synastry_result.get("data", synastry_result)
        score = data.get("score") or {}
        payload = {
            "owner_id": owner_id,
            "person_a_id": person_a_id,
            "person_b_id": person_b_id,
            "score_value": score.get("value"),
            "score": score,
            "aspects": data.get("aspects"),
            "summary": data.get("summary"),
            "reading": reading,
        }
        resp = (get_supabase()
                .table("synastries")
                .upsert(payload, on_conflict="person_a_id,person_b_id")
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def get_synastry(owner_id: str, person_a_id: str, person_b_id: str) -> dict:
    """Gespeicherte Synastrie eines Paares (oder None)."""
    try:
        resp = (get_supabase()
                .table("synastries")
                .select("*")
                .eq("owner_id", owner_id)
                .eq("person_a_id", person_a_id)
                .eq("person_b_id", person_b_id)
                .limit(1)
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def update_person_chart(owner_id: str, person_id: str, chart_json: dict) -> dict:
    """Speichert ein neu berechnetes Radix an der Person (Cache fuer /mobile/chart)."""
    try:
        resp = (get_supabase()
                .table("people")
                .update({"chart_json": chart_json})
                .eq("owner_id", owner_id)
                .eq("id", person_id)
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def get_sign_horoscope(sign: str, target_date: str, lang: str = "de") -> dict:
    """Allgemeines Sternzeichen-Tageshoroskop (Schnellstart ohne Login)."""
    try:
        resp = (get_supabase()
                .table("sign_horoscopes")
                .select("*")
                .eq("sign", sign)
                .eq("target_date", target_date)
                .eq("lang", lang)
                .limit(1)
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def get_latest_sign_horoscope(sign: str, before_date: str, lang: str = "de") -> dict:
    """Juengstes gespeichertes Sternzeichen-Horoskop VOR before_date (Ersatz, falls heute nichts klappt)."""
    try:
        resp = (get_supabase()
                .table("sign_horoscopes")
                .select("*")
                .eq("sign", sign)
                .eq("lang", lang)
                .lt("target_date", before_date)
                .order("target_date", desc=True)
                .limit(1)
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def save_sign_horoscope(row: dict) -> dict:
    try:
        resp = (get_supabase()
                .table("sign_horoscopes")
                .upsert(row, on_conflict="sign,target_date,lang")
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else row)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def increment_public_usage(kind: str) -> None:
    """Anonymer Tageszaehler (nur Anzahl). Fehler werden ignoriert."""
    try:
        get_supabase().rpc("increment_public_usage", {"p_kind": kind}).execute()
    except Exception:
        pass


def agent_statistik(tage: int, ignorieren: list[str]) -> dict:
    """Zusammengezaehlte App-Zahlen fuer den Soraya-Agent (keine Personendaten)."""
    try:
        resp = get_supabase().rpc(
            "agent_statistik", {"p_tage": int(tage), "p_ignorieren": ignorieren}
        ).execute()
        daten = _response_data(resp)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")
    # Wirkung pro Link (eigene Funktion; fehlt sie noch, bleibt der Rest nutzbar)
    try:
        quellen = get_supabase().rpc(
            "agent_quellen", {"p_tage": int(tage), "p_ignorieren": ignorieren}
        ).execute()
        quellen = _response_data(quellen)
    except Exception:
        quellen = {}
    if isinstance(daten, dict):
        daten = {**daten, "quellen": quellen if isinstance(quellen, dict) else {}}
        _schnellstart_ergaenzen(daten, tage)
        daten["stunden"] = _stunden(tage)
    return _ok(daten)


def _stunden(tage: int) -> dict:
    """Besuche je Tag und Uhrzeit (Wien): {"2026-10-27": {"09": 3, ...}} aus den Zaehlern "stunde:HH"."""
    try:
        seit = (datetime.now(timezone.utc).date() - timedelta(days=int(tage))).isoformat()
        resp = (get_supabase().table("public_usage").select("day,kind,n")
                .like("kind", "stunde:%").gte("day", seit).execute())
    except Exception:
        return {}
    out: dict = {}
    for z in _response_data(resp) or []:
        stunde = str(z.get("kind") or "")[7:]
        if len(stunde) == 2 and stunde.isdigit():
            out.setdefault(str(z.get("day"))[:10], {})[stunde] = int(z.get("n") or 0)
    return out


def _schnellstart_ergaenzen(daten: dict, tage: int) -> None:
    """Gaeste ohne Konto stehen nicht in app_events -- ihre Schnellstarts zaehlt nur der anonyme
    Tageszaehler (public_usage). Damit "Schnellstart berechnet" nicht fast immer 0 ist, kommen diese
    Zaehler dazu: quickstart_done (App), preview (Sonne/Mond, App und Landingpage) und horoskop_gelesen (Landingpage)."""
    try:
        seit = (datetime.now(timezone.utc).date() - timedelta(days=int(tage))).isoformat()
        resp = (get_supabase().table("public_usage").select("day,kind,n")
                .in_("kind", ["quickstart_done", "preview", "horoskop_gelesen"]).gte("day", seit).execute())
        zaehler: dict = {}
        for z in _response_data(resp) or []:
            zaehler.setdefault(str(z.get("day"))[:10], {})[z.get("kind")] = int(z.get("n") or 0)
    except Exception:
        return
    for t in daten.get("tage") or []:
        z = zaehler.get(str(t.get("datum"))[:10], {})
        t["schnellstart_berechnet"] = max(int(t.get("schnellstart_berechnet") or 0), z.get("quickstart_done", 0))
        # Gratis ausprobiert: Sonne/Mond berechnet oder ein Tageshoroskop auf der Landingpage gelesen
        t["gratis_tests"] = z.get("preview", 0) + z.get("horoskop_gelesen", 0)


def get_self_person(owner_id: str) -> dict:
    """Neuestes eigenes Profil (is_self) eines Nutzers oder None."""
    try:
        resp = (get_supabase()
                .table("people")
                .select("*")
                .eq("owner_id", owner_id)
                .eq("is_self", True)
                .order("created_at", desc=True)
                .limit(1)
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def get_invite_for_owner(owner_id: str, person_id: str) -> dict:
    try:
        resp = (get_supabase()
                .table("invites")
                .select("*")
                .eq("owner_id", owner_id)
                .eq("person_id", person_id)
                .limit(1)
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def create_invite(owner_id: str, person_id: str, code: str) -> dict:
    try:
        resp = (get_supabase()
                .table("invites")
                .insert({"code": code, "owner_id": owner_id, "person_id": person_id})
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else {"code": code})
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def get_invite_with_person(code: str) -> dict:
    """Einladung + Person der einladenden Nutzerin (nur fuers Backend)."""
    try:
        resp = (get_supabase()
                .table("invites")
                .select("code,owner_id,person_id,uses")
                .eq("code", code)
                .limit(1)
                .execute())
        rows = _response_data(resp) or []
        if not rows:
            return _ok(None)
        invite = rows[0]
        person = get_person(invite["owner_id"], invite["person_id"])
        if not person["ok"]:
            return _ok(None)
        return _ok({"invite": invite, "person": person["data"]})
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def increment_invite_uses(code: str, current: int) -> None:
    try:
        get_supabase().table("invites").update({"uses": int(current or 0) + 1}).eq("code", code).execute()
    except Exception:
        pass


def create_conversation(owner_id: str, title: Optional[str] = None) -> dict:
    try:
        payload = {"owner_id": owner_id, "title": title or "Neue Soraya-Unterhaltung"}
        resp = get_supabase().table("conversations").insert(payload).execute()
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def save_message(owner_id: str, conversation_id: str, role: str, content: str,
                 tools_used: Optional[list] = None) -> dict:
    try:
        payload = {
            "owner_id": owner_id,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "tools_used": tools_used,
        }
        resp = get_supabase().table("messages").insert(payload).execute()
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else None)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def get_conversation_messages(owner_id: str, conversation_id: str, *, limit: int = 50) -> dict:
    """Laedt die letzten Chat-Nachrichten fuer eine Unterhaltung."""
    try:
        safe_limit = max(1, min(int(limit or 50), 100))
        resp = (get_supabase()
                .table("messages")
                .select("*")
                .eq("owner_id", owner_id)
                .eq("conversation_id", conversation_id)
                .order("created_at", desc=True)
                .limit(safe_limit)
                .execute())
        rows = list(_response_data(resp) or [])
        rows.reverse()
        return _ok(rows)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def get_profile_memory(owner_id: str) -> dict:
    """Laedt Soraya-Memory fuer den eingeloggten User. Fällt weich auf None zurück."""
    try:
        resp = (get_supabase()
                .table("profiles")
                .select("memory")
                .eq("id", owner_id)
                .limit(1)
                .execute())
        rows = _response_data(resp) or []
        if not rows:
            return _ok(None)
        return _ok(rows[0].get("memory"))
    except Exception:
        # Memory darf den Chat nicht crashen, falls die Spalte/Tabelle noch nicht perfekt ist.
        return _ok(None)


def update_profile_memory(owner_id: str, memory: Any) -> dict:
    """Speichert Soraya-Memory. Wenn die Tabelle/Spalte fehlt, bleibt die App trotzdem stabil."""
    try:
        # profiles hat keine Spalte updated_at -- frueher scheiterte jedes Speichern daran.
        payload = {
            "id": owner_id,
            "memory": memory,
        }
        resp = (get_supabase()
                .table("profiles")
                .upsert(payload, on_conflict="id")
                .execute())
        rows = _response_data(resp) or []
        return _ok(rows[0] if rows else payload)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def delete_account(owner_id: str) -> dict:
    """
    Loescht ALLE Daten eines Users und danach den Auth-Account selbst.

    Reihenfolge ist FK-sicher: zuerst abhaengige Tabellen (messages, synastries,
    horoscopes, analyses), dann conversations und people, dann profiles,
    zuletzt der Supabase-Auth-User via Admin-API (benoetigt service_role).

    Rueckgabe enthaelt, was geloescht wurde, damit der Client es bestaetigen kann.
    """
    try:
        sb = get_supabase()
        deleted: dict[str, str] = {}

        # 1) Tabellen, die auf people/conversations verweisen
        for table in ("messages", "synastries", "horoscopes", "analyses"):
            try:
                sb.table(table).delete().eq("owner_id", owner_id).execute()
                deleted[table] = "ok"
            except Exception as e:
                deleted[table] = f"{type(e).__name__}: {e}"

        # 2) conversations und people
        for table in ("conversations", "people"):
            try:
                sb.table(table).delete().eq("owner_id", owner_id).execute()
                deleted[table] = "ok"
            except Exception as e:
                deleted[table] = f"{type(e).__name__}: {e}"

        # 3) profiles (Primaerschluessel = id = owner_id)
        try:
            sb.table("profiles").delete().eq("id", owner_id).execute()
            deleted["profiles"] = "ok"
        except Exception as e:
            deleted["profiles"] = f"{type(e).__name__}: {e}"

        # 4) Auth-Account (unwiderruflich, braucht service_role)
        try:
            sb.auth.admin.delete_user(owner_id)
            deleted["auth_user"] = "ok"
        except Exception as e:
            # Daten sind bereits weg; Auth-Loeschung meldet den Fehler transparent.
            return _err(f"Daten geloescht, aber Auth-Account nicht: {type(e).__name__}: {e}")

        return _ok({"deleted": deleted})
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")
