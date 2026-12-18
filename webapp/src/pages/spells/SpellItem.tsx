import React, { useState, useRef, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { m, AnimatePresence } from 'framer-motion'
import { Clock, Timer, Pencil, Trash2, Ban, MoreVertical, Info, Bookmark, BookmarkCheck, Pin, BookOpen } from 'lucide-react'
import {
  GiCrosshair as Crosshair, GiPotionBall as FlaskConical,
  GiCrossedSwords as Swords, GiCheckedShield as Shield,
  GiSparkles as Sparkles,
} from 'react-icons/gi'
import Pressable from '@/components/ui/Pressable'
import StatPill from '@/components/ui/StatPill'
import ExpandChevron from '@/components/ui/ExpandChevron'
import RollButton from '@/components/ui/RollButton'
import { isAttackSpell, isHitOnlySpell } from '@/lib/spellType'
import { isHealingSpell } from '@/lib/spellHealing'
import { scaleCantripDice } from '@/lib/dnd'
import { localizeDistances } from '@/lib/format'
import { damageTypeLabel } from '@/lib/damageModifier'
import { ledgerEntry } from '@/styles/ledger'
import type { RollMode } from '@/api/client'
import type { Spell } from '@/types'
import { bookModes } from '@/lib/spellbook'

interface SpellItemProps {
  spell: Spell
  isExpanded: boolean
  onToggle: () => void
  onUse: (mode: RollMode) => void
  /** Livello totale del personaggio: scala il dado dei trucchetti. */
  totalLevel?: number
  onConcentrationToggle: () => void
  onEdit: () => void
  onRemove: () => void
  concentratingSpellId: number | null
  usePending: boolean
  /** True solo se il PG ha classi preparanti E spell.level >= 1. */
  showPreparedToggle: boolean
  onPreparedToggle: () => void
  preparedPending: boolean
  /** P4-scoped: true quando la concentrationMutation condivisa sta operando su questo spell. */
  concentrationPending: boolean
  /** Libro del Mago: apre la copia nel libro (solo per un incantesimo che ne fa parte). */
  onBook?: () => void
  /** Incantesimo attivo con danni nei turni successivi: tira i danni senza un altro slot. */
  onRollActiveDamage?: () => void
}

function SpellItemInner({
  spell,
  isExpanded,
  onToggle,
  onUse,
  totalLevel = 1,
  onConcentrationToggle,
  onEdit,
  onRemove,
  concentratingSpellId,
  usePending,
  showPreparedToggle,
  onPreparedToggle,
  preparedPending,
  concentrationPending,
  onBook,
  onRollActiveDamage,
}: SpellItemProps) {
  const { t, i18n } = useTranslation()
  const attackSaveLabel = (v?: string | null) => {
    const key = v?.trim().toUpperCase()
    if (!key) return ''
    if (key === 'ATK') return t('character.spells.attack_save.atk')
    if (key === 'SAVE') return t('character.spells.attack_save.save')
    return v ?? ''
  }
  const isConcentrating = concentratingSpellId === spell.id
  // Castabile = preparato, oppure stato preparazione non applicabile
  // (trucchetti, caster a conoscenza): variante piena come le abilità attive.
  const isCastable = !showPreparedToggle || spell.is_prepared
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!menuOpen) return
    const close = (e: Event) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('touchstart', close)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('touchstart', close)
    }
  }, [menuOpen])

  return (
    <div className={ledgerEntry(isExpanded)}>
      <div className={`w-full flex items-center gap-1 ${isExpanded ? 'px-3' : 'px-1'}`}>
        {showPreparedToggle && (
          <Pressable
            onClick={onPreparedToggle}
            pending={preparedPending}
            spinnerSize={12}
            className="hit-44 shrink-0 flex items-center justify-center w-8 h-8 rounded-lg
                       active:opacity-60 disabled:opacity-40"
            aria-pressed={spell.is_prepared}
            title={spell.is_prepared
              ? t('character.spells.prepared')
              : t('character.spells.not_prepared')}
          >
            {spell.is_prepared
              ? <BookmarkCheck size={16} className="text-dnd-gold-bright" />
              : <Bookmark size={16} className="text-dnd-text-faint" />}
          </Pressable>
        )}
        <Pressable
          className="my-[3px] flex-1 min-w-0 min-h-[48px] flex items-center gap-2 py-2 text-left"
          onClick={onToggle}
        >
          <span className={`flex-1 min-w-0 truncate font-body font-semibold text-sm ${
            isConcentrating ? 'text-dnd-arcane-bright' : isCastable ? 'text-dnd-text' : 'text-dnd-text-faint'
          }`}>{spell.name}</span>
          <div className="flex gap-1.5 shrink-0 items-center">
            {spell.is_concentration && (
              <span title={t('character.spells.badge_concentration')}>
                <StatPill tone="arcane" size="sm" value="C" aria-label={t('character.spells.badge_concentration')} />
              </span>
            )}
            {spell.is_ritual && (
              <span title={t('character.spells.badge_ritual')}>
                <StatPill tone="cobalt" size="sm" value="R" aria-label={t('character.spells.badge_ritual')} />
              </span>
            )}
            {spell.has_book && (
              <span title={t(spell.in_spellbook ? (spell.in_backup ? 'character.spells.book.badge_backup' : 'character.spells.book.badge') : 'character.spells.book.badge_outside')}>
                <BookOpen size={12} className={spell.in_spellbook ? 'text-dnd-gold-bright' : 'text-dnd-text-faint'} aria-label={t(spell.in_spellbook ? 'character.spells.book.badge' : 'character.spells.book.badge_outside')} />
              </span>
            )}
            {spell.is_pinned && <Pin size={12} className="text-dnd-gold-bright shrink-0" />}
          </div>
          <ExpandChevron open={isExpanded} />
        </Pressable>
      </div>

      <AnimatePresence initial={false}>
        {isExpanded && (
          <m.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.22 }}
          >
            <div className="px-3 pb-3 space-y-3 border-t border-dnd-gold-dim/10">
              {/* Description */}
              {spell.description && (
                <p className="text-sm text-dnd-text mt-2 whitespace-pre-wrap leading-relaxed italic">
                  {spell.description}
                </p>
              )}

              {/* Stats chips */}
              {((spell.effective_casting_time ?? spell.casting_time) || (spell.effective_range_area ?? spell.range_area) || (spell.effective_components ?? spell.components) || spell.duration || spell.damage_dice || spell.attack_save) && (
                <div className="grid grid-cols-2 gap-1.5">
                  {(spell.effective_casting_time ?? spell.casting_time) && (
                    <div className="flex items-center gap-1.5 bg-dnd-chip-bg rounded-lg px-2 py-1.5">
                      <Clock size={12} className="text-dnd-gold-dim shrink-0" />
                      <span className="text-xs font-medium text-dnd-text truncate">{spell.effective_casting_time ?? spell.casting_time}</span>
                    </div>
                  )}
                  {(spell.effective_range_area ?? spell.range_area) && (
                    <div className="flex items-center gap-1.5 bg-dnd-chip-bg rounded-lg px-2 py-1.5">
                      <Crosshair size={12} className="text-dnd-gold-dim shrink-0" />
                      <span className="text-xs font-medium text-dnd-text truncate">{localizeDistances(spell.effective_range_area ?? spell.range_area ?? '', i18n.language)}</span>
                    </div>
                  )}
                  {(spell.effective_components ?? spell.components) && (
                    <div className="flex items-center gap-1.5 bg-dnd-chip-bg rounded-lg px-2 py-1.5">
                      <FlaskConical size={12} className="text-dnd-gold-dim shrink-0" />
                      <span className="text-xs font-medium text-dnd-text truncate">{spell.effective_components ?? spell.components}</span>
                    </div>
                  )}
                  {spell.duration && (
                    <div className="flex items-center gap-1.5 bg-dnd-chip-bg rounded-lg px-2 py-1.5">
                      <Timer size={12} className="text-dnd-gold-dim shrink-0" />
                      <span className="text-xs font-medium text-dnd-text truncate">{spell.duration}</span>
                    </div>
                  )}
                  {spell.damage_dice && (
                    <div className="flex items-center gap-1.5 bg-dnd-chip-bg rounded-lg px-2 py-1.5">
                      <Swords size={12} className="text-dnd-gold-dim shrink-0" />
                      <span className="text-xs font-medium text-dnd-text truncate">{spell.rays ? `${spell.damage_dice} × ${spell.rays}` : spell.level === 0 ? scaleCantripDice(spell.damage_dice, totalLevel) : spell.damage_dice}{spell.effect?.choices.some((c) => c.key === 'damage_type') ? ` ${t('character.spells.damage_type_choice')}` : spell.damage_type ? ` ${damageTypeLabel(t, spell.damage_type)}` : ''}</span>
                    </div>
                  )}
                  {attackSaveLabel(spell.attack_save) && (
                    <div className="flex items-center gap-1.5 bg-dnd-chip-bg rounded-lg px-2 py-1.5">
                      <Shield size={12} className="text-dnd-gold-dim shrink-0" />
                      <span className="text-xs font-medium text-dnd-text truncate">
                        {attackSaveLabel(spell.attack_save)}
                        {spell.attack_save?.trim().toUpperCase() === 'SAVE' && spell.save_dc != null && (
                          <span className="tabular-nums"> · {t('character.spells.save_dc', { dc: spell.save_dc })}</span>
                        )}
                      </span>
                    </div>
                  )}
                </div>
              )}

              {/* Higher level note */}
              {spell.higher_level && (
                <div className="bg-dnd-highlight/10 border border-dnd-highlight/20 rounded-lg px-2 py-1.5">
                  <span className="text-xs uppercase tracking-wide text-dnd-highlight-muted block mb-0.5">{t('character.spells.chip_higher_level')}</span>
                  <p className="text-xs text-dnd-highlight-muted leading-relaxed">{spell.higher_level}</p>
                </div>
              )}

              {/* Concentration workflow hint — clarifies that conc starts on cast,
                  and the toggle button is for manual control only. */}
              {spell.pact_cast?.feature_key === 'wizard.shapechanger' && (
                <p className="text-xs text-dnd-text-muted font-body italic leading-snug">{t('character.spells.pact_note.shapechanger')}</p>
              )}
              {spell.is_concentration && (
                <div className="flex items-start gap-1.5 text-xs text-dnd-text-muted font-body italic leading-snug">
                  <Info size={11} className="text-dnd-arcane-bright shrink-0 mt-0.5" />
                  <span>{t('character.spells.concentration_help')}</span>
                </div>
              )}

              {/* Action buttons */}
              <div className="flex gap-2 flex-wrap border-t border-dnd-gold-dim/10 pt-2">
                {onRollActiveDamage && (
                  <Pressable
                    onClick={onRollActiveDamage}
                    className="flex items-center gap-1 text-xs font-medium px-3 min-h-11 rounded-lg
                               bg-dnd-arcane/10 text-dnd-arcane-bright border border-dnd-arcane/30
                               active:opacity-60"
                  >
                    <Sparkles size={12} />
                    {t(isHealingSpell(spell) ? 'character.spells.roll_active_healing' : 'character.spells.roll_active_damage')}
                  </Pressable>
                )}
                {isHitOnlySpell(spell) ? null : isAttackSpell(spell) ? (
                  // Spell attack: long press opens the advantage/disadvantage menu.
                  <RollButton
                    onRoll={onUse}
                    pending={usePending}
                    ariaLabel={`${t('character.spells.use')} ${spell.name}`}
                    className="flex items-center gap-1 text-xs font-medium px-3 min-h-11 rounded-lg
                               bg-dnd-success/20 text-dnd-success-text border border-dnd-success/30
                               active:opacity-60"
                  >
                    <Sparkles size={12} />
                    {t(spell.effect?.lit ? 'character.spells.hurl' : 'character.spells.use')}
                  </RollButton>
                ) : (
                  <Pressable
                    onClick={() => onUse('normal')}
                    pending={usePending}
                    spinnerSize={12}
                    className="flex items-center gap-1 text-xs font-medium px-3 min-h-11 rounded-lg
                               bg-dnd-success/20 text-dnd-success-text border border-dnd-success/30
                               active:opacity-60 disabled:opacity-30"
                  >
                    <Sparkles size={12} />
                    {t('character.spells.use')}
                  </Pressable>
                )}

                {showPreparedToggle && (
                  <Pressable
                    onClick={onPreparedToggle}
                    pending={preparedPending}
                    spinnerSize={12}
                    className={`flex items-center gap-1 text-xs font-medium px-3 min-h-11 rounded-lg
                                border active:opacity-60 disabled:opacity-30
                                ${spell.is_prepared
                                  ? 'bg-dnd-gold-bright/15 text-dnd-gold-bright border-dnd-gold-bright/40'
                                  : 'bg-dnd-surface-raised text-dnd-text-muted border-dnd-border'}`}
                  >
                    {spell.is_prepared ? <BookmarkCheck size={12} /> : <Bookmark size={12} />}
                    {spell.is_prepared
                      ? t('character.spells.prepared')
                      : t('character.spells.prepare')}
                  </Pressable>
                )}

                {spell.has_book && onBook && bookModes(spell).length > 0 && (
                  <Pressable
                    onClick={onBook}
                    className="flex items-center gap-1 text-xs font-medium px-3 min-h-11 rounded-lg border border-dnd-border
                               bg-dnd-surface-raised text-dnd-text active:opacity-60"
                  >
                    <BookOpen size={12} />
                    {t('character.spells.book.action')}
                  </Pressable>
                )}

                {spell.always_prepared && (
                  <span className="flex items-center gap-1 text-xs font-medium px-3 py-1.5 text-dnd-gold-bright">
                    <BookmarkCheck size={12} />
                    {t('character.spells.always_prepared')}
                  </span>
                )}

                {spell.is_concentration && (
                  <Pressable
                    onClick={onConcentrationToggle}
                    pending={concentrationPending}
                    spinnerSize={12}
                    title={t('character.spells.concentration_button_title')}
                    aria-label={t('character.spells.concentration_button_title')}
                    className={`flex items-center gap-1 text-xs font-medium px-3 min-h-11 rounded-lg
                                border active:opacity-60 cursor-help
                                ${isConcentrating
                                  ? 'bg-dnd-danger/20 text-dnd-crimson-bright border-dnd-danger/30'
                                  : 'bg-dnd-arcane/20 text-dnd-arcane-text border-dnd-arcane/30'
                                }`}
                  >
                    {isConcentrating ? <Ban size={12} /> : <FlaskConical size={12} />}
                    {isConcentrating
                      ? t('character.spells.stop_concentration')
                      : t('character.spells.concentration')}
                  </Pressable>
                )}
                <div ref={menuRef} className="relative ml-auto flex items-center">
                  <Pressable
                    onClick={() => setMenuOpen((v) => !v)}
                    aria-expanded={menuOpen}
                    className="flex items-center justify-center w-11 h-11 rounded-lg
                               bg-dnd-surface-raised border border-dnd-border
                               text-dnd-text-muted hover:text-dnd-gold-bright active:opacity-60"
                    title={t('character.spells.more_actions', { defaultValue: 'Altre azioni' })}
                  >
                    <MoreVertical size={14} />
                  </Pressable>
                  {menuOpen && (
                    <div
                      role="menu"
                      className="absolute right-0 bottom-full mb-1 z-20 min-w-[160px]
                                 rounded-xl border border-dnd-gold-dim/40 bg-dnd-surface-raised
                                 shadow-parchment-md overflow-hidden"
                    >
                      <Pressable
                        role="menuitem"
                        onClick={() => { setMenuOpen(false); onEdit() }}
                        className="w-full flex items-center gap-2 px-3 py-2.5 text-sm font-body text-dnd-text
                                   hover:bg-dnd-info/10 active:opacity-70 text-left"
                      >
                        <Pencil size={14} className="text-dnd-info-text" />
                        {t('character.spells.edit')}
                      </Pressable>
                      <Pressable
                        role="menuitem"
                        onClick={() => { setMenuOpen(false); onRemove() }}
                        className="w-full flex items-center gap-2 px-3 py-2.5 text-sm font-body
                                   text-dnd-crimson-bright border-t border-dnd-border
                                   hover:bg-dnd-danger/10 active:opacity-70 text-left"
                      >
                        <Trash2 size={14} />
                        {t('character.spells.forget')}
                      </Pressable>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </m.div>
        )}
      </AnimatePresence>
    </div>
  )
}

const SpellItem = React.memo(SpellItemInner)
export default SpellItem
