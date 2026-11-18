
import axios from 'axios'

export interface ApiError extends Error {
  status?: number
  kind?: 'timeout' | 'network'
}

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
  timeout: 30000,
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response) {
      const detail = error.response.data?.detail
      const message = typeof detail === 'string'
        ? detail
        : `Request failed with status ${error.response.status}`
      const apiError: ApiError = new Error(message)
      apiError.status = error.response.status

      return Promise.reject(apiError)
    }

    if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
      const apiError: ApiError = new Error('The request timed out while waiting for the backend.')
      apiError.kind = 'timeout'
      return Promise.reject(apiError)
    }

    if (error.request && error.code !== 'ERR_CANCELED') {
      const apiError: ApiError = new Error('Unable to connect to the backend. Check whether the API is running.')
      apiError.kind = 'network'
      return Promise.reject(apiError)
    }

    return Promise.reject(error)
  },
)

export default api
