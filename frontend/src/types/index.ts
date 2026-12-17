export type Role = "admin" | "analyst" | "viewer";
export type RiskLevel = "low" | "medium" | "high";
export type CaseStatus = "open" | "under_review" | "confirmed_fraud" | "false_positive" | "closed";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface Contribution {
  feature: string;
  value: string | number;
  contribution: number;
  direction: "increases_risk" | "decreases_risk";
}

export interface Explanation {
  method: "shap" | "occlusion";
  output_space: string;
  base_value: number;
  contributions: Contribution[];
}

export interface Prediction {
  model_version: string;
  probability: number;
  risk_score: number;
  risk_level: RiskLevel;
  anomaly_score: number;
  reasons: string[];
  explanation: Explanation | null;
  latency_ms: number;
}

export interface Transaction {
  id: number;
  external_id: string;
  account_id: string;
  amount: string;
  currency: string;
  txn_type: string;
  merchant_id: string | null;
  merchant_category: string;
  channel: string;
  device_id: string | null;
  is_international: boolean;
  account_age_days: number;
  occurred_at: string;
  label: "fraud" | "legitimate" | null;
  prediction: Prediction | null;
}

export interface CaseEvent {
  at: string;
  by: number | null;
  event: string;
  detail: string;
}

export interface InvestigationCase {
  id: number;
  alert_id: number;
  assigned_to: number | null;
  assignee: User | null;
  status: CaseStatus;
  priority: RiskLevel;
  resolution_note: string | null;
  history: CaseEvent[];
  created_at: string;
  updated_at: string;
  closed_at: string | null;
}

export interface Alert {
  id: number;
  risk_score: number;
  risk_level: RiskLevel;
  status: "open" | "acknowledged" | "closed";
  created_at: string;
  transaction: Transaction;
  case: InvestigationCase | null;
}

export interface LiveAlertEvent {
  id: number;
  risk_score: number;
  risk_level: RiskLevel;
  transaction_id: number;
  account_id: string;
  amount: string;
  merchant_category: string;
  reasons: string[];
  created_at: string;
}

export interface RiskAnalytics {
  total_transactions: number;
  by_level: Record<RiskLevel, number>;
  open_alerts: number;
  amount_at_risk: string;
  avg_risk_score: number;
  alerts_per_day: { date: string; medium: number; high: number }[];
  top_categories: { category: string; transactions: number; avg_score: number }[];
  score_histogram: { bucket: string; count: number }[];
  case_outcomes: Record<string, number>;
}

export interface ModelVersion {
  id: number;
  version: string;
  algorithm: string;
  feature_version: string;
  metrics: Record<string, number | Record<string, number>>;
  comparison: Record<string, Record<string, number>>;
  thresholds: { medium: number; high: number };
  training_rows: number;
  is_active: boolean;
  trained_at: string;
}

export interface ModelMetrics {
  active: ModelVersion | null;
  live: Record<string, number | null | Record<string, number>>;
  drift: {
    status: string;
    samples?: number;
    window_days?: number;
    features: Record<string, { psi: number; status: string }>;
  };
  versions: ModelVersion[];
}

export interface PredictResult extends Prediction {
  features: Record<string, string | number>;
}
