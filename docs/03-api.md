# API 接口文档

后端基于 FastAPI 自动生成 OpenAPI 文档，访问：

- Swagger UI：http://localhost:8000/docs
- ReDoc：http://localhost:8000/redoc

## 1. 认证

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/auth/login` | 登录，返回 access/refresh token |
| POST | `/api/v1/auth/refresh` | 刷新令牌 |
| POST | `/api/v1/auth/logout` | 登出 |
| GET  | `/api/v1/auth/me` | 当前用户 |

## 2. 老人档案

| 方法 | 路径 | 说明 |
|------|------|------|
| GET  | `/api/v1/elders` | 老人列表 |
| POST | `/api/v1/elders` | 创建老人 |
| GET  | `/api/v1/elders/{id}` | 老人详情 |
| PUT  | `/api/v1/elders/{id}` | 更新老人 |
| GET  | `/api/v1/elders/{id}/vitals` | 体征历史 |
| POST | `/api/v1/elders/{id}/vitals` | 录入体征 |

## 3. 健康评估

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/assessments` | 执行评估 |
| GET  | `/api/v1/assessments` | 评估记录 |
| GET  | `/api/v1/assessments/{id}` | 评估详情 |

## 4. 膳食建议

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/diet-plans` | 生成膳食计划 |
| GET  | `/api/v1/diet-plans` | 计划列表 |
| POST | `/api/v1/diet-plans/{id}/review` | 营养师复核 |

## 5. 高风险事件

| 方法 | 路径 | 说明 |
|------|------|------|
| GET  | `/api/v1/alerts` | 事件列表 |
| POST | `/api/v1/alerts/{id}/review` | 人工复核（approve/reject） |
| POST | `/api/v1/alerts/{id}/resume` | 恢复 LangGraph 运行 |

## 6. 知识库

| 方法 | 路径 | 说明 |
|------|------|------|
| GET  | `/api/v1/documents` | 文档列表 |
| POST | `/api/v1/documents/upload` | 上传文档 |
| POST | `/api/v1/documents/{id}/reindex` | 重建索引 |

## 7. 智能助手

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/chat` | 单次对话 |
| GET  | `/api/v1/chat/stream` | SSE 流式对话 |
| POST | `/api/v1/chat/resume` | 恢复中断会话 |

## 8. 公共

| 方法 | 路径 | 说明 |
|------|------|------|
| GET  | `/api/v1/health` | 健康检查 |
| GET  | `/metrics` | Prometheus 指标 |
