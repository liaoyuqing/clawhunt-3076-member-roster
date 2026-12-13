# 会员名册映射器（source_type=member_roster）

把列名不定、脏值多的会员名册映射成四组目标对象：`company`、`membership`、`contact`、`account_manager`，
同一行的企业、会员资格、联系人写在同一事务里；企业名册与联系人写库前先按自然键查重，重复的复用既有记录。

工程只使用虚构数据：企业名、人名、手机号、邮箱、微信号均为编造，不对应任何真实客户或自然人。

## 目录结构

```
aliases/member_roster.yaml        列名别名表（16 类源列，未登记的列进 unmapped_columns）
synonyms/tier_synonyms.yaml       会员等级同义词 → tier_code
synonyms/industry_synonyms.yaml   行业关键词 → GB/T 4754-2017 门类代码
importers/                        通用导入框架（清洗器、别名表、映射器基类、接口桩、落库流程）
importers/mappers/member_roster.py 本单映射器 MemberRosterMapper
scripts/preview.py                预演 CLI：CSV → 逐行 JSON
scripts/compare_expected.py       逐行比对 CLI：预演结果 vs 预期答案
scripts/check_readme_coverage.py  对照表覆盖检查 CLI
scripts/import_roster.py          落库 CLI（内存接口桩，可重复导入观察幂等）
fixtures/member_roster_30rows.csv 30 行虚构名册
fixtures/member_roster_expected.json 30 行预期答案（每行一个 JSON 对象）
fixtures/member_roster_boundary_5rows.csv 5 行边界数据与对应预期答案
tests/test_member_roster.py       67 条用例（含 AC 逐条断言与参数化边界）
docs/checks/                      命令输出日志（每条 AC 一份；干净 clone 复核日志留在交付目录，不进仓库）
docs/evidence/ac5-preview.diff    AC5 逐行比对结果
```

## 依赖与安装

- Python 3.11（实测 3.11.9）
- PyYAML 6.0.4（别名表与同义词表解析）
- pytest 8.3.4（用例执行）

```
python -m pip install -r requirements.txt
```

`requirements.txt` 只含 `PyYAML==6.0.4` 与 `pytest==8.3.4`，无其它第三方依赖，无境外 SDK。

## 运行方式

```
python -m scripts.preview fixtures/member_roster_30rows.csv --out out/preview.json
python -m scripts.compare_expected --actual out/preview.json --expected fixtures/member_roster_expected.json --log out/ac5.diff
python -m scripts.check_readme_coverage fixtures/member_roster_expected.json README.md
python -m scripts.import_roster fixtures/member_roster_30rows.csv --runs 2
python -m pytest -v
```

`preview` 的默认导入日期为 2026-11-20，`--import-date` 可改；`org_id`、`site_id` 默认 `org-demo-member-space`、`site-demo-hq`，
可用 `--org-id`、`--site-id` 覆盖。`compare_expected` 逐行比对，一致时打印 `diff=0 rows=N` 并返回 0，不一致时打印统一 diff 并返回 1。

## 目标字段对照表

来源列取自 `aliases/member_roster.yaml`；同一规范键命中多个表头列时按 YAML 顺序取第一个。
规则列里的问题代码与 `importers/issues.py` 一一对应。

| 目标字段 | 来源列 | 清洗规则 |
| --- | --- | --- |
| company.org_id | 无（命令行参数） | 取 `--org-id`，默认 org-demo-member-space；本字段只承接多租户隔离，不从名册取值 |
| company.site_id | 无（命令行参数） | 取 `--site-id`，默认 site-demo-hq；与 org_id 一起写入每条目标对象 |
| company.name | 企业名称 / 公司名称 / 会员企业 / 单位名称 / 客户名称 | 去首尾空白并压缩内部空白、去零宽字符；单元格含多个名称时按 `/ 、 ; ，` 与换行拆分，只取第一个并记 COMPANY_NAME_MULTI；整格为空记 COMPANY_NAME_MISSING |
| company.uscc | 统一社会信用代码 / 信用代码 / 社会信用代码 / 税号 | 去空白、转大写；18 位、字符集在 GB 32100 允许集合内、校验码按加权模 31 计算正确才落库，否则 uscc 留空并记 USCC_INVALID |
| company.legacy_reg_no | 无 | 名册不含旧注册号；本单固定写 null，留待工商数据回填时复用该列 |
| company.industry_code | 所属行业 / 行业 / 赛道 | 取原文后按 industry_synonyms.yaml 命中关键词（最长优先）映射到 GB/T 4754-2017 门类单字母代码；未命中时该字段留空、原文进 industry_raw 并记 INDUSTRY_UNMAPPED |
| company.industry_raw | 所属行业 / 行业 / 赛道 | 保留清洗后的原文（只做空白与零宽字符清理），不做同义词替换，便于回溯映射依据 |
| company.headcount_range | 企业人数 / 规模 / 员工数 | 从自由文本取数字：区间取上限，含「以上」且不小于 200 归 200+，含「以下」取下限；结果落 1-10、11-50、51-200、200+ 四档；取不到数字时留空并记 HEADCOUNT_UNPARSED |
| membership.org_id | 无（命令行参数） | 同 company.org_id，保证企业、会员资格、联系人三张表在同一租户下 |
| membership.site_id | 无（命令行参数） | 同 company.site_id |
| membership.tier_code | 会员等级 / 会员类型 / 级别 / 套餐 | 取原文后按 tier_synonyms.yaml 命中标签或直接命中代码，统一转 ESSENTIAL、STANDARD、PREMIUM、ENTERPRISE 四个 tier_code；未命中留空并记 TIER_UNMAPPED |
| membership.joined_on | 入会日期 / 入驻日期 / 加入时间 | 支持 2023-03-01、2023/3/1、2023.03.01、2023年3月1日、20230301，统一转 date；解析失败留空并记 JOINED_ON_INVALID |
| membership.expires_on | 到期日期 / 会员到期 / 截止日期 | 与 joined_on 同一套日期解析；解析失败留空并记 EXPIRES_ON_INVALID；到期日为空是 AC3 推导的前置条件之一 |
| membership.status | 会员状态 | 只接受 active、expired、suspended、churned 四个枚举；中文同义词按固定表转换（正常/有效/在租→active，过期/已过期/到期→expired，暂停/暂停中/冻结/已暂停→suspended，流失/已流失/退租/已退租/终止/已终止→churned）；其它取值留空并记 STATUS_UNKNOWN |
| membership.status_derived | 会员状态 + 到期日期 + 导入日期 | 状态为空且到期日存在时按到期日与导入日期推导：到期日早于导入日期为 expired，否则为 active，并置 status_derived=true；到期日为空时留空并记 STATUS_UNDERIVABLE；状态非空时不推导，status_derived=false |
| contact.org_id | 无（命令行参数） | 同 company.org_id |
| contact.site_id | 无（命令行参数） | 同 company.site_id |
| contact.name | 联系人 | 按 `/ 、 ; ； ，` 与换行拆分多值单元格，逐段去空白；每段生成一条 contact；单元格只有手机或邮箱没有姓名时记 CONTACT_NAME_MISSING 且不生成联系人 |
| contact.title | 职务 | 与姓名按下标一一配对，拆分规则同上；片段数少于姓名数时多出的联系人该字段留空，不做猜测填充 |
| contact.mobile | 手机 | 与姓名按下标一一配对；先去空格、短横线、全角括号，去掉 +86 前缀，只保留 1[3-9] 开头的 11 位号码，其它一律留空并记 MOBILE_INVALID；号码数与姓名数不等时记 CONTACT_SPLIT_MISMATCH |
| contact.email | 邮箱 | 与姓名按下标配对；小写化后做基本格式校验，不合法留空并记 EMAIL_INVALID |
| contact.wechat_id | 微信号 | 与姓名按下标配对；只做空白清理，保留原样，不做格式猜测 |
| contact.is_primary | 联系人（拆分位置） | 不取自源列：单元格里第一个联系人为 true，其余为 false |
| account_manager.account_manager_user_id | 客户经理 / 运营对接人 / 招商负责人 | 只按姓名精确匹配员工目录（StaffDirectoryAPI），不做模糊匹配、不做同音纠正；命中写员工 user_id，未命中该字段留空并记 STAFF_UNMATCHED |

## 问题代码表

| 问题代码 | 触发条件 | 受影响字段 |
| --- | --- | --- |
| CONTACT_SPLIT_MISMATCH | 联系人姓名个数与手机号个数不等 | contact.mobile |
| STAFF_UNMATCHED | 客户经理姓名在员工目录中不存在 | account_manager.account_manager_user_id |
| USCC_INVALID | 统一社会信用代码长度、字符集或校验码不合法 | company.uscc（自然键回落到企业名称） |
| TIER_UNMAPPED | 会员等级不在同义词表内 | membership.tier_code |
| STATUS_UNKNOWN | 会员状态非空但不是四个枚举的任何同义词 | membership.status |
| STATUS_UNDERIVABLE | 会员状态为空且到期日期为空，无法推导 | membership.status |
| HEADCOUNT_UNPARSED | 企业人数取不到数字 | company.headcount_range |
| INDUSTRY_UNMAPPED | 行业未命中门类关键词 | company.industry_code |
| JOINED_ON_INVALID | 入会日期无法解析 | membership.joined_on |
| EXPIRES_ON_INVALID | 到期日期无法解析 | membership.expires_on |
| MOBILE_INVALID | 手机号清洗后不是 11 位有效号码 | contact.mobile |
| EMAIL_INVALID | 邮箱格式不合法 | contact.email |
| COMPANY_NAME_MULTI | 企业名称单元格含多个名称 | company.name（只取第一个） |
| COMPANY_NAME_MISSING | 企业名称单元格为空 | company 与 membership 不生成 |
| CONTACT_NAME_MISSING | 有手机或邮箱但没有联系人姓名 | contact 不生成 |

## 别名表与同义词表

- `aliases/member_roster.yaml`：16 类源列，每类列出客户口径的多种表头写法；表头里没有登记的列不静默丢弃，进 `unmapped_columns` 一并返回。
- `synonyms/tier_synonyms.yaml`：四个 tier_code 各自的标签集合，标签命中或代码直接命中都能转码。
- `synonyms/industry_synonyms.yaml`：按 GB/T 4754-2017 门类整理的关键词集合，命中最长关键词；未命中保留 `industry_raw`。

两张 YAML 都带 `version` 字段；客户口径新增写法时只追加不改动既有条目，便于回溯历史映射结果。

## 对接点

`importers/ports.py` 定义四个接口桩的协议，S2-CRM、S2-IAM 就绪后按同名方法替换实现即可，映射器与落库流程不改：

- `CompanyAPI.find_id_by_match_key(org_id, match_key)` / `create(...)`：企业查重与创建
- `MembershipAPI.find_id(company_id, tier_code, joined_on)` / `create(...)`：会员资格查重与创建
- `ContactAPI.find_id(company_id, mobile, name)` / `create(...)`：联系人查重与创建
- `StaffDirectoryAPI.find_user_id_by_name(org_id, name)`：员工目录精确姓名匹配
- `UnitOfWork.transaction()`：按行开事务，异常时企业、会员资格、联系人三张表一起回滚

四张业务表统一带 `id(UUID)`、`org_id`、`site_id`、`created_at`、`created_by`、`updated_at`、`deleted_at`；日期存 date，不做时区偏移。

## 逐条测试与预期输出

| 命令 | 覆盖的 AC | 预期输出 | 证据日志 |
| --- | --- | --- | --- |
| `python -m scripts.check_readme_coverage fixtures/member_roster_expected.json README.md` | AC1 | `target_fields=24`、`covered=24 missing=0`、退出码 0 | docs/checks/ac1-readme-coverage.log |
| `python -m pytest tests/test_member_roster.py -v -k contact_split` | AC2 | `1 passed, 66 deselected` | docs/checks/ac2-contact-split.log |
| `python -m pytest tests/test_member_roster.py -v -k status_derived` | AC3 | `1 passed, 65 deselected` | docs/checks/ac3-status-derived.log |
| `python -m pytest tests/test_member_roster.py -v -k staff_unmatched` | AC4 | `1 passed, 65 deselected` | docs/checks/ac4-staff-unmatched.log |
| `python -m scripts.preview fixtures/member_roster_30rows.csv --out out/preview.json` 后接 `python -m scripts.compare_expected --actual out/preview.json --expected fixtures/member_roster_expected.json --log docs/evidence/ac5-preview.diff` | AC5 | `rows=30`、`skipped_rows=0`，比对打印 `diff=0 rows=30`，退出码 0 | docs/checks/ac5-preview-run.log、docs/checks/ac5-compare.log、docs/evidence/ac5-preview.diff |
| `python -m pytest -v` | 全量回归 | `67 passed` | docs/checks/pytest-full.log |

## 事务、幂等与失败长相

- 一行一个事务：企业、会员资格、联系人写完才提交；中途抛异常时三张目标表恢复到事务前快照，不产生半条会员（`tests/test_member_roster.py::test_transaction_rolls_back_whole_row`）。
- 幂等：自然键为 `uscc:<信用代码>`，信用代码无效时回落到 `name:<企业名称归一化>`；同一文件重复导入按自然键复用既有 id，三张表行数不变（`test_reimport_is_idempotent_by_natural_key`）。
- 整行全空跳过并计入 `skipped_rows`，不计入问题代码。
- 企业名称缺失或全空时不生成 company 与 membership，只保留联系人线索并记问题代码。
- 手机号清洗只去空格与短横线、去 +86 前缀，不做运营商号段重写、不补位。

## 已知边界

- 员工目录只做精确姓名匹配：同名不同人、姓名带空格、别字都落到 STAFF_UNMATCHED，宁可留空也不误挂。
- 联系人按单元格出现顺序配对，不做「谁是谁的备用号」推断；条数不等时记 CONTACT_SPLIT_MISMATCH 并按序尽量配对。
- 行业映射只到门类（单字母），不细分到大类/中类；需要更细粒度时扩充 industry_synonyms.yaml。
- legacy_reg_no 本单固定为 null，名册未提供旧注册号列。
