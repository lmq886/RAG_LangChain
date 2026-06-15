# RAG 智能问答系统 — 技术方案

## 技术栈概览

| 层级 | 技术选型 | 备选方案 |
|------|---------|---------|
| 后端 | **FastAPI** + LangChain | FastAPI 异步性能好，天然适配 LLM 流式场景 |
| 前端 | **Vite + Vue3** + TypeScript | |
| LLM 框架 | **LangChain** | LlamaIndex（纯 RAG 场景更简洁） |
| 向量数据库 | **Milvus** | 量级小时用 Chroma 替代 |
| Embedding | OpenAI / 智谱 / 通义千问 / 本地模型 | |
| 文档解析 | Unstructured + LangChain Document Loaders | |
| 认证 | **JWT + bcrypt** | |
| 对话/用户存储 | **SQLite**（本地/开发）→ **PostgreSQL**（生产） | |
| 开发环境 | Conda (mimo_test) | |
| 部署 | 本地 / Docker Compose / 云（三套方案） | |

---

## 三层架构

```
┌─────────────────────────────────────────────────────────┐
│                  策略化检索 (Retrieval)                    │
│  用户查询 → 权限过滤 → 向量检索 → 重排序 → 数据脱敏        │
│            → LLM 生成 → 反脱敏 → 返回结果                  │
├─────────────────────────────────────────────────────────┤
│                  索引管线 (Indexing)                       │
│  文档上传 → 解析 → 分块 → 写入元数据 + Milvus              │
│  每个 chunk 自动携带 kb_id / access_tags / owner_id        │
├─────────────────────────────────────────────────────────┤
│                  元数据模型 (Metadata)                     │
│  知识库 + 文档 + 用户 + 权限关系（RBAC + 细粒度授权）       │
│  Milvus Schema / SQLAlchemy ORM / 权限解析引擎            │
└─────────────────────────────────────────────────────────┘
```

---

## 一、元数据模型

### 1.1 实体关系

```
User ──< KBPermission >── KnowledgeBase ──< Document ──< Chunk(Milvus)
  │                              │
  ├── Role (admin/kb_admin/user)  └── is_public, owner_id, ...
  │
  └── DocumentPermission (文档级覆盖授权)
```

### 1.2 角色模型

| 角色 | 全局权限 | 说明 |
|------|---------|------|
| `super_admin` | 全部操作 | 系统管理员 |
| `kb_admin` | 管理指定知识库 | 可管理被授权的知识库及其文档 |
| `user` | 对话、查看 | 只能访问被授权的知识库进行问答 |

### 1.3 权限体系

**两级控制**：

| 粒度 | 作用 | 存储 |
|------|------|------|
| **知识库级** | 控制用户能否访问某个知识库 | `kb_permissions` 表 |
| **文档级** | 覆盖/细化：某文档对某用户单独授权或拒绝 | `document_permissions` 表（可选） |

**权限解析优先级**：
```
document_permissions (显式拒绝) > document_permissions (显式允许)
  > kb_permissions (角色授权) > kb_permissions (个人授权)
    > knowledge_base.is_public (公开知识库)
```

**默认行为**：
- 新建知识库：`is_public=False`，仅 `owner_id` 和 `super_admin` 可访问
- 公开知识库：`is_public=True`，所有已登录用户可查询
- 未授权的知识库：检索时自动排除，不会返回任何内容

### 1.4 数据库表

```sql
-- ═══════════════════════════════════════
-- 用户与认证
-- ═══════════════════════════════════════
users (
    id              INTEGER PRIMARY KEY,
    username        TEXT UNIQUE NOT NULL,
    hashed_password TEXT NOT NULL,
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
)

-- ═══════════════════════════════════════
-- 角色：用户-角色绑定（一个用户可有多个角色）
-- ═══════════════════════════════════════
user_roles (
    id       INTEGER PRIMARY KEY,
    user_id  INTEGER REFERENCES users(id),
    role     TEXT NOT NULL CHECK(role IN ('super_admin','kb_admin','user')),
    UNIQUE(user_id, role)
)

-- ═══════════════════════════════════════
-- 知识库
-- ═══════════════════════════════════════
knowledge_bases (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    description TEXT,
    owner_id    INTEGER REFERENCES users(id),   -- 创建者
    is_public   BOOLEAN DEFAULT FALSE,           -- 公开=所有已登录用户可查
    milvus_collection TEXT NOT NULL,             -- Milvus 中的集合名
    chunk_size  INTEGER DEFAULT 500,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
)

-- ═══════════════════════════════════════
-- 知识库权限（用户级 / 角色级授权）
-- ═══════════════════════════════════════
kb_permissions (
    id          INTEGER PRIMARY KEY,
    kb_id       INTEGER REFERENCES knowledge_bases(id),
    user_id     INTEGER REFERENCES users(id),    -- NULL 表示按角色授权
    role        TEXT,                            -- 非 NULL 表示该角色全员授权
    permission  TEXT NOT NULL CHECK(permission IN ('read','admin')),
    granted_by  INTEGER REFERENCES users(id),
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(kb_id, user_id, permission),
    UNIQUE(kb_id, role, permission)
)

-- ═══════════════════════════════════════
-- 文档（归属某个知识库）
-- ═══════════════════════════════════════
documents (
    id              INTEGER PRIMARY KEY,
    kb_id           INTEGER REFERENCES knowledge_bases(id),
    filename        TEXT NOT NULL,
    file_type       TEXT NOT NULL,
    file_size       INTEGER,
    status          TEXT DEFAULT 'pending',  -- pending/processing/ready/failed
    chunk_count     INTEGER DEFAULT 0,
    uploaded_by     INTEGER REFERENCES users(id),
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
)

-- ═══════════════════════════════════════
-- 文档级权限覆盖（可选，精细化控制）
-- ═══════════════════════════════════════
document_permissions (
    id          INTEGER PRIMARY KEY,
    doc_id      INTEGER REFERENCES documents(id),
    user_id     INTEGER REFERENCES users(id),
    permission  TEXT NOT NULL CHECK(permission IN ('read','deny')),
    granted_by  INTEGER REFERENCES users(id),
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(doc_id, user_id, permission)
)

-- ═══════════════════════════════════════
-- 对话与消息（隔离：只允许访问有权限的知识库）
-- ═══════════════════════════════════════
conversations (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER REFERENCES users(id),
    kb_ids      TEXT,    -- JSON array: 本次对话关联的知识库 ID
    title       TEXT,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME DEFAULT CURRENT_TIMESTAMP
)

messages (
    id               INTEGER PRIMARY KEY,
    conversation_id  INTEGER REFERENCES conversations(id),
    role             TEXT NOT NULL,
    content          TEXT NOT NULL,
    sources          TEXT,   -- JSON: [{doc_id, chunk_id, kb_id, score}]
    created_at       DATETIME DEFAULT CURRENT_TIMESTAMP
)
```

### 1.5 Milvus Schema

每个知识库对应一个 Milvus Collection（按 `kb_id` 物理隔离），或单 Collection + Partition Key（小规模）：

```
Collection: kb_{kb_id}

Fields:
  id          INT64     primary key (auto)
  content     VARCHAR   文档原文片段
  embedding   FLOAT_VECTOR(dim=1536)
  doc_id      INT64     关联 documents.id
  chunk_index INT64     分块序号
  metadata    VARCHAR   JSON: {page, section, source_file, ...}
```

---

## 二、索引管线

```
文档上传 / URL 导入
    ↓
┌──────────────────────────────────────────┐
│  解析层 (Parser / Loader)                 │
│  PDF→Unstructured  Word→python-docx      │
│  MD→markdown-it    URL→httpx+BS4         │
│  TXT→直接读取                             │
└──────────────────────────────────────────┘
    ↓
┌──────────────────────────────────────────┐
│  分块层 (Splitter)                        │
│  SemanticChunker (默认)                   │
│  MarkdownHeaderTextSplitter (结构化文档)  │
│  RecursiveCharacterTextSplitter (兜底)    │
└──────────────────────────────────────────┘
    ↓
┌──────────────────────────────────────────┐
│  写入层 (Writer)                          │
│  1. documents 表写入元数据 (status→ready)  │
│  2. 每个 chunk → Milvus Collection        │
│     - embedding 向量                      │
│     - doc_id / chunk_index / metadata     │
└──────────────────────────────────────────┘
```

**关键点**：写入时每个 chunk 已经属于某个知识库的 Milvus Collection，检索时天然物理隔离。

---

## 三、策略化检索

```
用户提问
    ↓
┌──────────────────────────────────────────┐
│  1. 权限解析 (Policy Engine)              │
│     输入：user_id + user_roles            │
│     输出：accessible_kb_ids               │
│     - super_admin → 全部知识库            │
│     - kb_admin   → 管理的指定知识库        │
│     - user       → is_public + 授权的知识库│
│     - 文档级 deny  → 从结果中剔除          │
└──────────────────────────────────────────┘
    ↓
┌──────────────────────────────────────────┐
│  2. 查询改写                              │
│     加载对话历史（最近 N 轮）              │
│     多轮上下文补全 query                   │
└──────────────────────────────────────────┘
    ↓
┌──────────────────────────────────────────┐
│  3. 向量检索                              │
│     遍历 accessible_kb_ids 对应的 Milvus  │
│     Collection，执行 Top-K 查询           │
│     合并结果 → 按 score 排序              │
└──────────────────────────────────────────┘
    ↓
┌──────────────────────────────────────────┐
│  4. 后处理                                │
│     - 文档级 deny 过滤                    │
│     - [可选] Cross-Encoder 重排序         │
│     - [可选] BM25 混合检索 → RRF 融合     │
└──────────────────────────────────────────┘
    ↓
┌──────────────────────────────────────────┐
│  5. 数据脱敏 (仅第三方 API)               │
│     - 检测 query + context 中的敏感实体    │
│     - 替换为占位符 [PERSON_0] [PHONE_0]   │
│     - 本地 Ollama 跳过此步骤              │
└──────────────────────────────────────────┘
    ↓
┌──────────────────────────────────────────┐
│  6. 生成回答                              │
│     Prompt 组装：系统提示 + 上下文 + 历史  │
│     LLM 流式生成 (SSE)                    │
│     返回 sources 列表（文档名+来源）       │
└──────────────────────────────────────────┘
    ↓
┌──────────────────────────────────────────┐
│  7. 反脱敏                                │
│     - 用脱敏时的映射表还原占位符           │
│     - 流式场景：缓冲检测完整 token 后替换  │
│     - 返回给用户的最终文本已还原原始内容    │
└──────────────────────────────────────────┘
```

---

## 四、数据脱敏

使用第三方 LLM API 时，敏感数据（姓名、手机号、身份证号等）在发送到外部 API 前必须脱敏，返回后还原。

### 4.1 触发条件

```env
DESENSITIZE_ENABLED=true          # 总开关
DESENSITIZE_PROVIDERS=openai,zhipu,dashscope,moonshot,deepseek,silicon
# 本地 Ollama 不需要脱敏，不列入即可
```

仅当 `LLM_PROVIDER` 在 `DESENSITIZE_PROVIDERS` 列表中时，才执行脱敏流程。

### 4.2 脱敏实体类型

| 实体类型 | 示例 | 占位符格式 |
|---------|------|-----------|
| 姓名 | 张三、John Smith | `[PERSON_0]`、`[PERSON_1]` |
| 手机号 | 13812345678 | `[PHONE_0]` |
| 身份证号 | 110101199001011234 | `[ID_CARD_0]` |
| 邮箱 | test@example.com | `[EMAIL_0]` |
| 银行卡号 | 6222021234567890 | `[BANK_CARD_0]` |
| 地址 | 北京市朝阳区xxx路 | `[ADDRESS_0]` |
| 自定义规则 | 公司内部编号等 | `[CUSTOM_0]` |

### 4.3 脱敏流程

```
┌──────────────────────────────────────────────────────────┐
│                    发送前（脱敏）                          │
│                                                          │
│  原始输入:                                                │
│    query: "张三的手机号是多少？"                            │
│    context: "张三，工号10086，13812345678，北京市朝阳区..."  │
│                                                          │
│  ↓ NER 检测敏感实体                                       │
│  ↓ 构建映射表: {张三→[PERSON_0], 13812345678→[PHONE_0],   │
│              北京市朝阳区...→[ADDRESS_0]}                  │
│  ↓ 替换                                                   │
│                                                          │
│  脱敏后:                                                  │
│    query: "[PERSON_0]的手机号是多少？"                      │
│    context: "[PERSON_0]，工号10086，[PHONE_0]，[ADDRESS_0]..." │
└──────────────────────────────────────────────────────────┘
                         ↓
              发送到第三方 LLM API
                         ↓
┌──────────────────────────────────────────────────────────┐
│                    返回后（反脱敏）                         │
│                                                          │
│  LLM 返回: "[PERSON_0]的手机号是[PHONE_0]"                │
│                                                          │
│  ↓ 用映射表还原                                           │
│                                                          │
│  最终输出: "张三的手机号是13812345678"                      │
└──────────────────────────────────────────────────────────┘
```

### 4.4 架构设计

```
app/core/desensitize.py          # 脱敏引擎
    ├── DesensitizeEngine
    │   ├── detect(text) → List[Entity]     # NER 检测
    │   ├── mask(text, entities) → (str, Dict)  # 脱敏 + 返回映射
    │   └── restore(text, mapping) → str     # 反脱敏
    │
    ├── PresidioDetector          # 方案 A：微软 Presidio（推荐）
    │   └── 基于 spaCy NER + 正则，开箱即用
    │
    ├── RegexDetector             # 方案 B：纯正则（轻量）
    │   └── 手机号/身份证/邮箱等固定格式
    │
    └── LLMDetector               # 方案 C：用小模型做 NER
        └── 调用本地 Ollama 做实体识别（零外部泄露）
```

**推荐方案**：Presidio（生产级）+ 正则（兜底），纯本地运行，不调外部 API。

### 4.5 在 RAG 链路中的位置

```python
# rag/chain.py 核心流程
async def rag_query(query, user_id, conversation_id):
    # 1. 权限解析
    accessible_kbs = await resolve_permissions(user_id)

    # 2. 向量检索（原始 query）
    results = await retrieve(query, accessible_kbs)

    # 3. 脱敏（仅第三方 API 时）
    if desensitize_engine.should_mask(llm_provider):
        query_masked, q_map = desensitize_engine.mask(query)
        context_masked, c_map = desensitize_engine.mask(build_context(results))
        merged_map = {**q_map, **c_map}
    else:
        query_masked, context_masked, merged_map = query, build_context(results), {}

    # 4. LLM 生成（流式）
    response = ""
    async for chunk in llm.stream(prompt(query_masked, context_masked)):
        response += chunk
        yield chunk

    # 5. 反脱敏
    if merged_map:
        response = desensitize_engine.restore(response, merged_map)

    # 6. 保存（存储脱敏前的原始内容）
    await save_message(conversation_id, query, response, results)
```

### 4.6 注意事项

- **Embedding 不脱敏**：向量化用原始文本，检索时匹配原始内容；脱敏只发生在发给 LLM 的 prompt 上
- **对话历史不脱敏**：存储和检索用原始文本，只在发送到第三方 API 的那一刻脱敏
- **流式响应反脱敏**：对流式输出逐 chunk 缓冲，检测到占位符完整 token 后替换，避免截断问题
- **自定义规则**：支持通过 `DESENSITIZE_CUSTOM_PATTERNS` 配置业务特定的正则规则

---

## 五、LLM 多模型适配

通过 `.env` 配置切换：

```env
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
LLM_BASE_URL=
LLM_API_KEY=sk-xxx

EMBEDDING_PROVIDER=openai    # openai | local
EMBEDDING_MODEL=text-embedding-3-small

# 数据脱敏（第三方 API 时自动启用）
DESENSITIZE_ENABLED=true
DESENSITIZE_PROVIDERS=openai,zhipu,dashscope,moonshot,deepseek,silicon
DESENSITIZE_CUSTOM_PATTERNS=          # 自定义正则，逗号分隔
```

| 提供商 | 模型示例 | base_url |
|--------|---------|----------|
| OpenAI | GPT-4o / GPT-4o-mini | (默认) |
| 智谱 AI | GLM-4-Flash | https://open.bigmodel.cn/api/paas/v4 |
| 通义千问 | Qwen-Plus / Qwen-Turbo | https://dashscope.aliyuncs.com/compatible-mode/v1 |
| 月之暗面 | Kimi | https://api.moonshot.cn/v1 |
| Ollama 本地 | Llama3 / Qwen2 / DeepSeek | http://localhost:11434/v1 |
| DeepSeek | DeepSeek-Chat | https://api.deepseek.com/v1 |
| 硅基流动 | 开源模型 | https://api.siliconflow.cn/v1 |

大部分国产模型兼容 OpenAI API 格式，统一用 `langchain_openai.ChatOpenAI` 接入。

---

## 五、流式响应

```
后端:
  FastAPI StreamingResponse(media_type="text/event-stream")
  → yield f"data: {json.dumps(chunk)}\n\n"

前端:
  fetch + ReadableStream / SSE polyfill
  → 实时追加到消息气泡
```

---

## 项目结构

```
rag_start/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI 入口
│   │   ├── api/
│   │   │   ├── auth.py              # 登录 / 注册 / Token
│   │   │   ├── chat.py              # 对话（流式 SSE）
│   │   │   ├── knowledge_bases.py   # 知识库 CRUD + 权限管理
│   │   │   ├── documents.py         # 文档上传/管理/预览
│   │   │   └── history.py           # 对话历史
│   │   ├── core/
│   │   │   ├── config.py            # pydantic-settings
│   │   │   ├── dependencies.py      # 依赖注入
│   │   │   ├── security.py          # JWT / bcrypt
│   │   │   ├── permissions.py       # 权限解析引擎 (Policy Engine)
│   │   │   └── desensitize.py       # 数据脱敏引擎 (NER + 正则)
│   │   ├── rag/
│   │   │   ├── llm.py               # LLM 工厂
│   │   │   ├── embeddings.py        # Embedding 工厂
│   │   │   ├── vectorstore.py       # Milvus 连接管理
│   │   │   ├── retriever.py         # 检索策略
│   │   │   ├── chain.py             # RAG 链
│   │   │   └── chunker.py           # 分块配置
│   │   ├── document/
│   │   │   ├── loader.py            # 多格式加载
│   │   │   ├── splitter.py          # 分块
│   │   │   ├── parser.py            # 格式解析
│   │   │   └── indexer.py           # 索引管线（解析→分块→写入 Milvus）
│   │   └── models/
│   │       ├── user.py              # User / UserRole
│   │       ├── knowledge_base.py    # KnowledgeBase / KBPermission
│   │       ├── document.py          # Document / DocumentPermission
│   │       └── chat.py              # Conversation / Message
│   ├── alembic/
│   │   └── versions/
│   ├── tests/
│   ├── requirements.txt
│   ├── .env.example
│   └── alembic.ini
├── frontend/
│   ├── src/
│   │   ├── views/
│   │   │   ├── LoginView.vue
│   │   │   ├── ChatView.vue
│   │   │   ├── KBView.vue           # 知识库管理（创建/权限/文档）
│   │   │   └── AdminView.vue        # 超级管理后台
│   │   ├── components/
│   │   │   ├── ChatMessage.vue
│   │   │   ├── ChatInput.vue
│   │   │   ├── KBList.vue           # 知识库列表（按权限过滤）
│   │   │   ├── KBPermissionDialog.vue  # 知识库权限设置弹窗
│   │   │   ├── DocUpload.vue
│   │   │   ├── DocList.vue
│   │   │   └── DocPreview.vue
│   │   ├── api/index.ts
│   │   ├── stores/
│   │   │   ├── auth.ts
│   │   │   ├── chat.ts
│   │   │   └── kb.ts                # 知识库状态
│   │   ├── router/index.ts
│   │   └── utils/sse.ts
│   ├── package.json
│   └── vite.config.ts
├── docker-compose.yml
├── deploy/
│   ├── local.md
│   ├── docker.md
│   └── cloud.md
├── scripts/
│   ├── init_milvus.py
│   └── seed_data.py
├── AGENTS.md
└── README.md
```

---

## 部署方案

### 方案 A：本地开发

```bash
conda activate mimo_test
cd backend && pip install -r requirements.txt
python -m spacy download zh_core_web_sm   # 中文 NER 模型（脱敏用，仅首次）

# Milvus（Docker）
docker-compose up -d etcd minio milvus

# 后端
cp .env.example .env   # 填 API Key
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 前端
cd ../frontend && npm install && npm run dev

# 创建管理员
python -m app.scripts.create_admin
```

### 方案 B：Docker 单机

```yaml
services:
  app:
    build: ./backend
    ports: ["8000:8000"]
    env_file: .env
    depends_on: [milvus]
    volumes:
      - ./data/uploads:/app/uploads

  frontend:
    build: ./frontend
    ports: ["80:80"]
    depends_on: [app]

  milvus:
    image: milvusdb/milvus:v2.4-latest
    ports: ["19530:19530"]
    volumes: [milvus_data:/var/lib/milvus]
    environment:
      ETCD_ENDPOINTS: etcd:2379
      MINIO_ADDRESS: minio:9000

  etcd:
    image: quay.io/coreos/etcd:v3.5.5
    command: etcd -advertise-client-urls=http://127.0.0.1:2379 -listen-client-urls http://0.0.0.0:2379 --data-dir /etcd
    volumes: [etcd_data:/etcd]

  minio:
    image: minio/minio:latest
    command: minio server /minio_data
    environment:
      MINIO_ACCESS_KEY: minioadmin
      MINIO_SECRET_KEY: minioadmin
    volumes: [minio_data:/minio_data]

volumes:
  milvus_data:
  etcd_data:
  minio_data:
```

### 方案 C：云部署

| 资源 | 规格 | 说明 |
|------|------|------|
| ECS | 2C4G 起步 | app + frontend + Milvus |
| 云数据库（可选） | PostgreSQL | 替代 SQLite |
| OSS / COS | — | 原始文件存储 |
| 域名 + HTTPS | Let's Encrypt | 生产必须 |

> 文档量级可调：
> - **< 1 万文档**：单机 Milvus，单 Collection + Partition Key
> - **1-10 万文档**：按知识库分 Collection
> - **> 10 万文档**：Zilliz Cloud 全托管 + 分 Collection

---

## 依赖清单

### 后端

```txt
# Web 框架
fastapi>=0.110.0
uvicorn[standard]>=0.29.0
python-multipart>=0.0.9

# 认证
pyjwt>=2.8.0
bcrypt>=4.1.0
passlib[bcrypt]>=1.7.4

# LangChain
langchain>=0.2.0
langchain-community>=0.2.0
langchain-core>=0.2.0
langchain-openai>=0.1.0

# 向量库 & Embedding
pymilvus>=2.4.0
sentence-transformers>=2.7.0
rank-bm25>=0.2.2

# 文档解析
unstructured>=0.13.0
pypdf>=4.0.0
python-docx>=1.1.0
markdown>=3.6.0
beautifulsoup4>=4.12.0
httpx>=0.27.0

# 数据库
sqlalchemy>=2.0.0
alembic>=1.13.0
aiosqlite>=0.20.0

# 数据脱敏（第三方 API 时需要）
presidio-analyzer>=2.2.0
presidio-anonymizer>=2.2.0
spacy>=3.7.0

# 工具
pydantic>=2.0.0
pydantic-settings>=2.0.0
python-dotenv>=1.0.0
```

### 前端

```json
{
  "dependencies": {
    "vue": "^3.4.0",
    "vue-router": "^4.3.0",
    "pinia": "^2.1.0",
    "axios": "^1.7.0",
    "markdown-it": "^14.0.0",
    "highlight.js": "^11.9.0"
  },
  "devDependencies": {
    "@vitejs/plugin-vue": "^5.0.0",
    "vite": "^5.2.0",
    "typescript": "^5.4.0"
  }
}
```

---

## API 概览

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| POST | `/api/auth/login` | 登录 | × |
| POST | `/api/auth/register` | 注册（可关闭） | × |
| GET | `/api/auth/me` | 当前用户 | ✓ |
| **知识库** | | | |
| POST | `/api/kbs` | 创建知识库 | admin+ |
| GET | `/api/kbs` | 知识库列表（按权限过滤） | ✓ |
| GET | `/api/kbs/{id}` | 知识库详情 | kb_read |
| PUT | `/api/kbs/{id}` | 更新知识库 | kb_admin |
| DELETE | `/api/kbs/{id}` | 删除知识库 | kb_admin |
| POST | `/api/kbs/{id}/permissions` | 授权用户/角色 | kb_admin |
| DELETE | `/api/kbs/{id}/permissions/{pid}` | 撤销授权 | kb_admin |
| **文档** | | | |
| POST | `/api/kbs/{id}/docs` | 上传文档到知识库 | kb_admin |
| GET | `/api/kbs/{id}/docs` | 知识库文档列表 | kb_read |
| GET | `/api/docs/{id}/preview` | 查看原文 | kb_admin |
| DELETE | `/api/docs/{id}` | 删除文档 | kb_admin |
| **对话** | | | |
| POST | `/api/chat` | 发送问题（流式 SSE） | ✓ |
| GET | `/api/conversations` | 对话列表 | ✓ |
| GET | `/api/conversations/{id}/messages` | 消息历史 | ✓ |
| DELETE | `/api/conversations/{id}` | 删除对话 | ✓ |
