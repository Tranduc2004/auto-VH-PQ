function startStamp_(payload) {
  return date_(payload?.date) + minutes_(payload?.start) * 60000;
}

function dutySlot_(payload) {
  const stamp = startStamp_(payload);
  const rows = roster_();
  const shift = rosterSlot_(rows, stamp, OPERATOR_);
  if (shift.startMs !== stamp) throw new Error("Hãy chọn đúng giờ bắt đầu ca.");
  return { stamp, rows, shift };
}

function collection_(path) {
  const page = request_(path);
  const elements = page._embedded?.elements;
  if (!Array.isArray(elements) || page._links?.nextByOffset?.href ||
      (Number.isFinite(page.total) && page.total > elements.length)) {
    throw new Error("OpenProject chưa trả về đầy đủ danh sách để đối chiếu.");
  }
  return elements;
}

function dutyProject_() {
  const project = collection_("/api/v3/projects?pageSize=100").find(item => item.identifier === "van-hanh");
  if (!project || !Number.isInteger(project.id)) throw new Error("Không tìm thấy dự án Vận Hành.");
  return project.id;
}

function dutyTasks_(project, label) {
  const filters = encodeURIComponent(JSON.stringify([{subject: {operator: "~", values: [label]}}]));
  return collection_("/api/v3/projects/" + project + "/work_packages?pageSize=100&filters=" + filters);
}

function taskWindow_(shift) {
  return new RegExp("\\b" + dayLabel_(shift.startMs) + "\\s+" + clock_(shift.startMs) +
    "\\s*[–-]\\s*" + clock_(shift.endMs) + "\\b");
}

function taskLink_(id) {
  return ORIGIN_ + "/projects/van-hanh/work_packages/" + id + "/activity";
}

function priorDuty_(project, shift) {
  const endTime = clock_(shift.startMs);
  // The night's 00:30 handover comes from a task whose shift starts the previous day.
  const startDay = endTime === "00:30" ? shift.startMs - DAY_MS_ : shift.startMs;
  const candidates = dutyTasks_(project, dayLabel_(startDay)).filter(task => {
    const match = /(\d{2}\/\d{2})\s+(\d{2}:\d{2})\s*[–-]\s*(\d{2}:\d{2})/.exec(task.subject || "");
    return match && Number.isInteger(task.id) && !task.subject.includes("[TEST]") &&
      match[1] === dayLabel_(startDay) && match[3] === endTime && match[2] !== match[3];
  });
  return candidates.length === 1 ? candidates[0] : null;
}

function starterDescription_(shift, handover) {
  const start = clock_(shift.startMs) + " " + dayLabel_(shift.startMs);
  const fromPrevious = handover
    ? " ([#" + handover.id + "](" + taskLink_(handover.id) + ") — " + handover.subject + ")"
    : "";
  return [
    "### 1. Bàn giao từ ca trước" + fromPrevious,
    handover ? "- Đối chiếu Activity bàn giao khi nhận ca." : "- Chờ xác nhận task bàn giao.",
    "",
    "### 2. SLA thời điểm start ca (`" + start + "`)",
    "- Chờ báo cáo SLA tại mốc vào ca.",
    "",
    "### 3. Tình trạng kho SIM Inbound thời điểm start ca (`" + start + "`)",
    "- Chờ báo cáo kiểm tra kho tại mốc vào ca.",
    "",
    "### 4. Kế hoạch / Đầu việc theo dõi trong " + shift.label.toLowerCase() +
      " (`" + clock_(shift.startMs) + " – " + clock_(shift.endMs) + "`)",
    "- Theo dõi SLA và tình trạng kho SIM Inbound. Tiếp tục các việc từ bàn giao.",
    "- Tổng hợp SLA và bàn giao khi kết ca."
  ].join("\n");
}

function createdTaskResult_(task, shift, created) {
  return { taskId: task.id, taskUrl: taskLink_(task.id), ticketCell: shift.cell,
    subject: task.subject, created, hasTicket: Boolean(/#?\d/.test(shift.ticket)),
    sheetUrl: "https://docs.google.com/spreadsheets/d/" + ROSTER_ID_ + "/edit#gid=616345323&range=" + shift.cell,
    ticketFormula: '=HYPERLINK("' + taskLink_(task.id) + '";"#' + task.id + '")' };
}

function createDutyTask(payload) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const { stamp, rows, shift } = dutySlot_(payload);
    const user = request_("/api/v3/users/me");
    if (user.name !== OPERATOR_ || !Number.isInteger(user.id)) throw new Error("Token không thuộc Duc Tran.");
    if (shift.ticket && shift.ticket !== "Ticket") {
      const slot = rosterShift_(rows, stamp, OPERATOR_);
      const task = request_("/api/v3/work_packages/" + slot.taskId);
      verifyTask_(task, user, slot);
      return createdTaskResult_(task, shift, false);
    }

    const project = dutyProject_();
    const own = task => task._links?.author?.href === "/api/v3/users/" + user.id &&
      taskWindow_(shift).test(task.subject || "");
    const find = () => dutyTasks_(project, dayLabel_(shift.startMs)).filter(own);
    const matches = find();
    if (matches.length > 1) throw new Error("Có nhiều task của bạn khớp ca. Hãy xác nhận một task trong lịch.");
    if (matches.length === 1) {
      verifyTask_(matches[0], user, { ...shift, taskId: matches[0].id });
      return createdTaskResult_(matches[0], shift, false);
    }

    const type = collection_("/api/v3/projects/" + project + "/types?pageSize=100")
      .find(item => item.name === "Task");
    if (!type || !Number.isInteger(type.id)) throw new Error("Không tìm thấy loại Task trong dự án.");
    const subject = "[OPERATION] " + (payload.test === true ? "[TEST] " : "") + "Trực " +
      shift.label.toLowerCase() + " " + dayLabel_(shift.startMs) + " " +
      clock_(shift.startMs) + " - " + clock_(shift.endMs) + " - " + OPERATOR_;
    const description = starterDescription_(shift, priorDuty_(project, shift));
    let result;
    try {
      result = request_("/api/v3/work_packages", { subject, description: { format: "markdown", raw: description },
        _links: { project: { href: "/api/v3/projects/" + project }, type: { href: "/api/v3/types/" + type.id } } });
    } catch (_) {
      const recovered = find();
      if (recovered.length !== 1) throw new Error("Chưa xác minh được thao tác tạo. Kiểm tra danh sách task trước khi thử lại.");
      result = recovered[0];
    }
    if (!Number.isInteger(result?.id)) throw new Error("OpenProject chưa trả về ID task.");
    const created = request_("/api/v3/work_packages/" + result.id);
    verifyTask_(created, user, { ...shift, taskId: created.id });
    return createdTaskResult_(created, shift, true);
  } finally { lock.releaseLock(); }
}

function openingSections_(payload, shift) {
  const data = report_(payload.report, payload.date);
  const early = shift.startMs - 30 * 60000;
  if (data.stamp < early || data.stamp > shift.startMs) {
    throw new Error("Báo cáo SLA đầu ca phải nằm trong 30 phút trước hoặc đúng giờ bắt đầu ca.");
  }

  const q = value => "`" + value + "`";
  const count = value => Number(value).toLocaleString("vi-VN");
  const rate = value => q(value.replace(".", ","));
  const when = clock_(shift.startMs) + " " + dayLabel_(shift.startMs);
  const sla = [
    "### 2. SLA thời điểm start ca (" + q(when) + " — mốc chốt " + q(data.hour) +
      ", lũy kế " + q("00:00 – " + data.hour) + ")",
    "- **Tổng hệ thống:** " + q(count(data.total) + " GD") + " · đã chốt " +
      q(count(data.closed) + " GD") + " · chưa chốt " + q(count(data.pending) + " GD") +
      ". Thành công **" + rate(data.success) + "** (" + q(count(data.closed - data.failed) + " GD") +
      ") | Thất bại **" + rate(data.failure) + "** (" + q(count(data.failed) + " GD") + ").",
    ...data.services.map(row => "- **" + q(row.name) + ":** " + q(count(row.count) + " GD") +
      " · thành công " + rate(row.ok) + " · thất bại " + rate(row.error) + "."),
    "- **GD treo trên 10 phút:** " + q(count(data.stalled) + " GD") + "."
  ];
  let stock;
  if (payload.stock?.trim()) {
    const lines = payload.stock.trim().replace(/\r\n/g, "\n").split("\n");
    const [label, hour] = match_(/^Tồn SIM du lịch inbound theo kho đối tác \(WHN\) — (\d{2}\/\d{2}) (\d{2}:\d{2})$/,
      lines[0], "tiêu đề báo cáo kho WHN");
    const stamp = date_(payload.date) + minutes_(hour) * 60000;
    if (label !== data.dateLabel || stamp < early || stamp > shift.startMs) {
      throw new Error("Báo cáo kho không nằm trong khung 30 phút quanh giờ bắt đầu ca.");
    }
    const allStocked = lines.some(line => line.trim() === "Mọi ngăn kho đang bán đều đủ hàng.");
    stock = "### 3. Tình trạng kho SIM Inbound thời điểm start ca (" + q(hour + " " + label) + ")\n" +
      (allStocked ? "- Theo báo cáo WHN, mọi ngăn kho đang bán đều đủ hàng." :
        "- Đã nhận báo cáo WHN tại mốc này. Cần kiểm tra các cảnh báo kho trong báo cáo nguồn.");
  }
  return { sla: sla.join("\n"), stock, hour: data.hour };
}

function openingDraft_(payload) {
  const stamp = startStamp_(payload);
  const now = Utilities.formatDate(new Date(), TIME_ZONE_, "yyyy-MM-dd'T'HH:mm:ss");
  if (stamp > Date.parse(now + "Z")) throw new Error("Ca chưa bắt đầu.");
  const { shift, task } = target_(stamp);
  if (shift.startMs !== stamp) throw new Error("Hãy chọn đúng giờ bắt đầu ca.");
  const saved = task.description?.raw || "";
  const base = saved.trim() ? saved : starterDescription_(shift, priorDuty_(dutyProject_(), shift));
  const matches = [...base.matchAll(/^### ([1-4])\. /gm)];
  if (matches.map(item => item[1]).join("") !== "1234") {
    throw new Error("Mô tả task chưa theo mẫu bốn mục. Hãy chuẩn hóa mô tả trước khi cập nhật tự động.");
  }
  const blocks = matches.map((item, i) => base.slice(item.index, matches[i+1]?.index ?? base.length).trimEnd());
  const sections = openingSections_(payload, shift);
  if (blocks[1].includes("- Chờ báo cáo SLA tại mốc vào ca.")) blocks[1] = sections.sla;
  else if (blocks[1] !== sections.sla) {
    throw new Error("Mục SLA đã có số liệu. Hãy giữ báo cáo hiện tại hoặc cập nhật trực tiếp trên task.");
  }
  if (sections.stock && blocks[2].includes("- Chờ báo cáo kiểm tra kho tại mốc vào ca.")) blocks[2] = sections.stock;
  else if (sections.stock && blocks[2] !== sections.stock) {
    throw new Error("Mục kho đã có nội dung. Hãy đối chiếu trên task trước khi thay đổi.");
  }
  const markdown = base.slice(0, matches[0].index) + blocks.join("\n\n");
  return { kind: "opening", taskId: task.id, taskUrl: taskLink_(task.id),
    shift: shift.label, ticketCell: shift.cell, lockVersion: task.lockVersion,
    dateLabel: dayLabel_(stamp), reportHour: sections.hour, baselineHour: "", markdown,
    unchanged: saved.trimEnd() === markdown.trimEnd() };
}

function previewOpening(payload) {
  const result = openingDraft_(payload);
  return result.unchanged ? result : approve_(result);
}

function publishOpening(payload, approval) {
  if (!/^[0-9a-f-]{36}$/i.test(approval || "")) throw new Error("Hãy tạo và duyệt bản nháp đầu ca trước.");
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const cache = CacheService.getUserCache();
    const approved = cache.get(approval);
    const draft = openingDraft_(payload);
    if (!approved || draftDigest_(draft) !== approved || !Number.isInteger(draft.lockVersion)) {
      throw new Error("Bản nháp đã hết hạn hoặc task đã thay đổi. Hãy tạo lại bản nháp.");
    }
    cache.remove(approval);
    try {
      request_("/api/v3/work_packages/" + draft.taskId, {
        lockVersion: draft.lockVersion, description: { format: "markdown", raw: draft.markdown }
      }, "patch");
    } catch (_) {
      // The verifying read determines whether OpenProject committed the description.
    }
    const observed = request_("/api/v3/work_packages/" + draft.taskId);
    if (observed.description?.raw?.trimEnd() !== draft.markdown.trimEnd()) {
      throw new Error("Chưa xác minh được mô tả mới. Hãy đọc task trước khi thử lại.");
    }
    return { taskId: draft.taskId, taskUrl: draft.taskUrl };
  } finally { lock.releaseLock(); }
}
