import { type ReactNode } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { ChevronRight, Map as MapIcon } from 'lucide-react'
import Layout from '@/components/Layout'
import Button from '@/components/ui/Button'
import Pressable from '@/components/ui/Pressable'
import SectionDivider from '@/components/ui/SectionDivider'
import Skeleton from '@/components/ui/Skeleton'
import ChecklistEditor, { StepBox } from '@/pages/compendium/ChecklistEditor'
import LinksEditor, { AttitudeChip } from '@/pages/compendium/LinksEditor'
import { api } from '@/api/client'
import { KIND_ICON, endTitle, otherEnd } from '@/lib/compendium'
import { renderInlineMarkdown } from '@/lib/inlineMarkdown'
import type { EntryKind, LoreLink, LoreRead } from '@/types'

const CONTENT_ORDER: EntryKind[] = ['place', 'npc', 'organization', 'loot']

/** Detail page of a compendium entry: path, media, text, quest data, contents and links. */
export default function CompendiumEntry() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const { id, entryId } = useParams<{ id: string; entryId: string }>()
  const campId = Number(id)
  const from = (location.state as { from?: string } | null)?.from
  const back = from ?? `/campaign/${campId}`

  const { data: camp } = useQuery({ queryKey: ['campaign', campId], queryFn: () => api.campaigns.get(campId) })
  const { data: entries, isLoading } = useQuery({ queryKey: ['lore', campId], queryFn: () => api.lore.list(campId) })
  const isGm = !!camp?.is_gm
  const byId = new Map((entries ?? []).map((e) => [e.id, e]))
  const entry = byId.get(Number(entryId))
  // Inner links keep the original `from`: back always returns where the reader came from.
  const open = (target: number) => navigate(`/campaign/${campId}/entry/${target}`, { state: { from } })

  if (isLoading || !entry) {
    return (
      <Layout title={t('campaign.compendium.title')} backTo={back}>
        {isLoading ? (
          <Skeleton.Rect height="96px" />
        ) : (
          <p className="text-sm text-dnd-text-muted font-body italic text-center">{t('campaign.lore.unavailable')}</p>
        )}
      </Layout>
    )
  }

  const ancestors: LoreRead[] = []
  for (let p = entry.parent_id; p != null && !ancestors.some((a) => a.id === p); ) {
    const parent = byId.get(p)
    if (!parent) break
    ancestors.unshift(parent)
    p = parent.parent_id
  }
  const linksOf = (kind: LoreLink['kind'], dir: 'out' | 'in') =>
    entry.links.filter((l) => l.kind === kind && (dir === 'out' ? l.from_id === entry.id : l.to_id === entry.id))
  const contents = (entries ?? [])
    .filter((e) => e.parent_id === entry.id && CONTENT_ORDER.includes(e.kind))
    .sort((a, b) => CONTENT_ORDER.indexOf(a.kind) - CONTENT_ORDER.indexOf(b.kind) || a.title.localeCompare(b.title))

  const entryButton = (e: LoreRead, extra?: ReactNode) => {
    const Icon = KIND_ICON[e.kind]
    return (
      <Pressable key={e.id} onClick={() => open(e.id)} className="flex w-full min-h-[44px] items-center gap-2 border-b border-dnd-border/60 text-left">
        <Icon size={14} className="shrink-0 text-dnd-gold-dim" />
        <span className="min-w-0 flex-1 font-body text-sm text-dnd-text break-words">
          {e.title}
          {isGm && !e.revealed && <span className="ml-2 text-xs text-dnd-text-muted italic">{t('campaign.lore.draft')}</span>}
        </span>
        {extra}
      </Pressable>
    )
  }
  // Player view of links: the GM manages them all in LinksEditor below.
  const linkList = (title: string, list: LoreLink[], extra?: (l: LoreLink) => ReactNode) =>
    !isGm && list.length > 0 && (
      <section>
        <SectionDivider>{t(title)}</SectionDivider>
        {list.map((l) => {
          const other = otherEnd(l, entry)
          const target = other == null ? undefined : byId.get(other)
          return target ? (
            <div key={l.id}>{entryButton(target, extra?.(l))}</div>
          ) : (
            <div key={l.id} className="flex min-h-[44px] items-center gap-2 border-b border-dnd-border/60">
              <span className="min-w-0 flex-1 font-body text-sm text-dnd-text">{endTitle(other, byId, t)}</span>
              {extra?.(l)}
            </div>
          )
        })}
      </section>
    )
  const roleOf = (l: LoreLink) => l.role && <span className="shrink-0 text-xs text-dnd-text-muted font-body">{l.role}</span>
  const attitudeOf = (l: LoreLink) => (
    <>
      {l.to_id === entry.id && <span className="shrink-0 text-xs text-dnd-text-muted font-body">{t('campaign.compendium.towards_this')}</span>}
      {l.attitude && <AttitudeChip attitude={l.attitude} />}
    </>
  )
  const steps = entry.steps && [...entry.steps].sort((a, b) => a.position - b.position)

  return (
    <Layout title={entry.title} backTo={back}>
      <div className="space-y-4">
        {ancestors.length > 0 && (
          <nav className="flex flex-wrap items-center gap-x-1 gap-y-1">
            {ancestors.map((a) => (
              <span key={a.id} className="flex items-center gap-1">
                <Pressable onClick={() => open(a.id)} className="min-h-[44px] px-1 font-body text-sm text-dnd-gold-bright underline-offset-2 hover:underline">
                  {a.title}
                </Pressable>
                <ChevronRight size={14} className="text-dnd-text-muted" />
              </span>
            ))}
          </nav>
        )}
        <h2 className="px-1 font-display text-xl font-bold text-dnd-text break-words">{entry.title}</h2>
        {entry.tags.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {entry.tags.map((tag) => (
              <span key={tag} className="text-xs font-cinzel uppercase tracking-wider px-1.5 py-px rounded-full bg-dnd-chip-bg text-dnd-gold-dim border border-dnd-border">
                {tag}
              </span>
            ))}
          </div>
        )}
        {entry.has_image && (
          <img
            src={api.lore.imageUrl(campId, entry.id, entry.updated_at)}
            alt={entry.title}
            className="w-full max-h-[50vh] object-contain rounded-lg border border-dnd-border"
          />
        )}
        {entry.has_audio && <audio controls className="w-full" src={api.lore.audioUrl(campId, entry.id, entry.updated_at)} />}
        {entry.body && (
          <div className="text-sm text-dnd-text whitespace-pre-wrap break-words leading-relaxed">{renderInlineMarkdown(entry.body)}</div>
        )}

        {entry.kind === 'quest' && (
          <section className="space-y-1">
            <p className="font-body text-sm text-dnd-text">
              <span className="text-xs font-cinzel uppercase tracking-wider text-dnd-gold-dim">{t('campaign.compendium.status_label')}: </span>
              {t(`campaign.compendium.status.${entry.quest_status ?? 'open'}`)}
            </p>
            {entry.quest_reward && (
              <p className="font-body text-sm text-dnd-text break-words">
                <span className="text-xs font-cinzel uppercase tracking-wider text-dnd-gold-dim">{t('campaign.compendium.reward')}: </span>
                {entry.quest_reward}
              </p>
            )}
          </section>
        )}
        {linkList('campaign.compendium.giver', linksOf('giver', 'out'))}
        {linkList('campaign.compendium.quests_given', linksOf('giver', 'in'))}
        {linkList('campaign.compendium.locations', linksOf('location', 'out'))}
        {steps && (
          <section>
            <SectionDivider>{t('campaign.compendium.checklist')}</SectionDivider>
            {isGm ? (
              <ChecklistEditor key={entry.id} campaignId={campId} entry={entry} />
            ) : steps.length === 0 ? (
              <p className="text-sm text-dnd-text-muted italic">{t('campaign.compendium.no_steps')}</p>
            ) : (
              steps.map((s) => (
                <div key={s.id} className="flex min-h-[44px] items-center gap-3 border-b border-dnd-border/60">
                  <StepBox done={s.done} />
                  <span className={`font-body text-sm break-words ${s.done ? 'text-dnd-text-muted line-through' : 'text-dnd-text'}`}>{s.text}</span>
                </div>
              ))
            )}
          </section>
        )}

        {entry.map_id != null && (
          <Button
            variant="secondary"
            icon={<MapIcon size={16} />}
            onClick={() => navigate(`/campaign/${campId}/atlas/${entry.map_id}`, { state: { from: location.pathname } })}
          >
            {t('campaign.compendium.open_map')}
          </Button>
        )}
        {entry.kind === 'place' && contents.length > 0 && (
          <section>
            <SectionDivider>{t('campaign.compendium.contains')}</SectionDivider>
            {contents.map((e) => entryButton(e))}
          </section>
        )}
        {linkList('campaign.compendium.quests_here', linksOf('location', 'in'))}
        {linkList('campaign.compendium.organizations', linksOf('member', 'out'), roleOf)}
        {linkList('campaign.compendium.members', linksOf('member', 'in'), roleOf)}
        {linkList('campaign.compendium.attitudes', entry.links.filter((l) => l.kind === 'attitude'), attitudeOf)}

        {isGm && (['npc', 'organization', 'quest'].includes(entry.kind) || entry.links.length > 0) && (
          <section>
            <SectionDivider>{t('campaign.compendium.links_title')}</SectionDivider>
            <LinksEditor key={entry.id} campaignId={campId} entry={entry} byId={byId} onOpen={open} />
          </section>
        )}
      </div>
    </Layout>
  )
}
