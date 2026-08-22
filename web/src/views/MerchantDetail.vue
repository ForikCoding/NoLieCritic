<template>
  <div class="merchant-detail">
    <router-link to="/" class="back">← 返回列表</router-link>

    <div v-if="loading" class="loading">加载中...</div>

    <template v-else>
      <div class="shop-card">
        <h2 class="shop-name">{{ merchant.name }}</h2>
        <div class="shop-meta">
          <span v-if="merchant.platform_rating" class="rating">⭐ {{ merchant.platform_rating }}</span>
          <span v-if="merchant.cuisine" class="tag">{{ merchant.cuisine }}</span>
          <span v-if="merchant.avg_price" class="tag">人均 ¥{{ merchant.avg_price }}</span>
          <span v-if="merchant.business_area" class="tag">{{ merchant.business_area }}</span>
        </div>
        <div v-if="merchant.address" class="addr">📍 {{ merchant.address }}</div>
      </div>

      <div class="action-bar">
        <button class="btn-primary" :disabled="analyzing" @click="handleAnalyze">
          {{ analyzing ? '分析中...' : '🚀 触发分析' }}
        </button>
        <button class="btn-ai" :disabled="aiAnalyzing" @click="handleAiAnalyze">
          {{ aiAnalyzing ? '🤖 AI 分析中...' : '🤖 AI 语义分析' }}
        </button>
        <span v-if="reportId" class="report-tag">报告 #{{ reportId }}</span>
      </div>

      <div v-if="aiAnalyzing" class="ai-progress">
        <div class="progress-bar">
          <div class="progress-fill" :style="{ width: aiProgress + '%' }"></div>
        </div>
        <span class="progress-text">{{ aiStage }} {{ aiProgress }}%</span>
      </div>
      <div v-if="aiError" class="error-msg">❌ {{ aiError }}</div>

      <div v-if="report" class="report-card">
        <h3 class="report-title">📊 真探分析报告</h3>
        <div v-if="scoreTotal" class="score-line">
          真实性评分：<span class="rating">{{ scoreTotal }}</span> 分（{{ reportConclusion }}）
        </div>
        <div v-if="report.positive_consensus && report.positive_consensus.length" class="report-section">
          <h4>👍 真实好评共识</h4>
          <p v-for="(c, i) in report.positive_consensus" :key="i">
            {{ c.text }}（提及率 {{ (c.mention_rate * 100).toFixed(0) }}%）
          </p>
        </div>
        <div v-if="report.negative_consensus && report.negative_consensus.length" class="report-section">
          <h4>👎 真实负面共识</h4>
          <p v-for="(c, i) in report.negative_consensus" :key="i">
            {{ c.text }}（提及率 {{ (c.mention_rate * 100).toFixed(0) }}%）
          </p>
        </div>
        <div v-if="report.top_dishes && report.top_dishes.length" class="report-section">
          <h4>🥇 高分菜品</h4>
          <p v-for="(d, i) in report.top_dishes" :key="i">
            {{ d.name }}（{{ d.praise }}，提及率 {{ (d.mention_rate * 100).toFixed(0) }}%）
          </p>
        </div>
      </div>

      <div class="note-section">
        <div class="note-actions">
          <select v-model="noteType" class="note-type-select">
            <option value="种草">🌱 种草笔记</option>
            <option value="避雷">🚫 避雷笔记</option>
            <option value="中立">⚖️ 中立评测</option>
          </select>
          <button class="btn-note" :disabled="noteGenerating || !reportId" @click="handleGenerateNote">
            {{ noteGenerating ? '📝 笔记生成中...' : '📝 生成笔记' }}
          </button>
        </div>
        <div v-if="noteGenerating" class="ai-progress">
          <div class="progress-bar">
            <div class="progress-fill" :style="{ width: noteProgress + '%' }"></div>
          </div>
          <span class="progress-text">{{ noteProgress }}%</span>
        </div>
        <div v-if="noteError" class="error-msg">❌ {{ noteError }}</div>

        <div v-if="note" class="note-card">
          <h3 class="note-title">{{ note.title }}</h3>
          <p class="note-body">{{ note.body }}</p>
          <div v-if="note.hashtags && note.hashtags.length" class="note-tags">
            <span v-for="(t, i) in note.hashtags" :key="i" class="tag">{{ t }}</span>
          </div>
          <div v-if="note.pages && note.pages.length" class="note-pages">
            <h4>📄 分页（{{ note.pages.length }} 页）</h4>
            <div v-for="p in note.pages" :key="p.page" class="note-page">
              <strong>第 {{ p.page }} 页（{{ pageTypeLabel(p.type) }}）</strong>
              <pre>{{ JSON.stringify(p.content, null, 2) }}</pre>
            </div>
          </div>
          <button class="btn-copy" @click="copyNote">📋 复制笔记</button>
        </div>
      </div>

      <h3 class="review-title">评论（{{ total }} 条）</h3>
      <div v-if="reviews.length === 0" class="empty">暂无评论</div>
      <div v-else class="reviews">
        <div v-for="r in reviews" :key="r.id" class="review">
          <div class="review-head">
            <img
              v-if="r.user && r.user.avatar"
              :src="r.user.avatar"
              class="avatar"
              referrerpolicy="no-referrer"
              loading="lazy"
            />
            <span class="username">{{ r.username || '匿名用户' }}</span>
            <span v-if="r.user && r.user.user_level" class="level-tag">Lv{{ r.user.user_level }}</span>
            <span class="rating">⭐ {{ r.rating }}</span>
            <span v-if="r.user && r.user.is_fake_account" class="fake-tag">
              🚫 疑似刷评账号
              <span class="tooltip">
                评论 {{ r.user.review_count || 0 }} 条 · 好评 {{ ((r.user.positive_ratio || 0) * 100).toFixed(0) }}% · 跨店 {{ r.user.merchant_count || 0 }} 家<template v-if="abnormalLabels(r.user.abnormal_flags)"> · 异常：{{ abnormalLabels(r.user.abnormal_flags) }}</template>
              </span>
            </span>
            <span v-if="r.posted_at" class="time">{{ formatDate(r.posted_at) }}</span>
            <span
              v-if="r.credibility_level"
              class="credibility"
              :class="r.credibility_level.toLowerCase()"
            >
              {{ credLabel(r.credibility_level) }}
            </span>
          </div>
          <p class="content">{{ r.content }}</p>
          <div v-if="r.images && r.images.length" class="images">
            <img
              v-for="(img, i) in r.images.slice(0, 6)"
              :key="i"
              :src="img.bigUrl || img.smallUrl"
              :alt="img.picTitle || '评论图片'"
              loading="lazy"
              referrerpolicy="no-referrer"
              class="review-img"
            />
          </div>
        </div>
      </div>
      <div v-if="hasMore" class="load-more">
        <button @click="loadMore">加载更多（{{ reviews.length }} / {{ total }}）</button>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { getMerchant, getMerchantReport, listReviews, createTask, analyzeReport, getTaskStatus, createNote, getReportNotes } from '../api'

const props = defineProps({
  id: { type: String, required: true },
})

const merchant = ref({})
const reviews = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(true)
const hasMore = computed(() => reviews.value.length < total.value)
const report = ref(null)
const reportId = ref(null)
const scoreTotal = ref(null)
const reportConclusion = ref('')
const analyzing = ref(false)
const aiAnalyzing = ref(false)
const aiProgress = ref(0)
const aiStage = ref('')
const aiError = ref('')
const noteError = ref('')
const noteType = ref('种草')
const note = ref(null)
const noteGenerating = ref(false)
const noteProgress = ref(0)

function credLabel(level) {
  return { HIGH: '🟢 高可信', MEDIUM: '🟡 中可信', LOW: '🔴 低可信' }[level] || level
}

function formatDate(t) {
  return t ? new Date(t).toLocaleDateString('zh-CN') : ''
}

const ABNORMAL_LABELS = {
  concentrated_rating: '集中好评',
  template_text: '模板化文案',
  high_self_similarity: '评论高度雷同',
  new_account: '新账号',
  cross_merchant_spam: '跨店刷好评',
  burst_review: '时间爆发',
}

function abnormalLabels(flags) {
  if (!flags) return ''
  return Object.entries(flags)
    .filter(([, v]) => v)
    .map(([k]) => ABNORMAL_LABELS[k] || k)
    .join('、')
}

async function loadReport() {
  try {
    const data = await getMerchantReport(props.id)
    report.value = data
    reportId.value = data.report_id
    scoreTotal.value = data.score ? data.score.total : null
    reportConclusion.value = data.score ? data.score.conclusion : ''
  } catch (e) {
    // 无报告，忽略
  }
}

function waitForReport(timeout = 60000) {
  return new Promise((resolve, reject) => {
    const start = Date.now()
    const timer = setInterval(async () => {
      try {
        const data = await getMerchantReport(props.id)
        report.value = data
        reportId.value = data.report_id
        scoreTotal.value = data.score ? data.score.total : null
        reportConclusion.value = data.score ? data.score.conclusion : ''
        clearInterval(timer)
        resolve(data)
      } catch (e) {
        if (Date.now() - start > timeout) {
          clearInterval(timer)
          reject(new Error('等待报告超时'))
        }
      }
    }, 2000)
  })
}

async function handleAnalyze() {
  analyzing.value = true
  try {
    await createTask(props.id)
    await waitForReport()  // worker 生成报告后获取
  } catch (e) {
    console.error('触发分析失败:', e)
  } finally {
    analyzing.value = false
  }
}

function stageText(p) {
  if (p < 30) return '准备中...'
  if (p < 70) return 'AI 语义分析中（本地模型较慢）...'
  if (p < 95) return '共识提炼中...'
  return '收尾中...'
}

const HEARTBEAT_TIMEOUT_MS = 300000  // 心跳超过 5 分钟未更新 = 任务可能中断

function pollTask(taskId) {
  return new Promise((resolve, reject) => {
    const timer = setInterval(async () => {
      try {
        const s = await getTaskStatus(taskId)
        aiProgress.value = s.progress
        // 根据心跳判断任务是否活跃（模型慢正常，但心跳长时间不更新说明 worker 可能挂了）
        const hbStale =
          !s.heartbeat || Date.now() - new Date(s.heartbeat).getTime() > HEARTBEAT_TIMEOUT_MS
        if (s.status === 'SUCCESS') {
          clearInterval(timer)
          aiProgress.value = 100
          aiStage.value = '完成'
          resolve()
        } else if (s.status === 'FAILED') {
          clearInterval(timer)
          reject(new Error(s.error || '分析失败'))
        } else if (hbStale) {
          // 心跳超时：提示可能中断，但继续等待（模型可能仍在跑）
          aiStage.value = '⚠️ 任务长时间无心跳，worker 可能未运行（仍在等待）'
        } else {
          aiStage.value = stageText(s.progress)
        }
      } catch (e) {
        // 网络错误不中断，继续轮询
        aiStage.value = '⚠️ 查询任务状态失败，正在重试...'
      }
    }, 2000)
  })
}

async function handleAiAnalyze() {
  if (aiAnalyzing.value) return
  aiAnalyzing.value = true
  aiError.value = ''
  try {
    // 若还没有报告骨架，先自动触发规则分析
    if (!reportId.value) {
      await createTask(props.id)
      await waitForReport()
    }
    const data = await analyzeReport(reportId.value)
    await pollTask(data.task_id)  // 轮询直到完成
    await loadReport()
  } catch (e) {
    console.error('AI 分析失败:', e)
    aiError.value = e.message || 'AI 分析失败'
  } finally {
    aiAnalyzing.value = false
  }
}

async function loadNote() {
  try {
    note.value = await getReportNotes(reportId.value)
  } catch (e) {
    note.value = null
  }
}

function pageTypeLabel(type) {
  return { cover: '封面', heatmap: '热力图', merchant: '店铺信息', top_dishes: '高分菜品' }[type] || type
}

async function handleGenerateNote() {
  if (noteGenerating.value || !reportId.value) return
  noteGenerating.value = true
  noteProgress.value = 0
  noteError.value = ''
  try {
    const data = await createNote(reportId.value, noteType.value)
    await pollNote(data.task_id)
    await loadNote()
  } catch (e) {
    console.error('生成笔记失败:', e)
    noteError.value = e.message || '生成笔记失败'
  } finally {
    noteGenerating.value = false
  }
}

function pollNote(taskId) {
  return new Promise((resolve, reject) => {
    const timer = setInterval(async () => {
      try {
        const s = await getTaskStatus(taskId)
        noteProgress.value = s.progress
        if (s.status === 'SUCCESS') {
          clearInterval(timer)
          noteProgress.value = 100
          resolve()
        } else if (s.status === 'FAILED') {
          clearInterval(timer)
          reject(new Error(s.error || '生成失败'))
        }
      } catch (e) {
        clearInterval(timer)
        reject(e)
      }
    }, 2000)
  })
}

function copyNote() {
  if (!note.value) return
  const text = [
    `【${note.value.title}】`,
    note.value.body,
    (note.value.hashtags || []).join(' '),
  ].join('\n\n')
  navigator.clipboard.writeText(text)
    .then(() => alert('笔记已复制到剪贴板！'))
    .catch(() => alert('复制失败，请手动复制'))
}

async function loadReviews() {
  const data = await listReviews(props.id, page.value, pageSize)
  reviews.value = data.items
  total.value = data.total
}

async function loadMore() {
  page.value += 1
  const data = await listReviews(props.id, page.value, pageSize)
  reviews.value = [...reviews.value, ...data.items]
  total.value = data.total
}

onMounted(async () => {
  try {
    merchant.value = await getMerchant(props.id)
    await loadReviews()
    await loadReport()
    if (reportId.value) await loadNote()
  } catch (e) {
    console.error('加载详情失败:', e)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.back {
  display: inline-block;
  margin-bottom: 16px;
  color: var(--text-secondary);
  text-decoration: none;
  font-size: 14px;
}

.shop-card {
  background: #fff;
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 20px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
}

.shop-name {
  font-size: 22px;
  font-weight: 700;
  margin-bottom: 10px;
}

.shop-meta {
  margin-bottom: 8px;
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}

.addr {
  font-size: 14px;
  color: var(--text-secondary);
}

.action-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 16px 0;
  flex-wrap: wrap;
}

.btn-primary,
.btn-ai {
  padding: 10px 20px;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  font-size: 14px;
  font-weight: 600;
}

.btn-primary {
  background: var(--primary);
  color: #fff;
}

.btn-ai {
  background: #6c5ce7;
  color: #fff;
}

.btn-primary:disabled,
.btn-ai:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.report-tag {
  font-size: 12px;
  color: var(--text-secondary);
}

.error-msg {
  margin-bottom: 12px;
  padding: 10px 14px;
  background: #fdecec;
  color: #d03050;
  border-radius: 8px;
  font-size: 13px;
}

.ai-progress {
  margin-bottom: 16px;
}

.progress-bar {
  width: 100%;
  height: 8px;
  background: #eee;
  border-radius: 4px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: var(--primary);
  border-radius: 4px;
  transition: width 0.5s ease;
}

.progress-text {
  display: block;
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-secondary);
}

.report-card {
  background: #fff;
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 20px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
}

.report-title {
  font-size: 16px;
  margin-bottom: 10px;
}

.score-line {
  font-size: 15px;
  margin-bottom: 12px;
}

.report-section {
  margin-bottom: 12px;
}

.report-section h4 {
  font-size: 14px;
  margin-bottom: 4px;
  color: var(--text);
}

.report-section p {
  font-size: 13px;
  color: var(--text-secondary);
  margin: 2px 0;
}

.note-section {
  margin-bottom: 24px;
}

.note-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.note-type-select {
  padding: 9px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 14px;
  background: #fff;
}

.btn-note {
  padding: 10px 20px;
  border: none;
  border-radius: 8px;
  background: #18a058;
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}

.btn-note:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.note-card {
  background: #fff;
  border-radius: 12px;
  padding: 20px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
}

.note-title {
  font-size: 16px;
  margin-bottom: 10px;
  color: var(--primary);
}

.note-body {
  font-size: 14px;
  line-height: 1.8;
  white-space: pre-wrap;
  margin-bottom: 12px;
}

.note-tags {
  margin-bottom: 12px;
}

.note-pages {
  margin-bottom: 12px;
}

.note-pages h4 {
  font-size: 14px;
  margin-bottom: 8px;
}

.note-page {
  margin-bottom: 8px;
}

.note-page strong {
  font-size: 13px;
  color: var(--text-secondary);
}

.note-page pre {
  background: var(--bg);
  padding: 8px;
  border-radius: 6px;
  font-size: 12px;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-all;
}

.btn-copy {
  padding: 10px 24px;
  border: 1px solid var(--primary);
  border-radius: 8px;
  background: var(--primary-light);
  color: var(--primary);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}

.review-title {
  font-size: 16px;
  margin: 20px 0 12px;
}

.reviews {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.load-more {
  display: flex;
  justify-content: center;
  margin-top: 16px;
}

.load-more button {
  padding: 8px 24px;
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 8px;
  cursor: pointer;
  color: var(--text);
}

.review {
  background: #fff;
  border-radius: 12px;
  padding: 16px 20px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
}

.review-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}

.username {
  font-weight: 600;
  font-size: 14px;
}

.level-tag {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 8px;
  background: #fff4e6;
  color: #d97706;
  font-weight: 600;
}

.avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  object-fit: cover;
  flex-shrink: 0;
}

.fake-tag {
  font-size: 12px;
  padding: 1px 8px;
  border-radius: 10px;
  background: #fdecec;
  color: #d03050;
  position: relative;
  cursor: help;
}

.fake-tag .tooltip {
  position: absolute;
  bottom: 130%;
  left: 50%;
  transform: translateX(-50%);
  background: #333;
  color: #fff;
  padding: 6px 10px;
  border-radius: 6px;
  font-size: 12px;
  white-space: nowrap;
  opacity: 0;
  visibility: hidden;
  transition: opacity 0.2s;
  pointer-events: none;
  z-index: 10;
}

.fake-tag:hover .tooltip {
  opacity: 1;
  visibility: visible;
}

.time {
  font-size: 12px;
  color: var(--text-secondary);
}

.credibility {
  font-size: 12px;
  padding: 1px 8px;
  border-radius: 10px;
}

.credibility.high {
  background: #e8f8ee;
  color: #18a058;
}

.credibility.medium {
  background: #fff8e6;
  color: #d48806;
}

.credibility.low {
  background: #fdecec;
  color: #d03050;
}

.content {
  font-size: 14px;
  line-height: 1.7;
  color: var(--text);
  word-break: break-word;
}

.images {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}

.review-img {
  width: 96px;
  height: 96px;
  object-fit: cover;
  border-radius: 8px;
}
</style>
