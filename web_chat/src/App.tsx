import { useCallback, useRef, useState } from 'react'

import { ChatComposer } from '@/components/ChatComposer'
import { ChatHeader } from '@/components/ChatHeader'
import { DrinkMenuDialog } from '@/components/DrinkMenuDialog'
import { MessageList } from '@/components/MessageList'
import { NewChannelDialog } from '@/components/NewChannelDialog'
import { Sidebar } from '@/components/Sidebar'
import { StatusPanel } from '@/components/StatusPanel'
import { Sheet, SheetContent } from '@/components/ui/sheet'
import { useChatChannels } from '@/hooks/useChatChannels'
import { useElsieStatus } from '@/hooks/useElsieStatus'
import type { ComposerMode } from '@/types/chat'

export function App() {
  const [composerMode, setComposerMode] = useState<ComposerMode>('normal')
  const [newChannelOpen, setNewChannelOpen] = useState(false)
  const [drinkMenuOpen, setDrinkMenuOpen] = useState(false)
  const [statusOpen, setStatusOpen] = useState(false)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)

  const refreshStatusRef = useRef<() => Promise<void>>(async () => {})

  const handleAfterSend = useCallback(() => {
    void refreshStatusRef.current()
  }, [])

  const {
    channels,
    activeChannel,
    activeMessages,
    messagesByChannel,
    profile,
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
  } = useChatChannels(handleAfterSend)

  const {
    status,
    loading: statusLoading,
    error: statusError,
    lastPollMs,
    online,
    onlineEngines,
    totalEngines,
    resettingRoleplay,
    refresh: refreshStatus,
    resetRoleplay,
    clearThinking,
  } = useElsieStatus(statusOpen || isAnySending)

  refreshStatusRef.current = refreshStatus

  // Fall back to normal mode when viewing a DM channel where DGM posts are blocked
  const effectiveComposerMode: ComposerMode =
    activeChannel.type === 'DM' && (composerMode === 'dgm' || composerMode === 'dgm_elsie')
      ? 'normal'
      : composerMode

  const roleplay = status?.roleplay
  const roleplayChannelId = roleplay?.is_roleplaying ? roleplay.channel_id : null
  const isRoleplayActiveHere = Boolean(
    roleplay?.is_roleplaying && roleplay.channel_id === activeChannel.id
  )

  const activeRequests = status?.thinking?.active_requests ?? []
  const activeChannelThinking = activeRequests.find((r) => r.channel_id === activeChannel.id)
  const isThinkingAnywhere = isAnySending || activeRequests.length > 0
  const isStalledAnywhere =
    Boolean(statusError && isAnySending) || activeRequests.some((r) => r.stalled)

  const handleOrderDrink = (drinkName: string) => {
    const orderMode: ComposerMode = effectiveComposerMode === 'character' ? 'character' : 'normal'
    void sendMessage(`Could I get a ${drinkName}, please?`, orderMode)
  }

  const openDiagnostics = () => {
    setStatusOpen(true)
    void refreshStatus()
  }

  const sidebarProps = {
    channels,
    activeChannelId: activeChannel.id,
    messagesByChannel,
    profile,
    online,
    onlineEngines,
    totalEngines,
    roleplayChannelId,
    onSelectChannel: (id: string) => {
      setActiveChannelId(id)
      setMobileNavOpen(false)
    },
    onOpenNewChannel: () => setNewChannelOpen(true),
    onDeleteChannel: deleteChannel,
    onUpdateProfile: updateProfile,
    onOpenMenu: () => setDrinkMenuOpen(true),
    onOpenStatus: openDiagnostics,
  }

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-background text-foreground">
      <div className="hidden w-72 shrink-0 border-r border-sidebar-border md:block">
        <Sidebar {...sidebarProps} />
      </div>

      <Sheet open={mobileNavOpen} onOpenChange={setMobileNavOpen}>
        <SheetContent side="left" className="w-72 p-0" showCloseButton={false}>
          <Sidebar {...sidebarProps} />
        </SheetContent>
      </Sheet>

      <main className="flex min-w-0 flex-1 flex-col">
        <ChatHeader
          channel={activeChannel}
          messageCount={activeMessages.length}
          roleplay={roleplay}
          isThinking={isThinkingAnywhere}
          isStalled={isStalledAnywhere}
          resettingRoleplay={resettingRoleplay}
          onOpenMobileNav={() => setMobileNavOpen(true)}
          onOpenStatus={openDiagnostics}
          onClearMessages={() => clearChannelMessages(activeChannel.id)}
          onResetRoleplay={() => void resetRoleplay()}
        />

        <MessageList
          channel={activeChannel}
          messages={activeMessages}
          isSending={isSending}
          activeThinking={activeChannelThinking}
          onOpenDiagnostics={openDiagnostics}
          onSelectStarter={(text, mode) => void sendMessage(text, mode)}
        />

        <ChatComposer
          channel={activeChannel}
          profile={profile}
          mode={effectiveComposerMode}
          isSending={isSending}
          isRoleplayActiveHere={isRoleplayActiveHere}
          onModeChange={setComposerMode}
          onSend={(text, mode) => void sendMessage(text, mode)}
          onOpenMenu={() => setDrinkMenuOpen(true)}
        />
      </main>

      <NewChannelDialog
        open={newChannelOpen}
        onOpenChange={setNewChannelOpen}
        onCreate={createChannel}
      />

      <DrinkMenuDialog
        open={drinkMenuOpen}
        onOpenChange={setDrinkMenuOpen}
        onOrderDrink={handleOrderDrink}
      />

      <StatusPanel
        open={statusOpen}
        onOpenChange={setStatusOpen}
        status={status}
        loading={statusLoading}
        error={statusError}
        lastPollMs={lastPollMs}
        pendingRequests={pendingRequests}
        resettingRoleplay={resettingRoleplay}
        onRefresh={() => void refreshStatus()}
        onResetRoleplay={() => void resetRoleplay()}
        onCancelPending={cancelPendingRequest}
        onClearThinking={() => void clearThinking()}
      />
    </div>
  )
}

export default App
