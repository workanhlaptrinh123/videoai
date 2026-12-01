import argparse
import json
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from faster_whisper import WhisperModel


WORD_RE = re.compile(r"\S+", re.UNICODE)


def normalize_word(word: str) -> str:
    value = word.strip().lower().replace("đ", "d")
    value = "".join(
        ch for ch in unicodedata.normalize("NFD", value)
        if unicodedata.category(ch) != "Mn"
    )
    return re.sub(r"[^0-9a-z]+", "", value)


def split_words(text: str) -> list[str]:
    return WORD_RE.findall(text.replace("\ufeff", "").strip())


def transcribe_words(video_path: Path, model_name: str) -> list[dict]:
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(
        str(video_path),
        language="vi",
        vad_filter=False,
        word_timestamps=True,
        beam_size=5,
    )
    words: list[dict] = []
    for segment in segments:
        for item in segment.words or []:
            text = item.word.strip()
            norm = normalize_word(text)
            if not norm:
                continue
            words.append({
                "word": text,
                "norm": norm,
                "start": float(item.start),
                "end": float(item.end),
            })
    if not words:
        raise RuntimeError("No word timestamps were produced.")
    return words


def align_clean_words(clean_words: list[str], timed_words: list[dict]) -> list[dict]:
    clean_norm = [normalize_word(word) for word in clean_words]
    timed_norm = [word["norm"] for word in timed_words]
    mapping: dict[int, int] = {}
    matcher = SequenceMatcher(a=clean_norm, b=timed_norm, autojunk=False)

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                mapping[i1 + offset] = j1 + offset
        elif tag == "replace" and (i2 - i1) == (j2 - j1):
            for offset in range(i2 - i1):
                mapping[i1 + offset] = j1 + offset

    aligned: list[dict] = []
    for index, clean_word in enumerate(clean_words):
        timed_index = mapping.get(index)
        if timed_index is not None:
            timed = timed_words[timed_index]
            aligned.append({
                "word": clean_word,
                "start": timed["start"],
                "end": timed["end"],
                "source": "matched",
            })
            continue

        prev_indices = [i for i in mapping if i < index]
        next_indices = [i for i in mapping if i > index]
        if prev_indices and next_indices:
            prev_i = max(prev_indices)
            next_i = min(next_indices)
            prev_t = timed_words[mapping[prev_i]]["end"]
            next_t = timed_words[mapping[next_i]]["start"]
            span = max(0.12, next_t - prev_t)
            ratio = (index - prev_i) / (next_i - prev_i)
            start = prev_t + span * ratio
            end = min(next_t, start + 0.24)
        elif prev_indices:
            prev_i = max(prev_indices)
            start = timed_words[mapping[prev_i]]["end"] + 0.18 * (index - prev_i)
            end = start + 0.22
        elif next_indices:
            next_i = min(next_indices)
            end = max(0.24, timed_words[mapping[next_i]]["start"] - 0.18 * (next_i - index))
            start = max(0.0, end - 0.22)
        else:
            start = index * 0.3
            end = start + 0.22

        aligned.append({
            "word": clean_word,
            "start": round(start, 3),
            "end": round(end, 3),
            "source": "interpolated",
        })
    return aligned


def should_end_group(word: str, count: int, duration: float) -> bool:
    hard_punctuation = word.endswith((".", "!", "?"))
    soft_punctuation = word.endswith((",", ";", ":"))
    if count >= 11:
        return True
    if count >= 7 and hard_punctuation:
        return True
    if count >= 8 and soft_punctuation:
        return True
    return duration >= 4.6 and count >= 5


def build_caption_groups(aligned: list[dict]) -> list[dict]:
    captions: list[dict] = []
    current: list[dict] = []
    for item in aligned:
        current.append(item)
        duration = current[-1]["end"] - current[0]["start"]
        if should_end_group(item["word"], len(current), duration):
            captions.append(group_to_caption(current))
            current = []
    if current:
        captions.append(group_to_caption(current))
    remove_caption_overlaps(captions)
    return captions


def group_to_caption(group: list[dict]) -> dict:
    start = max(0.0, group[0]["start"] - 0.08)
    end = group[-1]["end"] + 0.22
    return {
        "start": round(start, 3),
        "end": round(end, 3),
        "text": " ".join(item["word"] for item in group),
        "wordStarts": [round(item["start"], 3) for item in group],
    }


def remove_caption_overlaps(captions: list[dict]) -> None:
    for index in range(len(captions) - 1):
        current = captions[index]
        next_caption = captions[index + 1]
        max_end = round(next_caption["start"] - 0.04, 3)
        if current["end"] > max_end:
            current["end"] = max(max_end, round(current["wordStarts"][-1] + 0.08, 3))
        if current["end"] >= next_caption["start"]:
            next_caption["start"] = round(current["end"] + 0.04, 3)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True)
    parser.add_argument("--transcript", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--model", default="small")
    args = parser.parse_args()

    video_path = Path(args.video)
    transcript_path = Path(args.transcript)
    clean_words = split_words(transcript_path.read_text(encoding="utf-8-sig"))
    timed_words = transcribe_words(video_path, args.model)
    aligned = align_clean_words(clean_words, timed_words)
    captions = build_caption_groups(aligned)

    matched = sum(1 for item in aligned if item["source"] == "matched")
    output = {
        "video": str(video_path),
        "transcript": str(transcript_path),
        "model": args.model,
        "clean_word_count": len(clean_words),
        "timed_word_count": len(timed_words),
        "matched_word_count": matched,
        "match_ratio": round(matched / max(1, len(clean_words)), 4),
        "captions": captions,
        "alignedWords": aligned,
        "recognizedWords": timed_words,
    }
    Path(args.out).write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "out": args.out,
        "clean_word_count": len(clean_words),
        "timed_word_count": len(timed_words),
        "matched_word_count": matched,
        "match_ratio": output["match_ratio"],
        "caption_count": len(captions),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
