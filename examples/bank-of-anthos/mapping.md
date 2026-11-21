# Cấu hình `ciselect` cho Bank of Anthos v0.6.11

Repo: https://github.com/GoogleCloudPlatform/bank-of-anthos, tag `v0.6.11` (commit `710631448d24f612f43885d0ddd0991c90905990`). Cấu hình dựng ngày 2026-11-21 theo `plans/2026-11-21-kiem-chung-ciselect-yc2-yc3-yc4.md`, bước 2–3. Repo chưa có nhãn nên chỉ chạy được các mode luật `b0p`, `b1`, `b1h`, `b2`.

## Tệp

| Tệp | Nội dung |
|---|---|
| `.ciselect.yml` | Cấu hình mẫu: 9 workload (tiền tố thư mục), đuôi mã nguồn `.py .java .html .js .css .sql .sh`, 5 spec Cypress kèm ánh xạ spec → service (`tests.touches`), đồ thị đọc từ `kubernetes-manifests/` (`graph`), `b2` với k = 1 và undirected, mode mặc định `b2` |

Mọi tệp ngoài 9 thư mục workload đều về B0: `kubernetes-manifests/` (ConfigMap dùng chung), `src/*/components/`, `src/components/`, `src/ledgermonolith/`, `pom.xml`, `skaffold*.yaml`, `.github/`. Biến thể "mã nguồn" còn đưa về B0 các tệp cấu hình build và triển khai nằm trong thư mục workload: `.yaml`, `pom.xml`, `.toml`, `uv.lock`, `.properties`, `.conf`, `Dockerfile`.

## Ánh xạ spec → service

Luật: một spec chạm service S khi spec gọi một route của frontend, hoặc bị redirect tới route đó, và handler của route gọi S qua một `*_URI`. DB không đưa vào ánh xạ, vì chỉ được chạm qua service khác. Đồ thị của B2 lo phần này.

Route và lời gọi (đọc ở `src/frontend/frontend.py` của v0.6.11):
- `/` (`root`, dòng 86): chưa đăng nhập thì `login_page()`, render trang, không gọi service nào.
- `/home` (dòng 96): gọi `BALANCES_URI`, `HISTORY_URI`, `CONTACTS_URI` (dòng 118–130), tức balancereader, transactionhistory, contacts.
- `POST /login` (dòng 431): `_login_helper` gọi `LOGIN_URI` (dòng 445), tức userservice, thành công thì redirect `/home`.
- `POST /signup` (dòng 577): gọi `USERSERVICE_URI` (dòng 587).
- `POST /payment`, `POST /deposit` (dòng 203, 265): `_submit_transaction` gọi `TRANSACTIONS_URI` (dòng 334), tức ledgerwriter. Thêm liên hệ mới thì `_add_contact` gọi `CONTACTS_URI` (dòng 363). Sau đó redirect `/home`.

| Spec | Route spec gọi (`cypress/integration/*.js`, `support/commands.js`) | Service |
|---|---|---|
| `home_page_spec.js` | `cy.visit('/')` khi chưa đăng nhập | frontend |
| `login_spec.js` | `/login`, `cy.login` (`POST /login`), redirect `/home` | frontend, userservice, balancereader, transactionhistory, contacts |
| `create_spec.js` | `/signup`, `cy.createAccount` (`POST /signup`), redirect `/home` | frontend, userservice, balancereader, transactionhistory, contacts |
| `deposit_spec.js` | `cy.loginRequest`, `/home`, `cy.deposit`, `cy.depositToNewAccount` (`POST /deposit`) | như trên, thêm ledgerwriter |
| `transfer_spec.js` | `cy.loginRequest`, `/home`, `cy.deposit`, `cy.transfer`, `cy.transferToNewContact` (`POST /payment`) | như trên, thêm ledgerwriter |

Hệ quả biết trước:
- B1 với thay đổi ở accounts-db, ledger-db, loadgenerator không chọn spec nào, tức bỏ e2e.
- B2 (k = 1, undirected): frontend kề cả 5 service API và loadgenerator, nên thay đổi ở mọi service API sẽ chọn cả 5 spec.

## Đồ thị

`k8s_edges` đọc biến env của container trong Deployment, StatefulSet, gồm `value` viết thẳng và ConfigMap nạp qua `envFrom`. Ở v0.6.11 luật cho 15 cạnh. Đọc code thì 12 cạnh có thật. Ba cạnh thừa là ledgerwriter → transactionhistory, contacts, userservice: ledgerwriter nạp cả ConfigMap `service-api-config`, nhưng code chỉ đọc `BALANCES_API_ADDR`. Cạnh thừa làm B2 chọn nhiều hơn, không làm sót.
