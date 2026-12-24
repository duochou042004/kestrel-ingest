"""Test viec chuyen model khi het luot free tier, khong goi mang."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.genai import errors

sys.path.insert(0, str(Path(__file__).parent.parent))

import ask


def fake_client(failures):
    """failures: {model: exception}; model khong co trong do thi tra loi binh thuong."""

    def generate_content(model, contents, config):
        if model in failures:
            raise failures[model]
        chunk = SimpleNamespace(retrieved_context=SimpleNamespace(title="bai-a"))
        metadata = SimpleNamespace(grounding_chunks=[chunk, chunk])
        return SimpleNamespace(
            text="ok", candidates=[SimpleNamespace(grounding_metadata=metadata)]
        )

    return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))


def test_falls_back_to_next_model_on_quota_or_timeout():
    quota = errors.ClientError(429, {"error": {"message": "het luot"}})
    client = fake_client({ask.MODELS[0]: quota, ask.MODELS[1]: TimeoutError()})
    assert ask.ask(client, "stores/1", "hi") == ("ok", ["bai-a"], ask.MODELS[2])


def test_other_errors_are_not_hidden():
    bad_request = errors.ClientError(400, {"error": {"message": "goi sai"}})
    with pytest.raises(errors.ClientError):
        ask.ask(fake_client({ask.MODELS[0]: bad_request}), "stores/1", "hi")
