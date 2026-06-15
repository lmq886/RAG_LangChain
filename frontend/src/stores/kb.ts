import { defineStore } from 'pinia'
import { ref } from 'vue'
import api from '../api'

export const useKBStore = defineStore('kb', () => {
  const knowledgeBases = ref<any[]>([])
  const loading = ref(false)

  async function fetchKBs() {
    loading.value = true
    try {
      const res = await api.get('/api/kbs')
      knowledgeBases.value = res.data
    } finally {
      loading.value = false
    }
  }

  async function createKB(data: { name: string; description?: string; is_public?: boolean }) {
    await api.post('/api/kbs', data)
    await fetchKBs()
  }

  async function deleteKB(id: number) {
    await api.delete(`/api/kbs/${id}`)
    await fetchKBs()
  }

  return { knowledgeBases, loading, fetchKBs, createKB, deleteKB }
})
