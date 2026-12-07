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

function ticketCell_(cell) {
  const result = Sheets.Spreadsheets.get(ROSTER_ID_, {
    ranges: [rosterRange_(cell)],
    fields: "sheets(properties(sheetId),data(rowData(values(userEnteredValue,formattedValue,hyperlink))))"
  });
  const sheet = result.sheets?.[0];
  if (!Number.isInteger(sheet?.properties?.sheetId)) throw new Error("Không đọc được tab lịch trực.");
  return { sheetId: sheet.properties.sheetId, value: sheet.data?.[0]?.rowData?.[0]?.values?.[0] };
}

function ticketSheetUrl_(sheetId, cell) {
  return "https://docs.google.com/spreadsheets/d/" + ROSTER_ID_ +
    "/edit#gid=" + sheetId + "&range=" + cell;
}

function previewDutyTicket(payload) {
  const { shift } = dutySlot_(payload);
  const ticket = ticketCell_(shift.cell);
  return {
    operator: OPERATOR_,
    hours: clock_(shift.startMs) + "–" + clock_(shift.endMs),
    tab: config_().rosterTab,
    cell: shift.cell,
    sheetUrl: ticketSheetUrl_(ticket.sheetId, shift.cell),
    existing: shift.ticket,
    occupied: Boolean(shift.ticket || ticket.value?.userEnteredValue)
  };
}

function createdTaskResult_(task, shift, created, sheetId, ticketWritten = false) {
  return { taskId: task.id, taskUrl: taskLink_(task.id), ticketCell: shift.cell,
    subject: task.subject, created, ticketWritten,
    sheetUrl: ticketSheetUrl_(sheetId, shift.cell) };
}

function registerDutyTicket_(payload, task, shift, created) {
  const id = "#" + task.id;
  const url = taskLink_(task.id);
  try {
    const latest = dutySlot_(payload).shift;
    if (latest.cell !== shift.cell || latest.endMs !== shift.endMs) {
      throw new Error("Lịch trực đã thay đổi.");
    }
    const target = ticketCell_(shift.cell);
    if (latest.ticket || target.value?.userEnteredValue) {
      if (target.value?.formattedValue === id && target.value.hyperlink === url) {
        return createdTaskResult_(task, shift, created, target.sheetId);
      }
      throw new Error("Ô Ticket đã có dữ liệu.");
    }
    const formula = '=HYPERLINK("' + url + '";"' + id + '")';
    Sheets.Spreadsheets.Values.update({ values: [[formula]] }, ROSTER_ID_, rosterRange_(shift.cell), {
      valueInputOption: "USER_ENTERED"
    });
    const verified = ticketCell_(shift.cell);
    if (verified.value?.formattedValue !== id || verified.value.hyperlink !== url) {
      throw new Error("Không xác minh được nhãn và liên kết vừa ghi.");
    }
    return createdTaskResult_(task, shift, created, verified.sheetId, true);
  } catch (error) {
    throw new Error("Task " + id + " đã có. Chưa xác nhận được Ticket tại " + shift.cell +
      ". " + error.message + " Có thể thử lại để tìm lại task này.");
  }
}

function runScheduledDutyTicket() {
  const now = Utilities.formatDate(new Date(), TIME_ZONE_, "yyyy-MM-dd'T'HH:mm:ss");
  const stamp = Date.parse(now + "Z");
  const active = rosterSlot_(roster_(), stamp, OPERATOR_, true);
  if (!active || active.ticket) return;
  createDutyTask({
    date: new Date(active.startMs).toISOString().slice(0, 10),
    start: clock_(active.startMs)
  });
}

function createDutyTask(payload) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const { stamp, rows, shift } = dutySlot_(payload);
    const user = request_("/api/v3/users/me");
    if (user.name !== OPERATOR_ || !Number.isInteger(user.id)) throw new Error("Token không thuộc Duc Tran.");
    const ticket = ticketCell_(shift.cell);
    if (shift.ticket) {
      const slot = rosterShift_(rows, stamp, OPERATOR_);
      const task = request_("/api/v3/work_packages/" + slot.taskId);
      verifyTask_(task, user, slot);
      return createdTaskResult_(task, shift, false, ticket.sheetId);
    }

    if (ticket.value?.userEnteredValue) throw new Error("Ô " + shift.cell + " đã có dữ liệu.");

    const project = dutyProject_();
    const own = task => task._links?.author?.href === "/api/v3/users/" + user.id &&
      taskWindow_(shift).test(task.subject || "");
    const find = () => dutyTasks_(project, dayLabel_(shift.startMs)).filter(own);
    const matches = find();
    if (matches.length > 1) throw new Error("Có nhiều task của bạn khớp ca. Hãy xác nhận một task trong lịch.");
    if (matches.length === 1) {
      verifyTask_(matches[0], user, { ...shift, taskId: matches[0].id });
      return registerDutyTicket_(payload, matches[0], shift, false);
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
    return registerDutyTicket_(payload, created, shift, true);
  } finally { lock.releaseLock(); }
}

function openingSections_(payload, shift, preShiftTest = false, nowStamp = shift.startMs) {
  const data = report_(payload.report, payload.date);
  const early = preShiftTest ? date_(payload.date) : shift.startMs - 30 * 60000;
  const last = preShiftTest ? Math.min(nowStamp, shift.startMs - 1) : shift.startMs;
  if (data.stamp < early || data.stamp > last) {
    throw new Error(preShiftTest ? "Hãy dùng báo cáo thật đã có cùng ngày, trước giờ vào ca." :
      "Báo cáo SLA đầu ca phải nằm trong 30 phút trước hoặc đúng giờ bắt đầu ca.");
  }

  const q = value => "`" + value + "`";
  const count = value => Number(value).toLocaleString("vi-VN");
  const rate = value => q(value.replace(".", ","));
  const when = clock_(shift.startMs) + " " + dayLabel_(shift.startMs);
  const sla = [
    "### 2. SLA thời điểm start ca (" + q(when) +
      (preShiftTest ? ")" : " — mốc chốt " + q(data.hour) + ", lũy kế " + q("00:00 – " + data.hour) + ")"),
    ...(preShiftTest ? ["- Chờ báo cáo SLA tại mốc vào ca.",
      "- **[TEST] Số liệu thật trước ca:** Báo cáo Telegram mốc " + q(data.hour + " " + data.dateLabel) +
      ", lũy kế " + q("00:00 – " + data.hour) + "."] : []),
    "- **Tổng hệ thống:** " + q(count(data.total) + " GD") + " · đã chốt " +
      q(count(data.closed) + " GD") + " · chưa chốt " + q(count(data.pending) + " GD") +
      ". Thành công **" + rate(data.success) + "** (" + q(count(data.closed - data.failed) + " GD") +
      ") | Thất bại **" + rate(data.failure) + "** (" + q(count(data.failed) + " GD") + ").",
    ...data.services.map(row => "- **" + q(row.name) + ":** " + q(count(row.count) + " GD") +
      " · thành công " + rate(row.ok) + " · thất bại " + rate(row.error) + "."),
    "- **GD treo trên 10 phút:** " + q(count(data.stalled) + " GD") + "."
  ];
  const groups = [...payload.report.matchAll(/^\s*(\d+)\s+\d+%\s+(NCC|WHN|SMM)\s+([^\r\n]+)/gm)];
  if (groups.length) {
    sla.push("- **Nhóm lỗi theo bot:** " + groups.map(g => q(g[1] + " GD") + " " +
      g[3].trim() + " (" + g[2] + ")").join(", ") + ".");
  }
  let stock;
  if (payload.stock?.trim()) {
    const lines = payload.stock.trim().replace(/\r\n/g, "\n").split("\n");
    const [label, hour] = match_(/^Tồn SIM du lịch inbound theo kho đối tác \(WHN\) — (\d{2}\/\d{2}) (\d{2}:\d{2})$/,
      lines[0], "tiêu đề báo cáo kho WHN");
    const stamp = date_(payload.date) + minutes_(hour) * 60000;
    if (label !== data.dateLabel || stamp < early || stamp > last) {
      throw new Error("Mốc báo cáo kho nằm ngoài khung thời gian đã chọn.");
    }
    const allStocked = lines.some(line => line.trim() === "Mọi ngăn kho đang bán đều đủ hàng.");
    stock = "### 3. Tình trạng kho SIM Inbound thời điểm start ca (" + q(preShiftTest ? when : hour + " " + label) + ")\n" +
      (preShiftTest ? "- Chờ báo cáo kiểm tra kho tại mốc vào ca.\n- **[TEST] Báo cáo kho thật trước ca:** " +
        q(hour + " " + label) + ".\n" : "") +
      (allStocked ? "- Theo báo cáo WHN, mọi ngăn kho đang bán đều đủ hàng." :
        "- Đã nhận báo cáo WHN tại mốc này. Cần kiểm tra các cảnh báo kho trong báo cáo nguồn.");
  }
  return { sla: sla.join("\n"), stock, hour: data.hour };
}

function openingDraft_(payload) {
  const stamp = startStamp_(payload);
  const now = Utilities.formatDate(new Date(), TIME_ZONE_, "yyyy-MM-dd'T'HH:mm:ss");
  const nowStamp = Date.parse(now + "Z");
  const preShiftTest = payload.preShiftTest === true;
  if (!preShiftTest && stamp > nowStamp) throw new Error("Ca chưa bắt đầu. Có thể bật kiểm thử trước ca nếu Ticket là task [TEST].");
  const { shift, task } = target_(stamp);
  if (shift.startMs !== stamp) throw new Error("Hãy chọn đúng giờ bắt đầu ca.");
  if (preShiftTest && (!task.subject.includes("[TEST]") ||
      date_(payload.date) !== Date.parse(now.slice(0,10) + "T00:00:00Z"))) {
    throw new Error("Chỉ kiểm thử trước ca trên task [TEST] của ngày hiện tại.");
  }
  const saved = task.description?.raw || "";
  const base = saved.trim() ? saved : starterDescription_(shift, priorDuty_(dutyProject_(), shift));
  const matches = [...base.matchAll(/^### ([1-4])\. /gm)];
  if (matches.map(item => item[1]).join("") !== "1234") {
    throw new Error("Mô tả task chưa theo mẫu bốn mục. Hãy chuẩn hóa mô tả trước khi cập nhật tự động.");
  }
  const blocks = matches.map((item, i) => base.slice(item.index, matches[i+1]?.index ?? base.length).trimEnd());
  const sections = openingSections_(payload, shift, preShiftTest, nowStamp);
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

function previewOpeningDemo(payload) {
  const stamp = startStamp_(payload);
  const { shift, task } = target_(stamp);
  if (shift.startMs !== stamp || !task.subject.includes("[TEST]")) {
    throw new Error("Xem thử cần task [TEST] gắn đúng giờ bắt đầu ca.");
  }
  const label = dayLabel_(stamp);
  const hour = clock_(stamp);
  const report = [
    "SLA PQ (SMM) theo giờ · theo dịch vụ · " + label + " (tính đến " + hour + ")",
    "Tổng 100 GD · chốt 100 · chưa chốt 0",
    "Thành công 99.0% · thất bại 1.0%",
    "vina_data 98 99.0% 1.0%",
    "sim_inbound 1 100.0% 0.0%",
    "sim_outbound 1 100.0% 0.0%",
    "GD TREO (chưa chốt > 10 phút): 0",
    "NHÓM LỖI · 1 GD thất bại (NCC 1)"
  ].join("\n");
  const sections = openingSections_({ date: payload.date, report }, shift);
  const blocks = starterDescription_(shift, null).split("\n\n");
  blocks[0] = "### 1. Bàn giao từ ca trước\n- Chờ bàn giao thật khi vào ca.";
  blocks[1] = sections.sla;
  return { kind: "opening", demo: true, taskId: task.id, taskUrl: taskLink_(task.id),
    shift: shift.label, ticketCell: shift.cell, dateLabel: label, reportHour: hour, baselineHour: "",
    markdown: "DỮ LIỆU MÔ PHỎNG · CHỈ XEM TRƯỚC\n\n" + blocks.join("\n\n") };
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
