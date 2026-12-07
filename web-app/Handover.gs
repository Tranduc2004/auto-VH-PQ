function outgoingHandover_(markdown) {
  const lines = (markdown || "").replace(/\r\n/g, "\n").split("\n");
  const index = lines.findIndex(line =>
    /^#{2,6}\s+(?:\d+\.\s+)?(?:Các đầu việc đang đảm nhận\s*&\s*)?Bàn giao ca (?:tiếp theo|sau)\b/i.test(line) ||
    /^#{2,6}\s+\d+\.\s+Các đầu việc đang đảm nhận\s*&\s*Bàn giao ca /i.test(line));
  if (index < 0) return "";
  const sameOrHigherHeading = new RegExp("^#{1," + lines[index].match(/^#+/)[0].length + "}\\s");
  const end = lines.findIndex((line, i) => i > index && sameOrHigherHeading.test(line));
  return lines.slice(index + 1, end === -1 ? lines.length : end).join("\n").trim();
}

function readPreviousHandover_(shift) {
  const end = shift.startMs;
  const slots = rosterSlots_(roster_(), end - 1, end, null);
  if (slots.length !== 1 || slots[0].endMs !== end) {
    return { notice: "Lịch chưa xác định được ca liền trước." };
  }
  const previous = slots[0];
  const id = rosterTicketId_(previous.ticket);
  if (!id || id === shift.taskId) {
    return { notice: "Ô " + previous.cell + " của ca trước chưa có Ticket hợp lệ." };
  }
  const task = request_("/api/v3/work_packages/" + id);
  if (task.id !== id || task._links?.project?.title !== "Vận Hành" ||
      !taskWindow_(previous).test(task.subject || "")) {
    return { notice: "Ticket #" + id + " không khớp dự án hoặc giờ của ca trước." };
  }
  const items = activities_(id).map(item => ({
    id: item.id, createdAt: item.createdAt || "", text: outgoingHandover_(item.comment?.raw)
  })).filter(item => item.text).sort((a, b) => b.createdAt.localeCompare(a.createdAt) || b.id - a.id);
  const source = items[0];
  const text = source?.text || outgoingHandover_(task.description?.raw);
  if (!text) return { notice: "Task #" + id + " chưa có nội dung bàn giao ca tiếp theo.", activityUrl: taskLink_(id) };
  const url = taskLink_(id) + (Number.isSafeInteger(source?.id) ? "#comment-" + source.id : "");
  const quotation = text.split("\n").map(line => "> " + line).join("\n");
  return { markdown: "### 1. Bàn giao từ ca trước ([#" + id + "](" + url + "))\n" + quotation,
    text, activityUrl: url, activityId: source?.id };
}

function handoverDraft_(payload) {
  const { stamp, shift } = dutySlot_(payload);
  const taskId = rosterTicketId_(shift.ticket);
  const handover = readPreviousHandover_({ ...shift, taskId });
  if (!handover.markdown) return handover;
  if (!taskId) {
    return { notice: "Ô " + shift.cell + " chưa có Ticket để ghi bàn giao.", handoverText: handover.text,
      activityUrl: handover.activityUrl, activityId: handover.activityId };
  }
  const { task } = target_(stamp);
  if (task.id !== taskId) throw new Error("Ticket của ca đã thay đổi. Hãy xem lại bản nháp.");
  const saved = task.description?.raw || "";
  const base = saved.trim() ? saved : starterDescription_(shift);
  const section = /^### 1\. Bàn giao từ ca trước[^\n]*\n[\s\S]*?(?=^### 2\. )/m;
  if (!section.test(base)) throw new Error("Không xác định được mục bàn giao trong mô tả task.");
  const markdown = base.replace(section, () => handover.markdown + "\n\n");
  return { kind: "handover", taskId: task.id, taskUrl: taskLink_(task.id), shift: shift.label,
    ticketCell: shift.cell, dateLabel: dayLabel_(stamp), reportHour: "", lockVersion: task.lockVersion,
    markdown, unchanged: saved.trimEnd() === markdown.trimEnd() };
}

function previewDutyHandover(payload) {
  const draft = handoverDraft_(payload);
  return draft.notice || draft.unchanged ? draft : approve_(draft);
}

function publishDutyHandover(payload, approval) {
  return publishDutyDescription_(payload, approval, handoverDraft_);
}
