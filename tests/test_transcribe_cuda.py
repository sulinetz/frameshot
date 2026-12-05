"""Тесты определения CUDA DLL и отката при отсутствии cublas64_12.dll."""
from __future__ import annotations

import ctypes
import site
import sys
import types
from pathlib import Path

import pytest

from vertcut import transcribe


def test_setup_cuda_dlls_checks_user_site_packages(tmp_path: Path, monkeypatch):
    user_site = tmp_path / "user_site"
    cublas_bin = user_site / "nvidia" / "cublas" / "bin"
    cublas_bin.mkdir(parents=True)

    added: list[str] = []
    monkeypatch.setattr(transcribe, "_CUDA_STATE", {})
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(site, "getsitepackages", lambda: [])
    monkeypatch.setattr(site, "getusersitepackages", lambda: str(user_site))
    monkeypatch.setattr(transcribe.os, "add_dll_directory", lambda p: added.append(p), raising=False)

    transcribe._setup_cuda_dlls()
    assert str(cublas_bin) in added


def test_cuda_available_returns_false_when_cublas_dll_missing(monkeypatch):
    monkeypatch.setattr(transcribe, "_CUDA_STATE", {"dlls": True})
    monkeypatch.setattr(sys, "platform", "win32")
    fake_ct2 = types.SimpleNamespace(
        get_cuda_device_count=lambda: 1,
        get_supported_compute_types=lambda dev: {"float16"},
    )
    monkeypatch.setitem(sys.modules, "ctranslate2", fake_ct2)

    def fail_dll(name):
        raise OSError(f"missing {name}")

    monkeypatch.setattr(ctypes, "WinDLL", fail_dll)
    assert transcribe._cuda_available() is False
    assert "cublas64_12.dll" in transcribe._CUDA_STATE.get("reason", "")


def test_consume_reraises_cublas_error_from_batched(monkeypatch, tmp_path: Path):
    def fail_batched(*args, **kwargs):
        raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")

    monkeypatch.setattr(transcribe, "_decode_batched", fail_batched)
    with pytest.raises(RuntimeError, match="cublas64_12.dll"):
        transcribe._consume(None, tmp_path / "a.wav", None, True, 0.0, 10.0, None, {}, batched=True)
