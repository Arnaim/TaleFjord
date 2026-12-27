import json
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from faster_whisper.utils import available_models

import main


class APITest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)

    def test_health_and_interface(self):
        self.assertEqual(self.client.get("/health").json()["status"], "healthy")
        self.assertIn("TaleFjord", self.client.get("/app/").text)
        self.assertEqual(self.client.get("/app/script.js").status_code, 200)

    def test_supported_models_match_installed_whisper(self):
        self.assertTrue(main.MODELS.issubset(set(available_models())))
        self.assertIn("base", main.MODELS)

    def test_advanced_models_are_forwarded(self):
        for name in ("medium", "large-v3-turbo", "large-v3"):
            with self.subTest(model=name), patch.object(main, "transcribe_audio", return_value={"text": "Hello", "model": name}) as worker:
                response = self.client.post("/api/transcribe", files={"file": ("test.wav", b"sample")}, data={"model": name})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(worker.call_args.args[1], name)
                self.assertIn(name, response.text)

    def test_invalid_model(self):
        response = self.client.post("/api/transcribe", files={"file": ("test.wav", b"sample")}, data={"model": "invalid"})
        self.assertEqual(response.status_code, 400)

    def test_invalid_device(self):
        response = self.client.post("/api/transcribe", files={"file": ("test.wav", b"sample")}, data={"device": "metal"})
        self.assertEqual(response.status_code, 400)

    def test_cuda_fallback_notice(self):
        def fake_transcribe(path, model, language, callback, cancel_event, device, status_callback):
            self.assertEqual(device, "cuda")
            callback(50)
            status_callback("Switching to CPU")
            callback(10)
            return {"text": "Hi", "device": "cpu", "warning": "Switching to CPU"}
        with patch.object(main, "transcribe_audio", fake_transcribe):
            response = self.client.post("/api/transcribe", files={"file": ("test.wav", b"sample")}, data={"device": "cuda"})
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        self.assertIn({"warning": "Switching to CPU", "progress": 0}, events)
        self.assertIn({"progress": 10}, events)
        self.assertEqual(events[-2]["complete"]["device"], "cpu")

    def test_invalid_language(self):
        response = self.client.post("/api/transcribe", files={"file": ("test.wav", b"sample")}, data={"language": "invalid"})
        self.assertEqual(response.status_code, 400)

    def test_invalid_file_type(self):
        response = self.client.post("/api/transcribe", files={"file": ("test.exe", b"sample")})
        self.assertEqual(response.status_code, 415)

    def test_empty_file(self):
        response = self.client.post("/api/transcribe", files={"file": ("test.wav", b"")})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(main.job_lock.locked())

    def test_size_limit(self):
        with patch.object(main, "MAX_UPLOAD_BYTES", 3):
            response = self.client.post("/api/transcribe", files={"file": ("test.wav", b"sample")})
        self.assertEqual(response.status_code, 413)
        self.assertFalse(main.job_lock.locked())

    def test_stream_and_temp_cleanup(self):
        paths = []

        def fake_transcribe(path, model, language, callback, cancel_event, device, status_callback):
            self.assertEqual(device, "cpu")
            paths.append(Path(path))
            self.assertEqual(Path(path).read_bytes(), b"sample")
            self.assertEqual(model, "base")
            self.assertIsNone(language)
            callback(25)
            callback(100)
            return {"text": "Hello world", "language": "en", "duration": 2.0, "segments": []}

        with patch.object(main, "transcribe_audio", fake_transcribe):
            response = self.client.post("/api/transcribe", files={"file": ("test.wav", b"sample")})
        self.assertEqual(response.status_code, 200)
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        self.assertIn({"progress": 25}, events)
        self.assertTrue(any(event.get("complete", {}).get("text") == "Hello world" for event in events))
        self.assertEqual(events[-1], {"finished": True})
        self.assertTrue(paths)
        self.assertFalse(paths[0].exists())
        self.assertFalse(main.job_lock.locked())

    def test_worker_error_is_safe(self):
        with patch.object(main, "transcribe_audio", side_effect=RuntimeError("private path")):
            response = self.client.post("/api/transcribe", files={"file": ("test.wav", b"sample")})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Transcription failed", response.text)
        self.assertNotIn("private path", response.text)
        self.assertFalse(main.job_lock.locked())


if __name__ == "__main__":
    unittest.main()
