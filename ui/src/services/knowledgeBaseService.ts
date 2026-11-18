
import api from './api'
import type { KnowledgeBase, KnowledgeBaseRequest } from '../types/api'

const knowledgeBaseService = {
  getAll: async (): Promise<KnowledgeBase[]> => {
    const response = await api.get<KnowledgeBase[]>('/knowledge-bases')
    return response.data
  },

  getById: async (kbId: string): Promise<KnowledgeBase> => {
    const response = await api.get<KnowledgeBase>(
      `/knowledge-bases/${encodeURIComponent(kbId)}`,
    )
    return response.data
  },

  create: async (data: KnowledgeBaseRequest): Promise<KnowledgeBase> => {
    const response = await api.post<KnowledgeBase>('/knowledge-bases', data)
    return response.data
  },

  delete: async (kbId: string): Promise<void> => {
    await api.delete(`/knowledge-bases/${encodeURIComponent(kbId)}`)
  },
}

export default knowledgeBaseService
