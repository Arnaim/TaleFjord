import { timestamp, subtitleFile } from "./exports.mjs";
// Same-origin UI served by FastAPI; retain the legacy port-5500 development option.
const API_URL = location.pathname.startsWith("/app/") 
  ? "/api/transcribe" : "http://127.0.0.1:8000/api/transcribe";
const MAX_UPLOAD_BYTES = 512 * 1024 * 1024;

const fileInput = document.querySelector("#file-input");
const dropzone = document.querySelector("#dropzone");
const browseButton = document.querySelector("#browse-button");
const fileCard = document.querySelector("#file-card");
const fileName = document.querySelector("#file-name");
const fileSize = document.querySelector("#file-size");
const fileType = document.querySelector("#file-type");
const removeFileButton = document.querySelector("#remove-file");
const transcribeButton = document.querySelector("#transcribe-button");
const languageSelect = document.querySelector("#language");
const modelSelect = document.querySelector("#model");
const deviceSelect = document.querySelector("#device");
const deviceWarning = document.querySelector("#device-warning");
const progressArea = document.querySelector("#progress-area");
const progressLabel = document.querySelector("#progress-label");
const progressPercent = document.querySelector("#progress-percent");
const progressFill = document.querySelector("#progress-fill");
const progressDetail = document.querySelector("#progress-detail");
const cancelButton = document.querySelector("#cancel-button");
const resultSection = document.querySelector("#result-section");
const resultMeta = document.querySelector("#result-meta");
const transcriptText = document.querySelector("#transcript-text");
const wordCount = document.querySelector("#word-count");
const copyButton = document.querySelector("#copy-button");
const downloadButton = document.querySelector("#download-button");
const errorMessage = document.querySelector("#error-message");

let selectedFile = null;
let activeController = null;
let transcriptFilename = "talefjord-transcript.txt";
let subtitles = [];
const subtitlePanel = document.querySelector("#subtitle-panel");
const subtitleList = document.querySelector("#subtitle-list");
const segmentCount = document.querySelector("#segment-count");
const modelHint = document.querySelector("#model-hint");
const mediaPanel = document.querySelector("#media-panel");
const mediaPlayer = document.querySelector("#media-player");
const mediaName = document.querySelector("#media-name");
const mediaNotice = document.querySelector("#media-notice");
const subtitleSearch = document.querySelector("#subtitle-search");
const subtitleMatches = document.querySelector("#subtitle-matches");
let sourceURL = null;
let player = null;

const modelHints = {
  tiny: "Fastest and lightest. Best for quick drafts.",
  base: "Base is a balanced choice for everyday CPU transcription.",
  small: "More capacity for difficult audio, with increased processing time.",
  medium: "Advanced: substantially more memory and processing time.",
  "large-v3-turbo": "Advanced: optimized large model; still demanding on CPU.",
  "large-v3": "Advanced: largest model here; substantial RAM and processing time."
};
function updateModelHint() {
  modelHint.textContent = modelHints[modelSelect.value] +
    " First use may download model weights.";
}
modelSelect.addEventListener("change", updateModelHint);
updateModelHint();

function releaseMedia() {
  const oldPlayer = player;
  player = null;
  if (oldPlayer) {
    oldPlayer.pause();
    oldPlayer.removeAttribute("src");
    oldPlayer.load();
  }
  mediaPlayer.replaceChildren();
  if (sourceURL) URL.revokeObjectURL(sourceURL);
  sourceURL = null;
  mediaPanel.hidden = true;
}

function showMedia(file) {
  releaseMedia();
  if (!file) return;
  const isVideo = file.type.startsWith("video/") || /\.(mp4|webm|mov|mkv|avi)$/i.test(file.name);
  const element = document.createElement(isVideo ? "video" : "audio");
  sourceURL = URL.createObjectURL(file);
  element.controls = true;
  element.preload = "metadata";
  element.setAttribute("aria-label", "Source recording");
  if (isVideo) element.playsInline = true;
  element.addEventListener("error", () => {
    if (player !== element) return;
    mediaNotice.textContent = "This browser cannot play the source format. Transcription and exports still work.";
    updateCaptionButtons();
  });
  element.addEventListener("loadedmetadata", () => {
    if (player === element) updateCaptionButtons();
  });
  player = element;
  mediaName.textContent = file.name;
  mediaNotice.textContent = "Use the timestamp buttons below to jump to a caption.";
  mediaPlayer.append(element);
  element.src = sourceURL;
  mediaPanel.hidden = false;
}

function updateCaptionButtons() {
  for (const button of subtitleList.querySelectorAll(".caption-seek")) {
    button.disabled = !player || Boolean(player.error) || player.readyState === 0;
  }
}

function seekCaption(seconds) {
  if (!player || player.error || player.readyState === 0) return;
  try {
    player.currentTime = Number.isFinite(player.duration) ? Math.min(seconds, player.duration) : seconds;
    player.play().catch(() => {
      mediaNotice.textContent = "Position updated. Press play to listen.";
    });
  } catch (_) {
    mediaNotice.textContent = "Seeking is unavailable for this recording.";
  }
}

function filterCaptions() {
  const query = subtitleSearch.value.trim().toLocaleLowerCase();
  let visible = 0;
  for (const [index, row] of Array.from(subtitleList.children).entries()) {
    const segment = subtitles[index];
    const match = !query || segment.text.toLocaleLowerCase().includes(query) ||
      timestamp(segment.start).includes(query);
    row.hidden = !match;
    if (match) visible++;
  }
  subtitleMatches.textContent = query ? visible + " matching captions" : "";
}
subtitleSearch.addEventListener("input", filterCaptions);

function formatBytes(bytes) {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function showError(message) {
  errorMessage.textContent = message;
  errorMessage.hidden = false;
}

function clearError() {
  errorMessage.hidden = true;
  errorMessage.textContent = "";
}

function setFile(file) {
  if (activeController || !file) return;
  clearError();
  if (file.size === 0 || file.size > MAX_UPLOAD_BYTES) {
    showError(file.size === 0 ? "The selected file is empty." : "Choose a file no larger than 512 MiB.");
    return;
  }

  const allowed = /\.(mp3|wav|m4a|ogg|flac|aac|wma|mp4|webm|mov|mkv|avi)$/i.test(file.name);

  if (!allowed) {
    showError("That file type doesn't look like a supported audio or video file.");
    return;
  }

  releaseMedia();
  selectedFile = file;
  fileName.textContent = file.name;
  fileSize.textContent = formatBytes(file.size);
  const extension = file.name.split(".").pop()?.toUpperCase() || "FILE";
  fileType.textContent = extension.length > 5 ? "MEDIA" : extension;
  dropzone.hidden = true;
  fileCard.hidden = false;
  transcribeButton.disabled = false;
  resultSection.hidden = true;
}

function clearFile() {
  if (activeController) return;
  releaseMedia();
  resultSection.hidden = true;
  progressArea.hidden = true;
  selectedFile = null;
  fileInput.value = "";
  dropzone.hidden = false;
  fileCard.hidden = true;
  transcribeButton.disabled = true;
}

function updateProgress(percent, label, detail) {
  const safePercent = Math.max(0, Math.min(100, percent));
  progressFill.style.width = `${safePercent}%`;
  progressPercent.textContent = `${Math.round(safePercent)}%`;
  progressFill.parentElement.setAttribute("aria-valuenow", String(Math.round(safePercent)));
  if (label) progressLabel.textContent = label;
  if (detail) progressDetail.textContent = detail;
}

function countWords(text) {
  const trimmed = text.trim();
  return trimmed ? trimmed.split(/\s+/).length : 0;
}

function displayTranscript(text, language, duration, segments = [], device, model) {
  showMedia(selectedFile);
  renderSubtitles(segments);
  transcriptText.textContent = text || "";
  const words = countWords(text || "");
  wordCount.textContent = `${words.toLocaleString()} ${words === 1 ? "word" : "words"}`;
  const parts = [];
  if (model) parts.push("Model: " + model);
  if (device) parts.push(device === "cuda" ? "NVIDIA CUDA" : "CPU");
  if (language) parts.push(`Language: ${language}`);
  if (duration) parts.push(`Audio length: ${duration}`);
  resultMeta.textContent = (text ? "" : "No speech detected · ") + (parts.join(" · ") || "Transcription completed");
  resultSection.hidden = false;
  transcriptFilename = `${(selectedFile?.name || "transcript").replace(/\.[^.]+$/, "")}-transcript.txt`;
  resultSection.scrollIntoView({ behavior: "smooth", block: "start" });
}


async function transcribe() {
  if (!selectedFile || activeController) return;

  clearError();
  releaseMedia();
  resultSection.hidden = true;
  activeController = new AbortController();
  transcribeButton.disabled = true;
  cancelButton.disabled = false;
  cancelButton.hidden = false;
  removeFileButton.disabled = true;
  languageSelect.disabled = true;
  modelSelect.disabled = true;
  deviceSelect.disabled = true;
  deviceWarning.hidden = true;
  deviceWarning.textContent = "";
  progressArea.hidden = false;

  updateProgress(
    0,
    "Uploading your file…",
    "Sending media to the transcription backend."
  );

  const formData = new FormData();
  formData.append("file", selectedFile);
  formData.append("language", languageSelect.value);
  formData.append("model", modelSelect.value);
  formData.append("device", deviceSelect.value);

  try {
    const response = await fetch(API_URL, {
      method: "POST",
      body: formData,
      signal: activeController.signal
    });

    if (!response.ok) {
      let message = `Backend error (${response.status}).`;

      try {
        const body = await response.json();
        if (body.detail) {
          message = typeof body.detail === "string"
            ? body.detail
            : JSON.stringify(body.detail);
        }
      } catch (_) {}

      throw new Error(message);
    }

    updateProgress(0, "Preparing transcription…", "Loading the model or analyzing your media. The first run may download model files.");

    if (!response.body) {
      throw new Error("Your browser does not support response streaming.");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    let buffer = "";
    let completedResult = null;

    while (true) {
      const { value, done } = await reader.read();

      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      if (done && buffer.trim()) buffer += "\n\n";
      const events = buffer.split(/\r?\n\r?\n/);
      buffer = events.pop() || "";

      for (const event of events) {
        const dataLine = event
          .split(/\r?\n/)
          .find(line => line.startsWith("data:"));

        if (!dataLine) continue;

        const payload = JSON.parse(dataLine.slice(5).trim());

        if (payload.warning) {
          deviceWarning.textContent = payload.warning;
          deviceWarning.hidden = false;
          updateProgress(0, "Switching to CPU…", payload.warning);
        } else if (typeof payload.progress === "number") {
          updateProgress(
            payload.progress,
            "Transcribing…",
            `Processed approximately ${payload.progress}% of the audio.`
          );
        }

        if (payload.complete) {
          completedResult = payload.complete;
        }

        if (payload.error) {
          throw new Error(payload.error);
        }
        if (payload.cancelled) throw new DOMException("Cancelled", "AbortError");
      }
      if (done) break;
    }

    if (!completedResult) {
      throw new Error("The backend finished without returning a transcript.");
    }

    updateProgress(
      100,
      "Transcription complete",
      "Your transcript is ready below."
    );

    if (completedResult.warning) {
      deviceWarning.textContent = completedResult.warning;
      deviceWarning.hidden = false;
    }
    displayTranscript(
      completedResult.text || "",
      completedResult.language || "",
      completedResult.duration
        ? `${Math.floor(completedResult.duration / 60)}:${String(
            Math.floor(completedResult.duration % 60)
          ).padStart(2, "0")}`
        : "",
      completedResult.segments || [],
      completedResult.device,
      completedResult.model
    );

  } catch (error) {
    if (error.name === "AbortError") {
      updateProgress(0, "Cancelled", "The backend will stop after the current processing step. Try again shortly.");
    } else {
      showError(
        error instanceof TypeError ? "Could not connect to TaleFjord. Make sure the backend is running." : error.message
      );
      progressArea.hidden = true;
    }
  } finally {
    activeController = null;
    cancelButton.hidden = true;
    removeFileButton.disabled = false;
    languageSelect.disabled = false;
    modelSelect.disabled = false;
    deviceSelect.disabled = false;
    transcribeButton.disabled = !selectedFile;
  }
}


dropzone.addEventListener("click", (event) => {
  if (event.target.closest("button")) return;
  fileInput.click();
});
dropzone.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    fileInput.click();
  }
});
browseButton.addEventListener("click", (event) => {
  event.stopPropagation();
  fileInput.click();
});
fileInput.addEventListener("change", () => setFile(fileInput.files[0]));
removeFileButton.addEventListener("click", clearFile);

["dragenter", "dragover"].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropzone.classList.add("dragover");
  });
});
["dragleave", "drop"].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropzone.classList.remove("dragover");
  });
});
dropzone.addEventListener("drop", (event) => {
  const file = event.dataTransfer.files[0];
  setFile(file);
});

transcribeButton.addEventListener("click", transcribe);
cancelButton.addEventListener("click", () => {
  if (activeController) {
    cancelButton.disabled = true;
    activeController.abort();
  }
});

transcriptText.addEventListener("input", () => {
  const words = countWords(transcriptText.innerText);
  wordCount.textContent = `${words.toLocaleString()} ${words === 1 ? "word" : "words"}`;
});

copyButton.addEventListener("click", async () => {
  const text = transcriptText.innerText;
  try {
    await navigator.clipboard.writeText(text);
    copyButton.lastChild.textContent = " Copied";
    window.setTimeout(() => { copyButton.lastChild.textContent = " Copy"; }, 1400);
  } catch (_) {
    showError("Clipboard access was blocked by the browser. Select the transcript and copy it manually.");
  }
});

function downloadText(text, filename, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function renderSubtitles(segments) {
  subtitles = segments.map(segment => ({ ...segment }));
  subtitleList.replaceChildren();
  subtitlePanel.hidden = subtitles.length === 0;
  subtitlePanel.open = false;
  subtitleSearch.value = "";
  subtitleMatches.textContent = "";
  segmentCount.textContent = subtitles.length + " segments";
  for (const [index, segment] of subtitles.entries()) {
    const row = document.createElement("div");
    row.className = "subtitle-row";
    const time = document.createElement("button");
    time.type = "button";
    time.className = "caption-seek";
    time.textContent = timestamp(segment.start) + " – " + timestamp(segment.end);
    time.title = "Play from this caption";
    time.setAttribute("aria-label", "Play caption " + (index + 1) + " at " + timestamp(segment.start));
    time.addEventListener("click", () => seekCaption(segment.start));
    const editor = document.createElement("textarea");
    editor.rows = 2;
    editor.value = segment.text;
    editor.setAttribute("aria-label", "Caption " + (index + 1) + ", " + time.textContent);
    editor.addEventListener("input", () => { segment.text = editor.value; });
    row.append(time, editor);
    subtitleList.append(row);
  }
  updateCaptionButtons();
}

downloadButton.addEventListener("click", () => {
  downloadText(transcriptText.innerText, transcriptFilename, "text/plain;charset=utf-8");
});

for (const format of ["srt", "vtt"]) {
  document.querySelector("#" + format + "-button").addEventListener("click", () => {
    try {
      downloadText(subtitleFile(subtitles, format), transcriptFilename.replace(/\.txt$/, "." + format),
        format === "vtt" ? "text/vtt;charset=utf-8" : "text/plain;charset=utf-8");
    } catch (_) {
      showError("Unable to export subtitle timestamps.");
    }
  });
}
