import { useMemo, useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { ChevronDown, ChevronRight, Plus } from 'lucide-react'
import Button from '@/components/ui/Button'
import IconButton from '@/components/ui/IconButton'
import Pressable from '@/components/ui/Pressable'
import FilterChip from '@/components/ui/FilterChip'
import SectionDivider from '@/components/ui/SectionDivider'
import Skeleton from '@/components/ui/Skeleton'
import ConfirmSheet from '@/components/ui/ConfirmSheet'
import LoreEditorSheet from '@/pages/campaign/LoreEditorSheet'
import { api } from '@/api/client'
import { haptic } from '@/auth/telegram'
import { notifyMutationError } from '@/lib/mutationError'
import { KIND_ICON, placeTree, type PlaceNode } from '@/lib/compendium'
import type { EntryKind, LoreRead } from '@/types'

const KIND_ORDER: EntryKind[] = ['npc', 'organization', 'place', 'quest', 'loot', 'lore']

/** Campaign compendium: the GM sees drafts and revealed entries, players only revealed ones. */
export default function CompendiumSection({ campaignId, isGm }: { campaignId: number; isGm: boolean }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const key = ['lore', campaignId]
  const [tag, setTag] = useState<string | null>(null)
  const [kind, setKind] = useState<EntryKind | null>(null)
  const [collapsed, setCollapsed] = useState<Set<number>>(new Set())
  const [editing, setEditing] = useState<LoreRead | 'new' | null>(null)
  const [deleting, setDeleting] = useState<LoreRead | null>(null)

  const { data: entries, isLoading } = useQuery({ queryKey: key, queryFn: () => api.lore.list(campaignId) })
  const tags = useMemo(() => [...new Set((entries ?? []).flatMap((e) => e.tags))].sort(), [entries])
  const kinds = KIND_ORDER.filter((k) => (entries ?? []).some((e) => e.kind === k))
  const shown = (entries ?? []).filter((e) => (tag === null || e.tags.includes(tag)) && (kind === null || e.kind === kind))

  const toggle = useMutation({
    mutationFn: (e: LoreRead) => (e.revealed ? api.lore.hide(campaignId, e.id) : api.lore.reveal(campaignId, e.id)),
    onSuccess: () => { haptic.success(); qc.invalidateQueries({ queryKey: key }) },
    onError: (err) => notifyMutationError(err),
  })
  const del = useMutation({
    mutationFn: (e: LoreRead) => api.lore.remove(campaignId, e.id),
    onSuccess: () => { setDeleting(null); qc.invalidateQueries({ queryKey: key }) },
    onError: (err) => { setDeleting(null); notifyMutationError(err) },
  })

  const row = (e: LoreRead, depth = 0, expander?: ReactNode) => {
    const Icon = KIND_ICON[e.kind]
    const done = e.steps?.filter((s) => s.done).length
    return (
      <div key={e.id} className="border-b border-dnd-border/60 px-1 py-2" style={{ marginLeft: depth * 16 }}>
        <div className="flex items-center gap-1">
          {expander}
          <Pressable onClick={() => navigate(`/campaign/${campaignId}/entry/${e.id}`)} className="block min-w-0 flex-1 min-h-[44px] text-left">
            <p className="font-body font-semibold text-sm text-dnd-text break-words">
              <Icon size={14} className="mr-1.5 inline align-text-bottom text-dnd-gold-dim" />
              {e.title}
              {!e.revealed && (
                <span className="ml-2 align-middle inline-block rounded-full border border-dnd-border-strong px-2 py-0.5 text-xs font-cinzel uppercase tracking-wider text-dnd-text-muted">
                  {t('campaign.lore.draft')}
                </span>
              )}
            </p>
            {e.kind === 'quest' && (
              <p className="text-xs text-dnd-text-muted font-body">
                {t(`campaign.compendium.status.${e.quest_status ?? 'open'}`)}
                {e.steps && <span className="ml-2 tabular-nums">{done}/{e.steps.length}</span>}
              </p>
            )}
            {e.tags.length > 0 && (
              <p className="text-xs text-dnd-text-muted font-body break-words">{e.tags.join(' · ')}</p>
            )}
          </Pressable>
        </div>
        {isGm && (
          <div className="mt-2 flex flex-wrap gap-2">
            <Button variant={e.revealed ? 'secondary' : 'primary'} size="sm" loading={toggle.isPending && toggle.variables?.id === e.id} onClick={() => toggle.mutate(e)}>
              {t(e.revealed ? 'campaign.lore.hide' : 'campaign.lore.reveal')}
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setEditing(e)}>{t('common.edit')}</Button>
            <Button variant="danger" size="sm" onClick={() => setDeleting(e)}>{t('common.delete')}</Button>
          </div>
        )}
      </div>
    )
  }

  const tree = (nodes: PlaceNode[], depth = 0): ReactNode[] =>
    nodes.flatMap((n) => {
      const open = !collapsed.has(n.entry.id)
      const expander = n.children.length > 0 ? (
        <IconButton
          variant="ghost"
          icon={open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
          aria-label={t(open ? 'campaign.compendium.collapse' : 'campaign.compendium.expand')}
          onClick={() => setCollapsed((s) => { const x = new Set(s); if (!x.delete(n.entry.id)) x.add(n.entry.id); return x })}
          className="shrink-0"
        />
      ) : <span className="w-11 shrink-0" />
      return [row(n.entry, depth, expander), ...(open ? tree(n.children, depth + 1) : [])]
    })

  const list = () => {
    if (kind === 'place') return tree(placeTree(shown))
    if (kind === 'quest') {
      const groups: [string, LoreRead[]][] = [
        ['campaign.compendium.quest_open', shown.filter((e) => (e.quest_status ?? 'open') === 'open')],
        ['campaign.compendium.quest_closed', shown.filter((e) => (e.quest_status ?? 'open') !== 'open')],
      ]
      return groups.filter(([, g]) => g.length > 0).map(([label, g]) => (
        <div key={label}>
          <p className="mb-1 text-xs uppercase tracking-wider font-cinzel font-bold text-dnd-gold-dim">{t(label)}</p>
          {g.map((e) => row(e))}
        </div>
      ))
    }
    return shown.map((e) => row(e))
  }

  return (
    <>
      <SectionDivider>{t('campaign.compendium.title')}</SectionDivider>
      {isGm && (
        <div className="mb-2">
          <Button variant="secondary" size="sm" icon={<Plus size={14} />} onClick={() => setEditing('new')}>
            {t('campaign.lore.add')}
          </Button>
        </div>
      )}
      {(kinds.length > 0 || tags.length > 0) && (
        <div className="mb-2 flex flex-wrap gap-2">
          <FilterChip label={t('campaign.lore.all')} selected={tag === null && kind === null} onToggle={() => { setTag(null); setKind(null) }} />
          {kinds.map((k) => (
            <FilterChip key={k} label={t(`campaign.compendium.kind.${k}`)} selected={kind === k} onToggle={() => setKind(kind === k ? null : k)} />
          ))}
          {tags.map((x) => (
            <FilterChip key={x} label={x} selected={tag === x} onToggle={() => setTag(tag === x ? null : x)} />
          ))}
        </div>
      )}
      {isLoading ? (
        <Skeleton.Rect height="72px" />
      ) : shown.length === 0 ? (
        <p className="text-sm text-dnd-text-muted italic">{t(isGm ? 'campaign.lore.empty_gm' : 'campaign.lore.empty_player')}</p>
      ) : (
        <div className="space-y-2" data-testid="lore-list">{list()}</div>
      )}

      <LoreEditorSheet
        open={editing !== null}
        campaignId={campaignId}
        lore={editing === 'new' ? null : editing}
        onClose={() => setEditing(null)}
      />
      <ConfirmSheet
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        onConfirm={() => deleting && del.mutate(deleting)}
        loading={del.isPending}
        title={t('campaign.lore.delete_title')}
        body={t('campaign.lore.delete_body')}
        confirmLabel={t('campaign.lore.delete_confirm')}
      />
    </>
  )
}
