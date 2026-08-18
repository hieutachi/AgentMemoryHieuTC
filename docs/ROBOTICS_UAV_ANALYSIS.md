# Phân tích & định vị AgentMemory cho Robotics/UAV

> Tài liệu phân tích cho bản mở rộng v2.1.0 và lộ trình v3.0.
> Bối cảnh: báo cáo ngách open source 2026 + nhu cầu nghiên cứu dài hạn UAV (NCS PTIT).

## 1. Ánh xạ insight báo cáo ngách → định vị AgentMemory

| Insight từ báo cáo ngách | Ý nghĩa với AgentMemory |
|---|---|
| MCP server & tooling cho agent là ngách số 1 (nhu cầu 10/10, hợp solo dev 9/10); đa số server thiếu test/auth/docs | AgentMemory đã có nền SQLite + test + CLI chuẩn — chỉ cần "đội mũ MCP" lên trên là thành một MCP server "ít nhưng chuẩn production". Đây là hướng v3.0 (mục 5). |
| Observability & guardrails là whitespace rõ nhất — agent fail âm thầm | LOCK registry + claim verifier + **run registry (v2.1)** chính là guardrails cho *nghiên cứu*: agent không thể trích dẫn số liệu chưa LOCK, không thể tuyên bố "cải thiện" mà không có `run compare`. |
| Bài học Context7: MCP server được tải nhiều nhất chỉ làm MỘT việc — bơm "tài liệu tươi + context đúng" | AgentMemory là **Context7 cho tri thức nội bộ dự án UAV**: thay vì docs thư viện, nó bơm "run gần nhất + best run + phase + LOCK + quyết định đã thử" (~500 token) vào phiên agent kế tiếp. Điều agent cần không phải thêm agent, mà là context đúng. |
| Local-first / self-hosted / dữ liệu tự sở hữu; MIT; Python thống trị AI/robotics | AgentMemory đã đúng cả 4: SQLite local, không cloud LLM, MIT, Python thuần. Dữ liệu thí nghiệm UAV (flight log, tham số FC) thường nhạy cảm — local-first là lợi thế cạnh tranh thật, không phải khẩu hiệu. |
| Lộ trình 90 ngày: 0–30 MVP một việc; 30–60 phân phối; 60–90 v1.0 semver | v2.1 = MVP "run registry cho UAV" (một việc, làm chuẩn). Phân phối qua registry MCP/PulseMCP là bước sau khi có MCP layer (v3.0). |

**Câu định vị:** *AgentMemory = long-term memory + context đúng cho agent làm nghiên cứu robotics/UAV — local-first, SQLite, MIT.*

## 2. Khảo sát domain: nghiên cứu UAV/robotics cần lưu gì?

### 2.1 Hệ sinh thái flight stack (PX4 / ArduPilot)

- **Flight log**: PX4 sinh ULog (`.ulg`), ArduPilot sinh dataflash (`.bin`) và telemetry (`.tlog`). Đây là "ground truth" của mỗi chuyến bay — chứa attitude, setpoint, EKF innovation, battery, vibration. File lớn (chục MB–GB), chỉ nên lưu **metadata + đường dẫn** trong memory, không parse sâu bắt buộc.
- **Tham số FC**: PX4/ArduPilot có hàng trăm tham số (PID gains `MC_PITCHRATE_P`, EKF `EKF2_AID_MASK`, mixer, failsafe). Một thay đổi 0.05 ở P-gain có thể đổi verdict từ fail sang success — vì thế tham số phải được lưu **nguyên bộ + hash** để biết run nào cùng thông số.
- **MAVLink/offboard**: mã điều khiển offboard (MAVSDK, mavros) phụ thuộc firmware branch/commit — cùng code Python nhưng firmware khác là thí nghiệm khác. Phải ghi cả git context của repo *và* phiên bản firmware (đưa vào params, ví dụ `fw_commit=...`).

### 2.2 ROS 2

- **rosbag2**: thư mục chứa `.db3`/`.mcap` + `metadata.yaml` (message count, duration, topics). Là artifact chuẩn của mọi thí nghiệm ROS 2.
- **Param YAML** (`node → ros__parameters → ...`) và **launch file**: quyết định cấu hình node graph, QoS, remapping. Cần trích phẳng (flatten) thành parameter set chuẩn hóa.
- **Node graph / QoS**: lỗi thường gặp (QoS mismatch, DDS discovery) gắn với cấu hình — ghi vào decision log khi gặp.

### 2.3 Simulation & kiểm thử phân tầng

Chuỗi độ tin cậy tăng dần, là trục phân loại quan trọng nhất của một run:

```
UNIT → SIM (Gazebo/AirSim/Isaac) → SITL (jMAVSim/Gazebo+PX4) → HITL → FIELD
```

Cùng một bộ tham số, RMSE ở SIM và FIELD có thể khác nhau 3–5 lần (gió, GPS multipath, vibration). Nếu memory không phân biệt test type thì so sánh run là vô nghĩa — vì vậy `test_type` là cột bắt buộc, có validate.

### 2.4 Điều kiện thí nghiệm & phần cứng

- Airframe (quad 250 vs hexa 550), sensor suite (GPS RTK? optical flow? lidar?), battery.
- Điều kiện field: gió (m/s), indoor/outdoor, chất lượng GPS, nhiệt độ.
- Cách lưu: đưa vào `params` (ví dụ `wind_mps=4.2`, `airframe=quad_250`) hoặc `notes` — đơn giản, không cần schema riêng, vẫn tham gia param hash khi cần so sánh nghiêm ngặt.

### 2.5 Metric đặc thù UAV

Tracking error RMSE, settling time, overshoot, position hold error, battery Wh/km, CPU load trên companion computer, packet loss telemetry, coverage (%) cho bài toán swarm. Lưu dạng JSON tự do (`metrics`) — không ép schema, nhưng `run best --metric rmse --min` phải hoạt động với mọi metric số.

## 3. Mô hình dữ liệu long-term (đã triển khai ở v2.1)

```
Experiment (bảng experiments — có sẵn, do scanner phát hiện)
    │  (liên kết mềm qua tên/param/branch)
    ▼
Run (bảng runs — MỚI, ghi chủ động qua CLI, KHÔNG bị xóa khi rescan)
    ├── git_branch + git_commit      ← tự bắt từ repo lúc record
    ├── test_type                    ← UNIT/SIM/SITL/HITL/FIELD (validate)
    ├── param_json + param_hash      ← hash chuẩn hóa (sort key) → so run cùng thông số
    ├── metrics_json                 ← rmse, settling_time, coverage...
    ├── artifacts_json               ← đường dẫn .ulg / rosbag / csv
    ├── status + verdict + notes     ← success/fail/inconclusive
    ├── phase                        ← tự lấy active_phase (phase_tracker có sẵn)
    └── decision_id                  ← link tùy chọn tới decision log có sẵn
```

Nguyên tắc thiết kế:

1. **Append-only, sống lâu hơn code**: bảng `runs` không nằm trong `clear_repo_data()` — rescan/đổi nhánh không mất lịch sử. Đây là điểm khác biệt với `run_artifacts` (wandb/mlflow sync, bị clear mỗi scan).
2. **Param hash là khóa so sánh**: `compute_param_hash` dùng JSON canonical (sort key) → hai run cùng thông số trên hai nhánh khác nhau có cùng hash → trả lời được câu "PID này đã bay thử ở nhánh nào chưa?".
3. **Không phá schema cũ**: `SCHEMA_V21_SQL` chỉ `CREATE TABLE IF NOT EXISTS` — DB v2.0 mở bằng v2.1 tự migrate, không đụng bảng cũ.
4. **Context là sản phẩm cuối**: mỗi `run record` tái sinh `RUN_LEDGER.md` + `CONTEXT_COMPACT.md`/`AGENT_BRIEF.md` (có mục "Recent runs") — đúng mô hình Context7: agent phiên sau đọc ~500 token là biết run nào mới nhất, best run là gì, không đọc lại repo.

## 4. Gap analysis: v2.0.0 → nhu cầu robotics/UAV

| Nhu cầu | v2.0.0 | v2.1.0 (bản này) |
|---|---|---|
| Nhận diện khái niệm UAV (PX4, ROS2, PID, SLAM, SITL...) | Chỉ có ML/RL/MARL taxonomy | `robotics_taxonomy.py`: 7 nhóm keyword, khớp word-boundary, `infer_test_type` |
| Lưu run gắn branch/commit/test-type/param-hash | Không có (chỉ experiments tĩnh do scanner đoán) | Bảng `runs` + `run_registry.py` + CLI `run record/list/compare/best/ledger` |
| Parse tham số FC / ROS 2 | Chỉ YAML/JSON/TOML generic | `uav_config_parser.py`: PX4 `.params` (QGC), ArduPilot `.param`, ROS 2 YAML, launch file |
| Ghi nhận flight log/rosbag làm artifact | Không nhận diện | `flight_log_parser.py`: ULog header, rosbag2 metadata.yaml, pyulog optional |
| Scanner phân loại file UAV | `.ulg`/`.params`/`.launch.py` rơi vào `unknown` | File type mới: `uav_param_file`, `ros_launch_file`, `flight_log` + boost importance theo taxonomy |
| Context tươi có run gần nhất | Không | `RUN_LEDGER.md` + mục "Recent runs" trong `CONTEXT_COMPACT.md`/`AGENT_BRIEF.md` |
| Agent client truy vấn memory trực tiếp (MCP) | Không | **Chưa — thiết kế cho v3.0 (mục 5)** |

## 5. Lộ trình v2.1 → v3.0

### v2.1 (bản này) — Run registry & UAV parsers
Đã mô tả ở trên. Một việc, làm chuẩn: *ghi và truy vấn run thí nghiệm UAV*.

### v2.2 (đề xuất) — Làm giàu tự động
- `run record --from-ulog <file>`: tự trích duration/metric cơ bản từ ULog (pyulog optional) đổ vào metrics.
- Hook post-commit tự nhắc "có flight log mới chưa record".
- So sánh nhiều run (`run compare --group <param_hash>`), xuất bảng cho paper.
- Trích điều kiện thí nghiệm từ notes bằng taxonomy (`infer_test_type` đã có sẵn).

### v3.0 — MCP server layer (chỉ thiết kế, chưa implement)

Mục tiêu: mọi agent client (Claude, Cursor, VS Code) truy vấn memory trực tiếp qua MCP thay vì đọc file markdown. Kiến trúc: process stdio MCP mỏng bọc quanh `SQLiteStore` — không thêm daemon, giữ local-first.

Tool surface dự kiến (đặt tên theo chuẩn ngắn gọn của Context7):

| Tool | Mô tả | Nguồn dữ liệu có sẵn |
|---|---|---|
| `get_context` | Trả CONTEXT_COMPACT dạng text (~500 token) | `context_pack.py` |
| `list_runs` | Lọc run theo branch/test_type/param_hash | `run_registry.query_runs` |
| `compare_runs` | Diff param + delta metric giữa 2 run | `run_registry.compare_runs` |
| `best_run` | Best run theo metric (max/min) | `run_registry.best_run` |
| `record_run` | Ghi run mới (agent tự ghi sau khi chạy thí nghiệm) | `run_registry.record_run` |
| `search_memory` | Keyword search symbols/files/experiments/decisions | `cli.ask` logic |
| `verify_locks` | Guardrail: kiểm tra LOCK trước khi agent trích số liệu | `lock_registry.verify_locks` |
| `log_decision` | Ghi quyết định/quan sát vào decision log | `decision_log.add_decision` |

Nguyên tắc v3.0 (rút từ báo cáo ngách):
- **Ít tool, mô tả rõ**: 8 tool trên là đủ; tránh phình 30 tool.
- **Có test + docs từ ngày đầu** — chính là khoảng trống chất lượng của hệ sinh thái MCP hiện tại.
- **Observability**: log mọi tool call vào bảng riêng (OpenTelemetry-compatible export là bước sau).
- **Phân phối**: đăng registry MCP chính thức + PulseMCP; README tiếng Anh cho cộng đồng, docs tiếng Việt cho nhóm nghiên cứu.

## 6. Quy trình sử dụng đề xuất (nhóm UAV)

```bash
# Sau mỗi lần chạy SITL:
agentmemory run record -t SITL --params-file config/px4_tune.params \
    -m "rmse=0.12,settling_time=2.4" -a logs/flight_003.ulg --verdict success

# Trước khi tuyên bố cải thiện trong ghi chú/paper:
agentmemory run compare 3 7
agentmemory run best --metric rmse --min -t FIELD

# Agent phiên sau chỉ cần đọc:
# .agent_memory_hieutc/context/CONTEXT_COMPACT.md  (có Recent runs)
# .agent_memory_hieutc/context/RUN_LEDGER.md       (bảng đầy đủ)
```
