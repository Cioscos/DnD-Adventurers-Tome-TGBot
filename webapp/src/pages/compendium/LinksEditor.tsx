import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Plus, Trash2 } from 'lucide-react'
import Button from '@/components/ui/Button'
import ChipSelect from '@/components/ui/ChipSelect'
import IconButton from '@/components/ui/IconButton'
import Input from '@/components/ui/Input'
import Pressable from '@/components/ui/Pressable'
import SelectSheet from '@/components/ui/SelectSheet'
import { api } from '@/api/client'
import { notifyMutationError } from '@/lib/mutationError'
import { endTitle, otherEnd } from '@/lib/compendium'
import type { Attitude, EntryKind, LinkKind, LoreRead } from '@/types'

const ATTITUDES: Attitude[] = ['ally', 'friendly', 'neutral', 'wary', 'hostile']
// Semantic Triad: emerald = good for the party, crimson = harm, neutral stays ink.
const ATTITUDE_TONE: Record<Attitude, string> = {
  ally: 'bg-dnd-emerald/10 text-dnd-emerald-bright border-dnd-emerald/30',
  friendly: 'bg-dnd-emerald/10 text-dnd-emerald-bright border-dnd-emerald/30',
  neutral: 'bg-dnd-chip-bg text-dnd-text-muted border-dnd-border',
  wary: 'bg-dnd-crimson/10 text-dnd-crimson-bright border-dnd-crimson/30',
  hostile: 'bg-dnd-crimson/10 text-dnd-crimson-bright border-dnd-crimson/30',
}
/** Links an entry of this kind can start, with the kinds each may point to (null = the party). */
const OUTGOING: Partial<Record<EntryKind, [LinkKind, (EntryKind | null)[]][]>> = {
  npc: [['member', ['organization']], ['attitude', [null, 'organization']]],
  organization: [['attitude', [null, 'organization']]],
  quest: [['giver', ['npc']], ['location', ['place']]],
}

export function AttitudeChip({ attitude }: { attitude: Attitude }) {
  const { t } = useTranslation()
  return (
    <span className={`shrink-0 rounded-full border px-2 py-0.5 text-xs font-cinzel uppercase tracking-wider ${ATTITUDE_TONE[attitude]}`}>
      {t(`campaign.compendium.attitude.${attitude}`)}
    </span>
  )
}

interface Props {
  campaignId: number
  entry: LoreRead
  byId: Map<number, LoreRead>
  onOpen: (id: number) => void
}

/** GM editor of an entry's links: each member/attitude link is revealed on its own. */
export default function LinksEditor({ campaignId, entry, byId, onOpen }: Props) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const outgoing = OUTGOING[entry.kind] ?? []
  const [kind, setKind] = useState<LinkKind | undefined>(outgoing[0]?.[0])
  const [target, setTarget] = useState('')
  const [role, setRole] = useState('')
  const [attitude, setAttitude] = useState<Attitude>('neutral')

  const run = useMutation({
    mutationFn: (call: () => Promise<unknown>) => call(),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['lore', campaignId] }),
    onError: (err) => notifyMutationError(err),
  })
  const l = api.lore.links
  const targetKinds = outgoing.find(([k]) => k === kind)?.[1] ?? []
  const targets = [
    ...(targetKinds.includes(null) ? [{ value: 'party', label: t('campaign.compendium.party') }] : []),
    ...[...byId.values()]
      .filter((e) => e.id !== entry.id && targetKinds.includes(e.kind))
      .map((e) => ({ value: String(e.id), label: e.title })),
  ]
  const add = () => kind && run.mutate(
    () => l.add(campaignId, entry.id, {
      kind,
      to_id: target === 'party' ? null : Number(target),
      ...(kind === 'member' ? { role: role.trim() || null } : {}),
      ...(kind === 'attitude' ? { attitude } : {}),
    }),
    { onSuccess: () => { setTarget(''); setRole('') } },
  )

  return (
    <div className="space-y-2">
      {entry.links.map((link) => {
        const other = otherEnd(link, entry)
        const hidden = !byId.get(link.from_id)?.revealed || (link.to_id != null && !byId.get(link.to_id)?.revealed)
        const revealable = link.kind === 'member' || link.kind === 'attitude'
        // An incoming attitude is the other entry's view of this one.
        const label = link.kind === 'attitude'
          ? t(link.from_id === entry.id ? 'campaign.compendium.towards' : 'campaign.compendium.attitude_of', { name: endTitle(other, byId, t) })
          : endTitle(other, byId, t)
        return (
          <div key={link.id} className="border-b border-dnd-border/60 py-2">
            <div className="flex items-center gap-2">
              <Pressable
                onClick={() => other != null && onOpen(other)}
                disabled={other == null}
                className="min-h-[44px] min-w-0 flex-1 text-left"
              >
                <span className="block text-xs font-cinzel uppercase tracking-wider text-dnd-gold-dim">{t(`campaign.compendium.link_kind.${link.kind}`)}</span>
                <span className="font-body text-sm text-dnd-text break-words">
                  {label}{link.role && <span className="text-dnd-text-muted"> · {link.role}</span>}
                </span>
              </Pressable>
              {link.attitude && <AttitudeChip attitude={link.attitude} />}
              <IconButton variant="danger" icon={<Trash2 size={16} />} aria-label={t('common.delete')} onClick={() => run.mutate(() => l.remove(campaignId, link.from_id, link.id))} />
            </div>
            {revealable ? (
              <div className="mt-1 flex flex-wrap items-center gap-2">
                <Button
                  variant={link.revealed ? 'secondary' : 'primary'}
                  size="sm"
                  disabled={!link.revealed && hidden}
                  onClick={() => run.mutate(() => (link.revealed ? l.hide : l.reveal)(campaignId, link.from_id, link.id))}
                >
                  {t(link.revealed ? 'campaign.lore.hide' : 'campaign.lore.reveal')}
                </Button>
                {!link.revealed && hidden && (
                  <span className="min-w-0 flex-1 text-xs text-dnd-text-muted font-body italic">{t('campaign.compendium.link_endpoint_hidden')}</span>
                )}
              </div>
            ) : (
              <p className="mt-1 text-xs text-dnd-text-muted font-body italic">{t('campaign.compendium.link_with_quest')}</p>
            )}
          </div>
        )
      })}
      {kind && (
        <div className="space-y-2 pt-1">
          {outgoing.length > 1 && (
            <ChipSelect
              options={outgoing.map(([k]) => ({ value: k, label: t(`campaign.compendium.link_kind.${k}`) }))}
              value={kind}
              onChange={(v) => { setKind(v as LinkKind); setTarget('') }}
              columns={2}
            />
          )}
          <SelectSheet
            label={t('campaign.compendium.link_target')}
            options={targets}
            value={target}
            onChange={setTarget}
            placeholder={t('campaign.compendium.link_target')}
          />
          {kind === 'member' && <Input label={t('campaign.compendium.role')} value={role} onChange={setRole} />}
          {kind === 'attitude' && (
            <ChipSelect
              options={ATTITUDES.map((a) => ({ value: a, label: t(`campaign.compendium.attitude.${a}`) }))}
              value={attitude}
              onChange={(v) => setAttitude(v as Attitude)}
              columns={3}
              spanOrphan
            />
          )}
          <Button variant="secondary" size="sm" icon={<Plus size={14} />} disabled={!target} loading={run.isPending} onClick={add}>
            {t('campaign.compendium.link_add')}
          </Button>
        </div>
      )}
    </div>
  )
}
