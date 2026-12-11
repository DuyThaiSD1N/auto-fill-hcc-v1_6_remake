"""Pipeline "Giải quyết chế độ mai táng phí đối với thanh niên xung phong thời kỳ chống Pháp" (2.002308).

Cổng Bộ Nội vụ (vào từ DVCQG), cùng họ Form.io với 2.002307 mai táng phí cựu chiến binh. Mapping theo "Mapping - Tro cap
mai tang TNXP - Bo Noi vu.xlsx": bước 1 có khối Người nộp (cổng khoá họ tên / CCCD theo tài khoản), khối Chủ hồ sơ (= cá
nhân nhận trợ cấp mai táng), bảng "Hồ sơ kèm theo gồm" và eForm mẫu khai: khối thanh niên xung phong đã chết (ô riêng
HoTenTNXP…, giấy chứng tử gkt*, thẻ BHYT bhyt* + data[province] occurrence 1) và khối cá nhân nhận trợ cấp (dùng lại key
data[fullname] / [birthday] / [identityNumber] / [identityDate] của khối Người nộp, occurrence 1).

Hai trường hợp: TH a Bản khai Mẫu 03 (đang hưởng BHYT theo QĐ 170/2008/QĐ-TTg) — đính dòng 1 + dòng 4, bỏ tích dòng 2,
3; TH b Bản khai Mẫu 04 (không hưởng BHYT) — đính dòng 2, 3, 4, bỏ tích dòng 1. Bước 2 đính kèm attp-row 4 dòng, có chế
độ tách giấy (attach/planner.py).

Tên package = key `giai-quyet-che-do-mai-tang-thanh-nien-xung-phong-thoi-ky-chong-phap` của ke_khai_links.json.
"""
