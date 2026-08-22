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

export function createTask(merchantId) {
  return api.post('/tasks', { merchant_id: merchantId }).then((r) => r.data.data)
}

export function analyzeReport(reportId) {
  // 异步触发：创建任务，立即返回 task_id
  return api.post(`/reports/${reportId}/analyze`).then((r) => r.data.data)
}

export function getTaskStatus(taskId) {
  return api.get(`/tasks/${taskId}`).then((r) => r.data.data)
}

export function createNote(reportId, noteType) {
  return api.post('/notes', { report_id: reportId, note_type: noteType }).then((r) => r.data.data)
}

export function getReportNotes(reportId) {
  return api.get(`/reports/${reportId}/notes`).then((r) => r.data.data)
}

export default api
