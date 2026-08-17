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
import { getMerchant, listReviews } from '../api'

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
