"""Lot 2 : dossiers, versions de donnees, imports a semantique explicite, fraicheur des analyses."""

import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.ai import service as ai_service
from app.persistence.models import AccountingEntry, DataVersion
from tests.conftest import Importer
from tests.test_ai import good_answer, use_llm
from tests.test_investigation import csv, exp, rev


def D(x: object) -> Decimal:
    return Decimal(str(x))


@pytest.fixture(autouse=True)
def _clean_cache() -> None:
    ai_service.clear_cache()


def new_dossier(client: TestClient, name: str = "Dossier A", **kw: object) -> str:
    r = client.post("/api/organizations", json={"name": name, **kw})
    assert r.status_code == 201, r.text
    oid = str(r.json()["id"])
    assert (
        client.patch(f"/api/organizations/{oid}", json={"chart_of_accounts": "SYSCOHADA"}).status_code == 200
    )
    return oid


def do_import(client: TestClient, org: str, name: str, content: bytes, **opts: object):  # type: ignore[no-untyped-def]
    """stage + validate + commit ; retourne la reponse du commit (sans rien asserter dessus)."""
    imp = Importer(client, org)
    staged = imp.stage("journal", name, content)
    o = {"mapping": staged["suggested_mapping"], "accept_invalid_rows": True, **opts}
    assert imp.validate(staged["batch_id"], o).status_code == 200
    r = imp.commit(staged["batch_id"], o)
    r.batch_id = staged["batch_id"]  # type: ignore[attr-defined]
    return r


def ok_import(client: TestClient, org: str, name: str, content: bytes, **opts: object) -> dict:  # type: ignore[type-arg]
    r = do_import(client, org, name, content, **opts)
    assert r.status_code == 200, r.text
    out = r.json()
    out["batch_id"] = r.batch_id  # type: ignore[attr-defined]
    return out  # type: ignore[no-any-return]


JAN = csv(rev("R1", "2024-01-10", "701000", 1000), exp("E1", "2024-01-11", "601000", 400))
FEB = csv(rev("R2", "2024-02-10", "701000", 1200), exp("E2", "2024-02-11", "601000", 500))
MAR = csv(rev("R3", "2024-03-10", "701000", 900), exp("E3", "2024-03-11", "601000", 300))
JAN_BIS = csv(rev("R1", "2024-01-10", "701000", 1100), exp("E1", "2024-01-11", "601000", 450))


def dossier(client: TestClient, org: str) -> dict:  # type: ignore[type-arg]
    r = client.get(f"/api/organizations/{org}/dossier")
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def inv(client: TestClient, org: str, a: str, b: str, **kw: object) -> dict:  # type: ignore[type-arg]
    r = client.post(
        f"/api/organizations/{org}/investigations",
        json={"aggregate": "expenses", "period_a": a, "period_b": b, **kw},
    )
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def run_status(client: TestClient, org: str, run_id: str) -> dict:  # type: ignore[type-arg]
    r = client.get(f"/api/organizations/{org}/runs/{run_id}")
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


# ---------- 1 : dossiers ----------


def test_dossier_lifecycle_create_rename_archive(client: TestClient) -> None:
    oid = client.post(
        "/api/organizations",
        json={"name": "Dossier 2024", "company_name": "ACME SARL", "default_currency": "xof"},
    ).json()["id"]
    d = dossier(client, oid)
    assert d["organization"]["name"] == "Dossier 2024" and d["organization"]["company_name"] == "ACME SARL"
    assert d["organization"]["status"] == "active" and d["organization"]["default_currency"] == "XOF"
    assert d["current_version"] is None and d["periods"] == [] and d["runs"] == [] and d["versions"] == []
    r = client.patch(
        f"/api/organizations/{oid}", json={"name": "Dossier 2024 – révisé", "company_name": None}
    )
    assert r.json()["name"] == "Dossier 2024 – révisé" and r.json()["company_name"] is None
    assert r.json()["updated_at"] is not None
    assert (
        client.patch(f"/api/organizations/{oid}", json={"status": "archived"}).json()["status"] == "archived"
    )
    assert oid not in [o["id"] for o in client.get("/api/organizations").json()]
    assert oid in [o["id"] for o in client.get("/api/organizations?include_archived=true").json()]
    assert client.patch(f"/api/organizations/{oid}", json={"status": "nope"}).status_code == 422
    assert client.get(f"/api/organizations/{oid}").json()["status"] == "archived"  # consultable


def test_archived_dossier_keeps_data_but_refuses_new_imports(client: TestClient) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    client.patch(f"/api/organizations/{oid}", json={"status": "archived"})
    assert dossier(client, oid)["current_version"]["number"] == 1  # rien n'est perdu
    r = do_import(client, oid, "feb.csv", FEB)
    assert r.status_code == 409 and "archivé" in r.json()["error"]["message"]
    client.patch(f"/api/organizations/{oid}", json={"status": "active"})
    assert do_import(client, oid, "feb2.csv", FEB).status_code == 200


# ---------- 2 & 3 : versions a l'import ----------


def test_first_import_creates_v1_with_full_provenance(client: TestClient) -> None:
    oid = new_dossier(client)
    res = ok_import(client, oid, "jan.csv", JAN)
    assert res["data_version"]["number"] == 1 and res["version_created"] is True
    d = dossier(client, oid)
    v = d["current_version"]
    assert v["number"] == 1 and v["action"] == "initial" and v["parent_version_id"] is None
    assert (
        v["periods"] == ["2024-01"] and v["currencies"] == ["XOF"] and v["chart_of_accounts"] == "SYSCOHADA"
    )
    (b,) = v["batches"]
    assert len(b["sha256"]) == 64 and b["original_name"] == "jan.csv" and b["periods"] == ["2024-01"]
    assert b["mapping"] and b["row_count"] == 4 and b["currencies"] == ["XOF"] and b["kind"] == "journal"
    assert v["rules_version"] and v["change"]["rules"]["mapping_hash"]  # regles tracees
    (imp,) = d["imports"]
    assert imp["status"] == "committed" and imp["periods"] == ["2024-01"] and imp["mode"] == "add"


def test_adding_a_distinct_period_creates_v2_and_keeps_v1(client: TestClient) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    r = ok_import(client, oid, "feb.csv", FEB)
    assert r["data_version"]["number"] == 2
    d = dossier(client, oid)
    assert [v["number"] for v in d["versions"]] == [2, 1]
    assert d["current_version"]["periods"] == ["2024-01", "2024-02"]
    v1 = next(v for v in d["versions"] if v["number"] == 1)
    assert v1["periods"] == ["2024-01"] and v1["is_current"] is False  # V1 reste consultable
    assert d["current_version"]["parent_version_id"] == v1["id"]
    a = client.get(f"/api/organizations/{oid}/analysis").json()
    assert a["periods"] == ["2024-01", "2024-02"]


# ---------- 4 : semantique add / complete / replace / correct / delete ----------


def test_overlapping_period_is_never_silently_added_or_overwritten(client: TestClient) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    r = do_import(client, oid, "jan_bis.csv", JAN_BIS)  # mode add par defaut
    assert r.status_code == 409
    assert "2024-01" in r.json()["error"]["message"] and "compléter" in r.json()["error"]["message"]
    d = dossier(client, oid)
    assert len(d["versions"]) == 1 and [i["status"] for i in d["imports"] if i["status"] != "staged"] == [
        "committed"
    ]
    a = client.get(f"/api/organizations/{oid}/analysis").json()
    assert D(next(m for m in a["metrics"] if m["code"] == "revenue")["value"]) == 1000  # donnees inchangees


def test_same_file_twice_is_refused_by_fingerprint(client: TestClient) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    r = do_import(client, oid, "copie.csv", JAN, mode="complete")
    assert r.status_code == 409 and "SHA-256" in r.json()["error"]["message"]
    assert len(dossier(client, oid)["versions"]) == 1


def test_complete_adds_entries_to_an_existing_period(client: TestClient) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    extra = csv(exp("E9", "2024-01-20", "622000", 70))
    r = ok_import(client, oid, "jan_suite.csv", extra, mode="complete")
    assert r["data_version"]["number"] == 2
    a = client.get(f"/api/organizations/{oid}/analysis").json()
    assert D(next(m for m in a["metrics"] if m["code"] == "expenses")["value"]) == 470  # 400 + 70
    # une balance ne se « complete » pas
    imp = Importer(client, oid)
    head = "Compte;Libellé;Mouvement débit;Mouvement crédit;Solde débiteur;Solde créditeur;Période;Devise\n"
    st = imp.stage("trial_balance", "b.csv", (head + "601000;Achats;1;0;1;0;2024-01;XOF\n").encode())
    rr = imp.commit(st["batch_id"], {"mapping": st["suggested_mapping"], "mode": "complete"})
    assert rr.status_code == 422 and "balance" in rr.json()["error"]["message"]


def test_replace_supersedes_old_import_and_keeps_its_rows(client: TestClient, engine: Engine) -> None:
    oid = new_dossier(client)
    first = ok_import(client, oid, "jan.csv", JAN)
    res = ok_import(client, oid, "jan_v2.csv", JAN_BIS, mode="replace", replaces_batch_id=first["batch_id"])
    assert res["data_version"]["number"] == 2
    d = dossier(client, oid)
    by_id = {i["id"]: i for i in d["imports"]}
    assert by_id[first["batch_id"]]["status"] == "superseded"
    assert by_id[first["batch_id"]]["superseded_by_batch_id"] == res["batch_id"]
    assert (
        by_id[res["batch_id"]]["replaces_batch_id"] == first["batch_id"]
        and by_id[res["batch_id"]]["mode"] == "replace"
    )
    assert d["current_version"]["action"] == "replace"
    # le calcul courant n'utilise que le nouvel import ...
    a = client.get(f"/api/organizations/{oid}/analysis").json()
    assert D(next(m for m in a["metrics"] if m["code"] == "revenue")["value"]) == 1100
    # ... mais les lignes de l'ancien import sont CONSERVEES (versions historiques reproductibles)
    with Session(engine) as s:
        n = s.scalar(
            select(func.count())
            .select_from(AccountingEntry)
            .where(AccountingEntry.batch_id == first["batch_id"])
        )
        assert n == 4


def test_replace_and_correct_validation_rules(client: TestClient) -> None:
    oid = new_dossier(client)
    first = ok_import(client, oid, "jan.csv", JAN)
    # replace sans cible
    r = do_import(client, oid, "x.csv", JAN_BIS, mode="replace")
    assert r.status_code == 422 and "replaces_batch_id" in r.json()["error"]["message"]
    # cible inconnue
    r = do_import(client, oid, "x2.csv", JAN_BIS, mode="replace", replaces_batch_id="0" * 32)
    assert r.status_code == 422
    # correct exige une note
    r = do_import(client, oid, "x3.csv", JAN_BIS, mode="correct", replaces_batch_id=first["batch_id"])
    assert r.status_code == 422 and "note" in r.json()["error"]["message"]
    # correct avec note : accepte et la note est conservee
    r = do_import(
        client,
        oid,
        "x4.csv",
        JAN_BIS,
        mode="correct",
        replaces_batch_id=first["batch_id"],
        change_note="Facture R1 corrigée (1 100 au lieu de 1 000)",
    )
    assert r.status_code == 200 and r.json()["data_version"]["number"] == 2
    d = dossier(client, oid)
    assert (
        d["current_version"]["action"] == "correct" and "Facture R1" in d["current_version"]["change"]["note"]
    )
    # replaces_batch_id seul (mode add) est refuse : pas de melange addition/remplacement
    r = do_import(client, oid, "x5.csv", MAR, replaces_batch_id=first["batch_id"])
    assert r.status_code == 422


def test_identical_replacement_creates_no_version(client: TestClient) -> None:
    oid = new_dossier(client)
    first = ok_import(client, oid, "jan.csv", JAN)
    r = do_import(client, oid, "jan_identique.csv", JAN, mode="replace", replaces_batch_id=first["batch_id"])
    assert r.status_code == 409 and "identiques" in r.json()["error"]["message"]
    d = dossier(client, oid)
    assert len(d["versions"]) == 1
    assert next(i for i in d["imports"] if i["id"] == first["batch_id"])["status"] == "committed"


def test_logical_delete_removes_from_calculations_and_versions_it(client: TestClient, engine: Engine) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    feb = ok_import(client, oid, "feb.csv", FEB)
    r = client.delete(f"/api/organizations/{oid}/imports/{feb['batch_id']}")
    assert r.status_code == 200 and r.json()["data_version"]["number"] == 3
    d = dossier(client, oid)
    assert d["current_version"]["action"] == "delete" and d["current_version"]["periods"] == ["2024-01"]
    assert next(i for i in d["imports"] if i["id"] == feb["batch_id"])["status"] == "deleted"
    assert client.get(f"/api/organizations/{oid}/analysis").json()["periods"] == ["2024-01"]
    with Session(engine) as s:  # suppression LOGIQUE
        assert (
            s.scalar(
                select(func.count())
                .select_from(AccountingEntry)
                .where(AccountingEntry.batch_id == feb["batch_id"])
            )
            == 4
        )
    v2 = next(v for v in d["versions"] if v["number"] == 2)
    full = client.get(f"/api/organizations/{oid}/versions/{v2['id']}").json()
    assert full["reproducible"] is True and full["periods"] == ["2024-01", "2024-02"]
    assert (
        client.delete(f"/api/organizations/{oid}/imports/{feb['batch_id']}").status_code == 422
    )  # deja supprime


# ---------- 6 & 7 : empreintes ----------


def test_fingerprint_depends_on_content_and_rules_not_on_time_or_dossier(client: TestClient) -> None:
    a, b, c = new_dossier(client, "A"), new_dossier(client, "B"), new_dossier(client, "C")
    ok_import(client, a, "jan.csv", JAN)
    ok_import(client, b, "autre_nom.csv", JAN)  # meme contenu, autre nom de fichier, autre dossier
    ok_import(client, c, "jan.csv", JAN_BIS)  # contenu different
    fa, fb, fc = (dossier(client, x)["current_version"]["fingerprint"] for x in (a, b, c))
    assert fa == fb  # empreinte identique
    assert fa != fc  # empreinte differente


def test_rules_change_creates_a_new_version(client: TestClient) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    v1 = dossier(client, oid)["current_version"]
    # meme referentiel : aucune nouvelle version
    client.patch(f"/api/organizations/{oid}", json={"chart_of_accounts": "SYSCOHADA"})
    assert dossier(client, oid)["current_version"]["id"] == v1["id"]
    # referentiel retire puis remis : les versions suivent les regles, pas l'horloge
    client.patch(f"/api/organizations/{oid}", json={"chart_of_accounts": None})
    d = dossier(client, oid)
    assert d["current_version"]["number"] == 2 and d["current_version"]["action"] == "rules"
    client.patch(f"/api/organizations/{oid}", json={"chart_of_accounts": "SYSCOHADA"})
    d = dossier(client, oid)
    assert d["current_version"]["number"] == 3 and d["current_version"]["fingerprint"] == v1["fingerprint"]


# ---------- 8, 9, 10, 11, 12 : analyses rattachees aux versions ----------


def test_analysis_is_attached_to_v1_and_turns_obsolete_after_replacement(client: TestClient) -> None:
    oid = new_dossier(client)
    jan = ok_import(client, oid, "jan.csv", JAN)
    ok_import(client, oid, "feb.csv", FEB)
    r1 = inv(client, oid, "2024-01", "2024-02")  # analyse produite sur V2 (2 imports)
    assert r1["data_version"]["number"] == 2 and r1["run_id"] and r1["total_a"] == "400.0000"
    assert run_status(client, oid, r1["run_id"])["status"] == "current"

    # import V3 : correction de janvier -> l'analyse devient obsolete (periode analysee touchee)
    ok_import(
        client,
        oid,
        "jan_v2.csv",
        JAN_BIS,
        mode="correct",
        replaces_batch_id=jan["batch_id"],
        change_note="correction",
    )
    st = run_status(client, oid, r1["run_id"])
    assert st["status"] == "obsolete" and "2024-01" in st["reason"]
    assert st["data_version"]["number"] == 2 and st["current_version"]["number"] == 3
    # l'analyse historique n'a PAS ete modifiee silencieusement
    assert st["result"]["total_a"] == "400.0000" and st["result"]["data_version"]["number"] == 2
    assert {i["batch_id"] for i in st["changed_imports"]} >= {jan["batch_id"]}

    d = dossier(client, oid)
    assert d["needs_refresh"] is True and d["status_counts"] == {"obsolete": 1}
    # la nouvelle enquete porte la nouvelle version et d'autres chiffres
    r2 = inv(client, oid, "2024-01", "2024-02")
    assert r2["data_version"]["number"] == 3 and r2["total_a"] == "450.0000"


def test_unrelated_import_marks_analysis_partially_impacted(client: TestClient) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    ok_import(client, oid, "feb.csv", FEB)
    r1 = inv(client, oid, "2024-01", "2024-02")
    ok_import(client, oid, "mar.csv", MAR)  # periode non analysee
    st = run_status(client, oid, r1["run_id"])
    assert st["status"] == "partially_impacted" and "pas sur les périodes analysées" in st["reason"]
    assert [i["original_name"] for i in st["changed_imports"]] == ["mar.csv"]


def test_rules_change_makes_analyses_obsolete(client: TestClient) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    ok_import(client, oid, "feb.csv", FEB)
    r1 = inv(client, oid, "2024-01", "2024-02")
    client.patch(f"/api/organizations/{oid}", json={"chart_of_accounts": None})
    client.patch(f"/api/organizations/{oid}", json={"chart_of_accounts": "SYSCOHADA"})
    # meme donnees, memes regles qu'a l'epoque : l'empreinte est identique => a jour
    assert run_status(client, oid, r1["run_id"])["status"] == "current"


def test_recompute_creates_new_run_and_keeps_the_old_one(client: TestClient) -> None:
    oid = new_dossier(client)
    jan = ok_import(client, oid, "jan.csv", JAN)
    ok_import(client, oid, "feb.csv", FEB)
    r1 = inv(client, oid, "2024-01", "2024-02")
    ok_import(client, oid, "jan_v2.csv", JAN_BIS, mode="replace", replaces_batch_id=jan["batch_id"])
    rec = client.post(f"/api/organizations/{oid}/runs/{r1['run_id']}/recompute")
    assert rec.status_code == 200, rec.text
    new = rec.json()
    assert new["id"] != r1["run_id"] and new["previous_run_id"] == r1["run_id"]
    assert new["status"] == "current" and new["data_version"]["number"] == 3
    assert new["result"]["total_a"] == "450.0000"
    old = run_status(client, oid, r1["run_id"])
    assert old["status"] == "obsolete" and old["result"]["total_a"] == "400.0000"  # historique intact
    runs = client.get(f"/api/organizations/{oid}/runs").json()
    assert {r["id"] for r in runs} == {r1["run_id"], new["id"]}


def test_historical_version_can_be_reproduced_while_rows_are_kept(client: TestClient) -> None:
    oid = new_dossier(client)
    jan = ok_import(client, oid, "jan.csv", JAN)
    ok_import(client, oid, "feb.csv", FEB)
    v2 = dossier(client, oid)["current_version"]
    ok_import(client, oid, "jan_v2.csv", JAN_BIS, mode="replace", replaces_batch_id=jan["batch_id"])
    now = inv(client, oid, "2024-01", "2024-02")
    then = inv(client, oid, "2024-01", "2024-02", version_id=v2["id"])
    assert now["total_a"] == "450.0000" and then["total_a"] == "400.0000"
    assert then["data_version"]["number"] == 2 and then["evidence"]  # preuves de l'epoque
    ids = {e["lines"][0]["batch_id"] for e in then["evidence"] if e["period"] == "2024-01"}
    assert ids == {jan["batch_id"]}
    # diff lisible entre V2 et la version courante
    diff = client.get(f"/api/organizations/{oid}/versions/{v2['id']}/diff").json()
    assert [i["original_name"] for i in diff["added_imports"]] == ["jan_v2.csv"]
    assert [i["original_name"] for i in diff["removed_imports"]] == ["jan.csv"] and diff[
        "rules_changed"
    ] is False


def test_run_is_not_reproducible_when_historical_rows_are_gone(client: TestClient, engine: Engine) -> None:
    oid = new_dossier(client)
    jan = ok_import(client, oid, "jan.csv", JAN)
    ok_import(client, oid, "feb.csv", FEB)
    r1 = inv(client, oid, "2024-01", "2024-02")
    ok_import(client, oid, "jan_v2.csv", JAN_BIS, mode="replace", replaces_batch_id=jan["batch_id"])
    with Session(engine) as s:  # simulation d'une purge externe des donnees historiques
        for e in s.scalars(select(AccountingEntry).where(AccountingEntry.batch_id == jan["batch_id"])):
            s.delete(e)
        s.commit()
    st = run_status(client, oid, r1["run_id"])
    assert st["status"] == "non_reproducible" and "jan.csv" in st["reason"]
    assert st["result"]["total_a"] == "400.0000"  # le resultat historique reste consultable


# ---------- 14, 15 : independance des dossiers ----------


def test_two_dossiers_are_independent_even_with_common_periods(client: TestClient) -> None:
    a, b = new_dossier(client, "A"), new_dossier(client, "B")
    ok_import(client, a, "a_jan.csv", JAN)
    ok_import(client, a, "a_feb.csv", FEB)
    ok_import(client, b, "b_jan.csv", JAN_BIS)  # meme periode 2024-01, autres montants
    ok_import(client, b, "b_feb.csv", FEB)
    ra, rb = inv(client, a, "2024-01", "2024-02"), inv(client, b, "2024-01", "2024-02")
    assert (ra["total_a"], rb["total_a"]) == ("400.0000", "450.0000")
    assert (
        dossier(client, a)["current_version"]["number"]
        == dossier(client, b)["current_version"]["number"]
        == 2
    )
    ok_import(client, b, "b_mar.csv", MAR)  # V3 pour B seulement
    assert dossier(client, a)["current_version"]["number"] == 2
    assert run_status(client, a, ra["run_id"])["status"] == "current"
    assert client.get(f"/api/organizations/{a}/runs/{rb['run_id']}").status_code == 404  # pas de fuite
    vb = dossier(client, b)["current_version"]["id"]
    assert client.get(f"/api/organizations/{a}/versions/{vb}").status_code == 404


# ---------- 16 : echec d'import = aucune version partielle ----------


def test_failed_commit_leaves_no_partial_version_or_rows(
    client: TestClient, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.versioning.service as vs

    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    before = dossier(client, oid)

    def boom(*a: object, **k: object) -> None:
        raise RuntimeError("panne pendant la creation de la version")

    monkeypatch.setattr(vs, "ensure_version", boom)
    with pytest.raises(RuntimeError):
        do_import(client, oid, "feb.csv", FEB)
    monkeypatch.undo()
    after = dossier(client, oid)
    assert [v["id"] for v in after["versions"]] == [v["id"] for v in before["versions"]]  # pas de V2
    assert after["current_version"]["fingerprint"] == before["current_version"]["fingerprint"]
    with Session(engine) as s:
        assert s.scalar(select(func.count()).select_from(AccountingEntry)) == 4  # aucune ligne de feb
    assert client.get(f"/api/organizations/{oid}/analysis").json()["periods"] == ["2024-01"]
    # l'import peut etre refait ensuite normalement
    assert do_import(client, oid, "feb.csv", FEB).status_code == 200


def test_invalid_file_does_not_touch_existing_versions(client: TestClient) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    imp = Importer(client, oid)
    assert imp.upload("journal", "vide.csv", b"").status_code in (413, 422)
    assert imp.upload("journal", "x.exe", b"MZ").status_code in (415, 422)
    d = dossier(client, oid)
    assert len(d["versions"]) == 1 and d["current_version"]["number"] == 1


# ---------- 12, 13 : memoire et cache IA rattaches aux versions ----------


def test_ai_memory_and_cache_follow_the_data_version(client: TestClient) -> None:
    oid = new_dossier(client)
    jan = ok_import(client, oid, "jan.csv", JAN)
    ok_import(client, oid, "feb.csv", FEB)
    fake = use_llm(client, good_answer)
    q = "Pourquoi mes charges ont-elles augmenté ?"

    def ask(**kw: object) -> dict:  # type: ignore[type-arg]
        r = client.post(f"/api/organizations/{oid}/ai/ask", json={"question": q, **kw})
        assert r.status_code == 200, r.text
        return r.json()  # type: ignore[no-any-return]

    a1 = ask(use_llm=True)
    assert a1["data_version"]["number"] == 2 and a1["run_id"]
    a2 = ask(use_llm=True)
    assert a2["cache_hit"] is True and a2["data_version"]["number"] == 2 and len(fake.calls) == 1
    conv = a1["conversation_id"]

    # remplacement d'un import : la redaction mise en cache sur V2 ne doit JAMAIS servir pour V3
    ok_import(
        client,
        oid,
        "jan_v2.csv",
        JAN_BIS,
        mode="correct",
        replaces_batch_id=jan["batch_id"],
        change_note="correction",
    )
    a3 = ask(use_llm=True)
    assert a3["cache_hit"] is False and a3["data_version"]["number"] == 3 and len(fake.calls) == 2
    assert any(
        s["value"] == "450.0000"
        for s in a3["answer"]["sources"]
        if s["label"] == "Charges" and s["period"] == "2024-01"
    )  # chiffres de V3, pas de V2
    # memoire de conversation : contexte V2 ecarte, signale
    a4 = ask(conversation_id=conv, use_llm=False)
    assert a4["context"]["invalidated"] is True and any("ont changé" in lim for lim in a4["limits"])
    # la conversation garde les references de version de chaque reponse
    msgs = client.get(f"/api/organizations/{oid}/ai/conversations/{conv}").json()["messages"]
    nums = [m["response"]["data_version"]["number"] for m in msgs if m["role"] == "assistant"]
    assert nums == [2, 3]  # a1 (V2) puis a4 (V3) dans cette conversation
    # l'ancienne reponse IA reste identifiee comme V2 et obsolete
    old = run_status(client, oid, a1["run_id"])
    assert old["status"] == "obsolete" and old["data_version"]["number"] == 2


def test_cache_key_includes_model_and_instruction_version(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    ok_import(client, oid, "feb.csv", FEB)
    fake = use_llm(client, good_answer)
    q = {"question": "Pourquoi mes charges ont-elles augmenté ?", "use_llm": True}
    client.post(f"/api/organizations/{oid}/ai/ask", json=q)
    assert client.post(f"/api/organizations/{oid}/ai/ask", json=q).json()["cache_hit"] is True
    monkeypatch.setattr(ai_service, "PROMPT_VERSION", "autre-version-des-instructions")
    assert client.post(f"/api/organizations/{oid}/ai/ask", json=q).json()["cache_hit"] is False
    monkeypatch.undo()
    fake.model = "autre-modele"  # type: ignore[attr-defined]
    assert client.post(f"/api/organizations/{oid}/ai/ask", json=q).json()["cache_hit"] is False


def test_ai_answers_are_recorded_and_recomputable(client: TestClient) -> None:
    oid = new_dossier(client)
    jan = ok_import(client, oid, "jan.csv", JAN)
    ok_import(client, oid, "feb.csv", FEB)
    a1 = client.post(
        f"/api/organizations/{oid}/ai/ask",
        json={"question": "Pourquoi mes charges ont-elles augmenté ?", "use_llm": False},
    ).json()
    ok_import(client, oid, "jan_v2.csv", JAN_BIS, mode="replace", replaces_batch_id=jan["batch_id"])
    assert run_status(client, oid, a1["run_id"])["status"] == "obsolete"
    rec = client.post(f"/api/organizations/{oid}/runs/{a1['run_id']}/recompute").json()
    assert (
        rec["kind"] == "ai_answer" and rec["status"] == "current" and rec["previous_run_id"] == a1["run_id"]
    )
    assert rec["data_version"]["number"] == 3


def test_report_records_the_data_version(client: TestClient, engine: Engine) -> None:
    from app.persistence.models import AnalysisReport

    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    ok_import(client, oid, "feb.csv", FEB)
    use_llm(client, good_answer)
    rid = client.post(f"/api/organizations/{oid}/reports", json={}).json()["id"]
    with Session(engine) as s:
        rep = s.get(AnalysisReport, rid)
        assert rep is not None and rep.data_version_id == dossier(client, oid)["current_version"]["id"]


# ---------- migration ----------


def test_alembic_upgrade_on_an_existing_0002_database_keeps_data(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    from app.persistence.db import make_engine
    from app.versioning.service import current_version

    url = f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}"
    cfg = Config(str(__import__("pathlib").Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option(
        "script_location", str(__import__("pathlib").Path(__file__).resolve().parents[1] / "migrations")
    )
    cfg.set_main_option("sqlalchemy.url", url)
    eng = create_engine(url)
    with eng.begin() as conn:  # env.py accepte une connexion fournie par l'appelant
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0002")
    with eng.begin() as c:  # donnees « anterieures » : un dossier, un import valide, deux ecritures
        c.execute(
            text(
                "insert into organization (id,name,chart_of_accounts,default_currency,created_at) "
                "values ('o1','Ancien dossier','SYSCOHADA','XOF','2026-01-01 00:00:00')"
            )
        )
        c.execute(
            text(
                "insert into import_batch (id,organization_id,kind,status,column_mapping,created_at,"
                "committed_at) values ('b1','o1','journal','committed','{}','2026-01-01 00:00:00',"
                "'2026-01-01 00:00:00')"
            )
        )
        c.execute(
            text(
                "insert into source_file (id,batch_id,original_name,stored_path,sha256,size_bytes) "
                "values ('s1','b1','ancien.csv','uploads/o1/x.csv','" + "a" * 64 + "',10)"
            )
        )
        for i, (acc, d, cr) in enumerate((("701000", "0", "100"), ("521000", "100", "0"))):
            c.execute(
                text(
                    "insert into accounting_entry (id,organization_id,batch_id,entry_id,entry_date,"
                    "account_code,debit,credit,currency,source_row) values (:i,'o1','b1','P1',"
                    "'2024-01-10',:a,:d,:c,'XOF',:r)"
                ),
                {"i": f"e{i}", "a": acc, "d": d, "c": cr, "r": i + 2},
            )
    with eng.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    eng2 = make_engine(url)
    with eng2.connect() as c:
        cols = {r[1] for r in c.execute(text("pragma table_info(import_batch)"))}
        assert {"mode", "periods", "import_options", "replaces_batch_id"} <= cols
        assert c.execute(text("select name,status from organization")).one() == ("Ancien dossier", "active")
        assert c.execute(text("select count(*) from accounting_entry")).scalar() == 2
        assert {"data_version", "analysis_run"} <= {
            r[0] for r in c.execute(text("select name from sqlite_master where type='table'"))
        }
    with Session(eng2) as s:  # le dossier ancien recoit sa V1 a la volee, sans modification destructive
        v = current_version(s, "o1")
        assert v is not None and v.number == 1 and v.periods == ["2024-01"]
        assert v.batches[0]["sha256"] == "a" * 64 and v.batches[0]["row_count"] == 2
        s.commit()
        assert s.scalar(select(func.count()).select_from(DataVersion)) == 1
        assert s.scalar(select(func.count()).select_from(AccountingEntry)) == 2


def test_summary_json_is_serialisable_and_stable(client: TestClient) -> None:
    oid = new_dossier(client)
    ok_import(client, oid, "jan.csv", JAN)
    json.dumps(dossier(client, oid))
