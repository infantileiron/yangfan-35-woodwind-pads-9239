# 桐哨工坊·木管音孔皮垫漏气分因

根据气密、对径透光和音孔座平面差，把漏气记录分到不同维修检查工位。

桐哨工坊木管返修组 · 6 人，负责木管乐器键座和皮垫返修。气密员先测原压和复测流量，再加压记录残漏，比较四向透光与音孔座平面度。班长把验台单与历史拆检原因对照，决定先找皮垫座偏心、量音孔座平面，还是查皮垫回弹。

- 三类漏气故障的初测流量重叠，单独看流量无法决定返修工位。
- 同支乐器受装配公差影响，散开音孔做验证会夸大模型外推能力。
- 漏气复测失稳或概率与平面测项矛盾时需要人工复核，直接分派容易重复拆装。

**上游** 输入按整支乐器分组的历史拆检记录和今日待分流音孔。每个待分流音孔都有双次泄漏、加载、四向透光、平面度和回弹证据。

**下游** 向分流员提供建议原因和物理证据，向六类检查工位交付已签发的音孔和工时。

## 业务接口

| 模块 | 接口 |
|---|---|
| 木管台架测本 | `GET /api/datasets` 查询，`POST /api/datasets` 按内容哈希登记 CSV |
| 音孔漏气分流单 | `POST /api/runs` 提交异步计算，`GET /api/runs/{id}` 读取状态、结果和指标 |
| 音孔泄漏证据 | `GET /api/domain/tone-hole-bench/{run_id}` 提供下游结构化数据，`GET /api/runs/{id}/csv` 导出明细 |
| 台站返修单 | `POST /api/runs/{id}/review` 复核签发，`GET /api/runs/{id}/handoff.csv` 导出已签发项目 |
| 审计 | `GET /api/audit` 读取导入、计算、签发、退回记录 |

## 模型与输入

**整支留出的 Ledoit–Wolf 收缩线性判别**

用平均泄漏、加载减漏量、对径透光差、平均透光、音孔座平面偏差和皮垫回弹构造六维特征。仅用训练乐器拟合标准化及 LSQR 收缩 LDA，训练期自动估计类内共同协方差的收缩强度。用独立整支留出的平衡准确率和各类召回率过门槛。待分流按后验最大类和第二类差值初判，随后核对重复性与物理测项。偏心要有对径差和加载减漏，平面问题要求实测平面差，材料失效要有回弹降低。

| CSV 字段 | 含义 | 格式 |
|---|---|---|
| `sample_id` | 台架记录编号 | text |
| `instrument` | 乐器编号 | text |
| `tone_hole` | 音孔位号 | text |
| `split` | 数据阶段 | 拟合 / 留出 / 待分流 |
| `confirmed_cause` | 拆检结果 | 正常密封 / 皮垫座偏心 / 音孔座不平 / 皮垫材料失效 · 可空 |
| `leak_idle_sccm` | 原压泄漏（sccm） | 0–200 |
| `leak_repeat_sccm` | 原压复测泄漏（sccm） | 0–200 |
| `leak_loaded_sccm` | 加载泄漏（sccm） | 0–200 |
| `gap_n_um` | 北向透光（μm） | 0–1000 |
| `gap_e_um` | 东向透光（μm） | 0–1000 |
| `gap_s_um` | 南向透光（μm） | 0–1000 |
| `gap_w_um` | 西向透光（μm） | 0–1000 |
| `rim_flatness_um` | 音孔座平面偏差（μm） | 0–1000 |
| `pad_rebound_pct` | 皮垫回弹（%） | 0–100 |

运行参数 `minimum_posterior` 默认 0.76，范围 0.5–0.95。置信度达到阈值并通过对径、平面度或回弹证据核对后才可分派。

数据不足或输入口径不成立时，任务返回 `failed` 及诊断信息。演示使用固定种子；可用数据版本 SHA-256、运行参数与依赖版本复现。

## 启动

```bash
cp .env.example .env
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:19524/healthz
```

API `http://127.0.0.1:19524`，OpenAPI 入口 `/docs`，数据库端口 `18024`（loopback）。
网关、FastAPI、计算 worker、PostgreSQL 16、Redis 均由 Compose 管理。SQLAlchemy 负责持久化，scikit-learn/NumPy 与 SciPy 用于计算。

默认演示账号的邮箱为 `analyst@demo.local`、`reviewer@demo.local` 和 `viewer@demo.local`，统一密码 `Yangfan-demo-2026`。

| 角色 | 权限 |
|---|---|
| 分析员 `analyst` | 导入 CSV、提交计算、读取结果与导出 |
| 复核员 `reviewer` | 检查业务结果、签发或退回复核 |
| 观察员 `viewer` | 读取数据、计算、交接与审计 |

```bash
curl -fsS http://127.0.0.1:19524/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"analyst@demo.local","password":"Yangfan-demo-2026"}'
```

携带返回的 `token`，以 `Authorization: Bearer <token>` 访问业务接口。

## 演示班次

种子数据 `桐哨_木管音孔台架复核_2026-11-29.csv` 的文件可从数据版本接口导出。

1. 08:20 返修组导出桐哨_木管音孔台架复核_2026-11-29.csv，含 21 支历史乐器和今日两支。
2. 08:32 分析员核对 60 个训练孔、24 个留出孔、7 个当班孔，提交最低后验 0.76。
3. 08:45 核对 TS-P02 的四向透光差和加载减漏，拟派皮垫座校准台。
4. 08:52 把 TS-P03 派给量测台查音孔座平面，TS-P05 先回气密台重做。
5. 09:00 拆检经验表和台架不符的 TS-P06 进入双工序人工复核。
6. 09:12 签发 TS-P02，皮垫座校准台收到 14 分钟任务。

## 维护

- 在容器内重播 seed，执行 `docker compose exec -T backend python -m scripts.seed_demo`。同内容只登记一次。
- 本地开发可安装 `backend/requirements.txt`，进入 `backend/` 后为 API 与 worker 设置相同的数据库和 Redis 连接，再分别运行 `uvicorn src.main:app` 和 `python -m src.worker`。
- `backend/src/business` 存放数据生成、核心算法和业务交接，`models/routes/services` 管理存储、认证、任务和复核，`scripts/seed_demo.py` 与 `migrations` 负责初始化。
- `BACKEND_PORT`、`DB_PORT` 控制本机端口，`SEED_DEMO` 控制启动演示数据，`DB_PASSWORD` 和 `JWT_SECRET` 配置连接与签名。部署时使用独立签名密钥及数据库密码，并关闭演示数据。
- `Role`、`Stage`、`Decision` 位于 `src/constants/workflow.py`，用于 JWT、运行响应和复核接口。
- 停止本项目用 `docker compose down`，保留数据库与计算产物命名卷。

本项目采用 MIT 许可，详见 LICENSE。
