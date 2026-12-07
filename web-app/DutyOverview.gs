function getDutyOverview(iso) {
  const day = date_(iso);
  return {
    shifts: rosterSlots_(roster_(), day, day + DAY_MS_, OPERATOR_).map(shift => {
      const taskId = rosterTicketId_(shift.ticket);
      const startDate = shift.startMs < day ? " (" + dayLabel_(shift.startMs) + ")" : "";
      const endDate = shift.endMs >= day + DAY_MS_ ? " (" + dayLabel_(shift.endMs) + ")" : "";
      return {
        label: shift.label,
        hours: clock_(shift.startMs) + startDate + "–" + clock_(shift.endMs) + endDate,
        cell: shift.cell,
        ticket: taskId ? "#" + taskId : (shift.ticket ? "Ticket chưa hợp lệ" : "Chưa có Ticket"),
        taskUrl: taskId ? taskLink_(taskId) : ""
      };
    })
  };
}

function previewDutyReport(payload) {
  const data = report_(payload?.report, payload?.date);
  const day = date_(payload.date);
  const shifts = rosterSlots_(roster_(), day, day + DAY_MS_, OPERATOR_);
  const opening = payload.mode === "opening";

  if (opening) {
    const start = startStamp_(payload);
    if (!shifts.some(shift => shift.startMs === start)) {
      return { notice: "Ca đã chọn không đứng tên Duc Tran trên lịch trực." };
    }
    if (payload.preShiftTest !== true) {
      const now = Utilities.formatDate(new Date(), TIME_ZONE_, "yyyy-MM-dd'T'HH:mm:ss");
      if (start > Date.parse(now + "Z")) {
        return { notice: "Ca bắt đầu lúc " + clock_(start) + ". Báo cáo đầu ca dùng SLA trong 30 phút trước hoặc đúng giờ vào ca." };
      }
    }
    return previewOpening(payload);
  }

  const active = shifts.filter(shift => shift.startMs <= data.stamp && data.stamp < shift.endMs);
  if (!active.length) {
    const next = shifts.find(shift => shift.startMs > data.stamp);
    const when = "Mốc " + data.hour + " nằm ngoài ca trực của Duc Tran.";
    return { notice: next ? when + " Ca tiếp theo bắt đầu lúc " + clock_(next.startMs) + "." : when };
  }
  if (active.length > 1) return { notice: "Lịch có nhiều ca của Duc Tran trùng mốc " + data.hour + ". Hãy kiểm tra lịch trực." };
  if (data.stamp === active[0].startMs) {
    return { notice: "Mốc " + data.hour + " là giờ bắt đầu ca. Hãy chọn Báo cáo đầu ca." };
  }
  if (data.hour === "00:00") return { notice: "Mốc 00:00 dùng mẫu chốt SLA toàn ngày." };

  try {
    return previewActivity(payload);
  } catch (error) {
    if (!Number.isSafeInteger(error.activityId) || !error.taskUrl) throw error;
    return {
      notice: error.message,
      activityId: error.activityId,
      activityUrl: error.taskUrl + "#comment-" + error.activityId
    };
  }
}
