from review_triage.config import Settings


def test_settings_read_from_environment(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "some-model")
    assert Settings(_env_file=None).llm_model == "some-model"
