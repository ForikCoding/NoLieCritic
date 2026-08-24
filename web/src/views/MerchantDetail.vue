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
        <span class="progress-text">⏳ AI 语义分析中（本地模型约 1-2 分钟，请勿关闭页面）...</span>
      </div>
      <div v-if="aiError" class="error-msg">❌ {{ aiError }}</div>

      <div v-if="report" class="report-card">
        <h3 class="report-title">📊 真探分析报告</h3>

        <!-- 评分看板：总评分 + 数据卡 + 6 维雷达图 -->
        <div v-if="scoreTotal" class="score-board">
          <div class="score-overview">
            <div class="score-big">
              <span class="score-number">{{ scoreTotal }}</span>
              <span class="score-total">/ 100</span>
            </div>
            <div class="score-meta">
              <div class="score-conclusion">{{ buildConclusion(report.score) }}</div>
              <div class="score-stats">
                <span>分析 {{ report.score?.analyzed ?? 0 }} 条</span>
                <span>剔除疑似 {{ report.score?.filtered ?? 0 }} 条</span>
              </div>
            </div>
          </div>
          <div class="score-radar">
            <RadarChart :dimensions="report.score?.dimensions || []" />
          </div>
        </div>

        <!-- 分维度口碑：口味/环境/服务/性价比 提及率条形图 -->
        <div v-if="dimensionBars.length" class="report-section">
          <h4>📈 分维度口碑</h4>
          <div v-for="d in dimensionBars" :key="d.key" class="bar-row">
            <span class="bar-label">{{ d.label }}</span>
            <div class="bar-track">
              <div class="bar-fill" :style="{ width: (d.mention_rate * 100) + '%' }"></div>
            </div>
            <span class="bar-value">{{ (d.mention_rate * 100).toFixed(0) }}%</span>
          </div>
        </div>

        <!-- 评论热词：Wordle 词云 -->
        <div v-if="report.keywords" class="report-section">
          <h4>🔥 评论热词（词云）</h4>
          <WordCloud :words="flattenHeatmap(report.keywords)" />
        </div>

        <!-- 好评共识：提及率进度条 -->
        <div v-if="report.positive_consensus && report.positive_consensus.length" class="report-section">
          <h4>👍 真实好评共识</h4>
          <div v-for="(c, i) in report.positive_consensus" :key="i" class="bar-row">
            <span class="bar-label">{{ c.text }}</span>
            <div class="bar-track">
              <div class="bar-fill positive" :style="{ width: (c.mention_rate * 100) + '%' }"></div>
            </div>
            <span class="bar-value">{{ (c.mention_rate * 100).toFixed(0) }}%<small v-if="c.verified_count" class="verified-count">·{{ c.verified_count }}条</small></span>
          </div>
        </div>

        <!-- 负面共识：提及率进度条 -->
        <div v-if="report.negative_consensus && report.negative_consensus.length" class="report-section">
          <h4>👎 真实负面共识</h4>
          <div v-for="(c, i) in report.negative_consensus" :key="i" class="bar-row">
            <span class="bar-label">{{ c.text }}</span>
            <div class="bar-track">
              <div class="bar-fill negative" :style="{ width: (c.mention_rate * 100) + '%' }"></div>
            </div>
            <span class="bar-value">{{ (c.mention_rate * 100).toFixed(0) }}%<small v-if="c.verified_count" class="verified-count">·{{ c.verified_count }}条</small></span>
          </div>
        </div>

        <!-- 争议点：提及率进度条 -->
        <div v-if="report.controversy && report.controversy.length" class="report-section">
          <h4>⚠️ 争议点</h4>
          <div v-for="(c, i) in report.controversy" :key="i" class="bar-row">
            <span class="bar-label">{{ c.text }}</span>
            <div class="bar-track">
              <div class="bar-fill controversy" :style="{ width: (c.mention_rate * 100) + '%' }"></div>
            </div>
            <span class="bar-value">{{ (c.mention_rate * 100).toFixed(0) }}%<small v-if="c.verified_count" class="verified-count">·{{ c.verified_count }}条</small></span>
          </div>
        </div>

        <!-- 高分菜品：提及率条形图 -->
        <div v-if="report.top_dishes && report.top_dishes.length" class="report-section">
          <h4>🥇 高分菜品</h4>
          <div v-for="(d, i) in report.top_dishes" :key="i" class="bar-row">
            <span class="bar-label">{{ d.name }}<small v-if="d.praise">（{{ d.praise }}）</small></span>
            <div class="bar-track">
              <div class="bar-fill dish" :style="{ width: (d.mention_rate * 100) + '%' }"></div>
            </div>
            <span class="bar-value">{{ (d.mention_rate * 100).toFixed(0) }}%<small v-if="d.verified_count" class="verified-count">·{{ d.verified_count }}条</small></span>
          </div>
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
          <span class="progress-text">⏳ 笔记生成中（本地模型约 1-2 分钟，请勿关闭页面）...</span>
        </div>
        <div v-if="noteError" class="error-msg">❌ {{ noteError }}</div>

        <div v-if="note" class="note-card">
          <h3 class="note-title">{{ note.title }}</h3>
          <p class="note-body">{{ cleanBody(note.body) }}</p>
          <div v-if="note.hashtags && note.hashtags.length" class="note-tags">
            <span v-for="(t, i) in note.hashtags" :key="i" class="tag">{{ t }}</span>
          </div>
          <div v-if="note.pages && note.pages.length" class="note-pages">
            <h4>📄 分页（{{ note.pages.length }} 页）</h4>
            <div v-for="p in note.pages" :key="p.page" class="note-page-block">
              <div class="page-title">第 {{ p.page }} 页 · {{ pageTypeLabel(p.type) }}</div>

              <!-- 封面：结构化展示 -->
              <div v-if="p.type === 'cover'" class="note-cover">
                <div v-if="p.content.conclusion_text" class="cover-headline">💡 {{ p.content.conclusion_text }}</div>

                <!-- 📊 真探数据卡 -->
                <div v-if="p.content.score_card" class="cover-score-card">
                  <h5>📊 真探数据卡</h5>
                  <div class="cover-score">
                    <div class="cover-score-num">{{ p.content.score_card.score }}<small>/100</small></div>
                    <div class="cover-score-meta">
                      <span v-if="p.content.conclusion" class="cover-score-tag">✅ 评论{{ p.content.conclusion }}</span>
                      📝 分析 {{ p.content.score_card.analyzed }} 条 · 🔍 剔除疑似 {{ p.content.score_card.filtered }} 条
                    </div>
                    <details v-if="p.content.score_card.breakdown" class="breakdown">
                      <summary>🔍 评分拆解（6维）</summary>
                      <div v-for="d in p.content.score_card.breakdown" :key="d.name" class="bd-row">
                        <span class="bd-name">{{ d.name }}（{{ (d.weight*100).toFixed(0) }}%）</span>
                        <span class="bd-bar"><span :style="{ width: d.score + '%' }"></span></span>
                        <span class="bd-val">{{ d.score.toFixed(1) }}</span>
                      </div>
                    </details>
                  </div>
                </div>

                <!-- 📈 分维度口碑（提及率 + 好评摘要） -->
                <div v-if="p.content.dimensions && p.content.dimensions.length" class="cover-dims">
                  <h5>📈 分维度口碑</h5>
                  <div v-for="d in p.content.dimensions" :key="d.key" class="dim-block">
                    <div class="dim-row">
                      <span class="dim-emoji">{{ d.emoji }}</span>
                      <span class="dim-label">{{ d.label }}</span>
                      <div class="dim-bar"><span :style="{ width: d.mention_rate*100 + '%' }"></span></div>
                      <span class="dim-rate">{{ (d.mention_rate*100).toFixed(0) }}%</span>
                    </div>
                    <div v-if="d.keywords && d.keywords.length" class="dim-praise">
                      <span v-for="(kw, i) in d.keywords" :key="i" class="dim-praise-tag">{{ kw }}</span>
                    </div>
                  </div>
                </div>

                <!-- 👍 真实好评共识（种草重点） -->
                <div v-if="p.content.positive_consensus !== undefined" class="cover-block">
                  <h5>👍 真实好评共识</h5>
                  <div v-if="p.content.positive_consensus.length === 0" class="cover-empty">暂无好评共识数据</div>
                  <div v-for="(c, i) in p.content.positive_consensus" :key="i" class="bar-row">
                    <span class="bar-label">{{ c.text }}</span>
                    <div class="bar-track"><div class="bar-fill positive" :style="{ width: (c.mention_rate*100) + '%' }"></div></div>
                    <span class="bar-value">{{ (c.mention_rate*100).toFixed(0) }}%<small v-if="c.verified_count" class="verified-count">·{{ c.verified_count }}条</small></span>
                  </div>
                </div>

                <!-- 👎 负面共识 -->
                <div v-if="p.content.negative_consensus && p.content.negative_consensus.length" class="cover-block">
                  <h5>👎 负面共识</h5>
                  <div v-for="(c, i) in p.content.negative_consensus" :key="i" class="bar-row">
                    <span class="bar-label">{{ c.text }}</span>
                    <div class="bar-track"><div class="bar-fill negative" :style="{ width: (c.mention_rate*100) + '%' }"></div></div>
                    <span class="bar-value">{{ (c.mention_rate*100).toFixed(0) }}%<small v-if="c.verified_count" class="verified-count">·{{ c.verified_count }}条</small></span>
                  </div>
                </div>

                <!-- ⚠️ 争议点 -->
                <div v-if="p.content.controversy && p.content.controversy.length" class="cover-block">
                  <h5>⚠️ 争议点</h5>
                  <div v-for="(c, i) in p.content.controversy" :key="i" class="bar-row">
                    <span class="bar-label">{{ c.text }}</span>
                    <div class="bar-track"><div class="bar-fill controversy" :style="{ width: (c.mention_rate*100) + '%' }"></div></div>
                    <span class="bar-value">{{ (c.mention_rate*100).toFixed(0) }}%<small v-if="c.verified_count" class="verified-count">·{{ c.verified_count }}条</small></span>
                  </div>
                </div>
              </div>

              <!-- 热力图：按维度分组的关键词（不再扁平） -->
              <div v-else-if="p.type === 'heatmap'" class="heatmap-grouped">
                <div v-for="(group, gname) in p.content" :key="gname" class="hg-block">
                  <div class="hg-title">{{ heatmapGroupLabel(gname) }}</div>
                  <div class="hg-tags">
                    <span v-for="item in group" :key="item.word" class="hg-tag" :title="`提及率 ${(item.mention_rate*100).toFixed(0)}%`">
                      {{ item.word }}<small>{{ (item.mention_rate*100).toFixed(0) }}%</small>
                    </span>
                  </div>
                </div>
              </div>

              <!-- 店铺信息 -->
              <div v-else-if="p.type === 'merchant'" class="merchant-info">
                <div v-if="p.content.name" class="info-row"><span class="info-label">🏪 店名</span><span>{{ p.content.name }}</span></div>
                <div v-if="p.content.business_area" class="info-row"><span class="info-label">📍 商圈</span><span>{{ p.content.business_area }}</span></div>
                <div v-if="p.content.address" class="info-row"><span class="info-label">📍 地址</span><span>{{ p.content.address }}</span></div>
                <div v-if="p.content.avg_price" class="info-row"><span class="info-label">💰 人均</span><span>¥{{ p.content.avg_price }}</span></div>
                <div v-if="p.content.wait_time" class="info-row"><span class="info-label">⏰ 等位</span><span>{{ p.content.wait_time }}</span></div>
              </div>

              <!-- 高分菜品 -->
              <div v-else-if="p.type === 'top_dishes'" class="top-dishes">
                <div v-for="(d, i) in p.content" :key="i" class="dish-row">
                  <span class="dish-rank">🥇</span>
                  <span class="dish-name">{{ d.name }}</span>
                  <span v-if="d.praise" class="dish-praise">（{{ d.praise }}）</span>
                  <div class="dish-bar"><span :style="{ width: d.mention_rate*100 + '%' }"></span></div>
                  <span class="dish-rate">{{ (d.mention_rate*100).toFixed(0) }}%<small v-if="d.verified_count" class="verified-count">·{{ d.verified_count }}条</small></span>
                </div>
              </div>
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
import { getMerchant, getMerchantReport, listReviews, createTask, analyzeReport, createNote, getReportNotes } from '../api'
import WordCloud from '../components/WordCloud.vue'
import RadarChart from '../components/RadarChart.vue'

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
const aiError = ref('')
const noteError = ref('')
const noteType = ref('种草')
const note = ref(null)
const noteGenerating = ref(false)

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

async function handleAnalyze() {
  analyzing.value = true
  try {
    // 同步执行规则分析，直接返回结果
    await createTask(props.id)
    await loadReport()
  } catch (e) {
    console.error('触发分析失败:', e)
  } finally {
    analyzing.value = false
  }
}

async function handleAiAnalyze() {
  if (aiAnalyzing.value) return
  aiAnalyzing.value = true
  aiError.value = ''
  try {
    // 若还没有报告骨架，先自动触发规则分析
    if (!reportId.value) {
      await createTask(props.id)
      await loadReport()
    }
    // 同步执行 LLM 语义分析（本地模型 1-2 分钟）
    await analyzeReport(reportId.value)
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

const DIMENSION_LABELS = { taste: '口味', environment: '环境', service: '服务', value: '性价比' }

function heatmapGroupLabel(key) {
  return DIMENSION_LABELS[key] || key
}

const dimensionBars = computed(() => {
  const dims = report.value?.dimensions || {}
  return Object.entries(DIMENSION_LABELS)
    .map(([key, label]) => {
      const d = dims[key] || {}
      return { key, label, mention_rate: Number(d.mention_rate) || 0 }
    })
    .filter((d) => d.mention_rate > 0)
})

function flattenHeatmap(content) {
  // 把分组的 {taste:[{word,mention_rate}],...} 拍平成全局词云 [{word, rate}]
  // 合并重复词（取最大提及率），按热度降序
  if (!content) return []
  const map = {}
  Object.values(content).forEach((group) => {
    ;(group || []).forEach((item) => {
      const w = item && item.word
      if (!w) return
      const rate = Number(item.mention_rate) || 0
      if (!map[w] || rate > map[w]) map[w] = rate
    })
  })
  return Object.entries(map)
    .map(([word, rate]) => ({ word, rate }))
    .sort((a, b) => b.rate - a.rate)
}

async function handleGenerateNote() {
  if (noteGenerating.value || !reportId.value) return
  noteGenerating.value = true
  noteError.value = ''
  try {
    // 同步执行笔记生成（本地模型 1-2 分钟）
    await createNote(reportId.value, noteType.value)
    await loadNote()
  } catch (e) {
    console.error('生成笔记失败:', e)
    noteError.value = e.message || '生成笔记失败'
  } finally {
    noteGenerating.value = false
  }
}

function buildConclusion(score) {
  if (!score || score.total == null) return ''
  const t = Number(score.total).toFixed(0)
  if (score.conclusion === '可信度高') return `好评真实度 ${t} 分，可以放心冲`
  if (score.conclusion === '基本可信') return `好评真实度 ${t} 分，整体不错、个别方面注意`
  if (score.conclusion === '谨慎推荐') return `好评真实度 ${t} 分，谨慎参考`
  return `评分 ${t} 分`
}

function cleanBody(body) {
  // LLM 倾向把 hashtags 写到正文末尾（与下方标签重复），去掉末尾的 #tag 序列
  if (!body) return ''
  return body.replace(/\s*#[^\s#]+(\s+#[^\s#]+)*\s*$/g, '').trim()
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

.heatmap {
  background: var(--bg);
  border-radius: 8px;
  padding: 8px;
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

.score-board {
  display: flex;
  align-items: center;
  gap: 20px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.score-overview {
  flex: 1;
  min-width: 180px;
}

.score-big {
  display: flex;
  align-items: baseline;
  margin-bottom: 6px;
}

.score-number {
  font-size: 48px;
  font-weight: 700;
  color: var(--primary);
}

.score-total {
  font-size: 14px;
  color: var(--text-secondary);
  margin-left: 4px;
}

.score-conclusion {
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 6px;
}

.score-stats {
  font-size: 12px;
  color: var(--text-secondary);
  display: flex;
  gap: 12px;
}

.score-radar {
  flex: 1;
  min-width: 200px;
  max-width: 280px;
}

.bar-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}

.bar-label {
  width: 160px;
  font-size: 13px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.bar-label small {
  color: var(--text-secondary);
}

.bar-track {
  flex: 1;
  height: 14px;
  background: var(--bg);
  border-radius: 7px;
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  background: var(--primary);
  border-radius: 7px;
  transition: width 0.5s ease;
}

.bar-fill.positive {
  background: #18a058;
}

.bar-fill.negative {
  background: #d03050;
}

.bar-fill.controversy {
  background: #d97706;
}

.bar-fill.dish {
  background: #6c5ce7;
}

.bar-value {
  width: 72px;
  font-size: 12px;
  color: var(--text-secondary);
  text-align: right;
}

.verified-count {
  color: var(--text-secondary);
  font-weight: normal;
  font-size: 10px;
  margin-left: 2px;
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

.note-page-block {
  margin-bottom: 14px;
  padding: 12px;
  background: var(--bg);
  border-radius: 8px;
}

.page-title {
  font-weight: 600;
  margin-bottom: 8px;
  color: var(--text);
}

.note-cover .cover-headline {
  font-size: 14px;
  font-weight: 600;
  color: var(--primary);
  margin-bottom: 10px;
}

.note-cover .cover-score-card {
  margin-bottom: 12px;
  padding-bottom: 10px;
  border-bottom: 1px dashed #eee;
}

.note-cover .cover-score-card h5 {
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
  margin-bottom: 8px;
}

.note-cover .cover-empty {
  font-size: 12px;
  color: var(--text-secondary);
  padding: 4px 0;
}

.cover-score {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 6px;
  flex-wrap: wrap;
}

.cover-score-num {
  font-size: 32px;
  font-weight: 700;
  color: var(--primary);
}

.cover-score-num small {
  font-size: 13px;
  color: var(--text-secondary);
  font-weight: 400;
}

.cover-score-meta {
  font-size: 12px;
  color: var(--text-secondary);
}

.cover-score-tag {
  display: inline-block;
  margin-right: 6px;
  padding: 1px 8px;
  border-radius: 10px;
  background: #e8f8ee;
  color: #18a058;
  font-weight: 600;
}

.breakdown summary {
  cursor: pointer;
  font-size: 13px;
  margin-top: 6px;
}

.bd-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  margin: 3px 0;
}

.bd-name {
  width: 130px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.bd-bar {
  flex: 1;
  height: 6px;
  background: #eee;
  border-radius: 3px;
  overflow: hidden;
}

.bd-bar > span {
  display: block;
  height: 100%;
  background: var(--primary);
  border-radius: 3px;
}

.bd-val {
  width: 32px;
  text-align: right;
  color: var(--text);
}

.cover-dims h5,
.cover-block h5 {
  font-size: 13px;
  margin: 10px 0 6px;
  color: var(--text);
}

.dim-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 4px 0;
  font-size: 13px;
}

.dim-block {
  margin-bottom: 6px;
}

.dim-praise {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding-left: 28px;
  margin: 2px 0 4px;
}

.dim-praise-tag {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  background: #e8f8ee;
  color: #18a058;
}

.dim-emoji {
  font-size: 15px;
}

.dim-label {
  width: 50px;
  font-weight: 500;
}

.dim-bar {
  flex: 1;
  height: 8px;
  background: #eee;
  border-radius: 4px;
  overflow: hidden;
}

.dim-bar > span {
  display: block;
  height: 100%;
  background: var(--primary);
  border-radius: 4px;
}

.dim-rate {
  width: 36px;
  text-align: right;
  color: var(--text-secondary);
  font-size: 12px;
}

.heatmap-grouped .hg-block {
  margin-bottom: 8px;
}

.heatmap-grouped .hg-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 4px;
}

.heatmap-grouped .hg-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.heatmap-grouped .hg-tag {
  display: inline-block;
  padding: 3px 10px;
  background: var(--primary-light);
  color: var(--primary);
  border-radius: 12px;
  font-size: 13px;
}

.heatmap-grouped .hg-tag small {
  color: var(--text-secondary);
  font-size: 11px;
  margin-left: 4px;
}

.merchant-info .info-row,
.top-dishes .dish-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  margin: 4px 0;
}

.merchant-info .info-label {
  display: inline-block;
  min-width: 56px;
  color: var(--text-secondary);
}

.top-dishes .dish-rank {
  font-size: 16px;
}

.top-dishes .dish-name {
  font-weight: 600;
}

.top-dishes .dish-praise {
  color: var(--text-secondary);
  font-size: 12px;
}

.top-dishes .dish-bar {
  flex: 1;
  height: 8px;
  background: #eee;
  border-radius: 4px;
  overflow: hidden;
}

.top-dishes .dish-bar > span {
  display: block;
  height: 100%;
  background: #6c5ce7;
  border-radius: 4px;
}

.top-dishes .dish-rate {
  width: 64px;
  text-align: right;
  color: var(--text-secondary);
  font-size: 12px;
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
