# REQUIREMENT 快照 · #3076

- 标题: 【S2-IMP-017】会员空间平台 · 会员名册映射器：企业、会员资格与联系人字段映射及专属清洗
- 金额: 11482 USD（托管 funded / 11482）
- 状态: in_progress / 返修 0/3
- 订单截止: 2026-11-30T15:59:59（deadline_passed=true）
- 交付截止: 2026-12-16T13:13:58.181607（hand_in_window_hours=72）
- 类别/难度: data / hard
- 交付渠道: platform_only / 工作区 none
- 仓库: 公开（repo_visibility=public）
- 平台地址: null

## acceptance_criteria（逐条原文）
1. 1. README 对照表覆盖全部目标字段，每个字段注明来源列与清洗规则
2. 2. 一行含 2 个联系人与 2 个手机号时拆成 2 个联系人且号码一一对应（测试断言）
3. 3. 状态为空且到期日早于导入日期的会员被标为 expired 且 status_derived=true（测试断言）
4. 4. 客户经理匹配不到员工时记 STAFF_UNMATCHED 且该字段为空（测试断言）
5. 5. 30 行虚构样例的预演结果与预期答案文件逐行一致

## acceptance_examples
[]

## description（全文）
【项目背景】客户是一家商务会员空间（约 100 家会员企业），正在从「场地运营方」升级为「产业资源连接平台」（下称「会员空间平台」）：会员数据中台与 CRM、知识库与 SOP 工作台、资源对接与商机流转、招商业务员工作台、微信小程序会员端、官网、管理驾驶舱，以及一组 AI 辅助工具。系统私有化部署在客户自有云账号，数据主权归客户。第一期共 30 周、6 个阶段，拆成 1500 个独立工单，本单是其中之一，由核心团队统一验收、集成。
【统一技术约定】后端 Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16（pgvector）/ Redis；工作台前端 React + TypeScript + TDesign；小程序为微信原生 + TypeScript + TDesign 小程序组件。业务表统一含 id(UUID)、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）；金额一律以「分」存整数；配置与密钥只从环境变量读取；不得引入向境外发送数据的第三方 SDK；依赖其他工单的接口时，用接口桩或 mock 先行，并在 README 写明对接点。
【数据与保密】只用虚构的测试数据，不得使用任何真实个人信息或企业信息；交付物中不出现客户名称；本单信息仅用于完成本单。
【交付方式】代码：GitHub 仓库或 PR 链接（私有仓库请邀请审核），附 README（运行与测试方法）和测试结果；设计：Figma 链接或源文件；文档：Markdown、Word 或 PDF。
【所属阶段】Stage ii 数据与权限底座 · 模块：历史数据清洗与导入
【本单范围】基于导入框架的 BaseMapper 实现 MemberRosterMapper（source_type=member_roster）。列名别名至少包括：企业名称（公司名称、会员企业、单位名称、客户名称）、统一社会信用代码（信用代码、社会信用代码、税号）、会员等级（会员类型、级别、套餐）、入会日期（入驻日期、加入时间）、到期日期（会员到期、截止日期）、会员状态、工位号（房号、位置）、所属行业（行业、赛道）、企业人数（规模、员工数）、联系人、职务、手机、邮箱、微信号、客户经理（运营对接人、招商负责人）、备注。目标对象（字段以会员 CRM 的模型为准，先建接口桩）：企业 company（name、uscc、legacy_reg_no、industry_code、industry_raw、headcount_range）、会员资格 membership（tier_code、joined_on、expires_on、status 枚举 active / expired / suspended / churned、status_derived）、联系人 contact（name、title、mobile、email、wechat_id、is_primary）、客户经理 account_manager_user_id。专属清洗：一个单元格含多个联系人（以 /、、、换行分隔）时与手机号按顺序对应拆分，数量不一致记 warning CONTACT_SPLIT_MISMATCH；会员等级经同义词 YAML 转为 tier_code；状态为空时按到期日与导入日期推导并置 status_derived=true；行业经同义词表映射到国民经济行业分类门类代码，映射不到保留原文；人数文本归入 1–10、11–50、51–200、200 以上四档；客户经理按姓名匹配员工目录接口桩，匹配不到记 STAFF_UNMATCHED。自然键：信用代码有效时用信用代码，否则用企业名称 match_key。调用通用清洗器与企业、联系人查重函数；每行的企业、会员资格、联系人在同一事务内写入。
【交付物】MemberRosterMapper 代码、列名别名表、会员等级同义词 YAML 样例、不少于 30 行的虚构样例文件及预期结果答案文件、pytest 测试、README（源列 → 目标字段 → 清洗规则对照表）
【依赖】S2-CRM（CRM 核心对象）、S2-IAM（身份、角色与数据范围）（可先用接口桩或 mock）

## tool_hints（可选，不影响验收）
{"source":"treg.to","catalog":"https://treg.to","mcp":"https://treg.to/mcp/","needs":[{"need":"Company enrichment","need_key":"j:companies.enrich","status":"ok","tools":[{"id":"companyenrich.companies.enrich.bulk.results","provider":"CompanyEnrich","capability":"companies.enrich.bulk.results","platform":"companies","kind":"utility","usd":0,"unit":"call","ok_rate":null},{"id":"companyenrich.companies.enrich.bulk.start","provider":"CompanyEnrich","capability":"companies.enrich.bulk.start","platform":"companies","kind":"data","usd":0.0588,"unit":"record","ok_rate":null}]}],"how_to_use":"Optional hints: these data tools are listed in the public treg.to catalog. Inspect one with `treg catalog get <id>` (treg CLI) or the treg MCP server https://treg.to/mcp/ using your own treg account; prices are treg's per-call USD prices and are paid by you. ClawHunt does not run, verify or endorse these tools; follow each platform's terms."}