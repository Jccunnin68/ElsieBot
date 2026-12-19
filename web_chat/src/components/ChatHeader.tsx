import {
  Activity,
  Eraser,
  Hash,
  Menu,
  MessageCircle,
  RotateCcw,
  VenetianMask,
} from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import type { Channel, RoleplayState } from '@/types/chat'

interface ChatHeaderProps {
  channel: Channel
  messageCount: number
  roleplay?: RoleplayState
  isThinking: boolean
  isStalled: boolean
  resettingRoleplay: boolean
  onOpenMobileNav: () => void
  onOpenStatus: () => void
  onClearMessages: () => void
  onResetRoleplay: () => void
}

export function ChatHeader({
  channel,
  messageCount,
  roleplay,
  isThinking,
  isStalled,
  resettingRoleplay,
  onOpenMobileNav,
  onOpenStatus,
  onClearMessages,
  onResetRoleplay,
}: ChatHeaderProps) {
  const isRpHere = roleplay?.is_roleplaying && roleplay.channel_id === channel.id
  const isRpElsewhere = roleplay?.is_roleplaying && roleplay.channel_id !== channel.id

  return (
    <header className="flex shrink-0 items-center justify-between gap-3 border-b border-border bg-background/90 px-4 py-3 backdrop-blur-sm">
      <div className="flex min-w-0 items-center gap-2.5">
        <Button
          size="icon-sm"
          variant="ghost"
          className="md:hidden"
          onClick={onOpenMobileNav}
          aria-label="Open channels menu"
        >
          <Menu className="size-4" />
        </Button>

        <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-secondary text-muted-foreground">
          {channel.type === 'DM' ? (
            <MessageCircle className="size-4 text-sky-400" />
          ) : channel.type === 'GUILD_PUBLIC_THREAD' ? (
            <VenetianMask className="size-4 text-amber-400" />
          ) : (
            <Hash className="size-4" />
          )}
        </div>

        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h1 className="truncate text-sm font-semibold text-foreground">{channel.name}</h1>
            <Badge variant="outline" className="hidden text-[10px] sm:inline-flex">
              {channel.type === 'GUILD_PUBLIC_THREAD'
                ? 'RP Thread'
                : channel.type === 'DM'
                  ? 'DM'
                  : 'General'}
            </Badge>
          </div>
          <p className="truncate text-xs text-muted-foreground">{channel.description}</p>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2">
        {isRpHere ? (
          <div className="hidden items-center gap-1.5 rounded-full border border-amber-400/35 bg-amber-500/10 px-2.5 py-1 text-xs text-amber-200 sm:flex">
            <span className="size-1.5 rounded-full bg-amber-400" />
            <span>
              {roleplay?.dgm_session ? 'DGM Scene' : 'Roleplay Active'}
              {roleplay?.listening_mode ? ' · Listening' : ''}
            </span>
            <button
              type="button"
              onClick={onResetRoleplay}
              disabled={resettingRoleplay}
              className="ml-1 inline-flex items-center text-amber-300/80 transition-colors hover:text-amber-100"
              title="End roleplay session"
            >
              <RotateCcw className="size-3" />
            </button>
          </div>
        ) : isRpElsewhere ? (
          <Badge variant="secondary" className="hidden text-[11px] text-amber-300 sm:inline-flex">
            Elsie busy in #{roleplay?.channel_name || 'another channel'}
          </Badge>
        ) : null}

        {messageCount > 0 ? (
          <Button
            size="sm"
            variant="ghost"
            onClick={onClearMessages}
            title="Clear transcript in this channel"
          >
            <Eraser className="size-3.5 sm:mr-1.5" />
            <span className="hidden sm:inline">Clear</span>
          </Button>
        ) : null}

        <Button
          size="sm"
          variant="outline"
          onClick={onOpenStatus}
          className={
            isStalled
              ? 'border-rose-400/50 bg-rose-500/10 text-rose-200 hover:bg-rose-500/20'
              : isThinking
                ? 'border-amber-400/50 bg-amber-500/10 text-amber-200 hover:bg-amber-500/20'
                : undefined
          }
        >
          <Activity
            className={`size-3.5 sm:mr-1.5 ${
              isStalled
                ? 'animate-pulse text-rose-400'
                : isThinking
                  ? 'animate-pulse text-amber-400'
                  : 'text-sky-400'
            }`}
          />
          <span className="hidden sm:inline">
            {isStalled ? 'Stalled' : isThinking ? 'Thinking...' : 'Diagnostics'}
          </span>
        </Button>
      </div>
    </header>
  )
}
