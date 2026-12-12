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
  room_no: string | null
  status: string
  notes?: string | null
  chronic_conditions: string[]
  allergies: string[]
  dietary_restrictions: string[]
  swallowing_risk: string
  public_summary?: string | null
  latest_risk_level: string | null
  version?: number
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
  blood_glucose?: number
  spo2?: number
  temperature?: number
  source?: string
  note?: string | null
}

export interface HealthAssessment {
  id: string
  elder_id: string
  elder_name?: string | null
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

export interface MealItem {
  meal_type: string
  name: string
  ingredients?: string[]
  portion?: string | null
  substitutes?: string[]
  nutrition_note?: string | null
  warnings?: string[]
}

export interface DietDay {
  day: number
  meals: MealItem[]
}

export interface DietPlan {
  id: string
  elder_id: string
  elder_name?: string | null
  plan_days: number
  plan: DietDay[]
  needs_nutritionist: boolean
  review_status: string
  reference_docs: unknown[]
  created_at: string
}

export interface AlertEvent {
  id: string
  alert_no: string
  elder_id: string
  elder_name?: string | null
  risk_summary: string
  status: string
  created_at: string
  reviewed_at?: string
}

export interface DocumentItem {
  id: string
  title: string
  doc_type?: string
  status: string
  chunk_count: number
  error?: string | null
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

export interface ReadyChecks {
  status: string
  checks: Record<string, string>
}
