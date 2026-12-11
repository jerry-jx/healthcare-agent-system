export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: string
}

export interface MeResponse {
  id: string
  username: string
  display_name: string
  role: string
  org_id: string
}

export interface Elder {
  id: string
  elder_no: string
  name: string
  gender: string
  birth_date: string
  room_no: string
  status: string
  chronic_conditions: string[]
  allergies: string[]
  dietary_restrictions: string[]
  swallowing_risk: string
  public_summary: string
}

export interface ElderContact {
  id: string
  name: string
  relation: string
  phone?: string
  email?: string
  channels: string[]
}

export interface VitalSign {
  id: string
  measured_at: string
  systolic?: number
  diastolic?: number
  heart_rate?: number
  blood_sugar?: number
  spo2?: number
  temperature?: number
  weight?: number
}

export interface HealthAssessment {
  id: string
  elder_id: string
  risk_level: string
  risk_summary: string
  abnormal_metrics: unknown[]
  matched_rules: unknown[]
  data_missing: string[]
  suggested_actions: string[]
  recommend_diet: boolean
  create_alert: boolean
  need_review: boolean
  confidence: number
  created_at: string
}

export interface DietPlan {
  id: string
  elder_id: string
  plan_days: number
  plan: unknown[]
  needs_nutritionist: boolean
  review_status: string
  reference_docs: unknown[]
  created_at: string
}

export interface AlertEvent {
  id: string
  alert_no: string
  elder_id: string
  elder_name?: string
  risk_summary: string
  status: string
  created_at: string
  reviewed_at?: string
}

export interface DocumentItem {
  id: string
  title: string
  status: string
  chunk_count: number
  created_at: string
}

export interface PageData<T> {
  items: T[]
  meta: {
    page: number
    page_size: number
    total: number
  }
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  created_at: string
}
