"""Model weights: list, check and download the models a backend profile needs.

    python -m comparsa download                 # models of the active profile (COMPARSA_PROFILE)
    python -m comparsa download --profile lite  # models of another profile
    python -m comparsa download --check         # only report what is missing

Weights go to the Hugging Face cache (``HF_HOME``; ``./models`` when run through Docker
Compose), the same directory the vLLM containers read from. Gated models (e.g. Gemma) need
the licence accepted on huggingface.co and a token in ``HF_TOKEN``.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from . import settings

# files vLLM never needs: alternative runtimes and formats
IGNORE = ["*.gguf", "*.onnx", "onnx/*", "openvino/*", "*.msgpack", "*.h5", "*.ot",
          "tf_model*", "flax_model*", "original/*"]


@dataclass(frozen=True)
class ModelSpec:
    repo: str
    revision: str | None = None
    gated: bool = False


class DownloadError(RuntimeError):
    pass


def required(profile: str | None = None) -> list[ModelSpec]:
    """Models listed under ``profiles.<profile>.models`` in the configuration."""
    raw = settings.get().raw
    profile = profile or settings.get().profile
    if profile not in raw.get("profiles", {}):
        raise ValueError(f"Unknown profile '{profile}'. Available: {list(raw['profiles'])}")
    items = raw["profiles"][profile].get("models") or []
    specs = []
    for i in items:
        # an entry may name an environment variable that replaces its repo (e.g. LARGE_MODEL)
        override = os.environ.get(i["env"], "").strip() if i.get("env") else ""
        repo = override or i["repo"]
        specs.append(ModelSpec(repo=repo, revision=None if override else i.get("revision"),
                               gated=bool(i.get("gated"))))
    return specs


def _is_cached(spec: ModelSpec) -> bool:
    from huggingface_hub import snapshot_download

    try:
        snapshot_download(spec.repo, revision=spec.revision, local_files_only=True,
                          ignore_patterns=IGNORE)
        return True
    except Exception:  # noqa: BLE001 - any failure means "not fully cached"
        return False


def _explain(spec: ModelSpec, err: Exception) -> str:
    name = type(err).__name__
    url = f"https://huggingface.co/{spec.repo}"
    denied = "401" in str(err) or "403" in str(err)
    if name == "GatedRepoError" or (spec.gated and denied):
        hint = ("set HF_TOKEN (https://huggingface.co/settings/tokens)" if not os.environ.get("HF_TOKEN")
                else "check that the token in HF_TOKEN belongs to the account that accepted it")
        return (f"{spec.repo}: access denied. Accept the licence at {url} and {hint}. "
                "If you have already done so, check that this machine can reach huggingface.co.")
    if name == "RepositoryNotFoundError":
        return f"{spec.repo}: repository not found ({url})."
    if name == "RevisionNotFoundError":
        return f"{spec.repo}: revision '{spec.revision}' not found."
    if denied or name in {"LocalEntryNotFoundError", "ConnectionError", "ProxyError"}:
        return (f"{spec.repo}: huggingface.co could not be reached ({name}). Check the network, "
                "proxy or firewall of this machine.")
    return f"{spec.repo}: {name}: {err}"


def download(profile: str | None = None, check_only: bool = False, echo=print) -> list[str]:
    """Download every missing model of ``profile``. Returns the repos still missing."""
    specs = required(profile)
    profile = profile or settings.get().profile
    if not specs:
        echo(f"Profile '{profile}' needs no model weights.")
        return []

    from huggingface_hub import snapshot_download

    missing: list[str] = []
    errors: list[str] = []
    for spec in specs:
        if _is_cached(spec):
            echo(f"ok        {spec.repo}")
            continue
        if check_only:
            echo(f"missing   {spec.repo}")
            missing.append(spec.repo)
            continue
        echo(f"download  {spec.repo}{' (gated)' if spec.gated else ''} ...")
        try:
            snapshot_download(spec.repo, revision=spec.revision, ignore_patterns=IGNORE,
                              token=os.environ.get("HF_TOKEN") or None)
            echo(f"ok        {spec.repo}")
        except Exception as err:  # noqa: BLE001 - reported together below
            missing.append(spec.repo)
            errors.append(_explain(spec, err))
    if errors:
        raise DownloadError("Some models could not be downloaded:\n- " + "\n- ".join(errors))
    return missing
