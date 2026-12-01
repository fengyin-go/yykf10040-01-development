/** 楼层交接视图的接口封装与类型（工序验收的分区领取入口）。 */
import { fetchJson, request } from './client'

export interface ZoneSummary {
  zone_key: string
  floor: string
  zone: string
  label: string
  segments: string[]
  codes: string[]
  confirmed_codes: string[]
  total: number
  confirmed_count: number
  active_credential_no: string | null
  claimable: boolean
  blocked_reason: string | null
}

export interface VerifyRecord {
  stage?: string
  result: string
  detail?: string
  verifier: string
  at: string
}

export interface HandoverItem {
  uid?: string
  code: string
  concrete_id: number
  segment: string
  location: string
  volume: string
  mix: string
  role: string
  replaces: string | null
  replaced_by: string | null
  verify: VerifyRecord | null
  verify_usable: boolean
  concrete_status: string
  item_state: '已核验' | '待核验' | '待补核' | '依据撤回' | '依据缺失' | string
  issue: string
  verify_state?: string
  replacement_state?: string | null
}

export interface ReceiptAdopted {
  code: string
  concrete_id: number
  segment: string
  location: string
  volume: string
  mix: string
  role: string
  replaces: string | null
  concrete_status: string
  verify_result: string
  verify_detail: string
  verifier: string
  verified_at: string
}

export interface Receipt {
  receipt_no: string
  credential_no: string
  zone_key: string
  floor: string
  zone: string
  process_name: string
  claimant: string
  signer: string
  result: string
  signed_at: string
  adopted_codes: string[]
  adopted: ReceiptAdopted[]
  retired: { code: string; issue: string }[]
  partial_start_requests: string[]
  immutable_note: string
  inspection_entry_id?: number
}

export interface StartBasis {
  code: string
  segment: string
  location: string
  concrete_status: string
  verify_result: string
  verifier: string
  verified_at: string
  credential_no: string
}

export interface StartEvaluation {
  zone_key: string
  segment: string
  can_start: boolean
  credential_no: string | null
  credential_status: string | null
  basis_codes: string[]
  basis: StartBasis[]
  blockers: string[]
  scope_limit: string
}

export interface StartRequest {
  no: string
  zone_key: string
  segment: string
  scope_label: string
  process_name: string
  applicant: string
  credential_no: string | null
  evaluation: StartEvaluation
  status: string
  decision: string | null
  note: string
  scope_limit?: string
  created_at: string
  decided_at: string | null
}

export interface CredentialEvent {
  at: string
  type: string
  text: string
}

export interface CredentialView {
  no: string
  zone_key: string
  floor: string
  zone: string
  round: number
  status: '进行中' | '已签认' | string
  claimant: string
  process_name: string
  remark?: string
  claimed_at: string
  signed_at: string | null
  items: HandoverItem[]
  active_items: HandoverItem[]
  verified_codes: string[]
  pending_codes: string[]
  retired_codes: string[]
  sign_ready: boolean
  signoff: Receipt | null
  start_requests: StartRequest[]
  events?: CredentialEvent[]
}

export interface CredentialSummary {
  no: string
  zone_key: string
  floor: string
  zone: string
  round: number
  status: string
  claimant: string
  process_name: string
  claimed_at: string
  signed_at: string | null
  item_count: number
  verified_codes: string[]
  pending_codes: string[]
  retired_codes: string[]
  sign_ready: boolean
  receipt_no: string | null
  adopted_codes: string[]
}

export interface PoolRow {
  id: number
  code: string
  status: string
  location: string
  segment: string
  volume: string
  mix: string
  replaces: string
  owner: string
}

export interface HandoverViewBundle {
  ok: boolean
  zone_key: string
  zones: ZoneSummary[]
  credential: CredentialView | null
  credentials: CredentialSummary[]
  pool: PoolRow[]
  start_requests: StartRequest[]
}

export interface HandoverActionResult {
  ok: boolean
  message: string
  credential?: CredentialView
  receipt?: Receipt
  request?: StartRequest
  evaluation?: StartEvaluation
  blockers?: string[]
  reused?: boolean
  replacement?: Record<string, unknown>
  added?: string[]
}

async function postJson<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  const data = (await response.json()) as T & { detail?: string }
  if (!response.ok) {
    throw new Error(data.detail ?? `接口返回 ${response.status}`)
  }
  return data
}

export function fetchHandoverView(zoneKey: string): Promise<HandoverViewBundle> {
  return fetchJson<HandoverViewBundle>(
    `/api/handover/view?zone_key=${encodeURIComponent(zoneKey)}`,
  )
}

export function claimCredential(body: {
  floor?: string
  zone?: string
  zone_key?: string
  claimant?: string
  process_name?: string
}): Promise<HandoverActionResult> {
  return postJson('/api/handover/credentials', body)
}

export function registerVerification(
  credentialNo: string,
  body: { code: string; result: string; detail?: string; verifier?: string },
): Promise<HandoverActionResult> {
  return postJson(`/api/handover/credentials/${encodeURIComponent(credentialNo)}/verifications`, body)
}

export function signCredential(
  credentialNo: string,
  body: { signer?: string; result?: string },
): Promise<HandoverActionResult> {
  return postJson(`/api/handover/credentials/${encodeURIComponent(credentialNo)}/sign`, body)
}

export function registerCorrection(body: {
  credential_no: string
  replaces_code: string
  code: string
  values: Record<string, string>
  submit?: boolean
}): Promise<HandoverActionResult> {
  return postJson('/api/handover/corrections', body)
}

export function checkStartEligibility(
  zoneKey: string,
  segment: string,
): Promise<StartEvaluation> {
  return fetchJson<StartEvaluation>(
    `/api/handover/start-eligibility?zone_key=${encodeURIComponent(zoneKey)}&segment=${encodeURIComponent(segment)}`,
  )
}

export function createStartRequest(body: {
  zone_key: string
  segment: string
  process_name?: string
  applicant?: string
  decision?: string
  note?: string
}): Promise<HandoverActionResult> {
  return postJson('/api/handover/start-requests', body)
}

export function decideStartRequest(
  requestNo: string,
  body: { decision: string; note?: string },
): Promise<HandoverActionResult> {
  return postJson(`/api/handover/start-requests/${encodeURIComponent(requestNo)}/decide`, body)
}
