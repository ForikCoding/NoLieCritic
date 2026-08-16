<template>
  <div class="merchant-list">
    <h2 class="page-title">商家列表</h2>
    <div v-if="loading" class="loading">加载中...</div>
    <div v-else-if="merchants.length === 0" class="empty">
      暂无商家数据，请先抓包入库
    </div>
    <div v-else class="cards">
      <router-link
        v-for="m in merchants"
        :key="m.id"
        :to="`/merchant/${m.id}`"
        class="card"
      >
        <div class="card-top">
          <span class="name">{{ m.name }}</span>
          <span v-if="m.platform_rating" class="rating">⭐ {{ m.platform_rating }}</span>
        </div>
        <div class="meta">
          <span v-if="m.cuisine" class="tag">{{ m.cuisine }}</span>
          <span v-if="m.avg_price" class="tag">人均 ¥{{ m.avg_price }}</span>
          <span v-if="m.business_area" class="tag">{{ m.business_area }}</span>
        </div>
        <div v-if="m.address" class="addr">📍 {{ m.address }}</div>
        <div class="arrow">›</div>
      </router-link>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { listMerchants } from '../api'

const merchants = ref([])
const loading = ref(true)

onMounted(async () => {
  try {
    merchants.value = await listMerchants()
  } catch (e) {
    console.error('加载商家列表失败:', e)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.page-title {
  font-size: 18px;
  margin-bottom: 16px;
}

.cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card {
  display: block;
  background: #fff;
  border-radius: 12px;
  padding: 16px 20px;
  text-decoration: none;
  color: var(--text);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
  position: relative;
  transition: box-shadow 0.2s, transform 0.2s;
}

.card:hover {
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.name {
  font-size: 16px;
  font-weight: 600;
}

.meta {
  margin-bottom: 6px;
}

.addr {
  font-size: 13px;
  color: var(--text-secondary);
}

.arrow {
  position: absolute;
  right: 20px;
  top: 50%;
  transform: translateY(-50%);
  font-size: 22px;
  color: #ddd;
}
</style>
