export interface ResearchRecord {
  id: number
  kind: string
  title: string
  body?: string
  status: string
  author: string
  created: string
  details?: {
    next_step: string
    sources: number[]
    base: string
    revision: number
    concern?: string
  }
}
export interface Campaign {
  agenda?: {
    legacy?: string
    conclusion?: number
    waiting?: { missing_evaluator?: string; question: string; reason: string; options: string }
    goals: { id: number; title: string; status: string; criterion: string; evidence: number[] }[]
    history: {
      id: number
      goal: number
      title: string
      status: string
      evidence?: number[]
      reason?: string
      decision?: string
    }[]
  }
  briefing?: {
    latest_decision?: ResearchRecord
    latest_review?: ResearchRecord
    mastermind?: ResearchRecord
    analist?: ResearchRecord
    results?: ResearchRecord[]
    recent?: ResearchRecord[]
  }
  chat_reserved?: number
  discovery_status?: string | null
  discovery?: {
    scope?: { files?: number; documents?: number; commits?: number }
    leads: number
    commissioned?: boolean
  }
  name: string
  mode: string
  desired: string
  recovery?: {
    state: 'completed' | 'running' | 'paused' | 'stopped' | 'waiting' | 'needs attention'
    auto_resume: boolean
    incidents: Array<{
      id: number
      cause: string
      message: string
      responsible: 'arc' | 'admin' | 'owner'
      attempts: number
      delivery: string | null
      since: string
      checked: string
      next_check: string | null
    }>
  }
  activity: string
  repository: string
  package: string
  revision: number
  config: { objective: string; checks?: unknown[]; resources?: Record<string, unknown> }
  blockers: string[]
  budget: number
  spent: number
  ceiling: number | null
  unknowns?: number
  waived_unknowns?: number
  approved?: number | null
  eligible?: boolean
  admission?: { remaining: number; required: number | null; issues: string[] }
  synthetic?: boolean
  checks_editable?: boolean
  execution_policy?: {
    policy_version: number
    concurrency: number | 'auto'
    measurements: number
    methodology_turns: number
    require_nomination: boolean
    branch: string
    effort: string
    worker_effort: string
    agent_models: Record<string, { model: string | null; effort: string }>
    paths: string[]
    timeout: number
    resources: { cpu_milli: number; memory_mib: number; deadline: number }
  }
  github_project?: { id: string; head: string } | null
  key_registered?: boolean
  history_counts?: Record<string, number>
  source_digest?: string
  toolkit?: {
    epoch: number
    inventory: string[]
    waiting: number
    builds: {
      id?: string
      previous?: number
      retry?: boolean
      state: string
      requirements: string[]
      remedy?: string
    }[]
  }
  capacity_status?: {
    chat_reserved?: number
    research_reserved?: number
    reserved: number
    available: number
    inference: { configured: 'auto' | number; effective: number; occupied: number }
    evaluations: { queued: number; running: number }
    waiting?: string
  }
  agents?: Array<{
    agent: string
    role: string
    state: string
    task?: string
    investigation?: number
    elapsed_seconds: number
    cancelling: boolean
    reserved_tokens: number
  }>
  capacity?: {
    effective: Record<string, number | string>
    ceiling: Record<string, number | string>
  }
  upstream?: {
    updated: string
    observed: string
    research: string
    reviewed: string
    integrated: string
    action: string
    package_changed: boolean
  }
  proposal?: { research: string; action: string; url?: string; created: string }
  benchmark?: {
    main: string
    research: string
    state: string
    qualified: boolean
    updated: string
    evidence?: string
  }
}
export interface Gpu {
  campaign: string
  phase: string
  part?: string
  wait_seconds?: number
  observed: string
  job_uid?: string
  reason?: string
  receipt?: string
}
export type Page = 'work' | 'audit'
export interface Overview {
  repositories?: { name: string; repository: string }[]
  githubApp?: string | null
  campaigns: Campaign[]
  framework: string
  fixtures: boolean
  subscription: string
  gpu?: Gpu[]
  fleet?: {
    controller_ready: boolean
    observed: string
    agents: number
    token_reservation?: number
    reserved: number
    oldest_seconds?: number
    unresolved: number
  }
  profile?: {
    status?: string
    action: string
    verified?: string
    campaign: string
    role: string
    state: string
    updated: string
    recovery?: { status?: string; allowed: boolean; observed: string }
  }
  work: {
    campaign: string
    operation: string
    created: string
    state: string
    release: string
    evidence?: string
    agents?: Record<string, string>
  }[]
  audit: {
    campaign: string
    action: string
    created: string
    current?: Record<string, unknown>
    prior?: Record<string, unknown>
  }[]
  older?: Partial<Record<Page, string>>
}
