import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { sendChatMessage } from '@/lib/api'
import { loadPersistedState, savePersistedState } from '@/lib/storage'
import type {
  Channel,
  ChannelType,
  ChatMessage,
  ClientPendingRequest,
  ComposerMode,
  UserProfile,
} from '@/types/chat'

function createId(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}-${crypto.randomUUID()}`
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

export function formatOutgoingMessage(
  rawText: string,
  mode: ComposerMode,
  profile: UserProfile
): { payload: string; isDgm: boolean; author: string } {
  const trimmed = rawText.trim()

  if (trimmed.toUpperCase().startsWith('[DGM]')) {
    return { payload: trimmed, isDgm: true, author: 'DGM' }
  }

  if (mode === 'dgm') {
    return { payload: `[DGM] ${trimmed}`, isDgm: true, author: 'DGM' }
  }

  if (mode === 'dgm_elsie') {
    return { payload: `[DGM][Elsie] ${trimmed}`, isDgm: true, author: 'DGM -> Elsie' }
  }

  if (mode === 'character') {
    const charName = profile.characterName.trim() || profile.username.trim() || 'Crewmember'
    const alreadyTagged = /^\[[^\]]+\]/.test(trimmed)
    return {
      payload: alreadyTagged ? trimmed : `[${charName}] ${trimmed}`,
      isDgm: false,
      author: charName,
    }
  }

  return {
    payload: trimmed,
    isDgm: false,
    author: profile.username.trim() || 'Crewmember',
  }
}

export function useChatChannels(onAfterSend?: () => void) {
  const [state, setState] = useState(() => loadPersistedState())
  const [pendingByChannel, setPendingByChannel] = useState<Record<string, ClientPendingRequest>>({})
  const controllersRef = useRef<Record<string, AbortController>>({})

  useEffect(() => {
    savePersistedState(state)
  }, [state])

  const activeChannel = useMemo<Channel>(() => {
    return state.channels.find((c) => c.id === state.activeChannelId) || state.channels[0]
  }, [state.channels, state.activeChannelId])

  const activeMessages = useMemo<ChatMessage[]>(() => {
    return state.messagesByChannel[activeChannel.id] || []
  }, [state.messagesByChannel, activeChannel.id])

  const pendingRequests = useMemo(
    () => Object.values(pendingByChannel),
    [pendingByChannel]
  )

  const isSending = Boolean(pendingByChannel[activeChannel.id])
  const isAnySending = pendingRequests.length > 0

  const setActiveChannelId = useCallback((channelId: string) => {
    setState((prev) => ({ ...prev, activeChannelId: channelId }))
  }, [])

  const updateProfile = useCallback((patch: Partial<UserProfile>) => {
    setState((prev) => ({
      ...prev,
      profile: { ...prev.profile, ...patch },
    }))
  }, [])

  const createChannel = useCallback((name: string, type: ChannelType, description: string) => {
    const cleanedName = name.trim() || 'new-channel'
    const channel: Channel = {
      id: createId('ch'),
      name: type === 'DM' ? cleanedName : cleanedName.toLowerCase().replace(/\s+/g, '-'),
      type,
      description: description.trim() || 'Local chat channel',
      createdAt: new Date().toISOString(),
    }
    setState((prev) => ({
      ...prev,
      channels: [...prev.channels, channel],
      activeChannelId: channel.id,
    }))
    return channel
  }, [])

  const deleteChannel = useCallback((channelId: string) => {
    setState((prev) => {
      if (prev.channels.length <= 1) return prev
      const nextChannels = prev.channels.filter((c) => c.id !== channelId)
      const nextMessages = { ...prev.messagesByChannel }
      delete nextMessages[channelId]
      const nextActive =
        prev.activeChannelId === channelId ? nextChannels[0].id : prev.activeChannelId
      return {
        ...prev,
        channels: nextChannels,
        activeChannelId: nextActive,
        messagesByChannel: nextMessages,
      }
    })
  }, [])

  const clearChannelMessages = useCallback((channelId: string) => {
    setState((prev) => ({
      ...prev,
      messagesByChannel: {
        ...prev.messagesByChannel,
        [channelId]: [],
      },
    }))
  }, [])

  const appendMessage = useCallback((channelId: string, msg: ChatMessage) => {
    setState((prev) => ({
      ...prev,
      messagesByChannel: {
        ...prev.messagesByChannel,
        [channelId]: [...(prev.messagesByChannel[channelId] || []), msg],
      },
    }))
  }, [])

  const cancelPendingRequest = useCallback(
    (channelId: string) => {
      const controller = controllersRef.current[channelId]
      if (controller) {
        controller.abort()
        delete controllersRef.current[channelId]
      }
      setPendingByChannel((prev) => {
        if (!(channelId in prev)) return prev
        const next = { ...prev }
        delete next[channelId]
        return next
      })
    },
    []
  )

  const sendMessage = useCallback(
    async (rawText: string, mode: ComposerMode = 'normal') => {
      const trimmed = rawText.trim()
      if (!trimmed) return

      const channel = activeChannel
      const profile = state.profile
      const historySnapshot = state.messagesByChannel[channel.id] || []

      const { payload, isDgm, author } = formatOutgoingMessage(trimmed, mode, profile)

      const userMessage: ChatMessage = {
        id: createId('msg'),
        role: 'user',
        kind: isDgm ? 'dgm' : 'user',
        author,
        content: payload,
        timestamp: new Date().toISOString(),
      }

      const controller = new AbortController()
      const pendingId = createId('req')
      controllersRef.current[channel.id] = controller

      appendMessage(channel.id, userMessage)
      setPendingByChannel((prev) => ({
        ...prev,
        [channel.id]: {
          id: pendingId,
          channelId: channel.id,
          channelName: channel.name,
          messagePreview: payload.length > 90 ? `${payload.slice(0, 89)}…` : payload,
          startedAt: Date.now(),
        },
      }))

      try {
        const result = await sendChatMessage({
          message: payload,
          channel,
          profile,
          history: historySnapshot,
          signal: controller.signal,
        })

        const reply = (result.response || '').trim()

        if (reply === 'NO_RESPONSE') {
          const isSceneEnd = isDgm && /\[END\]|\bEND\b|end scene|scene ends?/i.test(payload)
          appendMessage(channel.id, {
            id: createId('msg'),
            role: 'system',
            kind: 'silent',
            author: 'Elsie',
            content: isSceneEnd
              ? 'Scene ended — roleplay session closed.'
              : isDgm
                ? 'Scene acknowledged — Elsie stays quiet and listens.'
                : 'Elsie stays quiet — observing the conversation.',
            timestamp: new Date().toISOString(),
          })
        } else if (reply) {
          appendMessage(channel.id, {
            id: createId('msg'),
            role: 'assistant',
            kind: 'assistant',
            author: 'Elsie',
            content: reply,
            timestamp: new Date().toISOString(),
          })
        } else {
          appendMessage(channel.id, {
            id: createId('msg'),
            role: 'system',
            kind: 'error',
            author: 'System',
            content: 'Elsie returned an empty response. Check that her local Gemma engines are running.',
            timestamp: new Date().toISOString(),
          })
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          appendMessage(channel.id, {
            id: createId('msg'),
            role: 'system',
            kind: 'silent',
            author: 'Thinking Monitor',
            content: 'Frontend request canceled from Diagnostics — channel unlocked.',
            timestamp: new Date().toISOString(),
          })
        } else {
          const msg = err instanceof Error ? err.message : 'Unable to reach Elsie AI Agent'
          appendMessage(channel.id, {
            id: createId('msg'),
            role: 'system',
            kind: 'error',
            author: 'Connection Error',
            content: `${msg}. Verify ai_agent is running on port 8000.`,
            timestamp: new Date().toISOString(),
          })
        }
      } finally {
        if (controllersRef.current[channel.id] === controller) {
          delete controllersRef.current[channel.id]
        }
        setPendingByChannel((prev) => {
          if (prev[channel.id]?.id !== pendingId) return prev
          const next = { ...prev }
          delete next[channel.id]
          return next
        })
        onAfterSend?.()
      }
    },
    [activeChannel, state.profile, state.messagesByChannel, appendMessage, onAfterSend]
  )

  return {
    channels: state.channels,
    activeChannel,
    activeMessages,
    messagesByChannel: state.messagesByChannel,
    profile: state.profile,
    isSending,
    isAnySending,
    pendingRequests,
    setActiveChannelId,
    updateProfile,
    createChannel,
    deleteChannel,
    clearChannelMessages,
    sendMessage,
    cancelPendingRequest,
  }
}
