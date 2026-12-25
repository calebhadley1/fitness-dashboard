import plistlib

from fitness_dashboard import config, schedule


def test_scheduling_before_the_first_sync_prepares_the_log_folder(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    monkeypatch.setattr(schedule, "PLIST", tmp_path / "agents" / "job.plist")
    monkeypatch.setattr(schedule, "_launchctl", lambda *args, **kwargs: calls.append(args[0]))
    schedule.turn_on(7)
    job = plistlib.loads(schedule.PLIST.read_bytes())
    assert job["StartCalendarInterval"] == {"Hour": 7, "Minute": 0}
    assert job["ProgramArguments"][-1] == "sync"
    assert job["StandardErrorPath"] == str(tmp_path / "data" / "sync.log")
    assert (tmp_path / "data").is_dir()
    assert calls == ["bootstrap"]
