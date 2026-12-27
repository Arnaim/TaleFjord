// Shared by the browser and Node regression tests.
export function timestamp(seconds, separator = ".") {
  if (!Number.isFinite(seconds) || seconds < 0) throw new RangeError("Invalid timestamp");
  const ms = Math.round(seconds * 1000);
  const pad = (value, width = 2) => String(value).padStart(width, "0");
  return [
    pad(Math.floor(ms / 3600000)),
    pad(Math.floor(ms / 60000) % 60),
    pad(Math.floor(ms / 1000) % 60)
  ].join(":") + separator + pad(ms % 1000, 3);
}

export function subtitleFile(segments, format) {
  if (!["srt", "vtt"].includes(format)) throw new RangeError("Invalid export format");
  const vtt = format === "vtt";
  const sep = vtt ? "." : ",";
  const blocks = [];
  for (const segment of segments) {
    const text = String(segment.text ?? "").trim().replace(/\r\n?/g, "\n")
      .split("\n").filter(line => line.trim()).join("\n");
    if (!text) continue;
    const start = timestamp(segment.start, sep);
    const end = timestamp(Math.max(segment.start + .001, segment.end), sep);
    const body = vtt ? text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") : text;
    blocks.push((vtt ? "" : (blocks.length + 1) + "\n") + start + " --> " + end + "\n" + body);
  }
  return (vtt ? "WEBVTT\n\n" : "") + blocks.join("\n\n") + (blocks.length ? "\n" : "");
}
