from urllib.parse import parse_qs, urlsplit

from backend.app import account_auth
from backend.tests.test_workflows import api, client


def register(client):
    return api(client, "/auth/register", "POST", json={
        "name": "Synthetic Auth", "email": "synthetic@example.test", "password": "OldPassword123!",
        "age": 28, "gender": "male", "has_allergies": False,
    })


def test_password_reset_session_revocation_and_single_use(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_APP_URL", "http://127.0.0.1:8000")
    monkeypatch.setenv("SMTP_HOST", "mail.example.test")
    monkeypatch.setenv("SMTP_FROM", "help@example.test")
    deliveries = []
    monkeypatch.setattr(account_auth, "send_link", lambda email, token: deliveries.append((email, token)))
    assert register(client).status_code == 200
    known = api(client, "/auth/password/request", "POST", json={"email": "synthetic@example.test"})
    unknown = api(client, "/auth/password/request", "POST", json={"email": "unknown@example.test"})
    assert known.json() == unknown.json()
    assert len(deliveries) == 1
    payload = {"token": deliveries[0][1], "password": "NewPassword123!"}
    assert api(client, "/auth/password/finish", "POST", json=payload).status_code == 200
    assert api(client, "/auth/me").json() is None
    assert api(client, "/auth/password/finish", "POST", json=payload).status_code == 400
    assert api(client, "/auth/login", "POST", json={"email": "synthetic@example.test", "password": "NewPassword123!"}).status_code == 200


def test_google_state_and_account_linking(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_APP_URL", "http://127.0.0.1:8000")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "synthetic-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "synthetic-secret")
    assert register(client).status_code == 200
    claims = {"sub": "synthetic-subject", "email": "synthetic@example.test", "email_verified": True}
    monkeypatch.setattr(account_auth, "exchange", lambda *args: claims)

    def start(link=False):
        response = client.get("/api/v1/auth/social/google/start"+("?link=true" if link else ""), follow_redirects=False)
        values = parse_qs(urlsplit(response.headers["location"]).query)
        assert values["code_challenge_method"] == ["S256"]
        return values["state"][0]

    def callback(state):
        return client.get("/api/v1/auth/social/google/callback", params={"state":state,"code":"synthetic-code"}, follow_redirects=False)

    assert callback("invalid-state").headers["location"] == "/?auth_error=social"
    assert callback(start()).headers["location"] == "/?auth_error=link"
    assert callback(start(link=True)).headers["location"] == "/?view=settings&auth_result=linked"
    assert api(client, "/auth/logout", "POST").status_code == 200
    state = start()
    assert callback(state).headers["location"] == "/"
    assert api(client, "/auth/me").json()["name"] == "Synthetic Auth"
    assert callback(state).headers["location"] == "/?auth_error=social"


def test_apple_callback_accepts_apple_post_with_bound_state(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_APP_URL", "https://example.test")
    for key in ("APPLE_SERVICES_ID", "APPLE_TEAM_ID", "APPLE_KEY_ID", "APPLE_PRIVATE_KEY"):
        monkeypatch.setenv(key, "synthetic")
    monkeypatch.setattr(account_auth, "exchange", lambda *args: {
        "sub": "synthetic-apple", "email": "apple@example.test", "email_verified": "true",
    })
    origin = "https://testserver"
    first = client.get(origin+"/api/v1/auth/social/apple/start", follow_redirects=False)
    values = parse_qs(urlsplit(first.headers["location"]).query)
    assert values["response_mode"] == ["form_post"]
    result = client.post(origin+"/api/v1/auth/social/apple/callback", data={
        "state": values["state"][0], "code": "synthetic-code",
    }, headers={"Origin": "https://appleid.apple.com"}, follow_redirects=False)
    assert result.headers["location"] == "/"
    assert client.get(origin+"/api/v1/auth/me").json()["role"] == "patient"
