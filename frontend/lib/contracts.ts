export type Meta = {
  data_mode: string;
  observation_period_start: string;
  observation_period_end: string;
  model_version: string;
  synthetic_seed: number;
};
export type Experience = {
  behavior_score: number | null;
  qos_score: number | null;
  qoe_score: number | null;
  cxi_score: number | null;
  cxi_classification: string;
};
export type Factor = {
  feature: string;
  contribution: number;
  direction: string;
};
export type Customer = {
  customer_id: string;
  product: string;
  governorate: string;
  site_id: string;
  observed_at: string;
  experience: Experience;
  churn_prediction: {
    probability: number;
    risk_tier: string;
    high_risk: boolean;
    prediction_horizon_days: number;
    feature_attributions: Factor[];
  };
};
export type Complaint = {
  complaint_id: string;
  customer_id: string;
  site_id: string;
  category: string;
  status: string;
  created_at: string;
};
export type Detail = Customer & {
  indicators: {
    observed_at: string;
    behavior_score: number | null;
    qos_score: number | null;
    qoe_score: number | null;
    call_drop_rate: number;
    median_downlink_mbps: number;
    latency_ms: number;
  }[];
  experience_history: { observed_at: string; cxi_score: number | null }[];
  complaints: Complaint[];
  incidents: {
    incident_id: string;
    category: string;
    started_at: string;
    status: string;
  }[];
};
export type Region = {
  governorate: string;
  customer_count: number;
  scored_customer_count: number;
  unscored_customer_count: number;
  cxi_average: number | null;
  qos_average: number | null;
  qoe_average: number | null;
  complaint_count: number;
  cxi_classifications: Record<string, number>;
  high_risk_customer_count: number;
  site_count: number;
  incident_count: number;
};
export type Overview = {
  customer_population: { total: number; evaluated: number };
  cxi: { score: number | null; classification: string };
  high_risk: { count: number; percentage: number };
  averages: { qos: number | null; qoe: number | null };
  experience_distribution: { classification: string; count: number }[];
  historical_evolution: {
    month: string;
    cxi: number | null;
    qos: number | null;
    qoe: number | null;
  }[];
  leading_churn_factors: { factor: string; customer_count: number }[];
  regional_performance: {
    governorate: string;
    cxi: number | null;
    customer_count: number;
    high_risk_count: number;
  }[];
  proposed_action_count: number;
  metadata: Meta;
};
export type Churn = {
  total_customers: number;
  high_risk_count: number;
  high_risk_share: number;
  average_probability: number;
  threshold: number;
  prediction_horizon_days: number;
  risk_tier_counts: Record<string, number>;
  top_attributions: Factor[];
  metadata: Meta;
};
export type Site = {
  site_id: string;
  governorate: string;
  status: string;
  customer_count: number;
  cxi_average: number | null;
  qos_average: number | null;
  qoe_average: number | null;
  incident_count: number;
  cells: {
    cell_id: string;
    technology: string;
    status: string;
    customer_count: number;
  }[];
};
export type Network = {
  sites: Site[];
  total_sites: number;
  total_cells: number;
  total_incidents: number;
};
export type Action = {
  action_id: string;
  customer_id: string | null;
  site_id: string | null;
  governorate: string | null;
  product: string | null;
  scope: string;
  title: string;
  rationale: string;
  priority: string;
  status: string;
  expected_cxi_impact: number;
  generated_at: string;
};
export type Page<T> = {
  items: T[];
  total: number;
  page: number;
  total_pages: number;
  page_size: number;
  metadata: Meta;
};
export type Complaints = {
  total_complaints: number;
  affected_customers: number;
  recurring_customers: number;
  categories: Record<string, number>;
  statuses: Record<string, number>;
  items: Complaint[];
};
export type Models = {
  status: string;
  mode: string;
  experience_scoring_model: string;
  churn_prediction_model: string;
  churn_horizon_days: number;
  high_risk_threshold: number;
  last_evaluation: string;
  metadata: Meta;
};
