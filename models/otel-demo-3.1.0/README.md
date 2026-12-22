# Hai mô hình học máy của luận văn, OpenTelemetry Demo 3.1.0

Gói `ciselect` không dùng các tệp này. Gói chỉ có bốn mode luật. Thư mục này lưu lại hai mô hình mà công cụ trong luận văn dùng cho mode `lr` và `lgbm`, để tham khảo.

| Tệp | Nội dung |
|---|---|
| `model_lgbm.txt` | Mô hình LightGBM, dạng văn bản của booster. Nạp bằng `lightgbm.Booster(model_file=...)` |
| `lr.pkl` | Mô hình Logistic Regression của scikit-learn, lưu bằng pickle |
| `threshold.json` | Ngưỡng t95, t99, r* của từng mô hình, kèm recall out-of-fold tại ngưỡng đó |
| `features.json` | Danh sách đặc trưng và phiên bản lightgbm, scikit-learn, numpy lúc huấn luyện |
| `params.json` | Cấu hình đã chọn và seed |

Hai mô hình được huấn luyện trên 353 mutant có nhãn của OpenTelemetry Demo 3.1.0, seed 0. Chúng chỉ áp được cho đúng repo đó. Số hiệu năng báo trong luận văn lấy từ phần đánh giá, không lấy từ hai mô hình này.

`lr.pkl` là pickle. Chỉ nạp khi tin nguồn của tệp, và dùng đúng phiên bản thư viện ghi trong `features.json`.

## Bộ dữ liệu

Không có bộ dữ liệu công khai về lỗi thật của OpenTelemetry Demo kèm kết quả từng test e2e, nên luận văn tự sinh dữ liệu bằng mutation.

- **Hệ đích:** OpenTelemetry Demo, tag 3.1.0, commit `dedc017`, chạy cấu hình minimal bằng Docker Compose.
- **Bộ test:** 55 test telemetry của chính repo trong `test/telemetry/`: 41 test kiểm traces, metrics, logs của từng service, 13 test kiểm cạnh gọi giữa hai service, 1 test kiểm collector.
- **Sinh mutant:** 380 patch, mỗi patch sửa một chỗ trong một service, seed 0. Có bốn loại, tỉ lệ đặt trước là 20/30/30/20 %:

| Loại | Thay đổi | Số mutant dùng được | Có ít nhất một test trượt |
|---|---|---|---|
| M0 | thêm chữ vào cuối một dòng comment, không đổi hành vi | 76 | 0 |
| M1 | đổi hợp đồng giao tiếp: số field proto, kèm stub sinh lại, hoặc khoá JSON | 87 | 37 |
| M2 | đảo điều kiện của một câu `if` | 114 | 50 |
| M3 | sửa biến môi trường địa chỉ trong `compose.yaml`: sai host hoặc sai cổng | 76 | 57 |
| Tổng | | 353 | 144 |

- **Lọc:** 27 mutant build lỗi bị loại, còn 353 mutant thuộc 14 service. Checkout có nhiều mutant nhất (69), image-provider ít nhất (1).
- **Gán nhãn:** mỗi mutant được build, dựng cả hệ, chờ khởi động rồi chạy đủ 55 test. Nhãn của cặp (mutant, test) là 1 nếu test trượt, 0 nếu đạt. Tổng cộng 19 415 cặp, 1 287 cặp nhãn 1, tức khoảng 6,6 %. Lớp dương hiếm, nên recall được đo theo mutant chứ không theo cặp.
- **Thời lượng test** lấy trung vị trên 20 lần chạy bản sạch chưa đột biến. Thời gian build lấy trung vị các lần build không cache.

Dữ liệu được sinh một lần theo kế hoạch tiền đăng ký, không sinh lại sau khi xem kết quả.

## Kịch bản huấn luyện và đánh giá

Có hai kịch bản tách biệt. Đừng lẫn số của chúng.

**Kịch bản 1, đánh giá cho luận văn.** Mục đích là đo hiệu năng.
- Chia 353 mutant thành 5 phần theo mutant, phân tầng theo (loại, có test trượt). Lặp với 5 seed.
- Trong mỗi phần huấn luyện: chọn cấu hình bằng kiểm định chéo 4 phần bên trong, đặt ngưỡng trên điểm out-of-fold của bước đó, fit, rồi chấm phần kiểm tra chưa từng thấy.
- `fail_rate` chỉ tính từ phần huấn luyện.
- Báo recall theo mutant và tỉ lệ tiết kiệm chi phí so với B0′, tức build service bị sửa và chạy đủ 55 test. Có kiểm định thống kê giữa các chiến lược.
- Kịch bản phụ: bỏ lần lượt từng service ra làm phần kiểm tra, để xem mô hình có tổng quát sang service chưa thấy không.

**Kịch bản 2, tạo hai tệp trong thư mục này.** Mục đích là có mô hình dùng trong công cụ. Các bước đã mô tả ở mục Huấn luyện bên trên: chọn cấu hình bằng kiểm định chéo 4 phần trên cả 353 mutant, đặt ngưỡng bằng kiểm định chéo 5 phần, rồi fit trên toàn bộ. Kịch bản này không cho số hiệu năng nào.

## Bài toán mà hai mô hình giải

Mỗi hàng dữ liệu là một cặp (thay đổi, test). Mô hình cho điểm xác suất test đó trượt khi chạy trên thay đổi đó. Test có điểm ≥ ngưỡng τ trong `threshold.json` được chọn. Không test nào vượt ngưỡng thì bỏ e2e. Bước build không do mô hình quyết định: luôn build đúng service bị sửa.

## Đặc trưng đầu vào

Mỗi cặp (thay đổi, test) có 32 đặc trưng, đúng thứ tự trong `features.json`. Mọi đặc trưng đều biết được trước khi chạy test.

| Nhóm | Đặc trưng | Ý nghĩa |
|---|---|---|
| Service bị sửa | `svc_ad` … `svc_shipping` | Mã hoá one-hot 14 service |
| Loại thay đổi | `kind_proto`, `kind_config`, `kind_code` | Diff có sửa proto, cấu hình hay mã nguồn |
| Cỡ thay đổi | `n_files`, `n_lines` | Số tệp và số dòng, không tính stub sinh tự động |
| Khoảng cách trên đồ thị gọi | `dist_up`, `dist_down`, `dist_undir` | Số bước ngắn nhất từ service bị sửa tới service mà test chạm: ngược chiều gọi, xuôi chiều gọi, vô hướng. Không nối thì mã hoá là 99 |
| Test chạm service bị sửa | `touches` | 1 nếu test chạm đúng service bị sửa |
| Loại test | `tkind_service`, `tkind_edge`, `tkind_collector` | Test một service, test một cạnh gọi, hay test collector |
| Tín hiệu test kiểm | `sig_traces`, `sig_metrics`, `sig_logs`, `sig_none` | Test đọc traces, metrics, logs hay không đọc tín hiệu nào |
| Lịch sử | `fail_rate` | Tỉ lệ test này trượt khi service đó bị sửa trong dữ liệu huấn luyện, làm trơn Laplace. Với hàng huấn luyện, tỉ lệ tính out-of-fold để không rò nhãn |
| Chi phí | `dur` | Thời lượng chạy test, trung vị trên bản sạch |

## Kiến trúc

**Logistic Regression** (`lr.pkl`): pipeline scikit-learn gồm `StandardScaler` rồi `LogisticRegression`. Cấu hình: C = 0,001, `class_weight="balanced"`, `max_iter=2000`. Đây là mô hình tuyến tính: điểm là hàm sigmoid của tổng có trọng số các đặc trưng đã chuẩn hoá.

**LightGBM** (`model_lgbm.txt`): `LGBMClassifier`, tức tập cây quyết định tăng cường theo gradient. Cấu hình: 300 cây, tối đa 31 lá mỗi cây, tốc độ học 0,1, ít nhất 20 mẫu mỗi lá, không đặt trọng số lớp. Chạy ở chế độ tất định với `random_state=0`, `deterministic=True`, `force_row_wise=True`.

## Huấn luyện

1. **Dữ liệu.** 353 mutant có nhãn của OpenTelemetry Demo 3.1.0, thuộc bốn loại: thêm comment, đổi hợp đồng giao tiếp, đảo điều kiện, sửa biến môi trường. Mỗi mutant được chạy với đủ 55 test e2e. Mỗi cặp (mutant, test) có nhãn 1 nếu test trượt, 0 nếu đạt.
2. **Chọn cấu hình.** Script thử 12 cấu hình cho Logistic Regression: 6 giá trị C × có hoặc không cân bằng lớp. Với LightGBM, script thử 32 tổ hợp: số lá {15, 31}, tốc độ học {0,05; 0,1}, số cây {100, 300}, số mẫu tối thiểu ở lá {10, 20}, có hoặc không cân bằng lớp. Mỗi cấu hình được chấm bằng kiểm định chéo 4 phần trên toàn bộ mutant, chia theo mutant và phân tầng theo (loại mutant, có test trượt hay không). Cấu hình đạt recall theo mutant ≥ 0,95 và tiết kiệm nhiều nhất thì được chọn.
3. **Đặt ngưỡng.** Với cấu hình đã chọn, script chạy kiểm định chéo 5 phần, seed 0, để có điểm out-of-fold. Với mỗi mutant làm trượt ít nhất một test, lấy điểm cao nhất trong các test thật sự trượt. Ngưỡng là giá trị lớn nhất mà vẫn giữ được tỉ lệ mục tiêu số mutant có điểm đó ≥ ngưỡng: 0,95 với t95, 0,99 với t99. r* lấy theo quy tắc chọn chế độ mặc định của luận văn.
4. **Mô hình cuối.** Fit lại trên toàn bộ 353 mutant với cấu hình đã chọn, rồi lưu thành hai tệp trong thư mục này.

Ngưỡng và recall out-of-fold đọc trong `threshold.json`:

| Mô hình | Ngưỡng t95 | Recall OOF | Ngưỡng t99 | Recall OOF |
|---|---|---|---|---|
| Logistic Regression | 0,4132 | 0,958 | 0,2802 | 0,993 |
| LightGBM | 0,0328 | 0,951 | 0,0010 | 0,993 |

Recall ở đây đo trên chính dữ liệu dùng để đặt ngưỡng, nên không phải số hiệu năng. Số hiệu năng của luận văn lấy từ phép đánh giá riêng, lặp 5 seed.

Mã huấn luyện là `tool/train_release.py` của repo luận văn. Mã tính đặc trưng là `experiments/ts02/selection/features.py`. Hai mã này không có trong gói.
