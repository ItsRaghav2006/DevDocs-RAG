import api from './api'
import type {
  DocumentListItem,
  DocumentUploadResponse,
  Job,
} from '../types/api'

const documentService = {
  listDocuments: async (kbId: string, signal?: AbortSignal): Promise<DocumentListItem[]> => {
    const response = await api.get<DocumentListItem[]>(
      `/knowledge-bases/${encodeURIComponent(kbId)}/documents`,
      { signal },
    )
    return response.data
  },

  uploadDocument: async (
    kbId: string,
    file: File,
  ): Promise<DocumentUploadResponse> => {
    const formData = new FormData()
    formData.append('file', file)
    const response = await api.post<DocumentUploadResponse>(
      `/knowledge-bases/${encodeURIComponent(kbId)}/documents`,
      formData,
    )
    return response.data
  },

  deleteDocument: async (kbId: string, documentId: string): Promise<void> => {
    await api.delete(
      `/knowledge-bases/${encodeURIComponent(kbId)}/documents/${encodeURIComponent(documentId)}`,
    )
  },

  listJobs: async (kbId: string, signal?: AbortSignal): Promise<Job[]> => {
    const response = await api.get<Job[]>(
      `/knowledge-bases/${encodeURIComponent(kbId)}/jobs`,
      { signal },
    )
    return response.data
  },

  getJob: async (kbId: string, jobId: string): Promise<Job> => {
    const response = await api.get<Job>(
      `/knowledge-bases/${encodeURIComponent(kbId)}/jobs/${encodeURIComponent(jobId)}`,
    )
    return response.data
  },
}

export default documentService
