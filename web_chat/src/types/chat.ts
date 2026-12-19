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

export interface AgentStatus {
  status: string
  service: string
  database: 'healthy' | 'unhealthy' | string
  engines: EngineStatus[]
  roleplay: RoleplayState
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
