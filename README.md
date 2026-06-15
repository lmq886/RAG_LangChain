# RAG 智能问答系统

基于 FastAPI + LangChain + Milvus + Vue3 的企业级 RAG（检索增强生成）问答系统。

## 功能特性

- 多格式文档支持：PDF、Word、Markdown、TXT、网页
- 多模型 LLM 适配：OpenAI、智谱、通义千问、月之暗面、Ollama、DeepSeek、硅基流动
- 知识库权限管理：RBAC 角色控制 + 知识库级 + 文档级权限
- 数据脱敏：第三方 API 调用时自动脱敏敏感信息
- 流式对话：SSE 实时流式响应
- 多轮对话：支持历史上下文

---

## 技术栈

| 组件 | 技术 |
|------|------|
| 后端 | FastAPI + LangChain |
| 前端 | Vue3 + Vite + TypeScript |
| 向量数据库 | Milvus |
| 关系数据库 | SQLite (开发) / PostgreSQL (生产) |
| 认证 | JWT + bcrypt |
| 脱敏 | spaCy NER + 正则 |

---

## 快速启动

### 1. 环境准备

```bash
# 创建并激活 conda 环境
conda create -n mimo_test python=3.11
conda activate mimo_test

# 进入后端目录
cd backend
pip install -r requirements.txt

# 下载中文 NER 模型（脱敏用，仅首次）
python -m spacy download zh_core_web_sm
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

编辑 `backend/.env`，填入必要配置：

```env
# 必填：LLM API Key
LLM_API_KEY=sk-your-api-key-here

# 可选：切换 LLM 提供商
LLM_PROVIDER=openai        # openai | zhipu | dashscope | moonshot | ollama | deepseek | silicon
LLM_MODEL=gpt-4o-mini

# 可选：Milvus 地址（本地默认 localhost:19530）
MILVUS_HOST=localhost
MILVUS_PORT=19530
```

### 3. 启动 Milvus

```bash
# 在项目根目录
docker-compose up -d etcd minio milvus
```

验证 Milvus 是否启动：

```bash
docker-compose ps
```

### 4. 启动后端

```bash
cd backend
uvicorn app.main:app --reload --port 8000
```

访问 API 文档：http://localhost:8000/docs

### 5. 启动前端

```bash
cd frontend
npm install
npm run dev
```

访问前端：http://localhost:3000

### 6. 创建管理员账号

```bash
cd backend
python -c "
import asyncio
from app.core.database import async_session, init_db
from app.models.models import User, UserRole
from app.core.security import hash_password

async def create_admin():
    await init_db()
    async with async_session() as db:
        user = User(username='admin', hashed_password=hash_password('admin123'))
        db.add(user)
        await db.flush()
        role = UserRole(user_id=user.id, role='super_admin')
        db.add(role)
        await db.commit()
        print('管理员账号创建成功: admin / admin123')

asyncio.run(create_admin())
"
```

---

## 项目结构

```
rag_start/
├── backend/                         # FastAPI 后端
│   ├── app/
│   │   ├── main.py                  # FastAPI 入口
│   │   ├── core/
│   │   │   ├── config.py            # 配置管理
│   │   │   ├── database.py          # 数据库连接
│   │   │   ├── security.py          # JWT 认证
│   │   │   ├── dependencies.py      # 依赖注入
│   │   │   ├── permissions.py       # 权限引擎
│   │   │   └── desensitize.py       # 数据脱敏
│   │   ├── api/                     # 路由层
│   │   ├── rag/                     # RAG 核心模块
│   │   ├── document/                # 文档处理
│   │   └── models/                  # ORM 模型
│   ├── requirements.txt
│   └── .env.example
├── frontend/                        # Vue3 前端
│   └── src/
├── docker-compose.yml               # Milvus 部署
└── README.md
```

---

## 环境变量说明

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `LLM_PROVIDER` | `openai` | LLM 提供商 |
| `LLM_MODEL` | `gpt-4o-mini` | 模型名称 |
| `LLM_BASE_URL` | (空) | 自定义 API 地址 |
| `LLM_API_KEY` | (空) | API 密钥 |
| `EMBEDDING_PROVIDER` | `openai` | Embedding 提供商 |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding 模型 |
| `MILVUS_HOST` | `localhost` | Milvus 地址 |
| `MILVUS_PORT` | `19530` | Milvus 端口 |
| `RETRIEVAL_TOP_K` | `5` | 检索返回数量 |
| `CHUNK_SIZE` | `500` | 文档分块大小 |
| `CHUNK_OVERLAP` | `100` | 分块重叠字符数 |
| `DESENSITIZE_ENABLED` | `true` | 是否启用脱敏 |
| `SECRET_KEY` | `change-me-in-production` | JWT 密钥 |
| `REGISTER_ENABLED` | `true` | 是否开放注册 |

---

## 数据库

### 数据库选型

- **开发环境**：SQLite（零配置，文件存储）
- **生产环境**：PostgreSQL（推荐）

### 数据库表结构

| 表名 | 说明 |
|------|------|
| `users` | 用户表 |
| `user_roles` | 用户角色绑定 |
| `knowledge_bases` | 知识库 |
| `kb_permissions` | 知识库权限 |
| `documents` | 文档 |
| `document_permissions` | 文档权限 |
| `conversations` | 对话 |
| `messages` | 消息 |

### 数据库迁移

```bash
cd backend

# 初始化迁移（首次）
alembic revision --autogenerate -m "描述信息"

# 执行迁移
alembic upgrade head

# 回滚上一步
alembic downgrade -1

# 查看当前版本
alembic current
```

### 切换到 PostgreSQL

1. 安装 PostgreSQL 驱动：

```bash
pip install asyncpg
```

2. 修改 `backend/.env`：

```env
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/rag_db
```

3. 修改 `backend/alembic.ini`：

```ini
sqlalchemy.url = postgresql+asyncpg://user:password@localhost:5432/rag_db
```

4. 执行迁移：

```bash
alembic upgrade head
```

### 新增字段示例

假设要给 `knowledge_bases` 表新增 `category` 字段：

1. 修改 `backend/app/models/models.py` 中的 `KnowledgeBase` 模型：

```python
class KnowledgeBase(Base):
    # ... 现有字段
    category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
```

2. 生成迁移：

```bash
alembic revision --autogenerate -m "add category to knowledge_bases"
```

3. 检查生成的迁移文件，确认无误后执行：

```bash
alembic upgrade head
```

### 重置数据库

```bash
cd backend
rm rag.db
alembic upgrade head
```

---

## 部署方案

### 方案 A：本地开发

```bash
# 终端 1：Milvus
docker-compose up -d

# 终端 2：后端
cd backend
uvicorn app.main:app --reload --port 8000

# 终端 3：前端
cd frontend
npm run dev
```

### 方案 B：Docker 单机部署

创建 `backend/Dockerfile`：

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

创建 `frontend/Dockerfile`：

```dockerfile
FROM node:20-alpine AS build

WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
```

创建 `frontend/nginx.conf`：

```nginx
server {
    listen 80;
    root /usr/share/nginx/html;
    index index.html;

    location /api {
        proxy_pass http://app:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

更新 `docker-compose.yml`：

```yaml
services:
  app:
    build: ./backend
    ports:
      - "8000:8000"
    env_file: ./backend/.env
    depends_on:
      - milvus

  frontend:
    build: ./frontend
    ports:
      - "80:80"
    depends_on:
      - app

  milvus:
    image: milvusdb/milvus:v2.4-latest
    ports:
      - "19530:19530"
    volumes:
      - milvus_data:/var/lib/milvus
    environment:
      ETCD_ENDPOINTS: etcd:2379
      MINIO_ADDRESS: minio:9000
    depends_on:
      - etcd
      - minio

  etcd:
    image: quay.io/coreos/etcd:v3.5.5
    command: etcd -advertise-client-urls=http://127.0.0.1:2379 -listen-client-urls http://0.0.0.0:2379 --data-dir /etcd
    volumes:
      - etcd_data:/etcd

  minio:
    image: minio/minio:latest
    command: minio server /minio_data
    environment:
      MINIO_ACCESS_KEY: minioadmin
      MINIO_SECRET_KEY: minioadmin
    volumes:
      - minio_data:/minio_data

volumes:
  milvus_data:
  etcd_data:
  minio_data:
```

启动：

```bash
docker-compose up -d --build
```

### 方案 C：云部署

#### 阿里云

| 资源 | 规格 | 说明 |
|------|------|------|
| ECS | 2C4G 起步 | 运行应用 |
| RDS PostgreSQL | 基础版 | 替代 SQLite |
| OSS | — | 存储上传文件 |

#### 腾讯云

| 资源 | 规格 | 说明 |
|------|------|------|
| CVM | 2C4G 起步 | 运行应用 |
| TencentDB | 基础版 | 替代 SQLite |
| COS | — | 存储上传文件 |

#### 生产环境 Checklist

- [ ] 修改 `SECRET_KEY` 为随机强密钥
- [ ] 关闭 `REGISTER_ENABLED` 或限制注册
- [ ] 配置 HTTPS（Let's Encrypt）
- [ ] 配置域名和 CORS
- [ ] 切换到 PostgreSQL
- [ ] 配置日志收集
- [ ] 配置备份策略

---

## LLM 提供商配置

### OpenAI

```env
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=sk-xxx
```

### 智谱 AI

```env
LLM_PROVIDER=openai
LLM_MODEL=glm-4-flash
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4
LLM_API_KEY=xxx
```

### 通义千问

```env
LLM_PROVIDER=openai
LLM_MODEL=qwen-turbo
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_API_KEY=sk-xxx
```

### 月之暗面 (Kimi)

```env
LLM_PROVIDER=openai
LLM_MODEL=moonshot-v1-8k
LLM_BASE_URL=https://api.moonshot.cn/v1
LLM_API_KEY=sk-xxx
```

### DeepSeek

```env
LLM_PROVIDER=openai
LLM_MODEL=deepseek-chat
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=sk-xxx
```

### Ollama 本地

```env
LLM_PROVIDER=ollama
LLM_MODEL=qwen2:7b
LLM_BASE_URL=http://localhost:11434
```

### 硅基流动

```env
LLM_PROVIDER=openai
LLM_MODEL=Qwen/Qwen2-7B-Instruct
LLM_BASE_URL=https://api.siliconflow.cn/v1
LLM_API_KEY=sk-xxx
```

---

## 常见问题

### Milvus 连接失败

```bash
# 检查容器状态
docker-compose ps

# 查看日志
docker-compose logs milvus
```

### 数据库迁移报错

```bash
# 查看当前版本
alembic current

# 如果版本混乱，可以删除数据库重来
rm rag.db
alembic upgrade head
```

### 脱敏模型下载失败

```bash
# 手动下载 spaCy 中文模型
python -m spacy download zh_core_web_sm
```

### 端口被占用

```bash
# 查找占用端口的进程
netstat -ano | findstr :8000

# 杀掉进程
taskkill /PID <进程ID> /F
```
