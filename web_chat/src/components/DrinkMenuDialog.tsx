import { useEffect, useState } from 'react'
import { GlassWater, Sparkles } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ScrollArea } from '@/components/ui/scroll-area'
import { fetchDrinkMenu } from '@/lib/api'
import type { DrinkItem } from '@/types/chat'

const FALLBACK_DRINKS: DrinkItem[] = [
  {
    name: 'Romulan Ale',
    key: 'romulan ale',
    description: 'Potent blue beverage from Romulus. Technically contraband in the Federation.',
  },
  {
    name: 'Tea Earl Grey Hot',
    key: 'tea earl grey hot',
    description: 'A classic Starfleet captain favorite, served piping hot.',
  },
  {
    name: 'Blood Wine',
    key: 'blood wine',
    description: 'Deep red Klingon beverage, strong enough for a warrior.',
  },
  {
    name: 'Synthehol',
    key: 'synthehol',
    description: 'All the taste and warmth of spirits with none of the morning aftermath.',
  },
  {
    name: 'Raktajino',
    key: 'raktajino',
    description: 'Bold Klingon coffee brewed strong enough to rouse the night shift.',
  },
  {
    name: 'Dizzy Lizzy',
    key: 'dizzy lizzy',
    description: 'Purple, sweet, and house-secret. Do not mention it to the Captain.',
  },
]

interface DrinkMenuDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onOrderDrink: (drinkName: string) => void
}

export function DrinkMenuDialog({ open, onOpenChange, onOrderDrink }: DrinkMenuDialogProps) {
  const [drinks, setDrinks] = useState<DrinkItem[]>(FALLBACK_DRINKS)

  useEffect(() => {
    if (!open) return
    let active = true
    fetchDrinkMenu()
      .then((res) => {
        if (active && res.drinks?.length) {
          setDrinks(res.drinks)
        }
      })
      .catch(() => {
        // Keep fallback menu when backend is offline
      })
    return () => {
      active = false
    }
  }, [open])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <GlassWater className="size-4 text-amber-400" />
            Dizzy Lizzy&apos;s Galactic Bar Menu
          </DialogTitle>
          <DialogDescription>
            Select any drink to order it directly from Elsie in the active channel.
          </DialogDescription>
        </DialogHeader>

        <ScrollArea className="max-h-80 pr-3">
          <div className="grid gap-2">
            {drinks.map((drink) => (
              <div
                key={drink.key}
                className="flex items-start justify-between gap-3 rounded-lg border border-border/70 bg-secondary/40 p-3 transition-colors hover:border-amber-400/35 hover:bg-secondary/70"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="text-sm font-medium text-foreground">{drink.name}</div>
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    {drink.description}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="secondary"
                  className="shrink-0"
                  onClick={() => {
                    onOrderDrink(drink.name)
                    onOpenChange(false)
                  }}
                >
                  <Sparkles className="mr-1.5 size-3 text-amber-400" />
                  Order
                </Button>
              </div>
            ))}
          </div>
        </ScrollArea>
      </DialogContent>
    </Dialog>
  )
}
