import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from garmin_personal_api import GarminPersonalApiClient, HttpError, PersonalApiAuthenticator

from fitness_dashboard import garmin
from fitness_dashboard.failures import SourceFailed


def source() -> garmin.GarminSource:
    return garmin.GarminSource(GarminPersonalApiClient("made-up"), pause=0)


@pytest.mark.parametrize("status", [401, 403])
def test_an_expired_key_is_explained(tmp_path, monkeypatch, status):
    def refuse(self, api_key):
        raise HttpError(status_code=status, method="POST", url="https://x.test", response_text="")

    monkeypatch.setattr(PersonalApiAuthenticator, "obtain_token", refuse)
    with pytest.raises(SourceFailed, match=f"{status}.*expired"):
        with garmin.connect("made-up", tmp_path / "token.json"):
            pass


@pytest.mark.parametrize(("status", "exists"), [(None, True), (404, False)])
def test_has_activity(monkeypatch, status, exists):
    def answer(self, activity_id):
        if status:
            raise HttpError(status_code=status, method="GET", url="", response_text="")
        return {}

    monkeypatch.setattr(GarminPersonalApiClient, "get_activity", answer)
    assert source().has_activity(1) is exists


def test_has_activity_does_not_take_an_outage_for_a_deletion(monkeypatch):
    def fail(self, activity_id):
        raise HttpError(status_code=503, method="GET", url="", response_text="")

    monkeypatch.setattr(GarminPersonalApiClient, "get_activity", fail)
    with pytest.raises(SourceFailed):
        source().has_activity(1)


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_signing_in_is_retried(tmp_path, monkeypatch, status):
    """A local server refuses the first token request, as a waking network might."""
    paths = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            paths.append(self.path)
            token = b"x.eyJleHAiOiA0MTAyNDQ0ODAwfQ.x"  # Expires in 2100. Not a real token.
            self.send_response(status if len(paths) == 1 else 200)
            self.send_header("Content-Length", str(len(token)))
            self.end_headers()
            self.wfile.write(token)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    monkeypatch.setattr(PersonalApiAuthenticator, "obtain_token", _against(server.server_port))
    try:
        with garmin.connect("made-up", tmp_path / "token.json"):
            pass
    finally:
        server.shutdown()
        server.server_close()
    assert len(paths) == 2


def _against(port):
    original = PersonalApiAuthenticator.obtain_token

    def obtain_token(self, api_key):
        self.base_url = f"http://127.0.0.1:{port}"
        return original(self, api_key)

    return obtain_token
