# 部署运维文档

## 1. 环境要求

- Docker Engine 24+
- Docker Compose 2.20+
- 或 Python 3.11 + Node.js 20（本地开发）

## 2. 本地开发部署

```bash
cp .env.example .env
make install
make migrate
make seed
make backend   # http://localhost:8000
make frontend  # http://localhost:5173
```

## 3. Docker Compose 生产部署

```bash
# 1. 配置环境变量
cp .env.example .env
# 编辑 .env，至少填写 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL 等

# 2. 启动
docker compose up -d --build

# 3. 检查服务
docker compose ps
docker compose logs -f backend
```

## 4. 数据库迁移

容器启动时 backend 服务会自动执行 `alembic upgrade head`。手动执行：

```bash
docker compose exec backend alembic upgrade head
```

## 5. 配置说明

关键环境变量：

| 变量 | 说明 |
|------|------|
| `DATABASE_URL` | 生产使用 `postgresql+psycopg://...` |
| `REDIS_URL` | Celery 与限流缓存 |
| `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` | 在线 LLM |
| `EMBEDDING_API_KEY` / `EMBEDDING_BASE_URL` / `EMBEDDING_MODEL` | Embedding 服务 |
| `SMTP_*` | 邮件通知 |
| `TASK_BROKER` | `outbox`（本地）或 `celery`（生产） |

## 6. 备份

```bash
# PostgreSQL 备份
docker compose exec db pg_dump -U healthcare healthcare > backup.sql

# 文件数据
docker compose cp backend:/app/data ./backup
```

## 7. 日志与监控

- 后端日志输出 JSON，可通过 `LOG_LEVEL` 调整；
- Prometheus metrics 暴露于 `/metrics`；
- 健康检查 `/health`。
