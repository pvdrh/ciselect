# ciselect

`ciselect` đọc diff của một thay đổi trong repo microservice và trả về ba quyết định cho CI:

1. build lại service nào,
2. có chạy test e2e không,
3. chạy những test e2e nào.

Quyết định là tất định. Cùng một diff và cùng một cấu hình luôn cho cùng một kết quả. CI không gọi LLM.

## Công cụ làm gì và không làm gì

`ciselect` chỉ chọn. Nó không build image và không chạy test. CI của repo vẫn làm hai việc đó, chỉ là làm ít hơn khi được phép.

Gói có bốn mode luật. Các mode học máy trong luận văn gốc không có ở đây, vì chúng cần dữ liệu nhãn trên chính repo đích.

| Mode | Khi thay đổi nằm gọn trong một service |
|---|---|
| `b0p` | build service đó, chạy mọi test |
| `b1` | build service đó, chạy các test có `touches` chứa service đó. Không có test nào thì bỏ e2e |
| `b1h` | như `b1`. Riêng diff chỉ đổi comment thì vẫn build nhưng bỏ e2e |
| `b2` | như `b1`, nhưng tập service dùng để chọn test có thêm các service kề trên đồ thị gọi, trong phạm vi `b2.k` bước |

Thay đổi không nằm gọn trong một service thì mọi mode đều về B0: build mọi service trong `services` và chạy mọi test. Bảng ở mục [Hành vi an toàn](#hành-vi-an-toàn) liệt kê các trường hợp này.

## Cài đặt

Cần Python 3.10 trở lên. Phụ thuộc duy nhất là PyYAML.

```sh
pip install git+https://github.com/pvdrh/ciselect@v1
```

Tag `v1` trôi theo bản mới nhất của dòng v1. Repo cần ổn định nên ghim bản chính xác, xem mục [Ghim phiên bản](#ghim-phiên-bản).

## Bắt đầu nhanh

Chạy ở gốc repo:

```sh
ciselect init > .ciselect.yml
```

Windows PowerShell 5.1 ghi tệp bằng UTF-16 khi dùng `>`, và `ciselect` không đọc được tệp đó. Hãy chạy lệnh trong bash, hoặc dùng hai dòng sau trong PowerShell:

```powershell
[Console]::OutputEncoding = [Text.Encoding]::UTF8
ciselect init | Out-File -Encoding utf8 .ciselect.yml
```

`init` chỉ in nháp ra stdout và không ghi tệp nào. Nó lấy service từ tệp compose ở gốc repo, rồi tới manifest k8s, cuối cùng là các thư mục có `Dockerfile`.

Nháp luôn cần người rà lại. Trên OpenTelemetry Demo chẳng hạn, nháp đề xuất thêm hai service `flagd-ui` và `telemetry-docs`. Nó cũng đặt tiền tố của `cart` là `src/cart/src/`, vì `Dockerfile` nằm ở đó. Tiền tố sâu như vậy vẫn an toàn, vì tệp ở `src/cart/` nằm ngoài `src/cart/src/` chỉ rơi về B0.

Service thừa cần xem kỹ hơn. B0 sẽ build thêm nó. Với `b1` và `b2`, thay đổi trong thư mục của nó chỉ chọn test có `touches` chứa nó. Vì vậy hãy xét service đó khi lập `touches`, hoặc bỏ nó khỏi `services` để thay đổi ở đó về B0.

Sau đó điền khối `tests`. Ví dụ:

```yaml
tests:
  root: e2e/
  glob: "cypress/e2e/*.cy.js"
  touches:
    cypress/e2e/cart.cy.js: [shop-ui, cart-api]
    cypress/e2e/home.cy.js: [shop-ui]
```

Kiểm cấu hình và thử chọn trên nhánh hiện tại:

```sh
ciselect check --config-file .ciselect.yml
ciselect select --base origin/main --head HEAD --config-file .ciselect.yml
```

`--config-file` đọc tệp trên đĩa. Cần cờ này khi `.ciselect.yml` chưa được commit hoặc chưa có ở `origin/main`. Khi cấu hình đã merge vào nhánh chính, bỏ cờ đi:

```sh
ciselect check
ciselect select --base origin/main --head HEAD
```

PR đầu tiên thêm `.ciselect.yml` sẽ ra B0 với `reason: config_new`. Lý do là cấu hình luôn đọc ở commit base, mà base chưa có tệp này.

Viết `touches` thế nào cho đúng được mô tả trong [`INTEGRATE.md`](INTEGRATE.md). Tệp đó viết cho agent lập trình, nhưng người cũng theo được.

## Lệnh

`ciselect select --base B --head H`

| Cờ | Ý nghĩa |
|---|---|
| `--repo` | thư mục repo, mặc định `.` |
| `--config` | đường dẫn cấu hình trong repo, đọc ở base, mặc định `.ciselect.yml` |
| `--config-file` | đọc cấu hình từ tệp trên đĩa và bỏ qua luật đọc ở base. Dùng để chạy thử trên lịch sử cũ |
| `--mode` | ghi đè `mode` trong cấu hình |
| `--format` | `json` (mặc định), `github` hoặc `dotenv` |
| `--out` | tệp dotenv, mặc định `ciselect.env` |

JSON luôn in ra stdout, gồm các khoá `mode`, `in_scope`, `service`, `reason`, `build`, `e2e`, `tests`. Thông báo lỗi in ra stderr.

```json
{"mode": "b1", "in_scope": true, "service": "api", "reason": "ok", "build": ["api"], "e2e": true, "tests": ["b.js"]}
```

Định dạng `github` ghi thêm vào `$GITHUB_OUTPUT` các khoá `build`, `e2e`, `tests`, `build_list`, `tests_list`, `tests_csv`, `reason`. `build` và `tests` là JSON. `e2e` là `true` hoặc `false`. Hai khoá `_list` cách nhau bằng dấu cách, `tests_csv` cách nhau bằng dấu phẩy.

Định dạng `dotenv` ghi `CISELECT_BUILD_LIST`, `CISELECT_E2E`, `CISELECT_REASON` vào tệp `--out`. Danh sách test ghi riêng ra `ciselect-tests.txt` cạnh tệp đó, mỗi dòng một test. GitLab giới hạn dotenv ở 5 KB, nên ba biến kia vượt 4 KB thì lệnh báo lỗi.

`ciselect check [--repo D] [--ref R] [--config C] [--config-file F]` kiểm cấu hình với cây ở commit `R`, mặc định `HEAD`. `--repo` là thư mục repo, mặc định `.`. `--config` là đường dẫn cấu hình trong repo, đọc ở commit `R`, mặc định `.ciselect.yml`. `--config-file` đọc cấu hình từ tệp trên đĩa, dùng khi repo chưa commit cấu hình. Lỗi gồm: thư mục service không tồn tại, `glob` không khớp tệp nào, `touches` nhắc test không còn, `mode: b2` mà service không có nút trong đồ thị, ID test có dấu cách hay dấu phẩy, tệp `compose_env` không tồn tại. Cảnh báo gồm: test chưa có `touches`, service không có test nào, thư mục có `Dockerfile` chưa thuộc service nào.

`ciselect init [--repo D] [--ref R]` in nháp `.ciselect.yml` ra stdout, dựa trên cây ở commit `R`, mặc định `HEAD`. `--repo` là thư mục repo, mặc định `.`.

Mã thoát:

| Mã | Khi nào |
|---|---|
| 0 | có quyết định, hoặc `check` không có lỗi. Cảnh báo không làm đổi mã |
| 1 | `check` tìm thấy lỗi |
| 2 | lỗi cấu hình, lỗi git, lỗi đọc đồ thị, lỗi không lường trước |

`check` cũng thoát mã 2 khi chính tệp cấu hình không đọc được, ví dụ sai YAML hay có khoá lạ. Mã 1 chỉ dành cho cấu hình hợp lệ nhưng không khớp với cây.

## Tệp `.ciselect.yml`

Đặt ở gốc repo. Khoá lạ là lỗi.

| Khoá | Bắt buộc | Kiểu, mặc định | Ý nghĩa |
|---|---|---|---|
| `version` | có | `1` | |
| `mode` | có | `b0p`, `b1`, `b1h` hoặc `b2` | mode luật |
| `services` | có | tên → tiền tố, hoặc tên → danh sách tiền tố | Tập service, không được rỗng. Danh sách tiền tố của một service thì có thể rỗng. Tiền tố phải kết thúc bằng `/` và không trùng nhau. Tệp thuộc service có tiền tố dài nhất khớp. B0 build mọi service ở đây |
| `source_suffixes` | không | danh sách đuôi | Có khoá này thì chỉ tệp có đuôi trong danh sách mới được quy về service qua tiền tố |
| `docs` | không | danh sách mẫu, mặc định `["*.md"]` | Khớp bằng `fnmatchcase` trên đường dẫn đầy đủ, phân biệt hoa thường. `*` khớp cả `/` |
| `files` | không | đường dẫn → tên service, hoặc `{service, generated}` | Danh sách tệp chính xác, xét trước tiền tố. Tệp `generated: true` là mã sinh và không tính vào số dòng |
| `contracts` | không | danh sách đường dẫn | Tệp hợp đồng dùng chung như proto hay OpenAPI. Chỉ tự quyết được khi diff có mã sinh của đúng một service và không chạm service nào khác |
| `compose_env` | không | đường dẫn tệp compose | Sửa dòng trong khối `environment` của một service thì quy về service đó. Sửa dòng khác thì ngoài phạm vi |
| `max_lines` | không | số nguyên | Diff có nhiều dòng hơn thì ngoài phạm vi |
| `tests.root` | không | thư mục kết thúc bằng `/`, mặc định gốc repo | ID của test tính từ đây |
| `tests.glob` | một trong hai | mẫu hoặc danh sách mẫu, tính từ `root` | Test là tệp. Khớp bằng `fnmatchcase` |
| `tests.list` | một trong hai | danh sách ID | Test không phải tệp, ví dụ ID của pytest |
| `tests.touches` | không | ID → danh sách service, hoặc `"*"` | Test chưa có ở đây được coi là `"*"`, tức chạm mọi service |
| `graph` | khi `mode: b2` | đúng một trong `k8s`, `compose`, `render`, `edges` | Nguồn đồ thị gọi giữa service. `compose` có thể kèm `env_file` |
| `b2.k` | không | số nguyên, mặc định `1` | Số bước đi trên đồ thị. `null` là không giới hạn |
| `b2.direction` | không | `undirected` (mặc định) hoặc `callers` | `callers` chỉ đi ngược chiều gọi, tức lấy service gọi tới service bị sửa |

ID test chứa dấu cách hay dấu phẩy là lỗi cấu hình, vì sẽ làm hỏng `tests_list` và `tests_csv`.

Bốn nguồn đồ thị, luôn đọc ở commit base:

- `k8s: <thư mục>` đọc các tệp `.yaml`, `.yml` nằm trực tiếp trong thư mục đó, không đọc thư mục con. Nút là Deployment và StatefulSet. Có cạnh s → t khi một biến env của s, viết thẳng hay nạp từ ConfigMap qua `envFrom`, có host là tên workload t.
- `compose: <tệp>` đọc các service có `build:`. Có cạnh khi một biến trong `environment` có host là service khác. Giá trị có thể lấy từ `env_file`. Khối `environment` viết dạng danh sách `- KEY=giá trị` hay dạng mapping `KEY: giá trị` đều được đọc. Biến `${VAR}` được thay theo `env_file`, kể cả dạng có mặc định `${VAR:-x}` và `${VAR-x}`.
- `render: "<lệnh>"` chạy lệnh qua shell trong một worktree tạm của commit base, ví dụ `helm template ...` hay `kustomize build ...`. Stdout được đọc như YAML k8s. Lệnh lỗi hoặc in rỗng thì thoát mã 2.
- `edges: [[a, b], ...]` khai tay, `a` gọi `b`.

Tên nút phải trùng tên service. Nút không có trong `services` bị bỏ qua.

Giới hạn: với `b2`, nếu đồ thị đọc được nhưng không có nút cho service bị đổi, lựa chọn âm thầm thu hẹp như `b1`. Ví dụ manifest đã chuyển vào thư mục con mà `k8s` không đọc, hay service không có cạnh nào. Công cụ trong luận văn cũng hành xử như vậy. `ciselect check` báo service thiếu trong đồ thị là lỗi, nên hãy chạy nó trong CI:

```
ciselect check
```

Cấu hình đầy đủ của hai repo thật nằm ở `examples/otel-demo/.ciselect.yml` và `examples/bank-of-anthos/.ciselect.yml`. Cách lập `touches` cho Bank of Anthos ghi trong `examples/bank-of-anthos/mapping.md`.

## Hành vi an toàn

Cấu hình và đồ thị đọc ở commit base. Danh sách test lấy theo `glob` của cấu hình base nhưng áp lên cây ở commit head.

Đồ thị chỉ được đọc khi cần, tức khi `mode: b2` và diff nằm trong phạm vi và không chỉ là tài liệu. Tệp `compose_env` chỉ được đọc khi diff chạm tới nó. Nhờ vậy, đổi tên tệp compose không làm PR sửa cấu hình sau đó bị đỏ.

| Tình huống | Kết quả | `reason` |
|---|---|---|
| base không có `.ciselect.yml`, head có. Đây là PR đầu tiên thêm công cụ | B0 | `config_new` |
| cấu hình ở base hỏng, ở head hợp lệ. Hỏng là sai cú pháp, sai kiểu giá trị, có khoá lạ, hay `touches` nhắc service không có | B0 | `config_invalid_base` |
| base và head đều không có cấu hình, hoặc cấu hình ở cả hai đều hỏng | thoát mã 2 | |
| tệp truyền qua `--config-file` hỏng | thoát mã 2 | |
| base là SHA toàn số 0, ví dụ push nhánh mới | B0 | `no_base` |
| commit base không có trong repo, repo là clone nông | thoát mã 2, thông báo cần `fetch-depth: 0` | |
| commit base không có trong repo dù đủ lịch sử, ví dụ sau force-push | B0 | `base_unreachable` |
| `glob` không khớp test nào ở head, ví dụ thư mục test bị đổi tên | thoát mã 2 | |
| chỉ sửa tài liệu | không build, không test | `docs_only` |
| tệp ngoài mọi `files` và tiền tố | B0 | `file_not_in_scope:<path>` |
| đuôi không có trong `source_suffixes` | B0 | `file_not_in_scope:<path>` |
| sửa dòng ngoài khối `environment` của tệp `compose_env` | B0 | `file_not_in_scope:<path>` |
| chạm từ hai service trở lên | B0 | `multi_service` |
| sửa hợp đồng mà thiếu mã sinh tương ứng | B0 | `proto_without_stub` |
| vượt `max_lines` | B0 | `too_large` |
| thay đổi không quy được về service nào, ví dụ chỉ đổi quyền tệp `compose_env` | B0 | `no_service` |
| `mode: b2`, diff trong phạm vi và không chỉ là tài liệu, mà đồ thị không đọc được ở base | thoát mã 2 | |
| giá trị output chứa ký tự xuống dòng, với định dạng `github` hay `dotenv` | thoát mã 2 | |

B0 là build mọi service trong `services` và chạy mọi test.

Đổi tên hay chuyển thư mục test cần hai PR, vì `glob` của cấu hình base được áp lên cây ở head. PR làm cả hai việc cùng lúc không còn test nào khớp và thoát mã 2. PR đầu chỉ sửa `tests` để khớp cả chỗ cũ lẫn chỗ mới, ví dụ thêm mẫu mới vào `glob`. Nếu chỗ mới nằm ngoài `root` thì hạ `root` về thư mục cha chung. ID test tính từ `root`, nên PR sau đổi tên các khoá trong `touches` theo chỗ mới, rồi mới chuyển tệp.

Thư mục test thường nằm ngoài mọi service. Khi đó PR thêm hay sửa một spec chạm tệp ngoài phạm vi và rơi về B0. Vì vậy luật "test chưa khai trong `touches` là `*`" có tác dụng ở các PR sau. Một spec đã merge mà chưa ai thêm vào `touches` vẫn chạy với mọi thay đổi, thay vì bị bỏ quên.

Mặc định không che được một trường hợp: test được khai chạm ít service hơn thực tế. Khi đó `b1` và `b2` có thể bỏ sót test cần chạy. Chỉ bằng chứng `tệp:dòng` cho từng dòng `touches` và người duyệt mới chặn được lỗi này.

## Ghim phiên bản

Tag `v1` trôi theo bản mới của dòng v1. Repo cần ổn định nên ghim bản chính xác.

- GitHub: `uses: pvdrh/ciselect@v1.0.0`, hoặc ghim theo SHA của commit gắn tag đó.
- GitLab: trỏ `include` tới tag `v1.0.0` và đặt `CISELECT_VERSION: v1.0.0` trong job `ciselect`, xem mục GitLab bên dưới.
- Cài tay: `pip install git+https://github.com/pvdrh/ciselect@v1.0.0`.

## GitHub Actions

Job chọn cần checkout đủ lịch sử:

```yaml
jobs:
  select:
    runs-on: ubuntu-latest
    outputs:
      build: ${{ steps.sel.outputs.build }}
      e2e: ${{ steps.sel.outputs.e2e }}
      tests_csv: ${{ steps.sel.outputs.tests_csv }}
    steps:
      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262  # v4.4.0
        with:
          fetch-depth: 0
          persist-credentials: false
      - id: sel
        uses: pvdrh/ciselect@v1
```

Workflow đầy đủ nằm ở [`examples/github/ciselect.yml`](examples/github/ciselect.yml). Nó có bốn job. `select` chạy action. `build` chạy matrix theo `build` và bị bỏ khi danh sách rỗng. `e2e` chạy khi `e2e == 'true'`. `gate` luôn chạy và đỏ khi một job trước lỗi hoặc bị huỷ. Đặt required check trên `gate`, vì job bị bỏ do `if` vẫn báo Success. Workflow có hai chỗ ghi `# Thay bằng ...` để điền lệnh build và lệnh test của repo.

Có input `base` thì action dùng nó, cùng input `head` (mặc định `HEAD`). Không có thì action tính theo sự kiện:

| Sự kiện | base | head |
|---|---|---|
| `pull_request` | `HEAD^1`. HEAD phải là merge commit, như checkout mặc định của PR | `HEAD` |
| `merge_group` | `merge_group.base_sha` | `merge_group.head_sha` |
| `push` | `before` | `after` |

Sự kiện khác, kể cả `workflow_dispatch`, bắt buộc có input `base`.

Inputs: `config`, `base`, `head`, `mode`, `repo`, `python-version` (mặc định `3.12`). Outputs: `build`, `e2e`, `tests`, `build_list`, `tests_list`, `tests_csv`, `reason`. Action cũng ghi một dòng tóm tắt vào `$GITHUB_STEP_SUMMARY`.

Truyền output vào bước shell qua `env:`, như workflow mẫu đang làm:

```yaml
      - env:
          TESTS_CSV: ${{ needs.select.outputs.tests_csv }}
        run: npx cypress run --spec "$TESTS_CSV"
```

Đừng viết `${{ ... }}` thẳng trong `run:`. Tên test lấy từ cây ở head, nên tác giả PR quyết định được chúng. Chèn thẳng vào script thì một tên tệp có thể biến thành lệnh shell.

## GitLab CI

```yaml
include:
  - remote: https://raw.githubusercontent.com/pvdrh/ciselect/v1/ciselect.gitlab-ci.yml
```

Tệp này thêm job `ciselect` ở stage `.pre`, image `python:3.12`, `GIT_DEPTH: "0"`. Job ghi `ciselect.env` làm báo cáo dotenv, kèm hai artifact `ciselect.json` và `ciselect-tests.txt`. Base được tính như sau:

| Pipeline | base |
|---|---|
| merged result, merge train | `HEAD^1` |
| MR thường | `CI_MERGE_REQUEST_DIFF_BASE_SHA` |
| nhánh, tag | `CI_COMMIT_BEFORE_SHA`. Toàn số 0 ở commit đầu của nhánh, khi đó ra `no_base` |

Biến dotenv không dùng được trong `rules`, vì GitLab tính `rules` lúc tạo pipeline. Vì vậy job phía sau luôn có mặt và tự bỏ trong script. Mỗi job cần `needs: [{job: ciselect, artifacts: true}]` và `rules: [{when: on_success}]`. Thiếu `rules` thì job không vào pipeline MR.

```yaml
e2e:
  stage: test
  rules: [{when: on_success}]
  needs: [{job: ciselect, artifacts: true}, build]
  script:
    - '[ "$CISELECT_E2E" = true ] || { echo "ciselect: bỏ e2e ($CISELECT_REASON)"; exit 0; }'
    - TESTS=$(paste -sd, ciselect-tests.txt)
```

Ví dụ đầy đủ nằm ở [`examples/gitlab/.gitlab-ci.yml`](examples/gitlab/.gitlab-ci.yml). Build gộp thành một job lặp qua `$CISELECT_BUILD_LIST`. GitLab không cần job gate, vì job tự bỏ trong script vẫn chạy và lỗi thật vẫn làm pipeline đỏ.

Hai biến chỉnh được: `CISELECT_VERSION` (mặc định `v1`) và `CISELECT_CONFIG` (mặc định `.ciselect.yml`). Biến khai trong job thắng biến khai ở cấp cao nhất của `.gitlab-ci.yml`. Vì vậy muốn ghim phiên bản thì khai trong job `ciselect`:

```yaml
include:
  - remote: https://raw.githubusercontent.com/pvdrh/ciselect/v1.0.0/ciselect.gitlab-ci.yml
ciselect:
  variables:
    CISELECT_VERSION: v1.0.0
```

## Hệ CI khác

Jenkins, CircleCI, Cloud Build hay Azure Pipelines đều dùng được CLI. Checkout đủ lịch sử, tự tính base và head theo cách của hệ CI đó, ghi JSON rồi đọc bằng `jq`:

```sh
set -euo pipefail
ciselect select --base "$BASE" --head "$HEAD" > ciselect.json
for s in $(jq -r '.build[]' ciselect.json); do
  docker compose build "$s"
done
if [ "$(jq -r '.e2e' ciselect.json)" = true ]; then
  npx cypress run --spec "$(jq -r '.tests | join(",")' ciselect.json)"
fi
```

Lỗi của `ciselect` phải làm bước đó đỏ. Không thêm `|| true`, không cho bước chọn được phép lỗi.

## Bảo mật

Cấu hình đọc ở commit base. Lệnh `render` cũng lấy từ cấu hình base và chạy trong worktree tạm của commit base. Vì vậy một PR không đổi được lựa chọn của chính nó và không chèn được lệnh vào `render`. PR sửa `.ciselect.yml` chạm tệp ngoài mọi service, nên rơi về B0.

Lệnh `render` chạy qua shell trên runner. Ai merge được vào nhánh chính thì quyết định lệnh này. Nên review `.ciselect.yml` như review code CI.

Tên test đến từ cây ở head. Hãy truyền chúng qua biến môi trường như mục GitHub đã nêu. `ciselect` từ chối giá trị output có ký tự xuống dòng, để không ai chèn thêm khoá vào `$GITHUB_OUTPUT` hay tệp dotenv.

Workflow mẫu đặt `permissions: contents: read` và checkout với `persist-credentials: false`. `actions/checkout` được ghim theo SHA. Riêng `pvdrh/ciselect@v1` là tag trôi. Khi chép ví dụ, hãy ghim nó theo SHA của commit gắn tag `v1.0.0`, hoặc ít nhất theo `@v1.0.0`, như mục [Ghim phiên bản](#ghim-phiên-bản).

## Cấu trúc repo

Mã của công cụ nằm trong thư mục `ciselect/`:

| Tệp | Làm gì |
|---|---|
| `cli.py` | Điểm vào của ba lệnh `select`, `check`, `init`. Đọc tham số, gọi các tệp bên dưới, in JSON và ghi output cho GitHub hoặc dotenv, trả mã thoát |
| `config.py` | Đọc `.ciselect.yml` và kiểm từng khoá. Khoá lạ hay sai kiểu thì báo lỗi cấu hình |
| `diff.py` | Lấy diff giữa hai commit bằng git rồi tách theo từng tệp: đường dẫn, dòng thêm, dòng xoá. Cũng đọc tệp ở một commit cho trước |
| `scope.py` | Luật phạm vi. Quy mỗi tệp bị sửa về một service qua `files`, tiền tố trong `services`, `contracts` và `compose_env`. Diff không quy được về đúng một service thì về B0, kèm `reason` |
| `compose_owner.py` | Gán mỗi dòng của tệp compose cho service sở hữu nó và đánh dấu dòng nằm trong khối `environment`. `scope.py` dùng bảng này |
| `comments.py` | Nhận ra diff chỉ đổi comment hoặc khoảng trắng. Mode `b1h` dùng tệp này |
| `graph.py` | Dựng đồ thị gọi giữa service từ một trong bốn nguồn: compose kèm `env_file`, manifest k8s, lệnh `render` hoặc `edges` khai tay. Mode `b2` dùng đồ thị này |
| `rules.py` | Bốn mode `b0p`, `b1`, `b1h`, `b2` và mốc B0. Từ service bị sửa, trả về tập build, có chạy e2e không và tập test |
| `check.py` | Lệnh `check`: đối chiếu cấu hình với cây thư mục ở một commit, in lỗi và cảnh báo |
| `init.py` | Lệnh `init`: dò service từ compose, k8s hoặc `Dockerfile` rồi in nháp `.ciselect.yml` |
| `__init__.py` | Đánh dấu package |

Các tệp ở gốc repo và các thư mục khác:

| Tệp hoặc thư mục | Làm gì |
|---|---|
| `action.yml` | GitHub Action dùng lại được: cài gói, gọi `ciselect select` và trả các output `build`, `e2e`, `tests`… |
| `ciselect.gitlab-ci.yml` | Mẫu job cho GitLab CI, dùng bằng `include: remote` |
| `INTEGRATE.md` | Hướng dẫn nối `ciselect` vào một repo, viết cho agent lập trình, người cũng theo được. Có cách lập `touches` |
| `pyproject.toml` | Khai báo gói, phiên bản và phụ thuộc PyYAML |
| `examples/otel-demo/`, `examples/bank-of-anthos/` | Cấu hình `.ciselect.yml` đầy đủ cho hai repo thật. Bank of Anthos có thêm `mapping.md` ghi lý do từng dòng `touches` |
| `examples/github/ciselect.yml`, `examples/gitlab/.gitlab-ci.yml` | Workflow mẫu để chép vào repo của bạn |
| `tests/` | Test bằng pytest. Các tệp `test_golden_*.py` so quyết định của gói với bản luận văn trên dữ liệu trong `tests/golden/` |
| `evals/mapping/` | Bộ chấm cho việc agent lập `touches`: lời nhắc `prompt.md`, đáp án chuẩn trong `truth/`, script chấm `score.py` |
| `models/otel-demo-3.1.0/` | Hai mô hình học máy của luận văn cho OpenTelemetry Demo 3.1.0, chỉ để tham khảo. Gói không dùng |
| `.github/workflows/selftest.yml` | Chạy test của chính repo trên mỗi push và pull request |

## Nguồn gốc và giấy phép

`ciselect` được rút từ công cụ của một luận văn thạc sĩ về chọn build và test trong CI cho repo microservice. Lõi luật được chép nguyên văn rồi mới tổng quát hoá thành cấu hình.

Repo có các golden test để kiểm rằng gói giữ nguyên quyết định của bản luận văn:

- OpenTelemetry Demo 3.1.0, bộ mutant dùng trong luận văn: 353 mutant × 4 mode luật, 0 khác biệt. Thêm 31 ca tổng hợp × 4 mode.
- Bank of Anthos v0.6.11: 619 commit, gồm 597 commit thật và 22 commit tổng hợp, × 4 mode, 0 khác biệt.

Đây là phép kiểm giữ nguyên hành vi. Nó không chứng minh rằng lựa chọn là đúng. Mức bỏ sót trên repo của bạn phụ thuộc vào độ đúng của `touches` và của đồ thị.

Giấy phép Apache-2.0, xem [`LICENSE`](LICENSE). Các tệp golden lấy hoặc dẫn xuất từ OpenTelemetry Demo 3.1.0, cũng theo Apache-2.0, được ghi nguồn trong [`tests/golden/otel-d1/NOTICE`](tests/golden/otel-d1/NOTICE).

Mã nguồn: https://github.com/pvdrh/ciselect
