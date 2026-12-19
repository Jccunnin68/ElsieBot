export type ChannelType = 'GUILD_PUBLIC_THREAD' | 'GUILD_TEXT' | 'DM'

export type ComposerMode = 'normal' | 'character' | 'dgm' | 'dgm_elsie'

export interface Channel {
  id: string
  name: string
  type: ChannelType
  description: string
  createdAt: string
}

export type MessageKind = 'user' | 'assistant' | 'dgm' | 'silent' | 'error'

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant' | 'system'
  kind: MessageKind
  author: string
  content: string
  timestamp: string
}

export interface EngineStatus {
  key: string
  label: string
  model: string
  url: string
  online: boolean
}

export interface RoleplayState {
  is_roleplaying: boolean
  channel_id: string | null
  channel_name: string | null
  dgm_session: boolean
  listening_mode: boolean
  participants: string[]
  scene_context: Record<string, string | null>
}

export interface ThinkingStep {
  label: string
  kind: 'stage' | 'llm'
  engine?: string
  model?: string
  status: 'running' | 'ok' | 'error'
  started_at: string
  duration_ms: number
  detail?: string
}

export interface ActiveEngineCall {
  key: string
  model: string
  url: string
  prompt_chars: number
  elapsed_ms: number
}

export interface ActiveThinkingRequest {
  request_id: string
  channel_id: string
  channel_name: string
  username: string
  message_preview: string
  started_at: string
  elapsed_ms: number
  current_stage: string
  stage_elapsed_ms: number
  active_engine: ActiveEngineCall | null
  stalled: boolean
  steps: ThinkingStep[]
}

export interface CompletedThinkingRequest {
  request_id: string
  channel_id: string
  channel_name: string
  username: string
  message_preview: string
  started_at: string
  finished_at: string
  total_ms: number
  status: 'ok' | 'error'
  error: string | null
  steps: ThinkingStep[]
}

export interface BusyEngineInfo {
  request_id: string | null
  model: string
  url: string
  prompt_chars: number
  elapsed_ms: number
}

export interface ThinkingSnapshot {
  server_time: string
  in_flight_count: number
  stall_threshold_ms: number
  active_requests: ActiveThinkingRequest[]
  busy_engines: Record<string, BusyEngineInfo>
  recent_requests: CompletedThinkingRequest[]
}

export interface ClientPendingRequest {
  id: string
  channelId: string
  channelName: string
  messagePreview: string
  startedAt: number
}

export interface AgentStatus {
  status: string
  service: string
  database: 'healthy' | 'unhealthy' | string
  engines: EngineStatus[]
  roleplay: RoleplayState
  thinking?: ThinkingSnapshot
}

export interface DrinkItem {
  name: string
  key: string
  description: string
}

export interface MenuResponse {
  status: string
  menu_text: string
  drinks: DrinkItem[]
}

export interface UserProfile {
  username: string
  characterName: string
}
