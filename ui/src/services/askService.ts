import api from './api'
import type { AskRequest, AskResponse } from '../types/api'

const askService = {
  askKnowledgeBase: async (
    kbId: string,
    request: AskRequest,
    signal?: AbortSignal,
  ): Promise<AskResponse> => {
    const response = await api.post<AskResponse>(
      `/knowledge-bases/${encodeURIComponent(kbId)}/ask`,
      request,
      // The API shares 300 seconds across retrieval and both generation attempts.
      { timeout: 315_000, signal },
    )
    return response.data
  },
}

export default askService
