export type VerificationStatus =
  | "verified_official"
  | "secondary_public"
  | "awaiting_verification";

export interface Party {
  id: number;
  party_name: string;
  party_abbreviation: string;
  party_symbol: string | null;
  official_website: string | null;
}

export interface Constituency {
  id: number;
  constituency_name: string;
  state: string;
  constituency_type: string;
}

export interface CandidateSummary {
  id: number;
  full_name: string;
  party: Party | null;
  constituency: Constituency | null;
  state: string;
  candidate_type: string;
  role_category?: string;
  house?: string | null;
  is_current?: boolean;
  gender?: string | null;
  external_pid?: string | null;
  photograph_url: string | null;
  verification_status: VerificationStatus;
  latest_election_year: number | null;
  updated_at: string | null;
}

export interface CriminalCase {
  case_number?: string;
  category?: string;
  status?: string;
  convicted?: boolean;
  details?: string;
}

export interface CandidateAffidavit {
  id: number;
  election_id: number | null;
  declaration_year: number;
  education: string | null;
  education_institution: string | null;
  education_year: number | null;
  profession: string | null;
  business_interests: string | null;
  movable_assets: string | null;
  immovable_assets: string | null;
  declared_assets: string | null;
  declared_liabilities: string | null;
  declared_criminal_cases: CriminalCase[];
  criminal_case_summary: {
    total_declared: number;
    pending_count: number;
    convicted_count: number;
  };
  source_url: string | null;
  verification_status: VerificationStatus;
}

export interface ParliamentaryRecord {
  id: number;
  questions_asked: number | null;
  attendance_percentage: number | null;
  debates_participated: number | null;
  committee_information: string | null;
  source_url: string | null;
  reporting_period: string | null;
}

export interface ElectionRecord {
  id: number;
  election_id: number;
  election_type: string | null;
  election_year: number | null;
  constituency_name: string | null;
  state: string | null;
  party_name: string | null;
  party_abbreviation: string | null;
  election_result: string | null;
  vote_count: number | null;
  vote_percentage: number | null;
}

export interface SourceRecord {
  id: number;
  source_name: string;
  source_url: string;
  source_type: VerificationStatus;
  last_verified_at: string | null;
}

export interface CandidateReportCard extends CandidateSummary {
  aliases: string[];
  biography: string | null;
  previous_offices: string | null;
  party_history: string | null;
  latest_affidavit: CandidateAffidavit | null;
  affidavits: CandidateAffidavit[];
  education_records?: {
    id: number;
    qualification: string;
    institution: string | null;
    qualification_year: number | null;
    source_url: string | null;
  }[];
  parliamentary_record: ParliamentaryRecord | null;
  parliamentary_records: ParliamentaryRecord[];
  election_records: ElectionRecord[];
  sources: SourceRecord[];
}

export interface ScanMatch {
  candidate: CandidateSummary;
  confidence: number;
  confidence_label: "High" | "Medium" | "Low";
  matched_signals: string[];
}

export interface ScanResponse {
  scan_id: string | null;
  ocr_engine: string;
  ocr_warning: string | null;
  face_recognition?: {
    enabled: boolean;
    faces_detected: number;
    face_matches_count: number;
  };
  extracted: {
    raw_text: string;
    candidate_names: string[];
    parties: { party_name: string; symbol: string; matched_term: string }[];
    constituencies: string[];
    election_years: number[];
    election_references: string[];
  };
  matches: ScanMatch[];
  requires_confirmation: boolean;
}

export interface AnalyticsResponse {
  totals: {
    candidates: number;
    parties: number;
    elections: number;
    sources: number;
    public_records: number;
    verified: number;
    secondary: number;
    awaiting: number;
  };
  party_breakdown: { label: string; count: number }[];
  verification_breakdown: { label: string; count: number }[];
  state_breakdown: { state: string; count: number }[];
  recent_updates: {
    id: number;
    candidate_id: number | null;
    table_name: string;
    change_type: string;
    field_name: string | null;
    new_value: string | null;
    changed_by: string;
    changed_at: string;
  }[];
}

export interface PromiseSourceItem {
  id: number;
  promise_id: number;
  source_name: string;
  source_url: string;
  source_type: string;
  source_title: string | null;
  publication_date: string | null;
  speaker_name: string | null;
  transcript_excerpt: string | null;
  timestamp_in_video: string | null;
  page_number: string | null;
  source_language: string;
  source_reliability: number;
  evidence_confidence: number;
}

export interface PoliticalPromiseItem {
  id: number;
  politician_id: number | null;
  promise_text: string;
  normalized_promise: string;
  promise_category: string;
  promise_type: "candidate" | "party_manifesto";
  commitment_strength: string;
  statement_classification: string;
  numerical_commitment: string | null;
  promise_date: string | null;
  geographic_scope: string | null;
  verification_status: VerificationStatus | "rejected";
  fulfillment_status: string;
  authority_responsible: string | null;
  expected_timeframe: string | null;
  outcome_evidence: string | null;
  is_duplicate_speech: boolean;
  sources: PromiseSourceItem[];
}

export interface RepeatedPromiseTheme {
  id: number;
  theme_id: number;
  theme_name: string;
  category: string;
  verified_mention_count: number;
  independent_source_count: number;
  distinct_date_count: number;
  first_mentioned_at: string | null;
  last_mentioned_at: string | null;
  rank_score: number;
  rank_breakdown: {
    formula?: string;
    independent_sources?: number;
    unique_mentions?: number;
    distinct_dates?: number;
  } | null;
  sources: PromiseSourceItem[];
}

export interface PromiseIntelligenceResponse {
  candidate_id: number;
  repeated_promises: RepeatedPromiseTheme[];
  candidate_promises: PoliticalPromiseItem[];
  manifesto_commitments: PoliticalPromiseItem[];
  common_constituency_promises: {
    constituency: Constituency | null;
    total_candidates: number;
    common_themes: {
      theme_id: number;
      theme_name: string;
      category: string;
      candidate_count: number;
      total_candidates: number;
      summary: string;
    }[];
  };
  timeline: {
    id: number;
    date: string | null;
    category: string;
    promise_text: string;
    promise_type: string;
    fulfillment_status: string;
    source_url: string | null;
    source_name: string | null;
  }[];
}

export interface PromiseAnalyticsResponse {
  totals: {
    promises: number;
    verified_promises: number;
    unverified_promises: number;
    themes: number;
    sources: number;
    politicians_analyzed: number;
  };
  top_categories: { category: string; count: number }[];
  fulfillment_breakdown: { label: string; status: string; count: number }[];
  top_repeated_themes: RepeatedPromiseTheme[];
}

export interface GeographicCoverageRegion {
  id: number;
  state_name: string;
  region_type: string;
  parliamentary_constituencies_count: number;
  assembly_elections_count: number;
  total_candidates: number;
  elected_representatives: number;
  historical_elections_count: number;
  affidavits_count: number;
  coverage_status: "complete" | "partial" | "missing";
  missing_datasets: string | null;
  last_synced_at: string | null;
}

export interface CoverageStatsResponse {
  totals: {
    unique_politicians: number;
    unique_election_candidates: number;
    current_mps: number;
    former_mps: number;
    current_mlas: number;
    former_mlas: number;
    mlcs: number;
    ministers_and_governors: number;
    historical_election_records: number;
    affidavits: number;
    verified_official_records: number;
    secondary_and_unverified_records: number;
    open_conflict_reviews: number;
    source_documents: number;
    states_covered: number;
    total_states: number;
    uts_covered: number;
    total_uts: number;
    successful_imports: number;
    failed_imports: number;
  };
  regions: GeographicCoverageRegion[];
}

export interface DataConflictItem {
  id: number;
  candidate_id: number | null;
  other_candidate_id: number | null;
  conflict_type: string;
  field_name: string | null;
  source_a_value: string | null;
  source_b_value: string | null;
  confidence_score: number | null;
  status: "open" | "resolved" | "dismissed";
  created_at: string;
}

export type ChatLanguage = "en" | "hi" | "bn";

export interface NetraCitation {
  index: number;
  title: string;
  url: string;
  source_type: string;
  verification_status: string;
  publication_date: string | null;
  excerpt: string | null;
  timestamp_in_video: string | null;
  page_number: string | null;
  category: string | null;
}

export interface NetraResearchBreakdown {
  verified_facts: string[];
  reported_claims: string[];
  ai_summary: string;
  unavailable_info: string[];
}

export interface NetraChatMessage {
  id: string | number;
  role: "user" | "assistant";
  content: string;
  language: ChatLanguage;
  intent?: string;
  citations: NetraCitation[];
  research_breakdown?: NetraResearchBreakdown | null;
  created_at?: string | null;
}

export interface NetraChatResponse {
  session_token: string;
  consent_stored: boolean;
  language: ChatLanguage;
  intents: string[];
  answer: string;
  citations: NetraCitation[];
  research_breakdown: NetraResearchBreakdown;
  primary_candidate: CandidateSummary | null;
  compared_candidates: CandidateSummary[];
  suggested_questions: string[];
}

export interface NetraSourceInspection {
  url: string;
  source_document: {
    id: number;
    document_title: string;
    document_url: string;
    document_type: string;
    verification_status: string;
    date_last_verified: string | null;
  } | null;
  promise_evidences: PromiseSourceItem[];
  candidate_sources: {
    id: number;
    source_name: string;
    source_url: string;
    source_type: string;
    publication_year: number | null;
  }[];
}
