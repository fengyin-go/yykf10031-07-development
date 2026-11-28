# 非遗传承协作台

传承人、保护单位和文旅主管协同登记非遗项目、跟踪传承活动、组织展演评估并管理传习基地。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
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
| 项目登记 | `item_registry` | 非遗项目 | 项目名称、所属类别、保护级别 |
| 传承人管理 | `inheritor` | 传承人 | 姓名、传承项目、认定级别 |
| 传习活动 | `teaching_activity` | 活动记录 | 活动主题、主讲传承人、参训人数 |
| 展演组织 | `exhibition` | 展演计划 | 展演名称、参展项目、举办日期 |
| 传承评估 | `evaluation` | 评估记录 | 评估对象、评估指标、评估得分 |
| 技艺建档 | `skill_archive` | 建档记录 | 技艺名称、所属项目、记录形式 |
| 传习基地 | `workshop` | 基地 | 基地名称、依托单位、传习项目 |
| 扶持申报 | `grant_apply` | 申报单 | 申报项目、申报主体、申请金额 |
| 突发应对 | `event_emergency` | 应对记录 | 涉及项目、突发事件、发生时间 |
| 宣传报道 | `media_coverage` | 报道记录 | 报道主题、媒体名称、报道类型 |
| 交流访问 | `exchange_visit` | 访问记录 | 来访单位、交流主题、来访日期 |
| 文创开发 | `product_dev` | 文创产品 | 产品名称、设计来源、开发单位 |
| 学术研究 | `research` | 研究成果 | 研究课题、研究对象、研究人员 |
| 数字化采集 | `digitization` | 采集单 | 采集对象、数据类型、采集设备 |
| 民俗节庆 | `festival` | 节庆记录 | 节庆名称、举办地区、举办时段 |
| 青年培养 | `young_talent` | 学员 | 学员姓名、学习项目、指导教师 |
| 保护区域 | `site_protection` | 区域记录 | 区域名称、覆盖村寨、核心技艺 |
| 国际合作 | `internation` | 合作记录 | 合作方、合作主题、合作形式 |
| 社会捐赠 | `donation` | 捐赠记录 | 捐赠方、捐赠内容、评估价值 |
| 巡查记录 | `patrol_log` | 巡查记录 | 巡查区域、巡查项目、巡查日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`；纯前端保留
  `frontend/src/domain/<模块>.ts`，用于承载真实业务差异。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 批量学员签到

传习活动审核只能按主讲教师粗粒度追加学员进度，实际出席由批量签到单独入账
（`backend/app/services/attendance.py`，进程内签到台账）：

- `POST /api/teaching_activity/{id}/attendance`：老师整批提交签到，逐人校验
  参训资格（师生关系、班籍状态）并返回逐人回执；只有资格通过且实际出席者
  才形成有效课次，写入青年培养档案的「有效课次」。
- 断线重复提交按 `client_token`（缺省时按同活动+同名单报文指纹）幂等受理，
  回执始终关联第一次受理编号（`QD-日期-序号`，逐人回执加 `-R序号`）。
- `GET /api/teaching_activity/{id}/attendance`：活动工作台的学员出席列表。
- `POST /api/attendance/{sheet_no}/supplement`：换班确认后在原签到单为个别
  学员补记，不重录其他人；同活动补记不重复计次。
- `POST /api/young_talent/{id}/confirm-transfer`：保护单位确认换班，恢复在班。
- `GET /api/young_talent/{id}/attendance`：考核员核实签到回执与可用有效课次，
  未出席（如档案在册但没来上课的学员）始终为零。


