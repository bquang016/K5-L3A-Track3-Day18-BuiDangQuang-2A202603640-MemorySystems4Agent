# Báo cáo cá nhân — Day18 Track3: Memory Systems for AI Agent

## Thông tin và cách tái hiện

- Họ tên: Bùi Đăng Quang
- MSSV: 2A202603640.
- Repo: https://github.com/bquang016/K5-L3B-Track3-Day18-BuiDangQuang-2A202603640-MemorySystems4Agent
- Ngày lập bằng chứng theo phiên làm việc: 02/12/2026, Asia/Saigon.
- HEAD nền: `fab9df1fdb1654067011e421e7fe56078792d5dc`.
- Các thay đổi bài làm chưa commit tại thời điểm kiểm tra. Không thực hiện commit/push theo yêu cầu người dùng. Log ứng với working tree, không phải riêng HEAD nền. SHA-256 từng file nguồn, test và dataset được lưu trong [reproducibility.json](../../lab/results/reproducibility.json). Khi học viên tự commit bài, cần giữ commit nộp và cập nhật tham chiếu phiên bản cho người chấm.

Môi trường kiểm chứng cuối: Windows 11 build 26200, Python 3.13.2 trong `.venv`; pytest 8.4.2, python-dotenv 1.0.1, tabulate 0.9.0, đúng các phiên bản pin trong `lab/config/requirements.txt`. `pip check` trả mã thoát 0 và không phát hiện lỗi dependency. Formatter của bài dùng Python thuần. Phiên bản và mã thoát từng lệnh nằm trong manifest tái hiện.

Khi chuẩn bị một môi trường mới, dùng bộ dependency được cấp, không sửa requirements:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r lab/config/requirements.txt
.venv\Scripts\python.exe lab/tools/check_frozen.py
.venv\Scripts\python.exe lab/tools/test_lab.py -q --basetemp .pytest_cache/reproduce
.venv\Scripts\python.exe lab/src/benchmark.py
```

Các log đính kèm đã được tạo lại bằng `.venv\Scripts\python.exe` sau khi cài đúng dependency. Tham số `--basetemp` đưa thư mục tạm pytest vào workspace do thư mục tạm mặc định trên máy bị chặn quyền. Không sửa fixture hoặc test cố định để xử lý lỗi quyền.

## Thiết kế CP1–CP3

### Ba lớp memory

Baseline trong `agent_baseline.py` giữ toàn bộ user/assistant messages trong RAM của từng cặp `(user_id, thread_id)`. Cùng thread thì trích được fact từ những gì user đã nói; thread mới hoặc instance mới không có lịch sử đó. Baseline không đọc hoặc tạo `User.md`.

Advanced trong `agent_advanced.py` kết hợp ba lớp: recent messages giữ nguyên câu chữ, summary giữ một phần thông tin cũ trong thread, và `User.md` giữ fact qua lần tạo instance mới. Luồng một lượt là trích fact, ghi hồ sơ, append user, đo prompt, tạo response, append assistant, rồi cộng counter. Profile được ưu tiên hơn fact cũ còn ở thread trước sau khi có correction ở thread khác.

Cả hai agent dùng chung `context_facts()` và `render_memory_reply()` trong `memory_store.py`. Vì vậy luật trả lời offline giống nhau; khác biệt chính là nguồn nhớ được cung cấp. Chỉ lời khẳng định của user được dùng để trích fact; câu assistant không tự trở thành thông tin hồ sơ.

### Hồ sơ, correction và bảo vệ dữ liệu

`UserProfileStore` đọc/ghi UTF-8, giữ đúng nội dung khi CRUD, tạo thư mục cha khi ghi. Hồ sơ dùng các dòng `- field: value`. `update_facts()` thay field được cập nhật và giữ các field khác cùng ghi chú Markdown. `edit_text()` chỉ thay lần xuất hiện đầu tiên; không tìm thấy thì trả False.

User ID rỗng hoặc chứa ký tự đường dẫn nguy hiểm bị từ chối. Thư mục user là SHA-256 của ID nguyên bản; hai ID khác chữ hoa/thường vẫn có đường dẫn khác nhau trên Windows. Đường dẫn đã resolve phải ở trong profile root. Đây là cơ chế ánh xạ, không phải mã hóa bảo mật danh tính hay nội dung hồ sơ.

Extraction dùng mẫu câu tiếng Việt, chuẩn hóa NFC, bỏ câu hỏi và yêu cầu recall, xử lý khẳng định mới sau phần phủ định thông tin cũ. Các dạng đi họp/công tác/du lịch hoặc có disclaimer câu đùa không được dùng làm fact tương ứng. Preference style bắt đầu bằng “còn” hoặc “thêm” được bổ sung vào style hiện có; cập nhật style trực tiếp thay thế giá trị cũ. Quy tắc này vẫn có thể hiểu sai các cách diễn đạt ngoài phạm vi hỗ trợ.

Thread nội bộ được đặt theo cặp user/thread qua JSON, tránh ghép chuỗi mơ hồ. Nếu nhiều user dùng cùng nhãn thread công khai, lịch sử vẫn tách biệt; các API counter chỉ nhận thread ID nên trả tổng của các cặp mang nhãn đó. Benchmark tạo nhãn thread duy nhất để mỗi counter chỉ được cộng một lần.

### Compact và estimator

Estimator dùng `(len(text.strip()) + 3) // 4`: rỗng trả 0, có nội dung trả số nguyên dương. Đây là ước lượng ký tự, không phải tokenizer của một provider.

`CompactMemoryManager.append()` đo summary và messages. Khi vượt ngưỡng và có phần cũ để nén, manager giữ đúng `keep_messages` message cuối, chuyển phần còn lại thành summary và tăng counter riêng thread. Ngưỡng không phải trần tuyệt đối: một message dài hoặc recent lớn vẫn có thể vượt ngưỡng.

Summary kế thừa field cũ, áp dụng fact mới, và giữ tối đa sáu excerpt nền đã khử trùng, mỗi excerpt tối đa 140 ký tự. Fact có cấu trúc không bị đẩy ra chỉ vì có thêm excerpt. Summary là phép nén mất thông tin: chi tiết kỹ thuật ở cuối đoạn dài có thể bị cắt, không có bảo đảm giữ mọi ý nghĩa.

## Hai bảng benchmark CP4

Nguồn số liệu: [benchmark.txt](../../lab/results/benchmark.txt). [benchmark-repeat.txt](../../lab/results/benchmark-repeat.txt) là lần chạy thứ hai; hai output giống nhau từng byte.

### Standard: 10 conversation, 101 lượt training, 14 câu recall

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline | 3276 | 14419 | 0.0000 | 0.0000 | 0 | 0 |
| Advanced | 3326 | 21991 | 1.0000 | 5.0000 | 359 | 0 |

### Long-context Stress: 1 conversation, 16 lượt training, 3 câu recall

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline | 2741 | 22609 | 0.0000 | 0.0000 | 0 | 0 |
| Advanced | 2795 | 9739 | 1.0000 | 5.0000 | 316 | 16 |

### Công thức và giao thức

Gọi `n` là số chuỗi kỳ vọng và `k` là số chuỗi tìm thấy sau chuẩn hóa Unicode NFC và casefold:

- Recall một câu: 0 nếu n=0 hoặc k=0; 1 nếu k=n>0; 0.5 nếu 0<k<n. Cột recall là trung bình các câu.
- Quality một câu: `5*k/n` khi n>0, ngược lại 0. Cột quality là trung bình các câu recall. Quality phản ánh tỷ lệ chuỗi xuất hiện; không chấm độ tự nhiên, mâu thuẫn, lập luận hoặc tính đúng ngữ nghĩa.
- Agent tokens only: tổng estimator(user) + estimator(assistant) của từng lượt, gồm recall, không cộng lại lịch sử.
- Prompt tokens processed: cộng prompt của từng lượt trước khi sinh response. Baseline gồm toàn bộ lịch sử và user hiện tại. Advanced gồm profile, summary và recent; message hiện tại đã nằm trong context nên không cộng riêng lần nữa. Không có system prompt bổ sung trong bản offline này.
- Memory growth: tổng byte profile cuối trừ đầu cho mọi user trong suite. Baseline bằng 0. Đây không phải tổng RAM, lịch sử lưu trữ hay dung lượng thư mục runtime.
- Compactions: cộng counter của mọi thread training và recall trong suite.

Runner nạp conversation theo thứ tự. Ngay sau mỗi conversation, từng câu recall được hỏi ở thread mới riêng. `expected_contains` chỉ được đưa vào scorer sau khi nhận response, không vào agent. Cả hai agent nhận cùng message và thứ tự. Hồ sơ được giữ giữa các conversation cùng suite, nhưng mỗi suite và mỗi lần chạy dùng agent mới cùng state tạm riêng.

`TemporaryDirectory` được tạo dưới thư mục state và chỉ dọn thư mục do benchmark vừa tạo. Không xóa hồ sơ runtime sẵn có. Ngưỡng compact mặc định là 600 token ước lượng và giữ bốn message gần nhất.

## Phân tích và test CP5

### Giải thích kết quả

Baseline có recall qua phiên bằng 0 vì mỗi câu recall nằm trong một thread mới; điều này không có nghĩa nó quên trong cùng thread. Test riêng xác nhận Baseline nhớ tên khi hỏi lại ở thread đang dùng.

Advanced đạt recall 1 trên hai dataset được cấp nhờ đọc hồ sơ đã lưu. Test restart tạo instance mới từ cùng state để chứng minh dữ liệu không chỉ nằm trong dict RAM. Điểm quality 5 không chứng minh một LLM thông minh hay toàn bộ response đều đúng ngữ nghĩa.

Ở Standard, Advanced xử lý 21.991 prompt token so với 14.419 của Baseline, tăng khoảng 52,5%. Các thread ngắn chưa kích hoạt compact; việc thêm profile vào mỗi lượt tạo overhead. Advanced đổi lượng prompt cao hơn lấy khả năng nhớ qua phiên.

Ở Stress, Advanced xử lý 9.739 prompt token so với 22.609, giảm khoảng 56,9%, với 16 lần compact. Agent tokens only vẫn gần nhau vì chủ yếu đo độ dài message và response mới; prompt tokens mới phản ánh việc phải đọc lại lịch sử. Tổng prompt thấp hơn không tự chứng minh summary giữ đủ mọi nội dung; vì vậy test còn kiểm tra fact ban đầu và recent messages.

Profile tăng 359 byte ở Standard và 316 byte ở Stress. Hai suite có user và nội dung khác nhau nên không dùng hai con số này để suy ra xu hướng tăng trưởng theo thời gian. Nếu profile giữ fact sai, lỗi sẽ đi qua nhiều phiên; correction và test không lưu câu hỏi giúp giảm rủi ro nhưng không loại bỏ hoàn toàn.

### Bốn test cá nhân bắt buộc

Các test nằm trong `lab/tests/student/test_agents.py`:

1. `test_user_markdown_read_write_edit`: kiểm tra đọc lại từ store mới, sửa đúng một lần, chuỗi không tồn tại và tách user.
2. `test_compact_trigger`: ép nén nhiều lần, kiểm tra recent nguyên vẹn, fact cũ còn trong summary và thread khác có counter riêng.
3. `test_cross_session_recall`: Baseline nhớ cùng thread nhưng quên thread mới; Advanced restart vẫn nhớ; user khác không nhận fact đó.
4. `test_compact_reduces_prompt_load_on_long_thread`: cùng input dài, cả hai còn trả lời được tên, Advanced có compact và tổng prompt thấp hơn.

Test dùng `tmp_path`, config state riêng và `force_offline=True`. Test bổ sung ở `test_memory_store.py`, `test_agent_memory.py`, `test_benchmark.py` dùng tên/địa danh khác dataset, kiểm tra Unicode NFD, correction ở thread khác, cùng nhãn thread giữa user, exact token accounting, replay sạch và memory growth nhiều user.

Kết quả từ log chạy thật, mọi lệnh có mã thoát 0:

| Nhóm | Kết quả | Log |
| --- | --- | --- |
| Autograder | 27 pass | [pytest-core.txt](../../lab/results/pytest-core.txt) |
| Test cá nhân bắt buộc và bổ sung | 37 pass | [pytest-student.txt](../../lab/results/pytest-student.txt) |
| Toàn bộ, gồm 20 kiểm tra hạ tầng | 84 pass | [pytest-all.txt](../../lab/results/pytest-all.txt) |
| Checksum | 39/39 file khóa khớp | [frozen.txt](../../lab/results/frozen.txt) |
| Dependency trong venv | Không có dependency lỗi | [pip-check.txt](../../lab/results/pip-check.txt) |

### Lỗi đã phát hiện và sửa

Một yêu cầu recall không có dấu hỏi, dạng “Nhắc lại giúp tôi tên…”, từng bị extractor hiểu thành tên mới; câu “tôi nuôi con gì” cũng từng ghi đè pet. Sửa bằng cách loại yêu cầu recall ở đầu câu và nhận diện “con gì”. Các case hồi quy trong `test_assertions_corrections_and_noise` kiểm tra cả NFC/NFD; benchmark và toàn bộ test được chạy lại sau sửa.

Một lỗi khác là cập nhật style “còn tự nhiên hơn” xóa preference trước. Sửa bằng quy tắc bổ sung style và khử trùng; `test_additive_style_retains_existing_constraints` xác nhận giữ ràng buộc cũ, không phình file khi lặp lại và vẫn cho phép thay style trực tiếp.

## Bonus và tự đánh giá

Không thực hiện bonus: B1 confidence threshold = 0/3, B2 decay = 0/3, B3 live mode = 0/4. **Bonus: 0/10.** Field config confidence và hook live có sẵn không được tính là tính năng đã làm.

Tự đánh giá tạm thời dựa trên bằng chứng hiện có; không phải điểm do TA xác nhận:

| Mã | Tự đánh giá | Ghi chú |
| --- | --- | --- |
| C1 | 5/5 | Estimator chung, ổn định |
| C2 | 10/10 | CRUD, đường dẫn, Unicode và isolation có test |
| C3 | 14/15 | Giảm prompt, giữ recent/fact; excerpt còn mất chi tiết |
| C4 | 10/10 | Baseline nhớ đúng phạm vi, counter có kiểm tra |
| C5 | 15/15 | Recall qua instance mới và prompt gồm profile/summary/recent |
| C6 | 8/10 | Các ca correction/nhiễu pass; heuristic chưa bao phủ mọi cách nói |
| C7 | 10/10 | Đủ chỉ số và công thức, nêu rõ giới hạn |
| C8 | 10/10 | Giao thức, test spy, state sạch và hai output giống nhau |
| C9 | 5/5 | Cả bốn test bắt buộc có assertion hành vi |
| C10 | 8/10 | Có báo cáo/log; còn chốt commit và tên repo trước nộp |
| Tổng bắt buộc | **95/100** | Đánh giá dự kiến, không suy điểm chỉ từ số test pass |

Việc học viên tự thực hiện trước nộp: sửa tên repo/thư mục từ `L3B` sang mã `L34` theo đề nếu lớp không có ngoại lệ, commit bài và giữ mốc phiên bản, push rồi tự nộp link LMS. Phiên làm việc này chỉ chốt bản local theo yêu cầu không tự commit/push; chưa đổi tên repo hoặc nộp LMS. Không tự nhận đã nộp hoặc đã xác nhận deadline; ngày tổ chức và hạn thực tế theo coach/LMS.

## AI, tài liệu tham khảo và khó khăn

Đã dùng Codex trong cuộc hội thoại để phân tích yêu cầu, hỗ trợ triển khai bốn module bắt buộc, viết test, chạy kiểm tra, chẩn đoán lỗi và hỗ trợ sinh viên tự soạn báo cáo cuối cùng. Đồng thời giải thích các khái niệm cơ bản liên quan đến bài Lab theo dạng dễ hiểu.

Nguồn tham khảo là tài liệu nội bộ: [contracts](../../docs/contracts.md), [student guide](../../docs/student_guide.md), [rubric](../../docs/RUBRIC.md), [submission](../../docs/SUBMISSION.md), scaffold/helper và test cố định được cấp. Không dùng log kiểm chứng mẫu trong docs làm số liệu học viên; không lấy expected vào agent; không dùng API/LLM thật trong phần chạy này.

Khó khăn chính là phân biệt yêu cầu hỏi lại với lời khẳng định, giữ correction mới khi thread cũ vẫn chứa fact cũ, và đo prompt ở đúng thời điểm trước response. Cách kiểm chứng là kết hợp response quan sát được, nội dung profile, snapshot context, phép cộng token từng lượt và replay từ state sạch. Các giới hạn còn lại gồm ngôn ngữ heuristic, summary mất chi tiết và profile không có lịch sử phiên bản. Môi trường kiểm chứng cuối đã được tách vào venv với dependency đúng phiên bản pin.
