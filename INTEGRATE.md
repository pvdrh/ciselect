# Tích hợp ciselect vào một repo microservice

Tệp này viết cho agent lập trình được giao nối `ciselect` vào CI của một repo. Người cũng theo được. Tệp tự đủ nghĩa, không cần đọc thêm tài liệu nào khác của `ciselect`. Nội dung ứng với `ciselect` v1.0.0.

`ciselect` đọc diff giữa hai commit và trả về ba quyết định: build lại service nào, có chạy e2e không, chạy test e2e nào. Nó không build và không chạy test. Bạn cần làm ba việc. Viết `.ciselect.yml`. Chứng minh từng dòng ánh xạ test → service bằng `tệp:dòng`. Nối kết quả vào CI có sẵn của repo.

Tệp gồm bốn phần: bất biến, quy trình, trường hợp chưa hỗ trợ sẵn, và kiểm chứng trước khi giao.

## Phần 1. Bất biến

Không vi phạm các điều sau, kể cả khi vi phạm giúp CI xanh nhanh hơn.

- Không làm quyết định của CI yếu đi. Không thêm `|| true`, không đặt `continue-on-error` hay `allow_failure` cho bước chạy `ciselect`. Lỗi của `ciselect` phải làm pipeline đỏ.
- Trên GitHub, giữ job `gate` và nói với user đặt required check trên job này.
- Không gọi LLM trong CI. CI chỉ chạy `ciselect`, và `ciselect` cho kết quả tất định.
- Mỗi dòng trong `tests.touches` có bằng chứng `tệp:dòng`. Chưa chắc thì bỏ cả test đó khỏi `touches`.
- Không sửa code ứng dụng. Không sửa, không tắt test có sẵn. Chỉ thêm `.ciselect.yml`, `CISELECT_EVIDENCE.md` và sửa tệp CI.
- Giữ checkout đủ lịch sử: `fetch-depth: 0` trên GitHub, `GIT_DEPTH: "0"` trên GitLab.
- Truyền output của `ciselect` vào shell qua biến môi trường. Trên GitHub không viết `${{ ... }}` thẳng trong `run:`, vì tên test đến từ cây của PR.

## Phần 2. Quy trình

### Bước 1. Khảo sát repo

Trả lời các câu sau trước khi viết cấu hình:

- Mỗi service nằm ở thư mục nào? Thư mục đó có chứa code và `Dockerfile` của service không?
- Repo mô tả cách chạy hệ thống bằng gì: tệp compose, manifest k8s, Helm chart hay kustomize?
- Test e2e nằm ở đâu, chạy bằng runner nào, lệnh chạy ở thư mục nào? Runner có nhận danh sách test để chạy một phần không?
- CI hiện tại build service và chạy e2e ở job nào, bằng lệnh gì?
- Thư mục nào dùng chung giữa nhiều service, như thư viện, hợp đồng proto hay script build?

Ghi câu trả lời vào `CISELECT_EVIDENCE.md`, mục "Khảo sát". Repo không khớp với giả định "mỗi service một thư mục" thì đọc Phần 3 trước khi đi tiếp.

### Bước 2. Cài và chạy `init`

Cần Python 3.10 trở lên. Phụ thuộc duy nhất là PyYAML.

```sh
pip install git+https://github.com/pvdrh/ciselect@v1.0.0
ciselect init > .ciselect.yml
```

Windows PowerShell 5.1 ghi tệp bằng UTF-16 khi dùng `>`, và `ciselect` không đọc được tệp đó. Hãy chạy lệnh trong bash, hoặc dùng hai dòng sau trong PowerShell:

```powershell
[Console]::OutputEncoding = [Text.Encoding]::UTF8
ciselect init | Out-File -Encoding utf8 .ciselect.yml
```

`init` in nháp ra stdout và không ghi tệp nào. Nó tìm service theo thứ tự sau.

1. Tệp compose ở gốc repo, tên `compose.yaml`, `compose.yml`, `docker-compose.yaml` hoặc `docker-compose.yml`. Mỗi service có `build:` thành một service, tiền tố là `build.context`. Context là gốc repo thì lấy thư mục chứa `build.dockerfile`. Đồ thị đặt là `compose`, kèm `env_file: .env` nếu có tệp đó. Không service nào có `build:` thì bỏ qua compose.
2. Manifest k8s. `init` lấy thư mục chứa nhiều Deployment và StatefulSet nhất. Tên workload thành tên service. Tiền tố là thư mục cùng tên nằm nông nhất. Không đoán được thì để danh sách rỗng `[]`.
3. Các thư mục có `Dockerfile`. Khi đó mode là `b1` và không có đồ thị.

Nháp luôn cần rà lại:

- Tiền tố rỗng `[]` phải điền tay.
- Tiền tố có thể sâu hơn thư mục service, khi `Dockerfile` nằm sâu bên trong. Tệp ở thư mục cha, như tệp dự án hay cấu hình build, khi đó rơi ra ngoài phạm vi và về B0. Như vậy an toàn nhưng tốn. Nâng tiền tố lên thư mục gốc của service nếu mọi tệp trong đó thuộc service này.
- Có thể có service thừa, ví dụ thư mục công cụ hay trang tài liệu có `Dockerfile`. Với `b1` và `b2`, thay đổi trong thư mục của một service chỉ chọn test có `touches` chứa service đó. Vì vậy mọi service trong `services` đều phải được xét ở bước 4. Không chắc một thư mục có phải service hay không thì để nó ngoài `services`. Thay đổi ở đó sẽ về B0.
- `tests: {}` là chỗ trống, điền ở bước 4.

### Bước 3. Hoàn thiện phạm vi

Bảng khoá của `.ciselect.yml`. Khoá lạ là lỗi.

| Khoá | Bắt buộc | Kiểu, mặc định | Ý nghĩa |
|---|---|---|---|
| `version` | có | `1` | |
| `mode` | có | `b0p`, `b1`, `b1h` hoặc `b2` | xem bảng mode bên dưới |
| `services` | có | tên → tiền tố, hoặc tên → danh sách tiền tố | Không được rỗng. Tiền tố kết thúc bằng `/`, không trùng nhau. Tệp thuộc service có tiền tố dài nhất khớp |
| `source_suffixes` | không | danh sách đuôi | Có khoá này thì chỉ tệp có đuôi trong danh sách mới được quy về service qua tiền tố. Tệp khác về B0 |
| `docs` | không | danh sách mẫu, mặc định `["*.md"]` | Tệp tài liệu. Khớp bằng `fnmatchcase` trên đường dẫn đầy đủ, phân biệt hoa thường, `*` khớp cả `/` |
| `files` | không | đường dẫn → tên service, hoặc `{service, generated}` | Tệp chính xác, xét trước tiền tố. `generated: true` đánh dấu mã sinh |
| `contracts` | không | danh sách đường dẫn | Hợp đồng dùng chung như proto hay OpenAPI. Chỉ tự quyết được khi diff có mã sinh của đúng một service đi kèm và không chạm service khác |
| `compose_env` | không | đường dẫn tệp compose | Sửa dòng trong khối `environment` của một service thì quy về service đó. Sửa dòng khác thì về B0 |
| `max_lines` | không | số nguyên | Diff lớn hơn thì về B0 |
| `tests.root` | không | thư mục kết thúc bằng `/`, mặc định gốc repo | ID của test tính từ đây |
| `tests.glob` | một trong hai | mẫu hoặc danh sách mẫu, tính từ `root` | Test là tệp |
| `tests.list` | một trong hai | danh sách ID | Test không phải tệp |
| `tests.touches` | không | ID → danh sách service, hoặc `"*"` | Test chưa khai ở đây được coi là `"*"`, tức chạm mọi service |
| `graph` | khi `mode: b2` | đúng một trong `k8s`, `compose`, `render`, `edges` | Đồ thị gọi giữa service. `compose` có thể kèm `env_file` |
| `b2.k` | không | số nguyên, mặc định `1` | Số bước trên đồ thị. `null` là không giới hạn |
| `b2.direction` | không | `undirected` (mặc định) hoặc `callers` | `callers` chỉ lấy service gọi tới service bị sửa |

Bốn mode:

| Mode | Khi thay đổi nằm gọn trong một service |
|---|---|
| `b0p` | build service đó, chạy mọi test |
| `b1` | build service đó, chạy test có `touches` chứa service đó |
| `b1h` | như `b1`, nhưng diff chỉ đổi comment thì bỏ e2e |
| `b2` | như `b1`, cộng thêm các service kề trên đồ thị trong `b2.k` bước |

Thay đổi không nằm gọn trong một service thì mọi mode đều về B0: build mọi service, chạy mọi test. Giữ mode mà `init` chọn, trừ khi có lý do ghi được thành lời.

Thư mục dùng chung giữa nhiều service thì để ngoài mọi tiền tố. Đừng gán nó cho một service. Thay đổi ở đó sẽ về B0, và đó là kết quả đúng.

Thư mục test e2e cũng thường nằm ngoài mọi service. Khi đó PR sửa test về B0.

Bốn nguồn đồ thị, luôn đọc ở commit base:

- `k8s: <thư mục>` đọc tệp `.yaml`, `.yml` nằm trực tiếp trong thư mục, không đọc thư mục con. Có cạnh s → t khi một biến env của Deployment hay StatefulSet s, viết thẳng hay nạp từ ConfigMap qua `envFrom`, có host là tên workload t.
- `compose: <tệp>` đọc service có `build:`. Có cạnh khi một biến trong `environment` có host là service khác. Dạng danh sách `- KEY=giá trị` và dạng mapping `KEY: giá trị` đều được đọc.
- `render: "<lệnh>"` chạy lệnh qua shell trong worktree tạm của commit base, rồi đọc stdout như YAML k8s. Dùng cho `helm template ...` hay `kustomize build ...`.
- `edges: [[a, b], ...]` khai tay, `a` gọi `b`. Mỗi cạnh cần bằng chứng như `touches`.

Tên nút phải trùng tên service. Với `mode: b2`, mỗi service phải có ít nhất một cạnh, nếu không `check` báo lỗi. Service thật sự không gọi ai và không ai gọi thì không thoả được điều này. Khi đó dùng `mode: b1` và báo user, đừng thêm cạnh không có thật.

Lệnh sau in đồ thị mà `ciselect` thật sự đọc được. Thay khối trong ngoặc nhọn bằng khối `graph` của bạn:

```sh
python -c "from ciselect.graph import edges_at; print(sorted(edges_at('.', 'HEAD', {'compose': 'docker-compose.yml'})))"
```

Mỗi cặp `(a, b)` nghĩa là `a` gọi `b`. Đối chiếu với code. Thiếu cạnh giữa hai service gọi nhau thì `b2` có thể bỏ sót. Cạnh thừa chỉ làm chọn nhiều hơn. Nguồn đã chọn thiếu cạnh mà không sửa được thì chuyển hẳn sang `edges`, vì `graph` chỉ nhận một nguồn.

### Bước 4. Lập `touches`

#### Luật

Một test chạm service S khi chạy test đó làm code của S chạy theo một trong hai đường:

1. Test gọi thẳng vào S. Ví dụ test mở một trang hay gửi request tới URL do S phục vụ. Test bị redirect tới route nào thì handler của route đó cũng được xét.
2. Handler mà test gọi vào ở đường 1 gọi ra S. Lời gọi đi qua một biến địa chỉ như `*_URL`, `*_URI`, `*_ADDR`, `*_HOST`, hoặc qua một client sinh từ hợp đồng.

Cách tính các dạng lời gọi khác:

- Host hay đường dẫn viết thẳng trong code: tính, như biến địa chỉ.
- Tên trong service discovery hay DNS trùng tên một service: tính.
- Trang web có JS chạy trên trình duyệt gọi backend qua proxy hay qua đường dẫn cùng origin: service nhận request được tính. Thành phần trung gian chỉ được tính khi chính nó nằm trong `services` và request đi qua nó.
- Message bus: service tiêu thụ thông điệp được tính khi test chờ hay kiểm tác động của nó. Service phát thông điệp thì xét theo hai đường ở trên.
- Không chắc một service có bị chạm hay không: bỏ cả test khỏi `touches`. Test đó khi ấy được coi là `"*"`.

Không đưa vào `touches`:

- Thành phần chỉ lưu trữ hay chuyển tin, như cơ sở dữ liệu, cache hay broker của hàng đợi. Luật này áp dụng dù thành phần đó có nằm trong `services` hay không.
- Lời gọi tiếp theo từ service ở đường 2 sang service khác.

Với `mode: b2`, đồ thị gọi nối các service này với service trong `touches`, trong phạm vi `b2.k` bước. Với `b1` hay `b1h`, thay đổi ở các service đó chỉ chọn những test được coi là `"*"`. Repo dùng `b1` thì ghi rõ hệ quả này vào `CISELECT_EVIDENCE.md`.

Test thật sự đi qua mọi service thì khai `"*"`, kèm bằng chứng.

#### Cách lần

1. Mở tệp test. Ghi mọi URL, route và request mà test gọi, kể cả trong hàm trợ giúp dùng chung, fixture hay page object. Ghi `tệp:dòng` cho từng chỗ.
2. Tìm service nhận request đó, tức nơi định nghĩa route trong code. Request có thể đi qua một thành phần trung gian định tuyến theo host hay đường dẫn. Khi đó service đích tính là bị gọi thẳng, và dòng của luật định tuyến là bằng chứng. Thành phần trung gian chỉ được tính khi chính nó nằm trong `services`.
3. Trong handler của route, tìm lời gọi ra ngoài. Theo biến địa chỉ tới nơi nó được gán giá trị, như tệp compose, manifest, ConfigMap hay `.env`. Host trong giá trị là tên service.
4. Dừng ở đó. Không lần tiếp từ service bị gọi.

#### Ví dụ trên một repo đồ chơi

Repo `clinic` dưới đây là ví dụ dựng ra để minh hoạ luật. Nó không phải repo có thật. Đây là hệ đặt lịch khám, test e2e viết bằng Playwright.

```
clinic/
  docker-compose.yml
  playwright.config.ts
  services/portal/        Node, phục vụ trang web cho bệnh nhân
  services/booking-api/   Go, quản lý lịch khám, lưu vào Postgres
  services/notify-api/    Python, gửi email nhắc lịch
  tests/e2e/home.spec.ts
  tests/e2e/booking.spec.ts
  tests/e2e/reminder.spec.ts
  tests/e2e/staff.spec.ts
  tests/e2e/helpers/seed.ts
```

Tệp `docker-compose.yml`, kèm số dòng:

```
 1  services:
 2    portal:
 3      build: ./services/portal
 4      environment:
 5        - BOOKING_API_URL=http://booking-api:8080
 6    booking-api:
 7      build: ./services/booking-api
 8      environment:
 9        - DATABASE_URL=postgres://db:5432/clinic
10        - NOTIFY_API_ADDR=notify-api:9000
11    notify-api:
12      build: ./services/notify-api
13    db:
14      image: postgres:16
```

Lần test `booking.spec.ts`:

1. Điểm vào. `tests/e2e/booking.spec.ts:6` gọi `page.goto('/appointments/new')`. Dòng 11 bấm nút gửi `POST /appointments`. Hai route này định nghĩa ở `services/portal/src/routes/appointments.ts:18` và `:42`. Vậy test chạm portal.
2. Lời gọi ra ngoài. Handler ở `appointments.ts:20` và `:44` gọi `bookingClient`. `services/portal/src/clients/booking.ts:4` lấy địa chỉ từ `process.env.BOOKING_API_URL`. Dòng 5 của compose gán `http://booking-api:8080`. Host là `booking-api`, nên test chạm booking-api.
3. Dừng. booking-api ghi Postgres qua `DATABASE_URL` (`services/booking-api/main.go:27`, compose dòng 9). Postgres chỉ lưu trữ, không đưa vào. booking-api cũng gọi notify-api qua `NOTIFY_API_ADDR` (`services/booking-api/handlers/create.go:58`, compose dòng 10). Đó là lời gọi tiếp theo, không đưa vào. Với `b2`, đồ thị compose có cạnh booking-api → notify-api và lo phần này.

Ba test còn lại lần tương tự. Bảng bằng chứng của repo đồ chơi:

| Test | Service | Bằng chứng (tệp:dòng) | Chắc chắn? |
|---|---|---|---|
| `tests/e2e/home.spec.ts` | portal | `tests/e2e/home.spec.ts:3` gọi `page.goto('/')`. Route ở `services/portal/src/routes/home.ts:7` chỉ render, không gọi ra ngoài | có |
| `tests/e2e/booking.spec.ts` | portal | `tests/e2e/booking.spec.ts:6` mở `/appointments/new`, dòng 11 gửi `POST /appointments`. Route ở `services/portal/src/routes/appointments.ts:18`, `:42` | có |
| `tests/e2e/booking.spec.ts` | booking-api | `services/portal/src/routes/appointments.ts:20`, `:44` gọi `bookingClient`. `services/portal/src/clients/booking.ts:4` đọc `BOOKING_API_URL`. `docker-compose.yml:5` có host `booking-api` | có |
| `tests/e2e/reminder.spec.ts` | notify-api | `tests/e2e/reminder.spec.ts:5` gọi `request.get('http://notify-api:9000/reminders/preview')`. Host viết thẳng trong test | có |
| `tests/e2e/staff.spec.ts` | chưa rõ | `tests/e2e/staff.spec.ts:8` gọi `seedStaff()`. Hàm ở `tests/e2e/helpers/seed.ts:15` đọc URL từ secret `STAFF_SEED_URL` của CI. Repo không có giá trị này | không |

`staff.spec.ts` có một ô "không", nên cả test bị bỏ khỏi `touches`. Đừng chỉ bỏ riêng service chưa chắc. Khai thiếu service là lỗi mà `ciselect` không tự che được. Test vắng mặt trong `touches` được coi là `"*"` và chạy với mọi thay đổi.

Cấu hình rút ra:

```yaml
version: 1
mode: b2
services:
  portal: services/portal/
  booking-api: services/booking-api/
  notify-api: services/notify-api/
graph:
  compose: docker-compose.yml
tests:
  glob: "tests/e2e/*.spec.ts"
  touches:
    tests/e2e/home.spec.ts: [portal]
    tests/e2e/booking.spec.ts: [portal, booking-api]
    tests/e2e/reminder.spec.ts: [notify-api]
    # tests/e2e/staff.spec.ts chưa chắc, không khai, nên được coi là "*"
```

Ở đây không đặt `tests.root`, nên ID tính từ gốc repo. Playwright cũng chạy từ gốc repo, nên ID truyền thẳng được cho runner. Hãy chọn `root` theo cách đó cho runner của repo. Runner nhận danh sách cách nhau bằng dấu cách, như Playwright, thì dùng output `tests_list` thay cho `tests_csv`.

Test không định danh bằng tệp, ví dụ một tệp chứa nhiều test mà runner chọn theo tên, thì dùng `tests.list` với ID mà runner nhận. ID không được chứa dấu cách hay dấu phẩy.

#### Bảng bằng chứng

Ghi vào `CISELECT_EVIDENCE.md`, mỗi cặp test và service một dòng:

```markdown
| Test | Service | Bằng chứng (tệp:dòng) | Chắc chắn? |
|---|---|---|---|
```

Cột "Chắc chắn?" chỉ nhận "có" hoặc "không". Thêm hai mục ngay sau bảng. Mục "Không đưa vào" liệt kê DB và lời gọi tiếp theo đã gặp, kèm dòng. Mục "Điều chưa chắc" liệt kê từng test bị bỏ và lý do.

### Bước 5. Chạy `check` tới khi hết lỗi

```sh
ciselect check --config-file .ciselect.yml
```

`check` so cấu hình với cây đã commit ở `HEAD`. Mã 0 là không còn lỗi. Mã 1 là có lỗi, mỗi lỗi in một dòng `lỗi: ...`. Mã 2 là chính tệp cấu hình không đọc được, ví dụ sai YAML, có khoá lạ hay nhắc service không có.

Cảnh báo không làm đổi mã thoát, nhưng mỗi cảnh báo cần một dòng giải thích trong `CISELECT_EVIDENCE.md`:

- "test chưa khai touches": test đó sẽ chạy với mọi thay đổi. Đúng ý nếu nó nằm trong mục "Điều chưa chắc".
- "service không có test nào, B1 sẽ bỏ e2e": xác nhận rằng không test nào gọi tới service đó.
- "thư mục có Dockerfile chưa thuộc service nào": giải thích vì sao để ngoài, hoặc thêm vào `services`.

### Bước 6. Nối CI

Sửa workflow e2e có sẵn, đừng viết workflow song song chạy lại cùng việc. Giữ nguyên trigger, bước cài đặt, cache và secret mà job build và job e2e đang dùng. Chỉ thêm bước chọn, điều kiện bỏ job, và gate. Job khác như lint hay unit test giữ nguyên.

#### GitHub Actions

Workflow gồm bốn job: `select` → `build` → `e2e` → `gate`. Có hai chỗ ghi `# Thay bằng ...`. Chỗ thứ nhất nằm trong job `build`, điền lệnh build một service của repo, dùng biến `$SERVICE`. Chỗ thứ hai nằm trong job `e2e`, điền lệnh chạy test của repo, dùng biến `$TESTS_CSV`.

```yaml
name: ciselect

on:
  workflow_dispatch:
    inputs:
      base:
        description: commit base để so diff
        required: true
      head:
        description: commit head
        default: HEAD
      mode:
        description: mode của ciselect (để trống thì dùng mode trong cấu hình)
        default: ""
  pull_request:
  merge_group:
    types: [checks_requested]

permissions:
  contents: read

concurrency:
  group: ciselect-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true

jobs:
  select:
    runs-on: ubuntu-latest
    outputs:
      build: ${{ steps.sel.outputs.build }}
      e2e: ${{ steps.sel.outputs.e2e }}
      tests: ${{ steps.sel.outputs.tests }}
      tests_csv: ${{ steps.sel.outputs.tests_csv }}
    steps:
      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262  # v4.4.0
        with:
          fetch-depth: 0
          persist-credentials: false
      - id: sel
        uses: pvdrh/ciselect@v1.0.0
        with:
          base: ${{ inputs.base }}
          head: ${{ inputs.head }}
          mode: ${{ inputs.mode }}

  build:
    needs: select
    if: needs.select.outputs.build != '[]'
    runs-on: ubuntu-latest
    strategy:
      matrix:
        service: ${{ fromJSON(needs.select.outputs.build) }}
    steps:
      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262  # v4.4.0
        with:
          persist-credentials: false
      - env: {SERVICE: "${{ matrix.service }}"}
        run: echo "build $SERVICE"  # Thay bằng lệnh build của repo, ví dụ docker compose build "$SERVICE"

  e2e:
    needs: [select, build]
    if: needs.select.outputs.e2e == 'true'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262  # v4.4.0
        with:
          persist-credentials: false
      - env: {TESTS_CSV: "${{ needs.select.outputs.tests_csv }}"}
        run: echo "test $TESTS_CSV"  # Thay bằng lệnh test của repo, nhận danh sách test từ "$TESTS_CSV"

  gate:
    needs: [select, build, e2e]
    if: always()
    runs-on: ubuntu-latest
    steps:
      - if: contains(needs.*.result, 'failure') || contains(needs.*.result, 'cancelled')
        run: exit 1
```

Action tự tính base và head. Với `pull_request`, HEAD phải là merge commit, như checkout mặc định. Với `merge_group` và `push`, action lấy SHA từ sự kiện. Sự kiện khác cần input `base`. Output gồm `build`, `e2e`, `tests`, `build_list`, `tests_list`, `tests_csv`, `reason`.

Job bị bỏ do `if` vẫn báo Success. Vì vậy required check phải đặt trên `gate`. Agent không đổi được cài đặt branch protection, nên ghi việc này vào mô tả PR cho user.

Nếu job e2e của repo cần image vừa build, nối artifact hay registry như repo đang làm. Service không được build lại thì dùng image phát hành sẵn, xem Phần 3.

#### GitLab CI

```yaml
include:
  - remote: https://raw.githubusercontent.com/pvdrh/ciselect/v1.0.0/ciselect.gitlab-ci.yml

ciselect:
  variables:
    CISELECT_VERSION: v1.0.0

stages: [build, test]

build:
  stage: build
  rules: [{when: on_success}]
  needs: [{job: ciselect, artifacts: true}]
  script:
    - for s in $CISELECT_BUILD_LIST; do echo "build $s"; done  # Thay echo bằng lệnh build của repo

e2e:
  stage: test
  rules: [{when: on_success}]
  needs: [{job: ciselect, artifacts: true}, build]
  script:
    - '[ "$CISELECT_E2E" = true ] || { echo "ciselect: bỏ e2e ($CISELECT_REASON)"; exit 0; }'
    - TESTS=$(paste -sd, ciselect-tests.txt)
    - echo "chạy $TESTS"  # Thay bằng lệnh test của repo, nhận danh sách test từ "$TESTS"
```

Tệp include thêm job `ciselect` ở stage `.pre`. Job ghi dotenv với `CISELECT_BUILD_LIST`, `CISELECT_E2E`, `CISELECT_REASON`. Danh sách test nằm trong artifact `ciselect-tests.txt`, mỗi dòng một test. Biến dotenv không dùng được trong `rules`, nên job phía sau luôn có mặt và tự bỏ trong script. Mỗi job phía sau cần `rules: [{when: on_success}]`, nếu không nó không vào pipeline MR. Biến `CISELECT_VERSION` phải khai trong job `ciselect`, vì biến của job thắng biến khai ở cấp cao nhất. GitLab không cần job gate.

Hệ CI khác xem Phần 3.

### Bước 7. Thử trên 3 commit có thật

Chọn ba commit không phải merge trong lịch sử của repo:

1. Một commit chỉ sửa tài liệu.
2. Một commit chỉ sửa trong thư mục của một service.
3. Một commit chạm tệp ngoài mọi service, ví dụ tệp CI hay tệp build ở gốc repo, hoặc chạm hai service.

Lệnh tìm và xem commit:

```sh
git log --no-merges --format='%h %s' -n 200 -- '*.md'
git log --no-merges --format='%h %s' -n 200 -- <tiền tố của một service>
git show --stat --format='%h %s' <sha>
```

Chạy thử từng commit:

```sh
ciselect select --base <sha>^1 --head <sha> --config-file .ciselect.yml
```

Cần `--config-file`, vì các commit cũ chưa có `.ciselect.yml`. Không có cờ này thì lệnh không tìm thấy cấu hình ở base lẫn head và thoát mã 2. Cờ này đọc tệp trên đĩa và bỏ qua luật đọc cấu hình ở base.

Đồ thị của `b2` và tệp `compose_env` vẫn đọc ở commit base cũ. Danh sách test vẫn lấy từ cây của commit head cũ. Nếu lúc đó thư mục test chưa tồn tại, hay mode là `b2` và thay đổi nằm trong phạm vi mà nguồn đồ thị chưa tồn tại, lệnh thoát mã 2. Thiếu tệp `compose_env` không bao giờ thoát mã 2, lệnh rơi về an toàn. Khi đó chọn commit mới hơn. Nếu buộc phải dùng commit đó thì thêm `--mode b1` và ghi lại.

Đọc kết quả theo `reason`:

| `reason` | Nghĩa | Kết quả |
|---|---|---|
| `ok` | thay đổi nằm gọn trong `service` | build service đó, test theo mode |
| `docs_only` | chỉ sửa tài liệu | không build, không test |
| `file_not_in_scope:<path>` | `<path>` không thuộc service nào | B0 |
| `multi_service` | chạm từ hai service trở lên | B0 |
| `proto_without_stub` | sửa hợp đồng mà thiếu mã sinh | B0 |
| `too_large` | vượt `max_lines` | B0 |
| `no_service` | không quy được về service nào | B0 |
| `no_base` | base toàn số 0, ví dụ push nhánh mới | B0 |
| `base_unreachable` | base không còn trong repo đủ lịch sử, ví dụ sau force-push | B0 |
| `config_new` | base chưa có `.ciselect.yml` | B0 |
| `config_invalid_base` | cấu hình ở base hỏng, ở head hợp lệ | B0 |

Hai `reason` cuối không xuất hiện khi chạy với `--config-file`. PR đầu tiên thêm `ciselect` sẽ ra `config_new`, và đó là hành vi đúng.

Kết quả nào trái kỳ vọng thì sửa cấu hình hoặc giải thích. Không sửa code của repo để kết quả đẹp hơn.

Bảng 3 commit, dùng mẫu sau:

| Commit | Loại | Tệp đổi | `reason` | `build` | `e2e` | Số test | Đúng kỳ vọng? |
|---|---|---|---|---|---|---|---|

Trên repo đồ chơi ở bước 4, ba commit thử cho kết quả sau:

| Commit | Loại | Tệp đổi | `reason` | `build` | `e2e` | Số test | Đúng kỳ vọng? |
|---|---|---|---|---|---|---|---|
| `aaa1111` | tài liệu | `README.md` | `docs_only` | `[]` | false | 0 | có |
| `bbb2222` | một service | `services/notify-api/app.py` | `ok` | `[notify-api]` | true | 3 | có. `booking.spec.ts` được chọn vì booking-api kề notify-api trên đồ thị, `staff.spec.ts` vì là `"*"` |
| `ccc3333` | ngoài phạm vi | `.github/workflows/ci.yml` | `file_not_in_scope:.github/workflows/ci.yml` | cả 3 service | true | 4 | có |

### Bước 8. Đầu ra bắt buộc

Giao một nhánh hoặc PR gồm đủ bốn thứ:

1. `.ciselect.yml` ở gốc repo. `ciselect check --config-file .ciselect.yml` thoát mã 0.
2. `CISELECT_EVIDENCE.md` ở gốc repo, gồm các mục: Khảo sát, bảng bằng chứng, Không đưa vào, Điều chưa chắc, giải thích cho từng cảnh báo của `check`, và bảng 3 commit.
3. Diff của tệp CI.
4. Bảng 3 commit, chép cả vào mô tả PR.

Không làm được PR thì để thay đổi trên nhánh và báo cáo đủ bốn thứ trên cho user.

## Phần 3. Trường hợp chưa hỗ trợ sẵn

`ciselect` giả định một monorepo, mỗi service một hoặc vài thư mục, test e2e chạy được theo danh sách. Repo lệch khỏi giả định đó thì xử lý như sau. Mọi lựa chọn ở đây cần ghi vào `CISELECT_EVIDENCE.md` kèm lý do.

### Hệ CI khác GitHub và GitLab

Jenkins, Cloud Build, CircleCI hay Azure Pipelines đều gọi CLI được. Checkout đủ lịch sử. Lấy base và head từ biến của chính hệ CI đó, tra trong tài liệu của nó, và ghi lại đã dùng biến nào. Ghi JSON ra tệp, rồi mỗi bước đọc bằng `jq` và tự bỏ bằng điều kiện shell:

```sh
set -euo pipefail
ciselect select --base "$BASE" --head "$HEAD" > ciselect.json
for s in $(jq -r '.build[]' ciselect.json); do
  echo "build $s"   # lệnh build của repo
done
if [ "$(jq -r '.e2e' ciselect.json)" = true ]; then
  TESTS=$(jq -r '.tests | join(",")' ciselect.json)
  echo "test $TESTS"   # lệnh test của repo
fi
```

Lỗi của `ciselect` phải lan ra và làm bước đó đỏ.

### Repo không có compose ở gốc, cũng không có manifest k8s

`init` khi đó lấy các thư mục có `Dockerfile`, hoặc in `services: {}` nếu không tìm thấy gì. Điền `services` bằng tay theo script build và tệp CI. Với đồ thị, dùng `render` nếu repo có lệnh in ra YAML k8s, như `helm template` hay `kustomize build`. Không có thì khai `edges` bằng tay, mỗi cạnh một bằng chứng. Không lập được đồ thị đáng tin thì dùng `mode: b1`.

### Công cụ monorepo và đơn vị build khác service

Repo dùng Nx, Turborepo, Lerna, Bazel, Gradle nhiều subproject, Maven nhiều module hay module của skaffold thì đọc tệp khai báo workspace để biết thư mục của từng service. Nếu đơn vị build thô hơn service, ví dụ một target build ba service, lập bảng service → đơn vị build trong `CISELECT_EVIDENCE.md`. CI build hợp của các đơn vị chứa service được chọn. Được build nhiều hơn, không được build ít hơn.

### Mã sinh và hợp đồng dùng chung

Khai tệp mã sinh trong `files` với `generated: true`, và tệp hợp đồng trong `contracts`. Sửa hợp đồng kèm mã sinh của đúng một service thì quy về service đó. Thiếu mã sinh thì về B0. Mã sinh nằm trong thư mục dùng chung cho nhiều service thì để thư mục đó ngoài mọi tiền tố.

### Runner không chuẩn

Test không phải tệp thì dùng `tests.list` với ID mà runner nhận. Runner không chạy được một phần test thì chỉ dùng quyết định `e2e`: khi `e2e` là `true` thì chạy toàn bộ. Ghi rõ trong mô tả PR rằng danh sách `tests` không được dùng.

### Deploy e2e cần đủ mọi service

Service không được build lại thì dùng image đã phát hành, ví dụ image của nhánh chính. Ghi trong mô tả PR image lấy từ đâu.

### Nguồn đồ thị không đọc được

Helm hay kustomize thì dùng `render`. Địa chỉ service đến từ service discovery, mesh hay biến không có trong repo thì khai `edges` bằng tay kèm bằng chứng. Manifest nằm trong thư mục con thì dùng `render` với lệnh in đủ các tệp đó.

### Mỗi service một repo, monolith, thư viện dùng chung

`ciselect` không xử lý được mỗi service một repo hay monolith một thư mục. Báo user và dừng. Thư viện dùng chung trong monorepo thì để ngoài mọi service. Thay đổi ở đó về B0.

### Khi không chắc

Không đoán. Test chưa chắc thì bỏ khỏi `touches` để nó được coi là `"*"`. Thư mục chưa chắc thì để ngoài `services` để thay đổi ở đó về B0. Ghi mọi nghi ngờ vào mục "Điều chưa chắc" và vào mô tả PR.

## Phần 4. Kiểm chứng trước khi giao

Chạy và ghi kết quả từng mục:

1. `ciselect check --config-file .ciselect.yml` thoát mã 0. Mọi cảnh báo còn lại đã có giải thích.
2. Workflow GitHub qua `actionlint`. Tệp GitLab qua CI Lint, bằng `glab ci lint` hoặc trang CI Lint của project. Không chạy được công cụ lint nào thì ít nhất kiểm YAML đọc được, và ghi rõ là chưa lint.
3. Không có `|| true`, `continue-on-error` hay `allow_failure` nào gắn với bước `ciselect`. Kiểm bằng `git diff` và tìm chuỗi.
4. Không có `${{ ... }}` nằm trong `run:` của các bước nhận output của `ciselect`.
5. `git diff --stat` chỉ gồm `.ciselect.yml`, `CISELECT_EVIDENCE.md` và tệp CI.
6. Bảng 3 commit có trong mô tả PR, và mỗi dòng đã được đối chiếu với kỳ vọng.
7. Mô tả PR nhắc user đặt required check trên job `gate` nếu repo dùng GitHub.
