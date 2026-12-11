# 架构设计文档

## 1. 总体定位

康养智能体系统是面向养老机构的工作辅助系统，核心目标包括：
- 通过体征数据与症状采集自动评估老人健康风险；
- 生成带明确禁忌校验的膳食建议；
- 基于机构知识库回答康养政策、流程问题；
- 对高风险事件触发人工审批与通知。

系统明确**不担任医疗诊断、处方开具、用药调整**角色。

## 2. 分层架构

```
┌─────────────┐
│   前端      │  React + Vite + Tailwind
├─────────────┤
│   Nginx     │  反向代理、静态资源
├─────────────┤
│   FastAPI   │  API 路由、RBAC、机构隔离
├─────────────┤
│   LangGraph │  StateGraph + checkpointer + interrupt
├─────────────┤
│  业务服务层  │  风险引擎、膳食约束、RAG、通知
├─────────────┤
│  数据层     │  SQLite/PostgreSQL + pgvector + Redis
└─────────────┘
```

## 3. LangGraph 编排

- **状态**：`AgentState` 承载请求上下文、风险结果、LLM 输出、审批状态。
- **节点**：
  - `validate_request`：参数与权限校验；
  - `load_context`：加载老人档案与最近体征；
  - `intent_router_node`：意图分类；
  - `run_health_assessment`：规则引擎先执行，LLM 仅生成 narrative；
  - `run_diet_recommendation`：RAG 检索 → LLM 生成 → 禁忌复核；
  - `run_policy_qa`：检索 → 无依据拒答 → 引用校验；
  - `create_alert` + `human_review_interrupt`：高风险事件人工审批。
- **持久化**：checkpointer 使用独立 SQLite/PostgreSQL，与业务库分离。

## 4. 风险规则引擎

- `evaluate_risk()` 在 LLM 之前执行；
- 规则类型：指标阈值规则、症状规则、上下文规则；
- 输出风险等级（LOW/MEDIUM/HIGH），LLM 仅生成解释文本，**不可覆盖风险等级**。

## 5. RAG 设计

- 文档解析支持 PDF、DOCX、TXT、Markdown；
- 分块按标题层级切分，保留引用来源；
- 混合检索：pgvector 向量相似度 + tsvector/关键词；
- 引用校验：LLM 输出中的引用必须能在检索结果中找到，否则剔除。

## 6. 通知机制

- 渠道：SMTP 邮件、Webhook（带 SSRF 防护）、短信适配；
- 通知任务持久化，支持幂等与指数退避重试；
- 生产环境通过 Celery Worker 消费，开发环境通过内存 outbox worker。

## 7. 安全与隔离

- JWT access/refresh 双令牌；
- 角色权限（ADMIN/NURSE/DOCTOR/AUDITOR/FAMILY）；
- 机构隔离：所有业务查询自动附加 `org_id` 过滤；
- 敏感字段日志脱敏；
- 限流与审计日志。
