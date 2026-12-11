.PHONY: help install backend frontend test migrate seed up down lint

help:
	@echo "康养智能体系统 Makefile"
	@echo "  make install      安装后端依赖并初始化"
	@echo "  make backend      启动后端开发服务"
	@echo "  make frontend     启动前端开发服务"
	@echo "  make test         运行后端测试"
	@echo "  make migrate      执行 Alembic 迁移"
	@echo "  make seed         初始化演示数据"
	@echo "  make up           Docker Compose 启动"
	@echo "  make down         Docker Compose 停止"
	@echo "  make build        Docker 构建全部镜像"

install:
	cd backend && python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"
	cd frontend && npm install

backend:
	cd backend && source .venv/bin/activate && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

frontend:
	cd frontend && npm run dev

test:
	cd backend && source .venv/bin/activate && pytest tests/ -q

migrate:
	cd backend && source .venv/bin/activate && alembic upgrade head

seed:
	cd backend && source .venv/bin/activate && python scripts/seed_demo.py

up:
	docker compose up -d

down:
	docker compose down

build:
	docker compose build

lint:
	cd backend && source .venv/bin/activate && ruff check app tests
