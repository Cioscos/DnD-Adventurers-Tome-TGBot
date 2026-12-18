import RollNotes from '@/components/rules/RollNotes'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Swords, Trash2 } from 'lucide-react'
import { api, ApiError } from '@/api/client'
import Surface from '@/components/ui/Surface'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'
import HPGauge from '@/components/ui/HPGauge'
import Pressable from '@/components/ui/Pressable'
import SwitchToggle from '@/components/ui/SwitchToggle'
import ExpandChevron from '@/components/ui/ExpandChevron'
import ConfirmSheet from '@/components/ui/ConfirmSheet'
import RollButton from '@/components/ui/RollButton'
import { useD20Roll, type RollMode } from '@/hooks/useD20Roll'
import { useToast } from '@/hooks/useToast'
import AfterDamageOptions from '@/components/rules/AfterDamageOptions'
import { askRollOptions, refreshAfterOptions, rerollDiceOf } from '@/lib/rollOptions'
import { notifyMutationError, apiErrorCode } from '@/lib/mutationError'
import { bonusSpentOnReturn } from '@/lib/formReturn'
import { haptic } from '@/auth/telegram'
import ConcentrationSaveDialog from '@/pages/hp/ConcentrationSaveDialog'
import WildHealSheet, { type HealSlot } from '@/pages/extras/WildHealSheet'
import type { Companion, CompanionAction, CompanionAttackResult, ConcentrationSaveResult } from '@/types'

function EnBadge() {
  const { t } = useTranslation()
  return (
    <span className="ml-1 text-xs font-bold px-1.5 py-0.5 rounded bg-dnd-surface border border-dnd-border text-dnd-text-muted">
      {t('catalog.en_badge')}
    </span>
  )
}

interface Props {
  charId: number
  comp: Companion
  /** Remaining Wild Shape uses (null when the character has no such ability). */
  wildShapeUses: number | null
  /** 2024: la forma non ha PF propri (sono quelli del druido con i temporanei): niente barra né pulsanti PF. */
  formHasNoHp?: boolean
  /** Circolo della Luna: i livelli di slot con cui curare la forma (azione bonus); `null` se il personaggio non ha il privilegio. */
  healSlots?: HealSlot[] | null
  /** Patto della Catena: il famiglio può attaccare (Trova Famiglio da solo non attacca, 2014 pag. 287, 2024 pag. 272). */
  familiarAttacks?: boolean
}

export default function CompanionCard({ charId, comp, wildShapeUses, formHasNoHp, healSlots, familiarAttacks }: Props) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const rollD20 = useD20Roll()
  const [amount, setAmount] = useState('')
  const [open, setOpen] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [forceAsk, setForceAsk] = useState(false)
  const [healing, setHealing] = useState(false)
  const [concSave, setConcSave] = useState<ConcentrationSaveResult | null>(null)
  const [formReasons, setFormReasons] = useState<string[] | null>(null)
  const [result, setResult] = useState<{ name: string; r: CompanionAttackResult } | null>(null)
  const [chainBonus, setChainBonus] = useState(false)  // Investitura del Padrone delle Catene: attacco ordinato con l'azione bonus
  const [chainType, setChainType] = useState('')
  const chainOptions = comp.damage_type_options ?? []

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['companions', charId] })
    qc.invalidateQueries({ queryKey: ['character', charId] })
    qc.invalidateQueries({ queryKey: ['turn-state', charId] })
  }

  const hp = useMutation({
    mutationFn: (op: 'damage' | 'heal' | 'resist') => api.companions.hp(charId, comp.id, op === 'resist' ? 'damage' : op, Number(amount), op === 'resist'),
    onSuccess: (updated) => {
      setAmount(''); haptic.success(); refresh()
      if (updated.concentration_save) setConcSave(updated.concentration_save)
    },
    onError: (err) => {
      const code = apiErrorCode(err)
      if (code === 'turn_slot_used') toast.error(t('character.extras.chain_master.reaction_used'))
      else if (err instanceof ApiError && err.detail === 'companion_exists') toast.error(t('character.extras.beast.form_errors.companion_exists'))
      else notifyMutationError(err)
    },
  })

  const attack = useMutation({
    mutationFn: async ({ idx, mode, reaction }: { idx: number; mode: RollMode; reaction?: boolean }) => {
      // In forma l'attacco ha un passaggio solo: le opzioni del colpo (Colpo Primordiale, Radianza Lunare) si scelgono prima del tiro.
      const inForm = comp.kind === 'wild_shape' && comp.is_active
      const choice = await askRollOptions(charId, { roll: 'attack', ...(inForm ? { attack_mode: 'form' } : comp.feature_key === 'ranger.primal_companion' ? { attack_mode: 'beast' } : { attack_mode: 'companion' }) })
      const dice = await rollD20(mode)
      const chain = chainOptions.length ? { ...(chainBonus ? { bonus: true } : {}), ...(chainType ? { damage_type: chainType } : {}) } : undefined
      return api.companions.attack(charId, comp.id, idx, mode, dice, { options: choice.options, option_inputs: choice.option_inputs }, reaction, chain)
    },
    onSuccess: (r, { idx }) => {
      refreshAfterOptions(qc, charId, r.option_result)
      setResult({ name: comp.statblock.actions?.[idx]?.name ?? '', r })
      haptic.success()
      refresh()
    },
    onError: (err) => {
      const code = apiErrorCode(err)
      if (code === 'incapacitated') {
        toast.error(t('character.attack.incapacitated'))
      } else if (code === 'no_order') {
        toast.error(t('character.extras.beast.no_order'))
      } else if (code === 'turn_slot_used') {
        toast.error(t('character.attack.bonus_used'))
      } else if (code === 'companion_down' || code === 'beast_reaction_used' || code === 'beast_acted') {
        toast.error(t(`character.extras.beast.errors.${code}`))
      } else {
        notifyMutationError(err)
      }
    },
  })

  // Signore delle Bestie: i Dadi Vita del profilo della bestia, spesi in un riposo breve
  const isRangerBeast = comp.feature_key === 'ranger.rangers_companion' || comp.feature_key === 'ranger.primal_companion'  // anche la bestia primordiale 2024 ha Dadi Vita e reazione (p.122-123)
    || (comp.kind === 'wild_shape' && comp.is_active && !formHasNoHp)  // Forma Selvatica 2014: i Dadi Vita della bestia (p.66)
  const hitDice = useMutation({
    mutationFn: () => api.companions.hitDice(charId, comp.id, 1),
    onSuccess: (r) => {
      haptic.success(); refresh()
      toast.info(t('character.extras.beast.hit_dice_healed', { n: r.healed }), { description: t('character.extras.beast.hit_dice_left', { n: r.hit_dice_left }) })
    },
    onError: (err) => {
      const code = apiErrorCode(err)
      if (code && ['no_hit_dice', 'hp_full', 'companion_down'].includes(code)) toast.error(t(`character.extras.beast.hit_dice_errors.${code}`))
      else notifyMutationError(err)
    },
  })
  const hdTotal = Number(/^(\d+)d\d+/.exec(String(comp.statblock.hit_dice ?? ''))?.[1] ?? 0)
  const hdLeft = Math.max(0, hdTotal - Number(comp.statblock.hit_dice_spent ?? 0))

  const activate = useMutation({
    mutationFn: (force: boolean) => api.companions.activate(charId, comp.id, force),
    onSuccess: () => { setForceAsk(false); setFormReasons(null); haptic.success(); refresh() },
    onError: (err) => {
      const detail = err instanceof ApiError ? (err.detail as { code?: string; reasons?: string[]; slot?: string } | string | null) : null
      if (typeof detail === 'object' && detail?.code === 'form_not_allowed') setFormReasons(detail.reasons ?? [])
      else if (typeof detail === 'object' && detail?.code === 'turn_slot_used') toast.error(t(detail.slot === 'action' ? 'character.extras.action_used' : 'character.attack.bonus_used'))
      else if (err instanceof ApiError && err.status === 409 && err.detail === 'no_wild_shape_uses') setForceAsk(true)
      else if (err instanceof ApiError && err.status === 409 && err.detail === 'character_down') toast.error(t('character.extras.character_down'))
      else notifyMutationError(err)
    },
  })

  const deactivate = useMutation({
    mutationFn: () => api.companions.deactivate(charId, comp.id),
    onSuccess: refresh,
    onError: (err) => {
      if (bonusSpentOnReturn(err)) toast.error(t('character.extras.return_bonus_used'))
      else notifyMutationError(err)
    },
  })

  const remove = useMutation({
    mutationFn: () => api.companions.remove(charId, comp.id),
    onSuccess: () => { setConfirmDelete(false); refresh() },
    onError: (err) => {
      setConfirmDelete(false)  // rifiutata: la scheda e la forma restano dove sono
      if (bonusSpentOnReturn(err)) toast.error(t('character.extras.return_bonus_used'))
      else notifyMutationError(err)
      refresh()
    },
  })

  const amountOk = Number(amount) > 0
  const sb = comp.statblock
  const attacks = (sb.actions ?? []).flatMap((a, idx) => (a.attack_bonus != null ? [{ a, idx }] : []))
  const canAttack = (comp.kind !== 'wild_shape' || comp.is_active) && (comp.kind !== 'familiar' || familiarAttacks || chainOptions.length > 0)
  const text = (a: CompanionAction, i: number) => (
    <p key={`${a.name}-${i}`} className="text-sm font-body text-dnd-text">
      <span className="font-bold">{a.name}.</span> {a.desc}{a.en && <EnBadge />}
    </p>
  )

  return (
    <Surface variant={comp.is_active ? 'sigil' : 'elevated'} className="p-4 space-y-3">
      <div className="flex items-start gap-3">
        <div className="flex-1 min-w-0">
          <p className="font-cinzel text-dnd-gold break-words">{comp.name}</p>
          {comp.is_active && (
            <p className="text-xs font-cinzel uppercase tracking-widest text-dnd-emerald-bright">{t('character.extras.active')}</p>
          )}
          {comp.notes && <p className="text-xs text-dnd-text-muted font-body break-words">{comp.notes}</p>}
        </div>
        <div className="shrink-0 text-center">
          <p className="font-mono font-bold tabular-nums text-dnd-gold-bright leading-none">{comp.armor_class}</p>
          <p className="text-xs font-cinzel uppercase text-dnd-text-muted">{t('character.ac.short')}</p>
        </div>
      </div>

      {!(formHasNoHp && comp.is_active) && <>
      <div>
        <div className="flex justify-between text-sm font-mono tabular-nums mb-1">
          <span className="text-dnd-text font-bold">{comp.current_hp}/{comp.max_hp}</span>
          {comp.temp_hp > 0 && <span className="text-dnd-cobalt-bright">+{comp.temp_hp} temp</span>}
        </div>
        <HPGauge current={comp.current_hp} max={comp.max_hp} temp={comp.temp_hp} size="md" segmented />
        {comp.current_hp === 0 && comp.max_hp > 0 && (
          <p className="mt-1 text-xs text-dnd-crimson-bright font-body">{t('character.extras.down')}</p>
        )}
      </div>

      <div className="flex items-end gap-2">
        <div className="flex-1 min-w-0">
          <Input type="number" inputMode="numeric" min={0} value={amount} onChange={setAmount} placeholder="0"
            label={t('character.extras.amount')} />
        </div>
        <Button variant="danger" className="min-h-11" disabled={!amountOk} loading={hp.isPending && hp.variables === 'damage'}
          onClick={() => hp.mutate('damage')}>{t('character.hp.quick_damage')}</Button>
        <Button variant="primary" className="min-h-11" disabled={!amountOk} loading={hp.isPending && hp.variables === 'heal'}
          onClick={() => hp.mutate('heal')}>{t('character.hp.quick_heal')}</Button>
      </div>
      {comp.can_resist && (
        <Button variant="secondary" fullWidth className="min-h-11" disabled={!amountOk} loading={hp.isPending && hp.variables === 'resist'}
          onClick={() => hp.mutate('resist')}>{t('character.extras.chain_master.resist')}</Button>
      )}
      </>}

      {isRangerBeast && comp.current_hp > 0 && hdTotal > 0 && (
        <Button variant="secondary" fullWidth className="min-h-11" disabled={comp.current_hp >= comp.max_hp || hdLeft === 0}
          loading={hitDice.isPending} onClick={() => hitDice.mutate()}>
          {t('character.extras.beast.hit_dice')} ({hdLeft}/{hdTotal})
        </Button>
      )}

      {chainOptions.length > 0 && (
        <div className="space-y-2" data-testid="chain-master">
          <p className="text-xs font-mono text-dnd-text-muted tabular-nums">{t('character.extras.chain_master.stats', { dc: comp.save_dc, m: comp.fly_or_swim_m })}</p>
          <SwitchToggle checked={chainBonus} onChange={setChainBonus} label={t('character.extras.chain_master.bonus')} />
          <label className="flex items-center gap-2 text-sm font-body text-dnd-text">
            <span className="flex-1 min-w-0">{t('character.extras.chain_master.damage_type')}</span>
            <select value={chainType} onChange={(e) => setChainType(e.target.value)}
              className="min-h-11 rounded-lg border border-dnd-border bg-dnd-surface text-dnd-text px-3">
              <option value="">{t('character.extras.chain_master.as_listed')}</option>
              {chainOptions.map((o) => <option key={o} value={o}>{t(`character.extras.chain_master.${o}`)}</option>)}
            </select>
          </label>
        </div>
      )}

      {attacks.length > 0 && (
        <ul className="space-y-1.5">
          {attacks.map(({ a, idx }) => (
            <li key={idx} className="flex items-center gap-2">
              <span className="flex-1 min-w-0 text-sm font-body text-dnd-text break-words">
                {a.name}
                <span className="block text-xs font-mono text-dnd-text-muted tabular-nums">
                  {a.attack_bonus! + (comp.attack_bonus_extra ?? 0) >= 0 ? '+' : ''}{a.attack_bonus! + (comp.attack_bonus_extra ?? 0)}
                  {a.damage_dice ? ` · ${a.damage_dice}${comp.damage_bonus_extra ? `${comp.damage_bonus_extra > 0 ? '+' : ''}${comp.damage_bonus_extra}` : ''}` : ''}
                </span>
              </span>
              {canAttack && (
                <RollButton
                  onRoll={(mode) => attack.mutate({ idx, mode })}
                  pending={attack.isPending}
                  ariaLabel={`${t('character.turn.attack')} ${a.name}`}
                  className="flex items-center gap-1 text-sm font-medium px-4 min-h-11 rounded-lg border bg-dnd-crimson/10 text-dnd-crimson-bright border-dnd-crimson/30"
                >
                  <Swords size={14} />{t('character.turn.attack')}
                </RollButton>
              )}
              {isRangerBeast && (
                <RollButton
                  onRoll={(mode) => attack.mutate({ idx, mode, reaction: true })}
                  pending={attack.isPending}
                  ariaLabel={`${t('character.extras.beast.reaction_attack')} ${a.name}`}
                  className="flex items-center gap-1 text-sm font-medium px-3 min-h-11 rounded-lg border bg-dnd-surface text-dnd-text border-dnd-border"
                >
                  {t('character.extras.beast.reaction_attack')}
                </RollButton>
              )}
            </li>
          ))}
        </ul>
      )}
      {result && (
        <p role="status" className="text-sm font-mono tabular-nums text-dnd-text px-3 py-2 rounded-xl bg-dnd-surface-raised border border-dnd-border">
          {result.name}: {result.r.to_hit_die}{result.r.to_hit_bonus >= 0 ? '+' : ''}{result.r.to_hit_bonus} = {result.r.to_hit_total}
          {result.r.is_critical && ` · ${t('character.extras.critical')}`}
          {' · '}{result.r.damage_total} {result.r.damage_type ? t(`character.inventory.damage_types.dmg_${result.r.damage_type}`, { defaultValue: result.r.damage_type }) : ''}
          {result.r.is_magical && ` · ${t('character.extras.magical')}`}
          <RollNotes notes={result.r.notes} className="mt-1" />
        </p>
      )}
      {result?.r.reroll_dice && (
        <AfterDamageOptions
          charId={charId}
          query={{ roll: 'weapon_damage' }}
          dice={rerollDiceOf(result.r.reroll_dice)}
          onResult={(r) => setResult({ name: result.name, r: r as CompanionAttackResult })}
        />
      )}

      {comp.kind === 'wild_shape' && (
        comp.is_active ? (
          <div className="space-y-2">
            {healSlots && (
              <Button variant="primary" fullWidth className="min-h-11" onClick={() => setHealing(true)}>
                {t('character.extras.wild_heal')}
              </Button>
            )}
            <Button variant="secondary" fullWidth className="min-h-11" loading={deactivate.isPending} onClick={() => deactivate.mutate()}>
              {t('character.extras.end_form')}
            </Button>
          </div>
        ) : (
          <Button fullWidth className="min-h-11" loading={activate.isPending} onClick={() => activate.mutate(false)}>
            {t('character.extras.activate')}{wildShapeUses != null ? ` (${wildShapeUses})` : ''}
          </Button>
        )
      )}

      {((sb.traits?.length ?? 0) > 0 || (sb.actions?.length ?? 0) > 0) && (
        <div>
          <Pressable onClick={() => setOpen((o) => !o)} aria-expanded={open}
            className="w-full min-h-11 flex items-center justify-between text-sm font-cinzel uppercase tracking-widest text-dnd-text-muted">
            {t('character.extras.statblock')}<ExpandChevron open={open} />
          </Pressable>
          {open && (
            <div className="space-y-2">
              {sb.traits?.map(text)}
              {sb.actions?.map(text)}
            </div>
          )}
        </div>
      )}

      <Button variant="ghost" className="min-h-11" icon={<Trash2 size={14} />} onClick={() => setConfirmDelete(true)}>
        {t('common.delete')}
      </Button>

      <ConfirmSheet open={confirmDelete} onClose={() => setConfirmDelete(false)} onConfirm={() => remove.mutate()}
        title={t('character.extras.delete_title', { name: comp.name })} confirmLabel={t('common.delete')} loading={remove.isPending} />
      {concSave && <ConcentrationSaveDialog result={concSave} onClose={() => setConcSave(null)} afterRoll={{ charId }} />}
      {healing && healSlots && <WildHealSheet charId={charId} comp={comp} slots={healSlots} onClose={() => setHealing(false)} />}
      <ConfirmSheet open={forceAsk} onClose={() => setForceAsk(false)} onConfirm={() => activate.mutate(true)}
        title={t('character.extras.force_title')} body={t('character.extras.force_body')}
        confirmLabel={t('character.extras.force_confirm')} confirmVariant="primary" loading={activate.isPending} />
      <ConfirmSheet open={formReasons !== null} onClose={() => setFormReasons(null)} onConfirm={() => activate.mutate(true)}
        title={t('character.extras.form_not_allowed_title')}
        body={(formReasons ?? []).map((r) => t(`character.extras.reasons.${r}`)).join(' ')}
        confirmLabel={t('character.extras.force_confirm')} confirmVariant="primary" loading={activate.isPending} />
    </Surface>
  )
}
