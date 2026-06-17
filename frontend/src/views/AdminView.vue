<template>
  <div class="admin-page">
    <header class="admin-header">
      <h1>系统管理</h1>
      <div class="header-actions">
        <router-link to="/" class="back-link">返回对话</router-link>
      </div>
    </header>

    <div class="admin-tabs">
      <button :class="{ active: tab === 'users' }" @click="tab = 'users'">用户管理</button>
      <button :class="{ active: tab === 'stats' }" @click="tab = 'stats'">使用统计</button>
    </div>

    <!-- 用户管理 -->
    <div v-if="tab === 'users'" class="admin-section">
      <div class="section-header">
        <h2>用户列表</h2>
        <button class="create-btn" @click="showCreateUser = true">添加用户</button>
      </div>
      <table class="data-table">
        <thead>
          <tr>
            <th>ID</th>
            <th>用户名</th>
            <th>角色</th>
            <th>状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in users" :key="u.id">
            <td>{{ u.id }}</td>
            <td>{{ u.username }}</td>
            <td>
              <select v-model="u.role" @change="updateRole(u)" :disabled="u.id === currentUserId">
                <option value="user">普通用户</option>
                <option value="kb_admin">知识库管理员</option>
                <option value="super_admin">超级管理员</option>
              </select>
            </td>
            <td>
              <span class="status-badge" :class="u.is_active ? 'active' : 'inactive'">
                {{ u.is_active ? '启用' : '禁用' }}
              </span>
            </td>
            <td class="actions">
              <button
                v-if="u.id !== currentUserId"
                @click="toggleActive(u)"
                class="btn-sm"
              >
                {{ u.is_active ? '禁用' : '启用' }}
              </button>
              <button
                v-if="u.id !== currentUserId"
                class="btn-sm btn-danger"
                @click="deleteUser(u.id)"
              >
                删除
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 使用统计 -->
    <div v-if="tab === 'stats'" class="admin-section">
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-icon">👤</div>
          <div class="stat-info">
            <h3>用户总数</h3>
            <p class="stat-value">{{ stats.totalUsers }}</p>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">📚</div>
          <div class="stat-info">
            <h3>知识库总数</h3>
            <p class="stat-value">{{ stats.totalKBs }}</p>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">📄</div>
          <div class="stat-info">
            <h3>文档总数</h3>
            <p class="stat-value">{{ stats.totalDocs }}</p>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">💬</div>
          <div class="stat-info">
            <h3>对话总数</h3>
            <p class="stat-value">{{ stats.totalConversations }}</p>
          </div>
        </div>
      </div>
    </div>

    <!-- 添加用户弹窗 -->
    <div v-if="showCreateUser" class="modal-overlay" @click.self="showCreateUser = false">
      <div class="modal">
        <h2>添加用户</h2>
        <div class="form-group">
          <label>用户名</label>
          <input v-model="newUser.username" placeholder="输入用户名" />
        </div>
        <div class="form-group">
          <label>密码</label>
          <input v-model="newUser.password" type="password" placeholder="输入密码" />
        </div>
        <div class="form-group">
          <label>角色</label>
          <select v-model="newUser.role">
            <option value="user">普通用户</option>
            <option value="kb_admin">知识库管理员</option>
            <option value="super_admin">超级管理员</option>
          </select>
        </div>
        <div class="modal-actions">
          <button @click="showCreateUser = false">取消</button>
          <button @click="handleCreateUser" :disabled="!newUser.username || !newUser.password">创建</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { useAuthStore } from '../stores/auth'
import api from '../api'
import { toast } from '../utils/toast'

const authStore = useAuthStore()
const currentUserId = computed(() => authStore.user?.id)

const tab = ref('users')
const users = ref<any[]>([])
const stats = ref({ totalUsers: 0, totalKBs: 0, totalDocs: 0, totalConversations: 0 })
const showCreateUser = ref(false)
const newUser = ref({ username: '', password: '', role: 'user' })

onMounted(async () => {
  await fetchUsers()
  await fetchStats()
})

async function fetchUsers() {
  try {
    const res = await api.get('/api/admin/users')
    users.value = res.data
  } catch (e) {
    console.error(e)
  }
}

async function fetchStats() {
  try {
    const res = await api.get('/api/admin/stats')
    stats.value = res.data
  } catch (e) {
    console.error(e)
  }
}

async function handleCreateUser() {
  try {
    await api.post('/api/admin/users', newUser.value)
    toast.success('用户创建成功')
    showCreateUser.value = false
    newUser.value = { username: '', password: '', role: 'user' }
    await fetchUsers()
  } catch (e) {
    // error handled by interceptor
  }
}

async function updateRole(user: any) {
  try {
    await api.put(`/api/admin/users/${user.id}/role`, { role: user.role })
    toast.success('角色已更新')
  } catch (e) {
    await fetchUsers()
  }
}

async function toggleActive(user: any) {
  try {
    await api.put(`/api/admin/users/${user.id}/active`, { is_active: !user.is_active })
    user.is_active = !user.is_active
    toast.success(user.is_active ? '已启用' : '已禁用')
  } catch (e) {
    // error handled by interceptor
  }
}

async function deleteUser(id: number) {
  if (!confirm('确定删除此用户？')) return
  try {
    await api.delete(`/api/admin/users/${id}`)
    toast.success('用户已删除')
    await fetchUsers()
  } catch (e) {
    // error handled by interceptor
  }
}
</script>

<style scoped>
.admin-page {
  max-width: 1000px;
  margin: 0 auto;
  padding: 20px;
}

.admin-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
}

.admin-header h1 {
  font-size: 24px;
}

.back-link {
  color: #667eea;
  text-decoration: none;
  font-size: 14px;
}

.admin-tabs {
  display: flex;
  gap: 4px;
  margin-bottom: 24px;
  border-bottom: 2px solid #eee;
}

.admin-tabs button {
  padding: 10px 20px;
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  margin-bottom: -2px;
  cursor: pointer;
  font-size: 14px;
  color: #666;
}

.admin-tabs button.active {
  color: #667eea;
  border-bottom-color: #667eea;
}

.admin-section {
  background: white;
  border-radius: 8px;
  padding: 20px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.section-header h2 {
  font-size: 18px;
}

.create-btn {
  padding: 8px 16px;
  background: #667eea;
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 14px;
}

.data-table {
  width: 100%;
  border-collapse: collapse;
}

.data-table th,
.data-table td {
  padding: 12px;
  text-align: left;
  border-bottom: 1px solid #eee;
  font-size: 14px;
}

.data-table th {
  font-weight: 600;
  color: #666;
}

.data-table select {
  padding: 6px 8px;
  border: 1px solid #ddd;
  border-radius: 4px;
  font-size: 13px;
}

.status-badge {
  padding: 4px 10px;
  border-radius: 12px;
  font-size: 12px;
  font-weight: 500;
}

.status-badge.active {
  background: #d4edda;
  color: #155724;
}

.status-badge.inactive {
  background: #f8d7da;
  color: #721c24;
}

.actions {
  display: flex;
  gap: 6px;
}

.btn-sm {
  padding: 4px 10px;
  border: 1px solid #ddd;
  border-radius: 4px;
  background: white;
  cursor: pointer;
  font-size: 12px;
}

.btn-sm.btn-danger {
  color: #e74c3c;
  border-color: #e74c3c;
}

.btn-sm.btn-danger:hover {
  background: #e74c3c;
  color: white;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 16px;
}

.stat-card {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 20px;
  background: #f8f9fa;
  border-radius: 8px;
}

.stat-icon {
  font-size: 32px;
}

.stat-info h3 {
  font-size: 14px;
  color: #666;
  margin-bottom: 4px;
}

.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: #333;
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
  max-width: 400px;
}

.modal h2 {
  margin-bottom: 20px;
  font-size: 18px;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  margin-bottom: 6px;
  font-weight: 500;
  font-size: 14px;
}

.form-group input,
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
  font-size: 14px;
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

.modal-actions button:disabled {
  background: #ccc;
  cursor: not-allowed;
}
</style>
