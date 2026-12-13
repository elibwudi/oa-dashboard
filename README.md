# OA Dashboard · 校务运行分析看板

用流程实例和审批工作项分析学校 OA 的业务量、办结耗时与待办分布。浏览器只查询本机快照。首次启动自带合成数据，可以在没有 SQL Server 的电脑上试用全部分析页面。

![演示数据下的领导总览](docs/images/overview.png)

| 页面 | 可以回答的问题 |
| --- | --- |
| 领导总览 | 这段时间发起和办结了多少流程？发起量集中在哪些模板和部门？ |
| 流程监控 | 哪些节点积压了较多工作项？最久的一项等了多久？ |
| 部门效能 | 哪些部门发起业务，哪些部门承担办理工作？ |
| 人员效能 | 匿名办理人的已办量、待办量和平均历时如何分布？ |
| 数据同步 | 当前数据截至何时？最近一次提取是否成功？如何恢复初始快照？ |

## 快速启动

以下命令在 Windows PowerShell 中执行。开发与验证环境使用 Python 3.12、Node.js 24、npm 和 Git。建议使用普通 Windows 账户。

```powershell
git clone https://github.com/elibwudi/oa-dashboard.git
Set-Location oa-dashboard
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\启动看板.cmd
```

出现 `Uvicorn running` 后，访问 [本机看板](http://127.0.0.1:8000/)。页面右上角应显示 **演示数据**。以后直接运行 `启动看板.cmd`，结束时使用 Ctrl+C 或双击 `停止看板.cmd`。

**首次验收**　选择 2025 年 6 月 1 日至 30 日，不筛选部门。演示样例应显示发起 11 件、办结 9 件、平均办结耗时 29 小时、待审批工作项 4 项，涉及 3 条流程。将区间缩短到 6 月 29 日，期间发起量变为 0，快照时点的待办仍为 4 项。[查看计算过程](docs/metrics.md)

## 使用自己的数据

| 目标 | 操作 |
| --- | --- |
| 只体验页面 | 保留默认设置，无需账号或数据库 |
| 使用已有快照或本地还原库 | 根据[部署说明](docs/operations.md#本地初始快照)设置数据目录和截至时间 |
| 每日从 SQL Server 同步 | 在受控主机准备只读账号，按[同步与回退流程](docs/operations.md#连接-sql-server)先手动核对 |
| 调试或二次开发 | 参阅[架构、接口与测试](docs/development.md) |

> [!IMPORTANT]
> 当前版本仅供受控主机本地使用，监听 `127.0.0.1:8000`。未实现用户登录、部门授权或企业微信认证。同机用户可能访问数据与同步配置。请勿将服务暴露到校园网或公网。

## 工程结构

```text
backend/               FastAPI 接口、统计计算、快照校验与同步调度
frontend/              Vue 3、ECharts、Vite 页面与构建配置
ops/                   SQL Server 权限检查、只读提取与对账脚本
examples/              手工构造的两份 CSV 样例
tests/                 指标、接口、同步和失败恢复测试
docs/                  部署、数据定义与开发指南
settings.example.json  本地快照配置示例
```

当前 SQL 适配蓝凌 EKP 的一组流程表。接入其他版本前请核对表名、字段和状态含义。仓库不包含 OA 安装程序、供应商代码包、数据库备份、真实业务记录或凭据。
