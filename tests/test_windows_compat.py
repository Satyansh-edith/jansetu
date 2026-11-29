"""Regressions for Windows speech, Unicode paths and file handling."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest


@pytest.fixture
def speaker(monkeypatch):
    from yojana_sahayak.tts import speaker
    speaker.backend.cache_clear()
    monkeypatch.setattr(speaker, 'TTS_BACKEND', 'auto')
    monkeypatch.setattr(speaker.sys, 'platform', 'win32')
    yield speaker
    speaker.backend.cache_clear()


def test_windows_detects_standard_espeak_install(speaker, monkeypatch, tmp_path):
    exe = tmp_path / 'Program Files' / 'eSpeak NG' / 'espeak-ng.exe'
    exe.parent.mkdir(parents=True)
    exe.touch()
    for name in ('ProgramW6432', 'ProgramFiles', 'ProgramFiles(x86)'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('ProgramFiles', str(exe.parent.parent))
    monkeypatch.setattr(speaker.shutil, 'which', lambda _: None)
    assert speaker._espeak_executable() == str(exe)
    assert speaker.backend() == 'espeak'


def test_windows_wav_playback_uses_native_api(speaker, monkeypatch):
    play = Mock()
    monkeypatch.setitem(sys.modules, 'winsound', SimpleNamespace(PlaySound=play, SND_FILENAME=131072))
    speaker.play('C:\\Users\\Citizen\\answer.wav')
    play.assert_called_once_with('C:\\Users\\Citizen\\answer.wav', 131072)


def test_windows_does_not_select_apple_asr(monkeypatch):
    from yojana_sahayak.asr import whisper
    whisper.backend.cache_clear()
    monkeypatch.setattr(whisper, 'ASR_BACKEND', 'auto')
    monkeypatch.setattr(whisper.platform, 'system', lambda: 'Windows')
    monkeypatch.setattr(whisper, '_has', lambda module: module == 'mlx_whisper')
    try:
        assert whisper.backend() == 'none'
        monkeypatch.setattr(whisper, '_has', lambda module: module == 'faster_whisper')
        whisper.backend.cache_clear()
        assert whisper.backend() == 'faster-whisper'
    finally:
        whisper.backend.cache_clear()


def test_mic_recording_writes_valid_closed_wav(monkeypatch):
    from scipy.io import wavfile
    from yojana_sahayak.asr import whisper
    monkeypatch.setitem(sys.modules, 'sounddevice', SimpleNamespace(
        rec=lambda *a, **k: np.zeros((16000, 1), dtype=np.float32), wait=lambda: None))
    path = Path(whisper.record_mic(1))
    try:
        rate, samples = wavfile.read(path)
        assert rate == 16000 and len(samples) == 16000
    finally:
        path.unlink()


def test_warmup_closes_and_removes_temporary_audio(monkeypatch):
    from yojana_sahayak.agent.pipeline import YojanaPipeline
    from yojana_sahayak.asr import whisper
    from yojana_sahayak.tts import speaker
    paths = []

    def transcribe(path, **kwargs):
        import soundfile as sf
        audio, rate = sf.read(path)
        assert rate == 16000 and len(audio) == 16000
        # Renaming requires closed handles on Windows.
        original = Path(path)
        renamed = original.with_suffix('.renamed.wav')
        original.rename(renamed)
        renamed.rename(original)
        paths.append(original)
        return {}

    monkeypatch.setattr(whisper, 'transcribe', transcribe)
    monkeypatch.setattr(speaker, 'synthesize', lambda *a, **k: None)
    retriever = SimpleNamespace(build_index=lambda: None, retrieve=lambda *a, **k: [])
    status = YojanaPipeline(retriever).warmup(speech=True)
    assert status['asr'] is True and len(paths) == 1 and not paths[0].exists()


def test_faiss_cache_round_trip_with_unicode_path(tmp_path, monkeypatch):
    from yojana_sahayak.rag.retriever import SchemeRetriever
    cache = tmp_path / 'जनसेतु user' / 'index'
    first = SchemeRetriever(cache_dir=cache, longtail_paths=[])
    monkeypatch.setattr(first, '_encode', lambda texts: np.ones((len(texts), 4), dtype=np.float32) / 2)
    first.build_index()
    second = SchemeRetriever(cache_dir=cache, longtail_paths=[])
    monkeypatch.setattr(second, '_encode', lambda _: pytest.fail('Expected a cached index'))
    second.build_index()
    assert second.doc_count == first.doc_count > 0
    assert second._index.ntotal == first._index.ntotal
