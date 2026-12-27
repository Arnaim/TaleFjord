import asyncio
import json
import logging
import os
import tempfile
import threading
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from transcriber import transcribe_audio, TranscriptionCancelled

logger = logging.getLogger(__name__)
app = FastAPI(title="TaleFjord API")
MAX_UPLOAD_BYTES = 512 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024
MODELS = {"tiny", "base", "small", "medium", "large-v3-turbo", "large-v3"}
DEVICES = {"cpu", "cuda"}
LANGUAGES = {"auto", "en", "bn", "ar", "de", "es", "fr", "hi", "it", "ja", "ko", "pt", "ru", "zh"}
MEDIA_SUFFIXES = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".wma", ".mp4", ".webm", ".mov", ".mkv", ".avi"}
# One CPU-intensive job at a time. Keep the slot until the worker actually exits.
job_lock = asyncio.Lock()
active_tasks = set()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://localhost:5500"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {"message": "TaleFjord API is running!", "interface": "/app/"}


@app.get("/health")
def health():
    return {"status": "healthy", "busy": job_lock.locked()}


def remove_temp(path):
    if path:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        except OSError:
            logger.exception("Unable to remove temporary media")


@app.post("/api/transcribe")
async def transcribe(
    file: UploadFile = File(...),
    language: str = Form("auto"),
    model: str = Form("base"),
    device: str = Form("cpu"),
):
    temp_path = None
    acquired = False
    upload_complete = False
    try:
        if device not in DEVICES:
            raise HTTPException(400, "Invalid processing device")
        if model not in MODELS:
            raise HTTPException(400, "Invalid model selection")
        if language not in LANGUAGES:
            raise HTTPException(400, "Invalid language selection")
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in MEDIA_SUFFIXES:
            raise HTTPException(415, "Unsupported media format")
        if file.size is not None and file.size > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "File exceeds the 512 MiB limit")
        if job_lock.locked():
            raise HTTPException(409, "Another transcription is running. Try again shortly.")
        await job_lock.acquire()
        acquired = True

        size = 0
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp:
            temp_path = temp.name
            while chunk := await file.read(CHUNK_BYTES):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "File exceeds the 512 MiB limit")
                temp.write(chunk)
        if not size:
            raise HTTPException(400, "The selected file is empty")
        upload_complete = True
    except BaseException:
        remove_temp(temp_path)
        if acquired:
            job_lock.release()
        raise
    finally:
        try:
            await file.close()
        except BaseException:
            if upload_complete:
                remove_temp(temp_path)
                job_lock.release()
            raise

    queue = asyncio.Queue()
    loop = asyncio.get_running_loop()
    cancelled = threading.Event()
    last_progress = -1

    def report_progress(progress):
        nonlocal last_progress
        if not cancelled.is_set() and progress > last_progress:
            last_progress = progress
            loop.call_soon_threadsafe(queue.put_nowait, {"progress": progress})

    def report_status(message):
        nonlocal last_progress
        last_progress = -1
        if not cancelled.is_set():
            loop.call_soon_threadsafe(queue.put_nowait, {"warning": message, "progress": 0})

    def worker():
        try:
            return transcribe_audio(
                temp_path, model, None if language == "auto" else language,
                report_progress, cancelled, device, report_status,
            )
        finally:
            remove_temp(temp_path)

    async def run_transcription():
        try:
            result = await asyncio.to_thread(worker)
            if not cancelled.is_set():
                await queue.put({"complete": result})
        except TranscriptionCancelled:
            await queue.put({"cancelled": True})
        except Exception:
            logger.exception("Transcription failed")
            await queue.put({"error": "Transcription failed. Check the media format and backend logs."})
        finally:
            job_lock.release()
            await queue.put(None)

    task = asyncio.create_task(run_transcription())
    active_tasks.add(task)
    task.add_done_callback(active_tasks.discard)

    async def event_stream():
        try:
            while True:
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": working\n\n"
                    continue
                if message is None:
                    break
                yield f"data: {json.dumps(message, ensure_ascii=False)}\n\n"
            yield 'data: {"finished": true}\n\n'
        finally:
            # Do not cancel to_thread: it cannot stop an active native inference.
            # The worker owns the file and releases the slot when it really exits.
            cancelled.set()

    return StreamingResponse(
        event_stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


frontend = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/app", StaticFiles(directory=frontend, html=True), name="frontend")
