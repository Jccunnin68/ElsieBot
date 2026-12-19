import {
  Activity,
  GlassWater,
  Hash,
  MessageCircle,
  Plus,
  Sparkles,
  Trash2,
  User,
  VenetianMask,
} from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Separator } from '@/components/ui/separator'
import type { Channel, ChatMessage, UserProfile } from '@/types/chat'

interface SidebarProps {
  channels: Channel[]
  activeChannelId: string
  messagesByChannel: Record<string, ChatMessage[]>
  profile: UserProfile
  online: boolean
  onlineEngines: number
  totalEngines: number
  roleplayChannelId: string | null
  onSelectChannel: (id: string) => void
  onOpenNewChannel: () => void
  onDeleteChannel: (id: string) => void
  onUpdateProfile: (patch: Partial<UserProfile>) => void
  onOpenMenu: () => void
  onOpenStatus: () => void
}

function ChannelIcon({ type }: { type: Channel['type'] }) {
  if (type === 'DM') return <MessageCircle className="size-4 shrink-0 text-sky-400" />
  if (type === 'GUILD_PUBLIC_THREAD') {
    return <VenetianMask className="size-4 shrink-0 text-amber-400" />
  }
  return <Hash className="size-4 shrink-0 text-muted-foreground" />
}

export function Sidebar({
  channels,
  activeChannelId,
  messagesByChannel,
  profile,
  online,
  onlineEngines,
  totalEngines,
  roleplayChannelId,
  onSelectChannel,
  onOpenNewChannel,
  onDeleteChannel,
  onUpdateProfile,
  onOpenMenu,
  onOpenStatus,
}: SidebarProps) {
  return (
    <aside className="flex h-full w-full flex-col bg-sidebar text-sidebar-foreground">
      <div className="flex items-center justify-between px-4 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex size-9 items-center justify-center rounded-xl bg-amber-500/15 text-amber-400 ring-1 ring-amber-400/30">
            <Sparkles className="size-4" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-foreground">Elsie</div>
            <div className="text-[11px] text-muted-foreground">Local Chat Console</div>
          </div>
        </div>
        <span
          title={online ? 'Connected to ai_agent' : 'ai_agent offline'}
          className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium ${
            online
              ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30'
              : 'bg-rose-500/15 text-rose-300 ring-1 ring-rose-500/30'
          }`}
        >
          <span className={`size-1.5 rounded-full ${online ? 'bg-emerald-400' : 'bg-rose-400'}`} />
          {online ? 'Live' : 'Offline'}
        </span>
      </div>

      <Separator className="bg-sidebar-border" />

      <div className="flex items-center justify-between px-4 pt-3 pb-1.5">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
          Channels
        </span>
        <Button
          size="icon-xs"
          variant="ghost"
          onClick={onOpenNewChannel}
          aria-label="Create local channel"
          title="Create local channel"
        >
          <Plus className="size-3.5" />
        </Button>
      </div>

      <ScrollArea className="flex-1 px-2.5">
        <div className="space-y-1 pb-3">
          {channels.map((channel) => {
            const isActive = channel.id === activeChannelId
            const count = messagesByChannel[channel.id]?.length ?? 0
            const isRpLocked = roleplayChannelId === channel.id

            return (
              <div
                key={channel.id}
                className={`group flex items-center gap-1 rounded-lg transition-colors ${
                  isActive
                    ? 'bg-sidebar-accent text-sidebar-accent-foreground ring-1 ring-amber-400/25'
                    : 'hover:bg-sidebar-accent/60'
                }`}
              >
                <button
                  type="button"
                  onClick={() => onSelectChannel(channel.id)}
                  className="flex min-w-0 flex-1 items-center gap-2.5 px-2.5 py-2 text-left"
                >
                  <ChannelIcon type={channel.type} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate text-sm font-medium">{channel.name}</span>
                      {isRpLocked ? (
                        <span className="size-1.5 shrink-0 rounded-full bg-amber-400" title="Active RP session" />
                      ) : null}
                    </div>
                    <div className="truncate text-[11px] text-muted-foreground">
                      {channel.type === 'GUILD_PUBLIC_THREAD'
                        ? 'Roleplay thread'
                        : channel.type === 'DM'
                          ? 'Direct message'
                          : 'General channel'}
                      {count > 0 ? ` · ${count}` : ''}
                    </div>
                  </div>
                </button>

                {channels.length > 1 ? (
                  <Button
                    size="icon-xs"
                    variant="ghost"
                    className="mr-1 opacity-0 transition-opacity group-hover:opacity-100 hover:text-destructive"
                    onClick={() => onDeleteChannel(channel.id)}
                    aria-label={`Delete ${channel.name}`}
                    title="Delete channel"
                  >
                    <Trash2 className="size-3" />
                  </Button>
                ) : null}
              </div>
            )
          })}
        </div>
      </ScrollArea>

      <Separator className="bg-sidebar-border" />

      <div className="space-y-2.5 p-3.5">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
          <User className="size-3" />
          Speaker Identity
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div className="space-y-1">
            <Label htmlFor="profile-username" className="text-[11px] text-muted-foreground">
              User
            </Label>
            <Input
              id="profile-username"
              value={profile.username}
              onChange={(e) => onUpdateProfile({ username: e.target.value })}
              placeholder="Crewmember"
              className="h-7 bg-background/60 text-xs"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="profile-character" className="text-[11px] text-muted-foreground">
              RP Character
            </Label>
            <Input
              id="profile-character"
              value={profile.characterName}
              onChange={(e) => onUpdateProfile({ characterName: e.target.value })}
              placeholder="Tavi"
              className="h-7 bg-background/60 text-xs"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 pt-1">
          <Button size="sm" variant="secondary" className="justify-start text-xs" onClick={onOpenMenu}>
            <GlassWater className="mr-1.5 size-3.5 text-amber-400" />
            Bar Menu
          </Button>
          <Button size="sm" variant="secondary" className="justify-start text-xs" onClick={onOpenStatus}>
            <Activity className="mr-1.5 size-3.5 text-sky-400" />
            {totalEngines > 0 ? `${onlineEngines}/${totalEngines} Gemma` : 'Status'}
          </Button>
        </div>
      </div>
    </aside>
  )
}
