# OpenInsure 技术调研与 Azure 依赖专项源码审计

- 调研日期：2026-12-24
- 仓库：[urosstojkic/openinsure](https://github.com/urosstojkic/openinsure)
- 审计分支：main
- 审计基准：[3da66ad7c99614f17d9bb3d68168ab6a2ec101d6](https://github.com/urosstojkic/openinsure/commit/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6)
- 项目版本：0.1.0
- 许可证：AGPL-3.0-only（以仓库 LICENSE 和 pyproject.toml 为依据）
- 文档性质：截至本轮对话的项目调研、静态源码审计和二次开发建议汇总

> **证据边界：**前序审计获取了仓库文件清单（645 个文件），通过 GitHub 接口读取 247 个相关源码、迁移和配置文件，随后补充检查了部分测试源码。本报告整理前序已获得的证据，不代表每一个仓库文件及每条执行路径均已经验证。未运行完整测试套件，未连接作者的 Azure 资源，也未在真实生产保险环境验证。文中“已实现”指源码存在实际实现，不等于生产可用；改造建议和工期为工程判断，不是作者声明或实测结果。

## 目录

1. [核心结论](#1-核心结论)
2. [项目定位与使用场景](#2-项目定位与使用场景)
3. [运行方法与现有架构](#3-运行方法与现有架构)
4. [数据库专项审计](#4-数据库专项审计)
5. [AI 模型调用与 Agent Runtime](#5-ai-模型调用与-agent-runtime)
6. [工作流编排专项审计](#6-工作流编排专项审计)
7. [知识库与 RAG 专项审计](#7-知识库与-rag-专项审计)
8. [保险业务服务专项审计](#8-保险业务服务专项审计)
9. [文档 OCR 与对象存储](#9-文档-ocr-与对象存储)
10. [认证、权限与 MCP](#10-认证权限与-mcp)
11. [消息服务与领域事件](#11-消息服务与领域事件)
12. [部署和依赖解耦](#12-部署和依赖解耦)
13. [私有化目标架构](#13-私有化目标架构)
14. [工程量及实施路线](#14-工程量及实施路线)
15. [验收与风险](#15-验收与风险)
16. [源码索引与最终评价](#16-源码索引与最终评价)

## 1. 核心结论

OpenInsure 是一个具备真实保险核心业务代码、以 Microsoft Azure 为基础设施、以 Microsoft Foundry 为主要 AI Agent 运行环境的开源保险平台。它不是简单的行业聊天机器人，也不是仅修改数据库连接和模型 API Key 就能完整私有化部署的成熟保险系统。

| 能力 | 源码结论 | 二次开发判断 |
|---|---|---|
| 保险领域模型、业务规则 | 已有真实实现 | 重点保留 |
| 核心数据持久化 | SQL Repository 真实存在，主要绑定 Azure SQL | 增加 PostgreSQL 适配 |
| 全部业务持久化 | 若干服务仍采用模块级内存对象 | 必须补齐 |
| 模型调用 | 真实调用 Foundry 托管 Agent，而不是通用模型 API | 增加独立 Runtime 和 Provider |
| 多 Agent 编排 | 本地存在两条编排路径 | 保留、整合并修复 |
| 知识库、RAG | 结构化知识和搜索适配，向量链路不完整 | 替换 Azure 并补齐检索能力 |
| OCR、对象存储 | Azure 服务适配真实存在，本地能力有限 | PaddleOCR/MinerU、MinIO |
| 消息 | Event Grid/Service Bus 适配已存在，可靠投递及消费者仍待完善 | RabbitMQ + Outbox |
| 身份认证与 RBAC | 真实 API Key/JWT 验证及业务授权；前端主要为演示角色切换 | OIDC + Keycloak |
| 完全独立私有化 | 尚未完成 | 有改造价值，但需验证 |

**关键区分：数据库结构已较丰富，不等于业务全部落库；Agent Prompt 和编排已存在，不等于本地推理 Runtime 已完备。**

## 2. 项目定位与使用场景

项目面向保险核心业务、MGA（管理总代理）及保险公司运营，当前业务知识和示例主要围绕网络安全责任险展开，也有财产险定价和其他产品数据。扩展至车险、寿险、健康险等其他险种，必须重新评估数据模型、条款、产品、监管及精算规则。

| 场景 | 典型流程 | 可复用资产 |
|---|---|---|
| 投保预审 | 接收申请、抽取资料、风险分类、是否转核保 | Submission、Triage Prompt、静态知识 |
| 核保报价 | 风险评估、相似客户、费率因子、授权判断 | RatingEngine、Underwriting Prompt、Authority |
| 保单管理 | 签发、批改、续保、取消、恢复 | Policy Lifecycle、Repository |
| 理赔 | 首次损失通知 FNOL、保障验证、准备金、赔付记录、结案 | Claims Service、Claims Processing |
| 再保险 | 分保、摊回、报表 | Reinsurance 计算及仓储 |
| 精算 | 损失发展三角、IBNR、费率充足性 | Actuarial Service |
| 合规与审计 | AI 决策记录、业务权限、人工升级、监管报告草稿 | Compliance、Audit、RBAC |
| 知识辅助 | 查询承保指南、保障规则、理赔先例、监管知识 | Knowledge Agent、知识 YAML |
| 外部智能体 | 通过 MCP 调用保险 REST API | FastMCP Tools |

实际业务动作必须由经过授权、校验及事务处理的应用服务执行。AI 输出不能直接视为有效报价、保单签发或理赔支付。

## 3. 运行方法与现有架构

### 3.1 技术栈

- Python >= 3.12、FastAPI、Pydantic、Uvicorn、structlog、tenacity。
- React Dashboard、Vite、Nginx。
- Azure SQL / pyodbc、Cosmos DB、Azure AI Search、Blob Storage。
- Microsoft Foundry Agent Service、Azure Document Intelligence。
- Event Grid、Service Bus、Entra ID、Azure Monitor。
- FastMCP、HTTPX、Docker Compose、Azure Bicep。

### 3.2 本地试用

以下为基于仓库配置的开发运行方式示例，并未在此次审计中实测：

```powershell
git clone https://github.com/urosstojkic/openinsure.git
cd openinsure
git checkout 3da66ad7c99614f17d9bb3d68168ab6a2ec101d6
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
$env:OPENINSURE_STORAGE_MODE = "memory"
$env:OPENINSURE_DEBUG = "true"
uvicorn openinsure.main:app --host 127.0.0.1 --port 8000
```

另开终端，在 dashboard 目录安装依赖后运行项目开发脚本（先核对 package.json），开发代理默认指向本地 8000 端口；通常可通过 3000 端口访问 Dashboard，通过后端 /docs 查看 OpenAPI。

- memory 模式适合观察业务流程；重新启动会丢失内存数据。
- debug 且 memory 时会初始化示例数据。
- Foundry 未配置时，部分业务服务使用规则或默认值，不能据此评价 AI 推理能力。
- 仓库提供 Docker Compose，但必须先修正 dashboard/nginx.conf 中写死的作者 Azure 后端地址，否则界面可能请求远程服务。
- 生产不得使用默认开发角色或无签名 JWT 验证模式。

### 3.3 架构

```mermaid
flowchart TD
    A[React Dashboard] --> B[FastAPI REST API]
    M[External Agent / MCP] --> B
    B --> C[保险 Business Service]
    B --> W[本地 Workflow Engine]
    C --> D[Repository Factory]
    C --> E[Foundry Agent Client]
    W --> E
    D --> F[InMemory Repository]
    D --> G[Azure SQL Repository]
    E --> H[Foundry Agent Service]
    H --> I[LLM / Instructions / Tools]
    C --> J[Cosmos DB / Azure AI Search]
    C --> K[Blob / Document Intelligence]
    C --> L[Event Grid / Service Bus]
```

核心业务、Repository 抽象及工作流编排在本地，真实 Agent 推理主要委托给 Foundry。不要将业务编排器与模型推理 Runtime 混为一谈。

### 3.4 目录

```text
src/openinsure/
  api/             REST API
  agents/          Agent 类、Foundry Client、Prompt、Orchestrator
  domain/          领域模型、聚合根、状态机、事件
  services/        保险业务服务及工作流
  infrastructure/  数据库、仓储、搜索、存储、消息适配
  compliance/      决策与审计相关类型
  rbac/            身份、角色、授权
  mcp/             FastMCP 服务
  config.py
  main.py
src/scripts/       数据迁移、云 Agent 和知识库部署
dashboard/         前端
infra/             Azure Bicep
knowledge/         保险知识资料
tests/             测试
```

## 4. 数据库专项审计

### 4.1 基础设施逐文件

| 文件（src/openinsure/） | 实际实现 | Azure 耦合 | 改造难度 |
|---|---|---|---|
| infrastructure/repository.py | Repository 基类与异常 | 低 | 低 |
| infrastructure/factory.py | 基于 storage_mode 的 Repository 和 Adapter 创建 | 中 | 低 |
| infrastructure/database.py | pyodbc、连接池、异步封装、事务、重试、Azure Token | 高 | 高 |
| infrastructure/auto_migrate.py | 按 SQL 文件自动迁移，以迁移名称记录历史 | 高 | 中 |
| infrastructure/seed_data.py | 样例业务数据 | 低 | 低 |
| config.py | OPENINSURE_ 环境变量配置 | 中 | 低 |
| main.py | 生命周期、启动迁移、pyodbc 异常处理 | 中 | 中 |

database.py 使用 DefaultAzureCredential 获取 Access Token，通过 ODBC Token 属性连接 Azure SQL。即使提供完整 ODBC 连接字符串，也依然存在 Token 认证路径。因此本地 SQL Server 也不能保证仅改连接地址即可使用。PostgreSQL 需要替换驱动、连接池、参数占位符、SQL 方言、异常映射和事务实现。

factory.py 存在 memory 与 azure 两类仓储选择。注意若 Azure 参数缺失，部分 Factory 路径会退回内存或 None，需要改成显式配置校验，避免生产数据误写内存。

### 4.2 真实 SQL Repository

目录：src/openinsure/infrastructure/repositories/

| 文件 | 持久化业务 |
|---|---|
| sql_submissions.py | 投保申请 |
| sql_policies.py | 保单 |
| sql_claims.py | 理赔 |
| sql_products.py | 产品 |
| sql_billing.py | 账单 |
| sql_compliance.py | 合规与决策记录 |
| sql_reinsurance.py | 再保险、分保、摊回 |
| sql_actuarial.py | 精算准备金、发展三角、费率 |
| sql_renewals.py | 续保 |
| sql_mga.py | MGA 授权和报表 |
| sql_product_relations.py | 产品关系、费率因子及规则 |

对应的内存实现包括 submissions.py、policies.py、claims.py、products.py、billing.py、compliance.py、actuarial.py、mga.py、reinsurance.py、reinsurance_sub.py、renewals.py。Repository 抽象可作为迁移切入点。

### 4.3 数据库迁移文件

目录：src/scripts/migrations/。28 个 SQL 文件，编号 001–027，其中 004 是占位，027 有两个文件。

| 文件 | 说明 |
|---|---|
| 001_initial_schema.sql | 核心保险数据模型 |
| 002_carrier_modules_schema.sql | Carrier、再保险 |
| 003_renewal_mga_schema.sql | 续保及 MGA |
| 004_placeholder.sql | 占位 |
| 005_products_table.sql | 产品及基础数据 |
| 006_referential_integrity.sql | 数据引用完整性 |
| 007_performance_indexes.sql | 性能索引 |
| 008_soft_deletes.sql | 逻辑删除 |
| 009_audit_trail.sql | 变更审计 |
| 010_concurrency_control.sql | ROWVERSION |
| 011_business_constraints.sql | 业务约束 |
| 012_unique_constraints.sql | 唯一性约束 |
| 013_party_indexes.sql | 主体索引 |
| 014_gdpr.sql | 隐私及数据保留 |
| 015_product_normalization.sql | 产品关系化 |
| 016_event_store.sql | 领域事件 |
| 017_decision_outcomes.sql | 决策结果 |
| 018_temporal_tables.sql | 保单、理赔历史版本 |
| 019_risk_attributes.sql | 风险属性 |
| 020_policy_transactions.sql | 保单交易 |
| 021_documents.sql | 文档元数据 |
| 022_work_items.sql | 待办 |
| 023_multi_currency.sql | 币种、汇率 |
| 024_product_templates.sql | 产品模板 |
| 025_workflow_templates.sql | 工作流模板 |
| 026_property_product.sql | 财产保险产品 |
| 027_fix_null_dates.sql | 日期数据修复 |
| 027_product_data_cleanup.sql | 产品清理 |

### 4.4 SQL Server 到 PostgreSQL 差异

| SQL Server | PostgreSQL 方案 |
|---|---|
| UNIQUEIDENTIFIER / NEWID() | UUID / gen_random_uuid() |
| NVARCHAR(MAX) | TEXT 或 JSONB（依实际语义） |
| DATETIME2 / GETUTCDATE() | TIMESTAMPTZ 或合适时间类型 / CURRENT_TIMESTAMP |
| BIT | BOOLEAN |
| IDENTITY | GENERATED AS IDENTITY |
| ROWVERSION | 显式 version + optimistic locking |
| SYSTEM_VERSIONING | 历史表、触发器或应用版本管理 |
| sys.indexes | PostgreSQL 系统目录 |
| ODBC ? 参数 | 新驱动的参数语法 |
| SQL Server IntegrityError | SQLSTATE 和领域异常映射 |

建议 SQLAlchemy 2.x Async + psycopg 3 或 asyncpg + Alembic。在新 postgres Adapter 中保留现有 Repository 契约；对历史查询、并发更新、事务回滚、唯一约束编写真实数据库集成测试。

### 4.5 有数据库表但业务未接入持久化

| 文件 | 实际实现/限制 |
|---|---|
| services/party_resolution.py | _party_store 字典直接匹配及创建主体 |
| services/escalation.py | 内存人工升级队列 |
| services/work_item_service.py | 内存待办 |
| services/policy_transaction_service.py | 内存交易记录 |
| services/learning_loop.py | 内存决策学习记录 |
| services/renewal_scheduler.py | 内存续保队列 |
| services/gdpr_service.py | 同意记录、保留策略和删除日志部分在内存 |
| services/workflow_engine.py | 执行历史列表，最多 200 条 |
| api/documents.py | 文档元数据 CRUD 内存存储 |
| api/claims.py | _subrogation_records 内存追偿列表 |
| agents/base.py | 实例级 decision_history |

这些是项目自身缺口，不是 Azure 换成 PostgreSQL 自然就能解决的问题。建议单独建立 Party、Escalation、WorkItem、PolicyTransaction、Document、WorkflowExecution 等仓储，并核对服务中绕过仓储的直接 SQL 和内存路径。

## 5. AI 模型调用与 Agent Runtime

### 5.1 Foundry 实际调用链

主文件 agents/foundry_client.py，重点查看 L279–347：

- 使用 azure.ai.projects.AIProjectClient 和 DefaultAzureCredential。
- 取得 OpenAI Client，以 responses.create 请求传入 agent_reference（Agent 名称）。
- 云端 Agent 定义包含 model、instructions、tools；不仅是普通模型 deployment。
- 实现响应 JSON 解析、重试、退避、熔断、超时、Conversation 创建、多轮调用、Azure Monitor。
- 不具备统一的本地 vLLM/OpenAI-Compatible Backend 或已完整接线的本地工具循环。
- async 方法内部调用同步 responses.create，有阻塞事件循环风险。
- 已定义 validate_agent_response，但未确认在生产调用链中强制使用；parse_error 仍可能被标记为 Foundry 结果。

模型 Endpoint、Azure OpenAI Deployment 与 Foundry Agent Project Endpoint 是不同层级，不能直接互换。

### 5.2 Agent 逐文件

| 文件 | 真实能力 / 回退 |
|---|---|
| base.py | Foundry-first 执行、决策记录、本地 process 回退 |
| submission_agent.py | 预审；本地 Agent 最小默认结构及零置信度 |
| underwriting_agent.py | 核保；本地 Agent 最小默认结构及零置信度 |
| claims_agent.py | 理赔分析；部分任务默认输出及零置信度 |
| compliance_agent.py | 合规分析；最小回退不等于真实合规推理 |
| document_agent.py | 分类/提取；本地最小默认结果 |
| policy_agent.py | 具备本地保单规则处理 |
| knowledge_agent.py | Cosmos 或静态知识；部分更新操作为 stub |
| orchestrator.py | 具体 Agent 类的多 Agent 编排 |
| foundry_client.py | 云端 Agent 调用；不可用时返回 fallback + error |

注意：上述 Agent 类的回退与 services/submission_service.py 的业务规则回退是不同路径。后者有实际定价和风险规则，不应全部视作 mock。

### 5.3 可复用 Agent 资产

agents/prompts/ 内有 _triage.py、_underwriting.py、_claims.py、_compliance.py、_policy.py、_document.py、_billing.py、_enrichment.py、_knowledge.py、_comparable.py、_orchestrator.py、_analytics.py、versioning.py 和 templates/*.yaml。

src/scripts/ 中 create_foundry_agents.py、deploy_foundry_agents.py、deploy_all_agents_with_tools.py、deploy_new_agents.py、restore_agent_instructions.py、migrate_foundry_agents.py 等含 Agent 定义、工具以及部署操作。迁移时需要对照云端部署脚本与本地 Prompt，不能只复制一份 Prompt 就认为完全等价。某些 Web Search/Memory 工具为未启用的占位；函数工具定义也不能证明本地完整执行循环。

### 5.4 目标 Runtime

新增 AgentRegistry、PromptManager、ContextManager、ModelProvider、ToolRegistry/Executor、ResponseValidator、Checkpoint/Memory、Audit；令所有 get_foundry_client() 的业务调用逐步通过统一接口。提供 foundry_provider、openai_provider、vllm_provider。

成功、规则回退、模型不可用、工具失败、JSON 校验失败、需人工处理必须使用明确状态。模型名称、版本、来源、置信度不能硬编码或缺省为自动批准依据。对于涉及真实业务写入的工具，必须执行权限验证、幂等控制和确定性规则检查。

初期可保留本地 Workflow Engine，自研轻量 Runtime；复杂持久化图执行可后续评估 LangGraph，非必需。

## 6. 工作流编排专项审计

### 6.1 两条路径

- agents/orchestrator.py：使用具体 Agent 类编排新业务和理赔。
- services/workflow_engine.py：通用步骤依赖编排，直接调用 Foundry；api/workflows.py 暴露新业务、理赔、续保、历史接口。
- services/workflow_registry.py：可读取 workflow_templates/workflow_steps，缺失时回退内置定义。

已有 DAG 依赖、并行执行（asyncio.gather）、条件判断、必要步骤、上下文、超时、低置信度人工处理、决策记录和事件。

### 6.2 优先修复的问题

1. **错误字段不一致（P0）**：foundry_client.py L305–320 返回 error 和 source=fallback；workflow_engine.py L346–388 主要检查 _error，并为缺少 confidence 的结果赋 0.8。静态控制流表明空响应可能被误标 completed。尚未执行复现。
2. **执行完成不等于业务提交**：api/workflows.py L94–157 主要读取实体、执行 Agent 工作流、返回结果。没有统一将每步输出映射为原子业务命令。
3. **历史不持久**：_execution_history 和 _MAX_HISTORY=200；缺少持久化检查点、重启恢复、长时审批续跑。
4. **模板接线不完整**：execute_workflow 接受 product_id，但已检查的三个 API 入口未传入该参数。
5. **置信度和审批语义**：进行统一输出 Schema 校验，明确失败/跳过/升级/完成，核对两个编排路径是否在人工升级后停止敏感业务动作。

### 6.3 改造

将 WorkflowDefinition 与 WorkflowExecution/StepExecution 分离保存；建立状态机、Checkpoint、人工任务与恢复机制。Agent 输出通过 Business Command 执行真实业务服务，而非仅返回自然语言或 JSON。增加循环依赖检测、超时、重复请求幂等、失败恢复和回归测试。

## 7. 知识库与 RAG 专项审计

| 文件 | 实际实现 |
|---|---|
| infrastructure/knowledge_store.py | 丰富的静态内存保险知识 |
| infrastructure/cosmos_nosql.py | Cosmos NoSQL 文档 CRUD、分类/条件查询 |
| infrastructure/cosmos.py | Gremlin 节点、边及查询适配 |
| infrastructure/ai_search.py | 索引、关键词和可选向量混合检索 |
| agents/knowledge_agent.py | Cosmos / 本地静态匹配 |
| agents/prompts/_knowledge.py | 业务知识上下文构造 |
| services/knowledge_search.py | Azure Search 调用、静态关键词回退 |
| services/product_knowledge_sync.py | 产品变更同步 Cosmos 和 Search |
| api/knowledge.py | 知识 API |
| api/admin.py | 云端知识初始化和管理 |
| src/scripts/index_knowledge.py | 搜索索引、可选 Azure OpenAI Embedding |
| src/scripts/seed_cosmos_knowledge.py | 初始化 Cosmos |
| src/scripts/seed_knowledge_graph.py | 图谱初始化脚本 |
| src/scripts/setup_cosmos_search_sync.py | Cosmos Search 同步 |

**图谱边界：**当前 factory.py L165–193 返回 CosmosKnowledgeStore，Bicep 创建的是 Cosmos NoSQL SQL API 容器。存在 Gremlin Adapter 并不证明 GraphRAG 已接入核心生产流程。

**向量边界：**ai_search.py 支持向量，但 services/knowledge_search.py L14–35 的实际业务调用没有传入查询向量；index_knowledge.py 仅在 Azure OpenAI Endpoint 可用时尝试 text-embedding-ada-002；产品同步写入的字段未见生成 Embedding。不能称为完备 Advanced RAG/Agentic RAG。

推荐初期 PostgreSQL JSONB + pgvector + PostgreSQL 全文检索；有独立全文检索和规模需求时引入 Elasticsearch。保留结构化业务规则，新增 Chunking、Embedding Provider、Query Embedding、混合检索、可选 Rerank、引用及版本、生效日期、增量索引和失败补偿。必要时才引入 Neo4j。

## 8. 保险业务服务专项审计

目录：src/openinsure/services/

| 文件 | 实际能力及建议 |
|---|---|
| submission_service.py | 预审、报价、权限检查、签发；保留，迁移 AI/SQL |
| rating.py | CyberRatingEngine、PropertyRatingEngine、数据库费率因子和规则回退；重点保留，须精算验证 |
| bind_handlers.py | 保单创建、账单、再保险；核对事务边界 |
| claims_service.py | 准备金、赔付记录、结案；保留 |
| claims_processing.py | FNOL、保障验证、理赔规则；整合执行链 |
| policy_lifecycle.py | 签发、批改、续保、取消、恢复；保留 |
| reinsurance.py | 分保、摊回、报表计算；保留 |
| actuarial.py | 发展三角、IBNR、费率充足性；业务验证 |
| renewal.py | 到期识别、续保条件；保留 |
| renewal_scheduler.py | 续保队列、AI 预填；持久化并改 Runtime |
| comparable_accounts.py | 相似客户评分、历史业务上下文；保留 |
| acord_parser.py | ACORD XML 解析；直接复用候选 |
| risk_attribute_service.py | 风险属性拆分、查询、写入；迁移 SQL |
| document_generator.py | 声明、证书、保障清单生成；保留 |
| document_processing.py | 分类、DI OCR、正则回退、文档生成占位；替换 OCR |
| enrichment.py | 模拟安全评级、企业信息、泄漏数据；真实供应商待接 |
| party_resolution.py | 主体匹配、去重；补持久化 |
| audit_service.py | 数据变更审计；迁移 SQL |
| bias_monitor.py | 业务公平性分析；统计验证 |
| gdpr_service.py | 隐私相关流程；补持久化及规则 |
| learning_loop.py | 决策效果、改进信号；内存待迁移 |
| outcome_tracker.py | 决策结果记录、准确率报告；迁移 SQL |
| regulatory_filing.py | 监管报告、模板；验证适用性 |
| escalation.py | 人工升级队列；补持久化 |
| work_item_service.py | 人工任务；补持久化 |
| policy_transaction_service.py | 交易历史；补持久化 |
| workflow_engine.py | 本地编排；修复错误与恢复 |
| workflow_registry.py | 模板查询；迁移 SQL |
| product_knowledge_sync.py | 产品知识同步；改 Cosmos/Search |
| knowledge_search.py | 知识搜索；替换检索 |
| event_publisher.py | 事件记录和发布；改可靠消息 |

定价引擎考虑收入、行业、安全评分、安全控制、历史事件、限额、免赔额等真实因子。代码可执行不表示内置费率在真实市场适用。

签发流程具有真实仓储和 db.transaction() 路径，但再保险、事件及其他副作用并非全部同事务，部分失败后只记录日志，需要一致性设计。

enrichment.py 使用申请 ID 派生种子再生成模拟数据，非 memory 模式跳过模拟供应商；不是真实 SecurityScorecard、D&B 等供应商集成。

api/demo.py 有固定申请、风险预审、理赔准备金等，部分直接更新内存对象，并调用真实定价引擎。Demo 只能演示流程，不能验证真实 AI 核保。

## 9. 文档 OCR 与对象存储

- infrastructure/blob_storage.py：支持 Azure Blob 上传、下载、列举、元数据、删除、临时 URL；未发现 S3/MinIO/本地持久化 Adapter。
- api/documents.py L150–229：缺少 Blob 时接口可返回 storage=memory，但该路径未保存实际文件内容；列表为空、下载失败。
- infrastructure/document_intelligence.py：DocumentIntelligenceClient + DefaultAzureCredential，云端 OCR；fallback 主要为字节文本读取及正则。
- services/document_processing.py：启发式分类、异步 OCR 和同步回退；generate_document 存在占位。
- services/document_generator.py：另有实际保单文档内容生成逻辑，不应与上述占位方法混淆。
- pyproject.toml 未显式列出对应 Document Intelligence SDK，需核对实际部署依赖。

改造：ObjectStorage 接口 + MinIO/S3 或本地文件系统，文档元数据 Repository；OCR Provider 支持 PaddleOCR/MinerU，LLM 提取保险字段，Pydantic 校验及人工复核。检查文件大小、类型、路径、访问授权、机密数据及下载 URL。

## 10. 认证、权限与 MCP

### 10.1 身份

rbac/auth.py 真实支持 API Key 和 JWT；生产 JWT 用 PyJWT、JWKS、issuer/audience 验证，存在 Entra 地址处理；非微软 Issuer 也有路径构造，应改为标准 OIDC Discovery。

- 缺少 API Key 且 require_auth=false 时接受 X-User-Role 或默认 CUO。
- API Key 模式固定 CUO，而非独立用户身份。
- JWT dev 模式仅解码 payload，不验证签名。
- api/router.py 为 /api/v1 配置当前用户依赖；仍须核查各端点的数据级授权。
- rbac/roles.py、authority.py、deployment.py 有角色、核保授权范围、升级、部署类型等可复用业务权限。
- dashboard/src/context/AuthContext.tsx 为 localStorage 角色切换；dashboard/src/api/client.ts 注入 X-User-Role 和可选 API Key。
- 生产需要 Keycloak/OIDC、真实用户和机构、服务账号、最小权限及数据隔离；不能简单依赖角色 Header 或默认 CUO。

### 10.2 MCP

mcp/server.py 以 FastMCP 暴露保险工具，通过 HTTPX 访问 /api/v1，不直接访问 Azure 数据库。因此底层迁移后大部分工具可复用。

发现：
- _request（L125–141）没有传递认证凭据。
- quote_submission 接收的部分参数未传递；bind_submission 的 payment_method 未转发。
- 部分合规工具直接构造 compliant。
- run_full_workflow 捕获 HTTPStatusError 后尝试独立预审/报价/签发，需防止绕过审批及重复业务操作。
- mcp/__main__.py 提供 stdio/SSE 与 API URL 配置。

改造：服务账号/OAuth 凭据、用户上下文、最小权限、参数契约测试、幂等及真实业务规则检查。

## 11. 消息服务与领域事件

| 文件 | 能力 |
|---|---|
| domain/events.py | 领域事件类型 |
| infrastructure/event_bus.py | Event Grid 发布、Service Bus 消费、死信读取 |
| services/event_publisher.py | Ring Buffer、SQL event_store、消息发布 |
| api/events.py | 事件查询 |
| services/bind_handlers.py | 签发相关事件处理 |
| 016_event_store.sql | domain_events 表 |

event_publisher.py L103–199：先写内存，再尝试 SQL，再发布 Event Grid；失败记录日志并继续。未发现完整 Transactional Outbox 或在已检查核心生产调用链启动长期运行的消费者。MAX(version)+1 存在并发竞争风险。factory.py 将 servicebus_connection_string 传入 service_bus_namespace 参数，需核查配置值语义。

推荐 RabbitMQ + Transactional Outbox：核心业务与 Outbox 同事务，Worker 发送并处理 Publisher Confirm，消费端幂等、Inbox、ACK、重试、DLQ、Correlaton ID。核心合同签发和款项等保留清晰事务边界，通知、知识同步等适合异步。

## 12. 部署和依赖解耦

pyproject.toml 强制包含 Azure Identity、Cosmos、Blob、Search、Service Bus、Event Grid、AI Projects、Azure Monitor、pyodbc。main.py 直接 import pyodbc。建议移为可选安装组，并对数据库异常进行领域抽象。

| Azure Bicep 模块 | 替代项 |
|---|---|
| infra/main.bicep | Docker Compose / Helm |
| modules/sql.bicep | PostgreSQL |
| modules/cosmos.bicep | PostgreSQL JSONB |
| modules/search.bicep | pgvector / Elasticsearch |
| modules/storage.bicep | MinIO |
| modules/eventgrid.bicep | RabbitMQ Exchange |
| modules/servicebus.bicep | RabbitMQ Queue |
| modules/identity.bicep | Keycloak/服务账号 |
| modules/monitoring.bicep | OpenTelemetry + Prometheus + Grafana |
| modules/containerapps.bicep | Docker/Kubernetes |
| modules/acr.bicep | Harbor |
| modules/vnet.bicep | 私有网络 |
| .github/workflows/cd.yml | 私有部署 CI/CD |

docker-compose.yml 的数据库模式为 memory；dashboard/nginx.conf 硬编码作者 Azure Container Apps URL，应改为本地 backend:8000 并正确传递 Authorization。Vite dev 代理 localhost:8000 与 Docker Nginx 代理不能混为一谈。应排查所有默认远程 Endpoint 并阻断未经授权的业务数据外发。

## 13. 私有化目标架构

```mermaid
flowchart TD
    A[Dashboard / MCP / REST Client] --> B[FastAPI + Keycloak OIDC]
    B --> C[保险核心业务层]
    C --> D[Workflow Engine + Human Approval]
    D --> E[Local Agent Runtime]
    E --> F[LLM Provider]
    F --> G[vLLM 或 OpenAI-Compatible API]
    E --> H[Knowledge Retrieval]
    H --> I[PostgreSQL JSONB + pgvector / ES]
    C --> J[Repository + Unit of Work]
    J --> K[PostgreSQL]
    C --> L[Object Storage + OCR Provider]
    L --> M[MinIO / PaddleOCR / MinerU]
    J --> N[Transactional Outbox]
    N --> O[RabbitMQ + Worker]
    C --> P[OTel / Prometheus / Grafana]
```

建议新增 independent providers，而非单一 storage_mode 控制所有组件：

```yaml
database:
  provider: postgresql
agent:
  runtime: local
llm:
  provider: openai_compatible
  base_url: http://vllm:8000/v1
  model: your-model-name
embedding:
  provider: local
knowledge:
  provider: pgvector
storage:
  provider: minio
document:
  provider: paddleocr
event_bus:
  provider: rabbitmq
auth:
  provider: keycloak
observability:
  provider: opentelemetry
```

以上是目标配置示例，原项目未实现这些配置；保留现有 Azure 适配为可选 Provider，避免一次性全重写。

建议新增目录：

```text
infrastructure/
  postgres/
    database.py
    unit_of_work.py
    repositories/
  storage/
  messaging/
  retrieval/
agents/
  runtime/
    registry.py
    executor.py
    context.py
    tool_registry.py
    memory.py
    response_validator.py
  providers/
    foundry_provider.py
    openai_provider.py
    vllm_provider.py
  definitions/
workers/
  outbox_publisher.py
  knowledge_sync_worker.py
```

结合已有本地 vLLM 和 PostgreSQL/RabbitMQ/Elasticsearch 使用经验，初期优先 PostgreSQL + pgvector、现有 vLLM 模型 Endpoint、轻量 Runtime。不同模型对结构化输出和工具调用的支持必须实测，不能假定与 Foundry 行为等价。

## 14. 工程量及实施路线

### 14.1 人天估计（非实测）

| 模块 | 难度 | 人天 |
|---|---|---:|
| 配置及依赖解耦 | 低 | 2–3 |
| Docker 修复 | 低 | 1–2 |
| PostgreSQL Repository 迁移 | 高 | 15–25 |
| 业务持久化补齐 | 高 | 8–15 |
| 通用 LLM Provider | 中 | 3–5 |
| Agent Runtime | 高 | 10–20 |
| Workflow 持久化及恢复 | 高 | 7–15 |
| RAG 私有化 | 中高 | 7–12 |
| MinIO | 中 | 2–4 |
| OCR | 中高 | 4–8 |
| Keycloak | 中高 | 5–10 |
| RabbitMQ + Outbox | 中高 | 5–10 |
| MCP 修复 | 中 | 3–5 |
| 集成测试和回归 | 高 | 10–20 |
| **合计** | | **82–154** |

仅实现 PostgreSQL、真实本地模型调用及有限业务闭环的 MVP，初步估算 20–35 人天。完整商业上线还需精算、真实保险产品、监管、第三方接口、数据迁移、安全等验证，不包含于上述范围。估计不代表承诺。

### 14.2 实施优先级

| 阶段 | 任务 | 验收 |
|---|---|---|
| P0 本地环境 | 改 Nginx、Azure 可选依赖、禁止错误完成 | 隔离 Azure 访问后应用可控运行 |
| P0 数据库 | PostgreSQL、迁移、Repository、事务 | 核心业务重启不丢失 |
| P0 AI | LLM Provider、Agent Registry、响应校验 | 实际调用指定模型并记录来源 |
| P1 知识文档 | pgvector/ES、Embedding、MinIO、OCR | 真实资料检索有证据、文件可下载 |
| P1 企业能力 | Keycloak、RabbitMQ、审批和 Checkpoint | 权限有效、故障可恢复 |
| P2 商业验证 | 外部供应商、保险产品/费率及监管审核 | 由业务专家及安全/合规人员确认 |

## 15. 验收与风险

### 15.1 测试证据

- tests/unit/test_agents/test_foundry_client.py：MagicMock 模拟 Foundry。
- tests/unit/test_services/test_workflow_engine.py：预设响应及 Mock。
- tests/unit/test_services/test_submission_service.py：InMemory Repository 和 Mock AI。
- tests/unit/test_services/test_event_store.py：部分 AsyncMock DB。
- tests/unit/test_services/test_product_knowledge_sync.py：Mock 客户端。
- tests/integration/test_azure_connectivity.py、test_mcp_azure_backend.py：需 --azure 及真实服务。
- tests/e2e/test_full_lifecycle.py：存在生命周期测试，但此次未运行。

测试源码存在不代表真实云端、数据库和生产任务均已验证。

### 15.2 验收清单

- [ ] 断开 Azure 网络后本地应用可控运行。
- [ ] 本地 Dashboard 不向作者 Azure 环境发送业务数据。
- [ ] PostgreSQL Repository 真实集成测试通过。
- [ ] 投保、报价、签发、理赔记录重启后仍存在。
- [ ] 签发失败时核心交易无残留不一致数据。
- [ ] 并发、唯一约束、历史版本、软删除行为正确。
- [ ] LLM 不可用/无法解析时不会错误完成或批准。
- [ ] Agent 决策包含实际模型、版本、Prompt、来源及业务依据。
- [ ] 人工审批待办、升级队列和 Workflow 在重启后恢复。
- [ ] RAG 有可追踪来源，产品知识索引可更新和删除。
- [ ] 文件可持久化下载；OCR 输出有信心及人工复核。
- [ ] 消息可靠发布和幂等消费，具备失败重投和死信。
- [ ] MCP 参数和用户凭据正确传递；无权限绕过。
- [ ] 真实用户角色及机构业务范围有效。
- [ ] 禁用演示回退，并对真实费率及监管要求进行专家验证。
- [ ] 审查 AGPL-3.0-only 许可证及商业交付义务。

## 16. 源码索引与最终评价

所有以下链接定位前序审计的同一提交，而非随 main 更新的动态链接。

| 证据 | 链接 |
|---|---|
| 配置 | [config.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/config.py) |
| 启动 | [main.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/main.py) |
| 依赖及版本 | [pyproject.toml](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/pyproject.toml) |
| DB Token 连接、事务 | [database.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/infrastructure/database.py) |
| Azure 工厂 | [factory.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/infrastructure/factory.py) |
| 数据仓储 | [repositories/](https://github.com/urosstojkic/openinsure/tree/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/infrastructure/repositories) |
| 数据库迁移 | [migrations/](https://github.com/urosstojkic/openinsure/tree/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/scripts/migrations) |
| 内存主体 | [party_resolution.py L27–113](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/services/party_resolution.py#L27-L113) |
| Foundry 请求及失败结构 | [foundry_client.py L279–347](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/agents/foundry_client.py#L279-L347) |
| Agent Prompt | [prompts/](https://github.com/urosstojkic/openinsure/tree/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/agents/prompts) |
| 云 Agent 部署 | [deploy_foundry_agents.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/scripts/deploy_foundry_agents.py) |
| 工作流错误字段与默认置信度 | [workflow_engine.py L346–388](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/services/workflow_engine.py#L346-L388) |
| 工作流 API | [workflows.py L94–157](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/api/workflows.py#L94-L157) |
| 知识搜索 | [knowledge_search.py L14–35](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/services/knowledge_search.py#L14-L35) |
| 搜索 Adapter | [ai_search.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/infrastructure/ai_search.py) |
| Cosmos NoSQL 部署 | [cosmos.bicep](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/infra/modules/cosmos.bicep) |
| 业务服务 | [services/](https://github.com/urosstojkic/openinsure/tree/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/services) |
| 定价 | [rating.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/services/rating.py) |
| 模拟外部数据 | [enrichment.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/services/enrichment.py) |
| 固定 Demo | [demo.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/api/demo.py) |
| Blob | [blob_storage.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/infrastructure/blob_storage.py) |
| OCR | [document_intelligence.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/infrastructure/document_intelligence.py) |
| 后端认证 | [rbac/auth.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/rbac/auth.py) |
| 前端认证 | [AuthContext.tsx](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/dashboard/src/context/AuthContext.tsx) |
| MCP | [mcp/server.py](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/mcp/server.py) |
| 事件发布 | [event_publisher.py L103–199](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/src/openinsure/services/event_publisher.py#L103-L199) |
| Nginx | [dashboard/nginx.conf](https://github.com/urosstojkic/openinsure/blob/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/dashboard/nginx.conf) |
| 测试 | [tests/](https://github.com/urosstojkic/openinsure/tree/3da66ad7c99614f17d9bb3d68168ab6a2ec101d6/tests) |

### 最终评价

值得将 OpenInsure 作为保险 AI Native 平台二次开发候选，尤其是保险领域模型、定价引擎、业务服务、Prompt、保险知识和授权机制。但当前版本尚不宜直接作为完整企业级私有化生产系统。

推荐保留业务资产，先做 PostgreSQL 及独立 Agent Runtime 的纵向业务闭环，再逐步完善 RAG、OCR、消息、身份认证和工作流恢复。真实业务规则、费率、保险条款和监管适用性必须通过专业验证。商业交付前须单独审查 AGPL 许可证及相关义务。

