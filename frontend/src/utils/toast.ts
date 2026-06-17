import { ref } from 'vue'

export interface Toast {
  id: number
  message: string
  type: 'success' | 'error' | 'warning' | 'info'
}

export const toasts = ref<Toast[]>([])
let counter = 0

function add(message: string, type: Toast['type'] = 'info', duration = 3000) {
  const id = ++counter
  toasts.value.push({ id, message, type })
  setTimeout(() => remove(id), duration)
}

export function remove(id: number) {
  toasts.value = toasts.value.filter(t => t.id !== id)
}

export const toast = {
  success: (msg: string) => add(msg, 'success'),
  error: (msg: string) => add(msg, 'error', 5000),
  warning: (msg: string) => add(msg, 'warning'),
  info: (msg: string) => add(msg, 'info'),
}
