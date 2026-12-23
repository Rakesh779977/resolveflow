export interface CaseDocument {
  id: string;
  filename: string;
  content_type: string;
  char_count: number;
  created_at: string;
}

export interface AgentEvent {
  id: string;
  agent: string;
  status: string;
  summary: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface ResolveCase {
  id: string;
  title: string;
  category: string;
  description: string;
  requested_outcome: string;
  status: string;
  intake: Record<string, unknown>;
  research: Record<string, unknown>;
  evidence: Record<string, unknown>;
  plan: Record<string, unknown>;
  communication: Record<string, unknown>;
  analysis_mode: string;
  approval_status: string;
  created_at: string;
  updated_at: string;
  documents: CaseDocument[];
  events: AgentEvent[];
}

export interface AppMeta {
  product: string;
  llm_provider: string;
  embedding_provider: string;
  web_research_enabled: boolean;
  demo_mode: boolean;
}
