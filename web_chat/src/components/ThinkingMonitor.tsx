import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Brain,
  CheckCircle2,
  Clock,
  Cpu,
  Loader2,
  Trash2,
  XCircle,
} from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import type {
  ActiveThinkingRequest,
  ClientPendingRequest,
  ThinkingSnapshot,
  ThinkingStep,
} from '@/types/chat'

function formatDuration(ms: number): string {
  if (ms < 1000) return `${Math.max(0, Math.round(ms))} ms`
  const secs = ms / 1000
  if (secs < 60) return `${secs.toFixed(1)}s`
  const mins = Math.floor(secs / 60)
  const rem = secs % 60
  return `${mins}m ${rem.toFixed(0)}s`
}

function durationTone(ms: number): string {
  if (ms >= 20000) return 'text-rose-300'
  if (ms >= 8000) return 'text-amber-300'
  return 'text-muted-foreground'
}

function formatStepLabel(step: ThinkingStep): string {
  if (step.kind === 'llm' && step.engine) {
    return `gemma-${step.engine}`
  }
  return step.label.replace(/_/g, ' ')
}

interface ThinkingMonitorProps {
  thinking?: ThinkingSnapshot
  pendingRequests: ClientPendingRequest[]
  statusError: string | null
  lastPollMs: number | null
  onCancelPending: (channelId: string) => void
  onClearHistory: () => void
}

export function ThinkingMonitor({
  thinking,
  pendingRequests,
  statusError,
  lastPollMs,
  onCancelPending,
  onClearHistory,
}: ThinkingMonitorProps) {
  const activeRequests = thinking?.active_requests ?? []
  const recentRequests = thinking?.recent_requests ?? []
  const hasLiveWork = pendingRequests.length > 0 || activeRequests.length > 0

  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (!hasLiveWork) return
    const timer = window.setInterval(() => setNow(Date.now()), 250)
    return () => window.clearInterval(timer)
  }, [hasLiveWork])

  const oldestPendingMs =
    pendingRequests.length > 0
      ? Math.max(...pendingRequests.map((r) => Math.max(0, now - r.startedAt)))
      : 0

  const hasFrontendDesync =
    !statusError &&
    thinking !== undefined &&
    pendingRequests.length > 0 &&
    activeRequests.length === 0 &&
    oldestPendingMs >= 5000

  const hasBackendStall = activeRequests.some((r) => r.stalled)

  type HealthKind = 'gridlock' | 'desync' | 'stalled' | 'thinking' | 'idle'
  let health: HealthKind = 'idle'
  let healthTitle = 'Idle — No Gridlocks'
  let healthDetail = 'Frontend and FastAPI worker pool are responsive.'

  if (statusError) {
    health = 'gridlock'
    healthTitle = 'Backend Unresponsive'
    healthDetail = statusError
  } else if (hasFrontendDesync) {
    health = 'desync'
    healthTitle = 'Frontend Lock / Desync'
    healthDetail =
      'Frontend is still waiting on a response, but backend reports 0 active requests. Cancel below to unlock.'
  } else if (hasBackendStall) {
    health = 'stalled'
    healthTitle = 'Slow Stage / Potential Stall'
    healthDetail =
      'A pipeline stage or local Gemma container has exceeded 20s. Check the active engine below.'
  } else if (hasLiveWork) {
    health = 'thinking'
    healthTitle = 'Elsie Is Thinking'
    healthDetail = 'Live polling every 1.5s while request runs.'
  }

  const bannerClasses: Record<HealthKind, string> = {
    gridlock: 'border-destructive/50 bg-destructive/10 text-destructive',
    desync: 'border-rose-400/50 bg-rose-500/10 text-rose-200',
    stalled: 'border-amber-400/50 bg-amber-500/10 text-amber-200',
    thinking: 'border-sky-400/40 bg-sky-500/10 text-sky-200',
    idle: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200',
  }

  const getLiveElapsedMs = (req: ActiveThinkingRequest) => {
    const parsed = Date.parse(req.started_at)
    if (Number.isNaN(parsed)) return req.elapsed_ms
    return Math.max(req.elapsed_ms, now - parsed)
  }

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          <Brain className="size-3.5 text-amber-400" />
          Thinking Monitor
        </h3>
        {recentRequests.length > 0 ? (
          <Button
            size="xs"
            variant="ghost"
            className="h-6 px-2 text-[11px] text-muted-foreground"
            onClick={onClearHistory}
          >
            <Trash2 className="mr-1 size-3" />
            Clear traces
          </Button>
        ) : null}
      </div>

      <div className={`rounded-lg border p-3 text-xs ${bannerClasses[health]}`}>
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-semibold">
            {health === 'thinking' ? (
              <Loader2 className="size-3.5 animate-spin" />
            ) : health === 'idle' ? (
              <CheckCircle2 className="size-3.5" />
            ) : (
              <AlertTriangle className="size-3.5" />
            )}
            <span>{healthTitle}</span>
          </div>
          {lastPollMs !== null ? (
            <span className="font-mono text-[11px] opacity-85">ping {lastPollMs} ms</span>
          ) : null}
        </div>
        <p className="mt-1 text-[11px] opacity-90">{healthDetail}</p>

        <div className="mt-2.5 grid grid-cols-3 gap-1.5 text-[11px]">
          <div className="rounded-md bg-background/40 px-2 py-1.5">
            <div className="text-[10px] opacity-75">Frontend</div>
            <div className="font-mono font-semibold">{pendingRequests.length} waiting</div>
          </div>
          <div className="rounded-md bg-background/40 px-2 py-1.5">
            <div className="text-[10px] opacity-75">Backend</div>
            <div className="font-mono font-semibold">{activeRequests.length} active</div>
          </div>
          <div className="rounded-md bg-background/40 px-2 py-1.5">
            <div className="text-[10px] opacity-75">API Ping</div>
            <div className="font-mono font-semibold">
              {lastPollMs !== null ? `${lastPollMs} ms` : '—'}
            </div>
          </div>
        </div>
      </div>

      {pendingRequests.length > 0 ? (
        <div className="space-y-2">
          <div className="text-[11px] font-medium text-muted-foreground">
            Frontend In-Flight Locks
          </div>
          {pendingRequests.map((req) => {
            const waitedMs = Math.max(0, now - req.startedAt)
            return (
              <div
                key={req.id}
                className="flex items-center justify-between gap-2 rounded-lg border border-border/70 bg-secondary/35 px-3 py-2 text-xs"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-foreground">#{req.channelName}</span>
                    <span className={`font-mono text-[11px] ${durationTone(waitedMs)}`}>
                      {formatDuration(waitedMs)}
                    </span>
                  </div>
                  <div className="truncate text-[11px] text-muted-foreground">
                    {req.messagePreview}
                  </div>
                </div>
                <Button
                  size="xs"
                  variant="destructive"
                  onClick={() => onCancelPending(req.channelId)}
                  title="Abort frontend request and unlock composer"
                >
                  Cancel
                </Button>
              </div>
            )
          })}
        </div>
      ) : null}

      {activeRequests.length > 0 ? (
        <div className="space-y-2">
          <div className="text-[11px] font-medium text-muted-foreground">
            Active Backend Pipeline
          </div>
          {activeRequests.map((req) => {
            const liveMs = getLiveElapsedMs(req)
            return (
              <div
                key={req.request_id}
                className="space-y-2 rounded-lg border border-amber-400/35 bg-card/80 p-3 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-medium text-foreground">
                    #{req.channel_name} · {req.username}
                  </span>
                  <Badge
                    variant="secondary"
                    className={`font-mono text-[11px] ${
                      req.stalled
                        ? 'bg-rose-500/20 text-rose-200 ring-1 ring-rose-400/40'
                        : 'bg-amber-500/15 text-amber-200 ring-1 ring-amber-400/30'
                    }`}
                  >
                    <Clock className="mr-1 size-3" />
                    {formatDuration(liveMs)}
                  </Badge>
                </div>

                <div className="truncate text-[11px] text-muted-foreground">
                  “{req.message_preview}”
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="rounded bg-secondary px-1.5 py-0.5 font-mono text-[11px] text-foreground">
                    stage: {req.current_stage}
                  </span>
                  {req.active_engine ? (
                    <span className="inline-flex items-center gap-1 rounded bg-sky-500/15 px-1.5 py-0.5 font-mono text-[11px] text-sky-200 ring-1 ring-sky-400/30">
                      <Cpu className="size-3" />
                      gemma-{req.active_engine.key} ({req.active_engine.model}) ·{' '}
                      {formatDuration(req.active_engine.elapsed_ms)}
                    </span>
                  ) : null}
                </div>

                {req.steps.length > 0 ? (
                  <div className="space-y-1 border-t border-border/60 pt-2">
                    {req.steps.map((step, idx) => (
                      <div
                        key={`${req.request_id}-${idx}`}
                        className="flex items-center justify-between gap-2 text-[11px]"
                      >
                        <div className="flex min-w-0 items-center gap-1.5">
                          {step.status === 'running' ? (
                            <Loader2 className="size-3 shrink-0 animate-spin text-amber-400" />
                          ) : step.status === 'error' ? (
                            <XCircle className="size-3 shrink-0 text-rose-400" />
                          ) : (
                            <CheckCircle2 className="size-3 shrink-0 text-emerald-400" />
                          )}
                          <span className="truncate font-mono text-foreground/90">
                            {formatStepLabel(step)}
                          </span>
                          {step.detail ? (
                            <span className="truncate text-[10px] text-muted-foreground">
                              {step.detail}
                            </span>
                          ) : null}
                        </div>
                        <span
                          className={`shrink-0 font-mono ${durationTone(step.duration_ms)}`}
                        >
                          {formatDuration(step.duration_ms)}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : null}
              </div>
            )
          })}
        </div>
      ) : null}

      {recentRequests.length > 0 ? (
        <div className="space-y-1.5">
          <div className="text-[11px] font-medium text-muted-foreground">
            Recent Traces ({recentRequests.length})
          </div>
          <div className="space-y-1.5">
            {recentRequests.slice(0, 6).map((req) => (
              <div
                key={req.request_id}
                className="space-y-1.5 rounded-lg border border-border/60 bg-secondary/25 px-3 py-2 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-1.5">
                    {req.status === 'error' ? (
                      <XCircle className="size-3 shrink-0 text-rose-400" />
                    ) : (
                      <CheckCircle2 className="size-3 shrink-0 text-emerald-400" />
                    )}
                    <span className="truncate text-[11px] font-medium text-foreground">
                      {req.message_preview}
                    </span>
                  </div>
                  <span
                    className={`shrink-0 font-mono text-[11px] font-medium ${durationTone(req.total_ms)}`}
                  >
                    {formatDuration(req.total_ms)}
                  </span>
                </div>

                {req.steps.length > 0 ? (
                  <div className="flex flex-wrap gap-1">
                    {req.steps.map((step, idx) => (
                      <span
                        key={`${req.request_id}-s-${idx}`}
                        className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
                          step.duration_ms >= 20000
                            ? 'bg-rose-500/15 text-rose-200'
                            : step.duration_ms >= 8000
                              ? 'bg-amber-500/15 text-amber-200'
                              : 'bg-background/50 text-muted-foreground'
                        }`}
                      >
                        {formatStepLabel(step)} {formatDuration(step.duration_ms)}
                      </span>
                    ))}
                  </div>
                ) : null}

                {req.error ? (
                  <div className="text-[11px] text-rose-300">{req.error}</div>
                ) : null}
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  )
}
