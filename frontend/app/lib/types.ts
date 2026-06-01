export type Status =
  | "prospect" | "not_contacted" | "drafted" | "sent" | "replied" | "call" | "offer" | "pass";

export interface Contact {
  id: number;
  company_id: number;
  name: string;
  title: string;
  email: string;
  email_confidence: number;
  email_source: string;
  email_source_detail: string;
  email_status: string;
  is_primary: boolean;
  relationship?: string;
  channel?: string;
  source_url?: string;
}

export interface Company {
  id: number;
  slug: string;
  name: string;
  url: string;
  domain: string;
  batch: string;
  tagline: string;
  status: Status;
  fit_score: number | null;
  fit_reasoning: string;
  matched_project_id: number | null;
  matched_angle_label: string;
  angle: string;
  notes: string;
  personalization: string;
  suggested_subject_hint: string;
  job_url: string;
  date_sent: string | null;
  date_follow_up: string | null;
  archived: boolean;
  contact: Contact | null;
  contacts?: Contact[];
}

export interface Project {
  id: number;
  slug: string;
  name: string;
  type: "exp" | "proj";
  url: string;
  github: string;
  role: string;
  description: string;
  stack: string[];
  swe_strength: number;
  angles: { label: string; hook: string; targets: string[] }[];
  is_placeholder: boolean;
  archived: boolean;
}

export interface Idea {
  id: number;
  slug: string;
  priority: string;
  name: string;
  time_estimate: string;
  description: string;
  why: string;
  stack: string[];
  is_added: boolean;
  source: string;
  for_company_id: number | null;
  for_company?: string | null;
  resume_bullet: string;
}

export interface EmailTemplate {
  id: number;
  name: string;
  when_to_use: string;
  subject_pattern: string;
  body: string;
  is_default: boolean;
}

export interface StarStory {
  id: number;
  question: string;
  answer: string;
  project_id: number | null;
  tags: string[];
}

export interface Profile {
  id: number;
  name: string;
  email: string;
  github: string;
  portfolio: string;
  linkedin: string;
  role: string;
  summary: string;
  resume_text: string;
}

export interface Draft {
  id: number;
  company_id: number;
  contact_id: number | null;
  template_id: number | null;
  subject: string;
  body: string;
  personalization: string;
  model: string;
  status: string;
  kind: string;
}

export interface Reply {
  id: number;
  company_id: number | null;
  from_email: string;
  subject: string;
  snippet: string;
  body: string;
  received_at: string | null;
  is_handled: boolean;
  sentiment: string;
  intent: string;
  gmail_thread_id: string;
}

export interface Mission {
  priority: "urgent" | "high" | "medium" | "info";
  icon: string;
  title: string;
  detail: string;
  action: string;
  company_id?: number;
  reply_id?: number;
  follow_up_id?: number;
}

export interface DailyItem {
  id: number;
  company_id?: number;
  label: string;
  detail?: string;
  fit?: number;
}
export interface DailySection {
  key: string;
  title: string;
  priority: "urgent" | "high" | "medium";
  items: DailyItem[];
}
export interface DailyPlan {
  sections: DailySection[];
  total_actions: number;
  streak: number;
  today_count: number;
  target: number;
}

export interface Job {
  id: number;
  type: string;
  status: "queued" | "running" | "done" | "error";
  progress: number;
  total: number;
  processed: number;
  log: { ts: string; level: string; msg: string }[];
  result: Record<string, unknown>;
  error: string | null;
}

export interface DiscoverySource {
  id: number;
  kind: string;
  label: string;
  config: Record<string, unknown>;
  enabled: boolean;
  last_run_at: string | null;
}

export interface Dossier {
  id: number;
  company_id: number;
  summary: string;
  funding: string;
  recent_news: string[];
  tech_stack: string[];
  people: { name: string; role: string }[];
  talking_points: string[];
  sources: { url: string; title: string }[];
  refreshed_at: string | null;
}

export interface Opportunity {
  id: number;
  company_id: number | null;
  title: string;
  location: string;
  url: string;
  description: string;
  status: string;
  match_score: number | null;
  match_report: { matched?: string[]; missing?: string[]; summary?: string };
  applied_at: string | null;
  ats_kind: string;
  company?: { id: number; name: string; domain: string; tagline: string } | null;
}

export interface ApplicationPacket {
  id: number;
  job_posting_id: number;
  resume_variant: string;
  cover_letter: string;
  answers: { question: string; answer: string }[];
  model: string;
}

export interface ResumeMaster {
  id: number;
  raw_text: string;
  structured: Record<string, unknown>;
}

export const APPLY_STATUS_META: Record<string, { label: string; color: string }> = {
  new: { label: "New", color: "var(--color-st-not_contacted)" },
  matched: { label: "Matched", color: "var(--color-st-drafted)" },
  packet_ready: { label: "Packet ready", color: "var(--color-st-sent)" },
  applied: { label: "Applied", color: "var(--color-st-replied)" },
  screen: { label: "Screen", color: "var(--color-st-call)" },
  onsite: { label: "Onsite", color: "var(--color-st-call)" },
  offer: { label: "Offer", color: "var(--color-st-offer)" },
  closed: { label: "Closed", color: "var(--color-st-pass)" },
};

export interface Integrations {
  ai_provider: string;
  ai_ready: boolean;
  anthropic: boolean;
  vertex_project: string;
  vertex_region: string;
  models: { cheap: string; smart: string };
  hunter: boolean;
  github: boolean;
  gmail: boolean;
  gmail_client_configured: boolean;
  calendar: boolean;
}

export const STATUS_META: Record<string, { label: string; color: string }> = {
  not_contacted: { label: "Not Contacted", color: "var(--color-st-not_contacted)" },
  drafted: { label: "Drafted", color: "var(--color-st-drafted)" },
  sent: { label: "Sent", color: "var(--color-st-sent)" },
  replied: { label: "Replied", color: "var(--color-st-replied)" },
  call: { label: "Call Scheduled", color: "var(--color-st-call)" },
  offer: { label: "Offer", color: "var(--color-st-offer)" },
  pass: { label: "Pass", color: "var(--color-st-pass)" },
};
