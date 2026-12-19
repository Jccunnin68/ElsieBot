import type {
  AgentStatus,
  Channel,
  ChatMessage,
  MenuResponse,
  UserProfile,
} from '@/types/chat'

const API_BASE = '/api'

export interface SendChatMessageParams {
  message: string
  channel: Channel
  profile: UserProfile
  history: ChatMessage[]
  signal?: AbortSignal
}

export interface ProcessMessageResponse {
  status: string
  response: string
  session_id?: string | null
  bartender?: string
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  })

  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const data = (await res.json()) as { detail?: string; message?: string }
      if (data.detail) detail = data.detail
      else if (data.message) detail = data.message
    } catch {
      // Ignore non-JSON error bodies
    }
    throw new Error(detail)
  }

  return (await res.json()) as T
}

export async function sendChatMessage({
  message,
  channel,
  profile,
  history,
  signal,
}: SendChatMessageParams): Promise<ProcessMessageResponse> {
  const conversation_history = history
    .filter((msg) => msg.role === 'user' || msg.role === 'assistant')
    .slice(-20)
    .map((msg) => ({
      role: msg.role,
      content: msg.content,
      author: msg.author,
    }))

  return requestJson<ProcessMessageResponse>('/process', {
    method: 'POST',
    signal,
    body: JSON.stringify({
      message,
      context: {
        session_id: channel.id,
        platform: 'web',
        channel_id: channel.id,
        channel_name: channel.name,
        channel_type: channel.type,
        is_dm: channel.type === 'DM',
        is_thread: channel.type === 'GUILD_PUBLIC_THREAD',
        username: profile.username.trim() || 'Crewmember',
      },
      conversation_history,
    }),
  })
}

export async function fetchAgentStatus(): Promise<AgentStatus> {
  const signal =
    typeof AbortSignal !== 'undefined' && typeof AbortSignal.timeout === 'function'
      ? AbortSignal.timeout(4000)
      : undefined
  return requestJson<AgentStatus>('/status', { signal })
}

export async function clearThinkingHistory(): Promise<{ status: string }> {
  return requestJson('/diagnostics/thinking/clear', {
    method: 'POST',
  })
}

export async function fetchDrinkMenu(): Promise<MenuResponse> {
  return requestJson<MenuResponse>('/menu')
}

export async function resetRoleplaySession(): Promise<{
  status: string
  message: string
  was_active?: boolean
}> {
  return requestJson('/debug/roleplay/reset', {
    method: 'POST',
  })
}
