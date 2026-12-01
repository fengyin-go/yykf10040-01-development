<template>
  <section class="page handover-page" data-testid="handover-page">
    <header class="page-head">
      <div>
        <h2>楼层交接视图</h2>
        <p class="page-desc">
          监理按楼层与分区，从该分区「已确认」的砼浇筑记录中领取待验工序并取得分区交接凭据；
          出场核验、撤回补正、区段先行开工与整区签认均在同一份凭据上留痕。
          B2-北夹层（C19）属于独立分区，不进入 B2-北 的交接与补正清单。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="handover-refresh" type="button" :disabled="loading" @click="reload">
          {{ loading ? '刷新中…' : '刷新视图' }}
        </button>
      </div>
    </header>

    <form class="filter-bar scope-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>楼层</span>
        <select v-model="selectedFloor" data-testid="handover-floor-select" @change="onFloorChange">
          <option v-for="floor in floors" :key="floor" :value="floor">{{ floor }}</option>
        </select>
      </label>
      <label class="filter-item">
        <span>分区</span>
        <select v-model="selectedZone" data-testid="handover-zone-select" @change="reload">
          <option v-for="zone in zoneOptions" :key="zone.zone_key" :value="zone.zone">
            {{ zone.label }}（已确认 {{ zone.confirmed_count }}）
          </option>
        </select>
      </label>
      <button class="btn primary" type="submit">查看交接</button>
      <span class="scope-key">当前分区：<strong data-testid="handover-zone-key">{{ zoneKey }}</strong></span>
    </form>

    <p v-if="notice" class="notice" :class="notice.type" role="status">{{ notice.text }}</p>
    <p v-if="errorMessage" class="error-text" role="alert">{{ errorMessage }}</p>

    <p v-if="loading && !view" class="empty-state">正在读取楼层交接视图…</p>

    <template v-else-if="view">
      <!-- ============ 凭据领取 / 凭据头 ============ -->
      <div class="panel">
        <div class="panel-head">
          <div>
            <h3>分区交接凭据</h3>
            <p class="muted">同一分区同一未完成轮次同时只有一份可签认凭据；撤回一条记录不会额外开放一份领取。</p>
          </div>
          <span v-if="activeCredential" class="state-badge st-verified" data-testid="handover-credential-status">
            {{ activeCredential.status }}
          </span>
          <span v-else-if="displayCredential?.signoff" class="state-badge st-signed">
            上一轮已签认
          </span>
        </div>

        <!-- 无进行中凭据：领取入口 -->
        <div v-if="!activeCredential" class="claim-box">
          <div class="claim-info">
            <template v-if="currentZone">
              <p>
                分区 <strong>{{ zoneKey }}</strong> 现有已确认浇筑记录
                <strong>{{ currentZone.confirmed_count }}</strong> 条：
                <span class="code-chips">
                  <code v-for="code in currentZone.confirmed_codes" :key="code">{{ code }}</code>
                </span>
              </p>
              <p v-if="!currentZone.claimable" class="muted">暂不能领取：{{ currentZone.blocked_reason }}</p>
            </template>
            <p v-else class="muted">该分区暂无可归集的砼浇筑记录。</p>
          </div>
          <div class="claim-form">
            <label class="inline-field">
              <span>领取监理</span>
              <input v-model="claimant" data-testid="handover-claimant" placeholder="如：监理·林澜" />
            </label>
            <button
              class="btn primary"
              data-testid="handover-claim-btn"
              type="button"
              :disabled="busy || !currentZone?.claimable"
              @click="claim"
            >
              {{ hasSignedHistory ? '开始新一轮领取' : '领取待验工序' }}
            </button>
          </div>
        </div>

        <!-- 进行中凭据：归属信息 -->
        <div v-else class="cred-meta">
          <dl class="meta-grid">
            <dt>凭据编号</dt>
            <dd><code data-testid="handover-credential-no">{{ activeCredential.no }}</code></dd>
            <dt>领取人</dt>
            <dd data-testid="handover-claimant-name">{{ activeCredential.claimant }}</dd>
            <dt>领取时间</dt>
            <dd>{{ activeCredential.claimed_at }}</dd>
            <dt>轮次</dt>
            <dd>第 {{ activeCredential.round }} 轮</dd>
            <dt>工序</dt>
            <dd>{{ activeCredential.process_name }}</dd>
          </dl>
          <button class="btn ghost" data-testid="handover-reclaim" type="button" :disabled="busy" @click="claim">
            重复领取（复用原凭据）
          </button>
        </div>

        <!-- 办理事件链 -->
        <ol v-if="displayCredential?.events?.length" class="events">
          <li v-for="(event, index) in displayCredential.events" :key="index">
            <span class="event-at">{{ event.at }}</span>
            <span class="event-text">{{ event.text }}</span>
          </li>
        </ol>
      </div>

      <!-- ============ 逐项依据与核验清单 ============ -->
      <div v-if="displayCredential" class="table-scroll">
        <table class="data-table handover-table">
          <thead>
            <tr>
              <th>浇筑编号</th>
              <th>区段</th>
              <th>浇筑部位</th>
              <th>方量 / 配合比</th>
              <th>依据状态</th>
              <th>出场核验</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in displayCredential.items"
              :key="item.code"
              :data-testid="`handover-item-${item.code}`"
              :data-state="item.item_state"
            >
              <td>
                <strong>{{ item.code }}</strong>
                <span v-if="item.role === 'replacement'" class="tag tag-replace">
                  补正替代<template v-if="item.replaces">（替 {{ item.replaces }}）</template>
                </span>
                <span v-if="item.replaced_by" class="tag tag-retired">已由 {{ item.replaced_by }} 替代</span>
              </td>
              <td>{{ item.segment || '—' }}</td>
              <td>{{ item.location || '—' }}</td>
              <td>
                {{ item.volume || '—' }}
                <br /><span class="muted small">{{ item.mix }}</span>
              </td>
              <td>
                <span class="state-badge" :class="stateClass(item.item_state)">{{ item.item_state }}</span>
                <div v-if="item.issue" class="issue-text">{{ item.issue }}</div>
                <div class="muted small">砼记录：{{ item.concrete_status }}</div>
              </td>
              <td>
                <template v-if="item.verify">
                  <span class="verdict" :class="verdictClass(item.verify.result)">{{ item.verify.result }}</span>
                  <div class="small">{{ item.verify.verifier }} · {{ item.verify.at }}</div>
                  <div v-if="item.verify.detail" class="small muted">{{ item.verify.detail }}</div>
                  <div v-if="!item.verify_usable" class="warn-text">该核验已失效，不能作为签认依据</div>
                </template>
                <span v-else class="muted">未核验</span>
              </td>
              <td class="row-actions">
                <button
                  v-if="canVerify(item)"
                  class="link"
                  :data-testid="`handover-verify-btn-${item.code}`"
                  type="button"
                  @click="openVerify(item)"
                >
                  {{ item.item_state === '待补核' ? `补核 ${item.code}` : `登记核验 ${item.code}` }}
                </button>
                <button
                  v-if="canWithdraw(item)"
                  class="link link-danger"
                  :data-testid="`handover-withdraw-btn-${item.code}`"
                  type="button"
                  @click="withdrawConcrete(item)"
                >
                  撤回{{ item.code }}浇筑
                </button>
                <span v-if="!canVerify(item) && !canWithdraw(item) && (item.item_state === '依据撤回' || item.item_state === '依据缺失')" class="muted small">
                  依据已撤回
                </span>
                <span v-else-if="!canVerify(item) && !canWithdraw(item)" class="muted small">砼记录未确认</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- ============ 整区签认 ============ -->
      <div v-if="activeCredential" class="panel sign-panel">
        <div class="sign-main">
          <h3>整道工序签认</h3>
          <p class="muted">全部有效依据完成出场核验后才能签认；签认时回执固化实际采用的浇筑编号，事后补录不改变引用。</p>
          <div class="sign-form">
            <label class="inline-field">
              <span>签认监理</span>
              <input v-model="signer" data-testid="handover-signer" placeholder="监理姓名" />
            </label>
            <button class="btn primary" data-testid="handover-sign-btn" type="button" :disabled="busy" @click="doSign">
              用本凭据签认整道工序
            </button>
          </div>
          <ul v-if="signBlockers.length" class="blocker-list">
            <li v-for="blocker in signBlockers" :key="blocker">{{ blocker }}</li>
          </ul>
        </div>
      </div>

      <!-- ============ 签认回执 ============ -->
      <div v-if="displayCredential?.signoff" class="panel receipt-panel" data-testid="handover-receipt">
        <div class="panel-head">
          <div>
            <h3>签认回执</h3>
            <p class="muted">回执号 <code data-testid="handover-receipt-no">{{ displayCredential.signoff.receipt_no }}</code>
              · 签认时间 {{ displayCredential.signoff.signed_at }} · 签认人 {{ displayCredential.signoff.signer }}</p>
          </div>
          <span class="state-badge st-signed">已签认</span>
        </div>
        <p class="receipt-codes">
          实际采用浇筑编号：
          <span data-testid="handover-receipt-codes">
            <code v-for="code in displayCredential.signoff.adopted_codes" :key="code" class="chip chip-adopted">{{ code }}</code>
          </span>
          <span v-if="displayCredential.signoff.retired.length" class="retired-line">
            （撤回未采用：<code v-for="r in displayCredential.signoff.retired" :key="r.code">{{ r.code }}</code>）
          </span>
        </p>
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr><th>采用编号</th><th>区段</th><th>部位</th><th>核验结果</th><th>核验人/时间</th><th>替代关系</th></tr>
            </thead>
            <tbody>
              <tr v-for="adopted in displayCredential.signoff.adopted" :key="adopted.code">
                <td><strong>{{ adopted.code }}</strong></td>
                <td>{{ adopted.segment }}</td>
                <td>{{ adopted.location }}</td>
                <td><span class="verdict" :class="verdictClass(adopted.verify_result)">{{ adopted.verify_result || '—' }}</span></td>
                <td class="small">{{ adopted.verifier }}<br />{{ adopted.verified_at }}</td>
                <td class="small">{{ adopted.replaces ? `替代 ${adopted.replaces}` : '原始依据' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="immutable-note">{{ displayCredential.signoff.immutable_note }}</p>
      </div>

      <!-- ============ 区段开工 ============ -->
      <div class="panel">
        <h3>下一道工序 · 区段开工办理</h3>
        <p class="muted">
          C18 覆盖独立的西段：在 C20 待核期间，西段可凭 C18 的有效核验先行开工；
          也可以继续等待整区材料。先行开工只覆盖自身已核验的范围，不能代替整区签认。
        </p>
        <form class="start-form" @submit.prevent="checkStart">
          <label class="inline-field">
            <span>申请区段</span>
            <input v-model="startForm.segment" data-testid="handover-start-segment" list="segment-options" placeholder="如：西段 / 东段" />
            <datalist id="segment-options">
              <option v-for="segment in segmentOptions" :key="segment" :value="segment"></option>
            </datalist>
          </label>
          <label class="inline-field">
            <span>工序名称</span>
            <input v-model="startForm.processName" data-testid="handover-start-process" placeholder="如：西段砌筑工序" />
          </label>
          <label class="inline-field">
            <span>申请班组</span>
            <input v-model="startForm.applicant" data-testid="handover-start-applicant" placeholder="如：瓦工一班" />
          </label>
          <div class="start-buttons">
            <button class="btn" type="submit" data-testid="handover-start-check" :disabled="busy">可行性核查</button>
            <button class="btn primary" type="button" data-testid="handover-start-approve" :disabled="busy" @click="submitStart('approve_partial')">
              提交并准予先行
            </button>
            <button class="btn ghost" type="button" data-testid="handover-start-hold" :disabled="busy" @click="submitStart('hold')">
              提交并等待整区
            </button>
          </div>
        </form>

        <div
          v-if="eligibility"
          class="eligibility"
          :class="eligibility.can_start ? 'eligibility-ok' : 'eligibility-bad'"
          data-testid="handover-eligibility"
        >
          <p><strong>{{ eligibility.segment || '未指定区段' }}：{{ eligibility.can_start ? '核查通过，可凭独立依据先行开工' : '暂不满足开工条件' }}</strong></p>
          <p v-if="eligibility.credential_no">使用凭据：<code>{{ eligibility.credential_no }}</code></p>
          <p v-if="eligibility.basis_codes.length">
            读取到的核验依据：
            <code v-for="code in eligibility.basis_codes" :key="code" class="chip chip-adopted">{{ code }}</code>
          </p>
          <ul v-if="eligibility.blockers.length" class="blocker-list">
            <li v-for="blocker in eligibility.blockers" :key="blocker">{{ blocker }}</li>
          </ul>
          <p class="muted small">{{ eligibility.scope_limit }}</p>
        </div>

        <div v-if="view.start_requests.length" class="table-scroll">
          <table class="data-table">
            <thead>
              <tr><th>申请单号</th><th>区段/范围</th><th>工序</th><th>申请班组</th><th>办理状态</th><th>凭据/依据</th><th>说明</th><th>办理</th></tr>
            </thead>
            <tbody>
              <tr v-for="request in view.start_requests" :key="request.no" :data-testid="`start-request-${request.no}`">
                <td><code>{{ request.no }}</code></td>
                <td>{{ request.scope_label }}</td>
                <td>{{ request.process_name }}</td>
                <td>{{ request.applicant }}</td>
                <td>
                  <span class="state-badge" :class="startStatusClass(request.status)">{{ request.status }}</span>
                </td>
                <td class="small">
                  <code>{{ request.credential_no || '—' }}</code>
                  <br />依据：{{ request.evaluation?.basis_codes?.join('、') || '—' }}
                </td>
                <td class="small note-cell">{{ request.note || '—' }}</td>
                <td class="row-actions">
                  <button v-if="request.status === '待办理'" class="link" type="button" @click="decideRequest(request, 'approve_partial')">准予先行</button>
                  <button v-if="request.status === '待办理'" class="link" type="button" @click="decideRequest(request, 'hold')">等待整区</button>
                  <span v-else class="muted small">已办理</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- ============ 砼浇筑补正登记 ============ -->
      <div class="panel correction-panel" data-testid="handover-correction-panel">
        <h3>砼浇筑补正登记（凭分区交接凭据接收退回条目）</h3>
        <p class="muted">
          砼浇筑持分区交接凭据接收被撤回（退回）的浇筑条目，登记替代编号（如 C17 撤回后另开 C20）；
          提交后替代编号同步到本视图，替代记录须由监理从原工序重新核验，不能沿用旧编号的现场核验。
        </p>
        <form class="correction-form" @submit.prevent="submitCorrection">
          <label class="inline-field">
            <span>交接凭据</span>
            <select v-model="correction.credentialNo" data-testid="handover-correction-credential">
              <option value="">请选择进行中的凭据</option>
              <option v-for="cred in correctionCredentialOptions" :key="cred.no" :value="cred.no">
                {{ cred.no }}（{{ cred.status }}）
              </option>
            </select>
          </label>
          <label class="inline-field">
            <span>被退回条目</span>
            <select v-model="correction.replacesCode" data-testid="handover-correction-replaces" @change="prefillCorrection">
              <option value="">选择已撤回条目</option>
              <option v-for="item in withdrawnItems" :key="item.code" :value="item.code">
                {{ item.code }}（{{ item.segment || '未分区段' }} · {{ item.concrete_status }}）
              </option>
            </select>
          </label>
          <label class="inline-field">
            <span>新补正编号</span>
            <input v-model="correction.code" data-testid="handover-correction-code" placeholder="如：C20" />
          </label>
          <label class="inline-field">
            <span>浇筑部位</span>
            <input v-model="correction.location" data-testid="handover-correction-location" />
          </label>
          <label class="inline-field">
            <span>浇筑方量</span>
            <input v-model="correction.volume" data-testid="handover-correction-volume" />
          </label>
          <label class="inline-field">
            <span>配合比编号</span>
            <input v-model="correction.mix" data-testid="handover-correction-mix" />
          </label>
          <label class="inline-field">
            <span>养护方式</span>
            <input v-model="correction.cure" data-testid="handover-correction-cure" />
          </label>
          <label class="checkbox-field">
            <input v-model="correction.submit" type="checkbox" data-testid="handover-correction-submit-confirm" />
            <span>登记后直接提交并确认浇筑（便于监理随即补核）</span>
          </label>
          <div class="page-actions">
            <button class="btn primary" type="submit" data-testid="handover-correction-submit" :disabled="busy">
              登记补正并同步视图
            </button>
          </div>
        </form>
      </div>

      <!-- ============ 本区凭据历史（核对凭据数） ============ -->
      <div class="table-scroll">
        <table class="data-table" data-testid="handover-credentials-table">
          <thead>
            <tr>
              <th>凭据编号</th><th>轮次</th><th>状态</th><th>领取人</th><th>领取时间</th>
              <th>已核验</th><th>待补/待核</th><th>撤回依据</th><th>签认回执</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="cred in view.credentials" :key="cred.no" :data-testid="`credential-row-${cred.no}`">
              <td><code>{{ cred.no }}</code></td>
              <td>第 {{ cred.round }} 轮</td>
              <td><span class="state-badge" :class="cred.status === '已签认' ? 'st-signed' : 'st-pending'">{{ cred.status }}</span></td>
              <td>{{ cred.claimant }}</td>
              <td class="small">{{ cred.claimed_at }}</td>
              <td>{{ cred.verified_codes.join('、') || '—' }}</td>
              <td>{{ cred.pending_codes.join('、') || '—' }}</td>
              <td>{{ cred.retired_codes.join('、') || '—' }}</td>
              <td class="small">
                <template v-if="cred.receipt_no">
                  <code>{{ cred.receipt_no }}</code><br />采用：{{ cred.adopted_codes.join('、') }}
                </template>
                <span v-else>—</span>
              </td>
            </tr>
            <tr v-if="!view.credentials.length">
              <td colspan="9" class="empty-state">本分区还没有交接凭据</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <!-- ============ 核验登记弹窗 ============ -->
    <div v-if="verifyTarget" class="modal-backdrop" data-testid="handover-verify-modal">
      <form class="modal" @submit.prevent="submitVerify">
        <h3>出场检查核验 · {{ verifyTarget.code }}</h3>
        <p class="muted">{{ verifyTarget.location }}（{{ verifyTarget.segment || '未分区段' }}）</p>
        <label class="create-field">
          <span>核验结果</span>
          <select v-model="verifyForm.result" data-testid="handover-verify-result">
            <option>合格</option>
            <option>不合格</option>
            <option>整改后复检</option>
          </select>
        </label>
        <label class="create-field">
          <span>核验说明</span>
          <textarea v-model="verifyForm.detail" rows="3" data-testid="handover-verify-detail" placeholder="出场检查情况"></textarea>
        </label>
        <label class="create-field">
          <span>监理核验人</span>
          <input v-model="verifyForm.verifier" data-testid="handover-verify-verifier" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" data-testid="handover-verify-cancel" @click="verifyTarget = null">取消</button>
          <button class="btn primary" type="submit" data-testid="handover-verify-submit" :disabled="busy">保存核验</button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>楼层交接视图 · 依据来自砼浇筑记录，凭据与回执由工序验收领域服务持久化</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { runAction as applyModuleAction } from '@/api/backend-service'
import {
  checkStartEligibility,
  claimCredential,
  createStartRequest,
  decideStartRequest,
  fetchHandoverView,
  registerCorrection,
  registerVerification,
  signCredential,
  type CredentialSummary,
  type HandoverActionResult,
  type HandoverItem,
  type HandoverViewBundle,
  type StartEvaluation,
  type StartRequest,
} from '@/api/handover'

const view = ref<HandoverViewBundle | null>(null)
const loading = ref(false)
const busy = ref(false)
const errorMessage = ref('')
const notice = ref<{ type: 'success' | 'error'; text: string } | null>(null)

const selectedFloor = ref('B2')
const selectedZone = ref('北')
const claimant = ref('监理工程师')
const signer = ref('监理工程师')

const verifyTarget = ref<HandoverItem | null>(null)
const verifyForm = reactive({ result: '合格', detail: '', verifier: '' })

const startForm = reactive({ segment: '西段', processName: '', applicant: '' })
const eligibility = ref<StartEvaluation | null>(null)

const correction = reactive({
  credentialNo: '',
  replacesCode: '',
  code: '',
  location: '',
  volume: '',
  mix: '',
  cure: '',
  submit: true,
})

const signBlockers = ref<string[]>([])

const floors = computed(() =>
  Array.from(new Set((view.value?.zones ?? []).map((zone) => zone.floor).filter(Boolean))),
)
const zoneOptions = computed(() => (view.value?.zones ?? []).filter((zone) => zone.floor === selectedFloor.value))
const zoneKey = computed(() => `${selectedFloor.value}-${selectedZone.value}`)
const currentZone = computed(
  () => (view.value?.zones ?? []).find((zone) => zone.zone_key === zoneKey.value) ?? null,
)
const activeCredential = computed(() =>
  view.value?.credential && view.value.credential.status === '进行中' ? view.value.credential : null,
)
const displayCredential = computed(() => view.value?.credential ?? null)
const hasSignedHistory = computed(() => (view.value?.credentials ?? []).some((cred) => cred.status === '已签认'))
const segmentOptions = computed(() => {
  const segments = new Set<string>()
  for (const zone of view.value?.zones ?? []) {
    zone.segments.forEach((segment) => segments.add(segment))
  }
  displayCredential.value?.items.forEach((item) => {
    if (item.segment) segments.add(item.segment)
  })
  return Array.from(segments)
})
const withdrawnItems = computed(() =>
  (activeCredential.value?.items ?? []).filter(
    (item) => item.item_state === '依据撤回' || item.item_state === '依据缺失',
  ),
)
const correctionCredentialOptions = computed<CredentialSummary[]>(() =>
  (view.value?.credentials ?? []).filter((cred) => cred.status === '进行中'),
)

function stateClass(state: string): string {
  switch (state) {
    case '已核验':
      return 'st-verified'
    case '待补核':
      return 'st-recheck'
    case '待核验':
      return 'st-pending'
    case '依据撤回':
      return 'st-retired'
    case '依据缺失':
      return 'st-missing'
    default:
      return 'st-pending'
  }
}

function startStatusClass(status: string): string {
  if (status === '已准予先行开工') return 'st-verified'
  if (status === '已等待整区材料') return 'st-pending'
  return 'st-missing'
}

function verdictClass(result: string): string {
  if (result.includes('不合格')) return 'verdict-bad'
  if (result.includes('整改') || result.includes('复检')) return 'verdict-warn'
  return 'verdict-ok'
}

function canVerify(item: HandoverItem): boolean {
  return (
    Boolean(activeCredential.value) &&
    (item.item_state === '待核验' || item.item_state === '待补核') &&
    item.concrete_status === '已确认'
  )
}

function canWithdraw(item: HandoverItem): boolean {
  // 砼浇筑角色对仍处于「已确认」的依据执行撤回；撤回后视图立即呈现依据失效。
  return Boolean(activeCredential.value) && item.concrete_status === '已确认'
}

async function withdrawConcrete(item: HandoverItem): Promise<void> {
  busy.value = true
  errorMessage.value = ''
  notice.value = null
  try {
    const result = await applyModuleAction('concrete', item.concrete_id, '撤回记录')
    if (!result.ok) {
      flash('error', result.message)
    } else {
      flash('success', `砼浇筑 ${item.code} 已撤回；本区交接视图中其现场核验将标记失效，需凭凭据登记替代补正`)
      await reload()
    }
  } catch (error) {
    const message = error instanceof Error ? error.message : '撤回失败'
    errorMessage.value = message
    flash('error', message)
  } finally {
    busy.value = false
  }
}

function flash(type: 'success' | 'error', text: string): void {
  notice.value = { type, text }
}

let requestSequence = 0
async function reload(): Promise<void> {
  const sequence = ++requestSequence
  loading.value = true
  errorMessage.value = ''
  try {
    const bundle = await fetchHandoverView(zoneKey.value)
    if (sequence !== requestSequence) return
    view.value = bundle
    if (!bundle.zones.some((zone) => zone.floor === selectedFloor.value)) {
      const firstFloor = bundle.zones[0]?.floor
      if (firstFloor) {
        selectedFloor.value = firstFloor
        selectedZone.value = bundle.zones.find((zone) => zone.floor === firstFloor)?.zone ?? ''
      }
    }
    const activeNo =
      bundle.credential?.status === '进行中'
        ? bundle.credential.no
        : (bundle.credentials.find((cred) => cred.status === '进行中')?.no ?? '')
    if (!correction.credentialNo || !bundle.credentials.some((cred) => cred.no === correction.credentialNo && cred.status === '进行中')) {
      correction.credentialNo = activeNo
    }
    signBlockers.value = []
  } catch (error) {
    if (sequence === requestSequence) {
      errorMessage.value = error instanceof Error ? error.message : '交接视图读取失败'
    }
  } finally {
    if (sequence === requestSequence) loading.value = false
  }
}

function onFloorChange(): void {
  const first = (view.value?.zones ?? []).find((zone) => zone.floor === selectedFloor.value)
  if (first) selectedZone.value = first.zone
  void reload()
}

async function runAction(action: () => Promise<HandoverActionResult>): Promise<HandoverActionResult | null> {
  busy.value = true
  errorMessage.value = ''
  notice.value = null
  try {
    const result = await action()
    if (!result.ok) {
      flash('error', result.message)
    } else {
      flash('success', result.message)
    }
    await reload()
    return result
  } catch (error) {
    const message = error instanceof Error ? error.message : '操作失败'
    errorMessage.value = message
    flash('error', message)
    return null
  } finally {
    busy.value = false
  }
}

function claim(): void {
  void runAction(() =>
    claimCredential({
      floor: selectedFloor.value,
      zone: selectedZone.value,
      claimant: claimant.value || '监理工程师',
    }),
  )
}

function openVerify(item: HandoverItem): void {
  verifyTarget.value = item
  verifyForm.result = '合格'
  verifyForm.detail = item.verify?.detail ?? ''
  verifyForm.verifier = activeCredential.value?.claimant ?? claimant.value
}

async function submitVerify(): Promise<void> {
  const target = verifyTarget.value
  const credential = activeCredential.value
  if (!target || !credential) return
  const result = await runAction(() =>
    registerVerification(credential.no, {
      code: target.code,
      result: verifyForm.result,
      detail: verifyForm.detail,
      verifier: verifyForm.verifier || credential.claimant,
    }),
  )
  if (result?.ok) verifyTarget.value = null
}

async function doSign(): Promise<void> {
  const credential = activeCredential.value
  if (!credential) return
  const result = await runAction(() =>
    signCredential(credential.no, { signer: signer.value || credential.claimant }),
  )
  signBlockers.value = result && !result.ok ? (result.blockers ?? [result.message]) : []
}

async function checkStart(): Promise<void> {
  busy.value = true
  errorMessage.value = ''
  try {
    eligibility.value = await checkStartEligibility(zoneKey.value, startForm.segment)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '开工核查失败'
  } finally {
    busy.value = false
  }
}

async function submitStart(decision: string): Promise<void> {
  const result = await runAction(() =>
    createStartRequest({
      zone_key: zoneKey.value,
      segment: startForm.segment,
      process_name: startForm.processName || undefined,
      applicant: startForm.applicant || undefined,
      decision,
    }),
  )
  if (result?.evaluation) eligibility.value = result.evaluation
}

async function decideRequest(request: StartRequest, decision: string): Promise<void> {
  const result = await runAction(() => decideStartRequest(request.no, { decision }))
  if (result?.evaluation) eligibility.value = result.evaluation
}

function prefillCorrection(): void {
  const item = withdrawnItems.value.find((candidate) => candidate.code === correction.replacesCode)
  if (!item) return
  correction.location = item.location ?? ''
  correction.volume = item.volume ?? ''
  correction.mix = item.mix ?? ''
  correction.cure = ''
}

async function submitCorrection(): Promise<void> {
  if (!correction.credentialNo || !correction.replacesCode || !correction.code.trim()) {
    flash('error', '请选择交接凭据与被退回条目，并填写新补正编号')
    return
  }
  const result = await runAction(() =>
    registerCorrection({
      credential_no: correction.credentialNo,
      replaces_code: correction.replacesCode,
      code: correction.code.trim(),
      values: {
        浇筑部位: correction.location,
        浇筑方量: correction.volume,
        配合比编号: correction.mix,
        养护方式: correction.cure,
      },
      submit: correction.submit,
    }),
  )
  if (result?.ok) {
    correction.replacesCode = ''
    correction.code = ''
    correction.location = ''
    correction.volume = ''
    correction.mix = ''
    correction.cure = ''
  }
}

onMounted(reload)
</script>

<style scoped>
.scope-bar {
  align-items: flex-end;
}
.scope-key {
  font-size: 13px;
  color: var(--muted, #50665e);
  padding-bottom: 9px;
}
.scope-key strong {
  color: #163e32;
  font-family: 'IBM Plex Mono', monospace;
}
.scope-bar select,
.start-form input,
.correction-form input,
.claim-form input,
.sign-form input,
.inline-field input,
.inline-field select,
.create-field select,
.create-field textarea {
  font: inherit;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px 10px;
  background: #fff;
  color: #192e27;
  min-height: 40px;
}
.notice {
  border-radius: 8px;
  padding: 10px 14px;
  margin: 10px 0;
  font-size: 13px;
  border: 1px solid;
}
.notice.success {
  background: #eef7ec;
  border-color: #b7d8b0;
  color: #235c2b;
}
.notice.error {
  background: #fdeceb;
  border-color: #f0b8b2;
  color: #9b1c12;
}
.panel {
  background: #fff;
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 10px;
  padding: 18px 20px;
  margin: 14px 0;
}
.panel h3 {
  margin: 0 0 6px;
  font-size: 17px;
  color: #163e32;
}
.panel-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}
.muted {
  color: var(--muted, #50665e);
}
.small {
  font-size: 12px;
}
.claim-box {
  display: flex;
  justify-content: space-between;
  gap: 18px;
  flex-wrap: wrap;
  align-items: flex-end;
  margin-top: 12px;
}
.claim-info {
  flex: 1;
  min-width: 260px;
  font-size: 13px;
  line-height: 1.8;
}
.claim-form,
.sign-form {
  display: flex;
  gap: 10px;
  align-items: flex-end;
  flex-wrap: wrap;
}
.inline-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--muted, #50665e);
}
.inline-field input,
.inline-field select {
  min-width: 180px;
}
.meta-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 8px 18px;
  margin: 12px 0 0;
}
.meta-grid dt {
  font-size: 12px;
  color: var(--muted, #50665e);
}
.meta-grid dd {
  margin: 2px 0 0;
  font-size: 14px;
  color: #192e27;
}
.events {
  list-style: none;
  margin: 14px 0 0;
  padding: 10px 12px;
  background: #f6f9f5;
  border-radius: 8px;
  max-height: 170px;
  overflow-y: auto;
}
.events li {
  display: flex;
  gap: 10px;
  font-size: 12.5px;
  line-height: 1.7;
  border-bottom: 1px dashed #dce6df;
  padding: 3px 0;
}
.events li:last-child {
  border-bottom: 0;
}
.event-at {
  color: var(--muted, #50665e);
  font-family: 'IBM Plex Mono', monospace;
  white-space: nowrap;
}
.state-badge {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
}
.st-verified {
  background: #e3f2e1;
  color: #235c2b;
}
.st-recheck {
  background: #fdf1dc;
  color: #8a5a00;
}
.st-pending {
  background: #e8eefc;
  color: #274690;
}
.st-retired {
  background: #f1e9e6;
  color: #7a4a3c;
}
.st-missing {
  background: #fdeceb;
  color: #9b1c12;
}
.st-signed {
  background: #dce9cc;
  color: #163e32;
}
.tag {
  display: inline-block;
  margin-left: 6px;
  padding: 1px 8px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 600;
}
.tag-replace {
  background: #fdf1dc;
  color: #8a5a00;
}
.tag-retired {
  background: #f1e9e6;
  color: #7a4a3c;
}
.issue-text {
  font-size: 12px;
  color: #9b1c12;
  margin-top: 4px;
  line-height: 1.5;
  max-width: 260px;
}
.warn-text {
  color: #9b1c12;
  font-size: 12px;
  margin-top: 4px;
  font-weight: 600;
}
.verdict {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 700;
}
.verdict-ok {
  background: #e3f2e1;
  color: #235c2b;
}
.verdict-warn {
  background: #fdf1dc;
  color: #8a5a00;
}
.verdict-bad {
  background: #fdeceb;
  color: #9b1c12;
}
.link-danger {
  color: #b42318;
  font-weight: 600;
}
.code-chips {
  display: inline-flex;
  gap: 6px;
  flex-wrap: wrap;
}
.chip,
.code-chips code {
  background: #eef3ee;
  border: 1px solid #d3dfd6;
  border-radius: 6px;
  padding: 1px 8px;
  font-size: 12px;
  font-family: 'IBM Plex Mono', monospace;
  color: #163e32;
}
.chip-adopted {
  background: #dce9cc;
  border-color: #b9cf9e;
  font-weight: 700;
}
.sign-panel {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
}
.blocker-list {
  margin: 10px 0 0;
  padding-left: 18px;
  color: #9b1c12;
  font-size: 13px;
  line-height: 1.8;
}
.receipt-codes {
  font-size: 14px;
  line-height: 2;
}
.retired-line {
  color: #7a4a3c;
  font-size: 13px;
}
.immutable-note {
  margin: 12px 0 0;
  padding: 10px 12px;
  background: #f6f9f5;
  border-left: 3px solid #708c70;
  border-radius: 4px;
  font-size: 12.5px;
  color: #344e40;
  line-height: 1.7;
}
.start-form {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  align-items: flex-end;
  margin: 12px 0;
}
.start-buttons {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.eligibility {
  border-radius: 8px;
  padding: 12px 16px;
  margin: 10px 0;
  font-size: 13px;
  line-height: 1.8;
  border: 1px solid;
}
.eligibility-ok {
  background: #eef7ec;
  border-color: #b7d8b0;
}
.eligibility-bad {
  background: #fdeceb;
  border-color: #f0b8b2;
}
.note-cell {
  max-width: 280px;
  line-height: 1.6;
}
.correction-form {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
  margin-top: 12px;
}
.correction-form .inline-field input,
.correction-form .inline-field select {
  min-width: 0;
  width: 100%;
}
.checkbox-field {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: #344e40;
  grid-column: 1 / -1;
}
.checkbox-field input {
  width: 16px;
  height: 16px;
}
.correction-form .page-actions {
  grid-column: 1 / -1;
}
.create-field textarea {
  resize: vertical;
}
@media (max-width: 720px) {
  .claim-box,
  .sign-panel {
    flex-direction: column;
    align-items: stretch;
  }
  .inline-field input,
  .inline-field select {
    min-width: 0;
    width: 100%;
  }
  .start-buttons .btn {
    flex: 1;
  }
}
</style>
