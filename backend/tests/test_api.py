"""API sui dati mock `tiny`: login, ricerca con lente, profilo, confronto, shortlist, note,
isolamento tra club."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from prospectlens.api.auth import hash_password, login_limiter
from prospectlens.config import SportConfig
from prospectlens.db import models as m
from prospectlens.pipeline.compute import compute
from prospectlens.pipeline.importer import import_provider
from prospectlens.pipeline.sync_config import sync_config
from prospectlens.providers.mock import MockProvider
from tests.conftest import TEST_DB

PASSWORD = "password-di-prova-123"


@pytest.fixture(scope="module")
def ids(cfg: SportConfig) -> Iterator[dict[str, int]]:
    """Database con dati mock calcolati e due club: A (admin + scout) e B (admin)."""
    if not TEST_DB:
        pytest.skip("TEST_DATABASE_URL non impostata (usa `make test`)")
    from alembic import command
    from alembic.config import Config

    os.environ["COOKIE_SECURE"] = "false"  # TestClient usa http
    engine = create_engine(TEST_DB)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    th = cfg.thresholds.model_copy(update={"valid_season_minutes": 450, "min_minutes_sample": 200})
    cfg = cfg.model_copy(update={"thresholds": th})
    with Session(engine) as db:
        sport_id = sync_config(db, cfg)
        import_provider(db, MockProvider(cfg, "tiny", seed=7), sport_id)
        compute(db, sport_id, cfg)
        out = {}
        for slug in ("a", "b"):
            org = m.Organization(name=f"Club {slug.upper()}", slug=slug)
            db.add(org)
            db.flush()
            out[f"org_{slug}"] = org.id
        for key, org, role in (
            ("admin_a", "org_a", "org_admin"),
            ("scout_a", "org_a", "scout"),
            ("admin_b", "org_b", "org_admin"),
        ):
            u = m.AppUser(
                organization_id=out[org],
                email=f"{key}@example.com",
                full_name=key,
                password_hash=hash_password(PASSWORD),
                role=role,
            )
            db.add(u)
            db.flush()
            out[key] = u.id
        for ext in ("case-growth", "case-steady"):
            out[ext] = db.scalar(select(m.Player.id).where(m.Player.ext_id == ext)) or 0
        db.commit()
    yield out
    engine.dispose()


def _client(who: str) -> TestClient:
    from prospectlens.api.main import app

    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": f"{who}@example.com", "password": PASSWORD})
    assert r.status_code == 200, r.text
    return c


def test_login_and_session(ids: dict[str, int]) -> None:
    from prospectlens.api.main import app

    anon = TestClient(app)
    assert anon.get("/api/search").status_code == 401
    bad = anon.post("/api/auth/login", json={"email": "admin_a@example.com", "password": "no"})
    assert bad.status_code == 401
    c = _client("scout_a")
    me = c.get("/api/auth/me").json()
    assert me["role"] == "scout" and me["organization_name"] == "Club A"
    assert c.post("/api/auth/logout").status_code == 204
    assert c.get("/api/auth/me").status_code == 401


def test_login_rate_limit(ids: dict[str, int]) -> None:
    from prospectlens.api.main import app

    anon = TestClient(app)
    codes = [
        anon.post("/api/auth/login", json={"email": "x@example.com", "password": "no"}).status_code
        for _ in range(11)
    ]
    login_limiter._hits.clear()
    assert codes[-1] == 429 and codes[0] == 401


def test_search_by_lens(ids: dict[str, int], cfg: SportConfig) -> None:
    c = _client("scout_a")
    r = c.get("/api/search", params={"goal": "growth", "page_size": 100})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] > 0 and body["season_label"]
    items = body["items"]
    assert all(i["age"] <= cfg.age.max_search_age for i in items)
    scores = [i["score"] for i in items]
    ranked = [s for s in scores if s is not None]
    assert ranked == sorted(ranked, reverse=True)
    assert scores[: len(ranked)] == ranked  # senza punteggio in fondo
    first = items[0]
    assert first["score"] == first["lenses"]["growth"]["score"]

    gk = c.get("/api/search", params={"macro": "GK"}).json()["items"]
    assert gk and {i["macro"] for i in gk} == {"GK"}
    by_level = c.get("/api/search", params={"sort": "level"}).json()["items"]
    levels = [i["level"] for i in by_level if i["level"] is not None]
    assert levels == sorted(levels, reverse=True)
    assert c.get("/api/search", params={"sort": "drop table"}).status_code == 422
    promo = c.get("/api/search", params={"sort": "promotion"}).json()["items"]
    probs = [i["promotion_prob"] for i in promo if i["promotion_prob"] is not None]
    assert probs == sorted(probs, reverse=True) and all(0 <= p <= 1 for p in probs)


def test_custom_lens(ids: dict[str, int]) -> None:
    c = _client("scout_a")
    bad = c.get("/api/search", params={"goal": "custom", "w_growth": 50, "w_impact": 10})
    assert bad.status_code == 422
    r = c.get(
        "/api/search",
        params={"goal": "custom", "w_growth": 50, "w_impact": 0, "w_longevity": 50},
    ).json()
    assert r["weights"] == {"growth": 50, "impact": 0, "longevity": 50}
    for i in r["items"]:
        g, lo = i["lenses"]["growth"]["score"], i["lenses"]["longevity"]["score"]
        if g is not None and lo is not None:
            assert i["score"] == pytest.approx((g + lo) / 2)
        elif g is None and lo is not None:
            assert i["score"] == pytest.approx(lo)  # la lente mancante non conta come 0


def test_profile_and_compare(ids: dict[str, int]) -> None:
    c = _client("scout_a")
    p = c.get(f"/api/players/{ids['case-growth']}").json()
    assert p["seasons"] and p["seasons"][0]["row"]["player_id"] == ids["case-growth"]
    latest = p["seasons"][0]
    assert latest["metrics"] and latest["data_used"]["minutes"] > 0
    assert set(latest["row"]["lenses"]) == {"growth", "impact", "longevity", "jump"}
    assert c.get("/api/players/999999").status_code == 404
    pair = [ids["case-growth"], ids["case-steady"]]
    cmp = c.get("/api/compare", params={"ids": pair}).json()
    assert [d["row"]["player_id"] for d in cmp] == pair


def test_shortlists_are_private_to_the_club(ids: dict[str, int]) -> None:
    a, b = _client("scout_a"), _client("admin_b")
    sl = a.post("/api/shortlists", json={"name": "Terzini U21"}).json()
    url = f"/api/shortlists/{sl['id']}"
    player = {"player_id": ids["case-growth"]}
    assert a.post(f"{url}/items", json=player).status_code == 201
    assert a.post(f"{url}/items", json=player).status_code == 200  # già presente
    assert (
        a.patch(f"{url}/items/{ids['case-growth']}", json={"status": "watched"}).status_code == 200
    )
    detail = a.get(url).json()
    assert detail["items"] == 1 and detail["entries"][0]["status"] == "watched"
    assert detail["entries"][0]["player"]["player_id"] == ids["case-growth"]
    assert a.delete(f"{url}/items/{ids['case-growth']}").status_code == 204
    assert a.post(f"{url}/items", json=player).status_code == 201  # annulla la rimozione
    profile = a.get(f"/api/players/{ids['case-growth']}").json()
    assert profile["shortlist_ids"] == [sl["id"]]

    assert b.get(url).status_code == 404
    assert b.post(f"{url}/items", json=player).status_code == 404
    assert b.delete(url).status_code == 404
    assert sl["id"] not in [s["id"] for s in b.get("/api/shortlists").json()]
    assert b.get(f"/api/players/{ids['case-growth']}").json()["shortlist_ids"] == []
    assert a.delete(url).status_code == 204


def test_notes(ids: dict[str, int]) -> None:
    scout, admin, other = _client("scout_a"), _client("admin_a"), _client("admin_b")
    url = f"/api/players/{ids['case-steady']}/notes"
    note = admin.post(url, json={"body": "Visto dal vivo: ottimo nel gioco aereo."}).json()
    assert note["author_name"] == "admin_a"
    assert [n["id"] for n in scout.get(url).json()] == [note["id"]]
    assert other.get(url).json() == []
    assert scout.patch(f"/api/notes/{note['id']}", json={"body": "x"}).status_code == 403
    assert other.delete(f"/api/notes/{note['id']}").status_code == 404
    mine = scout.post(url, json={"body": "Da rivedere"}).json()
    assert admin.delete(f"/api/notes/{mine['id']}").status_code == 204  # l'admin modera
    assert admin.patch(f"/api/notes/{note['id']}", json={"body": "Aggiornata"}).json()["body"] == (
        "Aggiornata"
    )


def test_org_users(ids: dict[str, int]) -> None:
    scout, admin = _client("scout_a"), _client("admin_a")
    new = {"email": "nuovo@example.com", "full_name": "Nuovo", "password": "x" * 12}
    assert scout.post("/api/org/users", json=new).status_code == 403
    assert admin.post("/api/org/users", json=new | {"password": "corta"}).status_code == 422
    created = admin.post("/api/org/users", json=new).json()
    assert created["role"] == "scout"
    assert admin.post("/api/org/users", json=new).status_code == 409
    emails = {u["email"] for u in admin.get("/api/org/users").json()}
    assert "nuovo@example.com" in emails and "admin_b@example.com" not in emails
    off = admin.patch(f"/api/org/users/{created['id']}", json={"is_active": False}).json()
    assert off["is_active"] is False
    assert _client("admin_b").patch(f"/api/org/users/{created['id']}", json={}).status_code == 404


def test_config(ids: dict[str, int]) -> None:
    cfg = _client("scout_a").get("/api/config").json()
    assert {g["code"] for g in cfg["goals"]} == {"growth", "impact", "longevity", "jump"}
    assert all(mt["description_it"] for mt in cfg["metrics"])
    assert set(cfg["reliability_levels"]) == {"high", "medium", "low"}
    assert cfg["glossary"] and cfg["competitions"] and cfg["seasons"]
    assert cfg["data_mode"] == "demo" and cfg["data_sources"] == ["mock"]
    assert "FB" in cfg["positions"]


# --------------------------------------------------------------------------- fase 7


def _db() -> Session:
    return Session(create_engine(TEST_DB or ""))


def test_saved_searches_and_alerts(ids: dict[str, int], cfg: SportConfig) -> None:
    from prospectlens.pipeline.alerts import TOP_N, generate_alerts

    scout, admin_b = _client("scout_a"), _client("admin_b")
    body = {"name": "Difensori in crescita", "params": {"goal": "growth", "macro": ["DF"]}}
    saved = scout.post("/api/saved-searches", json=body).json()
    assert saved["params"]["goal"] == "growth" and saved["params"]["macro"] == ["DF"]
    assert saved["unread"] == 0  # la prima esecuzione è la base di partenza

    with _db() as db:
        baseline = list(db.scalars(select(m.Alert).where(m.Alert.saved_search_id == saved["id"])))
        assert 0 < len(baseline) <= TOP_N and all(a.read_at is not None for a in baseline)
        gone = baseline[0]  # come se questo giocatore fosse appena entrato nei primi risultati
        pid = gone.player_id
        db.delete(gone)
        db.commit()
        assert generate_alerts(db, cfg) == 1
        assert generate_alerts(db, cfg) == 0  # nessun doppione

    assert scout.get("/api/alerts/unread-count").json() == {"unread": 1}
    [alert] = scout.get("/api/alerts", params={"unread": True}).json()
    assert alert["player_id"] == pid and alert["saved_search_name"] == "Difensori in crescita"
    assert [
        s["unread"] for s in scout.get("/api/saved-searches").json() if s["id"] == saved["id"]
    ] == [1]

    # un altro club non vede né la ricerca né gli avvisi, e non può toccarli
    assert saved["id"] not in [s["id"] for s in admin_b.get("/api/saved-searches").json()]
    assert admin_b.get("/api/alerts").json() == []
    assert admin_b.post(f"/api/alerts/{alert['id']}/read").status_code == 404
    assert admin_b.delete(f"/api/saved-searches/{saved['id']}").status_code == 404

    assert scout.post(f"/api/alerts/{alert['id']}/read").status_code == 204
    assert scout.get("/api/alerts/unread-count").json() == {"unread": 0}
    assert scout.delete(f"/api/saved-searches/{saved['id']}").status_code == 204
    assert scout.get("/api/alerts").json() == []  # gli avvisi seguono la ricerca eliminata


def test_saved_search_validation(ids: dict[str, int]) -> None:
    c = _client("scout_a")
    bad = {"name": "x", "params": {"goal": "custom", "w_growth": 50}}  # pesi non a 100
    assert c.post("/api/saved-searches", json=bad).status_code == 201  # si salva comunque
    assert c.post("/api/saved-searches", json={"name": "", "params": {}}).status_code == 422
    for s in c.get("/api/saved-searches").json():
        c.delete(f"/api/saved-searches/{s['id']}")


def test_admin_league_strength_and_data_status(ids: dict[str, int]) -> None:
    scout, admin = _client("scout_a"), _client("admin_a")
    assert scout.get("/api/admin/league-strength").status_code == 403
    assert scout.get("/api/admin/data-status").status_code == 403
    rows = admin.get("/api/admin/league-strength").json()
    assert rows and {r["source"] for r in rows} == {"estimated"}
    cid = rows[0]["competition_id"]
    r = admin.put(f"/api/admin/league-strength/{cid}", json={"coefficient": 0.75}).json()
    assert r["coefficient"] == 0.75 and r["source"] == "admin"
    assert (
        admin.put(f"/api/admin/league-strength/{cid}", json={"coefficient": 99}).status_code == 422
    )
    assert (
        admin.put("/api/admin/league-strength/999999", json={"coefficient": 0}).status_code == 404
    )
    assert admin.delete(f"/api/admin/league-strength/{cid}").json()["source"] == "estimated"

    status_rows = admin.get("/api/admin/data-status").json()
    assert status_rows and {r["source"] for r in status_rows} == {"mock"}
    assert all(r["matches"] > 0 and r["stat_rows"] > 0 for r in status_rows)


def test_password_reset(ids: dict[str, int]) -> None:
    from prospectlens.api.main import app

    admin, admin_b = _client("admin_a"), _client("admin_b")
    new = {"password": "nuova-password-lunga-1"}
    assert (
        admin.post(
            f"/api/org/users/{ids['scout_a']}/password", json={"password": "corta"}
        ).status_code
        == 422
    )
    assert admin_b.post(f"/api/org/users/{ids['scout_a']}/password", json=new).status_code == 404
    old_session = _client("scout_a")  # sessione aperta prima del reset
    assert admin.post(f"/api/org/users/{ids['scout_a']}/password", json=new).status_code == 204
    assert old_session.get("/api/auth/me").status_code == 401
    anon = TestClient(app)
    assert (
        anon.post(
            "/api/auth/login", json={"email": "scout_a@example.com", "password": PASSWORD}
        ).status_code
        == 401
    )
    assert (
        anon.post("/api/auth/login", json={"email": "scout_a@example.com", **new}).status_code
        == 200
    )
    assert (
        admin.post(
            f"/api/org/users/{ids['scout_a']}/password", json={"password": PASSWORD}
        ).status_code
        == 204
    )


def test_pdf_reports(ids: dict[str, int]) -> None:
    try:
        import weasyprint  # noqa: F401
    except OSError:
        pytest.skip("librerie di sistema di WeasyPrint non installate")
    c = _client("scout_a")
    r = c.get(f"/api/players/{ids['case-growth']}/report.pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"].endswith('.pdf"')
    assert c.get("/api/players/999999/report.pdf").status_code == 404

    sl = c.post("/api/shortlists", json={"name": "Per il PDF"}).json()
    c.post(f"/api/shortlists/{sl['id']}/items", json={"player_id": ids["case-growth"]})
    assert c.get(f"/api/shortlists/{sl['id']}/report.pdf").content.startswith(b"%PDF")
    assert _client("admin_b").get(f"/api/shortlists/{sl['id']}/report.pdf").status_code == 404
    c.delete(f"/api/shortlists/{sl['id']}")
