import pytest

from comparsa import models


def test_mock_needs_no_models():
    assert models.required("mock") == []
    assert models.download("mock", echo=lambda *_: None) == []


def test_profiles_list_models():
    full = [m.repo for m in models.required("full")]
    lite = [m.repo for m in models.required("lite")]
    assert "RedHatAI/gemma-4-26B-A4B-it-FP8-Dynamic" in full and len(full) == 4
    assert lite == ["google/gemma-4-E4B-it", "intfloat/multilingual-e5-small"]


def test_check_reports_missing(monkeypatch):
    monkeypatch.setattr(models, "_is_cached", lambda spec: spec.repo.startswith("intfloat"))
    assert models.download("lite", check_only=True, echo=lambda *_: None) == ["google/gemma-4-E4B-it"]


def test_gated_error_is_explained(monkeypatch):
    import huggingface_hub

    class GatedRepoError(Exception):
        pass

    def fail(repo, **kw):
        raise GatedRepoError("401 Client Error")

    monkeypatch.setattr(models, "_is_cached", lambda spec: False)
    monkeypatch.setattr(huggingface_hub, "snapshot_download", fail)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    with pytest.raises(models.DownloadError) as exc:
        models.download("lite", echo=lambda *_: None)
    assert "Accept the licence" in str(exc.value) and "HF_TOKEN" in str(exc.value)


def test_unknown_profile():
    with pytest.raises(ValueError):
        models.required("huge")


def test_reference_variant_override(monkeypatch):
    monkeypatch.setenv("LARGE_MODEL", "nvidia/Gemma-4-26B-A4B-NVFP4")
    assert models.required("full")[0].repo == "nvidia/Gemma-4-26B-A4B-NVFP4"
    monkeypatch.setenv("LARGE_MODEL", "")          # empty value in .env means "default"
    assert models.required("full")[0].repo == "RedHatAI/gemma-4-26B-A4B-it-FP8-Dynamic"


def test_reference_env_file_is_complete():
    from pathlib import Path
    lines = dict(l.split("=", 1) for l in Path(".env.reference").read_text().splitlines()
                 if l and not l.startswith("#"))
    assert lines["LARGE_MODEL"] == "nvidia/Gemma-4-26B-A4B-NVFP4"
    assert lines["LARGE_REVISION"] == "main" and lines["LARGE_QUANT"] == "modelopt"
    assert "HF_TOKEN" in lines
