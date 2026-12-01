import assert from "node:assert/strict";
import {mkdtemp, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {test} from "node:test";
import {MAX_BRIEF, splitGenerationRequest, startsWithScript} from "./generation-request.mjs";
import plugin from "./index.mjs";

test("keeps the full construction brief while preserving the exact spoken lines", () => {
  const brief = `Tạo video 22 giây dọc 9:16 giới thiệu dịch vụ xây nhà trọn gói.

Người dẫn nam ngồi trên ghế da trong studio nền xám sáng, nói tự nhiên và dùng tay nhẹ.`;
  const script = `Xây nhà lần đầu, sợ nhất là gì?
Tôi làm nghề 15 năm và đã xây hơn 200 căn nhà phố.
Nếu không chốt ngân sách từ đầu, chi phí rất dễ phát sinh.
Mỗi tuần chủ nhà cần nhận báo cáo tiến độ bằng hình ảnh.
Hãy yêu cầu dự toán rõ từng hạng mục trước khi ký.`;
  const directions = `Dựng theo phong cách video mẫu:
mở đầu chữ lớn XÂY NHÀ màu xanh ngọc;
hiện số 15 năm nghề và 200 căn nhà;
phụ đề dạng thẻ trắng bo góc, chữ đen và xanh ngọc;
cắt xen người dẫn với cảnh công trường xây dựng, tay vẽ bản vẽ và mặt tiền nhà;
chuyển cảnh mượt, zoom nhẹ, chữ nhấn theo từng ý;
thêm thẻ “Chốt giá từ đầu” và “Báo cáo tiến độ”;
kết bằng người dẫn và lời kêu gọi hành động.

Ở câu nói về công trường, bản vẽ và mặt tiền nhà, chuyển sang cảnh minh họa toàn màn hình.`;
  const message = `${brief}\n\nKịch bản đọc nguyên văn:\n“${script}”\n\n${directions}`;
  assert.ok(message.length > 700);
  assert.deepEqual(splitGenerationRequest(message), {brief: `${brief}\n\n${directions}`, script});
});

test("supports older messages and unquoted narration with a labelled edit section", () => {
  assert.equal(startsWithScript("Lời thoại nguyên văn: Xin chào."), true);
  assert.deepEqual(splitGenerationRequest("Tạo video 10 giây; Kịch bản: Xin chào."),
    {brief: "Tạo video 10 giây;", script: "Xin chào."});
  assert.deepEqual(splitGenerationRequest("Kich ban doc nguyen van:\nXin chào.\n\nYêu cầu dựng: Nhấn chữ xanh."),
    {brief: "Yêu cầu dựng: Nhấn chữ xanh.", script: "Xin chào."});
});

test("keeps spoken labels inside a quote and accepts a full text-only brief", () => {
  assert.deepEqual(splitGenerationRequest("Kịch bản: “Tôi kể một ví dụ.\nPhong cách: tối giản.”\n\nChữ xanh ngọc."),
    {brief: "Chữ xanh ngọc.", script: "Tôi kể một ví dụ.\nPhong cách: tối giản."});
  const text = "Tạo video có người dẫn. " + "a".repeat(MAX_BRIEF - "Tạo video có người dẫn. ".length);
  assert.deepEqual(splitGenerationRequest(text), {brief: text, script: ""});
});

test("queues a long Telegram message and acknowledges the start of generation", async t => {
  const state = await mkdtemp(path.join(tmpdir(), "pbai-telegram-test-"));
  t.after(() => rm(state, {recursive: true, force: true}));
  const config = {channels: {telegram: {}}, commands: {ownerAllowFrom: ["12345"]}};
  const hooks = {};
  let submitted;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    const route = new URL(url).pathname;
    if (route === "/api/health") return Response.json({service: "phongbanai-raw-editor", generation: true});
    assert.equal(route, "/api/generations");
    assert.equal(options.method, "POST");
    submitted = JSON.parse(options.body);
    return Response.json({generationId: "1".repeat(32)}, {status: 202});
  });
  plugin.register({
    config, pluginConfig: {}, on: (name, hook) => { hooks[name] = hook; },
    runtime: {config: {current: () => config}, state: {resolveStateDir: () => state}},
    registerService() {}, registerCommand() {},
    logger: {warn(message) { assert.fail(message); }},
  });
  const brief = "Tạo video 22 giây, người dẫn nam. " + "Chữ xanh, chuyển cảnh nhẹ. ".repeat(45).trim();
  const context = {channelId: "telegram", accountId: "emtroly", senderId: "12345", from: "telegram:12345"};
  const event = {isGroup: false, content: brief + "\n\nKịch bản đọc nguyên văn:\n“Chào anh.”\n\nCảnh trám: công trường."};
  const result = await hooks.before_dispatch(event, context);
  assert.equal(result?.handled, true);
  assert.match(result.text, /đang dựng video/);
  assert.deepEqual(submitted, {brief: brief + "\n\nCảnh trám: công trường.", script: "Chào anh."});
});
