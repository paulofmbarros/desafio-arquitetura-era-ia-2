from assistant import config, telemetry


class FakeSpan:
    def __init__(self):
        self.attrs = {}

    def set_attribute(self, key, value):
        self.attrs[key] = value


def test_capture_is_noop_in_production(monkeypatch):
    monkeypatch.setattr(config, "CAPTURE_CONTENT", False)
    span = FakeSpan()
    telemetry.capture(span, "app.question", "Quantos dias?")
    assert span.attrs == {}


def test_capture_writes_in_development(monkeypatch):
    monkeypatch.setattr(config, "CAPTURE_CONTENT", True)
    span = FakeSpan()
    telemetry.capture(span, "app.question", "Quantos dias?")
    assert span.attrs == {"app.question": "Quantos dias?"}


def test_capture_follows_app_env():
    assert config.capture_content_for("development") is True
    assert config.capture_content_for("production") is False
    assert config.capture_content_for("staging") is False
