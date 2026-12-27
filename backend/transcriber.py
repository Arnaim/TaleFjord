from threading import Lock

from faster_whisper import WhisperModel

# Cache the most recently used model, rather than keeping every model in RAM.
_model = None
_model_size = None
_model_lock = Lock()


class TranscriptionCancelled(Exception):
    """A client disconnected or cancelled the transcription."""


def check_cancelled(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise TranscriptionCancelled()


def get_model(model_size):
    global _model, _model_size
    with _model_lock:
        if _model is None or _model_size != model_size:
            _model = None
            _model_size = None
            _model = WhisperModel(model_size, device="cpu", compute_type="int8")
            _model_size = model_size
        return _model


def transcribe_audio(
    file_path, model_size="base", language=None, progress_callback=None,
    cancel_event=None,
):
    check_cancelled(cancel_event)
    model = get_model(model_size)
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
    }
