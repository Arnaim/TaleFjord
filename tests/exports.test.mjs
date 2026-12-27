import test from "node:test";
import assert from "node:assert/strict";
import { timestamp, subtitleFile } from "../frontend/exports.mjs";

test("formats millisecond timestamps and carries rounding", () => {
  assert.equal(timestamp(59.9996), "00:01:00.000");
  assert.equal(timestamp(3601.234, ","), "01:00:01,234");
  assert.throws(() => timestamp(-1), RangeError);
});

test("SRT uses numbered cues and preserves Unicode", () => {
  const segments = [{ start: 0, end: 1.5, text: "বাংলা" }, { start: 2, end: 3, text: "   " }, { start: 4, end: 4, text: "Hello" }];
  assert.equal(subtitleFile(segments, "srt"), "1\n00:00:00,000 --> 00:00:01,500\nবাংলা\n\n2\n00:00:04,000 --> 00:00:04,001\nHello\n");
});

test("VTT header, escaped cue text and no blank lines inside cues", () => {
  assert.equal(subtitleFile([{ start: 1, end: 2, text: "<a> & b\n\nNext" }], "vtt"),
    "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n&lt;a&gt; &amp; b\nNext\n");
  assert.equal(subtitleFile([], "vtt"), "WEBVTT\n\n");
  assert.throws(() => subtitleFile([], "pdf"), RangeError);
});
