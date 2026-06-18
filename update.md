# 更新记录

## 2026-06-18 11:02:52

### Milvus Docker 镜像修改
- 修改 `docker-compose.yml` 中 Milvus 镜像为本地版本 `milvusdb/milvus:master-20260615-270df100-amd64`

### 代码修复
1. **文档权限检查集成**
   - 文件: `backend/app/rag/chain.py`
   - 修改 `rag_stream()` 函数，添加 `user` 和 `db` 参数
   - 集成 `permission_engine.is_doc_denied()` 进行文档级权限过滤
   
2. **调用处更新**
   - 文件: `backend/app/api/chat.py`
   - 在 `event_stream()` 中传递 `user` 和 `db` 参数到 `rag_stream()`

3. **清理未使用依赖**
   - 文件: `backend/requirements.txt`
   - 移除未使用的 `unstructured>=0.13.0` 依赖

### 已修复问题确认
- ✅ sources 列表填充 - 已正确返回元数据
- ✅ 历史消息类型 - 已正确使用 HumanMessage/AIMessage
- ✅ 文档删除清理 Milvus 向量 - 已调用 delete_by_doc_id
- ✅ 文件上传验证 - 已检查扩展名和文件大小
- ✅ CORS 配置 - 已限制来源
- ✅ 速率限制 - 已添加 RateLimiter
- ✅ SECRET_KEY - 已自动生成
- ✅ BM25 混合搜索 - 已使用 rank_bm25 实现
- ✅ is_doc_denied 调用 - 已集成到检索流程

### 待处理问题
- ⏸️ Milvus 异步化 - pymilvus 是同步客户端，需评估异步方案
- ❌ 零测试 - backend/tests/ 只有 __init__.py

### 项目记忆更新
- 更新 `MEMORY.md` 中"已发现的持久知识"部分，标记已修复问题