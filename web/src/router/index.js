import { createRouter, createWebHistory } from 'vue-router'
import MerchantList from '../views/MerchantList.vue'
import MerchantDetail from '../views/MerchantDetail.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'merchant-list', component: MerchantList },
    {
      path: '/merchant/:id',
      name: 'merchant-detail',
      component: MerchantDetail,
      props: true,
    },
  ],
})

export default router
