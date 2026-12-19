import { BookOpen, Castle, Gem, Scroll, Shield, User, type LucideIcon } from 'lucide-react'
import type { TFunction } from 'i18next'
import type { EntryKind, LoreLink, LoreRead } from '@/types'

export const KIND_ICON: Record<EntryKind, LucideIcon> = {
  npc: User,
  organization: Shield,
  place: Castle,
  quest: Scroll,
  loot: Gem,
  lore: BookOpen,
}

export interface PlaceNode {
  entry: LoreRead
  children: PlaceNode[]
}

const byTitle = (a: PlaceNode, b: PlaceNode) => a.entry.title.localeCompare(b.entry.title)

/** Places as a forest: roots have no parent, or a parent missing from the list. */
export function placeTree(entries: LoreRead[]): PlaceNode[] {
  const nodes = new Map<number, PlaceNode>()
  for (const entry of entries) if (entry.kind === 'place') nodes.set(entry.id, { entry, children: [] })
  const roots: PlaceNode[] = []
  for (const node of nodes.values()) {
    const parent = node.entry.parent_id == null ? undefined : nodes.get(node.entry.parent_id)
    ;(parent ? parent.children : roots).push(node)
  }
  const sort = (list: PlaceNode[]) => {
    list.sort(byTitle)
    list.forEach((n) => sort(n.children))
  }
  sort(roots)
  return roots
}

/** Id of the other end of a link seen from `entry` (null = the party). */
export const otherEnd = (link: LoreLink, entry: LoreRead) => (link.from_id === entry.id ? link.to_id : link.from_id)

export function endTitle(id: number | null, byId: Map<number, LoreRead>, t: TFunction) {
  return id == null ? t('campaign.compendium.party') : byId.get(id)?.title ?? '?'
}

export function nextQuestNumber(entries: LoreRead[]): number {
  return Math.max(0, ...entries.map((e) => e.quest_number ?? 0)) + 1
}
