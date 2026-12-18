import { formatLength, type UnitSystem } from '@/store/unitSettings'
import type { SpellFormData } from '@/pages/spells/SpellForm'
import type { ItemFormData } from '@/pages/inventory/itemMetadata'
import type { ItemBonus, Recharge } from '@/lib/itemMagic'
import type { Background2024Entry, Species2024Entry } from '@/lib/species'

export type CatalogKind =
  | 'spells' | 'spells-2024' | 'magic-items' | 'equipment' | 'races' | 'backgrounds' | 'feats' | 'monsters'
  | 'equipment-2024' | 'species-2024' | 'backgrounds-2024' | 'monsters-2024'
export type Lang = 'it' | 'en'
export interface LocalizedField { en: string; it?: string }

export interface BaseEntry {
  index: string
  name: LocalizedField
  [key: string]: unknown
}

export interface SpellEntry extends BaseEntry {
  level: number
  school: string
  casting_time: LocalizedField
  range_ft: number | null
  range_text: LocalizedField
  area: { type: string; size_ft: number } | null
  components: string[]
  material?: LocalizedField
  duration: LocalizedField
  concentration: boolean
  ritual: boolean
  desc: LocalizedField
  higher_level?: LocalizedField
  attack_type: 'ATK' | 'SAVE' | null
  save_ability: string | null
  damage_dice: string | null
  damage_type: string | null
  higher_levels_dice: string | null
  /** Classi che hanno l'incantesimo nel loro elenco (chiavi inglesi minuscole). */
  classes?: string[]
  /** Seconda parte del danno (Onda Distruttiva); tipi a scelta separati da «|». */
  extra_damage_dice?: string | null
  extra_damage_type?: string | null
  /** 'phb': fuori SRD, la descrizione è un nostro riassunto. */
  source?: 'srd' | 'phb'
  /** Nomi precedenti (solo ricerca). */
  aliases?: string[]
}

export interface EquipmentEntry extends BaseEntry {
  weight_lb: number
  // weapons
  damage_dice?: string
  damage_type?: string
  weapon_category?: 'simple' | 'martial'
  weapon_range?: 'melee' | 'ranged'
  properties?: string[]
  versatile_dice?: string | null
  range_ft?: number | null
  thrown_range_ft?: number | null
  // armor / shield
  armor_type?: 'light' | 'medium' | 'heavy' | 'shield'
  ac_value?: number
  strength_req?: number
  stealth_disadvantage?: boolean
}

export interface MagicItemEntry extends BaseEntry {
  rarity: string
  requires_attunement: boolean
  category: string
  desc: LocalizedField
  charges: { max: number; recharge: Recharge; recharge_dice: string | null } | null
  bonuses: ItemBonus[]
  granted_spells: { spell: string; charge_cost: number; slot_level?: number }[]
}

export interface MonsterAction {
  name: LocalizedField
  desc: LocalizedField
  attack_bonus: number | null
  damage_dice: string | null
  damage_type: string | null
}

export interface MonsterEntry extends BaseEntry {
  size: string
  type: string
  armor_class: number
  hit_points: number
  hit_dice?: string
  speed: Record<string, number>
  abilities: Record<string, number>
  skills?: Record<string, number>
  saves?: Record<string, number>
  challenge_rating: number
  traits: { name: LocalizedField; desc: LocalizedField }[]
  actions: MonsterAction[]
}

export interface KindEntries {
  spells: SpellEntry
  'spells-2024': SpellEntry
  'magic-items': MagicItemEntry
  equipment: EquipmentEntry
  races: BaseEntry
  backgrounds: BaseEntry
  feats: BaseEntry
  monsters: MonsterEntry
  'monsters-2024': MonsterEntry
  'equipment-2024': EquipmentEntry
  'species-2024': Species2024Entry
  'backgrounds-2024': Background2024Entry
}
export type CatalogEntry<K extends CatalogKind> = KindEntries[K]

const LOADERS: Record<CatalogKind, () => Promise<{ default: { items: unknown[] } }>> = {
  spells: () => import('@/data/srd/spells.json'),
  'spells-2024': () => import('@/data/srd/spells-2024.json'),
  'magic-items': () => import('@/data/srd/magic-items.json'),
  equipment: () => import('@/data/srd/equipment.json'),
  races: () => import('@/data/srd/races.json'),
  backgrounds: () => import('@/data/srd/backgrounds.json'),
  feats: () => import('@/data/srd/feats.json'),
  monsters: () => import('@/data/srd/monsters.json'),
  'monsters-2024': () => import('@/data/srd/monsters-2024.json'),
  'equipment-2024': () => import('@/data/srd/equipment-2024.json'),
  // I cataloghi 2024 usano `key` al posto di `index` (ricerca e chiavi React leggono `index`).
  'species-2024': () => import('@/data/srd/species-2024.json')
    .then((m) => ({ default: { items: m.default.map((e) => ({ ...e, index: e.key })) } })),
  'backgrounds-2024': () => import('@/data/srd/backgrounds-2024.json')
    .then((m) => ({ default: { items: m.default.items.map((e) => ({ ...e, index: e.key })) } })),
}

const cache = new Map<CatalogKind, Promise<unknown[]>>()

export function loadCatalog<K extends CatalogKind>(kind: K): Promise<CatalogEntry<K>[]> {
  let p = cache.get(kind)
  if (!p) {
    p = LOADERS[kind]().then((m) => m.default.items)
    cache.set(kind, p)
  }
  return p as Promise<CatalogEntry<K>[]>
}

/** it falls back to en (flagged) when the translation is missing. */
export function localized(
  field: LocalizedField | null | undefined,
  lang: Lang,
): { text: string; fallback: boolean } {
  if (!field) return { text: '', fallback: false }
  if (lang === 'it') {
    return field.it ? { text: field.it, fallback: false } : { text: field.en, fallback: true }
  }
  return { text: field.en, fallback: false }
}

const norm = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

/** Accent/case-insensitive match on the name in both languages (and the index). */
export function searchCatalog<E extends BaseEntry>(entries: E[], query: string, _lang?: Lang): E[] {
  const q = norm(query.trim())
  if (!q) return entries
  return entries.filter((e) =>
    norm(e.name.en).includes(q) || norm(e.name.it ?? '').includes(q) || e.index.includes(q)
    || (Array.isArray(e.aliases) && e.aliases.some((a: string) => norm(a).includes(q))))
}

/** Catalogo incantesimi dell'edizione del personaggio. */
export const spellCatalogKind = (edition: '2014' | '2024'): 'spells' | 'spells-2024' =>
  edition === '2024' ? 'spells-2024' : 'spells'

/** Catalogo mostri dell'edizione del personaggio (forme, famigli, compagni): SRD 5.1 o SRD 5.2 (D-057). */
export const monsterCatalogKind = (edition: string): 'monsters' | 'monsters-2024' =>
  edition === '2024' ? 'monsters-2024' : 'monsters'

/** Catalogo dell'equipaggiamento dell'edizione del personaggio. */
export const equipmentCatalogKind = (edition: '2014' | '2024'): 'equipment' | 'equipment-2024' =>
  edition === '2024' ? 'equipment-2024' : 'equipment'

/** Catalogo dell'edizione; nel 2024 gli incantesimi che mancano (rinominati, solo 2014) vengono dal 2014. */
export async function loadSpellCatalog(edition: '2014' | '2024'): Promise<SpellEntry[]> {
  const y14 = await loadCatalog('spells')
  if (edition !== '2024') return y14
  const y24 = await loadCatalog('spells-2024')
  const have = new Set(y24.map((e) => e.index))
  return [...y24, ...y14.filter((e) => !have.has(e.index))]
}

const AREA_LABEL: Record<string, LocalizedField> = {
  sphere: { en: 'sphere', it: 'sfera' },
  cone: { en: 'cone', it: 'cono' },
  cube: { en: 'cube', it: 'cubo' },
  line: { en: 'line', it: 'linea' },
  cylinder: { en: 'cylinder', it: 'cilindro' },
  square: { en: 'square', it: 'quadrato' },
  emanation: { en: 'emanation', it: 'emanazione' },
}

export function spellToForm(
  e: SpellEntry,
  lang: Lang,
  unitSystem: UnitSystem,
): Partial<SpellFormData> {
  let range = e.range_ft != null ? formatLength(e.range_ft, unitSystem) : localized(e.range_text, lang).text
  if (e.area) {
    const kind = AREA_LABEL[e.area.type]?.[lang] ?? e.area.type
    range += ` (${kind} ${formatLength(e.area.size_ft, unitSystem)})`
  }
  const mat = e.material ? localized(e.material, lang).text.replace(/\.$/, '') : ''
  const comps = e.components.join(', ') + (mat && e.components.includes('M') ? ` (${mat})` : '')
  return {
    name: localized(e.name, lang).text,
    level: String(e.level),
    description: localized(e.desc, lang).text,
    casting_time: localized(e.casting_time, lang).text,
    range_area: range,
    components: comps,
    duration: localized(e.duration, lang).text,
    is_concentration: e.concentration,
    is_ritual: e.ritual,
    higher_level: localized(e.higher_level, lang).text,
    damage_dice: e.damage_dice ?? '',
    damage_type: e.damage_type ?? '',
    // Spells with damage but no attack_type (magic missile, sleep) stay "none".
    attack_save: e.attack_type ?? '',
    school: e.school,
    srd_index: e.index,
    higher_levels_dice: e.damage_dice ? e.higher_levels_dice ?? '' : '',
    extra_damage_dice: e.extra_damage_dice ?? '',
    extra_damage_type: e.extra_damage_type ?? '',
  }
}

interface UpcastRule { dice?: string; step?: number; maxExtra?: number; both?: boolean }

/** Scalate che «+NdM per livello» non dice, per edizione: mirror di _UPCAST in api/routers/spells.py. */
const UPCAST_RULES: Record<string, Partial<Record<'2014' | '2024', UpcastRule>>> = {
  'spiritual-weapon': { '2014': { dice: '1d8', step: 2 } },
  'flame-blade': { '2014': { dice: '1d6', step: 2 } },
  'hail-of-thorns': { '2014': { maxExtra: 5 } },
  sleep: { '2014': { dice: '2d8' } },
  'flame-strike': { '2024': { both: true } },
  'jallarzis-storm-of-radiance': { '2024': { both: true } },
}

/** I dadi in più valgono anche per la seconda parte del danno (Colonna di fiamme 2024). */
export const upcastBoth = (srdIndex: string | null | undefined, edition: '2014' | '2024' = '2014'): boolean =>
  !!UPCAST_RULES[srdIndex ?? '']?.[edition]?.both

/**
 * Extra dice the server adds automatically for casting above the spell's level
 * (mirror of roll_damage in api/routers/spells.py: same sides only).
 */
export function upcastExtraDice(
  spell: { level: number; srd_index?: string | null; higher_levels_dice?: string | null; rays?: number | null },
  castingLevel: number,
  baseSides: number,
  edition: '2014' | '2024' = '2014',
): number {
  const rule = UPCAST_RULES[spell.srd_index ?? '']?.[edition] ?? {}
  // Con più raggi (Raggio Rovente) lo slot più alto dà raggi, non dadi.
  // Il bonus opzionale (Dardo incantato: 1d4+1) non cambia il numero di dadi.
  const m = /^(\d+)d(\d+)([+-]\d+)?$/.exec((rule.dice ?? spell.higher_levels_dice)?.trim() ?? '')
  if (!m || spell.level < 1 || spell.rays || Number(m[2]) !== baseSides) return 0
  const gained = Number(m[1]) * Math.floor(Math.max(0, castingLevel - spell.level) / (rule.step ?? 1))
  return Math.min(gained, rule.maxExtra ?? gained)
}

/** Localised labels for the range note, supplied by the caller (i18n lives in the locale files). */
export interface RangeLabels { range: string; thrown: string }

export function equipmentToForm(
  e: EquipmentEntry,
  lang: Lang,
  unitSystem: UnitSystem,
  labels: RangeLabels,
): Partial<ItemFormData> {
  const base = {
    name: localized(e.name, lang).text,
    weight: String(e.weight_lb),
    extra_meta: { srd_index: e.index },
  }
  if (e.armor_type === 'shield') {
    return { ...base, item_type: 'shield', ac_bonus: String(e.ac_value ?? 2) }
  }
  if (e.armor_type) {
    return {
      ...base, item_type: 'armor', armor_type: e.armor_type, ac_value: String(e.ac_value ?? 10),
      stealth_disadvantage: !!e.stealth_disadvantage, strength_req: String(e.strength_req ?? 0),
    }
  }
  const notes = [
    e.range_ft && e.weapon_range === 'ranged' ? `${labels.range}: ${formatLength(e.range_ft, unitSystem)}` : '',
    e.thrown_range_ft ? `${labels.thrown}: ${formatLength(e.thrown_range_ft, unitSystem)}` : '',
  ].filter(Boolean)
  return {
    ...base, item_type: 'weapon',
    // la Rete non fa danno: niente dado inventato; la Cerbottana resta «1» fisso, che un critico non raddoppia
    damage_dice: e.damage_dice ?? '',
    damage_type: `dmg_${e.damage_type ?? 'slashing'}`,
    weapon_type: e.weapon_range ?? 'melee',
    properties: e.properties ?? [],
    versatile_dice: e.versatile_dice ?? '',
    weapon_category: e.weapon_category ?? '',
    description: notes.join(' · '),
  }
}

const MAGIC_ITEM_TYPE: Record<string, ItemFormData['item_type']> = {
  weapon: 'weapon', armor: 'armor', ammunition: 'ammunition', potion: 'consumable', scroll: 'consumable',
  ring: 'accessory', 'wondrous-items': 'accessory',
}

/** Contenitori magici del catalogo: capienza in lb (null = illimitata); il contenuto non pesa. */
const MAGIC_CONTAINERS: Record<string, { capacity_lb: number | null; quick_access?: boolean }> = {
  'bag-of-holding': { capacity_lb: 500 },
  'handy-haversack': { capacity_lb: 120 },
  'portable-hole': { capacity_lb: null },
  'efficient-quiver': { capacity_lb: null, quick_access: true },
}

export function magicItemToForm(
  e: MagicItemEntry,
  lang: Lang,
  spells: SpellEntry[] = [],
): Partial<ItemFormData> {
  let bonuses = e.bonuses
  let magic_bonus = ''
  if (e.category === 'weapon') {
    // Generic "Weapon, +N" entries carry equal attack+damage bonuses: that is the weapon's magic_bonus.
    const atk = bonuses.find((b) => b.target === 'attack')
    if (atk && bonuses.some((b) => b.target === 'damage' && b.value === atk.value)) {
      magic_bonus = String(atk.value)
      bonuses = bonuses.filter((b) => b.target !== 'attack' && b.target !== 'damage')
    }
  }
  const granted_spells = e.granted_spells.map((g) => {
    const sp = spells.find((s) => s.index === g.spell)
    return {
      name: sp ? localized(sp.name, lang).text : g.spell,
      level: sp?.level ?? 1,
      charges_cost: g.charge_cost,
      is_concentration: !!sp?.concentration,
      duration: sp ? localized(sp.duration, lang).text : null,
      srd_index: g.spell,
      ...(g.slot_level ? { slot_level: g.slot_level } : {}),
    }
  })
  return {
    name: localized(e.name, lang).text,
    item_type: MAGIC_ITEM_TYPE[e.category] ?? 'generic',
    description: localized(e.desc, lang).text,
    ...(e.category === 'potion' || e.category === 'scroll' ? { subtype: e.category } : {}),
    is_magic: true,
    rarity: e.rarity.replace(' ', '_') as ItemFormData['rarity'],
    requires_attunement: e.requires_attunement,
    magic_bonus,
    bonuses,
    charges: e.charges
      ? { max: e.charges.max, current: e.charges.max, recharge: e.charges.recharge, recharge_amount: e.charges.recharge_dice ?? 'all' }
      : null,
    granted_spells,
    extra_meta: { srd_index: e.index, ...(MAGIC_CONTAINERS[e.index] ? { container: { counts_weight: false, quick_access: false, ...MAGIC_CONTAINERS[e.index] } } : {}) },
  }
}
