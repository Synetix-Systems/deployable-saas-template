from tests.conftest import SignIn


def test_read_me(sign_in: SignIn) -> None:
    me = sign_in(role="user").get("/api/v1/users/me").json()
    assert me["email"] == "ada@example.com"
    assert me["role"] == "user"
    assert me["organization"]["name"] == "Acme"
    assert "sub" not in me


def test_admin_lists_only_own_organization(sign_in: SignIn) -> None:
    ada = sign_in()
    sign_in(email="bob@example.com", role="user")
    sign_in(email="eve@example.com", org="Evil")
    users = ada.get("/api/v1/users/").json()
    assert users["count"] == 2
    assert {u["email"] for u in users["data"]} == {
        "ada@example.com",
        "bob@example.com",
    }


def test_user_role_cannot_list_people(sign_in: SignIn) -> None:
    assert sign_in(role="user").get("/api/v1/users/").status_code == 403
