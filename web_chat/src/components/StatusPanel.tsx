import {
  Activity,
  Cpu,
  Database,
  Loader2,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Users,
} from 'lucide-react'

import { ThinkingMonitor } from '@/components/ThinkingMonitor'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Separator } from '@/components/ui/separator'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import type { AgentStatus, ClientPendingRequest } from '@/types/chat'

interface StatusPanelProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  status: AgentStatus | null
  loading: boolean
  error: string | null
  lastPollMs: number | null
  pendingRequests: ClientPendingRequest[]
  resettingRoleplay: boolean
  onRefresh: () => void
  onResetRoleplay: () => void
  onCancelPending: (channelId: string) => void
  onClearThinking: () => void
}

export function StatusPanel({
  open,
  onOpenChange,
  status,
  loading,
  error,
  lastPollMs,
  pendingRequests,
  resettingRoleplay,
  onRefresh,
  onResetRoleplay,
  onCancelPending,
  onClearThinking,
}: StatusPanelProps) {
  const rp = status?.roleplay
  const busyEngines = status?.thinking?.busy_engines ?? {}

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="w-full sm:max-w-md">
        <SheetHeader className="border-b border-border pb-4">
          <div className="flex items-center justify-between pr-8">
            <SheetTitle className="flex items-center gap-2">
              <Activity className="size-4 text-amber-400" />
              Elsie Diagnostics
            </SheetTitle>
            <Button size="sm" variant="outline" onClick={onRefresh} disabled={loading}>
              <RefreshCw className={`mr-1.5 size-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </Button>
          </div>
          <SheetDescription>
            Live thinking monitor, frontend gridlock detection, FastAPI health, PostgreSQL archive,
            and local Gemma engines.
          </SheetDescription>
        </SheetHeader>

        <ScrollArea className="flex-1 px-4 pb-6">
          <div className="space-y-5 pt-2">
            <ThinkingMonitor
              thinking={status?.thinking}
              pendingRequests={pendingRequests}
              statusError={error}
              lastPollMs={lastPollMs}
              onCancelPending={onCancelPending}
              onClearHistory={onClearThinking}
            />

            <Separator />

            <section className="space-y-2.5">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Core Services
              </h3>

              <div className="grid gap-2">
                <div className="flex items-center justify-between rounded-lg border border-border/70 bg-secondary/40 px-3 py-2.5">
                  <div className="flex items-center gap-2.5">
                    <Sparkles className="size-4 text-amber-400" />
                    <div>
                      <div className="text-sm font-medium">AI Agent API</div>
                      <div className="text-xs text-muted-foreground">FastAPI backend</div>
                    </div>
                  </div>
                  <Badge
                    variant={error ? 'destructive' : 'secondary'}
                    className={
                      error
                        ? undefined
                        : 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30'
                    }
                  >
                    {error ? 'Offline' : 'Connected'}
                  </Badge>
                </div>

                <div className="flex items-center justify-between rounded-lg border border-border/70 bg-secondary/40 px-3 py-2.5">
                  <div className="flex items-center gap-2.5">
                    <Database className="size-4 text-sky-400" />
                    <div>
                      <div className="text-sm font-medium">Elsiebrain DB</div>
                      <div className="text-xs text-muted-foreground">PostgreSQL fleet archive</div>
                    </div>
                  </div>
                  <Badge
                    variant={
                      status?.database === 'healthy'
                        ? 'secondary'
                        : error
                          ? 'outline'
                          : 'destructive'
                    }
                    className={
                      status?.database === 'healthy'
                        ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30'
                        : undefined
                    }
                  >
                    {status ? status.database : 'Unknown'}
                  </Badge>
                </div>
              </div>

              {error ? (
                <p className="rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-xs text-destructive">
                  {error}. Start <code className="font-mono">ai_agent</code> on port 8000 to connect
                  locally.
                </p>
              ) : null}
            </section>

            <Separator />

            <section className="space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  Local Gemma Engines
                </h3>
                {status ? (
                  <span className="text-xs text-muted-foreground">
                    {status.engines.filter((e) => e.online).length}/{status.engines.length} online
                  </span>
                ) : null}
              </div>

              {status?.engines.length ? (
                <div className="grid gap-2">
                  {status.engines.map((engine) => {
                    const busy = busyEngines[engine.key]
                    return (
                      <div
                        key={engine.key}
                        className={`flex items-center justify-between rounded-lg border px-3 py-2 ${
                          busy
                            ? 'border-amber-400/45 bg-amber-500/10'
                            : 'border-border/70 bg-secondary/30'
                        }`}
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 text-sm font-medium">
                            <Cpu className="size-3.5 text-muted-foreground" />
                            <span>{engine.label}</span>
                            <span className="font-mono text-xs text-muted-foreground">
                              {engine.model}
                            </span>
                          </div>
                          <div className="truncate font-mono text-[11px] text-muted-foreground">
                            {engine.url}
                          </div>
                        </div>
                        {busy ? (
                          <span className="ml-2 inline-flex shrink-0 items-center gap-1.5 rounded-full bg-amber-500/20 px-2 py-0.5 font-mono text-[11px] font-medium text-amber-200 ring-1 ring-amber-400/40">
                            <Loader2 className="size-3 animate-spin" />
                            {(busy.elapsed_ms / 1000).toFixed(1)}s
                          </span>
                        ) : (
                          <span
                            className={`ml-2 inline-flex shrink-0 items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                              engine.online
                                ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30'
                                : 'bg-zinc-500/15 text-zinc-400 ring-1 ring-zinc-500/30'
                            }`}
                          >
                            <span
                              className={`size-1.5 rounded-full ${
                                engine.online ? 'bg-emerald-400' : 'bg-zinc-500'
                              }`}
                            />
                            {engine.online ? 'Online' : 'Offline'}
                          </span>
                        )}
                      </div>
                    )
                  })}
                </div>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Connect to <code className="font-mono">ai_agent</code> to inspect the six local
                  Ollama Gemma containers.
                </p>
              )}
            </section>

            <Separator />

            <section className="space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  Roleplay Session State
                </h3>
                {rp?.is_roleplaying ? (
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={onResetRoleplay}
                    disabled={resettingRoleplay}
                  >
                    <RotateCcw className="mr-1.5 size-3.5" />
                    {resettingRoleplay ? 'Resetting...' : 'End Session'}
                  </Button>
                ) : null}
              </div>

              {rp?.is_roleplaying ? (
                <div className="space-y-2 rounded-lg border border-amber-400/30 bg-amber-500/10 p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground">Locked channel</span>
                    <span className="font-mono font-medium text-amber-200">
                      #{rp.channel_name || rp.channel_id || 'unknown'}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground">Session mode</span>
                    <span className="font-medium text-foreground">
                      {rp.dgm_session ? 'DGM Scene' : 'Roleplay'}{' '}
                      {rp.listening_mode ? '(Listening)' : '(Active)'}
                    </span>
                  </div>
                  <div className="flex items-start justify-between gap-2">
                    <span className="flex items-center gap-1 text-muted-foreground">
                      <Users className="size-3" /> Participants
                    </span>
                    <span className="text-right text-foreground">
                      {rp.participants.length > 0 ? rp.participants.join(', ') : 'None yet'}
                    </span>
                  </div>
                  {rp.scene_context?.location ? (
                    <div className="flex items-center justify-between">
                      <span className="text-muted-foreground">Location</span>
                      <span className="text-foreground">{rp.scene_context.location}</span>
                    </div>
                  ) : null}
                </div>
              ) : (
                <p className="rounded-lg border border-border/70 bg-secondary/30 p-3 text-xs text-muted-foreground">
                  No active roleplay session. Send a <code className="font-mono">[DGM]</code> scene
                  post in a channel to start one.
                </p>
              )}
            </section>
          </div>
        </ScrollArea>
      </SheetContent>
    </Sheet>
  )
}
