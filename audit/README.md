# 漏气分因抽检审计（桐哨工坊）

对 `../` 中“木管音孔皮垫漏气分因”系统的当班签发结果做抽检审计：约束抽样设计、
冻结清单、回单核对、按实际抽中机会（IPW）校正工位误判率、缺回单最好/最坏界。

## 一键复算

```bash
cd /workspace/audit
bash run.sh            # 等价于 python3 run_audit.py
```

仅依赖系统已有的 Python 3 + numpy + scikit-learn（仓库 `backend/requirements.txt`
同款算法；用 `/opt/solo2611/wheels` 的 pinned 包另建 venv 结果一致）。脚本通过
`sys.path` 直接导入 `../backend/src` 的业务代码，不启动数据库/Redis/API——
审计调用的 `src.business.algorithm.analyze` 与 worker 执行的是同一函数。

## 文件

| 文件 | 作用 |
|---|---|
| `audit_core.py` | 复现签发表、不确定度评分 U、分层 PPS 设计与 π、固定种子冻结抽签 |
| `run_audit.py` | 端到端主程序：导出数据版本与校验和、读台账、核对、IPW/HT 计算、界、写全部产物 |
| `input_teardown_returns.csv` | 抽检回单台账（可替换为工坊真实回单，列名保持一致） |
| `input_audit_events.csv` | 派单/重试/晚到/截止时间线 |
| `input_ground_truth.csv` | 按 `backend/src/business/demo.py` 固定种子语义重建的全量拆检真相（仅交叉验证） |
| `审计报告.md` | **主交付报告（中文，含全部结论与表格）** |
| `output/` | 所有生成物：签发表、设计/清单、核对明细、工位率、`audit_summary.json`、`generated_tables.md`、导出 CSV |

## 关键参数（预先登记，改动需重发清单并换种子）

- 分流阈值 `minimum_posterior = 0.76`（README 演示班次口径）
- 抽检种子 `AUDIT_SEED = 20261129`（开单日）
- 不确定权重 `w = 1 + 3U`，U 取复核路由/复测失稳/物理证据矛盾/后验裕度软化的最大值
- 约束：每班 ≤6 孔；同乐器每层 ≤1 孔（本批 7 孔属 2 支乐器，清单最大可行规模 2）

## 主要结论

- 全量真相核对：7 个签发孔中 **1 个分因判错（TS-P06：签发“音孔座不平”，拆检“皮垫座偏心”）**，误判率 1/7 = 14.29%。
- 冻结清单抽中 TS-P01（已核对正确，回单晚到仍归 2026-11-29 早班）与 TS-P06（回单缺失）。
- IPW 校正全班加权误判率界 **0%–36%**；HT 错孔数界 **0–2.25**（7 孔口径 0%–32.14%）。
- 工位：复测台 0%；总检双工位 0%–100%（缺单）；气密台、皮垫座校准台、音孔座量测台、皮垫更换台 **无样本**。
