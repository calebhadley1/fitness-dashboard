import pytest
from garmin_personal_api import GarminPersonalApiClient, HttpError, PersonalApiAuthenticator

from fitness_dashboard import garmin


def test_an_expired_key_is_explained(tmp_path, monkeypatch):
    def refuse(self, api_key):
        raise HttpError(status_code=401, method="POST", url="https://x.test", response_text="")

    monkeypatch.setattr(PersonalApiAuthenticator, "obtain_token", refuse)
    with pytest.raises(garmin.GarminError, match="401.*expired"):
        with garmin.connect("made-up", tmp_path / "token.json"):
            pass


@pytest.mark.parametrize(("status", "exists"), [(None, True), (404, False)])
def test_has_activity(monkeypatch, status, exists):
    def answer(self, activity_id):
        if status:
            raise HttpError(status_code=status, method="GET", url="", response_text="")
        return {}

    monkeypatch.setattr(GarminPersonalApiClient, "get_activity", answer)
    assert garmin.Client("made-up").has_activity(1) is exists


def test_has_activity_does_not_take_an_outage_for_a_deletion(monkeypatch):
    def fail(self, activity_id):
        raise HttpError(status_code=503, method="GET", url="", response_text="")

    monkeypatch.setattr(GarminPersonalApiClient, "get_activity", fail)
    with pytest.raises(HttpError):
        garmin.Client("made-up").has_activity(1)
