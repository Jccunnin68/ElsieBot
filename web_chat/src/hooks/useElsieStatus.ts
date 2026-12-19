import { useCallback, useEffect, useState } from 'react'

import { fetchAgentStatus, resetRoleplaySession } from '@/lib/api'
import type { AgentStatus } from '@/types/chat'

const POLL_INTERVAL_MS = 15000

export function useElsieStatus() {
  const [status, setStatus] = useState<AgentStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [resettingRoleplay, setResettingRoleplay] = useState(false)

  const refresh = useCallback(async () => {
    try {
      const next = await fetchAgentStatus()
      setStatus(next)
      setError(null)
    } catch (err) {
      setStatus(null)
      setError(err instanceof Error ? err.message : 'Unable to reach Elsie AI Agent')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    const load = async () => {
      try {
        const next = await fetchAgentStatus()
        if (!active) return
        setStatus(next)
        setError(null)
      } catch (err) {
        if (!active) return
        setStatus(null)
        setError(err instanceof Error ? err.message : 'Unable to reach Elsie AI Agent')
      } finally {
        if (active) setLoading(false)
      }
    }

    void load()
    const timer = window.setInterval(() => {
      void load()
    }, POLL_INTERVAL_MS)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [])

  const resetRoleplay = useCallback(async () => {
    setResettingRoleplay(true)
    try {
      await resetRoleplaySession()
      await refresh()
    } finally {
      setResettingRoleplay(false)
    }
  }, [refresh])

  const onlineEngines = status?.engines.filter((e) => e.online).length ?? 0
  const totalEngines = status?.engines.length ?? 0

  return {
    status,
    loading,
    error,
    online: status !== null && error === null,
    onlineEngines,
    totalEngines,
    resettingRoleplay,
    refresh,
    resetRoleplay,
  }
}
