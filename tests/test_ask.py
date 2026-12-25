"""Test chuyen model khi het luot free tier va che do hoi lien tiep, khong goi mang."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.genai import errors

sys.path.insert(0, str(Path(__file__).parent.parent))

from kestrel import ask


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


def test_tries_a_second_round_when_every_model_is_busy(monkeypatch):
    busy = errors.ServerError(503, {"error": {"message": "qua tai"}})
    failures = dict.fromkeys(ask.MODELS, busy)
    # Trong luc nghi giua hai vong thi model cuoi het qua tai
    monkeypatch.setattr(ask.time, "sleep", lambda seconds: failures.pop(ask.MODELS[-1]))
    assert ask.ask(fake_client(failures), "stores/1", "hi")[2] == ask.MODELS[-1]


def test_gives_up_after_the_last_round(monkeypatch):
    busy = errors.ServerError(503, {"error": {"message": "qua tai"}})
    monkeypatch.setattr(ask.time, "sleep", lambda seconds: None)
    with pytest.raises(errors.ServerError):
        ask.ask(fake_client(dict.fromkeys(ask.MODELS, busy)), "stores/1", "hi")


def test_other_errors_are_not_hidden():
    bad_request = errors.ClientError(400, {"error": {"message": "goi sai"}})
    with pytest.raises(errors.ClientError):
        ask.ask(fake_client({ask.MODELS[0]: bad_request}), "stores/1", "hi")


def run_main(monkeypatch, args, typed=()):
    """Chay ask.main() voi ban phim gia; tra ve cac cau hoi da gui di.

    typed: moi phan tu la mot dong go vao, hoac mot exception (Ctrl+C, Ctrl+D).
    """
    asked, lines = [], iter(typed)

    def fake_ask(client, store_name, question):
        asked.append(question)
        if question == "loi":
            raise TimeoutError("qua lau")
        return f"tra loi {question}", ["bai-a"], "model-x"

    def fake_input(prompt):
        line = next(lines)
        if isinstance(line, type):
            raise line
        return line

    monkeypatch.setattr(ask, "make_client", lambda: None)
    monkeypatch.setattr(ask, "find_store", lambda client: SimpleNamespace(name="stores/1"))
    monkeypatch.setattr(ask, "ask", fake_ask)
    monkeypatch.setattr("builtins.input", fake_input)
    monkeypatch.setattr(sys, "argv", ["ask.py", *args])
    ask.main()
    return asked


def test_question_as_argument_answers_once_and_exits(monkeypatch, capsys):
    # typed rong: neu lo hoi them thi next() se bao loi
    assert run_main(monkeypatch, ["How", "to pair?"]) == ["How to pair?"]
    assert "tra loi How to pair?" in capsys.readouterr().out


@pytest.mark.parametrize("quit_by", ["exit", "QUIT", KeyboardInterrupt, EOFError])
def test_no_argument_keeps_asking_until_quit(monkeypatch, quit_by):
    assert run_main(monkeypatch, [], ["cau 1", "  ", "cau 2", quit_by]) == ["cau 1", "cau 2"]


def test_one_failed_question_does_not_end_the_chat(monkeypatch, capsys):
    assert run_main(monkeypatch, [], ["loi", "cau 2", "exit"]) == ["loi", "cau 2"]
    out = capsys.readouterr().out
    assert "qua lau" in out and "tra loi cau 2" in out
