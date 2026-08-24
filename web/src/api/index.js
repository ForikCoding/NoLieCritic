import axios from 'axios'

// baseURL 走 Vite 代理（/api -> http://127.0.0.1:8000）
const api = axios.create({
  baseURL: '/api/v1',
  timeout: 20000,
})

export function listMerchants() {
  return api.get('/merchants').then((r) => r.data.data.items)
}

export function getMerchant(id) {
  return api.get(`/merchants/${id}`).then((r) => r.data.data)
}

export function getMerchantReport(merchantId) {
  return api.get(`/merchants/${merchantId}/report`).then((r) => r.data.data)
}

export function listReviews(merchantId, page = 1, pageSize = 20) {
  return api
    .get(`/merchants/${merchantId}/reviews`, { params: { page, page_size: pageSize } })
    .then((r) => r.data.data)
}

export function listUsers(page = 1, pageSize = 20) {
  return api
    .get('/users', { params: { page, page_size: pageSize } })
    .then((r) => r.data.data)
}

// LLM 分析/笔记生成耗时长（本地模型慢 + 可能重试，可达 5-8 分钟），同步等待，超时调大
const LONG_TIMEOUT = 600000  // 10 分钟

export function createTask(merchantId) {
  // 同步执行规则分析（秒级）
  return api
    .post('/tasks', { merchant_id: merchantId }, { timeout: 60000 })
    .then((r) => r.data.data)
}

export function analyzeReport(reportId) {
  // 同步执行 LLM 语义分析（本地模型约 4-5 分钟）
  return api
    .post(`/reports/${reportId}/analyze`, null, { timeout: LONG_TIMEOUT })
    .then((r) => r.data.data)
}

export function createNote(reportId, noteType) {
  // 同步执行笔记生成（本地模型约 2 分钟）
  return api
    .post('/notes', { report_id: reportId, note_type: noteType }, { timeout: LONG_TIMEOUT })
    .then((r) => r.data.data)
}

export function getReportNotes(reportId) {
  return api.get(`/reports/${reportId}/notes`).then((r) => r.data.data)
}

export default api
