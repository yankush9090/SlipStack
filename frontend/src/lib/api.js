import axios from 'axios'
import { supabase } from './supabase'

export const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000,
})

apiClient.interceptors.request.use(async (config) => {
  const { data: { session } } = await supabase.auth.getSession()
  if (session?.access_token) {
    config.headers.Authorization = `Bearer ${session.access_token}`
  }
  return config
})

export function extractApiError(err, fallback = 'Request failed') {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((d) => d.msg || JSON.stringify(d)).join('; ')
  }
  return err?.message || fallback
}

export const payrollApi = {
  templateUrl: `${API_BASE_URL}/api/payroll/template`,

  async downloadTemplate() {
    const res = await apiClient.get('/api/payroll/template', { responseType: 'blob' })
    const url = window.URL.createObjectURL(new Blob([res.data]))
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', 'SlipStack_Payroll_Template.xlsx')
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(url)
  },

  async inspectFile(formData) {
    const res = await apiClient.post('/api/payroll/inspect', formData)
    return res.data
  },

  async smartUpload(formData, onUploadProgress) {
    const res = await apiClient.post('/api/payroll/smart-upload', formData, { onUploadProgress })
    return res.data
  },

  async createBatch(formData, onUploadProgress) {
    const res = await apiClient.post('/api/payroll/batches', formData, { onUploadProgress })
    return res.data
  },

  async revalidateBatch(batchId, mapping, rowOverrides = {}) {
    const res = await apiClient.post(`/api/payroll/batches/${batchId}/revalidate`, {
      mapping,
      row_overrides: rowOverrides,
    })
    return res.data
  },

  async approveBatch(batchId, acceptedWarnings, confirmation) {
    const res = await apiClient.post(`/api/payroll/batches/${batchId}/approve`, {
      accepted_warnings: acceptedWarnings,
      confirmation,
    })
    return res.data
  },

  async generateBatch(batchId) {
    const res = await apiClient.post(`/api/payroll/batches/${batchId}/generate`, null, {
      timeout: 300000,
    })
    return res.data
  },

  async listBatches(params = {}) {
    const res = await apiClient.get('/api/payroll/batches', { params })
    return res.data.batches || []
  },

  async getBatch(batchId) {
    const res = await apiClient.get(`/api/payroll/batches/${batchId}`)
    return res.data
  },

  async getBatchZipUrl(batchId) {
    const res = await apiClient.get(`/api/payroll/batches/${batchId}/download-zip`)
    return res.data.url
  },

  async getBatchCombinedPdfUrl(batchId) {
    const res = await apiClient.get(`/api/payroll/batches/${batchId}/download-combined-pdf`)
    return res.data.url
  },

  async getSlipDownloadUrl(slipId) {
    const res = await apiClient.get(`/api/payroll/slips/${slipId}/download`)
    return res.data.url
  },

  async listTemplates(companyId) {
    const res = await apiClient.get('/api/payroll/templates', { params: { company_id: companyId } })
    return res.data.templates || []
  },

  async saveTemplate(payload) {
    const res = await apiClient.post('/api/payroll/templates', payload)
    return res.data.template
  },

  async deleteTemplate(templateId) {
    const res = await apiClient.delete(`/api/payroll/templates/${templateId}`)
    return res.data
  },

  async getRules(companyId) {
    const res = await apiClient.get(`/api/payroll/rules/${companyId}`)
    return res.data.policy
  },

  async updateRules(companyId, policy) {
    const res = await apiClient.put(`/api/payroll/rules/${companyId}`, policy)
    return res.data.policy
  },
}
