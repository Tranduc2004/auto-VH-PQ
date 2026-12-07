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
let ticketWrites = 0;
let rejectTicketWrite = false;
let now = "2026-12-07T19:15:00";
const taskUrl = "https://tasks.phuongquan.vn/projects/van-hanh/work_packages/1722/activity";
let descriptionWrites = 0;
let foundTasks = [];
const sourceUrl = "https://sla.example.test/sla";
let healthResponse = 200;
const sourceProperties = { OPENPROJECT_API_TOKEN: "test-token" };
const sourceReport = { group: "VH_PQ", sender: "anipm_bot", date, hour: "19:00", messageId: 42, report };
let sourceResponse = 200;
const ctx = vm.createContext({
  PropertiesService: { getScriptProperties: () => ({getProperty: key => sourceProperties[key] ?? null}) },
  Utilities: {
    getUuid: () => crypto.randomUUID(), formatDate: () => now,
    base64Encode: value => Buffer.from(value).toString("base64"),
    base64EncodeWebSafe: value => Buffer.from(value).toString("base64url"),
    computeDigest: (_, value) => crypto.createHash("sha256").update(value).digest(),
    DigestAlgorithm: { SHA_256: "sha" }, Charset: { UTF_8: "UTF_8" }
  },
  CacheService: { getUserCache: () => ({ put: (k,v) => cache.set(k,v), get: k => cache.get(k), remove: k => cache.delete(k) }) },
  LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
  Sheets: { Spreadsheets: {
    get: (_, options) => {
      assert.equal(options.ranges[0], "'T12-2026'!C5");
      return {sheets: [{properties: {sheetId: 616345323}, data: [{rowData: [{values: roster[4][2] ?
        [{userEnteredValue: {formulaValue: "existing"}, formattedValue: roster[4][2], hyperlink: taskUrl}] :
        []}]}]}]};
    },
    Values: { get: (_, range, options) => {
    assert.equal(range, "'T12-2026'!A1:I200");
    assert.equal(options.valueRenderOption, "FORMATTED_VALUE");
    return {values: roster};
  }, update: (body, _, range, options) => {
    assert.equal(range, "'T12-2026'!C5");
    assert.equal(options.valueInputOption, "USER_ENTERED");
    assert.equal(body.values[0][0], '=HYPERLINK("' + taskUrl + '";"#1722")');
    if (rejectTicketWrite) throw new Error("Sheets unavailable");
    assert.equal(roster[4][2], "");
    roster[4][2] = "#1722";
    ticketWrites += 1;
  } } } },
  UrlFetchApp: { fetch: (path, options) => {
    if (path === "https://sla.example.test/health") {
      assert.equal(options.headers.Authorization, "Bearer mock-source-token");
      return {getResponseCode: () => healthResponse, getContentText: () => '{"ready":true}'};
    }
    if (path.startsWith(sourceUrl)) {
      assert.equal(path, options.method === "post" ? sourceUrl : sourceUrl + "?date=2026-12-07&hour=19%3A00");
      assert.equal(options.headers.Authorization, "Bearer mock-source-token");
      assert.equal(options.followRedirects, false);
      return {getResponseCode: () => sourceResponse, getContentText: () => JSON.stringify(sourceReport)};
    }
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
    else if (path.endsWith("/work_packages/1719")) response = {
      id: 1719, subject: "Ca hành chính 07/12 07:00 – 18:00",
      _links: { project: { title: "Vận Hành" } }
    };
    else if (path.includes("/work_packages/1719/activities?")) response = {_embedded: {elements: [
      {id: 92, createdAt: "2026-12-07T11:00:00Z", comment: {raw:
        "#### 3. Các đầu việc đang đảm nhận & Bàn giao ca tối\n- Theo dõi #90"}}
    ]}};
    else if (path.includes("/activities?")) response = {_embedded: {elements: items}, total: items.length};
    else if (path.endsWith("/work_packages/1722")) response = task;
    else throw new Error("Unexpected network call " + path);
    return {getResponseCode: () => 200, getContentText: () => JSON.stringify(response)};
  }}
});
vm.runInContext(fs.readFileSync(__dirname + "/Code.gs", "utf8"), ctx);
vm.runInContext(fs.readFileSync(__dirname + "/DutyWorkflow.gs", "utf8"), ctx);
vm.runInContext(fs.readFileSync(__dirname + "/SlaSource.gs", "utf8"), ctx);
vm.runInContext(fs.readFileSync(__dirname + "/DutyOverview.gs", "utf8"), ctx);
vm.runInContext(fs.readFileSync(__dirname + "/Handover.gs", "utf8"), ctx);
assert.equal(ctx.outgoingHandover_("#### 3. Các đầu việc đang đảm nhận & Bàn giao ca tối\n- Theo dõi #90\n#### 4. Khác\n- Bỏ"), "- Theo dõi #90");
assert.equal(ctx.outgoingHandover_("### 1. Bàn giao từ ca trước\n- Nội dung cũ"), "");
const requestedSla = {date, hour: "19:00"};
assert.throws(() => ctx.fetchSlaReport(requestedSla), /chưa được kết nối/);
Object.assign(sourceProperties, {SLA_SOURCE_URL: sourceUrl, SLA_SOURCE_TOKEN: "mock-source-token"});
assert.equal(ctx.fetchSlaReport(requestedSla).report, report);
assert.equal(ctx.getSlaConnection(), "online");
healthResponse = 502;
assert.equal(ctx.getSlaConnection(), "offline");
healthResponse = 401;
assert.equal(ctx.getSlaConnection(), "unauthorized");
assert.throws(() => ctx.requestCurrentSla({date}), /không khớp thời điểm vừa gọi/);
now = "2026-12-07T19:00:10";
assert.equal(ctx.requestCurrentSla({date}).report, report);
now = "2026-12-07T19:15:00";
sourceReport.group = "Another group";
assert.throws(() => ctx.fetchSlaReport(requestedSla), /không khớp nhóm/);
sourceReport.group = "VH_PQ";
sourceReport.report = report.replace("19:00", "19:01");
assert.throws(() => ctx.fetchSlaReport(requestedSla), /không khớp giờ/);
sourceResponse = 404;
assert.throws(() => ctx.fetchSlaReport(requestedSla), /Chưa có báo cáo SLA/);
const overview = ctx.getDutyOverview(date);
assert.equal(overview.shifts[0].hours, "18:00–00:30 (08/12)");
assert.equal(overview.shifts[0].ticket, "#1722");
assert.equal(ctx.getDutyOverview("2026-12-08").shifts[0].hours, "18:00 (07/12)–00:30");
assert.match(ctx.previewDutyReport({date, report: report.replace("19:00", "15:52")}).notice, /bắt đầu lúc 18:00/);
assert.match(ctx.previewDutyReport({date, report: report.replace("19:00", "18:00")}).notice, /Báo cáo đầu ca/);
const payload = {date, report};
const demo = ctx.previewDemo(date);
assert.equal(demo.taskId, 1722);
assert.equal(demo.demo, true);
assert.match(demo.markdown, /DỮ LIỆU MÔ PHỎNG/);
assert.equal(demo.approval, undefined);
assert.throws(() => ctx.publishActivity(payload, demo.approval), /duyệt bản nháp trước/);
const result = ctx.previewDutyReport(payload);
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
assert.equal(ctx.previewDutyReport(payload).activityUrl, taskUrl + "#comment-91");
assert.equal(writes, 1);
task.subject = task.subject.replace("07/12", "03/12");
assert.throws(() => ctx.previewActivity(payload), /không khớp/);
console.log("Web app: định tuyến theo ca, tính SLA, yêu cầu duyệt, xác minh đăng và chặn trùng đều đạt.");

const newTask = {date, start: "18:00", test: true};
const previewedTicket = ctx.previewDutyTicket(newTask);
assert.equal(previewedTicket.operator, "Duc Tran");
assert.equal(previewedTicket.cell, "C5");
assert.equal(previewedTicket.existing, "#1722");
assert.equal(previewedTicket.occupied, true);
assert.throws(() => ctx.previewDutyTicket({...newTask, date: "2026-12-08"}), /ca trực duy nhất/);
assert.equal(taskWrites, 0);
assert.equal(ticketWrites, 0);

roster[4][2] = "";
assert.equal(ctx.previewDutyTicket(newTask).occupied, false);
task.lockVersion = 1;
now = "2026-12-07T17:55:00";
ctx.runScheduledDutyTicket();
assert.equal(taskWrites, 0);
now = "2026-12-07T19:15:00";
rejectTicketWrite = true;
assert.throws(() => ctx.runScheduledDutyTicket(), /Task #1722 đã có/);
assert.equal(taskWrites, 1);
assert.equal(ticketWrites, 0);
rejectTicketWrite = false;
const recovered = ctx.createDutyTask(newTask);
assert.equal(recovered.taskId, 1722);
assert.equal(recovered.created, false);
assert.equal(recovered.ticketWritten, true);
assert.equal(roster[4][2], "#1722");
assert.equal(ctx.createDutyTask(newTask).ticketWritten, false);
now = "2026-12-08T00:15:00";
ctx.runScheduledDutyTicket();
assert.equal(ticketWrites, 1);
now = "2026-12-07T19:15:00";
roster[4][2] = "Đang xử lý";
assert.throws(() => ctx.createDutyTask(newTask), /chưa có ID task hợp lệ/);
assert.equal(roster[4][2], "Đang xử lý");
assert.equal(taskWrites, 1);
assert.equal(ticketWrites, 1);
roster[4][2] = "#1722";
assert.doesNotMatch(task.subject, /\[TEST\]/);
task.subject = task.subject.replace("[OPERATION]", "[OPERATION] [TEST]");
const openingDemo = ctx.previewOpeningDemo(newTask);
assert.equal(openingDemo.demo, true);
assert.equal(openingDemo.approval, undefined);
assert.equal(openingDemo.markdown.split("\n").filter(line => line.startsWith("### ")).length, 4);
assert.equal(descriptionWrites, 0);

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

roster.splice(2, 0, ["Ca hành chính\n(07:00 – 18:00)", "Người trực", "Khang Tran"],
  ["", "Back-up"], ["", "Ticket", "#1719"]);
const handover = ctx.previewDutyHandover(newTask);
assert.match(handover.markdown, /1719\/activity#comment-92/);
assert.match(handover.markdown, /> - Theo dõi #90/);
assert.equal(descriptionWrites, 1);
assert.equal(ctx.publishDutyHandover(newTask, handover.approval).taskId, 1722);
assert.equal(descriptionWrites, 2);
assert.match(task.description.raw, /SLA thời điểm start ca/);
