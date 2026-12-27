"""27.12.2026: weitere Person loeschen -- nur eigene, nie das eigene Profil."""
import main
import supabase_client as sc


class DB:
    def __init__(self):
        self.t = {"people": [{"id": "ich", "owner_id": "u1", "is_self": True}, {"id": "test", "owner_id": "u1", "is_self": False},
                             {"id": "fremd", "owner_id": "u2", "is_self": False}],
                  "synastries": [{"owner_id": "u1", "person_a_id": "ich", "person_b_id": "test"},
                                 {"owner_id": "u1", "person_a_id": "ich", "person_b_id": "andere"}],
                  "horoscopes": [], "analyses": [{"owner_id": "u1", "person_id": "test"}, {"owner_id": "u1", "person_id": "ich"}],
                  "invites": []}

    def table(self, name):
        return Q(self.t, name)


class Q:
    def __init__(self, t, name):
        self.t, self.name, self.f, self.weg = t, name, [], False

    def select(self, *_):
        return self

    def limit(self, *_):
        return self

    def delete(self):
        self.weg = True
        return self

    def eq(self, k, v):
        self.f.append((k, v))
        return self

    def execute(self):
        treffer = [r for r in self.t[self.name] if all(r.get(k) == v for k, v in self.f)]
        if self.weg:
            self.t[self.name] = [r for r in self.t[self.name] if r not in treffer]
        return type("R", (), {"data": treffer})()


def test_person_loeschen(client, monkeypatch):
    db = DB()
    monkeypatch.setattr(sc, "get_supabase", lambda: db)
    assert client.post("/mobile/people/delete", json={"person_id": "test"}).status_code in (401, 403)
    main.app.dependency_overrides[main.get_current_supabase_user] = lambda: {"id": "u1"}
    try:
        weg = lambda i: client.post("/mobile/people/delete", json={"person_id": i}).json()["ok"]   # noqa: E731
        assert weg("test") is True
        assert weg("test") is False and weg("fremd") is False and weg("ich") is False
    finally:
        main.app.dependency_overrides.clear()
    assert [p["id"] for p in db.t["people"]] == ["ich", "fremd"]
    assert [s["person_b_id"] for s in db.t["synastries"]] == ["andere"]
    assert [a["person_id"] for a in db.t["analyses"]] == ["ich"]
