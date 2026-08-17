<template>
  <div class="user-list">
    <h2 class="page-title">用户列表（共 {{ total }} 个）</h2>
    <div v-if="loading" class="loading">加载中...</div>
    <div v-else-if="users.length === 0" class="empty">暂无用户数据</div>
    <template v-else>
      <div class="cards">
        <div v-for="u in users" :key="u.id" class="card">
          <img
            v-if="u.avatar"
            :src="u.avatar"
            class="avatar"
            referrerpolicy="no-referrer"
            loading="lazy"
          />
          <div class="info">
            <div class="name-row">
              <span class="name">{{ u.nickname || '匿名用户' }}</span>
              <span v-if="u.user_level" class="level-tag">Lv{{ u.user_level }}</span>
              <span v-if="u.is_fake_account" class="fake-tag">🚫 疑似刷评账号</span>
            </div>
            <div class="meta">
              <span v-if="u.review_count != null" class="tag">评论 {{ u.review_count }} 条</span>
              <span v-if="u.positive_ratio != null" class="tag">好评 {{ (u.positive_ratio * 100).toFixed(0) }}%</span>
              <span v-if="u.merchant_count" class="tag">跨店 {{ u.merchant_count }} 家</span>
            </div>
          </div>
        </div>
      </div>
      <div class="pagination" v-if="totalPages > 1">
        <button :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
        <span>{{ page }} / {{ totalPages }}</span>
        <button :disabled="page >= totalPages" @click="goPage(page + 1)">下一页</button>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { listUsers } from '../api'

const users = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(true)
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))

async function load() {
  loading.value = true
  try {
    const data = await listUsers(page.value, pageSize)
    users.value = data.items
    total.value = data.total
  } catch (e) {
    console.error('加载用户列表失败:', e)
  } finally {
    loading.value = false
  }
}

function goPage(p) {
  if (p < 1 || p > totalPages.value || p === page.value) return
  page.value = p
  load()
}

onMounted(load)
</script>

<style scoped>
.page-title {
  font-size: 18px;
  margin-bottom: 16px;
}

.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 12px;
}

.card {
  display: flex;
  align-items: center;
  gap: 12px;
  background: #fff;
  border-radius: 12px;
  padding: 14px 16px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
}

.avatar {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  object-fit: cover;
  flex-shrink: 0;
}

.info {
  flex: 1;
  min-width: 0;
}

.name-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin-bottom: 4px;
}

.name {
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

.fake-tag {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 8px;
  background: #fdecec;
  color: #d03050;
}

.meta {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
}

.pagination {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  margin-top: 20px;
}

.pagination button {
  padding: 6px 16px;
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 8px;
  cursor: pointer;
  color: var(--text);
}

.pagination button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
</style>
