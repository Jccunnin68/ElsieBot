import { useState } from 'react'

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
  const {
    status,
    loading: statusLoading,
    error: statusError,
    online,
    onlineEngines,
    totalEngines,
    resettingRoleplay,
    refresh: refreshStatus,
    resetRoleplay,
  } = useElsieStatus()

  const {
    channels,
    activeChannel,
    activeMessages,
    messagesByChannel,
    profile,
    isSending,
    setActiveChannelId,
    updateProfile,
    createChannel,
    deleteChannel,
    clearChannelMessages,
    sendMessage,
  } = useChatChannels(() => {
    void refreshStatus()
  })

  const [composerMode, setComposerMode] = useState<ComposerMode>('normal')
  const [newChannelOpen, setNewChannelOpen] = useState(false)
  const [drinkMenuOpen, setDrinkMenuOpen] = useState(false)
  const [statusOpen, setStatusOpen] = useState(false)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)

  // Fall back to normal mode when viewing a DM channel where DGM posts are blocked
  const effectiveComposerMode: ComposerMode =
    activeChannel.type === 'DM' && (composerMode === 'dgm' || composerMode === 'dgm_elsie')
      ? 'normal'
      : composerMode

  const roleplay = status?.roleplay
  const roleplayChannelId = roleplay?.is_roleplaying ? roleplay.channel_id : null
  const isRoleplayActiveHere = Boolean(roleplay?.is_roleplaying && roleplay.channel_id === activeChannel.id)

  const handleOrderDrink = (drinkName: string) => {
    const orderMode: ComposerMode = effectiveComposerMode === 'character' ? 'character' : 'normal'
    void sendMessage(`Could I get a ${drinkName}, please?`, orderMode)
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
    onOpenStatus: () => {
      setStatusOpen(true)
      void refreshStatus()
    },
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
          resettingRoleplay={resettingRoleplay}
          onOpenMobileNav={() => setMobileNavOpen(true)}
          onOpenStatus={() => {
            setStatusOpen(true)
            void refreshStatus()
          }}
          onClearMessages={() => clearChannelMessages(activeChannel.id)}
          onResetRoleplay={() => void resetRoleplay()}
        />

        <MessageList
          channel={activeChannel}
          messages={activeMessages}
          isSending={isSending}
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
        resettingRoleplay={resettingRoleplay}
        onRefresh={() => void refreshStatus()}
        onResetRoleplay={() => void resetRoleplay()}
      />
    </div>
  )
}

export default App
