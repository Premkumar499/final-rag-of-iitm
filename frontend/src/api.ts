import type { AskResponse, HealthResponse } from './types'

const API_BASE = import.meta.env.VITE_API_BASE_URL || ''

export async function checkHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/api/health`)
  if (!res.ok) {
    throw new Error(`Health check failed (${res.status})`)
  }
  return res.json()
}

export async function askQuestion(params: {
  query: string
  topK: number
  image?: File | null
}): Promise<AskResponse> {
  const formData = new FormData()
  formData.append('query', params.query)
  formData.append('top_k', String(params.topK))
  if (params.image) {
    formData.append('image', params.image)
  }

  const res = await fetch(`${API_BASE}/api/ask`, {
    method: 'POST',
    body: formData,
  })

  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const err = await res.json()
      if (err?.detail) detail = String(err.detail)
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail)
  }

  return res.json()
}
