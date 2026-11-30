import pytest

from tests_external.config import required_settings


def test_external_navigation_requires_all_configured_inputs(monkeypatch) -> None:
    keys = [
        "PORTAFOLIO_CARLOSAN1708_E2E_URL",
        "PORTAFOLIO_CARLOSAN1708_E2E_LINK",
        "PORTAFOLIO_CARLOSAN1708_E2E_HEADING",
    ]
    for key in keys:
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ValueError) as missing:
        required_settings(*keys)
    assert ", ".join(keys) in str(missing.value)

    monkeypatch.setenv(keys[0], "https://example.test")
    monkeypatch.setenv(keys[1], " Browse ")
    monkeypatch.setenv(keys[2], "  ")
    with pytest.raises(ValueError, match="configuration: PORTAFOLIO_CARLOSAN1708_E2E_HEADING$"):
        required_settings(*keys)
    monkeypatch.setenv(keys[2], "Projects")
    assert required_settings(*keys) == ["https://example.test", "Browse", "Projects"]
