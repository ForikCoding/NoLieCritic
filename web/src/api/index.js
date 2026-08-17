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

export default api
