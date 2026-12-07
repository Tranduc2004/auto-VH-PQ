function getWebFeatures() {
  const properties = PropertiesService.getScriptProperties();
  return { ticketWrite: typeof registerDutyTicket_ === "function", slaSource: Boolean(
    properties.getProperty("SLA_SOURCE_URL") && properties.getProperty("SLA_SOURCE_TOKEN")
  ) };
}

function fetchSlaReport(payload) {
  const date = payload?.date;
  const hour = payload?.hour;
  const stamp = date_(date) + minutes_(hour) * 60000;
  const now = Utilities.formatDate(new Date(), TIME_ZONE_, "yyyy-MM-dd'T'HH:mm:ss");
  if (stamp > Date.parse(now + "Z")) throw new Error("Mốc báo cáo nằm trong tương lai.");

  const source = requestSlaSource_("?date=" + encodeURIComponent(date) + "&hour=" + encodeURIComponent(hour), {
    missing: "Chưa có báo cáo SLA cho mốc " + hour + " ngày " + dayLabel_(stamp) + "."
  });
  if (source.date !== date || source.hour !== hour) {
    throw new Error("Nguồn trả về báo cáo không khớp mốc đã chọn.");
  }
  return validateSlaSource_(source);
}

function requestCurrentSla(payload) {
  const now = Utilities.formatDate(new Date(), TIME_ZONE_, "yyyy-MM-dd'T'HH:mm:ss");
  if (payload?.date !== now.slice(0, 10)) throw new Error("Chỉ có thể gọi bot lấy SLA hiện tại.");
  const source = requestSlaSource_("", {
    method: "post",
    missing: "Đã gọi bot nhưng chưa có báo cáo phù hợp trong VH_PQ."
  });
  const stamp = date_(source.date) + minutes_(source.hour) * 60000;
  const finished = Date.parse(Utilities.formatDate(new Date(), TIME_ZONE_, "yyyy-MM-dd'T'HH:mm:ss") + "Z");
  const requestMinute = Math.floor(Date.parse(now + "Z") / 60000) * 60000;
  if (source.date !== payload.date || stamp < requestMinute || stamp > finished) {
    throw new Error("Nguồn trả về SLA không khớp thời điểm vừa gọi bot.");
  }
  return validateSlaSource_(source);
}

function requestSlaSource_(query, { method = "get", missing }) {
  const properties = PropertiesService.getScriptProperties();
  const url = properties.getProperty("SLA_SOURCE_URL");
  const token = properties.getProperty("SLA_SOURCE_TOKEN");
  if (!url || !token || !/^https:\/\/[a-z0-9.-]+(?::\d+)?(?:\/[^?#\s]*)?$/i.test(url)) {
    throw new Error("Web chưa được kết nối với nguồn SLA Telegram.");
  }

  let response;
  try {
    response = UrlFetchApp.fetch(url + query, {
      method, headers: { Accept: "application/json", Authorization: "Bearer " + token },
      followRedirects: false, muteHttpExceptions: true
    });
  } catch (_) {
    throw new Error("Không kết nối được nguồn SLA Telegram.");
  }
  const status = response.getResponseCode();
  if (status === 404) throw new Error(missing);
  if (status === 429) throw new Error("Yêu cầu SLA vừa được gửi. Hãy chờ phản hồi trong VH_PQ.");
  if (status !== 200) throw new Error("Nguồn SLA Telegram trả về HTTP " + status + ".");

  let source;
  try {
    source = JSON.parse(response.getContentText());
  } catch (_) {
    throw new Error("Nguồn SLA Telegram trả về dữ liệu không hợp lệ.");
  }
  if (source?.group !== "VH_PQ" || source.sender !== "anipm_bot" ||
      !Number.isSafeInteger(source.messageId) || source.messageId < 1) {
    throw new Error("Nguồn trả về báo cáo không khớp nhóm hoặc bot.");
  }
  return source;
}

function validateSlaSource_(source) {
  const data = report_(source.report, source.date);
  if (data.hour !== source.hour) throw new Error("Mốc trong báo cáo không khớp giờ nguồn.");
  return { report: source.report, dateLabel: data.dateLabel, hour: data.hour };
}
