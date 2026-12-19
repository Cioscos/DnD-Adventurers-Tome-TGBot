import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { ArrowDown, ArrowUp, Check, Plus, Trash2 } from 'lucide-react'
import Button from '@/components/ui/Button'
import IconButton from '@/components/ui/IconButton'
import Input from '@/components/ui/Input'
import Pressable from '@/components/ui/Pressable'
import { api } from '@/api/client'
import { notifyMutationError } from '@/lib/mutationError'
import type { LoreRead, QuestStep } from '@/types'

/** Done marker shared by the read-only list and the editor. */
export function StepBox({ done }: { done: boolean }) {
  return (
    <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-md border ${done ? 'border-dnd-gold bg-dnd-gold/20' : 'border-dnd-border-strong'}`}>
      {done && <Check size={14} className="text-dnd-gold-bright" />}
    </span>
  )
}

/** GM checklist of a quest: add, tick, rename, delete, move up/down (buttons, no drag). */
export default function ChecklistEditor({ campaignId, entry }: { campaignId: number; entry: LoreRead }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const [draft, setDraft] = useState('')
  const [editing, setEditing] = useState<{ id: number; text: string } | null>(null)
  const steps = [...(entry.steps ?? [])].sort((a, b) => a.position - b.position)

  const run = useMutation({
    mutationFn: (call: () => Promise<unknown>) => call(),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['lore', campaignId] }),
    onError: (err) => notifyMutationError(err),
  })
  const s = api.lore.steps
  const add = () => {
    const text = draft.trim()
    if (!text) return
    run.mutate(() => s.add(campaignId, entry.id, text), { onSuccess: () => setDraft('') })
  }
  const rename = (step: QuestStep, text: string) => {
    setEditing(null)
    if (text.trim() && text.trim() !== step.text) run.mutate(() => s.update(campaignId, entry.id, step.id, { text: text.trim() }))
  }
  const move = (i: number, by: -1 | 1) => {
    const ids = steps.map((x) => x.id)
    ;[ids[i], ids[i + by]] = [ids[i + by], ids[i]]
    run.mutate(() => s.reorder(campaignId, entry.id, ids))
  }

  return (
    <div className="space-y-1">
      {steps.map((step, i) => (
        <div key={step.id} className="flex items-center gap-1 border-b border-dnd-border/60 py-1">
          <Pressable
            role="checkbox"
            aria-checked={step.done}
            aria-label={step.text}
            onClick={() => run.mutate(() => s.update(campaignId, entry.id, step.id, { done: !step.done }))}
            className="flex h-11 w-11 shrink-0 items-center justify-center"
          >
            <StepBox done={step.done} />
          </Pressable>
          {editing?.id === step.id ? (
            <Input
              className="min-w-0 flex-1"
              value={editing.text}
              onChange={(text) => setEditing({ id: step.id, text })}
              onCommit={(text) => rename(step, text)}
              autoFocus
            />
          ) : (
            <Pressable onClick={() => setEditing({ id: step.id, text: step.text })} className="min-h-[44px] min-w-0 flex-1 text-left">
              <span className={`font-body text-sm break-words ${step.done ? 'text-dnd-text-muted line-through' : 'text-dnd-text'}`}>{step.text}</span>
            </Pressable>
          )}
          <IconButton variant="ghost" icon={<ArrowUp size={16} />} aria-label={t('campaign.compendium.step_up')} disabled={i === 0} onClick={() => move(i, -1)} />
          <IconButton variant="ghost" icon={<ArrowDown size={16} />} aria-label={t('campaign.compendium.step_down')} disabled={i === steps.length - 1} onClick={() => move(i, 1)} />
          <IconButton variant="danger" icon={<Trash2 size={16} />} aria-label={t('common.delete')} onClick={() => run.mutate(() => s.remove(campaignId, entry.id, step.id))} />
        </div>
      ))}
      <div className="flex items-end gap-2 pt-1">
        <Input className="min-w-0 flex-1" value={draft} onChange={setDraft} onCommit={add} commitOnBlur={false} placeholder={t('campaign.compendium.step_placeholder')} />
        <Button variant="secondary" size="sm" icon={<Plus size={14} />} disabled={!draft.trim()} onClick={add}>
          {t('campaign.compendium.step_add')}
        </Button>
      </div>
    </div>
  )
}
