# Checklist bản local — 02/12/2026

- [x] Hoàn thiện bốn module offline và giữ interface scaffold.
- [x] Hoàn thiện bốn test bắt buộc, bổ sung test ngoài dataset.
- [x] Tạo `.venv` và cài dependency đúng phiên bản trong requirements.
- [x] `pip check` không có dependency lỗi.
- [x] Autograder 27 pass, test cá nhân 37 pass, toàn bộ 84 pass.
- [x] Benchmark có Standard/Stress và đủ sáu chỉ số; hai lần chạy giống nhau từng byte.
- [x] Checksum khớp 39/39 file khóa.
- [x] Lưu log và SHA-256 nguồn/test/dataset đã kiểm chứng.
- [x] Báo cáo mang tên `2A202603640_BuiDangQuang.md`, họ tên Bùi Đăng Quang.
- [x] Báo cáo khai rõ hỗ trợ AI và giới hạn heuristic.
- [x] `.venv`, state runtime, cache và `.env` được Git bỏ qua.
- [ ] Học viên tự đổi tên repo sang `K5-L34-Track3-DAY18-BuiDangQuang-2A202603640-MemorySystems4Agent`, trừ khi coach cho phép tên hiện tại.
- [ ] Học viên tự chốt commit, cập nhật mốc phiên bản và push khi sẵn sàng.
- [ ] Học viên tự nộp link repo lên LMS đúng hạn do coach/LMS thông báo.

Không commit/push tự động theo yêu cầu người dùng. Các bước GitHub/LMS chưa được đánh dấu hoàn thành. Thư mục checkout hiện vẫn giữ tên cũ để không làm gián đoạn workspace đang mở.

Lệnh kiểm tra lại từ root bằng môi trường đã chuẩn bị:

```powershell
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe lab/tools/check_frozen.py
.venv\Scripts\python.exe lab/tools/test_lab.py -q --basetemp .pytest_cache/recheck
.venv\Scripts\python.exe lab/src/benchmark.py
```
