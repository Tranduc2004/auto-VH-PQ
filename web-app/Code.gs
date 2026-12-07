const ORIGIN_ = "https://tasks.phuongquan.vn";
const ROSTER_ID_ = "1aU5HmF0M7qHzBqK0jALrATTEHVsdPSVPCGb8yhNf7L4";
const OPERATOR_ = "Duc Tran";
const TIME_ZONE_ = "Asia/Ho_Chi_Minh";
const DAY_MS_ = 86400000;
const SERVICES_ = ["vina_data", "sim_inbound", "sim_outbound"];

function doGet() {
  return HtmlService.createHtmlOutputFromFile("Index").setTitle("Trợ lý trực ca")
    .addMetaTag("viewport", "width=device-width, initial-scale=1");
}

function previewActivity(payload) {
  return approve_(buildDraft_(payload));
}

function approve_(draft) {
  const approval = Utilities.getUuid();
  CacheService.getUserCache().put(approval, draftDigest_(draft), 600);
  return { ...draft, approval };
}

function previewDemo(dayIso) {
  const stamp = date_(dayIso) + minutes_("19:00") * 60000;
  const { shift, task } = target_(stamp);
  if (!task.subject.includes("[TEST]")) throw new Error("Xem thử ca tối cần một task [TEST] trong ô Ticket.");
  const body = [
    "SLA PQ (SMM) theo giờ · theo dịch vụ · " + dayLabel_(stamp) + " (tính đến 19:00)",
    "Tổng 990 GD · chốt 989 · chưa chốt 1",
    "Thành công 98.5% · thất bại 1.5%",
    "vina_data 964 98.4% 1.6%",
    "sim_inbound 14 100.0% 0.0%",
    "sim_outbound 12 100.0% 0.0%",
    "GD TREO (chưa chốt > 10 phút): 0",
    "NHÓM LỖI · 15 GD thất bại (NCC 15)"
  ].join("\n");
  const data = report_(body, dayIso);
  const base = { hour: clock_(shift.startMs), total: 900, failed: 12 };
  const draft = draftSummary_(data, base, dayIso, shift, task);
  const probe = approve_(testMessage_(shift, task));
  return {
    ...draft,
    demo: true,
    testPreview: probe.markdown,
    testApproval: probe.approval,
    markdown: "DỮ LIỆU MÔ PHỎNG · CHỈ XEM TRƯỚC\n\n" +
      draft.markdown.replace("_Nguồn: báo cáo SLA Telegram do người trực dán vào công cụ._",
        "_Nguồn: bộ số liệu mô phỏng để thử giao diện._")
  };
}

function testMessage_(shift, task) {
  if (!task.subject.includes("[TEST]")) throw new Error("Chỉ đăng kiểm thử trên task [TEST].");
  return {
    taskId: task.id, taskUrl: taskLink_(task.id),
    markdown: "### [TEST] Kiểm tra đăng Activity từ web Trợ lý trực ca\n\n" +
      "Xác minh web đọc đúng ô " + shift.cell + " và đăng vào task thử #" + task.id +
      " của ca " + dayLabel_(shift.startMs) + " " + clock_(shift.startMs) + "–" +
      clock_(shift.endMs) + ". Activity này chỉ kiểm tra kết nối và không chứa số liệu SLA."
  };
}

function publishActivity(payload, approval) {
  return publishDraft_(approval, () => buildDraft_(payload));
}

function publishTestActivity(dayIso, approval) {
  return publishDraft_(approval, () => {
    const { shift, task } = target_(date_(dayIso) + minutes_("19:00") * 60000);
    return testMessage_(shift, task);
  });
}

function publishDraft_(approval, resolveDraft) {
  if (!/^[0-9a-f-]{36}$/i.test(approval || "")) throw new Error("Hãy tạo và duyệt bản nháp trước.");
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const cache = CacheService.getUserCache();
    const approved = cache.get(approval);
    if (!approved) throw new Error("Bản nháp đã hết hạn. Hãy tạo lại trước khi đăng.");
    const draft = resolveDraft();
    if (draftDigest_(draft) !== approved) {
      throw new Error("Báo cáo, Ticket hoặc mốc so sánh đã thay đổi. Hãy tạo bản nháp mới.");
    }
    cache.remove(approval);
    const path = "/api/v3/work_packages/" + draft.taskId + "/activities";
    const existing = activities_(draft.taskId).find(item => item.comment?.raw?.trim() === draft.markdown);
    if (existing) return { activityId: existing.id, taskUrl: draft.taskUrl };
    let posted;
    try {
      posted = request_(path, { comment: { raw: draft.markdown } });
    } catch (_) {
      // A timeout can occur after OpenProject has accepted the comment.
    }
    const matches = activities_(draft.taskId).filter(item => item.comment?.raw?.trim() === draft.markdown);
    if (matches.length !== 1 || (posted?.id && matches[0].id !== posted.id)) {
      throw new Error("Chưa xác minh được kết quả đăng. Hãy mở task và kiểm tra Activity trước khi thử lại.");
    }
    return { activityId: matches[0].id, taskUrl: draft.taskUrl };
  } finally {
    lock.releaseLock();
  }
}

function draftDigest_(draft) {
  return Utilities.base64EncodeWebSafe(Utilities.computeDigest(
    Utilities.DigestAlgorithm.SHA_256, JSON.stringify(draft), Utilities.Charset.UTF_8
  ));
}

function config_() {
  const values = PropertiesService.getScriptProperties();
  const token = values.getProperty("OPENPROJECT_API_TOKEN");
  if (!token) throw new Error("Web app chưa được cấu hình token OpenProject ở Script Properties.");
  return { token, rosterTab: values.getProperty("ROSTER_TAB") || "T12-2026" };
}

function request_(path, data, method = "post") {
  const headers = { Accept: "application/hal+json",
    Authorization: "Basic " + Utilities.base64Encode("apikey:" + config_().token) };
  const options = { headers, followRedirects: false, muteHttpExceptions: true };
  if (data !== undefined) {
    options.method = method;
    options.contentType = "application/json";
    options.payload = JSON.stringify(data);
  }
  const response = UrlFetchApp.fetch(ORIGIN_ + path, options);
  const status = response.getResponseCode();
  if (status < 200 || status >= 300) throw new Error("OpenProject trả về HTTP " + status + ".");
  return JSON.parse(response.getContentText());
}

function activities_(id) {
  const path = "/api/v3/work_packages/" + id + "/activities";
  const items = [];
  let offset = 1;
  for (;;) {
    const page = request_(path + "?pageSize=100&offset=" + offset);
    const elements = page._embedded?.elements;
    if (!Array.isArray(elements)) throw new Error("Không đọc được danh sách Activity.");
    items.push(...elements);
    if (!page._links?.nextByOffset?.href) {
      if (Number.isFinite(page.total) && items.length < page.total) {
        throw new Error("Chưa đọc đủ các trang Activity.");
      }
      return items;
    }
    if (!elements.length || offset >= 20) throw new Error("Không thể đọc đủ các trang Activity.");
    offset += 1;
  }
}

function date_(iso) {
  if (typeof iso !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) throw new Error("Hãy chọn ngày báo cáo.");
  const value = Date.parse(iso + "T00:00:00Z");
  if (!Number.isFinite(value) || new Date(value).toISOString().slice(0, 10) !== iso) {
    throw new Error("Ngày báo cáo không hợp lệ.");
  }
  return value;
}

function clock_(ms) { return new Date(ms).toISOString().slice(11, 16); }

function dayLabel_(ms) {
  const iso = new Date(ms).toISOString();
  return iso.slice(8, 10) + "/" + iso.slice(5, 7);
}

function minutes_(clock) {
  const match = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(clock);
  if (!match) throw new Error("Giờ không hợp lệ.");
  return Number(match[1]) * 60 + Number(match[2]);
}

function rosterSlots_(rows, from, until, operator) {
  const title = /\bTHÁNG\s+(\d{1,2})\/(\d{4})/.exec(rows[0]?.[0] || "");
  if (!title) throw new Error("Không nhận ra tiêu đề tháng trên lịch trực.");
  const month = Number(title[1]);
  const year = Number(title[2]);
  let dates = [];
  const shifts = [];
  for (const [index, row] of rows.entries()) {
    if (row[0]?.startsWith("Tuần ") && row[1] === "Mục") {
      dates = row.slice(2, 9).map(label => {
        const match = /\((\d{2})\/(\d{2})\)$/.exec(label);
        if (!match) throw new Error("Lịch trực thiếu tiêu đề ngày.");
        const d = Number(match[1]);
        const m = Number(match[2]);
        const y = year + Number(month - m > 6) - Number(m - month > 6);
        return Date.UTC(y, m - 1, d);
      });
    }
    if (row[1] !== "Người trực") continue;
    for (const [dayIndex, day] of dates.entries()) {
      const column = dayIndex + 2;
      const assignee = row[column]?.trim();
      if (!assignee || (operator && assignee !== operator)) continue;
      const hours = /(\d{2}:\d{2})\s*[–-]\s*(\d{2}:\d{2})/.exec(row[0]);
      if (!hours) throw new Error("Không đọc được giờ ca trong lịch.");
      const begin = minutes_(hours[1]);
      const end = minutes_(hours[2]);
      const startMs = day + begin * 60000;
      const endMs = day + end * 60000 + (end < begin ? DAY_MS_ : 0);
      if (startMs >= until || endMs <= from) continue;
      if (rows[index + 2]?.[1] !== "Ticket") throw new Error("Không tìm thấy dòng Ticket của ca.");
      shifts.push({
        startMs, endMs, label: row[0].split("\n")[0],
        cell: String.fromCharCode(65 + column) + (index + 3),
        ticket: (rows[index + 2][column] || "").trim()
      });
    }
  }
  return shifts.sort((a, b) => a.startMs - b.startMs);
}

function rosterSlot_(rows, stamp, operator, allowNoShift = false) {
  const shifts = rosterSlots_(rows, stamp, stamp + 1, operator);
  if (allowNoShift && shifts.length === 0) return null;
  if (shifts.length !== 1) throw new Error("Không tìm thấy một ca trực duy nhất của Duc Tran cho mốc này.");
  return shifts[0];
}

function rosterTicketId_(ticket) {
  const id = /^(?:#)?([1-9]\d*)$/.exec(ticket) ||
    /^https:\/\/tasks\.phuongquan\.vn\/projects\/van-hanh\/work_packages\/([1-9]\d*)\/activity$/.exec(ticket);
  return id ? Number(id[1]) : null;
}

function rosterShift_(rows, stamp, operator) {
  const shift = rosterSlot_(rows, stamp, operator);
  const taskId = rosterTicketId_(shift.ticket);
  if (!taskId) throw new Error("Ô " + shift.cell + " chưa có ID task hợp lệ.");
  return { ...shift, taskId };
}

function match_(pattern, text, label) {
  const match = pattern.exec(text);
  if (!match) throw new Error("Không đọc được " + label + " trong nguồn.");
  return match.slice(1);
}

function report_(raw, iso) {
  if (typeof raw !== "string" || raw.length > 32000) throw new Error("Hãy dán một báo cáo SLA hợp lệ.");
  const body = raw.replace(/\r\n/g, "\n").trim();
  const header = /^SLA PQ \(SMM\) theo giờ · theo dịch vụ · (\d{2}\/\d{2}) \(tính đến (\d{2}:\d{2})\)$/;
  const [label, hour] = match_(header, body.split("\n")[0], "tiêu đề SLA");
  const day = date_(iso);
  if (label !== dayLabel_(day)) throw new Error("Ngày bạn chọn khác ngày trong báo cáo Telegram.");
  const [total, closed, pending] = match_(/^Tổng (\d+) GD · chốt (\d+) · chưa chốt (\d+)[ \t]*$/m, body, "tổng giao dịch").map(Number);
  const [failed] = match_(/^NHÓM LỖI · (\d+) GD thất bại\b/m, body, "số giao dịch thất bại").map(Number);
  const [success, failure] = match_(/^Thành công (\d+(?:\.\d+)?%) · thất bại (\d+(?:\.\d+)?%)[ \t]*$/m, body, "tỷ lệ SLA");
  if (total !== closed + pending || failed > closed || !closed ||
      Math.abs(parseFloat(failure) - failed * 100 / closed) > 0.051 ||
      Math.abs(parseFloat(success) - (closed - failed) * 100 / closed) > 0.051) {
    throw new Error("Tổng giao dịch hoặc tỷ lệ SLA chưa khớp. Hãy kiểm tra báo cáo gốc.");
  }
  const services = SERVICES_.map(name => {
    const row = new RegExp("^" + name + "[ \\t]+(\\d+)[ \\t]+([\\d.]+%)[ \\t]+([\\d.]+%)", "m");
    const [count, ok, error] = match_(row, body, name);
    return { name, count: Number(count), ok, error };
  });
  const [stalled] = match_(/^GD TREO \(chưa chốt > 10 phút\): (\d+)\b/m, body, "giao dịch treo").map(Number);
  return { total, closed, pending, failed, success, failure, services, stalled, hour,
    dateLabel: label, stamp: day + minutes_(hour) * 60000 };
}

function verifyTask_(task, user, shift) {
  const author = task._links?.author;
  const project = task._links?.project;
  const window = new RegExp("\\b" + dayLabel_(shift.startMs) + "\\s+" + clock_(shift.startMs) +
    "\\s*[–-]\\s*" + clock_(shift.endMs) + "\\b");
  if (task.id !== shift.taskId || author?.href !== "/api/v3/users/" + user.id ||
      user.name !== OPERATOR_ || project?.title !== "Vận Hành" || !window.test(task.subject || "")) {
    throw new Error("Task #" + shift.taskId + " không khớp tác giả, dự án hoặc giờ ca.");
  }
}

function priorTotals_(body, hour) {
  const [total, failed] = match_(
    /^- \*\*Tổng hệ thống:\*\* `([\d.]+) GD`[^\n]*?Thất bại \*\*`[\d,.]+%`\*\* \(`([\d.]+)(?: GD)?`/m,
    body, "tổng giao dịch và số lỗi ở mốc trước"
  ).map(value => Number(value.replace(/\./g, "")));
  return { hour, total, failed };
}

function baseline_(data, shift, task, items) {
  const activityHeader = /^### (?:\[TEST\] )?Cập nhật tình trạng hệ thống lúc `(\d{2}:\d{2}) (\d{2}\/\d{2})(?:\/(\d{4}))?` \(lũy kế `00:00 [–-] \1`\)/m;
  const day = Math.floor(data.stamp / DAY_MS_) * DAY_MS_;
  const year = new Date(day).getUTCFullYear().toString();
  const previous = [];
  for (const item of items) {
    const raw = item.comment?.raw || "";
    const match = activityHeader.exec(raw);
    if (!match || match[2] !== data.dateLabel || (match[3] || item.createdAt?.slice(0, 4)) !== year) continue;
    const stamp = day + minutes_(match[1]) * 60000;
    if (stamp === data.stamp) {
      const duplicate = new Error("Task đã có Activity tại mốc " + data.hour + ".");
      duplicate.activityId = item.id;
      duplicate.taskUrl = taskLink_(task.id);
      throw duplicate;
    }
    if (shift.startMs <= stamp && stamp < data.stamp) previous.push({ stamp, hour: match[1], raw });
  }
  if (previous.length) {
    const latest = Math.max(...previous.map(item => item.stamp));
    const matches = previous.filter(item => item.stamp === latest);
    if (new Set(matches.map(item => item.raw)).size !== 1) throw new Error("Có nhiều Activity khác nhau cùng mốc trước.");
    return priorTotals_(matches[0].raw, matches[0].hour);
  }
  if (shift.startMs >= day) {
    const opening = new RegExp("^### 2\\. SLA thời điểm start ca \\(`" + clock_(shift.startMs) + " " +
      dayLabel_(shift.startMs) + "`[^\\n]*lũy kế `00:00 [–-] (\\d{2}:\\d{2})`[^\\n]*\\n([\\s\\S]*?)(?=^### |(?![\\s\\S]))", "m");
    const section = opening.exec(task.description?.raw || "");
    if (section && day + minutes_(section[1]) * 60000 <= shift.startMs) {
      return priorTotals_(section[2], section[1]);
    }
  }
  throw new Error("Không tìm thấy mốc SLA trước trong cùng ngày để tính chênh lệch.");
}

function markdown_(data, baseline, iso, test) {
  const code = value => "`" + value + "`";
  const count = value => String(value).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const rate = value => code(value.replace(".", ","));
  const delta = value => (value >= 0 ? "+" : "") + count(value);
  const lines = [
    "### " + (test ? "[TEST] " : "") + "Cập nhật tình trạng hệ thống lúc " +
      code(data.hour + " " + data.dateLabel + "/" + iso.slice(0, 4)) +
      " (lũy kế " + code("00:00 – " + data.hour) + ")",
    "- **Tổng hệ thống:** " + code(count(data.total) + " GD") + " · đã chốt " +
      code(count(data.closed) + " GD") + " · chưa chốt " + code(count(data.pending) + " GD") +
      ". Thành công **" + rate(data.success) + "** (" + code(count(data.closed - data.failed) + " GD") +
      ") | Thất bại **" + rate(data.failure) + "** (" + code(count(data.failed) + " GD") +
      "). So với mốc " + code(baseline.hour) + ": " + code(delta(data.total - baseline.total) + " GD") +
      ", " + code(delta(data.failed - baseline.failed)) + " lỗi."
  ];
  for (const row of data.services) {
    lines.push("- **" + code(row.name) + ":** " + code(count(row.count) + " GD") +
      " · thành công " + rate(row.ok) + " · thất bại " + rate(row.error) + ".");
  }
  lines.push("- **GD treo trên 10 phút:** " + code(count(data.stalled) + " GD") + ".");
  lines.push("", "_Nguồn: báo cáo SLA Telegram do người trực dán vào công cụ._");
  return lines.join("\n");
}

function rosterRange_(a1) {
  const { rosterTab } = config_();
  return "'" + rosterTab.replace(/'/g, "''") + "'!" + a1;
}

function roster_() {
  const range = rosterRange_("A1:I200");
  return Sheets.Spreadsheets.Values.get(ROSTER_ID_, range, {
    valueRenderOption: "FORMATTED_VALUE"
  }).values || [];
}

function target_(stamp) {
  const shift = rosterShift_(roster_(), stamp, OPERATOR_);
  const task = request_("/api/v3/work_packages/" + shift.taskId);
  verifyTask_(task, request_("/api/v3/users/me"), shift);
  return { shift, task };
}

function draftSummary_(data, base, iso, shift, task) {
  return { taskId: shift.taskId, taskUrl: ORIGIN_ + "/projects/van-hanh/work_packages/" +
      shift.taskId + "/activity", shift: shift.label, ticketCell: shift.cell, dateLabel: data.dateLabel,
    reportHour: data.hour, baselineHour: base.hour,
    markdown: markdown_(data, base, iso, task.subject.includes("[TEST]")) };
}

function buildDraft_(payload) {
  const iso = payload?.date;
  const data = report_(payload?.report, iso);
  const now = Utilities.formatDate(new Date(), TIME_ZONE_, "yyyy-MM-dd'T'HH:mm:ss");
  if (data.stamp > Date.parse(now + "Z")) throw new Error("Mốc báo cáo nằm trong tương lai.");
  const { shift, task } = target_(data.stamp);
  if (data.stamp === shift.startMs || data.hour === "00:00") {
    throw new Error("Mốc đầu ca hoặc chốt ngày cần dùng mẫu báo cáo riêng.");
  }
  const base = baseline_(data, shift, task, activities_(shift.taskId));
  return draftSummary_(data, base, iso, shift, task);
}
