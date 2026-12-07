const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const vm = require("node:vm");

const date = "2026-12-07";
const report = [
  "SLA PQ (SMM) theo giờ · theo dịch vụ · 07/12 (tính đến 19:00)",
  "Tổng 990 GD · chốt 989 · chưa chốt 1",
  "Thành công 98.5% · thất bại 1.5%",
  "vina_data      964 98.4% 1.6%",
  "sim_inbound     14 100.0% 0.0%",
  "sim_outbound    12 100.0% 0.0%",
  "GD TREO (chưa chốt > 10 phút): 0",
  "NHÓM LỖI · 15 GD thất bại (NCC 15)",
].join("\n");
const roster = [
  ["LỊCH TRỰC CA (THÁNG 12/2026)"],
  ["Tuần 50", "Mục", "T2 (07/12)", "T3 (08/12)", "T4 (09/12)", "T5 (10/12)", "T6 (11/12)", "T7 (12/12)", "CN (13/12)"],
  ["Ca tối 1\n(18:00 – 00:30)", "Người trực", "Duc Tran"],
  ["", "Back-up"],
  ["", "Ticket", "#1722"],
];
const task = {
  id: 1722,
  subject: "[OPERATION] [TEST] Trực ca tối 1 07/12 18:00 – 00:30 · Duc Tran",
  _links: { author: { href: "/api/v3/users/34" }, project: { title: "Vận Hành" } },
  description: { raw: [
    "### 2. SLA thời điểm start ca (`18:00 07/12` — mốc chốt `17:51`, lũy kế `00:00 – 17:51`)",
    "- **Tổng hệ thống:** `307 GD` — Thành công **`98,0%`** (`300`) | Thất bại **`2,0%`** (`6`).",
    "### 3. Tình trạng kho"
  ].join("\n") }
};
const cache = new Map();
const items = [];
let writes = 0;
let taskWrites = 0;
let descriptionWrites = 0;
let foundTasks = [];
const ctx = vm.createContext({
  PropertiesService: { getScriptProperties: () => ({getProperty: key => key === "OPENPROJECT_API_TOKEN" ? "test-token" : null}) },
  Utilities: {
    getUuid: () => crypto.randomUUID(), formatDate: () => "2026-12-07T19:15:00",
    base64Encode: value => Buffer.from(value).toString("base64"),
    base64EncodeWebSafe: value => Buffer.from(value).toString("base64url"),
    computeDigest: (_, value) => crypto.createHash("sha256").update(value).digest(),
    DigestAlgorithm: { SHA_256: "sha" }, Charset: { UTF_8: "UTF_8" }
  },
  CacheService: { getUserCache: () => ({ put: (k,v) => cache.set(k,v), get: k => cache.get(k), remove: k => cache.delete(k) }) },
  LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
  Sheets: { Spreadsheets: { Values: { get: (_, range, options) => {
    assert.equal(range, "'T12-2026'!A1:I200");
    assert.equal(options.valueRenderOption, "FORMATTED_VALUE");
    return {values: roster};
  } } } },
  UrlFetchApp: { fetch: (path, options) => {
    let response;
    if (options.method === "post" && path.endsWith("/api/v3/work_packages")) {
      taskWrites += 1;
      const payload = JSON.parse(options.payload);
      task.subject = payload.subject;
      task.description = payload.description;
      foundTasks = [task];
      response = { id: task.id };
    } else if (options.method === "patch") {
      descriptionWrites += 1;
      const payload = JSON.parse(options.payload);
      assert.equal(payload.lockVersion, task.lockVersion);
      task.description = payload.description;
      task.lockVersion += 1;
      response = task;
    } else if (options.method === "post") {
      writes += 1;
      response = { id: 91, comment: JSON.parse(options.payload).comment };
      items.push(response);
    } else if (path.endsWith("/users/me")) response = {id: 34, name: "Duc Tran"};
    else if (path.includes("/api/v3/projects?pageSize")) {
      response = {_embedded: {elements: [{id: 10, identifier: "van-hanh"}]}};
    } else if (path.includes("/projects/10/types?")) {
      response = {_embedded: {elements: [{id: 1, name: "Task"}]}};
    } else if (path.includes("/projects/10/work_packages?")) {
      response = {_embedded: {elements: foundTasks}};
    }
    else if (path.includes("/activities?")) response = {_embedded: {elements: items}, total: items.length};
    else if (path.endsWith("/work_packages/1722")) response = task;
    else throw new Error("Unexpected network call " + path);
    return {getResponseCode: () => 200, getContentText: () => JSON.stringify(response)};
  }}
});
vm.runInContext(fs.readFileSync(__dirname + "/Code.gs", "utf8"), ctx);
vm.runInContext(fs.readFileSync(__dirname + "/DutyWorkflow.gs", "utf8"), ctx);
const payload = {date, report};
const demo = ctx.previewDemo(date);
assert.equal(demo.taskId, 1722);
assert.equal(demo.demo, true);
assert.match(demo.markdown, /DỮ LIỆU MÔ PHỎNG/);
assert.equal(demo.approval, undefined);
assert.throws(() => ctx.publishActivity(payload, demo.approval), /duyệt bản nháp trước/);
const result = ctx.previewActivity(payload);
assert.equal(result.taskId, 1722);
assert.equal(result.baselineHour, "17:51");
assert.match(result.markdown, /\+683 GD.*\+9.*lỗi/);
assert.equal(writes, 0);
assert.throws(() => ctx.previewActivity({...payload, date: "2026-12-08"}), /khác ngày/);
assert.throws(() => ctx.publishActivity({...payload, report: report.replace("): 0", "): 1")}, result.approval), /thay đổi/);
assert.equal(writes, 0);
assert.equal(ctx.publishActivity(payload, result.approval).activityId, 91);
assert.equal(writes, 1);
assert.throws(() => ctx.previewActivity(payload), /đã có Activity/);
assert.equal(writes, 1);
task.subject = task.subject.replace("07/12", "03/12");
assert.throws(() => ctx.previewActivity(payload), /không khớp/);
console.log("Web app: định tuyến theo ca, tính SLA, yêu cầu duyệt, xác minh đăng và chặn trùng đều đạt.");

const newTask = {date, start: "18:00", test: true};
roster[4][2] = "";
task.lockVersion = 1;
const created = ctx.createDutyTask(newTask);
assert.equal(created.taskId, 1722);
assert.equal(created.created, true);
assert.match(created.ticketFormula, /#1722/);
assert.equal(taskWrites, 1);
assert.equal(ctx.createDutyTask(newTask).created, false);
assert.equal(taskWrites, 1);
roster[4][2] = "#1722";
assert.equal(ctx.createDutyTask(newTask).hasTicket, true);
assert.equal(taskWrites, 1);

const openingInput = {...newTask, report: report.replace("19:00", "18:00")};
const opening = ctx.previewOpening(openingInput);
assert.equal(opening.kind, "opening");
assert.match(opening.markdown, /mốc chốt/);
assert.match(opening.markdown, /Chờ báo cáo kiểm tra kho/);
assert.equal(descriptionWrites, 0);
assert.equal(ctx.publishOpening(openingInput, opening.approval).taskId, 1722);
assert.equal(descriptionWrites, 1);
assert.match(task.description.raw, /Kế hoạch \/ Đầu việc/);
assert.equal(ctx.previewOpening(openingInput).unchanged, true);
assert.equal(writes, 1);
console.log("Web app: tạo task một lần và duyệt ghi SLA đầu ca vào mô tả đã qua test.");
