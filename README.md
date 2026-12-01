# 施工作业日志台

施工员、监理和项目经理协同填报每日作业日志、核对工序验收、追踪材料进场与设备调度。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 作业日志 | `daily_log` | 日志 | 施工日期、施工部位、作业内容 |
| 材料进场 | `material_in` | 材料进场 | 材料名称、规格型号、进场数量 |
| 设备调度 | `equipment` | 设备 | 设备名称、设备型号、调度时间 |
| 工序验收 | `inspection` | 工序验收 | 工序名称、验收日期、验收结果 |
| 安全检查 | `safety` | 安全检查 | 检查日期、检查部位、隐患描述 |
| 班组登记 | `worker` | 班组 | 班组名称、值班日期、出勤人数 |
| 砼浇筑记录 | `concrete` | 砼浇筑 | 浇筑部位、浇筑方量、配合比编号 |
| 钢筋验收 | `rebar` | 钢筋验收 | 验收部位、规格等级、绑扎间距 |
| 模板拆除 | `formwork` | 模板拆除 | 拆除部位、浇筑日期、养护天数 |
| 检测报告 | `test_report` | 检测报告 | 报告编号、检测项目、检测结果 |
| 变更签证 | `change_order` | 变更签证 | 变更内容、变更原因、工程量增减 |
| 气象观测 | `weather_log` | 气象观测 | 观测时间、温度读数、风速等级 |
| 余料退场 | `material_out` | 余料退场 | 材料名称、退场数量、退场原因 |
| 节点计划 | `milestone` | 节点计划 | 节点名称、计划日期、实际日期 |
| 现场影像 | `photo_log` | 现场影像 | 拍摄日期、拍摄部位、影像描述 |
| 分包管理 | `subcontractor` | 分包管理 | 分包单位、承包范围、进场日期 |
| 工器具领用 | `tooling` | 工器具 | 工具名称、规格型号、领用数量 |
| 止水节点 | `water_stop` | 止水节点 | 节点部位、止水材料、施工日期 |
| 整改记录 | `rectify` | 整改记录 | 整改事项、责任班组、整改期限 |
| 竣工移交 | `completion` | 竣工移交 | 移交项目、移交日期、接收单位 |

## 楼层交接视图（工序验收的按分区领取入口）

工序验收新增专用视图 `/handover`（左侧导航「楼层交接」，或工序验收页右上角
「楼层交接视图（按分区领取）」）。监理按**楼层 + 分区**从该分区**已确认**的
砼浇筑记录中领取待验工序，生成唯一的**分区交接凭据**，并在同一份凭据上完成
出场核验、撤回补正、区段先行开工与整区签认。

场景种子（砼浇筑记录，初始均为「待确认」）：

| 编号 | 楼层/分区/区段 | 说明 |
| --- | --- | --- |
| C17 | B2 / 北 / 东段 | 监理领取后登记核验，随后被撤回，由 C20 补正替代 |
| C18 | B2 / 北 / 西段 | 未变化，原核验持续有效，并支撑西段独立先行开工 |
| C19 | B2 / 北夹层 / 夹层 | 独立分区，不进入 B2-北 的交接或补正清单 |
| C20 | B2 / 北 / 东段 | C17 撤回后凭凭据登记的补正记录，须重新补核，不沿用 C17 核验 |

核心规则（全部在 `backend/app/services/handover.py`）：

- 领取只归集 `zone_key` 精确匹配且状态为「已确认」的浇筑记录；同楼层其他分区
  （如 B2-北夹层的 C19）不计入。
- 同一分区同一未完成轮次同时只有一份「进行中」可签认凭据；重复领取复用原凭据，
  撤回一条记录不会额外开放领取；签认后再次领取才开启新一轮（凭据序号递增）。
- 逐项核验保存在凭据清单上；砼记录撤回后，旧核验标记失效、项状态变为
  「依据撤回/依据缺失」；替代记录为「待补核」且不复制旧核验；未变记录（C18）
  的核验继续可用。
- 签认要求所有有效依据均有可用核验；回执 `QSR-…` 固化实际采用的浇筑编号
  （本场景为 C18、C20）与核验快照，事后补录不改变回执引用；签认同时在
  工序验收模块留痕一条「已确认」记录（登记编号=回执号）。
- 区段开工按凭据清单中的「区段」匹配：有已核验有效依据的区段可
  「准予先行开工」，授权范围仅限该已核验区段，不代替整区签认；
  也可登记「等待整区材料」。C20 覆盖的东段在补核前核查/申请均被拦截。
- 砼浇筑可凭凭据登记补正：`POST /api/handover/corrections`
  （或通用动作 `POST /api/concrete/{id}/actions`，
  `{"action":"登记补正","params":{...}}`），补正记录的楼层/分区/区段沿用
  被退回条目，替代编号同步进交接视图。

专用接口（路由 `backend/app/routers/handover.py`，先于通用资源路由注册）：

```text
GET  /api/handover/zones                       楼层/分区聚合与可领取状态
GET  /api/handover/view?zone_key=B2-北         视图 bundles（凭据/清单/回执/开工申请/池）
POST /api/handover/credentials                 领取/复用凭据 {floor,zone 或 zone_key,claimant}
GET  /api/handover/credentials?zone_key=...     凭据清单（核对凭据数）
GET  /api/handover/credentials/{no}            凭据详情（逐项投影实时状态）
POST /api/handover/credentials/{no}/verifications 登记出场核验 {code,result,detail,verifier}
POST /api/handover/credentials/{no}/sync       同步砼侧补正链路
POST /api/handover/credentials/{no}/sign        整区签认，返回固化回执
GET  /api/handover/receipts[?zone_key=...]     回执清单
GET  /api/handover/receipts/{receipt_no}       回执详情
GET  /api/handover/start-eligibility?zone_key=&segment=   区段开工可行性核查
POST /api/handover/start-requests              提交开工申请（可带 decision）
POST /api/handover/start-requests/{no}/decide  先行开工 approve_partial / 等待整区 hold
POST /api/handover/corrections                 砼浇筑凭凭据登记补正
```

工序验收的通用动作通道也带了同名参数化别名（如
`POST /api/inspection/1/actions {"action":"领取交接凭据","params":{"zone_key":"B2-北"}}`、
`登记核验`、`签认交接凭据`、`区段开工核查`、`提交区段开工`），与专用路由共用同一领域服务。

### 一键验收脚本

`scripts/e2e_handover.py`（仅标准库）按任务给定顺序驱动完整链路并逐项断言
（93 项检查）：先只确认 C19 验证 B2-北 不可领取 → 确认 C17/C18 并领取、
保存两项核验 → 撤回 C17、凭凭据登记并确认 C20、原凭据签认被拦截且视图只待
补核 C20 → 西段凭 C18 先行、东段（C20 覆盖区）被拒 → 补核 C20 后签认，
回执采用 C18+C20 且事后补录不改引用 → 同区重复领取核对凭据数 →
C19/夹层隔离与通用补正动作路径。

```bash
# 终端 1：启动后端（使用默认 runtime/workbench.sqlite3，首次自动建库播种）
cd backend && ./run.sh
# 终端 2：运行验收
python3 -I scripts/e2e_handover.py http://127.0.0.1:8000
```

需要重置场景时，停止后端并删除 `backend/runtime/workbench.sqlite3` 后重启即可
（种子数据会重新写入 C17/C18/C19 为「待确认」）。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
