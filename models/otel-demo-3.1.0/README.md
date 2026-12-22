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
