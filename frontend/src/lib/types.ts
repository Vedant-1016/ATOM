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
