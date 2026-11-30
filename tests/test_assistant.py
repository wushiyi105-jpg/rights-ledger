import pytest

from rights_ledger.app.assistant import Extraction, generate_draft
from rights_ledger.iface.config import PRODUCT
from rights_ledger.iface.settings_store import SettingsStore
from rights_ledger.ports.model_client import ModelError


class Stub:
    def __init__(self, payload):
        self.payload = payload
        self.seen = ""

    def propose_fields(self, text):
        self.seen = text
        return self.payload


def test_extraction_model_validates_and_marks_every_candidate_pending():
    stub = Stub(
        {
            "fields": {
                "name": "雾港主视觉",
                "channels": "web,social,print",
                "expiry": "2027-12-31",
                "credit": "摄影 阿岚",
                "not_in_whitelist": "ignore me",
            },
            "sources": [{"field": "expiry", "page": "2", "quote": "至 2027-12-31 止"}],
            "missing": [{"field": "territory", "reason": "原文未写"}],
        }
    )
    draft = generate_draft("授权原文", stub, PRODUCT["ai_fields"])
    assert stub.seen == "授权原文"
    assert "not_in_whitelist" not in draft["fields"]
    assert draft["fields"]["channels"] == "web,social,print"
    assert draft["needs_review"] is True
    assert all(item["status"] == "待确认" for item in draft["field_proposals"])
    source = next(item for item in draft["field_proposals"] if item["field"] == "expiry")
    assert "第 2 页" in source["source"]
    assert any("territory" in item for item in draft["missing"])


def test_empty_input_and_empty_extraction():
    with pytest.raises(ModelError, match="粘贴"):
        generate_draft("   ", Stub({}), PRODUCT["ai_fields"])
    draft = generate_draft("原文", Stub({"fields": {}}), PRODUCT["ai_fields"])
    assert draft["ready"] is False
    assert draft["field_proposals"] == []
    assert len(draft["missing"]) == len(PRODUCT["ai_fields"])


def test_extraction_rejects_wrong_shape():
    with pytest.raises(Exception):
        Extraction.model_validate({"fields": "not-a-dict"})


def test_settings_encrypts_key_and_clears_it(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    assert store.ai_config() is None
    store.save_ai("https://example.com/v1", "fake-model", "sk-secret-9876")
    config = store.ai_config()
    assert config == {"base_url": "https://example.com/v1", "model": "fake-model", "api_key": "sk-secret-9876"}
    raw = (tmp_path / "settings.json").read_text("utf-8")
    assert "sk-secret-9876" not in raw
    assert store.ai_view()["key_mask"].endswith("9876")
    store.delete_key()
    assert store.ai_config() is None
    assert store.ai_view()["has_key"] is False
