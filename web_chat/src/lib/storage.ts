import type { Channel, ChatMessage, UserProfile } from '@/types/chat'

const STORAGE_KEY = 'elsie_local_web_chat_v1'

export interface PersistedChatState {
  channels: Channel[]
  activeChannelId: string
  messagesByChannel: Record<string, ChatMessage[]>
  profile: UserProfile
}

function createDefaultState(): PersistedChatState {
  const now = new Date().toISOString()
  const channels: Channel[] = [
    {
      id: 'local-direct-message',
      name: 'Direct Message',
      type: 'DM',
      description: "Direct line to Elsie behind the bar at Dizzy Lizzy's.",
      createdAt: now,
    },
    {
      id: 'local-dizzy-lizzys',
      name: 'dizzy-lizzys',
      type: 'GUILD_PUBLIC_THREAD',
      description: "Roleplay thread at Dizzy Lizzy's Lounge on the USS Stardancer.",
      createdAt: now,
    },
    {
      id: 'local-general',
      name: 'general',
      type: 'GUILD_TEXT',
      description: 'General starship chat and Starfleet wiki inquiries.',
      createdAt: now,
    },
  ]

  return {
    channels,
    activeChannelId: channels[0].id,
    messagesByChannel: {},
    profile: {
      username: 'Crewmember',
      characterName: '',
    },
  }
}

export function loadPersistedState(): PersistedChatState {
  const fallback = createDefaultState()
  if (typeof window === 'undefined') return fallback

  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return fallback

    const parsed = JSON.parse(raw) as Partial<PersistedChatState>
    if (!Array.isArray(parsed.channels) || parsed.channels.length === 0) {
      return fallback
    }

    const activeChannelId =
      typeof parsed.activeChannelId === 'string' &&
      parsed.channels.some((c) => c.id === parsed.activeChannelId)
        ? parsed.activeChannelId
        : parsed.channels[0].id

    return {
      channels: parsed.channels,
      activeChannelId,
      messagesByChannel:
        parsed.messagesByChannel && typeof parsed.messagesByChannel === 'object'
          ? parsed.messagesByChannel
          : {},
      profile: {
        username: parsed.profile?.username ?? fallback.profile.username,
        characterName: parsed.profile?.characterName ?? fallback.profile.characterName,
      },
    }
  } catch {
    return fallback
  }
}

export function savePersistedState(state: PersistedChatState): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state))
  } catch {
    // Ignore storage quota or private-mode errors
  }
}
