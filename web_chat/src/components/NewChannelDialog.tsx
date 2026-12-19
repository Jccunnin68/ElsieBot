import { useState, type FormEvent } from 'react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import type { ChannelType } from '@/types/chat'

interface NewChannelDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onCreate: (name: string, type: ChannelType, description: string) => void
}

const CHANNEL_TYPE_LABELS: Record<ChannelType, string> = {
  GUILD_PUBLIC_THREAD: 'Roleplay Thread (monitors all messages & DGM)',
  GUILD_TEXT: 'General Channel (Q&A & DGM scenes)',
  DM: 'Direct Message (1-on-1 private chat)',
}

export function NewChannelDialog({ open, onOpenChange, onCreate }: NewChannelDialogProps) {
  const [name, setName] = useState('')
  const [type, setType] = useState<ChannelType>('GUILD_PUBLIC_THREAD')
  const [description, setDescription] = useState('')

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    onCreate(name, type, description)
    setName('')
    setDescription('')
    setType('GUILD_PUBLIC_THREAD')
    onOpenChange(false)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <form onSubmit={handleSubmit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>Create Local Channel</DialogTitle>
            <DialogDescription>
              Channels map directly to Elsie&apos;s channel context so you can test roleplay threads,
              fleet Q&amp;A, and DMs locally.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="channel-name">Channel name</Label>
              <Input
                id="channel-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={type === 'DM' ? 'Private Lounge' : 'ten-forward-rp'}
                autoFocus
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="channel-type">Channel mode</Label>
              <Select
                value={type}
                onValueChange={(value) => {
                  if (value) setType(value as ChannelType)
                }}
              >
                <SelectTrigger id="channel-type" className="w-full">
                  <SelectValue>{CHANNEL_TYPE_LABELS[type]}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="GUILD_PUBLIC_THREAD">
                    {CHANNEL_TYPE_LABELS.GUILD_PUBLIC_THREAD}
                  </SelectItem>
                  <SelectItem value="GUILD_TEXT">{CHANNEL_TYPE_LABELS.GUILD_TEXT}</SelectItem>
                  <SelectItem value="DM">{CHANNEL_TYPE_LABELS.DM}</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="channel-desc">Description (optional)</Label>
              <Input
                id="channel-desc"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Scene notes or topic"
              />
            </div>
          </div>

          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim()}>
              Create Channel
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
