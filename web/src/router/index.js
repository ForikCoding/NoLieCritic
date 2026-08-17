import { createRouter, createWebHistory } from 'vue-router'
import MerchantList from '../views/MerchantList.vue'
import MerchantDetail from '../views/MerchantDetail.vue'
import UserList from '../views/UserList.vue'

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
    { path: '/users', name: 'user-list', component: UserList },
  ],
})

export default router
