# Bằng chứng chạy bài — Day18 Track3

Kết quả chạy phần offline ngày 02/12/2026 theo phiên làm việc:

- `pytest-core.txt`: 27 autograder pass.
- `pytest-student.txt`: 37 test cá nhân pass.
- `pytest-all.txt`: 84 test pass, gồm 20 kiểm tra hạ tầng.
- `benchmark.txt`, `benchmark-repeat.txt`: hai lần Standard/Stress, output giống nhau từng byte.
- `frozen.txt`: 39/39 file khóa khớp.
- `pip-check.txt`: venv không có dependency lỗi; pytest 8.4.2, python-dotenv 1.0.1, tabulate 0.9.0 đúng requirements.
- `reproducibility.json`: lệnh, mã thoát, môi trường venv, HEAD nền và SHA-256 source/test/dataset đã chạy. Bài làm chưa commit khi tạo log; không đồng nhất HEAD nền với nội dung working tree. Không commit/push theo yêu cầu người dùng.
- `submission-checklist.md`: các bước kiểm chứng local đã xong và bước học viên tự thực hiện khi nộp.

Log được ghi trực tiếp từ stdout/stderr Python; xem [báo cáo cá nhân](../../report/individual/2A202603640_BuiDangQuang.md) để biết công thức, phân tích và giới hạn. README này không thay thế log chạy thật.

Không sửa tay log, commit API key, hồ sơ người dùng thật hoặc môi trường ảo. Kết quả của phần live nếu có phải tách riêng, loại secret và ghi rõ môi trường/commit.
