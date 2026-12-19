import { useState, type FormEvent, type KeyboardEvent } from 'react'
import {
  Clapperboard,
  GlassWater,
  SendHorizontal,
  Square,
  User,
  VenetianMask,
} from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import type { Channel, ComposerMode, UserProfile } from '@/types/chat'

interface ChatComposerProps {
  channel: Channel
  profile: UserProfile
  mode: ComposerMode
  isSending: boolean
  isRoleplayActiveHere: boolean
  onModeChange: (mode: ComposerMode) => void
  onSend: (text: string, mode: ComposerMode) => void
  onOpenMenu: () => void
}

const MODES: { id: ComposerMode; label: string; hint: string }[] = [
  { id: 'normal', label: 'Normal', hint: 'Send directly as chat or Q&A' },
  { id: 'character', label: 'In-Character', hint: 'Auto-prefix with [Character Name]' },
  { id: 'dgm', label: 'DGM Scene', hint: 'Auto-prefix with [DGM] to direct a scene' },
  { id: 'dgm_elsie', label: 'DGM -> Elsie', hint: 'Auto-prefix with [DGM][Elsie]' },
]

export function ChatComposer({
  channel,
  profile,
  mode,
  isSending,
  isRoleplayActiveHere,
  onModeChange,
  onSend,
  onOpenMenu,
}: ChatComposerProps) {
  const [draft, setDraft] = useState('')

  const submit = () => {
    const trimmed = draft.trim()
    if (!trimmed || isSending) return
    onSend(trimmed, mode)
    setDraft('')
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    submit()
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submit()
    }
  }

  const activeCharacter = profile.characterName.trim() || profile.username.trim() || 'Crewmember'
  const isDm = channel.type === 'DM'

  const placeholder =
    mode === 'dgm'
      ? 'Describe the scene ([DGM] prefix added automatically)...'
      : mode === 'dgm_elsie'
        ? 'Direct Elsie in-scene ([DGM][Elsie] prefix added automatically)...'
        : mode === 'character'
          ? `Speak or emote as [${activeCharacter}]...`
          : `Message Elsie in ${isDm ? 'Direct Message' : `#${channel.name}`}...`

  return (
    <div className="shrink-0 border-t border-border bg-background/90 px-4 py-3 backdrop-blur-sm sm:px-6">
      <form onSubmit={handleSubmit} className="mx-auto max-w-3xl space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1">
            {MODES.map((m) => {
              const disabled = isDm && (m.id === 'dgm' || m.id === 'dgm_elsie')
              const active = mode === m.id
              return (
                <Button
                  key={m.id}
                  type="button"
                  size="xs"
                  variant={active ? 'default' : 'ghost'}
                  disabled={disabled}
                  title={disabled ? 'DGM posts are blocked in DMs' : m.hint}
                  onClick={() => onModeChange(m.id)}
                >
                  {m.id === 'normal' ? (
                    <User className="mr-1 size-3" />
                  ) : m.id === 'character' ? (
                    <VenetianMask className="mr-1 size-3" />
                  ) : (
                    <Clapperboard className="mr-1 size-3" />
                  )}
                  {m.id === 'character' ? `[${activeCharacter}]` : m.label}
                </Button>
              )
            })}
          </div>

          <div className="flex items-center gap-1">
            {isRoleplayActiveHere && !isDm ? (
              <Button
                type="button"
                size="xs"
                variant="outline"
                disabled={isSending}
                onClick={() => onSend('[DGM][END]', 'normal')}
                title="Send [DGM][END] to close the active scene"
              >
                <Square className="mr-1 size-2.5 fill-current text-rose-400" />
                End Scene
              </Button>
            ) : null}

            <Button
              type="button"
              size="xs"
              variant="ghost"
              onClick={onOpenMenu}
              title="Browse Elsie's galactic drink menu"
            >
              <GlassWater className="mr-1 size-3 text-amber-400" />
              Drinks
            </Button>
          </div>
        </div>

        <div className="flex items-end gap-2 rounded-2xl border border-input bg-card/80 p-2 focus-within:border-amber-400/50 focus-within:ring-2 focus-within:ring-amber-400/20">
          <Textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            rows={1}
            className="min-h-10 max-h-36 flex-1 resize-none border-0 bg-transparent px-2 py-2 text-sm shadow-none focus-visible:ring-0"
          />
          <Button
            type="submit"
            size="icon"
            disabled={!draft.trim() || isSending}
            aria-label="Send message"
            className="shrink-0 rounded-xl"
          >
            <SendHorizontal className="size-4" />
          </Button>
        </div>

        <div className="flex items-center justify-between px-1 text-[11px] text-muted-foreground">
          <span>Enter to send · Shift+Enter for newline · Use *asterisks* for emotes</span>
          <span className="hidden sm:inline">Local frontend · no Discord required</span>
        </div>
      </form>
    </div>
  )
}
