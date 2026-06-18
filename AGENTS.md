# AGENTS.md

## Quick commands

```bash
# 后端
conda activate mimo_test
cd backend && pip install -r requirements.txt
python -m spacy download zh_core_web_sm
uvicorn app.main:app --reload --port 8000

# 前端
cd frontend && npm install && npm run dev

# Milvus
docker-compose up -d etcd minio milvus

# 数据库迁移
cd backend && alembic upgrade head
```

## Architecture

- **后端**: FastAPI + LangChain, 入口 `backend/app/main.py`
- **前端**: Vue3 + Vite, 入口 `frontend/src/main.ts`
- **向量库**: Milvus, 每个知识库对应一个 Collection (`kb_{id}`)
- **认证**: JWT, `core/security.py` 生成, `core/dependencies.py` 校验
- **权限**: 两级控制 (知识库级 + 文档级), `core/permissions.py` 解析引擎
- **脱敏**: 第三方 LLM API 时自动脱敏, `core/desensitize.py`

## Conventions

- 环境变量统一在 `backend/.env` 管理, 参考 `.env.example`
- ORM 模型定义在 `backend/app/models/models.py`
- API 路由按模块拆分: `auth.py`, `chat.py`, `knowledge_bases.py`, `documents.py`, `history.py`
- 前端状态管理用 Pinia: `stores/auth.ts`, `stores/chat.ts`, `stores/kb.ts`
- 流式响应: 后端 SSE, 前端 fetch + ReadableStream
- 更新记录: `update.md` 按时间顺序记录所有变更，每次改动追加新条目
