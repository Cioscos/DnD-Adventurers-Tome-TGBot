import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { classLabel } from '@/lib/classLabel'
import { m, AnimatePresence } from 'framer-motion'
import { Plus, Minus, Pencil, Trash2, RotateCcw, FilterX } from 'lucide-react'
import { GiLightningTrio as Zap, GiAura } from 'react-icons/gi'
import { api } from '@/api/client'
import Layout from '@/components/Layout'
import Sheet from '@/components/ui/Sheet'
import ConfirmSheet from '@/components/ui/ConfirmSheet'
import Button from '@/components/ui/Button'
import ExpandChevron from '@/components/ui/ExpandChevron'
import Pressable from '@/components/ui/Pressable'
import IconButton from '@/components/ui/IconButton'
import UsesEditSheet from '@/components/ui/UsesEditSheet'
import Input from '@/components/ui/Input'
import ChipSelect from '@/components/ui/ChipSelect'
import SwitchToggle from '@/components/ui/SwitchToggle'
import { LEDGER_TITLE, ledgerEntry } from '@/styles/ledger'
import { showUndoToast } from '@/components/ui/UndoToast'
import ScrollArea from '@/components/ScrollArea'
import FilterChip from '@/components/ui/FilterChip'
import FilterRow from '@/components/ui/FilterRow'
import EmptyState from '@/components/ui/EmptyState'
import CustomResourceCounter from '@/components/homebrew/CustomResourceCounter'
import { haptic } from '@/auth/telegram'
import { isUnlimitedFeature } from '@/lib/abilityUses'
import { ritualsMissing } from '@/lib/feats'
import type { Ability, ActionType } from '@/types'
import type { HomebrewResource } from '@/lib/homebrew/types'
import AbilitiesSkeleton from '@/components/skeletons/AbilitiesSkeleton'
import FeatPickerSheet from '@/components/character/FeatPickerSheet'
import FeatOptionsSheet from '@/components/character/FeatOptionsSheet'

type AddForm = { name: string; description: string; max_uses: string; is_passive: boolean; restoration_type: string; action_type: ActionType | '' }
const emptyForm: AddForm = { name: '', description: '', max_uses: '', is_passive: false, restoration_type: 'long_rest', action_type: '' }

// Sopra questa soglia gli usi si gestiscono con lo stepper numerico invece dei
// pallini (es. Imposizione delle Mani = 5×livello, Punti Ki/Stregoneria alti).
const PIP_THRESHOLD = 10

// Smart-default lookup: 5e ability names → expected restoration cadence.
// User can always override via the select; this only sets the initial value
// so common picks like "Action Surge" don't require an extra tap.
const SHORT_REST_HINTS = [
  'action surge', 'second wind', 'ki', 'ki points', 'channel divinity',
  'wind rush', 'arcane recovery', 'martial arts', 'flurry of blows',
  'patient defense', 'step of the wind', 'tide of chaos', 'wild shape',
  'bardic inspiration', 'song of rest', 'fontana di magia',
  'recupero magico', 'incanalare la divinità', 'azione impetuosa',
  'secondo fiato', 'punti ki', 'forma selvatica', 'ispirazione bardica',
  'stunning strike', 'colpo stordente', 'deflect missiles', 'deviare proiettili',
  'difesa attenta', 'passo del vento',
] as const

const MANUAL_HINTS = [
  'lucky', 'fortuna', 'inspiration', 'ispirazione eroica', 'heroic inspiration',
] as const

function detectRestoration(name: string): string {
  const lower = name.trim().toLowerCase()
  if (!lower) return 'long_rest'
  if (SHORT_REST_HINTS.some((h) => lower.includes(h))) return 'short_rest'
  if (MANUAL_HINTS.some((h) => lower.includes(h))) return 'manual'
  return 'long_rest'
}

const ACTION_TYPES = ['action', 'bonus_action', 'reaction', 'free', 'special'] as const

function abilityToForm(ab: Ability): AddForm {
  return {
    name: ab.name,
    description: ab.description ?? '',
    max_uses: ab.max_uses != null ? String(ab.max_uses) : '',
    is_passive: ab.is_passive,
    restoration_type: ab.restoration_type,
    action_type: ab.action_type ?? '',
  }
}

export default function Abilities() {
  const { id } = useParams<{ id: string }>()
  const charId = Number(id)
  const { t } = useTranslation()
  const qc = useQueryClient()
  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState<AddForm>(emptyForm)
  const [expanded, setExpanded] = useState<number | null>(null)
  const [confirmFeatId, setConfirmFeatId] = useState<number | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<Ability | null>(null)
  const [featPickerOpen, setFeatPickerOpen] = useState(false)
  const [featOptions, setFeatOptions] = useState<Ability | null>(null)
  const [editingAbility, setEditingAbility] = useState<Ability | null>(null)
  const [wizardStep, setWizardStep] = useState<'basics' | 'details'>('basics')
  // Editor descrizione-only per le feature di classe (struttura bloccata: si può
  // cambiare solo la descrizione, via PATCH { description }).
  const [descFeature, setDescFeature] = useState<Ability | null>(null)
  const [descDraft, setDescDraft] = useState('')
  // Set manuale degli usi (stepper numerico > soglia pip): tap sul numero
  // apre l'editor invece di richiedere N tap su −/+.
  const [usesEditAbility, setUsesEditAbility] = useState<Ability | null>(null)
  // Filtri a chips: multi-selezione: unione fra chip della stessa dimensione,
  // intersezione fra dimensioni diverse (set vuoto = nessun vincolo).
  const [classFilter, setClassFilter] = useState<Set<number>>(() => new Set())
  const [typeFilter, setTypeFilter] = useState<Set<'passive' | 'active'>>(() => new Set())
  const [restFilter, setRestFilter] = useState<Set<string>>(() => new Set())

  const toggleClass = (id: number) =>
    setClassFilter((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  const toggleType = (key: 'passive' | 'active') =>
    setTypeFilter((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  const toggleRest = (key: string) =>
    setRestFilter((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  const clearFilters = () => {
    setClassFilter(new Set())
    setTypeFilter(new Set())
    setRestFilter(new Set())
  }

  const { data: char } = useQuery({
    queryKey: ['character', charId],
    queryFn: () => api.characters.get(charId),
  })

  // Homebrew resources spawned by ResourceDef entries in installed rules.
  // Cache key is shared across the app (e.g. Conditions page may surface the
  // same resources for "depleted" CTAs later) so we don't refetch redundantly.
  const { data: resources } = useQuery({
    queryKey: ['homebrew-resources', charId],
    queryFn: () => api.homebrew.listResources(charId),
  })

  // +/- and restore all funnel through PATCH /resources/{id} (server clamps).
  // Optimistic-ish: we splice the returned row into the cached list rather
  // than invalidating, so the counter updates without a flicker.
  const resourceMutation = useMutation({
    mutationFn: ({ resourceId, current }: { resourceId: number; current: number }) =>
      api.homebrew.patchResource(charId, resourceId, current),
    onSuccess: (updated) => {
      // Strip the transient `homebrew_notifications` queue (already surfaced as a
      // toast by the global MutationCache) so the cached row matches the list
      // shape, where that field is always absent (#36).
      const { homebrew_notifications: _omit, ...row } = updated
      qc.setQueryData<HomebrewResource[]>(['homebrew-resources', charId], (prev) =>
        (prev ?? []).map((r) => (r.id === row.id ? row : r)),
      )
    },
  })

  const addMutation = useMutation({
    mutationFn: () =>
      api.abilities.add(charId, {
        name: form.name.trim(),
        description: form.description.trim() || undefined,
        max_uses: form.max_uses !== '' ? Number(form.max_uses) : undefined,
        uses: form.max_uses !== '' ? Number(form.max_uses) : undefined,
        is_passive: form.is_passive,
        is_active: !form.is_passive,
        restoration_type: form.restoration_type,
        action_type: form.action_type || undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['character', charId] })
      closeForm()
      haptic.success()
    },
  })

  const updateMutation = useMutation({
    mutationFn: () =>
      api.abilities.update(charId, editingAbility!.id, {
        name: form.name.trim(),
        description: form.description.trim() || undefined,
        max_uses: form.max_uses !== '' ? Number(form.max_uses) : undefined,
        is_passive: form.is_passive,
        is_active: !form.is_passive,
        restoration_type: form.restoration_type,
        action_type: form.action_type || null,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['character', charId] })
      closeForm()
      haptic.success()
    },
  })

  const usesMutation = useMutation({
    mutationFn: ({ abilityId, uses }: { abilityId: number; uses: number }) =>
      api.abilities.update(charId, abilityId, { uses }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['character', charId] }),
  })

  // Spendere un uso dalla pagina si può annullare: un tocco sbagliato non lo perde (T14)
  const spendUse = (ab: Ability, current: number) => {
    if (current <= 0) return
    usesMutation.mutate({ abilityId: ab.id, uses: current - 1 }, {
      onSuccess: () => showUndoToast({
        message: t('character.quick_actions.ability_used_toast', { name: ab.name, current: current - 1, max: ab.max_uses ?? 0 }),
        actionLabel: t('character.quick_actions.undo'),
        onUndo: () => usesMutation.mutate({ abilityId: ab.id, uses: current }),
      }),
    })
  }

  const deleteMutation = useMutation({
    mutationFn: (abilityId: number) => api.abilities.remove(charId, abilityId),
    onSuccess: () => {
      setDeleteTarget(null)
      qc.invalidateQueries({ queryKey: ['character', charId] })
      haptic.success()
    },
  })

  const removeFeatMutation = useMutation({
    mutationFn: (abilityId: number) => api.choices.removeFeat(charId, abilityId),
    onSuccess: (updated) => {
      qc.setQueryData(['character', charId], updated)
      qc.invalidateQueries({ queryKey: ['homebrew-rules', charId] })
      setConfirmFeatId(null)
      haptic.success()
    },
  })

  // Solo la descrizione: consentito anche sulle feature di classe (il backend
  // blocca nome/max/restoration con 409, ma accetta description).
  const descriptionMutation = useMutation({
    mutationFn: ({ abilityId, description }: { abilityId: number; description: string }) =>
      api.abilities.update(charId, abilityId, { description }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['character', charId] })
      setDescFeature(null)
      haptic.success()
    },
  })

  function openAdd() {
    setEditingAbility(null)
    setForm(emptyForm)
    setWizardStep('basics')
    setShowAdd(true)
  }

  function openEdit(ab: Ability) {
    setEditingAbility(ab)
    setForm(abilityToForm(ab))
    setWizardStep('basics')
    setShowAdd(true)
  }

  function openDescEdit(ab: Ability) {
    setDescFeature(ab)
    setDescDraft(ab.description ?? '')
  }

  function closeForm() {
    setShowAdd(false)
    setEditingAbility(null)
    setForm(emptyForm)
    setWizardStep('basics')
  }

  function submitForm() {
    // Client-side validation: max_uses must be a non-negative integer when set.
    // Pydantic validates on the backend too, but failing fast here gives the user
    // an immediate signal instead of a generic API error.
    if (form.max_uses !== '') {
      const n = Number(form.max_uses)
      if (!Number.isFinite(n) || n < 0 || !Number.isInteger(n)) {
        haptic.error()
        return
      }
    }
    if (editingAbility) {
      updateMutation.mutate()
    } else {
      addMutation.mutate()
    }
  }

  if (!char) {
    return (
      <Layout title={t('character.abilities.title')} backTo={`/char/${charId}`} group="skills" page="abilities">
        <AbilitiesSkeleton />
      </Layout>
    )
  }

  const abilities: Ability[] = char.abilities ?? []
  const isPending = addMutation.isPending || updateMutation.isPending

  // Mappa classId -> nome classe, per il badge sulle feature auto-generate.
  const classNameById = new Map<number, string>(
    (char.classes ?? []).map((c) => [c.id, classLabel(t, c.class_name)]),
  )

  // Opzioni di filtro derivate dai dati (niente hardcoded). Una dimensione si
  // mostra solo con >= 2 valori distinti: filtrare su un'unica opzione è inutile.
  const classOptions = Array.from(
    abilities.reduce((acc, a) => {
      if (a.source_class_id != null) acc.set(a.source_class_id, (acc.get(a.source_class_id) ?? 0) + 1)
      return acc
    }, new Map<number, number>()),
  ).map(([id, count]) => ({ id, name: classNameById.get(id) ?? String(id), count }))

  const typeOptions = (['passive', 'active'] as const)
    .map((key) => ({ key, count: abilities.filter((a) => (a.is_passive ? 'passive' : 'active') === key).length }))
    .filter((o) => o.count > 0)

  // Il tipo di recupero è significativo solo per le abilità con usi limitati.
  const restOptions = (['long_rest', 'short_rest', 'manual'] as const)
    .map((key) => ({ key, count: abilities.filter((a) => a.max_uses != null && a.restoration_type === key).length }))
    .filter((o) => o.count > 0)

  const showClassRow = classOptions.length >= 2
  const showTypeRow = typeOptions.length >= 2
  const showRestRow = restOptions.length >= 2
  const showFilterBar = showClassRow || showTypeRow || showRestRow
  const hasActiveFilter = classFilter.size > 0 || typeFilter.size > 0 || restFilter.size > 0

  const matchesFilters = (a: Ability): boolean => {
    if (classFilter.size > 0 && !(a.source_class_id != null && classFilter.has(a.source_class_id))) return false
    if (typeFilter.size > 0 && !typeFilter.has(a.is_passive ? 'passive' : 'active')) return false
    if (restFilter.size > 0 && !(a.max_uses != null && restFilter.has(a.restoration_type))) return false
    return true
  }

  const filtered = abilities.filter(matchesFilters)
  const classFeatures = filtered.filter((a) => a.is_class_feature)
  const manualAbilities = filtered.filter((a) => !a.is_class_feature)
  const noFilterResults = hasActiveFilter && filtered.length === 0

  function renderAbility(ab: Ability) {
    const isOpen = expanded === ab.id
    const hasUses = ab.max_uses != null
    const max = ab.max_uses ?? 0
    const current = ab.uses ?? 0
    const isDepleted = hasUses && current === 0
    const usePips = hasUses && max <= PIP_THRESHOLD
    // Tratti di specie 2024: riga di catalogo senza classe, la sincronizzazione la ricrea (niente elimina).
    const isSpecies = ab.source_class_id == null && (ab.feature_key ?? '').startsWith('species.')
    const className = ab.source_class_id != null ? classNameById.get(ab.source_class_id)
      : isSpecies ? t('character.abilities.species_badge') : undefined

    return (
      <m.div
        key={ab.id}
        layout
        className={ledgerEntry(isOpen)}
      >
        <Pressable
          className={`my-[3px] w-full min-h-[48px] flex items-center gap-2 py-2 text-left ${isOpen ? 'px-3' : 'px-1'}`}
          onClick={() => setExpanded(isOpen ? null : ab.id)}
          whileTap={{ scale: 0.995 }}
        >
          <span className={`flex-1 min-w-0 font-body font-semibold text-sm truncate ${isDepleted ? 'text-dnd-text-faint' : 'text-dnd-text'}`}>
            {ab.name}
          </span>
          <div className="flex gap-2 items-center shrink-0 text-xs font-body text-dnd-text-muted">
            {className && <span>{className}</span>}
            {ab.feat_status === 'incomplete' ? (
              <span className="text-dnd-gold-bright">{t('character.feats.complete')}</span>
            ) : ab.feat_status === 'other_edition' ? (
              <span className="text-dnd-text-faint">{t('character.abilities.inactive_feat')}</span>
            ) : (
              <span>{ab.is_passive ? t('character.abilities.passive') : t('character.abilities.active')}</span>
            )}
            {hasUses && (
              <span className="font-mono font-bold tabular-nums">
                {current}/{max}
              </span>
            )}
            {isUnlimitedFeature(ab) && <span>{t('character.abilities.unlimited')}</span>}
            {ab.dc != null && <span data-testid="ability-dc" className="font-mono font-bold tabular-nums">{t('character.abilities.dc', { dc: ab.dc })}</span>}
          </div>
          <ExpandChevron open={isOpen} />
        </Pressable>

        <AnimatePresence initial={false}>
          {isOpen && (
            <m.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.22 }}
            >
              <div className="px-3 pb-3 space-y-3 border-t border-dnd-gold-dim/15">
                {ab.description ? (
                  <p className="text-xs text-dnd-text mt-2.5 whitespace-pre-wrap leading-relaxed font-body italic">
                    {ab.description}
                  </p>
                ) : (
                  <p className="text-xs text-dnd-text-faint/60 mt-2 italic font-body">—</p>
                )}

                {ab.feat_status === 'incomplete' && (
                  <div className="space-y-2">
                    <p className="text-xs font-body text-dnd-text-muted">{t('character.feats.incomplete_hint')}</p>
                    <Button variant="primary" size="sm" onClick={() => setFeatOptions(ab)}>
                      {t('character.feats.complete')}
                    </Button>
                  </div>
                )}
                {ritualsMissing(ab, char?.total_level ?? 1) > 0 && (
                  <div className="space-y-2">
                    <p className="text-xs font-body text-dnd-text-muted">
                      {t('character.feats.rituals_more_hint', { n: ritualsMissing(ab, char?.total_level ?? 1) })}
                    </p>
                    <Button variant="primary" size="sm" onClick={() => setFeatOptions(ab)}>
                      {t('character.feats.complete')}
                    </Button>
                  </div>
                )}
                {ab.feature_key === 'feat.2024_weapon_master' && ab.feat_status === 'active' && (
                  <div className="space-y-2">
                    <p className="text-xs font-body text-dnd-text-muted">{t('character.feats.mastery_swap_hint')}</p>
                    <Button variant="primary" size="sm" onClick={() => setFeatOptions(ab)}>
                      {t('character.feats.mastery_swap')}
                    </Button>
                  </div>
                )}
                {ab.feat_status === 'other_edition' && (
                  <p className="text-xs font-body text-dnd-text-muted">{t('character.feats.other_edition')}</p>
                )}

                {hasUses && (
                  <div className="flex items-center gap-1.5 text-xs text-dnd-text-muted font-cinzel uppercase tracking-widest">
                    <RotateCcw size={11} />
                    <span>
                      {t('character.abilities.restoration_label')}:{' '}
                      {t(`character.abilities.restoration_short.${ab.restoration_type}`, {
                        defaultValue: t(`character.abilities.restoration.${ab.restoration_type}`, { defaultValue: ab.restoration_type }),
                      })}
                    </span>
                  </div>
                )}

                {/* T14: −/+ espliciti (spendere chiede un tocco su «−», con Annulla); i pallini solo mostrano: pieno = disponibile */}
                {hasUses && (
                  <div className="flex items-center gap-3">
                    <IconButton
                      icon={<Minus size={16} />}
                      aria-label={t('character.abilities.spend_use')}
                      onClick={() => spendUse(ab, current)}
                      loading={usesMutation.isPending && usesMutation.variables?.abilityId === ab.id}
                      disabled={current <= 0}
                      haptic="none"
                      className="rounded-lg border border-dnd-border"
                    />
                    <Pressable
                      className="flex-1 text-center rounded-lg py-1 border border-transparent
                                 hover:border-dnd-gold-dim/40 transition-colors"
                      onClick={() => setUsesEditAbility(ab)}
                      whileTap={{ scale: 0.97 }}
                      aria-label={t('character.abilities.set_uses_title')}
                    >
                      {usePips ? (
                        <span data-testid="ability-pips" className="flex flex-wrap justify-center gap-1.5 py-1">
                          {Array.from({ length: max }).map((_, i) => (
                            <span key={i} className={`h-4 w-4 rounded-full border-2 ${i < current ? 'border-dnd-gold-bright bg-dnd-gold' : 'border-dnd-gold-dim'}`} />
                          ))}
                        </span>
                      ) : (
                        <p className="text-lg font-display font-black text-dnd-gold-bright">
                          <span className="font-mono">{current}</span>
                          <span className="text-sm text-dnd-text-muted"> / {max}</span>
                        </p>
                      )}
                      <p className="text-xs font-cinzel uppercase tracking-widest text-dnd-text-faint tabular-nums">
                        {usePips ? t('character.abilities.uses_available', { current, max }) : t('character.abilities.tap_to_edit')}
                      </p>
                    </Pressable>
                    <IconButton
                      icon={<Plus size={16} />}
                      aria-label={t('character.abilities.restore_use')}
                      onClick={() => usesMutation.mutate({ abilityId: ab.id, uses: Math.min(max, current + 1) })}
                      loading={usesMutation.isPending && usesMutation.variables?.abilityId === ab.id}
                      disabled={current >= max}
                      haptic="none"
                      className="rounded-lg border border-dnd-border"
                    />
                  </div>
                )}

                {/* Le feature di classe hanno struttura bloccata: niente modifica/elimina */}
                {ab.is_class_feature || isSpecies ? (
                  <div className="pt-1 border-t border-dnd-gold-dim/15 space-y-2">
                    <p className="text-xs text-dnd-text-faint/70 italic font-body">
                      {t(isSpecies ? 'character.abilities.species_feature_locked' : 'character.abilities.class_feature_locked')}
                    </p>
                    <Button variant="secondary" size="sm" onClick={() => openDescEdit(ab)} icon={<Pencil size={12} />}>
                      {t('character.abilities.edit_description')}
                    </Button>
                  </div>
                ) : (
                  <div className="flex gap-2 pt-1 border-t border-dnd-gold-dim/15">
                    <Button variant="secondary" size="sm" onClick={() => openEdit(ab)} icon={<Pencil size={12} />}>
                      {t('character.abilities.edit')}
                    </Button>
                    {(ab.feature_key ?? '').startsWith('feat.') ? (
                      <div className="flex-1 space-y-1">
                        {confirmFeatId === ab.id && (
                          <p className="text-xs text-dnd-text-muted font-body">
                            {t('character.level_choice.remove_warning')}
                          </p>
                        )}
                        <Button
                          variant="danger"
                          size="sm"
                          onClick={() =>
                            confirmFeatId === ab.id ? removeFeatMutation.mutate(ab.id) : setConfirmFeatId(ab.id)
                          }
                          loading={removeFeatMutation.isPending && removeFeatMutation.variables === ab.id}
                          icon={<Trash2 size={12} />}
                        >
                          {confirmFeatId === ab.id
                            ? t('character.level_choice.remove_confirm')
                            : t('character.level_choice.remove')}
                        </Button>
                      </div>
                    ) : (
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => setDeleteTarget(ab)}
                        icon={<Trash2 size={12} />}
                      >
                        {t('common.delete')}
                      </Button>
                    )}
                  </div>
                )}
              </div>
            </m.div>
          )}
        </AnimatePresence>
      </m.div>
    )
  }

  return (
    <Layout title={t('character.abilities.title')} backTo={`/char/${charId}`} group="skills" page="abilities">
      <Button
        variant="primary"
        size="lg"
        fullWidth
        onClick={openAdd}
        icon={<Plus size={18} />}
        haptic="medium"
      >
        {t('character.abilities.add')}
      </Button>
      {char && (
        <Button variant="secondary" size="lg" fullWidth onClick={() => setFeatPickerOpen(true)} icon={<Plus size={18} />}>
          {t('character.feats.add')}
        </Button>
      )}

      {abilities.length === 0 && (
        <EmptyState
          icon={<Zap size={32} />}
          title={t('common.none')}
          hint={t('character.abilities.empty_hint')}
          action={{
            label: t('character.abilities.add'),
            onClick: openAdd,
            icon: <Plus size={14} />,
          }}
        />
      )}

      {showFilterBar && (
        <div className="space-y-2">
          {showClassRow && (
            <FilterRow label={t('character.abilities.filters.class')}>
              {classOptions.map((o) => (
                <FilterChip
                  key={o.id}
                  tone="gold"
                  label={o.name}
                  count={o.count}
                  selected={classFilter.has(o.id)}
                  onToggle={() => toggleClass(o.id)}
                />
              ))}
            </FilterRow>
          )}
          {showTypeRow && (
            <FilterRow label={t('character.abilities.filters.type')}>
              {typeOptions.map((o) => (
                <FilterChip
                  key={o.key}
                  tone="arcane"
                  label={t(`character.abilities.${o.key}`)}
                  count={o.count}
                  selected={typeFilter.has(o.key)}
                  onToggle={() => toggleType(o.key)}
                />
              ))}
            </FilterRow>
          )}
          {showRestRow && (
            <FilterRow label={t('character.abilities.filters.restoration')}>
              {restOptions.map((o) => (
                <FilterChip
                  key={o.key}
                  tone="neutral"
                  label={t(`character.abilities.restoration.${o.key}`)}
                  count={o.count}
                  selected={restFilter.has(o.key)}
                  onToggle={() => toggleRest(o.key)}
                />
              ))}
            </FilterRow>
          )}
          {hasActiveFilter && (
            <div className="flex justify-end">
              <Button
                variant="ghost"
                size="sm"
                icon={<FilterX size={12} />}
                haptic="light"
                onClick={clearFilters}
              >
                {t('character.abilities.filters.clear')}
              </Button>
            </div>
          )}
        </div>
      )}

      <ScrollArea>
        {noFilterResults ? (
          <EmptyState
            icon={<Zap size={32} />}
            title={t('character.abilities.filters.no_results')}
            action={{
              label: t('character.abilities.filters.clear'),
              onClick: clearFilters,
              icon: <FilterX size={14} />,
            }}
          />
        ) : (
          <div className="space-y-5">
            {classFeatures.length > 0 && (
              <section>
                <h3 className={`border-b border-dnd-border pb-1 pl-1 ${LEDGER_TITLE}`}>
                  {t('character.abilities.class_features_section')}
                </h3>
                {classFeatures.map(renderAbility)}
              </section>
            )}
            {manualAbilities.length > 0 && (
              <section>
                <h3 className={`border-b border-dnd-border pb-1 pl-1 ${LEDGER_TITLE}`}>
                  {t('character.abilities.custom_section')}
                </h3>
                {manualAbilities.map(renderAbility)}
              </section>
            )}
          </div>
        )}
      </ScrollArea>

      {resources && resources.length > 0 && (
        <section className="mt-3">
          <h3 className={`mb-2 pl-1 ${LEDGER_TITLE}`}>
            {t('character.homebrew.resources.section_title')}
          </h3>
          <div className="space-y-2">
            {resources.map((r) => (
              <CustomResourceCounter
                key={r.id}
                resource={r}
                onDecrement={() =>
                  resourceMutation.mutate({
                    resourceId: r.id,
                    current: Math.max(0, r.current - 1),
                  })
                }
                onIncrement={() =>
                  resourceMutation.mutate({
                    resourceId: r.id,
                    current: Math.min(r.max, r.current + 1),
                  })
                }
                onRestore={() =>
                  resourceMutation.mutate({ resourceId: r.id, current: r.max })
                }
                isPending={resourceMutation.isPending && resourceMutation.variables?.resourceId === r.id}
              />
            ))}
          </div>
        </section>
      )}

      {/* Description-only editor for class features (struttura bloccata) */}
      <Sheet
        open={descFeature != null}
        onClose={() => setDescFeature(null)}
        title={descFeature ? `${t('character.abilities.edit_description')} · ${descFeature.name}` : t('character.abilities.edit_description')}
      >
        <div className="p-5 space-y-3">
          <Input
            variant="textarea"
            label={t('character.abilities.description_label')}
            value={descDraft}
            onChange={setDescDraft}
            rows={5}
            autoFocus
          />
          <div className="flex gap-2 pt-2">
            <Button variant="secondary" onClick={() => setDescFeature(null)} className="px-4">
              {t('common.cancel')}
            </Button>
            <Button
              variant="primary"
              fullWidth
              onClick={() =>
                descFeature && descriptionMutation.mutate({ abilityId: descFeature.id, description: descDraft.trim() })
              }
              loading={descriptionMutation.isPending}
              haptic="success"
            >
              {t('common.save')}
            </Button>
          </div>
        </div>
      </Sheet>

      {/* Add/Edit Sheet — 2-step wizard */}
      <Sheet
        open={showAdd}
        onClose={closeForm}
        title={
          (editingAbility ? t('character.abilities.edit') : t('character.abilities.add')) +
          ` · ${wizardStep === 'basics' ? '1' : '2'}/2`
        }
      >
        <div className="p-5 space-y-3">
          {wizardStep === 'basics' && (
            <>
              <Input
                label={t('character.abilities.name_label')}
                value={form.name}
                onChange={(v) =>
                  setForm((f) => {
                    if (editingAbility) return { ...f, name: v }
                    const auto = detectRestoration(v)
                    const stillAtPriorAuto = f.restoration_type === detectRestoration(f.name)
                    return {
                      ...f,
                      name: v,
                      restoration_type: stillAtPriorAuto ? auto : f.restoration_type,
                    }
                  })
                }
                placeholder={t('character.abilities.name_placeholder')}
                autoFocus
              />
              <div className="p-3 rounded-xl bg-dnd-surface border border-dnd-border">
                <SwitchToggle
                  checked={form.is_passive}
                  onChange={(v) => setForm((f) => ({ ...f, is_passive: v }))}
                  label={t('character.abilities.passive')}
                  icon={<GiAura size={14} />}
                  aria-label={t('character.abilities.passive')}
                />
              </div>
              {/* Annulla a sinistra, avanzamento a destra (convenzione di sistema). */}
              <div className="flex gap-2 pt-2">
                <Button variant="secondary" fullWidth onClick={closeForm}>
                  {t('common.cancel')}
                </Button>
                <Button
                  variant="primary"
                  fullWidth
                  onClick={() => setWizardStep('details')}
                  disabled={!form.name.trim()}
                  haptic="medium"
                >
                  {t('common.next', { defaultValue: 'Avanti' })}
                </Button>
              </div>
            </>
          )}

          {wizardStep === 'details' && (
            <>
              <Input
                variant="textarea"
                label={t('character.abilities.description_label')}
                value={form.description}
                onChange={(v) => setForm((f) => ({ ...f, description: v }))}
                rows={3}
              />
              {!form.is_passive && (
                <>
                  <Input
                    label={t('character.abilities.max_uses_label')}
                    value={form.max_uses}
                    onChange={(v) => setForm((f) => ({ ...f, max_uses: v }))}
                    type="number"
                    min={0}
                    inputMode="numeric"
                    placeholder="—"
                  />
                  <ChipSelect
                    label={t('character.abilities.restoration_label')}
                    options={(['long_rest', 'short_rest', 'manual'] as const).map((r) => ({
                      value: r,
                      label: t(`character.abilities.restoration.${r}`),
                    }))}
                    value={form.restoration_type}
                    onChange={(v) => setForm((f) => ({ ...f, restoration_type: v }))}
                    columns={3}
                  />
                </>
              )}
              <ChipSelect
                label={t('character.abilities.action_type_label')}
                options={([['', 'none'], ...ACTION_TYPES.map((a) => [a, a])] as const).map(([v, k]) => ({
                  value: v,
                  label: t(`character.abilities.action_type.${k}`),
                }))}
                value={form.action_type}
                onChange={(v) => setForm((f) => ({ ...f, action_type: v as AddForm['action_type'] }))}
                columns={3}
              />
              <div className="flex gap-2 pt-2">
                <Button
                  variant="secondary"
                  onClick={() => setWizardStep('basics')}
                  className="px-4"
                >
                  {t('common.back', { defaultValue: 'Indietro' })}
                </Button>
                <Button
                  variant="primary"
                  fullWidth
                  onClick={submitForm}
                  disabled={!form.name.trim()}
                  loading={isPending}
                  haptic="success"
                >
                  {editingAbility ? t('common.save') : t('common.add')}
                </Button>
              </div>
            </>
          )}
        </div>
      </Sheet>

      <UsesEditSheet
        open={usesEditAbility != null}
        title={usesEditAbility
          ? `${t('character.abilities.set_uses_title')} · ${usesEditAbility.name}`
          : t('character.abilities.set_uses_title')}
        value={usesEditAbility?.uses ?? 0}
        max={usesEditAbility?.max_uses ?? null}
        isPending={usesMutation.isPending}
        onClose={() => setUsesEditAbility(null)}
        onSave={(n) => {
          if (!usesEditAbility) return
          usesMutation.mutate(
            { abilityId: usesEditAbility.id, uses: n },
            { onSuccess: () => setUsesEditAbility(null) },
          )
        }}
      />
      {char && (
        <FeatPickerSheet char={char} open={featPickerOpen} onClose={() => setFeatPickerOpen(false)} />
      )}
      {char && featOptions && (
        <FeatOptionsSheet char={char} ability={featOptions} open onClose={() => setFeatOptions(null)} />
      )}
      <ConfirmSheet
        open={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        onConfirm={() => deleteTarget && deleteMutation.mutate(deleteTarget.id)}
        title={t('common.confirm')}
        body={deleteTarget ? t('character.abilities.delete_confirm', { name: deleteTarget.name }) : undefined}
        confirmLabel={t('common.delete')}
        cancelLabel={t('common.cancel')}
        loading={deleteMutation.isPending}
      />
    </Layout>
  )
}
