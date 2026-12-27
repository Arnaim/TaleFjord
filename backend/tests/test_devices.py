import unittest
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import transcriber as t


class DeviceTests(unittest.TestCase):
    def setUp(self):
        t.clear_model()
        self.addCleanup(t.clear_model)

    def test_cpu_default_and_cache(self):
        with patch.object(t, "WhisperModel") as model, patch.object(t.ctranslate2, "get_cuda_device_count") as count:
            self.assertIs(t.get_model("base"), t.get_model("base"))
            model.assert_called_once_with("base", device="cpu", compute_type="int8")
            count.assert_not_called()

    def test_gpu_cache_key(self):
        with patch.object(t, "WhisperModel") as model, patch.object(t.ctranslate2, "get_cuda_device_count", return_value=1):
            t.get_model("base")
            t.get_model("base", "cuda")
            model.assert_called_with("base", device="cuda", compute_type="int8_float16")
            self.assertEqual(model.call_count, 2)

    def test_missing_gpu_falls_back(self):
        with patch.object(t.ctranslate2, "get_cuda_device_count", return_value=0), patch.object(t, "WhisperModel") as model:
            model.return_value.transcribe.return_value = (
                [SimpleNamespace(start=0, end=1, text="Hello")],
                SimpleNamespace(duration=1, language="en"),
            )
            notices = []
            result = t.transcribe_audio("sample.wav", device="cuda", status_callback=notices.append)
            self.assertEqual(result["device"], "cpu")
            self.assertEqual(result["text"], "Hello")
            self.assertEqual(notices, [t.CUDA_FALLBACK])
            self.assertEqual(result["warning"], t.CUDA_FALLBACK)
            model.assert_called_once_with("base", device="cpu", compute_type="int8")

    def test_lazy_cuda_failure_restarts_without_partial_text(self):
        def gpu_segments():
            yield SimpleNamespace(start=0, end=1, text="Partial")
            raise RuntimeError("CUDA failure")
        info = SimpleNamespace(duration=2, language="en")
        with patch.object(t.ctranslate2, "get_cuda_device_count", return_value=1), patch.object(t, "WhisperModel") as constructor:
            gpu = SimpleNamespace(transcribe=lambda *a, **k: (gpu_segments(), info))
            cpu = SimpleNamespace(transcribe=lambda *a, **k: ([SimpleNamespace(start=0, end=2, text="Complete")], info))
            constructor.side_effect = [gpu, cpu]
            result = t.transcribe_audio("sample.wav", device="cuda")
            self.assertEqual(result["device"], "cpu")
            self.assertEqual(result["text"], "Complete")
            self.assertEqual(len(result["segments"]), 1)

    def test_cancellation_does_not_retry(self):
        cancel = Event()
        cancel.set()
        with patch.object(t, "WhisperModel") as model:
            with self.assertRaises(t.TranscriptionCancelled):
                t.transcribe_audio("sample.wav", device="cuda", cancel_event=cancel)
            model.assert_not_called()

    def test_successful_cuda(self):
        with patch.object(t.ctranslate2, "get_cuda_device_count", return_value=1), patch.object(t, "WhisperModel") as model:
            model.return_value.transcribe.return_value = (
                [SimpleNamespace(start=0, end=1, text="Hello")],
                SimpleNamespace(duration=1, language="en"),
            )
            result = t.transcribe_audio("sample.wav", device="cuda")
            self.assertEqual(result["device"], "cuda")
            self.assertNotIn("warning", result)
