export const MAX_BRIEF = 4096;
export const MAX_SCRIPT = 3500;

export const plain = v => v.normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/gi, "d")
  .toLowerCase().trim().replace(/\s+/g, " ");

const SCRIPT_LABEL = String.raw`(?:(?:(?:kịch bản|kich ban)(?:[ \t]+(?:đọc|doc))?|(?:lời thoại|loi thoai))(?:[ \t]+(?:nguyên văn|nguyen van))?)[ \t]*:`;
const SCRIPT_START = new RegExp(`^${SCRIPT_LABEL}`, "iu");
const SCRIPT_MARKER = new RegExp(`(?:^|[ \t;])${SCRIPT_LABEL}`, "imu");
const DIRECTIONS = /^(?:dung theo|yeu cau (?:dung|hinh anh)|huong dan dung|phong cach(?: dung| video)?|hinh anh(?: va hieu ung)?|canh tram|chuyen canh|do hoa|hieu ung)(?: [^:]{1,90})? *:/;
const QUOTE_END = {"“": "”", '"': '"', "«": "»"};

export function startsWithScript(text) {
  return SCRIPT_START.test(text.trimStart().normalize("NFC"));
}

function closeQuotedSpeech(text) {
  const endQuote = QUOTE_END[text[0]];
  if (!endQuote) return -1;
  // Notes can end in a quotation too. Look for a closing mark at the end
  // of a line, followed by the end of the message or a new section.
  const lineEnd = new RegExp(`${endQuote}[ \\t]*(?=\\r?\\n|$)`, "gu");
  for (const match of text.matchAll(lineEnd)) {
    if (match.index < 1) continue;
    const remaining = text.slice(match.index + match[0].length);
    if (!remaining || /^\r?\n[ \t]*\r?\n/.test(remaining) ||
        DIRECTIONS.test(plain(remaining.split(/\r?\n/).find(line => line.trim()) ?? ""))) return match.index;
  }
  return -1;
}

export function splitGenerationRequest(input) {
  const text = input.trim().normalize("NFC");
  const marker = SCRIPT_MARKER.exec(text);
  if (!marker) return {brief: text, script: ""};

  const before = text.slice(0, marker.index).trim();
  const after = text.slice(marker.index + marker[0].length).trim();
  const quoteEnd = closeQuotedSpeech(after);
  if (quoteEnd > 0) {
    return {brief: [before, after.slice(quoteEnd + 1).trim()].filter(Boolean).join("\n\n"),
            script: after.slice(1, quoteEnd).trim()};
  }
  const lines = after.split(/\r\n|\n|\r/);
  const split = lines.findIndex((line, i) => i > 0 && DIRECTIONS.test(plain(line)));
  const script = (split < 0 ? after : lines.slice(0, split).join("\n")).trim();
  const directions = split < 0 ? "" : lines.slice(split).join("\n").trim();
  return {brief: [before, directions].filter(Boolean).join("\n\n"), script};
}
