<template>
  <div class="kb-page">
    <header class="kb-header">
      <h1>知识库管理</h1>
      <div class="header-actions">
        <router-link to="/" class="back-link">返回对话</router-link>
        <button @click="showCreate = true" class="create-btn">创建知识库</button>
      </div>
    </header>

    <div class="kb-list">
      <div v-if="kbStore.loading" class="loading">加载中...</div>
      <div v-else-if="kbStore.knowledgeBases.length === 0" class="empty">暂无知识库</div>
      <div v-for="kb in kbStore.knowledgeBases" :key="kb.id" class="kb-card">
        <div class="kb-info">
          <h3>{{ kb.name }}</h3>
          <p>{{ kb.description || '无描述' }}</p>
          <span class="kb-meta">
            {{ kb.is_public ? '公开' : '私有' }} | 分块大小: {{ kb.chunk_size }}
          </span>
        </div>
        <div class="kb-actions">
          <button @click="selectedKB = kb; showDocs = true">文档管理</button>
          <button @click="selectedKB = kb; showPerm = true">权限设置</button>
          <button class="delete-btn" @click="handleDelete(kb.id)">删除</button>
        </div>
      </div>
    </div>

    <div v-if="showCreate" class="modal-overlay" @click.self="showCreate = false">
      <div class="modal">
        <h2>创建知识库</h2>
        <div class="form-group">
          <label>名称</label>
          <input v-model="newKB.name" placeholder="知识库名称" />
        </div>
        <div class="form-group">
          <label>描述</label>
          <textarea v-model="newKB.description" placeholder="可选描述"></textarea>
        </div>
        <div class="form-group">
          <label>
            <input type="checkbox" v-model="newKB.is_public" /> 公开（所有用户可访问）
          </label>
        </div>
        <div class="modal-actions">
          <button @click="showCreate = false">取消</button>
          <button @click="handleCreate" :disabled="!newKB.name">创建</button>
        </div>
      </div>
    </div>

    <div v-if="showDocs && selectedKB" class="modal-overlay" @click.self="showDocs = false">
      <div class="modal modal-lg">
        <h2>文档管理 - {{ selectedKB.name }}</h2>
        <div class="doc-upload">
          <input type="file" ref="fileInput" @change="handleUpload" multiple hidden />
          <button @click="($refs.fileInput as HTMLInputElement).click()">上传文档</button>
        </div>
        <div class="doc-list">
          <div v-for="doc in documents" :key="doc.id" class="doc-item">
            <span>{{ doc.filename }}</span>
            <span class="doc-status" :class="doc.status">{{ doc.status }}</span>
            <span>{{ doc.chunk_count }} 个分块</span>
            <button class="small-btn" @click="handleDeleteDoc(doc.id)">删除</button>
          </div>
        </div>
        <div class="modal-actions">
          <button @click="showDocs = false">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="showPerm && selectedKB" class="modal-overlay" @click.self="showPerm = false">
      <div class="modal">
        <h2>权限设置 - {{ selectedKB.name }}</h2>
        <div class="form-group">
          <label>用户 ID</label>
          <input v-model.number="permForm.user_id" type="number" placeholder="输入用户 ID" />
        </div>
        <div class="form-group">
          <label>角色</label>
          <select v-model="permForm.role">
            <option value="">不按角色</option>
            <option value="user">普通用户</option>
            <option value="kb_admin">知识库管理员</option>
          </select>
        </div>
        <div class="form-group">
          <label>权限</label>
          <select v-model="permForm.permission">
            <option value="read">只读</option>
            <option value="admin">管理</option>
          </select>
        </div>
        <div class="modal-actions">
          <button @click="showPerm = false">关闭</button>
          <button @click="handleGrant">授权</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, watch } from 'vue'
import { useKBStore } from '../stores/kb'
import api from '../api'

const kbStore = useKBStore()

const showCreate = ref(false)
const showDocs = ref(false)
const showPerm = ref(false)
const selectedKB = ref<any>(null)
const documents = ref<any[]>([])

const newKB = ref({ name: '', description: '', is_public: false })
const permForm = ref({ user_id: null as number | null, role: '', permission: 'read' })

onMounted(() => {
  kbStore.fetchKBs()
})

watch(selectedKB, async (kb) => {
  if (kb && showDocs.value) {
    const res = await api.get(`/api/kbs/${kb.id}/docs`)
    documents.value = res.data
  }
})

async function handleCreate() {
  await kbStore.createKB(newKB.value)
  showCreate.value = false
  newKB.value = { name: '', description: '', is_public: false }
}

async function handleDelete(id: number) {
  if (confirm('确定删除此知识库？')) {
    await kbStore.deleteKB(id)
  }
}

async function handleUpload(e: Event) {
  const files = (e.target as HTMLInputElement).files
  if (!files || !selectedKB.value) return

  for (const file of files) {
    const formData = new FormData()
    formData.append('file', file)
    await api.post(`/api/kbs/${selectedKB.value.id}/docs`, formData)
  }

  const res = await api.get(`/api/kbs/${selectedKB.value.id}/docs`)
  documents.value = res.data
}

async function handleDeleteDoc(docId: number) {
  if (confirm('确定删除此文档？')) {
    await api.delete(`/api/docs/${docId}`)
    const res = await api.get(`/api/kbs/${selectedKB.value.id}/docs`)
    documents.value = res.data
  }
}

async function handleGrant() {
  if (!selectedKB.value) return
  await api.post(`/api/kbs/${selectedKB.value.id}/permissions`, permForm.value)
  alert('授权成功')
  permForm.value = { user_id: null, role: '', permission: 'read' }
}
</script>

<style scoped>
.kb-page {
  max-width: 900px;
  margin: 0 auto;
  padding: 20px;
}

.kb-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
}

.header-actions {
  display: flex;
  gap: 12px;
  align-items: center;
}

.back-link {
  color: #667eea;
  text-decoration: none;
}

.create-btn {
  padding: 8px 16px;
  background: #667eea;
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
}

.kb-card {
  background: white;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 12px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}

.kb-info h3 {
  margin-bottom: 4px;
}

.kb-meta {
  font-size: 12px;
  color: #999;
}

.kb-actions {
  display: flex;
  gap: 8px;
}

.kb-actions button {
  padding: 6px 12px;
  border: 1px solid #ddd;
  border-radius: 4px;
  background: white;
  cursor: pointer;
  font-size: 13px;
}

.delete-btn {
  color: #e74c3c !important;
  border-color: #e74c3c !important;
}

.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 100;
}

.modal {
  background: white;
  border-radius: 12px;
  padding: 24px;
  width: 100%;
  max-width: 500px;
  max-height: 80vh;
  overflow-y: auto;
}

.modal-lg {
  max-width: 700px;
}

.modal h2 {
  margin-bottom: 20px;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  margin-bottom: 6px;
  font-weight: 500;
}

.form-group input,
.form-group textarea,
.form-group select {
  width: 100%;
  padding: 10px;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 14px;
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 20px;
}

.modal-actions button {
  padding: 8px 16px;
  border-radius: 6px;
  cursor: pointer;
}

.modal-actions button:first-child {
  border: 1px solid #ddd;
  background: white;
}

.modal-actions button:last-child {
  background: #667eea;
  color: white;
  border: none;
}

.doc-upload {
  margin-bottom: 16px;
}

.doc-upload button {
  padding: 8px 16px;
  background: #27ae60;
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
}

.doc-list {
  max-height: 300px;
  overflow-y: auto;
}

.doc-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px;
  border-bottom: 1px solid #eee;
  font-size: 14px;
}

.doc-status {
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
}

.doc-status.ready {
  background: #d4edda;
  color: #155724;
}

.doc-status.processing {
  background: #fff3cd;
  color: #856404;
}

.doc-status.failed {
  background: #f8d7da;
  color: #721c24;
}

.small-btn {
  padding: 4px 8px;
  font-size: 12px;
  border: 1px solid #ddd;
  border-radius: 4px;
  background: white;
  cursor: pointer;
}

.loading,
.empty {
  text-align: center;
  padding: 40px;
  color: #999;
}
</style>
