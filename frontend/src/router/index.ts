import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import HandoverView from '@/views/HandoverView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 楼层交接视图是工序验收的专用入口，静态路由放在动态 /:moduleKey 之前。
    { path: '/handover', name: 'handover', component: HandoverView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
