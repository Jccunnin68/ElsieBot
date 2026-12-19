import { useEffect, useRef } from 'react'
import {
  AlertTriangle,
  Clapperboard,
  Ear,
  Loader2,
  Sparkles,
  User,
} from 'lucide-react'

import { Button } from '@/components/ui/button'
import { formatMessageText } from '@/lib/formatMessage'
import type {
  ActiveThinkingRequest,
  Channel,
  ChatMessage,
  ComposerMode,
} from '@/types/chat'

interface StarterPrompt {
  label: string
  text: string
  mode: ComposerMode
}

function getStarterPrompts(channel: Channel): StarterPrompt[] {
  if (channel.type === 'GUILD_PUBLIC_THREAD') {
    return [
      {
        label: 'Start a DGM lounge scene',
        text: "The doors to Dizzy Lizzy's slide open as evening settles over the USS Stardancer. Soft amber light glows along the bar.",
        mode: 'dgm',
      },
      {
        label: 'Walk up to the bar in-character',
        text: '*walks up to the bar and slides onto a stool* "Long shift on the bridge, Elsie. Pour me a synthehol?"',
        mode: 'character',
      },
      {
        label: 'Ask Elsie about a drink',
        text: 'Elsie, what is a Dizzy Lizzy?',
        mode: 'normal',
      },
    ]
  }

  if (channel.type === 'DM') {
    return [
      {
        label: 'Say hello to Elsie',
        text: 'Hey Elsie, how are things running behind the bar today?',
        mode: 'normal',
      },
      {
        label: 'Order a Romulan Ale',
        text: 'Could I get a Romulan Ale? Quiet evening tonight.',
        mode: 'normal',
      },
      {
        label: 'Ask for the drink menu',
        text: 'What drinks can you make?',
        mode: 'normal',
      },
    ]
  }

  return [
    {
      label: 'Ask about the USS Stardancer',
      text: 'Tell me about the USS Stardancer.',
      mode: 'normal',
    },
    {
      label: 'Check latest mission logs',
      text: 'What can you tell me about the latest mission logs?',
      mode: 'normal',
    },
    {
      label: 'Greet Elsie',
      text: 'Hello Elsie! Good to have you online locally.',
      mode: 'normal',
    },
  ]
}

function formatClock(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
  } catch {
    return ''
  }
}

interface MessageListProps {
  channel: Channel
  messages: ChatMessage[]
  isSending: boolean
  activeThinking?: ActiveThinkingRequest
  onOpenDiagnostics: () => void
  onSelectStarter: (text: string, mode: ComposerMode) => void
}

export function MessageList({
  channel,
  messages,
  isSending,
  activeThinking,
  onOpenDiagnostics,
  onSelectStarter,
}: MessageListProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, isSending, channel.id])

  if (messages.length === 0 && !isSending) {
    const starters = getStarterPrompts(channel)
    return (
      <div className="flex flex-1 flex-col items-center justify-center px-6 py-10">
        <div className="w-full max-w-xl space-y-6 text-center">
          <div className="mx-auto flex size-12 items-center justify-center rounded-2xl bg-amber-500/15 text-amber-400 ring-1 ring-amber-400/30">
            <Sparkles className="size-6" />
          </div>
          <div className="space-y-1.5">
            <h2 className="text-lg font-semibold tracking-tight text-foreground">
              {channel.type === 'DM' ? 'Direct Line to Elsie' : `#${channel.name}`}
            </h2>
            <p className="text-sm text-muted-foreground">{channel.description}</p>
          </div>

          <div className="grid gap-2 text-left">
            {starters.map((prompt) => (
              <Button
                key={prompt.label}
                variant="outline"
                className="h-auto flex-col items-start gap-1 whitespace-normal rounded-xl border-border/70 bg-card/60 px-4 py-3 text-left hover:border-amber-400/40 hover:bg-card"
                onClick={() => onSelectStarter(prompt.text, prompt.mode)}
              >
                <span className="text-xs font-semibold text-amber-300">{prompt.label}</span>
                <span className="text-xs font-normal text-muted-foreground">{prompt.text}</span>
              </Button>
            ))}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="flex-1 overflow-y-auto px-4 py-5 sm:px-6">
      <div className="mx-auto flex max-w-3xl flex-col gap-4">
        {messages.map((msg) => {
          if (msg.kind === 'silent') {
            return (
              <div
                key={msg.id}
                className="mx-auto flex items-center gap-2 rounded-full border border-border/70 bg-secondary/40 px-3.5 py-1.5 text-xs text-muted-foreground"
              >
                <Ear className="size-3.5 text-sky-400" />
                <span>{msg.content}</span>
                <span className="text-[10px] opacity-60">{formatClock(msg.timestamp)}</span>
              </div>
            )
          }

          if (msg.kind === 'error') {
            return (
              <div
                key={msg.id}
                className="flex items-start gap-2.5 rounded-xl border border-destructive/40 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive"
              >
                <AlertTriangle className="mt-0.5 size-4 shrink-0" />
                <div className="min-w-0 flex-1 space-y-0.5">
                  <div className="flex items-center justify-between gap-2 text-xs font-semibold">
                    <span>{msg.author}</span>
                    <span className="font-normal opacity-75">{formatClock(msg.timestamp)}</span>
                  </div>
                  <p className="text-xs leading-relaxed">{msg.content}</p>
                </div>
              </div>
            )
          }

          if (msg.kind === 'dgm') {
            return (
              <div
                key={msg.id}
                className="rounded-xl border border-sky-400/30 bg-sky-500/10 px-4 py-3 text-sm"
              >
                <div className="mb-1.5 flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-sky-300">
                    <Clapperboard className="size-3.5" />
                    {msg.author}
                  </span>
                  <span className="text-[11px] text-muted-foreground">
                    {formatClock(msg.timestamp)}
                  </span>
                </div>
                <div className="leading-relaxed text-foreground/95">
                  {formatMessageText(msg.content)}
                </div>
              </div>
            )
          }

          const isAssistant = msg.kind === 'assistant'

          return (
            <div
              key={msg.id}
              className={`flex items-start gap-3 ${isAssistant ? '' : 'flex-row-reverse'}`}
            >
              <div
                className={`mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-xl ring-1 ${
                  isAssistant
                    ? 'bg-amber-500/15 text-amber-400 ring-amber-400/30'
                    : 'bg-secondary text-foreground/80 ring-border'
                }`}
              >
                {isAssistant ? <Sparkles className="size-4" /> : <User className="size-4" />}
              </div>

              <div
                className={`min-w-0 max-w-[85%] rounded-2xl px-4 py-3 text-sm shadow-xs ${
                  isAssistant
                    ? 'rounded-tl-sm border border-border/80 bg-card text-card-foreground'
                    : 'rounded-tr-sm border border-amber-400/20 bg-amber-500/10 text-foreground'
                }`}
              >
                <div className="mb-1 flex items-center justify-between gap-4">
                  <span
                    className={`text-xs font-semibold ${
                      isAssistant ? 'text-amber-300' : 'text-foreground/90'
                    }`}
                  >
                    {msg.author}
                  </span>
                  <span className="text-[11px] text-muted-foreground">
                    {formatClock(msg.timestamp)}
                  </span>
                </div>
                <div className="break-words leading-relaxed">
                  {formatMessageText(msg.content)}
                </div>
              </div>
            </div>
          )
        })}

        {isSending ? (
          <div className="flex items-start gap-3">
            <div className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-xl bg-amber-500/15 text-amber-400 ring-1 ring-amber-400/30">
              <Sparkles className="size-4" />
            </div>
            <button
              type="button"
              onClick={onOpenDiagnostics}
              className="inline-flex items-center gap-2 rounded-2xl rounded-tl-sm border border-border/80 bg-card px-4 py-3 text-left text-xs text-muted-foreground transition-colors hover:border-amber-400/40 hover:text-foreground"
              title="Open Thinking Monitor in Diagnostics"
            >
              <Loader2 className="size-3.5 animate-spin text-amber-400" />
              <span>
                {activeThinking?.active_engine
                  ? `Elsie is thinking · gemma-${activeThinking.active_engine.key} (${(activeThinking.elapsed_ms / 1000).toFixed(1)}s)`
                  : activeThinking
                    ? `Elsie is thinking · ${activeThinking.current_stage.replace(/_/g, ' ')} (${(activeThinking.elapsed_ms / 1000).toFixed(1)}s)`
                    : 'Elsie is thinking...'}
              </span>
              <span className="text-[10px] text-amber-300/80 underline-offset-2 hover:underline">
                Monitor
              </span>
            </button>
          </div>
        ) : null}

        <div ref={bottomRef} />
      </div>
    </div>
  )
}
