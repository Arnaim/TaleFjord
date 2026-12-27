import logging
from threading import Lock

import ctranslate2
from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)
# Cache at most one model, keyed by size and processing device.
_model = None
_model_key = None
_model_lock = Lock()
CUDA_FALLBACK = "NVIDIA acceleration unavailable or failed; using CPU instead."


class TranscriptionCancelled(Exception):
    """A client disconnected or cancelled the transcription."""


def check_cancelled(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise TranscriptionCancelled()


def clear_model():
    global _model, _model_key
    with _model_lock:
        _model = None
        _model_key = None


def get_model(model_size, device="cpu"):
    global _model, _model_key
    key = (model_size, device)
    with _model_lock:
        if _model is None or _model_key != key:
            _model = None
            _model_key = None
            if device == "cuda" and ctranslate2.get_cuda_device_count() < 1:
                raise RuntimeError("No CUDA device detected")
            precision = "int8_float16" if device == "cuda" else "int8"
            _model = WhisperModel(model_size, device=device, compute_type=precision)
            _model_key = key
        return _model


def _transcribe(file_path, model_size, language, progress_callback, cancel_event, device):
    check_cancelled(cancel_event)
    model = get_model(model_size, device)
    check_cancelled(cancel_event)
    segments, info = model.transcribe(file_path, language=language, beam_size=5)
    transcript = []
    timed_segments = []

    for segment in segments:
        check_cancelled(cancel_event)
        text = segment.text.strip()
        if text:
            transcript.append(text)
            timed_segments.append({
                "start": segment.start, "end": segment.end, "text": text,
            })
        if progress_callback and info.duration:
            progress = int(segment.end / info.duration * 100)
            progress_callback(max(0, min(progress, 99)))

    check_cancelled(cancel_event)
    if progress_callback:
        progress_callback(100)
    return {
        "text": " ".join(transcript),
        "language": info.language,
        "duration": info.duration,
        "segments": timed_segments,
        "device": device,
        "model": model_size,
    }


def transcribe_audio(
    file_path, model_size="base", language=None, progress_callback=None,
    cancel_event=None, device="cpu", status_callback=None,
):
    if device not in {"cpu", "cuda"}:
        raise ValueError("Invalid processing device")
    if device == "cpu":
        return _transcribe(file_path, model_size, language, progress_callback, cancel_event, "cpu")

    try:
        return _transcribe(file_path, model_size, language, progress_callback, cancel_event, "cuda")
    except (RuntimeError, OSError, ValueError):
        # CUDA libraries can fail during model loading OR lazy segment iteration.
        # Retry from the beginning once; never return partial GPU captions.
        logger.warning("CUDA transcription failed; retrying on CPU", exc_info=True)
    clear_model()
    check_cancelled(cancel_event)
    if status_callback:
        status_callback(CUDA_FALLBACK)
    result = _transcribe(file_path, model_size, language, progress_callback, cancel_event, "cpu")
    result["warning"] = CUDA_FALLBACK
    return result
