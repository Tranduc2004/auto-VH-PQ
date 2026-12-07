function checkConnections() {
  const { rosterTab } = config_();
  const range = "'" + rosterTab.replace(/'/g, "''") + "'!A1:I25";
  const rows = Sheets.Spreadsheets.Values.get(ROSTER_ID_, range, {
    valueRenderOption: "FORMATTED_VALUE"
  }).values || [];
  if (!rows[0]?.[0]?.includes("LỊCH TRỰC CA")) throw new Error("Không đọc được bảng lịch trực.");
  console.log("Google Sheets: đọc lịch trực thành công bằng quyền chỉ đọc.");

  const me = request_("/api/v3/users/me");
  if (me.name !== OPERATOR_ || !Number.isInteger(me.id)) {
    throw new Error("Token OpenProject không thuộc tài khoản trực ca đã cấu hình.");
  }
  console.log("OpenProject: token hợp lệ, tài khoản khớp người trực.");
}
