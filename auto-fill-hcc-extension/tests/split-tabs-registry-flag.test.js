// Đa tab cho thủ tục registry khai supportsSplitTabs (chứng thực giao dịch tài sản): ô tick "tách hồ sơ"
// hiện theo cờ BE, và engine chế độ split giữ đúng dòng kế hoạch khi item mang keepPlannedRow.
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

const strip = (src) => src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const popup = strip(fs.readFileSync(path.join(__dirname, "..", "popup.js"), "utf8"));
const content = strip(fs.readFileSync(path.join(__dirname, "..", "content.js"), "utf8"));

const eligible = popup.slice(popup.indexOf("function isSplitEligibleProcedure"));
assert.match(eligible.slice(0, eligible.indexOf("\n}")), /currentConfig\(\)\?\.supportsSplitTabs === true/);

const planned = content.slice(content.indexOf("const plannedAttachments = (splitMode"));
assert.match(planned.slice(0, 400),
  /item\?\.keepPlannedRow === true\s*\?\s*\{ \.\.\.item, appendOnOccupied: false \}\s*:\s*forceRow1PlanItem\(item, procedure\)/);

console.log("split-tabs-registry-flag ok");
