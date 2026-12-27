"""Headless browser smoke test with synthetic media and mocked inference."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
import wave

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def wav_bytes():
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\0\0" * 48000)
    return output.getvalue()


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8765"],
        cwd=ROOT / "backend",
    )
    try:
        for _ in range(100):
            try:
                with urlopen("http://127.0.0.1:8765/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(.2)
        else:
            raise RuntimeError("Local test server failed to start")

        result = {"text": "Hello world. বাংলা text.", "language": "en",
                  "duration": 3, "device": "cpu", "model": "base",
                  "segments": [{"start": 0, "end": 1, "text": "Hello world."},
                               {"start": 1, "end": 2, "text": "বাংলা text."}]}
        events = "".join("data: " + json.dumps(event) + "\n\n" for event in
                         [{"progress": 50}, {"complete": result}, {"finished": True}])
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 900}, accept_downloads=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.route("**/api/transcribe", lambda route: route.fulfill(
                status=200, content_type="text/event-stream", body=events))
            page.goto("http://127.0.0.1:8765/app/")
            expect(page.locator("#model")).to_have_value("base")
            expect(page.locator("#device")).to_have_value("cpu")
            page.locator("#model").select_option("large-v3-turbo")
            expect(page.locator("#model-hint")).to_contain_text("demanding on CPU")
            page.locator("#model").select_option("base")
            page.locator("#file-input").set_input_files({
                "name": "sample.wav", "mimeType": "audio/wav", "buffer": wav_bytes()})
            page.locator("#transcribe-button").click()
            expect(page.locator("#result-section")).to_be_visible()
            expect(page.locator("#result-meta")).to_contain_text("CPU")
            expect(page.locator("#transcript-text")).to_have_text(result["text"])
            page.locator("#subtitle-panel summary").click()
            page.locator("#subtitle-search").fill("বাংলা")
            expect(page.locator(".subtitle-row:visible")).to_have_count(1)
            page.locator("#subtitle-search").fill("")
            expect(page.locator(".subtitle-row:visible")).to_have_count(2)
            page.wait_for_function("document.querySelector('#media-player audio').readyState >= 1")
            page.locator(".caption-seek").nth(1).click()
            page.wait_for_function("document.querySelector('#media-player audio').currentTime >= 1")
            page.locator("#media-player audio").evaluate("(audio) => audio.pause()")
            page.locator(".subtitle-row textarea").nth(1).fill("Edited caption")
            with page.expect_download() as info:
                page.locator("#srt-button").click()
            with tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "sample.srt"
                info.value.save_as(target)
                assert "Edited caption" in target.read_text(encoding="utf-8")
            page.screenshot(path=str(ROOT / "browser-smoke.png"), full_page=True)
            page.locator("#remove-file").click()
            expect(page.locator("#media-player audio")).to_have_count(0)
            expect(page.locator("#result-section")).to_be_hidden()
            assert not errors, errors
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=15)


if __name__ == "__main__":
    main()
