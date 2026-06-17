import { defineStore } from 'pinia'
import { ref } from 'vue'
import api from '../api'

export const useChatStore = defineStore('chat', () => {
  const conversations = ref<any[]>([])
  const currentConversationId = ref<number | null>(null)
  const messages = ref<any[]>([])
  const loading = ref(false)

  async function fetchConversations() {
    const res = await api.get('/api/conversations')
    conversations.value = res.data
  }

  async function fetchMessages(convId: number) {
    currentConversationId.value = convId
    const res = await api.get(`/api/conversations/${convId}/messages`)
    messages.value = res.data
  }

  function startNewConversation() {
    currentConversationId.value = null
    messages.value = []
  }

  async function deleteConversation(convId: number) {
    await api.delete(`/api/conversations/${convId}`)
    conversations.value = conversations.value.filter(c => c.id !== convId)
    if (currentConversationId.value === convId) {
      currentConversationId.value = null
      messages.value = []
    }
  }

  return {
    conversations,
    currentConversationId,
    messages,
    loading,
    fetchConversations,
    fetchMessages,
    startNewConversation,
    deleteConversation,
  }
})
