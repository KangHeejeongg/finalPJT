from app.settings import PROFILES, load_settings


def test_load_settings_uses_known_profile(monkeypatch):
    monkeypatch.setenv("LKS_PROFILE", "runpod")
    settings = load_settings()
    assert settings.profile == PROFILES["runpod"]
    assert settings.static_dir.exists()
    assert settings.audio_dir.exists()
    assert settings.video_dir.exists()

