import { useCallback, useEffect, useState } from 'react'

import { clearThinkingHistory, fetchAgentStatus, resetRoleplaySession } from '@/lib/api'
import type { AgentStatus } from '@/types/chat'

const IDLE_POLL_INTERVAL_MS = 15000
const FAST_POLL_INTERVAL_MS = 1500

export function useElsieStatus(fastPoll = false) {
  const [status, setStatus] = useState<AgentStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [lastPollMs, setLastPollMs] = useState<number | null>(null)
  const [lastUpdatedAt, setLastUpdatedAt] = useState<number | null>(null)
  const [resettingRoleplay, setResettingRoleplay] = useState(false)

  const pollOnce = useCallback(async () => {
    const start = performance.now()
    try {
      const next = await fetchAgentStatus()
      setStatus(next)
      setError(null)
      setLastPollMs(Math.round(performance.now() - start))
      setLastUpdatedAt(Date.now())
    } catch (err) {
      setLastPollMs(Math.round(performance.now() - start))
      const msg =
        err instanceof DOMException && err.name === 'TimeoutError'
          ? 'Status endpoint timed out (>4s) — backend may be gridlocked'
          : err instanceof Error
            ? err.message
            : 'Unable to reach Elsie AI Agent'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }, [])

  const backendActive = (status?.thinking?.in_flight_count ?? 0) > 0
  const pollIntervalMs = fastPoll || backendActive ? FAST_POLL_INTERVAL_MS : IDLE_POLL_INTERVAL_MS

  useEffect(() => {
    void pollOnce()
    const timer = window.setInterval(() => {
      void pollOnce()
    }, pollIntervalMs)
    return () => {
      window.clearInterval(timer)
    }
  }, [pollOnce, pollIntervalMs])

  const resetRoleplay = useCallback(async () => {
    setResettingRoleplay(true)
    try {
      await resetRoleplaySession()
      await pollOnce()
    } finally {
      setResettingRoleplay(false)
    }
  }, [pollOnce])

  const clearThinking = useCallback(async () => {
    try {
      await clearThinkingHistory()
      await pollOnce()
    } catch {
      // Ignore clear errors if offline
    }
  }, [pollOnce])

  const onlineEngines = status?.engines.filter((e) => e.online).length ?? 0
  const totalEngines = status?.engines.length ?? 0

  return {
    status,
    loading,
    error,
    lastPollMs,
    lastUpdatedAt,
    online: status !== null && error === null,
    onlineEngines,
    totalEngines,
    resettingRoleplay,
    refresh: pollOnce,
    resetRoleplay,
    clearThinking,
  }
}
