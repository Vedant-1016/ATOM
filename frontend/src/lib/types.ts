export interface User {
  id: string;
  email: string;
  role: string;
  onboarding_completed: boolean;
  automation_paused: boolean;
  automation_paused_reason?: string | null;
}

export interface Profile {
  id: string;
  full_name: string;
  degree?: string | null;
  university?: string | null;
  graduation_date?: string | null;
  gpa?: string | null;
  location?: string | null;
  work_authorization?: string | null;
  bio?: string | null;
  academic_interests: string[];
  technical_interests: string[];
  links: Record<string, string>;
  version: number;
}

export interface OnboardingStatus {
  onboarding_completed: boolean;
  completeness_score: number;
  missing_fields: string[];
  counts: {
    career_tracks: number;
    skills: number;
    projects: number;
    experiences: number;
    resumes: number;
  };
}

export interface CareerTrack {
  id: string;
  name: string;
  slug: string;
  description?: string | null;
  target_roles: string[];
  priority: number;
  is_active: boolean;
  default_resume_id?: string | null;
}

export interface Skill {
  id: string;
  name: string;
  category: string;
  proficiency: string;
  source: string;
  verified: boolean;
}

export interface Project {
  id: string;
  title: string;
  summary: string;
  tech_stack: string[];
  role?: string | null;
  impact_metrics?: string | null;
  repo_url?: string | null;
}

export interface Experience {
  id: string;
  exp_type: string;
  organization: string;
  title: string;
  location?: string | null;
  highlights: string[];
}

export interface Resume {
  id: string;
  label: string;
  version_tag: string;
  storage_backend: string;
  original_filename: string;
  file_sha256: string;
  file_size_bytes: number;
  parse_status: string;
  parsed_structured: {
    education_summary?: string | null;
    graduation_date?: string | null;
    gpa?: string | null;
    github_url?: string | null;
    linkedin_url?: string | null;
    skills?: { name: string; category: string }[];
    recommended_track_slugs?: string[];
    model_used?: string;
  };
  missing_fields: string[];
  target_track_ids: string[];
  role_keywords: string[];
  is_default: boolean;
  embedding_model?: string | null;
  embedding_dim?: number | null;
  created_at: string;
}

export interface ActivityLog {
  id: string;
  actor_type: string;
  actor_name: string;
  event_type: string;
  severity: string;
  summary: string;
  created_at: string;
}

export interface SystemSettings {
  app_env: string;
  llm_mode: string;
  llm_base_url: string;
  llm_model_primary: string;
  llm_model_light: string;
  embedding_mode: string;
  embedding_model: string;
  embedding_dim: number;
  storage_backend: string;
  discovery_mode: string;
  gmail_mode: string;
  browser_submit_mode: string;
  automation_paused: boolean;
  automation_paused_reason?: string | null;
}

export interface GmailStatus {
  gmail_mode: string;
  connected: boolean;
  account_email?: string | null;
  scopes: string[];
  expires_at?: string | null;
  send_enabled: boolean;
}

export interface WatchlistEntry {
  id: string;
  company_id: string;
  company_name: string;
  ats_provider: string;
  ats_board_token?: string | null;
  careers_url?: string | null;
  priority: string;
  is_active: boolean;
  check_interval_minutes: number;
  last_checked_at?: string | null;
  last_status?: string | null;
}

export interface JobPreference {
  id: string;
  name: string;
  desired_roles: string[];
  required_keywords: string[];
  excluded_keywords: string[];
  locations: string[];
  work_modes: string[];
  is_active: boolean;
}

export interface JobOpening {
  id: string;
  company_id: string;
  company_name: string;
  title: string;
  description_clean?: string | null;
  required_skills: string[];
  location_raw?: string | null;
  work_mode?: string | null;
  job_type?: string | null;
  compensation_raw?: string | null;
  apply_url: string;
  source_url: string;
  source_type: string;
  discovery_mode: string;
  status: string;
  raw_injection_flag: boolean;
  last_verified_at?: string | null;
  created_at: string;
}

export interface DiscoveryRunSummary {
  mode: string;
  discovery_source_mode: string;
  fetched_count: number;
  created_count: number;
  updated_count: number;
  duplicate_skipped_count: number;
  expired_count: number;
  injection_flagged_count: number;
  errors: string[];
}

export interface JobMatch {
  id: string;
  job_opening_id: string;
  job_title: string;
  company_name: string;
  job_status: string;
  recommended_resume_label?: string | null;
  overall_score: number;
  score_breakdown: Record<string, number>;
  semantic_similarity?: number | null;
  eligibility_passed: boolean;
  eligibility_concerns: string[];
  match_reasons: string[];
  missing_skills: string[];
  recommended_action: string;
  confidence: number;
  uncertainty_notes?: string | null;
  user_override_status?: string | null;
}

export interface Company {
  id: string;
  name: string;
  canonical_domain?: string | null;
  careers_url?: string | null;
  last_researched_at?: string | null;
}

export interface RecruiterContact {
  id: string;
  company_id: string;
  full_name?: string | null;
  title?: string | null;
  email?: string | null;
  verification_status: string;
  source_url: string;
  source_evidence: string;
  domain_matches_company: boolean;
  confidence: number;
  do_not_contact: boolean;
}

export interface EmailDraft {
  id: string;
  company_id: string;
  recipient_contact_id?: string | null;
  email_type: string;
  to_email: string;
  subject: string;
  body_text: string;
  supporting_links: string[];
  source_evidence: {
    contact_verification_status?: string;
    cited_projects?: string[];
    contact_source_url?: string;
  };
  confidence: number;
  uncertainty_notes?: string | null;
  status: string;
  version: number;
  updated_at: string;
}

export interface ApprovalRecord {
  id: string;
  action_type: string;
  permission_scope: string;
  entity_type: string;
  entity_id: string;
  title: string;
  rationale: string;
  uncertainty_summary: {
    confidence?: number;
    uncertainty_notes?: string | null;
    contact_verification?: string;
  };
  expected_outcome: string;
  action_snapshot: Record<string, unknown>;
  snapshot_hash: string;
  status: string;
  expires_at: string;
  decision_note?: string | null;
  execution_result?: Record<string, unknown>;
  created_at: string;
}

export interface ApplicationAnswer {
  id: string;
  field_key: string;
  field_label: string;
  field_type: string;
  is_required: boolean;
  proposed_value?: string | null;
  value_source: string;
  needs_user_input: boolean;
  uncertainty_note?: string | null;
  user_confirmed_value?: string | null;
}

export interface ApplicationRecord {
  id: string;
  job_opening_id: string;
  job_title: string;
  company_name: string;
  resume_label?: string | null;
  portal_type: string;
  application_url: string;
  lifecycle_status: string;
  orchestration_state: string;
  external_application_id?: string | null;
  handoff_required: boolean;
  handoff_reason?: string | null;
  unresolved_required_count: number;
  version: number;
  answers: ApplicationAnswer[];
}
