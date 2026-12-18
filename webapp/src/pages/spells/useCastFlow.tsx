import { uiLang } from '@/lib/lang'
import { notifyCastError } from '@/lib/mutationError'
import { canRerollInspiration, askRollOptions, castSpell, CastCancelled, confirmTurnRules, prepareCast, refreshAfterOptions, useRemovalStore, useEffectPickStore } from '@/lib/rollOptions'
import { useState, useCallback, type ReactNode } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { api, ApiError } from '@/api/client'
import { haptic } from '@/auth/telegram'
import { isAttackSpell, rollsDamageAgain, rollsDamageOnCast } from '@/lib/spellType'
import { needsEffectAsk } from '@/lib/spellChoice'
import { parseCastingTime } from '@/lib/turnGrouping'
import { m, AnimatePresence } from 'framer-motion'
import Button from '@/components/ui/Button'
import ConfirmSheet from '@/components/ui/ConfirmSheet'
import Sheet from '@/components/ui/Sheet'
import AllyTargetSheet, { type Ally } from '@/components/rules/AllyTargetSheet'
import RollNotes from '@/components/rules/RollNotes'
import SpellEffectAsk from '@/components/rules/SpellEffectAsk'
import type { OptionResult, RollChoice } from '@/api/client'
import { useAnimatedRoll } from '@/dice/useAnimatedRoll'
import { useD20Roll, d20Arg, type RollMode } from '@/hooks/useD20Roll'
import CastSpellModal from '@/pages/spells/CastSpellModal'
import AfterRollOptions from '@/components/rules/AfterRollOptions'
import SpellAttackModal from '@/pages/spells/SpellAttackModal'
import SpellDamageSheet from '@/pages/spells/SpellDamageSheet'
import SpellHealingSheet from '@/pages/spells/SpellHealingSheet'
import { isHealingSpell } from '@/lib/spellHealing'
import { appliedTargets } from '@/lib/appliedTargets'
import type { CharacterFull, Spell, SpellAttackResult, SpellSlot } from '@/types'

// Avanti (slot → danni) il pannello entra da destra; indietro da sinistra.
const STEP_VARIANTS = {
  enter: (dir: number) => ({ opacity: 0, x: 32 * dir }),
  center: { opacity: 1, x: 0 },
  exit: (dir: number) => ({ opacity: 0, x: -32 * dir }),
}

/** Dadi al lancio con le scelte appena fatte (Glifo: solo le rune esplosive aprono il foglio danni). */
/** Lo slot più alto aumenta solo il danno iniziale: nei turni dopo si tira al livello dell'incantesimo (Dardo stregato, 2014 pag. 228, 2024 pag. 343). */
const INITIAL_UPCAST_ONLY = new Set(['witch-bolt'])
/** Il lancio è anche l'attacco: no se accende solo la fiamma o crea la lama (Produrre Fiamma 2024, Lama Infuocata). */
const attacksOnCast = (spell: Spell) => isAttackSpell(spell) && spell.effect?.lit !== false
const damageOnCast = (spell: Spell) => spell.effect?.lit !== false && rollsDamageOnCast(spell, useEffectPickStore.getState().picked[spell.id]?.choices ?? {})

/** `ray`: il raggio seguente dello stesso lancio, senza lanciare di nuovo. */
type AttackCast = { spell: Spell; slot: SpellSlot | null; ritual: boolean; mode: RollMode; ray?: boolean }
/** `hit`: dichiarato a segno, il d20 non si ritocca più. `rayDone`: il raggio è risolto (danno tirato o mancato) e ne resta un altro. */
type AttackState = AttackCast & { result: SpellAttackResult; wasRerolled: boolean; hit?: boolean; rayDone?: boolean }
const raysLeft = (result: SpellAttackResult) => (result.rays ?? 0) > (result.ray ?? 0)

export interface CastFlow {
  /** Avvia il flusso di lancio per un incantesimo (identico a "Usa" nella pagina Spells). */
  beginCast: (spell: Spell, mode?: RollMode) => void
  /** Pending dei percorsi senza sheet intermedio: trucchetto con concentrazione senza danno, tiro per colpire. */
  isSpellPending: (spellId: number) => boolean
  /** Incantesimo su cui si è concentrati e che fa danni anche nei turni dopo: i danni si ritirano senza slot. */
  canRollActiveDamage: (spell: Spell) => boolean
  rollActiveDamage: (spell: Spell) => void
  /** Sheet/modal del flusso: il chiamante li monta una volta nel proprio JSX. */
  elements: ReactNode
}

/** Flusso di cast condiviso fra la pagina Spells e le Azioni rapide della home
 *  (spec 2026-07-17): cantrip vs livellato, scelta slot (incluso "crea slot" con
 *  switch a modalità manuale), avviso non preparato (eccezione Mago sui rituali),
 *  rituale, sheet danni con consumo slot differito, concentrazione.
 *  Incantesimi d'attacco (spec 2026-10-30): d20 dopo la scelta dello slot, poi
 *  esito e danno con slot già consumato. Lanci senza danno: toast di conferma. */
export function useCastFlow(charId: number, char: CharacterFull | undefined): CastFlow {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const rollDice = useAnimatedRoll()
  const rollD20 = useD20Roll()
  // Modalità d20 scelta alla pressione di "Usa": resta valida durante la scelta dello slot.
  const [castMode, setCastMode] = useState<RollMode>('normal')

  const [castingSpell, setCastingSpell] = useState<Spell | null>(null)
  const [rollDamageSpell, setRollDamageSpell] = useState<Spell | null>(null)
  const [pendingSlotLevel, setPendingSlotLevel] = useState<number | null>(null)
  const [pendingSlotId, setPendingSlotId] = useState<number | undefined>(undefined)
  // Lancio coi punti ki: i ki in più scelti (uno per livello dell'incantesimo in più), al posto di slot e rituale.
  const [pendingKi, setPendingKi] = useState<number | null>(null)
  // Lancio senza slot (Arcanum Mistico, a volontà) di un incantesimo con dadi di danno: il primo tiro fa il lancio gratuito.
  const [pendingFree, setPendingFree] = useState(false)
  // Esito delle opzioni di un lancio senza danno: effetti e bersaglio da mostrare.
  const [castNotes, setCastNotes] = useState<OptionResult | null>(null)
  const [pendingRitual, setPendingRitual] = useState(false)
  const [confirmCast, setConfirmCast] = useState<
    { spell: Spell; slot: SpellSlot } | null
  >(null)
  // Incantesimo che toglie condizioni (Task 48): prima del lancio si sceglie cosa e a chi, nel foglio comune degli alleati.
  const [removalAsk, setRemovalAsk] = useState<{ spell: Spell; allies: Ally[]; next: () => void } | null>(null)
  // Incantesimo con effetto sui bersagli (catalogo): prima del lancio, per qualunque via, si scelgono opzioni e bersagli.
  const [effectAsk, setEffectAsk] = useState<{ spell: Spell; level: number; next: () => void } | null>(null)
  const [attackState, setAttackState] = useState<AttackState | null>(null)
  // Danno dopo il tiro per colpire: slot già consumato, critico preimpostato.
  const [damageAfterAttack, setDamageAfterAttack] = useState<{ critical: boolean; hit?: RollChoice; later?: boolean } | null>(null)

  const spellcasting = char?.spellcasting ?? null
  /** Uno stato attivo autorizza questo incantesimo senza slot (Lettura del Pensiero): il server lo ricontrolla. */
  const freeCastFor = (spell: Spell) =>
    !!spell.at_will || (spell.pact_cast?.kind === 'arcanum' && (spell.pact_cast.uses_left ?? 0) > 0) || (!!spell.srd_index && (char?.active_states ?? []).some((s) => (s.data as { free_cast?: string } | undefined)?.free_cast === spell.srd_index))
  const spellSlots: SpellSlot[] = char?.spell_slots ?? []

  // Conferma dei lanci senza danno: nome + slot/rituale + concentrazione.
  const confirmCastDone = useCallback((spell: Spell, slotLevel: number | null, ritual: boolean, concentrating: boolean, ki: number | null = null, description?: string) => {
    let msg = t('character.spells.cast_done', { name: spell.name })
    if (slotLevel != null && slotLevel >= 1) msg += t('character.spells.cast_done_slot', { level: slotLevel })
    if (ki != null && spell.ki_cast) msg += t('character.spells.cast_done_ki', { n: spell.ki_cast.cost + ki })
    if (ritual) msg += t('character.spells.cast_done_ritual')
    if (concentrating) msg += t('character.spells.cast_done_concentration')
    if (description) toast.success(msg, { description })  // un solo toast: il lancio e a chi è andato l'effetto
    else toast.success(msg)
  }, [t])

  // Lancio senza dadi: slot, rituale o trucchetto. Il server avvia anche la concentrazione col suo contatore.
  const castMutation = useMutation({
    mutationFn: ({ spell, slot, ritual = false, free = false, ki = null }: { spell: Spell; slot?: SpellSlot; ritual?: boolean; free?: boolean; ki?: number | null }) =>
      castSpell(charId, spell.id, ki != null
        ? { slot_level: null, as_ritual: false, ki: true, ki_extra: ki }
        : free
          ? { slot_level: null, as_ritual: false, free_cast: true }
          : { slot_id: slot?.id, slot_level: slot?.level ?? null, as_ritual: ritual }),
    onSuccess: (updated, { spell, slot, ritual = false, ki = null }) => {
      qc.setQueryData(['character', charId], updated)
      qc.invalidateQueries({ queryKey: ['turn-state', charId] })
      setCastingSpell(null)
      haptic.success()
      const fx = updated.spell_effects
      // non sempre: Immagine Maggiore con uno slot alto, la Benedizione del Dio della Guerra… lo sa il server
      confirmCastDone(spell, slot?.level ?? null, ritual, updated.concentrating_spell_id === spell.id, ki,
        fx?.applied.length ? t('character.spells.effect_applied', { name: spell.name, targets: appliedTargets(fx.applied, charId, t) }) : undefined)
      refreshAfterOptions(qc, charId, updated.option_result)
      const lang = uiLang(i18n.language)
      if (fx?.text) toast.info(fx.text[lang])
      if (updated.option_result?.effects?.length || updated.option_result?.targets?.length) setCastNotes(updated.option_result)
    },
    onError: (err) => {
      if (!(err instanceof CastCancelled)) notifyCastError(err)
    },
  })

  // Tiro per colpire: il BE consuma slot/rituale e attiva la concentrazione come /use.
  const attackMutation = useMutation({
    mutationFn: async (cast: AttackCast) => {
      const pick = useEffectPickStore.getState().picked[cast.spell.id]
      // Attaccare con una fiamma accesa o tirare il raggio seguente non è un lancio: nessuna opzione di lancio da chiedere
      const prepared = cast.ray || cast.spell.effect?.lit
        ? { confirm: [], options: [], option_inputs: {} }
        : await prepareCast(charId, cast.spell.id, cast.ritual, cast.slot?.level)
      const choice = await askRollOptions(charId, { roll: 'attack', spell_id: cast.spell.id }, 'before', { cancellable: true })
      const roll = d20Arg(cast.mode, await rollD20(cast.mode, choice), choice)
      const result = await api.spells.attack(charId, cast.spell.id, {
        slot_id: cast.slot?.id, slot_level: cast.slot?.level ?? null, ritual: cast.ritual, ...(cast.ray ? { ray: true } : {}), confirm: prepared.confirm,
        cast_options: prepared.options, cast_option_inputs: prepared.option_inputs, ...pick,
        ...(typeof roll === 'object' ? roll : { die: roll }),
      })
      return { cast, result }
    },
    onSuccess: ({ cast, result }) => {
      qc.setQueryData(['character', charId], result.character)
      qc.invalidateQueries({ queryKey: ['turn-state', charId] })
      setAttackState({ ...cast, result, wasRerolled: false })
      haptic.success()
    },
    onError: (err) => {
      if (err instanceof CastCancelled) return
      if (err instanceof ApiError && (err.detail as { code?: string } | null)?.code === 'incapacitated') {
        toast.error(t('character.attack.incapacitated'))
      } else {
        notifyCastError(err)
      }
    },
  })

  // Reroll con ispirazione: nessuno slot, il BE consuma solo l'ispirazione.
  const attackRerollMutation = useMutation({
    mutationFn: async (spell: Spell) => {
      const die = (await rollDice('d20', 1))?.[0]
      return api.spells.attack(charId, spell.id, {
        slot_level: null, ritual: false, die, with_inspiration: true,
      })
    },
    onSuccess: (result) => {
      qc.setQueryData(['character', charId], result.character)
      qc.invalidateQueries({ queryKey: ['turn-state', charId] })
      // ciò che si è confermato sul primo tiro resta (D-048)
      setAttackState((prev) => prev && { ...prev, result: { ...result, forced_hit: prev.result.forced_hit, cast_option_result: prev.result.cast_option_result }, wasRerolled: true })
      haptic.success()
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 409) {
        toast.error(t('character.inspiration.unavailable_error'))
        qc.invalidateQueries({ queryKey: ['character', charId] })
      } else {
        haptic.error()
      }
    },
  })

  // "Crea slot" dal modal di cast quando non ce ne sono: in Auto mode si passa
  // prima a Manual (con avviso), poi si materializza lo slot. Il modal resta
  // aperto così lo slot appena creato diventa selezionabile.
  const createSlotMutation = useMutation({
    mutationFn: async (level: number) => {
      const mode = ((char?.settings as Record<string, unknown> | undefined)?.spell_slots_mode as string | undefined) ?? 'auto'
      if (mode === 'auto') {
        await api.characters.update(charId, {
          settings: { ...(char?.settings ?? {}), spell_slots_mode: 'manual' },
        })
      }
      const existing = (char?.spell_slots ?? []).find((s) => s.level === level && !s.is_pact)
      if (existing) {
        return api.spellSlots.update(charId, existing.id, { total: existing.total + 1 })
      }
      return api.spellSlots.add(charId, level, 1)
    },
    onSuccess: () => {
      const mode = ((char?.settings as Record<string, unknown> | undefined)?.spell_slots_mode as string | undefined) ?? 'auto'
      qc.invalidateQueries({ queryKey: ['character', charId] })
      if (mode === 'auto') toast.info(t('character.spells.create_slot_switches_manual'))
      haptic.success()
    },
  })

  const beginAttack = useCallback((cast: AttackCast) => {
    // Il modal di cast si chiude subito: i dadi 3D non devono finirci dietro.
    setCastingSpell(null)
    attackMutation.mutate(cast)
  }, [attackMutation])

  /** Con un effetto sui bersagli (non su di sé) o scelte da fare, si chiede prima; il server ricontrolla tutto. */
  const withEffect = useCallback((spell: Spell, level: number, next: () => void) => {
    if (spell.effect && needsEffectAsk(spell.effect)) setEffectAsk({ spell, level: Math.max(level, 1), next })
    else next()
  }, [])

  /** T3: lo slot del turno che il lancio userebbe è già speso. Solo in uno scontro attivo, dove il server rifiuta; fuori il
   *  turno non si azzera da solo e il lancio passa. Un trucchetto con attacchi ancora da fare può prenderne il posto (Magia da
   *  Guerra): lì decide il server. */
  const spentTurnSlot = useCallback(async (spell: Spell): Promise<'action' | 'bonus_action' | 'reaction' | null> => {
    const ts = await qc.fetchQuery({ queryKey: ['turn-state', charId], queryFn: () => api.characters.turnState(charId), staleTime: 3000 })
      .catch(() => null)
    if (!ts?.in_encounter) return null
    const b = ts.turn
    const kind = parseCastingTime(spell.effective_casting_time ?? spell.casting_time)
    const free = (char?.active_states ?? []).find((s) => (s.data as { free_cast?: string } | undefined)?.free_cast === spell.srd_index)
    if (free && (free.data as { free_cast_slot?: string | null }).free_cast_slot === null) return null  // parte di un'altra azione
    if (kind === 'bonus_action') return b.bonus_used ? kind : null
    if (kind === 'reaction') return b.reaction_used ? kind : null
    if (kind !== 'action' || (b.extra_actions ?? 0) > 0) return null
    const attacksLeft = (ts.attacks_allowed ?? 1) - b.action_attacks
    return b.action_used || (b.action_attacks > 0 && !(spell.level === 0 && attacksLeft > 0)) ? kind : null
  }, [qc, charId, char?.active_states])

  const startCast = useCallback((spell: Spell, mode: RollMode) => {
    setCastMode(mode)
    useEffectPickStore.setState({ picked: {} })  // un lancio nuovo non eredita i bersagli dell'ultimo
    if (spell.effect?.lit && isAttackSpell(spell)) {
      beginAttack({ spell, slot: null, ritual: false, mode })
      return
    }
    if (spell.level === 0) {
      // Trucchetto — nessuno slot; la concentrazione si gestisce nello sheet danni se presente.
      withEffect(spell, 1, () => {
        if (attacksOnCast(spell)) {
          beginAttack({ spell, slot: null, ritual: false, mode })
        } else if (damageOnCast(spell) || isHealingSpell(spell)) {
          setPendingRitual(false)
          setPendingSlotLevel(0)
          setPendingSlotId(undefined)
          setRollDamageSpell(spell)
        } else {
          castMutation.mutate({ spell })
        }
      })
      return
    }
    // A volontà (Mille Forme): nessuno slot da scegliere. Solo per i lanci senza tiri: nessun incantesimo a volontà del catalogo li ha.
    if (spell.at_will && !isAttackSpell(spell) && !rollsDamageOnCast(spell) && !isHealingSpell(spell)) {
      withEffect(spell, spell.level, () => castMutation.mutate({ spell, free: true }))
      return
    }
    // Livellato — prima si sceglie lo slot (da cui dipende il numero di bersagli), poi i bersagli.
    setCastingSpell(spell)
  }, [beginAttack, castMutation, withEffect])

  const beginCast = useCallback((spell: Spell, mode: RollMode = 'normal') => {
    void (async () => {
      const spent = await spentTurnSlot(spell)
      if (spent) { haptic.error(); toast.error(t(`character.spells.turn_spent.${spent}`)); return }
      if (spell.effect?.lit || await confirmTurnRules(charId, spell.id)) startCast(spell, mode)
    })()
  }, [spentTurnSlot, charId, startCast, t])

  const needsUnpreparedWarn = useCallback((spell: Spell) =>
    !!spellcasting?.has_preparing_class && spell.level >= 1 && !spell.is_prepared,
  [spellcasting])

  /** Se l'incantesimo toglie condizioni, chiede cosa e a chi e poi prosegue con `next`; altrimenti prosegue subito. */
  const withRemoval = useCallback(async (spell: Spell, next: () => void) => {
    if (!spell.removal) { next(); return }
    const allies = spell.removal.ally ? await api.characters.sessionAllies(charId).catch(() => []) : []
    setRemovalAsk({ spell, allies, next })
  }, [charId])

  const proceedSlotCastNow = useCallback((spell: Spell, slot: SpellSlot) => {
    if (attacksOnCast(spell)) {
      beginAttack({ spell, slot, ritual: false, mode: castMode })
      return
    }
    if (damageOnCast(spell) || isHealingSpell(spell)) {
      // Consumo slot differito al bottone Roll dello sheet danni.
      setPendingRitual(false)
      setPendingSlotLevel(slot.level)
      setPendingSlotId(slot.id)
      setRollDamageSpell(spell)
      return
    }
    castMutation.mutate({ spell, slot })
  }, [beginAttack, castMutation, castMode])
  const proceedSlotCast = useCallback((spell: Spell, slot: SpellSlot) => { void withRemoval(spell, () => withEffect(spell, slot.level, () => proceedSlotCastNow(spell, slot))) }, [withRemoval, withEffect, proceedSlotCastNow])

  const proceedRitualCastNow = useCallback((spell: Spell) => {
    if (attacksOnCast(spell)) {
      beginAttack({ spell, slot: null, ritual: true, mode: castMode })
      return
    }
    if (damageOnCast(spell) || isHealingSpell(spell)) {
      setPendingRitual(true)
      setPendingSlotLevel(null)
      setPendingSlotId(undefined)
      setRollDamageSpell(spell)
      return
    }
    castMutation.mutate({ spell, ritual: true })
  }, [beginAttack, castMutation, castMode])
  const proceedRitualCast = useCallback((spell: Spell) => withEffect(spell, spell.level, () => proceedRitualCastNow(spell)), [withEffect, proceedRitualCastNow])

  // Coi punti ki: il costo è del privilegio, il server lo ricontrolla. Con i dadi, il lancio avviene al primo tiro (come uno slot).
  const proceedKiCastNow = useCallback((spell: Spell, extra: number) => {
    if (damageOnCast(spell)) {
      setPendingRitual(false)
      setPendingSlotLevel(spell.level + extra)
      setPendingSlotId(undefined)
      setPendingKi(extra)
      setRollDamageSpell(spell)
      return
    }
    castMutation.mutate({ spell, ki: extra })
  }, [castMutation])
  const proceedKiCast = useCallback((spell: Spell, extra: number) => withEffect(spell, spell.level + extra, () => proceedKiCastNow(spell, extra)), [withEffect, proceedKiCastNow])

  // Senza slot: i dadi di danno passano dal foglio dei danni, che fa il lancio al primo tiro.
  const proceedFreeCastNow = useCallback((spell: Spell) => {
    if (damageOnCast(spell) && !isAttackSpell(spell) && !isHealingSpell(spell)) {
      setPendingRitual(false)
      setPendingSlotLevel(spell.level)
      setPendingSlotId(undefined)
      setPendingFree(true)
      setRollDamageSpell(spell)
      return
    }
    castMutation.mutate({ spell, free: true })
  }, [castMutation])
  const proceedFreeCast = useCallback((spell: Spell) => { void withRemoval(spell, () => withEffect(spell, spell.level, () => proceedFreeCastNow(spell))) }, [withRemoval, withEffect, proceedFreeCastNow])

  const handleCastSlot = useCallback((slot: SpellSlot) => {
    if (!castingSpell) return
    if (needsUnpreparedWarn(castingSpell)) {
      setConfirmCast({ spell: castingSpell, slot })
      return
    }
    proceedSlotCast(castingSpell, slot)
  }, [castingSpell, needsUnpreparedWarn, proceedSlotCast])

  // La preparazione di un rituale la giudica il server, per edizione e classe (`prepareCast`).
  const handleCastRitual = useCallback(() => {
    if (castingSpell) proceedRitualCast(castingSpell)
  }, [castingSpell, proceedRitualCast])

  // Un Arcanum Mistico non usa slot; una supplica «con uno slot di Patto» solo quelli del Patto.
  const availableSlotsFor = (spell: Spell) =>
    spell.pact_cast?.kind === 'arcanum' && !spell.pact_cast.also_slot ? [] : spellSlots
      .filter((s) => s.level >= spell.level && s.available > 0 && (!spell.pact_cast?.pact_only || s.is_pact))
      .sort((a, b) => a.level - b.level)

  const isSpellPending = useCallback((spellId: number) =>
    (castMutation.isPending && castMutation.variables?.spell.id === spellId)
    || (attackMutation.isPending && attackMutation.variables?.spell.id === spellId),
  [castMutation.isPending, castMutation.variables,
    attackMutation.isPending, attackMutation.variables])

  const concentrationLevel = (char?.settings as { concentration_level?: number } | undefined)?.concentration_level
  /** A segno: le opzioni dopo il colpo (Deflagrazione Respingente, manovre 2024) si scelgono qui e si pagano col danno. */
  const openDamageAfterAttack = async () => {
    if (!attackState) return
    const { result, spell } = attackState
    const hit = result.is_fumble ? undefined : await askRollOptions(charId, { roll: 'attack', spell_id: spell.id }, 'after_hit', {
      summary: t('character.roll_options.summary', {
        total: result.to_hit_total, die: result.to_hit_die, bonus: `${result.to_hit_bonus >= 0 ? '+' : ''}${result.to_hit_bonus}`,
      }),
    })
    if (hit?.outcome === 'miss') {
      await refundMiss()
      setAttackState(raysLeft(result) ? { ...attackState, hit: true, rayDone: true } : null)
      return
    }
    setPendingRitual(attackState.ritual)
    // la lama già creata (Lama Infuocata) fa i danni dello slot del suo lancio
    setPendingSlotLevel(attackState.slot?.level ?? (spell.effect?.lit && spell.level > 0 ? concentrationLevel : undefined) ?? 0)
    setPendingSlotId(attackState.slot?.id)
    setDamageAfterAttack({ critical: result.is_critical, hit })
    setRollDamageSpell(spell)
    setAttackState(raysLeft(result) ? { ...attackState, hit: true } : null)  // con altri raggi l'esito torna, chiuso il foglio dei danni
  }

  /** Il raggio non colpisce: torna ciò che si paga solo se il tiro riesce, e si passa al seguente. */
  const nextRay = async (mode: RollMode) => {
    if (!attackState) return
    if (!attackState.rayDone) await refundMiss()
    const { spell, slot, ritual } = attackState
    attackMutation.mutate({ spell, slot, ritual, mode, ray: true })
  }
  const refundMiss = async () => {
    const turn = await api.characters.turnState(charId).catch(() => null)
    if (Object.keys(turn?.turn.last_roll?.refundable ?? {}).length === 0) return
    await api.characters.lastRollRefund(charId).catch(() => toast.warning(t('character.roll_options.refund_failed')))
  }

  /** Incantesimo attivo che fa danni anche nei turni dopo (Guardiani spirituali, Raggio di luna): si ritira senza slot. */
  const canRollActiveDamage = (spell: Spell) =>
    char?.concentrating_spell_id === spell.id && rollsDamageAgain(spell) && !(spell.effect?.lit && isAttackSpell(spell))
  const rollActiveDamage = (spell: Spell) => {
    setPendingRitual(false)
    setPendingSlotLevel(INITIAL_UPCAST_ONLY.has(spell.srd_index ?? '') ? spell.level : concentrationLevel ?? spell.level)
    setPendingSlotId(undefined)
    setDamageAfterAttack({ critical: false, later: true })  // lo slot l'ha già speso il lancio
    setRollDamageSpell(spell)
  }

  const closeDamage = () => {
    setRollDamageSpell(null)
    setPendingSlotLevel(null)
    setPendingSlotId(undefined)
    setPendingKi(null)
    setPendingFree(false)
    setPendingRitual(false)
    setDamageAfterAttack(null)
  }
  const closeCastSheet = () => {
    useRemovalStore.setState({ chosen: {} })  // la scelta di un lancio annullato non passa al prossimo
    useEffectPickStore.setState({ picked: {} })
    closeDamage()
    setCastingSpell(null)
  }

  // Slot e danni sono due passi dello stesso sheet: il contenuto scorre, lo sheet resta.
  const step = rollDamageSpell ? 'damage' : castingSpell ? 'slot' : null
  const stepDir = step === 'damage' ? 1 : -1
  const elements = (
    <>
      <Sheet
        open={step !== null}
        onClose={closeCastSheet}
        title={rollDamageSpell
          ? t(isHealingSpell(rollDamageSpell) ? 'character.spells.roll_healing.title' : 'character.spells.roll_damage.title', { name: rollDamageSpell.name })
          : t('character.spells.cast_slot_title')}
      >
        {/* custom: il pannello che esce legge la direzione nuova, non quella del suo ultimo render. */}
        <AnimatePresence mode="wait" initial={false} custom={stepDir}>
          <m.div
            key={step ?? 'none'}
            custom={stepDir}
            variants={STEP_VARIANTS}
            initial="enter"
            animate="center"
            exit="exit"
            transition={{ duration: 0.16, ease: 'easeOut' }}
          >
            {step === 'slot' && castingSpell && (
              <CastSpellModal
                spell={castingSpell}
                availableSlots={availableSlotsFor(castingSpell)}
                freeOnly={castingSpell.pact_cast?.kind === 'arcanum' && !castingSpell.pact_cast.also_slot}
                canRitual={!!castingSpell.is_ritual && (!!spellcasting?.has_ritual_caster || !!spellcasting?.ritual_only_spell_ids?.includes(castingSpell.id))}
                onCast={handleCastSlot}
                onCastRitual={handleCastRitual}
                canFreeCast={freeCastFor(castingSpell)}
                onCastFree={() => proceedFreeCast(castingSpell)}
                kiCast={castingSpell.ki_cast}
                onCastKi={(extra) => proceedKiCast(castingSpell, extra)}
                onCreateSlot={(level) => createSlotMutation.mutate(level)}
                onCancel={closeCastSheet}
                isPending={castMutation.isPending}
                isCreatingSlot={createSlotMutation.isPending}
              />
            )}
            {step === 'damage' && isHealingSpell(rollDamageSpell) && (
              <SpellHealingSheet
                charId={charId}
                spell={rollDamageSpell}
                slotLevel={pendingSlotLevel}
                slotId={pendingSlotId}
                asRitual={pendingRitual}
                alreadyCast={damageAfterAttack !== null}
                onClose={closeCastSheet}
                onBack={castingSpell ? closeDamage : undefined}
              />
            )}
            {step === 'damage' && !isHealingSpell(rollDamageSpell) && (
              <SpellDamageSheet
                charId={charId}
                spell={rollDamageSpell}
                slotLevel={pendingSlotLevel}
                slotId={pendingSlotId}
                kiExtra={pendingKi}
                freeCast={pendingFree}
                asRitual={pendingRitual}
                slotAlreadyConsumed={damageAfterAttack !== null}
                initialCritical={damageAfterAttack?.critical ?? false}
                hitChoice={damageAfterAttack?.hit}
                laterTurn={damageAfterAttack?.later}
                onRolled={() => setAttackState((prev) => prev && { ...prev, rayDone: true })}
                onClose={closeCastSheet}
                onBack={castingSpell ? closeDamage : undefined}
              />
            )}
          </m.div>
        </AnimatePresence>
      </Sheet>

      <ConfirmSheet
        open={confirmCast !== null}
        onClose={() => setConfirmCast(null)}
        title={t('character.spells.unprepared_cast_title')}
        body={confirmCast
          ? t('character.spells.unprepared_cast_body', { name: confirmCast.spell.name })
          : undefined}
        confirmLabel={t('character.spells.cast_anyway')}
        cancelLabel={t('common.cancel')}
        loading={castMutation.isPending}
        onConfirm={() => {
          if (!confirmCast) return
          proceedSlotCast(confirmCast.spell, confirmCast.slot)
          setConfirmCast(null)
        }}
      />

      {removalAsk?.spell.removal && (
        <AllyTargetSheet
          title={removalAsk.spell.name}
          allies={removalAsk.allies}
          onPick={() => {}}
          onClose={() => setRemovalAsk(null)}
          removal={{
            ...removalAsk.spell.removal,
            maxTargets: removalAsk.spell.removal.max_targets,
            onConfirm: (choice) => {
              useRemovalStore.setState(({ chosen }) => ({ chosen: { ...chosen, [removalAsk.spell.id]: choice } }))
              const { next } = removalAsk
              setRemovalAsk(null)
              next()
            },
          }}
        />
      )}

      {effectAsk?.spell.effect && (
        <SpellEffectAsk
          charId={charId}
          title={effectAsk.spell.name}
          effect={effectAsk.spell.effect}
          slotLevel={effectAsk.level}
          onClose={() => { setEffectAsk(null); useEffectPickStore.setState({ picked: {} }) }}
          onConfirm={(pick) => {
            const { spell, next } = effectAsk
            useEffectPickStore.setState(({ picked }) => ({ picked: { ...picked, [spell.id]: pick } }))
            setEffectAsk(null)
            next()
          }}
        />
      )}

      <Sheet open={castNotes !== null} onClose={() => setCastNotes(null)} title={t('character.roll_options.title_cast')}>
        <div className="p-5 space-y-3">
          <RollNotes charId={charId} optionResult={castNotes ?? undefined} />
          <Button variant="secondary" fullWidth onClick={() => setCastNotes(null)}>{t('common.close')}</Button>
        </div>
      </Sheet>

      {attackState && step === null && (
        <SpellAttackModal
          charId={charId}
          result={attackState.result}
          canRollDamage={!!attackState.spell.damage_dice
            && (!attackState.result.is_fumble || (!!attackState.result.twinned_attack && !attackState.result.twinned_attack.is_fumble))}
          onRollDamage={() => void openDamageAfterAttack()}
          onClose={() => setAttackState(null)}
          inspirationAvailable={canRerollInspiration(char) && !attackState.hit}
          isRerolling={attackRerollMutation.isPending}
          wasRerolled={attackState.wasRerolled}
          onInspirationReroll={() => attackRerollMutation.mutate(attackState.spell)}
          rayDone={attackState.rayDone}
          onNextRay={raysLeft(attackState.result) ? (mode) => void nextRay(mode) : undefined}
          isRollingRay={attackMutation.isPending}
          afterRollRow={!attackState.hit && (
            <AfterRollOptions
              charId={charId}
              query={{ roll: 'attack', spell_id: attackState.spell.id }}
              rollToken={attackMutation.submittedAt}
              onResult={(roll) => setAttackState((prev) => prev && {
                ...prev,
                result: {
                  ...prev.result, to_hit_die: roll.die, dice: roll.dice, mode: roll.mode, notes: roll.notes,
                  to_hit_bonus: roll.total - roll.die, to_hit_total: roll.total, is_critical: roll.is_critical,
                  is_fumble: roll.is_fumble, forced_hit: roll.forced_hit,
                },
              })}
            />
          )}
        />
      )}

    </>
  )

  return { beginCast, isSpellPending, canRollActiveDamage, rollActiveDamage, elements }
}
