import pytest
from garmin_personal_api import HttpError, PersonalApiAuthenticator

from fitness_dashboard import garmin


def test_an_expired_key_is_explained(tmp_path, monkeypatch):
    def refuse(self, api_key):
        raise HttpError(status_code=401, method="POST", url="https://x.test", response_text="")

    monkeypatch.setattr(PersonalApiAuthenticator, "obtain_token", refuse)
    with pytest.raises(garmin.GarminError, match="401.*expired"):
        with garmin.connect("made-up", tmp_path / "token.json"):
            pass
