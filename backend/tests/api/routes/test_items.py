from tests.conftest import SignIn

ITEMS = "/api/v1/items/"


def test_item_life_cycle(sign_in: SignIn) -> None:
    ada = sign_in()
    item = ada.post(ITEMS, json={"title": "One", "description": "Two"}).json()
    assert item["title"] == "One"

    r = ada.put(ITEMS + item["id"], json={"title": "New"})
    assert (r.json()["title"], r.json()["description"]) == ("New", "Two")
    assert ada.get(ITEMS + item["id"]).json()["title"] == "New"
    assert ada.delete(ITEMS + item["id"]).status_code == 200
    assert ada.get(ITEMS + item["id"]).status_code == 404
    assert ada.get(ITEMS).json() == {"data": [], "count": 0}


def test_other_organization_sees_nothing(sign_in: SignIn) -> None:
    ada = sign_in()
    item = ada.post(ITEMS, json={"title": "Secret"}).json()
    eve = sign_in(email="eve@example.com", org="Evil", role="admin")

    assert eve.get(ITEMS).json() == {"data": [], "count": 0}
    assert eve.get(ITEMS + item["id"]).status_code == 404
    assert eve.put(ITEMS + item["id"], json={"title": "x"}).status_code == 404
    assert eve.delete(ITEMS + item["id"]).status_code == 404
    assert ada.get(ITEMS + item["id"]).json()["title"] == "Secret"


def test_client_cannot_choose_the_organization(sign_in: SignIn) -> None:
    ada = sign_in()
    org_id = ada.get("/api/v1/users/me").json()["organization"]["id"]
    eve = sign_in(email="eve@example.com", org="Evil")
    eve.post(ITEMS, json={"title": "Planted", "organization_id": org_id})
    assert ada.get(ITEMS).json()["count"] == 0


def test_colleague_can_read_but_only_owner_or_admin_can_change(
    sign_in: SignIn,
) -> None:
    admin = sign_in()
    owner = sign_in(email="owner@example.com", role="user")
    colleague = sign_in(email="colleague@example.com", role="user")
    item = owner.post(ITEMS, json={"title": "Mine"}).json()

    assert colleague.get(ITEMS + item["id"]).status_code == 200
    r = colleague.put(ITEMS + item["id"], json={"title": "x"})
    assert r.status_code == 403
    assert colleague.delete(ITEMS + item["id"]).status_code == 403
    assert owner.put(ITEMS + item["id"], json={"title": "y"}).status_code == 200
    assert admin.delete(ITEMS + item["id"]).status_code == 200
