<template>
  <div class="chat-layout">
    <aside class="sidebar">
      <div class="sidebar-header">
        <h2>对话列表</h2>
        <button class="new-btn" @click="newChat">+ 新对话</button>
      </div>
      <div class="conversation-list">
        <div
          v-for="conv in chatStore.conversations"
          :key="conv.id"
          class="conv-item"
          :class="{ active: chatStore.currentConversationId === conv.id }"
          @click="loadConversation(conv.id)"
        >
          <span class="conv-title">{{ conv.title || '新对话' }}</span>
          <button class="conv-delete" @click.stop="handleDeleteConv(conv.id)" title="删除">×</button>
        </div>
      </div>
      <div class="sidebar-footer">
        <router-link to="/knowledge-bases" class="nav-link">知识库管理</router-link>
        <router-link v-if="isAdmin" to="/admin" class="nav-link">系统管理</router-link>
        <button class="logout-btn" @click="logout">退出登录</button>
      </div>
    </aside>

    <main class="chat-main">
      <div class="messages" ref="messagesRef">
        <div v-for="msg in chatStore.messages" :key="msg.id" class="message" :class="msg.role">
          <div class="message-content" v-html="renderMarkdown(msg.content)"></div>
        </div>
        <div v-if="streaming" class="message assistant">
          <div class="message-content" v-html="renderMarkdown(streamText)"></div>
        </div>
      </div>

      <div class="input-area">
        <textarea
          v-model="inputText"
          @keydown.enter.exact="sendMessage"
          placeholder="输入你的问题... (Enter 发送)"
          rows="3"
        ></textarea>
        <button @click="sendMessage" :disabled="!inputText.trim() || chatStore.loading">
          发送
        </button>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { useChatStore } from '../stores/chat'
import { useAuthStore } from '../stores/auth'
import api from '../api'
import MarkdownIt from 'markdown-it'

const router = useRouter()
const chatStore = useChatStore()
const authStore = useAuthStore()

const isAdmin = computed(() => {
  const roles = authStore.user?.roles || []
  return roles.includes('super_admin')
})

const inputText = ref('')
const streaming = ref(false)
const streamText = ref('')
const messagesRef = ref<HTMLElement>()

const md = new MarkdownIt()

function renderMarkdown(text: string) {
  return md.render(text || '')
}

onMounted(() => {
  chatStore.fetchConversations()
})

async function loadConversation(id: number) {
  await chatStore.fetchMessages(id)
  await nextTick()
  scrollToBottom()
}

function newChat() {
  chatStore.startNewConversation()
  inputText.value = ''
  streamText.value = ''
}

async function handleDeleteConv(convId: number) {
  if (!confirm('确定删除此对话？')) return
  await chatStore.deleteConversation(convId)
}

function scrollToBottom() {
  if (messagesRef.value) {
    messagesRef.value.scrollTop = messagesRef.value.scrollHeight
  }
}

async function sendMessage() {
  const msg = inputText.value.trim()
  if (!msg || chatStore.loading) return

  inputText.value = ''
  streaming.value = true
  streamText.value = ''
  chatStore.loading = true

  chatStore.messages.push({ id: Date.now(), role: 'user', content: msg })
  await nextTick()
  scrollToBottom()

  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${authStore.token}`,
      },
      body: JSON.stringify({
        message: msg,
        conversation_id: chatStore.currentConversationId,
      }),
    })

    const reader = response.body?.getReader()
    const decoder = new TextDecoder()

    if (reader) {
      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        const text = decoder.decode(value)
        const lines = text.split('\n')

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.slice(6))
              if (data.type === 'chunk') {
                streamText.value += data.content
                await nextTick()
                scrollToBottom()
              } else if (data.type === 'done') {
                chatStore.messages.push({
                  id: Date.now(),
                  role: 'assistant',
                  content: streamText.value,
                })
                streamText.value = ''
              }
            } catch {}
          }
        }
      }
    }

    chatStore.fetchConversations()
  } catch (e) {
    console.error('发送失败:', e)
  } finally {
    streaming.value = false
    chatStore.loading = false
    scrollToBottom()
  }
}

function logout() {
  authStore.logout()
  router.push('/login')
}
</script>

<style scoped>
.chat-layout {
  display: flex;
  height: 100vh;
}

.sidebar {
  width: 260px;
  background: #1a1a2e;
  color: white;
  display: flex;
  flex-direction: column;
}

.sidebar-header {
  padding: 20px;
  border-bottom: 1px solid #2a2a4a;
}

.sidebar-header h2 {
  font-size: 16px;
  margin-bottom: 12px;
}

.new-btn {
  width: 100%;
  padding: 10px;
  background: #667eea;
  color: white;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  font-size: 14px;
}

.conversation-list {
  flex: 1;
  overflow-y: auto;
  padding: 10px;
}

.conv-item {
  display: flex;
  align-items: center;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  margin-bottom: 4px;
  font-size: 14px;
}

.conv-item:hover {
  background: #2a2a4a;
}

.conv-item.active {
  background: #667eea;
}

.conv-title {
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.conv-delete {
  display: none;
  background: transparent;
  border: none;
  color: #aaa;
  font-size: 16px;
  cursor: pointer;
  padding: 0 4px;
  line-height: 1;
}

.conv-item:hover .conv-delete {
  display: block;
}

.conv-delete:hover {
  color: #e74c3c;
}

.sidebar-footer {
  padding: 15px 20px;
  border-top: 1px solid #2a2a4a;
}

.nav-link {
  display: block;
  color: #aaa;
  text-decoration: none;
  margin-bottom: 10px;
  font-size: 14px;
}

.nav-link:hover {
  color: white;
}

.logout-btn {
  width: 100%;
  padding: 8px;
  background: transparent;
  color: #e74c3c;
  border: 1px solid #e74c3c;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
}

.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
}

.messages {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
}

.message {
  margin-bottom: 16px;
  max-width: 80%;
}

.message.user {
  margin-left: auto;
}

.message.assistant {
  margin-right: auto;
}

.message-content {
  padding: 12px 16px;
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.6;
}

.message.user .message-content {
  background: #667eea;
  color: white;
}

.message.assistant .message-content {
  background: white;
  border: 1px solid #eee;
}

.input-area {
  padding: 20px;
  border-top: 1px solid #eee;
  background: white;
  display: flex;
  gap: 12px;
  align-items: flex-end;
}

.input-area textarea {
  flex: 1;
  padding: 12px;
  border: 1px solid #ddd;
  border-radius: 8px;
  resize: none;
  font-size: 14px;
  font-family: inherit;
}

.input-area textarea:focus {
  outline: none;
  border-color: #667eea;
}

.input-area button {
  padding: 12px 24px;
  background: #667eea;
  color: white;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  font-size: 14px;
}

.input-area button:disabled {
  background: #ccc;
}
</style>
