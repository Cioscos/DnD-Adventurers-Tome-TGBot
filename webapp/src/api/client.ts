/**
 * Typed API client for the FastAPI backend.
 *
 * Every request includes X-Telegram-Init-Data for server-side HMAC verification.
 * The base URL is read from VITE_API_BASE_URL (set in .env.local for dev).
 */

import { getDevUserId } from '@/auth/devUser'
import { getInitData } from '@/auth/telegram'
import type {
  HomebrewResource,
  HomebrewRule,
  HomebrewRuleCreate,
  HomebrewRuleUpdate,
  NotificationRead,
  TemplateDetailRead,
  TemplateRead,
} from '@/lib/homebrew/types'
import type {
  Ability,
  CharacterFull,
  TradeRequest,
  StashMoveRequest,
  DdbImportResult,
  ResolveChoiceBody,
  ClassOptionsState,
  CharacterSummary,
  CombatantPatch,
  GmConditionApply,
  ConcentrationSaveResult,
  Currency,
  CoinKey,
  CurrencyOpResult,
  DiceRollResult,
  EncounterLive,
  EncounterMode,
  GameSession,
  CampaignRead,
  CampaignSummary,
  LoreRead,
  LinkKind,
  Attitude,
  AtlasMap,
  AtlasMarker,
  AtlasMarkerCreate,
  AtlasMarkerUpdate,
  MarkerType,
  MarkerVisibility,
  ScheduleRead,
  CampaignDetail,
  CampaignMemberStatus,
  ActiveCampaignSession,
  SessionRecap,
  CampaignStash,
  VttLinkStatus,
  TurnState,
  TurnBlock,
  TurnSlot,
  ActiveState,
  FeatureUseResult,
  PendingSaveRollResult,
  GameSessionLive,
  HistoryEntry,
  HistoryRetentionPreview,
  Item,
  MapEntry,
  Note,
  NoteCampaign,
  ParticipantIdentity,
  RollDamageRequest,
  RollHealingRequest,
  RollHealingResult,
  RollDamageResult,
  SpellAttackRequest,
  SpellAttackResult,
  Companion,
  CompanionAttackResult,
  WildHealResult,
  BeastCommand,
  HitDiceResult,
  CompanionPayload,
  SessionFeedResponse,
  SessionMessage,
  ShareImportResult,
  SharePreview,
  Spell,
  SpellSlot,
} from '@/types'

export type RollMode = 'normal' | 'advantage' | 'disadvantage'

/** Come si copia un incantesimo nel Libro del Mago. */
export type SpellCopyMode = 'copy' | 'backup' | 'retranscribe'
export interface SpellCopyCost { hours: number; gold: number; halved: boolean }

/** Legacy single die (number) or the new `{dice, mode}` pair; omit values and the server rolls. */
export type D20Roll = number | ({ dice?: number[]; mode?: RollMode } & Partial<RollChoice>)

function d20Fields(roll: D20Roll | undefined): Record<string, unknown> {
  return typeof roll === 'object' ? { ...roll } : { die: roll }
}

// Conferma al tiro (GET /characters/{id}/roll-options)
export type RollOptionPhase = 'before' | 'after_roll' | 'after_hit' | 'after_damage' | 'damage_in'

export type RollOption = {
  key: string
  phase: RollOptionPhase
  label: string
  source: string
  dice: string | null
  bonus: number | null
  mode: 'advantage' | 'disadvantage' | null
  multiplier: number | null
  once_per_turn: boolean
  preselected?: boolean  // accesa di default nel prompt (Mira Costante, Attacco Furtivo col vantaggio); su `after_roll` si applica da sola (Benedizione)
  slot: string | null
  needs: string | null
  requires_input: 'slot' | 'recover' | null
  /** PF temporanei per un PG della serata: il giocatore sceglie a chi (senza scelta resta l'esito scritto). */
  gives_to_ally?: boolean
  input_options: { level: number; available: number; dice: string | null }[]
  auto_fail: boolean
  cost: { feature_key: string | null; amount: number; spell_slot_min: number | null } | null
  /** Una sola opzione del gruppo per richiesta. */
  group: string | null
  /** Quante opzioni del gruppo si scelgono insieme (assente: una). */
  group_max?: number | null
  /** Dadi tolti all'opzione indicata da `needs`. */
  dice_cost: number
  /** Non si può scegliere ora: il motivo, mostrato con l'opzione spenta (Veleno senza Kit da Avvelenatore). */
  unavailable?: string
  /** Solo `after_roll`: cosa fa al tiro già visto. */
  after?: 'add' | 'reroll' | 'succeed' | null
  /** Si rimborsa se il giocatore dichiara il tiro fallito. */
  pay_if_success?: boolean
  /** Si arma con ogni mancato dichiarato, anche col pulsante «Mancato». */
  on_miss?: boolean
  /** Portento: il d20 si sceglie fra questi valori salvati. */
  saved_dice?: number[]
  /** Solo `after_damage`: quanti dadi di danno ritirare; `keep_rolled`: solo al massimo, il nuovo si somma. */
  reroll_limit?: number | null
  keep_rolled?: boolean
  /** Lancio a distanza senz'armi (Deviare Proiettili): mai con l'arma impugnata. */
  ranged_unarmed?: boolean
  /** L'attacco che apre non è dell'azione Attacco (Colpi Agili, Raffica di Colpi): non pesa sul suo limite, come uno slot proprio. */
  outside_action?: boolean
  /** Scelta prima del tiro, apre opzioni dopo il colpo che ora non sono in elenco: il danno aspetta. */
  defers_damage?: boolean
}

/** Un risultato della tabella degli Impulsi di Magia Selvaggia (d100). */
export type WildSurgeEntry = { roll: number; lo: number; hi: number; label: string; name: { it: string; en: string }; text: { it: string; en: string } }

/** Esito di `POST /wild-magic/surge`: `pending` = Caos Controllato, due risultati fra cui scegliere. */
export type WildSurgeResult = {
  die: number | null
  triggered: boolean
  pending: boolean
  options: WildSurgeEntry[]
  applied: (WildSurgeEntry & {
    healed: number
    ignored?: boolean
    slot_level: number | null
    points: boolean
    extra_action: boolean
    dc: number | null
    state: { key: string; rounds_left: number | null } | null
    damage: { dice: string; type: string; rolls: number[]; total: number } | null
    extra_roll: { dice: string; rolls: number[]; total: number } | null
  }) | null
  tides_restored: boolean
}

export type RollOptionsQuery = {
  casting_level?: number
  /** Solo `cast`: lancio senza slot (gratuito o rituale), dove Magia Ammaliante non vale. */
  slotless?: boolean
  roll: 'attack' | 'spell_damage' | 'spell_healing' | 'weapon_damage' | 'skill' | 'ability' | 'save' | 'initiative' | 'damage_taken' | 'death_save' | 'cast'
  item_id?: number
  attack_mode?: string
  grip?: string
  spell_id?: number
  ability?: string
  skill?: string
  damage_type?: string
  /** Solo `damage_taken`: il danno che sta per essere inserito, per le opzioni che valgono solo se porta a 0 PF. */
  damage?: number
  /** Solo `ability`: prova con uno strumento in cui si è competenti (Conoscenza Potenziata da Psi). */
  proficient?: boolean
}

/** Corpo di POST /spells/{id}/use: `slot_id` sceglie il pool, `confirm` le regole accettate dal giocatore. */
export type SpellUseBody = Partial<RollChoice> & {
  slot_id?: number
  slot_level?: number | null
  as_ritual?: boolean
  /** Senza slot: lo autorizza uno stato attivo sul server (Lettura del Pensiero). */
  free_cast?: boolean
  /** Coi punti ki di un privilegio invece di uno slot; `ki_extra` ne aggiunge, uno per livello dell'incantesimo in più. */
  ki?: boolean
  ki_extra?: number
  confirm?: string[]
  /** Togliere condizioni (Task 48): `"self"`, l'id di un PG della serata o `"other"`; `conditions` assente se toglie tutto. */
  removal?: { targets: (number | string)[]; conditions?: string[] }
  /** Effetto sui bersagli (catalogo): id dei personaggi; assente = te stesso. */
  targets?: number[]
  choices?: Record<string, string>
}

export type RollChoice = {
  options: string[]
  option_inputs: Record<string, { slot_level: number } | { die: number } | { declared_only: number } | { target_character_id: number }>
  defer_damage?: boolean
  /** Solo dopo il tiro per colpire: il giocatore dichiara il mancato, ritira con l'ispirazione o usa un'opzione. */
  outcome?: 'miss' | 'reroll' | 'after_roll'
  after_option?: RollOption
  /** Solo lato client (mai inviato): una delle opzioni scelte ha uno slot di turno proprio (Frenesia, Ritorsione). */
  own_slot?: boolean
  /** Solo lato client: una delle opzioni scelte è il lancio a distanza senz'armi (le opzioni da mischia non valgono). */
  ranged?: boolean
  /** Solo lato client: vantaggio/svantaggio delle opzioni scelte, per animare tutti i d20 che conteranno. */
  modes?: ('advantage' | 'disadvantage')[]
}

export type TargetEffect = {
  condition: string | null
  save_ability: string | null
  save_alt_ability?: string | null
  save_dc: number | null
  rounds: number | null
  ends_at: { anchor: 'owner' | 'source' | 'active'; edge: 'start' | 'end'; count: number } | null
  on_failure_only: boolean
  damage_dice: string | null
  /** Altre condizioni che arrivano insieme alla prima, con lo stesso TS e la stessa durata (Sguardo Ipnotico). */
  also?: string[]
  /** Se il bersaglio porta già la condizione da te, la durata si rinnova senza un nuovo TS. */
  extends?: boolean
  /** Chi supera il TS non è più bersaglio di questo effetto fino al tuo prossimo riposo lungo. */
  immune_on_success?: boolean
  /** Il TS si ripete a inizio o fine turno del bersaglio (Collera della Natura). */
  repeat_save?: 'start' | 'end' | null
  /** Chiave del testo che il foglio traduce: ciò che il GM chiude o applica a mano. */
  note?: string | null
  /** La condizione cade con la concentrazione di chi l'ha imposta (le punizioni). */
  ends_with_concentration?: boolean
}

export type TargetEffectPreview = {
  result: TargetEffect
  combatants: { id: number; name: string; kind: 'pc' | 'monster'; immune?: boolean }[]
}

export type TargetEffectResult = {
  applied: boolean
  result: TargetEffect
  target_name: string | null
  pending_save_id: number | null
}

export type OptionResult = {
  keys: string[]
  extra_rolls: number[]
  extra_total: number
  /** Le opzioni che hanno dato i dadi di `extra_rolls` (Attacco Furtivo, Benedizione su un TS). */
  dice_keys?: string[]
  /** Attacco con arma: i dadi sommati al tiro per colpire (Benedizione), fuori da `extra_rolls` che lì sono di danno. */
  hit_rolls?: number[]
  hit_total?: number
  bonus: number
  multiplier: number
  spent: string[]
  /** Danno a parte: non scala col moltiplicatore e non si somma ai dadi extra. */
  separate_rolls?: number[]
  separate_total?: number
  /** Tipo di danno di ogni valore di `extra_rolls` (assente se nessun dado ne ha uno) e del danno a parte. */
  extra_types?: (string | null)[]
  separate_type?: string | null
  /** Esiti da mostrare al giocatore (CD, durata). */
  effects?: { it: string; en: string }[]
  /** Opzioni con un effetto da applicare a un combattente dell'incontro. */
  targets?: string[]
  /** Secondo tiro per colpire dell'opzione, fatto dal server. */
  second_die?: number | null
  second_total?: number | null
  damage_before?: number | null
  damage_after?: number | null
  /** Danno tenuto a 1 PF: i PF persi davvero (il toast non dice il colpo intero). */
  hp_lost?: number | null
  /** Riduzioni degli alleati (Intercettazione, Parole Taglienti). */
  allies?: { name: string; feature_key: string; reduction: number }[]
}

export type WaitingDonor = { character_id: number; name: string; feature_key: string }
export type AllyReactionOpened = { request_id: number | null; waiting: WaitingDonor[]; expires_in: number }
export type AllyReactionRead = {
  status: 'open' | 'closed'
  waiting: WaitingDonor[]
  answers: { name: string; feature_key: string; status: string; reduction: number | null }[]
  total_reduction: number
}
export type ReactionPrompt = {
  request_id: number; receiver_name: string; damage: number; damage_type: string | null; feature_key: string; dice: string
}
export type ReactionAnswerResult = { reduction: number; rolls: number[] }

export type RollResult = {
  die: number
  dice?: number[]
  mode?: RollMode
  notes?: string[]
  auto_fail?: boolean
  bonus: number
  total: number
  is_critical: boolean
  is_fumble: boolean
  description?: string
  option_result?: OptionResult
}

export type GrantItemPayload = {
  name: string
  description?: string
  weight: number
  quantity: number
  item_type: string
  item_metadata?: Record<string, unknown> | null
  is_equipped?: boolean
}

export type GMGrantItemResult = {
  user_id: number
  character_id: number | null
  item_id: number | null
  status: 'ok' | 'not_a_player' | 'no_character' | 'character_not_found'
}

export type GMGrantItemResponse = {
  results: GMGrantItemResult[]
}

export type WeaponAttackResult = {
  /** Il tiro ha chiuso uno stato che il mancato dichiarato rimette (Velo Psichico). */
  refundable?: boolean
  weapon_name: string
  to_hit_die: number
  dice?: number[]
  mode?: RollMode
  notes?: string[]
  to_hit_bonus: number
  to_hit_total: number
  is_critical: boolean
  is_fumble: boolean
  magic_bonus?: number
  proficiency_warning?: boolean
  damage_dice: string
  damage_rolls: number[]
  damage_bonus: number
  damage_total: number
  ammo?: { item_id: number; name: string; remaining: number } | null
  ammo_missing?: boolean
  option_result?: OptionResult
  /** Dadi bassi che un privilegio ha fatto ritirare, `[vecchio, nuovo]` (Combattere con Armi Possenti). */
  rerolled?: [number, number][]
  /** Attacco in sospeso: il danno finale passa da `attackDamage`. */
  attack_id?: string
  /** Colpo a segno per un privilegio, qualunque sia il d20. */
  forced_hit?: boolean
  /** Mancato, con il danno di un'opzione (Graze). */
  grazed?: boolean
  /** Colpo senz'armi 2024: niente tiro per colpire, il bersaglio fa un TS contro `save_dc`. */
  effect?: 'grapple' | 'shove'
  save_dc?: number
  /** Tipo di danno del colpo senz'armi e se conta come magico (Colpi Ki Potenziati). */
  damage_type?: string
  is_magic?: boolean
  /** `[lati, valore]` dei dadi ritirabili (arma e dadi delle opzioni), con l'indice con cui il server li conosce. */
  reroll_dice?: [number, number][]
}

/** Il tiro dopo un privilegio usato a esito noto. */
export type LastRollResult = RollResult & {
  /** Opzioni da rimborsare se il giocatore dichiara il fallimento. */
  refundable?: string[]
  forced_hit?: boolean
  passed?: boolean
  condition_removed?: boolean
  save?: PendingSaveRollResult['save']
  attack?: WeaponAttackResult
  death?: DeathSaveRollResult
  concentration?: ConcentrationSaveResult
}

export type HitDiceSpendResult = {
  rolls: number[]
  con_bonus: number
  healed: number
  new_current_hp: number
  homebrew_notifications?: Array<Record<string, unknown>> | null
  /** Canto di Riposo di un bardo al tavolo: il dado extra, già compreso in `healed`. */
  song_die?: number | null
  song_rolls?: number[]
}

export type RestPreview = {
  hp_gain: number
  hit_dice_regain: Record<string, number>
  slots: Record<string, number>
  pact_slots: number
  abilities: string[]
  homebrew_resources: string[]
  item_charges: { name: string; gain: number | null; formula: string | null; full: boolean }[]
  exhaustion_change: number
  ends_concentration: boolean
  /** Riposo lungo a meno di 24 h (2014) / 16 h (2024) dal precedente: serve «Riposa comunque». */
  too_soon?: boolean
  /** Ore intere dall'ultimo riposo lungo, solo con `too_soon`. */
  hours_since_long_rest?: number | null
}

export type DeathSaveRollResult = {
  die: number
  dice?: number[]
  mode?: RollMode
  notes?: string[]
  bonus?: number
  outcome: 'nat20' | 'nat1' | 'success' | 'failure' | 'revived'
  successes: number
  failures: number
  stable: boolean
  revived: boolean
  current_hp: number
  option_result?: OptionResult
}

export type DiceResultEntryBody = {
  kind: 'd4' | 'd6' | 'd8' | 'd10' | 'd12' | 'd20'
  value: number
}

export type DiceResultRequestBody = {
  rolls: DiceResultEntryBody[]
  label?: string | null
  modifier?: number
  notation?: string | null
  with_inspiration?: boolean
  total?: number | null
  mode?: RollMode
}

export type { ConcentrationSaveResult } from '@/types'

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: unknown,
  ) {
    const detailStr = typeof detail === 'string' ? detail : JSON.stringify(detail)
    super(`API ${status}: ${detailStr}`)
    this.name = 'ApiError'
  }
}

function authHeaders(): Record<string, string> {
  const headers: Record<string, string> = {
    'X-Telegram-Init-Data': getInitData(),
  }
  const devUserId = getDevUserId()
  if (devUserId) headers['X-Dev-User-Id'] = devUserId
  return headers
}

// Una richiesta appesa (Wi-Fi del locale, tunnel che cade) lasciava lo spinner
// `pending` per sempre: oltre questa soglia si fallisce e la UI può reagire.
const REQUEST_TIMEOUT_MS = 20_000

function timeoutSignal(): AbortSignal | undefined {
  return typeof AbortSignal !== 'undefined' && typeof AbortSignal.timeout === 'function'
    ? AbortSignal.timeout(REQUEST_TIMEOUT_MS)
    : undefined
}

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...options,
    signal: options.signal ?? timeoutSignal(),
    headers: {
      'Content-Type': 'application/json',
      ...authHeaders(),
      ...options.headers,
    },
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }))
    throw new ApiError(res.status, body.detail ?? res.statusText)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

async function requestFormData<T>(
  path: string,
  formData: FormData,
  method: 'POST' | 'PATCH' | 'PUT' = 'POST',
): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method,
    headers: authHeaders(),
    body: formData,
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }))
    throw new ApiError(res.status, body.detail ?? res.statusText)
  }
  return res.json() as Promise<T>
}

// XHR-based upload — exposes upload.onprogress for percent UI. Fetch + ReadableStream
// can't observe outbound progress in browsers, so we keep XMLHttpRequest here.
function requestFormDataWithProgress<T>(
  path: string,
  formData: FormData,
  onProgress: (pct: number) => void,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${BASE_URL}${path}`)
    for (const [name, value] of Object.entries(authHeaders())) {
      xhr.setRequestHeader(name, value)
    }
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100))
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as T)
        } catch {
          reject(new ApiError(xhr.status, 'Invalid JSON response'))
        }
      } else {
        let detail = xhr.statusText
        try {
          detail = (JSON.parse(xhr.responseText) as { detail?: string }).detail ?? detail
        } catch {
          /* keep statusText */
        }
        reject(new ApiError(xhr.status, detail))
      }
    }
    xhr.onerror = () => reject(new ApiError(0, 'Network error'))
    xhr.onabort = () => reject(new ApiError(0, 'Upload aborted'))
    xhr.send(formData)
  })
}

// ---------------------------------------------------------------------------
// Characters
// ---------------------------------------------------------------------------

type AttackChoice = {
  grip?: 'one' | 'two'
  attack_mode?: 'melee' | 'thrown' | 'offhand'
  ability?: 'strength' | 'dexterity'
  confirm_extra_attack?: boolean
  effect?: 'grapple' | 'shove'
}

function attackBody(
  withInspiration: boolean,
  roll: D20Roll | undefined,
  choice?: AttackChoice,
): string | undefined {
  const fields = roll === undefined ? {} : d20Fields(roll)
  if (!withInspiration && roll === undefined && !choice) return undefined
  return JSON.stringify({
    ...(withInspiration ? { with_inspiration: true } : {}),
    ...fields,
    ...choice,
  })
}

/** Il titolo di una nota nell'indirizzo. «..» il browser lo risolve (DELETE …/notes/.. eliminerebbe il personaggio): non parte. */
function noteSegment(title: string): string {
  if (title.split('/').some((p) => p === '.' || p === '..')) throw new Error('invalid note title')
  return encodeURIComponent(title)
}

export const api = {
  health: () => request<{ status: string; version: string | null }>('/health'),

  me: () => request<{ user_id: number }>('/auth/me'),

  characters: {
    list: () => request<CharacterSummary[]>('/characters'),
    get: (id: number) => request<CharacterFull>(`/characters/${id}`),
    create: (
      name: string,
      initialClass?: {
        class_name: string
        level?: number
        hit_die?: number
        spellcasting_ability?: string | null
        skill_choices?: string[]
      } | null,
      identity?: {
        race?: string
        gender?: string
        alignment?: string
        background?: string
        languages?: string[]
        personality?: { traits: string }
      } | null,
      extras?: {
        ability_scores?: Record<string, number>
        species?: object
        skills?: Record<string, boolean>
        starting_equipment?: number[]
        /** Solo 2014: monete tirate dal server al posto dell'equipaggiamento di classe. */
        starting_wealth?: boolean
        rules_edition?: '2014' | '2024'
        /** Talento d'Origine 2024 scelto nella creazione guidata. */
        origin_feat?: string
        /** Solo 2024: specie del catalogo con le sue scelte (lignaggio, taglia, ...). */
        species_2024?: { key: string; options: Record<string, string> }
        /** Solo 2024: background del catalogo; il suo talento d'Origine sostituisce `origin_feat`. */
        background_2024?: { key: string; increases: Record<string, number>; tool?: string; equipment: 'pack' | 'gold' }
      },
    ) =>
      request<CharacterFull>('/characters', {
        method: 'POST',
        body: JSON.stringify({
          name,
          ...(initialClass ? { initial_class: initialClass } : {}),
          ...(identity ? { identity } : {}),
          ...extras,
        }),
      }),
    update: (id: number, data: Record<string, unknown>) =>
      request<CharacterFull>(`/characters/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      }),
    delete: (id: number) =>
      request<void>(`/characters/${id}`, { method: 'DELETE' }),

    // Export / import / duplicate
    export: (id: number) => request<unknown>(`/characters/${id}/export`),
    exportSend: (id: number) =>
      request<{ ok: boolean }>(`/characters/${id}/export/send`, { method: 'POST' }),
    import: (file: File) => {
      const fd = new FormData()
      fd.append('file', file)
      return requestFormData<CharacterFull>('/characters/import', fd)
    },
    duplicate: (id: number) =>
      request<CharacterFull>(`/characters/${id}/duplicate`, { method: 'POST' }),
    importDdb: (url: string, rules_edition?: '2014' | '2024') =>
      request<DdbImportResult>('/characters/import/ddb', {
        method: 'POST',
        body: JSON.stringify(rules_edition ? { url, rules_edition } : { url }),
      }),

    // HP
    updateHp: (
      id: number,
      op: string,
      value: number,
      wasCritical = false,
      modifier?: { damage_modifier?: 'half' | 'double' | 'half_double' | 'none' | 'immune'; raw_value?: number; damage_type?: string; ally_reaction_id?: number; concentration_mode?: RollMode
        /** Le altre parti dello stesso colpo, ognuna col suo tipo (L9). */
        extra_damage?: { amount: number; damage_type: string | null }[] } & Partial<RollChoice>,
    ) =>
      request<CharacterFull>(`/characters/${id}/hp`, {
        method: 'PATCH',
        body: JSON.stringify({ op, value, was_critical_hit: wasCritical, ...modifier }),
      }),
    undoHp: (id: number, opId: string) =>
      request<CharacterFull>(`/characters/${id}/hp/undo`, {
        method: 'POST',
        body: JSON.stringify({ op_id: opId }),
      }),
    revive: (id: number, spell: 'raise-dead' | 'resurrection' | 'true-resurrection' | null = null) =>
      request<CharacterFull>(`/characters/${id}/revive`, {
        method: 'POST',
        body: JSON.stringify({ spell }),
      }),
    rest: (
      id: number,
      restType: 'long' | 'short',
      opts?: { interrupted?: boolean; ate_and_drank?: boolean; confirm_early?: boolean; natural_recovery?: Record<number, number>; arcane_recovery?: Record<number, number>; sorcerous_restoration?: number; memorize_spell?: { out: number; into: number }; reopen_tome?: boolean; fiendish_resilience?: string; temp_hp_allies?: number[] },
    ) =>
      request<CharacterFull>(`/characters/${id}/rest`, {
        method: 'POST',
        body: JSON.stringify({ rest_type: restType, ...opts }),
      }),
    restPreview: (id: number, restType: 'long' | 'short', ateAndDrank = true) =>
      request<RestPreview>(`/characters/${id}/rest/preview?rest_type=${restType}&ate_and_drank=${ateAndDrank}`),
    updateDeathSaves: (id: number, action: string) =>
      request<CharacterFull>(`/characters/${id}/death_saves`, {
        method: 'PATCH',
        body: JSON.stringify({ action }),
      }),

    // Stats
    updateAbilityScore: (id: number, ability: string, value: number) =>
      request<CharacterFull>(`/characters/${id}/ability_scores/${ability}`, {
        method: 'PATCH',
        body: JSON.stringify({ value }),
      }),
    updateAC: (id: number, data: { base?: number; shield?: number; magic?: number }) =>
      request<CharacterFull>(`/characters/${id}/ac`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      }),
    resetACOverride: (id: number) =>
      request<CharacterFull>(`/characters/${id}/ac/reset-override`, {
        method: 'POST',
      }),
    updateCarryCapacity: (id: number, data: { value: number }) =>
      request<CharacterFull>(`/characters/${id}/carry-capacity`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      }),
    resetCarryCapacityOverride: (id: number) =>
      request<CharacterFull>(`/characters/${id}/carry-capacity/reset-override`, {
        method: 'POST',
      }),
    setUnarmoredDefense: (id: number, ability: 'wisdom' | 'constitution' | null) =>
      request<CharacterFull>(`/characters/${id}/ac/unarmored-defense`, {
        method: 'POST',
        body: JSON.stringify({ ability }),
      }),
    updateSkills: (id: number, skills: Record<string, unknown>) =>
      request<CharacterFull>(`/characters/${id}/skills`, {
        method: 'PATCH',
        body: JSON.stringify({ skills }),
      }),
    updateSavingThrows: (id: number, saving_throws: Record<string, boolean>) =>
      request<CharacterFull>(`/characters/${id}/saving_throws`, {
        method: 'PATCH',
        body: JSON.stringify({ saving_throws }),
      }),

    // Combat extras
    updateConditions: (id: number, conditions: Record<string, unknown>, durations?: Record<string, number | null>) =>
      request<CharacterFull>(`/characters/${id}/conditions`, {
        method: 'PATCH',
        body: JSON.stringify(durations ? { conditions, durations } : { conditions }),
      }),
    tickRound: (id: number) =>
      request<CharacterFull>(`/characters/${id}/rounds/tick`, { method: 'POST' }),
    escapeCondition: (id: number, slug: string, skill: 'athletics' | 'acrobatics', die?: D20Roll, effectId?: number | null) =>
      request<{ roll: RollResult; dc: number; escaped: boolean }>(`/characters/${id}/conditions/${slug}/escape?skill=${skill}${effectId != null ? `&effect_id=${effectId}` : ''}`, {
        method: 'POST',
        body: die != null ? JSON.stringify(d20Fields(die)) : undefined,
      }),
    turnState: (id: number, itemId?: number | null) =>
      request<TurnState>(`/characters/${id}/turn-state${itemId ? `?item_id=${itemId}` : ''}`),
    turnUse: (id: number, slot: TurnSlot, used: boolean = true) =>
      request<TurnBlock>(`/characters/${id}/turn/use`, { method: 'POST', body: JSON.stringify({ slot, used }) }),
    rollOptions: (id: number, query: RollOptionsQuery) =>
      request<RollOption[]>(
        `/characters/${id}/roll-options?${new URLSearchParams(
          Object.entries(query).filter(([, v]) => v !== undefined && v !== '').map(([k, v]) => [k, String(v)]),
        )}`,
      ),
    lastRollOptions: (id: number, body: { options: string[]; option_inputs: RollChoice['option_inputs']; mode: RollMode; dice?: number[] }) =>
      request<LastRollResult>(`/characters/${id}/last-roll/options`, { method: 'POST', body: JSON.stringify(body) }),
    /** Privilegi sui dadi di danno già tirati: `reroll` sono le posizioni in `reroll_dice` del tiro. */
    lastDamageOptions: (id: number, body: { options: string[]; option_inputs: RollChoice['option_inputs']; reroll: number[] }) =>
      request<RollDamageResult | WeaponAttackResult | CompanionAttackResult>(`/characters/${id}/last-damage/options`, { method: 'POST', body: JSON.stringify(body) }),
    /** Risponde a «Il tiro è riuscito?»: `succeeded` tiene il pagamento, altrimenti torna. */
    lastRollRefund: (id: number, succeeded: boolean = false) =>
      request<TurnBlock>(`/characters/${id}/last-roll/refund`, { method: 'POST', body: JSON.stringify({ succeeded }) }),
    /** Effetto confermato col tiro (Topple, Sap...) e combattenti a cui applicarlo. */
    targetEffectPreview: (id: number, effectKey: string) =>
      request<TargetEffectPreview>(`/characters/${id}/target-effects/${encodeURIComponent(effectKey)}`),
    targetEffectApply: (id: number, effectKey: string, combatantId: number) =>
      request<TargetEffectResult>(`/characters/${id}/target-effects`, {
        method: 'POST', body: JSON.stringify({ effect_key: effectKey, combatant_id: combatantId }),
      }),
    featureUse: (id: number, featureKey: string, amount: number = 1, params?: Record<string, boolean | number | string | number[] | { targets: (number | string)[]; conditions?: string[] }>) =>
      request<FeatureUseResult>(`/characters/${id}/features/${encodeURIComponent(featureKey)}/use`, {
        method: 'POST', body: JSON.stringify(params ? { amount, params } : { amount }),
      }),
    /** Gli altri personaggi seduti alla stessa serata attiva (vuoto fuori serata). */
    sessionAllies: (id: number) => request<{ id: number; name: string; die?: number | null; dead?: boolean }[]>(`/characters/${id}/session-allies`),
    /** Le armi senza bonus magico di te o di un compagno della serata: la scelta di Arma Magica e Arma Elementale. */
    allyWeapons: (id: number, allyId: number, kinds?: string[]) => request<{ id: number; name: string }[]>(`/characters/${id}/session-allies/${allyId}/weapons${kinds ? `?kinds=${kinds.join(',')}` : ''}`),
    /** Preservare Vita: la riserva e il tetto di ciascun destinatario, calcolati dal server. */
    preserveLifeInfo: (id: number) =>
      request<{ pool: number; uses_left: number | null; targets: { id: number; name: string; cap: number; self: boolean }[]; needs_confirm: boolean }>(`/characters/${id}/preserve-life`),
    preserveLife: (id: number, body: { allocations: { character_id: number; amount: number }[]; confirm_living: boolean }) =>
      request<{ pool: number; spent: number; healed: { character_id: number; name: string; healed: number }[] }>(
        `/characters/${id}/preserve-life`, { method: 'POST', body: JSON.stringify(body) }),
    /** Impulso di Magia Selvaggia: d20 (una volta per turno) e, con 1, la tabella; `tides` salta il d20 dopo Onde di Caos, `repeat` lo salta durante l'impulso 01-02. */
    wildMagicSurge: (id: number, body: { die?: number; percentile?: number[]; tides?: boolean; repeat?: boolean; tamed?: boolean }) =>
      request<WildSurgeResult>(`/characters/${id}/wild-magic/surge`, { method: 'POST', body: JSON.stringify(body) }),
    /** La tabella degli impulsi dell'edizione del personaggio (per scegliere l'effetto di Impulso Domato). */
    wildMagicTable: (id: number) => request<WildSurgeEntry[]>(`/characters/${id}/wild-magic/table`),
    /** Caos Controllato: sceglie fra i due risultati tirati. */
    wildMagicChoose: (id: number, index: number) =>
      request<WildSurgeResult>(`/characters/${id}/wild-magic/surge/choose`, { method: 'POST', body: JSON.stringify({ index }) }),
    /** Ispirazione in Combattimento alla CA: spende la reazione e il dado, restituisce il valore da sommare. */
    bardicDieAc: (id: number) => request<{ die: number; roll: number }>(`/characters/${id}/bardic-die/ac`, { method: 'POST' }),
    endActiveState: (id: number, key: string) =>
      request<ActiveState[]>(`/characters/${id}/active-states/${encodeURIComponent(key)}`, { method: 'DELETE' }),
    turnNew: (id: number) =>
      request<TurnBlock>(`/characters/${id}/turn/new`, { method: 'POST' }),
    turnOther: (id: number) =>
      request<TurnBlock>(`/characters/${id}/turn/other`, { method: 'POST' }),
    pendingSaves: {
      roll: (id: number, saveId: number, die?: D20Roll, withInspiration: boolean = false, ability?: string) =>
        request<PendingSaveRollResult>(`/characters/${id}/pending-saves/${saveId}/roll`, {
          method: 'POST',
          body: JSON.stringify({ ...d20Fields(die), with_inspiration: withInspiration, ability }),
        }),
      dismiss: (id: number, saveId: number) =>
        request<void>(`/characters/${id}/pending-saves/${saveId}/dismiss`, { method: 'POST' }),
    },
    /** Nascondersi 2024: il server legge il totale dall'ultima prova di Furtività. */
    hide: (id: number) => request<CharacterFull>(`/characters/${id}/hide`, { method: 'POST' }),
    dodge: (id: number) => request<TurnBlock>(`/characters/${id}/dodge`, { method: 'POST' }),
    /** Scarta l'Ispirazione ricevuta in più (quella propria resta). */
    discardExtraInspiration: (id: number) =>
      request<CharacterFull>(`/characters/${id}/inspiration/extra`, { method: 'DELETE' }),
    updateInspiration: (id: number, heroic_inspiration: boolean) =>
      request<CharacterFull>(`/characters/${id}/inspiration`, {
        method: 'PATCH',
        body: JSON.stringify({ heroic_inspiration }),
      }),
    updateXP: (id: number, data: { add?: number; set?: number; hp_rolls?: number[] }) =>
      request<CharacterFull>(`/characters/${id}/xp`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      }),

    // Roll endpoints
    rollSkill: (
      id: number,
      skillName: string,
      die?: D20Roll,
      withInspiration: boolean = false,
    ) =>
      request<RollResult>(`/characters/${id}/skills/${encodeURIComponent(skillName)}/roll`, {
        method: 'POST',
        body:
          die != null || withInspiration
            ? JSON.stringify({ ...d20Fields(die), with_inspiration: withInspiration })
            : undefined,
      }),
    /** Prova con strumento: caratteristica scelta, abilità usata (solo 2024, vantaggio se competente). */
    rollToolCheck: (
      id: number,
      tool: string,
      ability: string,
      skill: string | null,
      die?: D20Roll,
      withInspiration: boolean = false,
    ) =>
      request<RollResult>(`/characters/${id}/tool_checks/${encodeURIComponent(tool)}/roll`, {
        method: 'POST',
        body: JSON.stringify({ ...d20Fields(die), with_inspiration: withInspiration, ability, skill }),
      }),
    /** Prova di caratteristica pura (senza abilità), con i modi e le opzioni al tiro di `rollSkill`. */
    rollAbilityCheck: (
      id: number,
      ability: string,
      die?: D20Roll,
      withInspiration: boolean = false,
    ) =>
      request<RollResult>(`/characters/${id}/ability_checks/${encodeURIComponent(ability)}/roll`, {
        method: 'POST',
        body:
          die != null || withInspiration
            ? JSON.stringify({ ...d20Fields(die), with_inspiration: withInspiration })
            : undefined,
      }),
    rollSavingThrow: (
      id: number,
      ability: string,
      die?: D20Roll,
      withInspiration: boolean = false,
    ) =>
      request<RollResult>(`/characters/${id}/saving_throws/${encodeURIComponent(ability)}/roll`, {
        method: 'POST',
        body:
          die != null || withInspiration
            ? JSON.stringify({ ...d20Fields(die), with_inspiration: withInspiration })
            : undefined,
      }),

    // Hit dice spending
    spendHitDice: (id: number, classId: number, count: number, rolls?: number[]) =>
      request<HitDiceSpendResult>(`/characters/${id}/hit_dice/spend`, {
        method: 'POST',
        body: JSON.stringify(rolls ? { class_id: classId, count, rolls } : { class_id: classId, count }),
      }),

    // Death save roll
    rollDeathSave: (id: number, die?: D20Roll) =>
      request<DeathSaveRollResult>(`/characters/${id}/death_saves/roll`, {
        method: 'POST',
        body: die != null ? JSON.stringify(d20Fields(die)) : undefined,
      }),

    // HP recalc
    recalcHp: (id: number) =>
      request<CharacterFull>(`/characters/${id}/hp/recalc`, {
        method: 'POST',
      }),
  },

  rules: {
    subclasses: (edition: string, classKey: string) =>
      request<{ key: string; name: Record<string, string>; choice_level: number }[]>(
        `/rules/subclasses?edition=${edition}&class_key=${classKey}`,
      ),
    proficiencies: (edition: string, classKey: string, asMulticlass: boolean) =>
      request<{
        armor: string[]
        weapons: string[]
        tools: string[]
        saves: string[]
        skills_from: string[]
        skills_count: number
        languages: string[]
      }>(`/rules/proficiencies?edition=${edition}&class_key=${encodeURIComponent(classKey)}&as_multiclass=${asMulticlass}`),
    startingEquipment: (edition: string, classKey: string) =>
      request<{ groups: string[][]; wealth: { dice: string; multiplier: number } | null }>(`/rules/starting-equipment?edition=${edition}&class_key=${encodeURIComponent(classKey)}`),
  },

  // Specie 2024 sulla scheda: l'anteprima non scrive nulla.
  species: {
    preview: (charId: number, key: string, options: Record<string, string>) =>
      request<{ changes: string[] }>(`/characters/${charId}/species/preview`, {
        method: 'POST',
        body: JSON.stringify({ key, options }),
      }),
    apply: (charId: number, key: string, options: Record<string, string>) =>
      request<CharacterFull>(`/characters/${charId}/species`, {
        method: 'PUT',
        body: JSON.stringify({ key, options }),
      }),
  },

  // ---------------------------------------------------------------------------
  // Classes
  // ---------------------------------------------------------------------------
  classes: {
    add: (charId: number, data: Record<string, unknown>) =>
      request<CharacterFull>(`/characters/${charId}/classes`, {
        method: 'POST',
        body: JSON.stringify(data),
      }),
    update: (charId: number, classId: number, data: Record<string, unknown>) =>
      request<CharacterFull>(`/characters/${charId}/classes/${classId}`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      }),
    remove: (charId: number, classId: number) =>
      request<CharacterFull>(`/characters/${charId}/classes/${classId}`, {
        method: 'DELETE',
      }),
    distribute: (
      charId: number,
      // Una classe nuova viaggia con `new_class` (stessa transazione dei livelli: tutto o niente).
      classes: ({ class_id: number; level: number; subclass?: string | null } | { new_class: Record<string, unknown>; level: number })[],
      hpRolls?: number[],
    ) =>
      request<CharacterFull>(`/characters/${charId}/classes/distribute`, {
        method: 'PATCH',
        body: JSON.stringify(hpRolls ? { classes, hp_rolls: hpRolls } : { classes }),
      }),
  },

  // ---------------------------------------------------------------------------
  // Spells
  // ---------------------------------------------------------------------------
  spells: {
    list: (charId: number, q?: string) =>
      request<Spell[]>(`/characters/${charId}/spells${q ? `?q=${encodeURIComponent(q)}` : ''}`),
    add: (charId: number, data: Partial<Spell> & { pick_id?: string }, confirm = false) =>
      request<Spell>(`/characters/${charId}/spells${confirm ? '?confirm=true' : ''}`, {
        method: 'POST',
        body: JSON.stringify(data),
      }),
    update: (charId: number, spellId: number, data: Partial<Spell>, confirm = false) =>
      request<Spell>(`/characters/${charId}/spells/${spellId}${confirm ? '?confirm=true' : ''}`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      }),
    remove: (charId: number, spellId: number, confirm = false) =>
      request<void>(`/characters/${charId}/spells/${spellId}${confirm ? '?confirm=true' : ''}`, { method: 'DELETE' }),
    use: (charId: number, spellId: number, body: SpellUseBody) =>
      request<CharacterFull>(`/characters/${charId}/spells/${spellId}/use`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    /** Regole che il lancio violerebbe, da confermare prima di tirare i dadi. */
    castCheck: (charId: number, spellId: number, ritual: boolean, slotless?: boolean, quickened = false) =>
      request<string[]>(`/characters/${charId}/spells/${spellId}/cast-check?ritual=${ritual}${slotless === undefined ? '' : `&slotless=${slotless}`}${quickened ? '&quickened=true' : ''}`),
    /** Tempo e oro per copiare un incantesimo nel Libro del Mago (dimezzati da un «Sapiente»). */
    spellbookCost: (charId: number, level: number, school: string | null, mode: SpellCopyMode) =>
      request<SpellCopyCost>(`/characters/${charId}/spellbook/cost?level=${level}&mode=${mode}${school ? `&school=${encodeURIComponent(school)}` : ''}`),
    /** Copia nel libro (`copy`), copia di riserva (`backup`) o ritrascrizione dopo la perdita (`retranscribe`); paga l'oro. */
    copyToBook: (charId: number, spellId: number, mode: SpellCopyMode) =>
      request<CharacterFull>(`/characters/${charId}/spells/${spellId}/copy`, { method: 'POST', body: JSON.stringify({ mode }) }),
    /** Il libro è perso: resta la copia di riserva, il resto si ritrascrive se preparato. */
    loseSpellbook: (charId: number) =>
      request<CharacterFull>(`/characters/${charId}/spellbook/lost`, { method: 'POST' }),
    updateConcentration: (charId: number, spellId: number | null) =>
      request<CharacterFull>(`/characters/${charId}/concentration`, {
        method: 'PATCH',
        body: JSON.stringify({ spell_id: spellId }),
      }),
    concentrationSave: (charId: number, damage: number) =>
      request<ConcentrationSaveResult>(`/characters/${charId}/concentration/save`, {
        method: 'POST',
        body: JSON.stringify({ damage }),
      }),
    rollDamage: (charId: number, spellId: number, body: RollDamageRequest): Promise<RollDamageResult> =>
      request<RollDamageResult>(`/characters/${charId}/spells/${spellId}/roll_damage`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    rollHealing: (charId: number, spellId: number, body: RollHealingRequest): Promise<RollHealingResult> =>
      request<RollHealingResult>(`/characters/${charId}/spells/${spellId}/roll_healing`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    attack: (charId: number, spellId: number, body: SpellAttackRequest): Promise<SpellAttackResult> =>
      request<SpellAttackResult>(`/characters/${charId}/spells/${spellId}/attack`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
  },

  // ---------------------------------------------------------------------------
  // Spell Slots
  // ---------------------------------------------------------------------------
  spellSlots: {
    add: (charId: number, level: number, total: number) =>
      request<SpellSlot>(`/characters/${charId}/spell_slots`, {
        method: 'POST',
        body: JSON.stringify({ level, total, used: 0 }),
      }),
    update: (charId: number, slotId: number, data: { total?: number; used?: number }) =>
      request<SpellSlot>(`/characters/${charId}/spell_slots/${slotId}`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      }),
    remove: (charId: number, slotId: number) =>
      request<void>(`/characters/${charId}/spell_slots/${slotId}`, { method: 'DELETE' }),
    resetAll: (charId: number) =>
      request<CharacterFull>(`/characters/${charId}/spell_slots/reset`, { method: 'POST' }),
  },

  // ---------------------------------------------------------------------------
  // Items
  // ---------------------------------------------------------------------------
  items: {
    list: (charId: number) => request<Item[]>(`/characters/${charId}/items`),
    add: (charId: number, data: Partial<Item>) =>
      request<CharacterFull>(`/characters/${charId}/items`, {
        method: 'POST',
        body: JSON.stringify(data),
      }),
    update: (charId: number, itemId: number, data: Partial<Item>) =>
      request<CharacterFull>(`/characters/${charId}/items/${itemId}`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      }),
    remove: (charId: number, itemId: number) =>
      request<CharacterFull>(`/characters/${charId}/items/${itemId}`, { method: 'DELETE' }),
    /** `spend`: una spesa vera (non una correzione a mano), dove Usare Dispositivi Magici tira il d6. */
    charges: (charId: number, itemId: number, delta: number, spend = false) =>
      request<CharacterFull>(`/characters/${charId}/items/${itemId}/charges`, {
        method: 'POST',
        body: JSON.stringify({ delta, spend }),
      }),
    /** Recupera metà, per difetto, delle munizioni spese dall'ultimo recupero. */
    recoverAmmo: (charId: number, itemId: number) =>
      request<CharacterFull>(`/characters/${charId}/items/${itemId}/recover-ammo`, { method: 'POST' }),
    /** Lancio da pergamena (Usare Dispositivi Magici): l'esito arriva nelle notifiche della risposta. */
    scroll: (charId: number, itemId: number, spellLevel: number, confirm?: string[]) =>
      request<CharacterFull>(`/characters/${charId}/items/${itemId}/scroll`, {
        method: 'POST',
        body: JSON.stringify({ spell_level: spellLevel, confirm }),
      }),
    cast: (charId: number, itemId: number, spellIndex: number, effect?: { targets?: number[]; choices?: Record<string, string>; confirm?: string[] }) =>
      request<CharacterFull>(`/characters/${charId}/items/${itemId}/cast`, {
        method: 'POST',
        body: JSON.stringify({ spell_index: spellIndex, ...effect }),
      }),
    attack: (
      charId: number, itemId: number, withInspiration: boolean = false, die?: D20Roll, choice?: AttackChoice,
    ) =>
      request<WeaponAttackResult>(`/characters/${charId}/items/${itemId}/attack`, {
        method: 'POST',
        body: attackBody(withInspiration, die, choice),
      }),
    /** Arma Vincolata (Cavaliere Mistico): vincola (con `replaceItemId` si spezza un altro vincolo), spezza, evoca in mano. */
    bond: (charId: number, itemId: number, replaceItemId?: number) =>
      request<CharacterFull>(`/characters/${charId}/items/${itemId}/bond`, {
        method: 'POST', body: JSON.stringify(replaceItemId === undefined ? {} : { replace_item_id: replaceItemId }),
      }),
    breakBond: (charId: number, itemId: number) =>
      request<CharacterFull>(`/characters/${charId}/items/${itemId}/bond`, { method: 'DELETE' }),
    summon: (charId: number, itemId: number) =>
      request<CharacterFull>(`/characters/${charId}/items/${itemId}/summon`, { method: 'POST' }),
    attackDamage: (charId: number, attackId: string, choice: RollChoice) =>
      request<WeaponAttackResult>(`/characters/${charId}/attack/${attackId}/damage`, {
        method: 'POST',
        body: JSON.stringify({ options: choice.options, option_inputs: choice.option_inputs }),
      }),
    attackUnarmed: (charId: number, withInspiration: boolean = false, die?: D20Roll, choice?: AttackChoice) =>
      request<WeaponAttackResult>(`/characters/${charId}/attack/unarmed`, {
        method: 'POST',
        body: attackBody(withInspiration, die, choice),
      }),
    use: (charId: number, itemId: number) =>
      request<CharacterFull>(`/characters/${charId}/items/${itemId}/use`, {
        method: 'POST',
      }),
    move: (charId: number, body: { item_ids: number[]; container_id: number | null; quantity?: number }) =>
      request<CharacterFull>(`/characters/${charId}/items/move`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
  },

  // ---------------------------------------------------------------------------
  // Currency
  // ---------------------------------------------------------------------------
  currency: {
    get: (charId: number) => request<Currency>(`/characters/${charId}/currency`),
    update: (charId: number, data: Partial<Currency>) =>
      request<Currency>(`/characters/${charId}/currency`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      }),
    convert: (charId: number, source: string, target: string, amount: number) =>
      request<Currency>(`/characters/${charId}/currency/convert`, {
        method: 'POST',
        body: JSON.stringify({ source, target, amount }),
      }),
    adjust: (
      charId: number,
      body: { coin: CoinKey; delta: number; placements?: { container_id: number | null; amount: number }[] },
    ) =>
      request<CurrencyOpResult>(`/characters/${charId}/currency/adjust`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    move: (
      charId: number,
      body: { coin: CoinKey; amount: number; from_container_id: number | null; to_container_id: number | null },
    ) =>
      request<CurrencyOpResult>(`/characters/${charId}/currency/move`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
  },

  // ---------------------------------------------------------------------------
  // Abilities (features)
  // ---------------------------------------------------------------------------
  companions: {
    list: (charId: number) => request<Companion[]>(`/characters/${charId}/companions`),
    create: (charId: number, body: CompanionPayload) =>
      request<Companion>(`/characters/${charId}/companions`, { method: 'POST', body: JSON.stringify(body) }),
    update: (charId: number, id: number, body: CompanionPayload) =>
      request<Companion>(`/characters/${charId}/companions/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    remove: (charId: number, id: number) =>
      request<void>(`/characters/${charId}/companions/${id}`, { method: 'DELETE' }),
    hp: (charId: number, id: number, op: 'damage' | 'heal' | 'set_temp', value: number, resist = false) =>
      request<Companion>(`/characters/${charId}/companions/${id}/hp`, { method: 'PATCH', body: JSON.stringify({ op, value, ...(resist ? { resist } : {}) }) }),
    attack: (charId: number, id: number, actionIndex: number, mode: RollMode, dice?: number[], choice?: Pick<RollChoice, 'options' | 'option_inputs'>, reaction = false, chain?: { bonus?: boolean; damage_type?: string }) =>
      request<CompanionAttackResult>(`/characters/${charId}/companions/${id}/attack`, {
        method: 'POST', body: JSON.stringify({ action_index: actionIndex, mode, dice, ...(reaction ? { reaction } : {}), ...chain, ...choice }),
      }),
    command: (charId: number, id: number, command: BeastCommand, bonus = false) =>
      request<{ command: string; bonus: boolean; attacks_left: number }>(`/characters/${charId}/companions/${id}/command`, {
        method: 'POST', body: JSON.stringify({ command, bonus }),
      }),
    hitDice: (charId: number, id: number, count = 1) =>
      request<HitDiceResult>(`/characters/${charId}/companions/${id}/hit-dice`, { method: 'POST', body: JSON.stringify({ count }) }),
    activate: (charId: number, id: number, force = false) =>
      request<Companion>(`/characters/${charId}/companions/${id}/activate`, { method: 'POST', body: JSON.stringify({ force }) }),
    deactivate: (charId: number, id: number) =>
      request<Companion>(`/characters/${charId}/companions/${id}/deactivate`, { method: 'POST' }),
    wildHeal: (charId: number, id: number, slotLevel: number) =>
      request<WildHealResult>(`/characters/${charId}/companions/${id}/wild-heal`, {
        method: 'POST', body: JSON.stringify({ slot_level: slotLevel }),
      }),
  },

  abilities: {
    list: (charId: number) => request<Ability[]>(`/characters/${charId}/abilities`),
    add: (charId: number, data: Partial<Ability>) =>
      request<Ability>(`/characters/${charId}/abilities`, {
        method: 'POST',
        body: JSON.stringify(data),
      }),
    update: (charId: number, abilityId: number, data: Partial<Ability>) =>
      request<Ability>(`/characters/${charId}/abilities/${abilityId}`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      }),
    remove: (charId: number, abilityId: number) =>
      request<void>(`/characters/${charId}/abilities/${abilityId}`, { method: 'DELETE' }),
  },

  choices: {
    resolve: (charId: number, choiceId: string, body: ResolveChoiceBody) =>
      request<CharacterFull>(`/characters/${charId}/choices/${choiceId}/resolve`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    classOptions: (charId: number, classId: number, group: string) =>
      request<ClassOptionsState>(`/characters/${charId}/classes/${classId}/options/${group}`),
    replaceOption: (charId: number, classId: number, body: { group: string; old_key: string; new_key: string }) =>
      request<CharacterFull>(`/characters/${charId}/classes/${classId}/options/replace`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    removeFeat: (charId: number, abilityId: number) =>
      request<CharacterFull>(`/characters/${charId}/feats/${abilityId}`, { method: 'DELETE' }),
    removeFeatByRule: (charId: number, ruleId: number) =>
      request<CharacterFull>(`/characters/${charId}/feats/by-rule/${ruleId}`, { method: 'DELETE' }),
  },

  feats: {
    /** «Aggiungi talento»: fuori dalle scelte di livello, con il suo +1 alla caratteristica. */
    take: (charId: number, body: { feat_key: string; ability: string | null }) =>
      request<CharacterFull>(`/characters/${charId}/feats`, { method: 'POST', body: JSON.stringify(body) }),
    /** «Completa talento»: le scelte proprie del talento, una volta sola. */
    complete: (charId: number, abilityId: number, body: { options: Record<string, string | string[]>; spells: Partial<Spell>[] }) =>
      request<CharacterFull>(`/characters/${charId}/feats/${abilityId}/options`, { method: 'PUT', body: JSON.stringify(body) }),
  },

  // ---------------------------------------------------------------------------
  // Homebrew (rules CRUD + templates + resources + dispatch)
  // ---------------------------------------------------------------------------
  homebrew: {
    listRules: (charId: number) =>
      request<HomebrewRule[]>(`/characters/${charId}/homebrew/rules`),
    getRule: (charId: number, ruleId: number) =>
      request<HomebrewRule>(`/characters/${charId}/homebrew/rules/${ruleId}`),
    createRule: (charId: number, body: HomebrewRuleCreate) =>
      request<HomebrewRule>(`/characters/${charId}/homebrew/rules`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    updateRule: (charId: number, ruleId: number, body: HomebrewRuleUpdate) =>
      request<HomebrewRule>(`/characters/${charId}/homebrew/rules/${ruleId}`, {
        method: 'PATCH',
        body: JSON.stringify(body),
      }),
    deleteRule: (charId: number, ruleId: number) =>
      request<void>(`/characters/${charId}/homebrew/rules/${ruleId}`, {
        method: 'DELETE',
      }),
    toggleEnabled: (charId: number, ruleId: number, enabled: boolean) =>
      request<HomebrewRule>(`/characters/${charId}/homebrew/rules/${ruleId}/enable`, {
        method: 'POST',
        body: JSON.stringify({ enabled }),
      }),
    listTemplates: () => request<TemplateRead[]>('/homebrew/templates'),
    getTemplate: (id: string) =>
      request<TemplateDetailRead>(`/homebrew/templates/${id}`),
    installTemplate: (charId: number, templateId: string) =>
      request<HomebrewRule>(
        `/characters/${charId}/homebrew/templates/${templateId}/install`,
        { method: 'POST' },
      ),
    listResources: (charId: number) =>
      request<HomebrewResource[]>(`/characters/${charId}/homebrew/resources`),
    patchResource: (charId: number, resourceId: number, current: number) =>
      request<HomebrewResource>(
        `/characters/${charId}/homebrew/resources/${resourceId}`,
        {
          method: 'PATCH',
          body: JSON.stringify({ current }),
        },
      ),
    turnStart: (charId: number) =>
      request<{ notifications: NotificationRead[] }>(
        `/characters/${charId}/homebrew/turn-start`,
        { method: 'POST' },
      ),
    manualTrigger: (charId: number, ruleId: number) =>
      request<{ notifications: NotificationRead[] }>(
        `/characters/${charId}/homebrew/manual-trigger/${ruleId}`,
        { method: 'POST' },
      ),
  },

  // ---------------------------------------------------------------------------
  // Notes
  // ---------------------------------------------------------------------------
  notes: {
    list: (charId: number) => request<Note[]>(`/characters/${charId}/notes`),
    campaigns: (charId: number) => request<NoteCampaign[]>(`/characters/${charId}/notes/campaigns`),
    add: (charId: number, title: string, body: string, tags?: string[], campaignId?: number | null) =>
      request<Note[]>(`/characters/${charId}/notes`, {
        method: 'POST',
        body: JSON.stringify({ title, body, tags: tags ?? [], ...(campaignId != null ? { campaign_id: campaignId } : {}) }),
      }),
    // campaignId: undefined = invariata, null = rimuovi, number = assegna.
    update: (charId: number, title: string, body: string, tags?: string[], campaignId?: number | null) =>
      request<Note[]>(`/characters/${charId}/notes/${noteSegment(title)}`, {
        method: 'PATCH',
        body: JSON.stringify({
          body,
          ...(tags !== undefined ? { tags } : {}),
          ...(campaignId === null ? { clear_campaign: true } : campaignId !== undefined ? { campaign_id: campaignId } : {}),
        }),
      }),
    remove: (charId: number, title: string) =>
      request<Note[]>(`/characters/${charId}/notes/${noteSegment(title)}`, {
        method: 'DELETE',
      }),
    uploadVoice: (charId: number, title: string, audioBlob: Blob, campaignId?: number | null) => {
      const fd = new FormData()
      fd.append('title', title)
      if (campaignId != null) fd.append('campaign_id', String(campaignId))
      fd.append('file', audioBlob, 'voice.webm')
      return requestFormData<Note[]>(`/characters/${charId}/notes/voice`, fd)
    },
    voiceUrl: (charId: number, filename: string) =>
      `${BASE_URL}/characters/${charId}/notes/voice/${encodeURIComponent(filename)}?init_data=${encodeURIComponent(getInitData())}`,
  },

  // ---------------------------------------------------------------------------
  // Maps
  // ---------------------------------------------------------------------------
  maps: {
    list: (charId: number) => request<MapEntry[]>(`/characters/${charId}/maps`),
    fileUrl: (charId: number, mapId: number) =>
      `${BASE_URL}/characters/${charId}/maps/${mapId}/file?init_data=${encodeURIComponent(getInitData())}`,
    remove: (charId: number, mapId: number) =>
      request<void>(`/characters/${charId}/maps/${mapId}`, { method: 'DELETE' }),
    removeZone: (charId: number, zoneName: string) =>
      request<void>(`/characters/${charId}/maps/zone/${encodeURIComponent(zoneName)}`, {
        method: 'DELETE',
      }),
    upload: (charId: number, zoneName: string, file: File) => {
      const fd = new FormData()
      fd.append('zone_name', zoneName)
      fd.append('file', file)
      return requestFormData<MapEntry>(`/characters/${charId}/maps/upload`, fd)
    },
    uploadWithProgress: (
      charId: number,
      zoneName: string,
      file: File,
      onProgress: (pct: number) => void,
    ) => {
      const fd = new FormData()
      fd.append('zone_name', zoneName)
      fd.append('file', file)
      return requestFormDataWithProgress<MapEntry>(
        `/characters/${charId}/maps/upload`,
        fd,
        onProgress,
      )
    },
    reorder: (charId: number, zoneName: string, order: number[]) =>
      request<CharacterFull>(`/characters/${charId}/maps/reorder`, {
        method: 'PATCH',
        body: JSON.stringify({ zone_name: zoneName, order }),
      }),
  },

  // ---------------------------------------------------------------------------
  // Silhouette
  // ---------------------------------------------------------------------------
  silhouette: {
    fileUrl: (charId: number) =>
      `${BASE_URL}/characters/${charId}/silhouette/file?init_data=${encodeURIComponent(getInitData())}`,
    upload: (charId: number, file: File) => {
      const fd = new FormData()
      fd.append('file', file)
      return requestFormData<CharacterFull>(`/characters/${charId}/silhouette`, fd)
    },
    remove: (charId: number) =>
      request<CharacterFull>(`/characters/${charId}/silhouette`, { method: 'DELETE' }),
  },

  // ---------------------------------------------------------------------------
  // Dice
  // ---------------------------------------------------------------------------
  dice: {
    result: (charId: number, body: DiceResultRequestBody) =>
      request<DiceRollResult>(`/characters/${charId}/dice/result`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    /** Iniziativa fuori da un incontro: modo automatico e bonus li decide il server. */
    initiative: (charId: number, roll: D20Roll | undefined, label: string) =>
      request<RollResult>(`/characters/${charId}/dice/initiative`, {
        method: 'POST',
        body: JSON.stringify({ ...d20Fields(roll), label }),
      }),
    history: (charId: number) => request<DiceRollResult[]>(`/characters/${charId}/dice/history`),
    clearHistory: (charId: number) =>
      request<void>(`/characters/${charId}/dice/history`, { method: 'DELETE' }),
    postToChat: (charId: number, result: { notation: string; rolls: number[]; total: number }) =>
      request<{ ok: boolean }>(`/characters/${charId}/dice/post-to-chat`, {
        method: 'POST',
        body: JSON.stringify(result),
      }),
    stats: (charId: number) =>
      request<{ stats: Record<string, Record<string, number>> }>(
        `/characters/${charId}/dice/stats`,
      ),
    resetStats: (charId: number) =>
      request<void>(`/characters/${charId}/dice/stats`, { method: 'DELETE' }),
  },

  // ---------------------------------------------------------------------------
  // Share (prepared messages → Telegram.WebApp.shareMessage)
  // ---------------------------------------------------------------------------
  share: {
    card: (charId: number) =>
      request<{ prepared_message_id: string }>(
        `/characters/${charId}/share/card`, { method: 'POST' }),
    item: (charId: number, itemId: number) =>
      request<{ prepared_message_id: string }>(
        `/characters/${charId}/share/items/${itemId}`, { method: 'POST' }),
    note: (charId: number, title: string) =>
      request<{ prepared_message_id: string }>(
        `/characters/${charId}/share/notes/${noteSegment(title)}`, { method: 'POST' }),
    invite: (sessionId: number) =>
      request<{ prepared_message_id: string }>(
        `/sessions/${sessionId}/share/invite`, { method: 'POST' }),
    recap: (sessionId: number) =>
      request<{ prepared_message_id: string }>(
        `/share/recap/${sessionId}`, { method: 'POST' }),
    campaignInvite: (campaignId: number) =>
      request<{ prepared_message_id: string }>(
        `/share/campaign-invite/${campaignId}`, { method: 'POST' }),
    get: (token: string) => request<SharePreview>(`/shares/${token}`),
    import: (token: string, charId: number) =>
      request<ShareImportResult>(`/shares/${token}/import`, {
        method: 'POST',
        body: JSON.stringify({ char_id: charId }),
      }),
  },

  // ---------------------------------------------------------------------------
  // History
  // ---------------------------------------------------------------------------
  history: {
    get: (charId: number) => request<HistoryEntry[]>(`/characters/${charId}/history`),
    clear: (charId: number) =>
      request<void>(`/characters/${charId}/history`, { method: 'DELETE' }),
    retentionPreview: (charId: number, events: number, days: number) =>
      request<HistoryRetentionPreview>(
        `/characters/${charId}/history/retention-preview?events=${events}&days=${days}`,
      ),
  },

  // ---------------------------------------------------------------------------
  // Campaigns
  // ---------------------------------------------------------------------------
  lore: {
    list: (campId: number) => request<LoreRead[]>(`/campaigns/${campId}/lore`),
    create: (campId: number, fd: FormData) => requestFormData<LoreRead>(`/campaigns/${campId}/lore`, fd),
    update: (campId: number, id: number, fd: FormData) =>
      requestFormData<LoreRead>(`/campaigns/${campId}/lore/${id}`, fd, 'PATCH'),
    remove: (campId: number, id: number) => request<void>(`/campaigns/${campId}/lore/${id}`, { method: 'DELETE' }),
    reveal: (campId: number, id: number) => request<LoreRead>(`/campaigns/${campId}/lore/${id}/reveal`, { method: 'POST' }),
    hide: (campId: number, id: number) => request<LoreRead>(`/campaigns/${campId}/lore/${id}/hide`, { method: 'POST' }),
    steps: {
      add: (campId: number, id: number, text: string) =>
        request<LoreRead>(`/campaigns/${campId}/lore/${id}/steps`, { method: 'POST', body: JSON.stringify({ text }) }),
      update: (campId: number, id: number, stepId: number, body: { text?: string; done?: boolean }) =>
        request<LoreRead>(`/campaigns/${campId}/lore/${id}/steps/${stepId}`, { method: 'PATCH', body: JSON.stringify(body) }),
      remove: (campId: number, id: number, stepId: number) =>
        request<LoreRead>(`/campaigns/${campId}/lore/${id}/steps/${stepId}`, { method: 'DELETE' }),
      reorder: (campId: number, id: number, ids: number[]) =>
        request<LoreRead>(`/campaigns/${campId}/lore/${id}/steps/reorder`, { method: 'POST', body: JSON.stringify({ ids }) }),
    },
    links: {
      add: (campId: number, id: number, body: { kind: LinkKind; to_id?: number | null; role?: string | null; attitude?: Attitude | null }) =>
        request<LoreRead>(`/campaigns/${campId}/lore/${id}/links`, { method: 'POST', body: JSON.stringify(body) }),
      update: (campId: number, id: number, linkId: number, body: { role?: string | null; attitude?: Attitude | null }) =>
        request<LoreRead>(`/campaigns/${campId}/lore/${id}/links/${linkId}`, { method: 'PATCH', body: JSON.stringify(body) }),
      remove: (campId: number, id: number, linkId: number) =>
        request<LoreRead>(`/campaigns/${campId}/lore/${id}/links/${linkId}`, { method: 'DELETE' }),
      reveal: (campId: number, id: number, linkId: number) =>
        request<LoreRead>(`/campaigns/${campId}/lore/${id}/links/${linkId}/reveal`, { method: 'POST' }),
      hide: (campId: number, id: number, linkId: number) =>
        request<LoreRead>(`/campaigns/${campId}/lore/${id}/links/${linkId}/hide`, { method: 'POST' }),
    },
    // v = updated_at: a replaced file gets a new URL, so the browser cache never shows the old one.
    imageUrl: (campId: number, id: number, v: string) =>
      `${BASE_URL}/campaigns/${campId}/lore/${id}/image?init_data=${encodeURIComponent(getInitData())}&v=${encodeURIComponent(v)}`,
    audioUrl: (campId: number, id: number, v: string) =>
      `${BASE_URL}/campaigns/${campId}/lore/${id}/audio?init_data=${encodeURIComponent(getInitData())}&v=${encodeURIComponent(v)}`,
  },

  atlas: {
    maps: (campId: number) => request<AtlasMap[]>(`/campaigns/${campId}/atlas/maps`),
    uploadMap: (campId: number, fd: FormData) => requestFormData<AtlasMap>(`/campaigns/${campId}/atlas/maps`, fd),
    renameMap: (campId: number, mapId: number, name: string) =>
      request<AtlasMap>(`/campaigns/${campId}/atlas/maps/${mapId}`, { method: 'PATCH', body: JSON.stringify({ name }) }),
    replaceImage: (campId: number, mapId: number, fd: FormData) =>
      requestFormData<AtlasMap>(`/campaigns/${campId}/atlas/maps/${mapId}/image`, fd, 'PUT'),
    revealMap: (campId: number, mapId: number) =>
      request<AtlasMap>(`/campaigns/${campId}/atlas/maps/${mapId}/reveal`, { method: 'POST' }),
    hideMap: (campId: number, mapId: number) =>
      request<AtlasMap>(`/campaigns/${campId}/atlas/maps/${mapId}/hide`, { method: 'POST' }),
    setMapPlace: (campId: number, mapId: number, placeId: number | null) =>
      request<AtlasMap>(`/campaigns/${campId}/atlas/maps/${mapId}/place`, { method: 'PATCH', body: JSON.stringify({ place_id: placeId }) }),
    deleteMap: (campId: number, mapId: number) =>
      request<{ deleted_markers: number }>(`/campaigns/${campId}/atlas/maps/${mapId}`, { method: 'DELETE' }),
    // v = updated_at: a replaced image gets a new URL, so the browser cache never shows the old one.
    mapImageUrl: (campId: number, mapId: number, v: string) =>
      `${BASE_URL}/campaigns/${campId}/atlas/maps/${mapId}/image?init_data=${encodeURIComponent(getInitData())}&v=${encodeURIComponent(v)}`,
    markers: (campId: number, mapId: number) =>
      request<AtlasMarker[]>(`/campaigns/${campId}/atlas/maps/${mapId}/markers`),
    createMarker: (campId: number, mapId: number, body: AtlasMarkerCreate) =>
      request<AtlasMarker>(`/campaigns/${campId}/atlas/maps/${mapId}/markers`, { method: 'POST', body: JSON.stringify(body) }),
    updateMarker: (campId: number, markerId: number, body: AtlasMarkerUpdate) =>
      request<AtlasMarker>(`/campaigns/${campId}/atlas/markers/${markerId}`, { method: 'PATCH', body: JSON.stringify(body) }),
    setVisibility: (campId: number, markerId: number, visibility: MarkerVisibility) =>
      request<AtlasMarker>(`/campaigns/${campId}/atlas/markers/${markerId}/visibility`, {
        method: 'POST',
        body: JSON.stringify({ visibility }),
      }),
    deleteMarker: (campId: number, markerId: number) =>
      request<void>(`/campaigns/${campId}/atlas/markers/${markerId}`, { method: 'DELETE' }),
    types: (campId: number) => request<MarkerType[]>(`/campaigns/${campId}/atlas/marker-types`),
    createType: (campId: number, body: { name: string; icon: string; color: string }) =>
      request<MarkerType>(`/campaigns/${campId}/atlas/marker-types`, { method: 'POST', body: JSON.stringify(body) }),
    deleteType: (campId: number, typeId: number) =>
      request<void>(`/campaigns/${campId}/atlas/marker-types/${typeId}`, { method: 'DELETE' }),
  },

  campaigns: {
    list: () => request<CampaignSummary[]>('/campaigns'),
    create: (name: string) =>
      request<CampaignRead>('/campaigns', { method: 'POST', body: JSON.stringify({ name }) }),
    get: (id: number) => request<CampaignDetail>(`/campaigns/${id}`),
    rename: (id: number, name: string) =>
      request<CampaignRead>(`/campaigns/${id}`, { method: 'PATCH', body: JSON.stringify({ name }) }),
    remove: (id: number) => request<void>(`/campaigns/${id}`, { method: 'DELETE' }),
    regenerateCode: (id: number) =>
      request<{ invite_code: string }>(`/campaigns/${id}/invite-code`, { method: 'POST' }),
    enroll: (code: string, characterId: number) =>
      request<CampaignDetail>('/campaigns/enroll', {
        method: 'POST',
        body: JSON.stringify({ code, character_id: characterId }),
      }),
    activeForMe: () => request<ActiveCampaignSession[]>('/campaigns/active-for-me'),
    setMemberStatus: (id: number, characterId: number, status: CampaignMemberStatus) =>
      request<CampaignDetail>(`/campaigns/${id}/members/${characterId}`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      }),
    removeMember: (id: number, characterId: number) =>
      request<void>(`/campaigns/${id}/members/${characterId}`, { method: 'DELETE' }),
    schedule: {
      list: (id: number) => request<ScheduleRead[]>(`/campaigns/${id}/schedule`),
      create: (id: number, body: { starts_at: string; note?: string | null }) =>
        request<ScheduleRead>(`/campaigns/${id}/schedule`, { method: 'POST', body: JSON.stringify(body) }),
      update: (id: number, sid: number, body: { starts_at?: string; note?: string | null }) =>
        request<ScheduleRead>(`/campaigns/${id}/schedule/${sid}`, { method: 'PATCH', body: JSON.stringify(body) }),
      remove: (id: number, sid: number) => request<void>(`/campaigns/${id}/schedule/${sid}`, { method: 'DELETE' }),
    },
    vttLink: {
      status: (id: number) => request<VttLinkStatus>(`/campaigns/${id}/vtt-link`),
      newCode: (id: number) => request<VttLinkStatus>(`/campaigns/${id}/vtt-link/code`, { method: 'POST' }),
      unlink: (id: number) => request<void>(`/campaigns/${id}/vtt-link`, { method: 'DELETE' }),
    },
    joinSession: (id: number, characterId: number) =>
      request<GameSession>(`/campaigns/${id}/session/join`, {
        method: 'POST',
        body: JSON.stringify({ character_id: characterId }),
      }),
  },

  // ---------------------------------------------------------------------------
  // Sessions (invite-code live game sessions)
  // ---------------------------------------------------------------------------
  allyReactions: {
    open: (charId: number, damage: number, damageType?: string | null) =>
      request<AllyReactionOpened>(`/characters/${charId}/ally-reactions`, {
        method: 'POST', body: JSON.stringify({ damage, damage_type: damageType || null }),
      }),
    read: (charId: number, requestId: number) => request<AllyReactionRead>(`/characters/${charId}/ally-reactions/${requestId}`),
    close: (charId: number, requestId: number) =>
      request<AllyReactionRead>(`/characters/${charId}/ally-reactions/${requestId}/close`, { method: 'POST' }),
    prompts: (charId: number) => request<ReactionPrompt[]>(`/characters/${charId}/reaction-prompts`),
    answer: (charId: number, requestId: number, use: boolean) =>
      request<ReactionAnswerResult>(`/characters/${charId}/reaction-prompts/${requestId}`, {
        method: 'POST', body: JSON.stringify({ use }),
      }),
  },
  sessions: {
    me: () => request<GameSession | null>('/sessions/me'),
    create: (title?: string, campaignId?: number) =>
      request<GameSession>('/sessions', {
        method: 'POST',
        body: JSON.stringify(
          campaignId === undefined
            ? { title: title ?? null }
            : { title: title ?? null, campaign_id: campaignId },
        ),
      }),
    stash: (id: number) => request<CampaignStash>(`/sessions/${id}/stash`),
    join: (code: string, characterId: number) =>
      request<GameSession>('/sessions/join', {
        method: 'POST',
        body: JSON.stringify({ code, character_id: characterId }),
      }),
    get: (id: number) => request<GameSession>(`/sessions/${id}`),
    live: (id: number) => request<GameSessionLive>(`/sessions/${id}/live`),
    recap: (id: number) => request<SessionRecap>(`/sessions/${id}/recap`),
    leave: (id: number) =>
      request<void>(`/sessions/${id}/leave`, { method: 'POST' }),
    close: (id: number) =>
      request<void>(`/sessions/${id}/close`, { method: 'POST' }),
    messages: (id: number, afterId = 0) =>
      request<SessionMessage[]>(
        `/sessions/${id}/messages${afterId > 0 ? `?after_id=${afterId}` : ''}`,
      ),
    sendMessage: (id: number, body: string, recipientUserId?: number | null) =>
      request<SessionMessage>(`/sessions/${id}/messages`, {
        method: 'POST',
        body: JSON.stringify({
          body,
          recipient_user_id: recipientUserId ?? null,
        }),
      }),
    getParticipantIdentity: (code: string, userId: number) =>
      request<ParticipantIdentity>(
        `/sessions/${encodeURIComponent(code)}/participants/${userId}/identity`
      ),
    getFeed: (
      code: string,
      opts?: { since?: string; before?: string; limit?: number }
    ) => {
      const params = new URLSearchParams()
      if (opts?.since) params.set('since', opts.since)
      if (opts?.before) params.set('before', opts.before)
      if (opts?.limit) params.set('limit', String(opts.limit))
      const q = params.toString()
      return request<SessionFeedResponse>(
        `/sessions/${encodeURIComponent(code)}/feed${q ? `?${q}` : ''}`
      )
    },
    trade: (sessionId: number, body: TradeRequest) =>
      request<CharacterFull>(`/sessions/${sessionId}/trade`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    giveInspiration: (sessionId: number, body: { from_character_id: number; to_user_id: number }) =>
      request<CharacterFull>(`/sessions/${sessionId}/inspiration/give`, { method: 'POST', body: JSON.stringify(body) }),
    grantInspiration: (sessionId: number, body: { character_id: number; heroic_inspiration: boolean }) =>
      request<void>(`/sessions/${sessionId}/inspiration/grant`, { method: 'POST', body: JSON.stringify(body) }),
    gmEndSpellState: (sessionId: number, characterId: number, key: string) =>
      request<void>(`/sessions/${sessionId}/characters/${characterId}/active-states/${encodeURIComponent(key)}`, { method: 'DELETE' }),
    gmRemoveCondition: (sessionId: number, characterId: number, slug: string) =>
      request<void>(`/sessions/${sessionId}/characters/${characterId}/conditions/${encodeURIComponent(slug)}`, { method: 'DELETE' }),
    stashPut: (sessionId: number, body: StashMoveRequest & { from_character_id: number }) =>
      request<CharacterFull>(`/sessions/${sessionId}/stash/put`, { method: 'POST', body: JSON.stringify(body) }),
    stashTake: (sessionId: number, body: StashMoveRequest & { to_character_id: number }) =>
      request<CharacterFull>(`/sessions/${sessionId}/stash/take`, { method: 'POST', body: JSON.stringify(body) }),
    stashGmAdd: (sessionId: number, body: { item?: GrantItemPayload; coins?: StashMoveRequest['coins'] }) =>
      request<CampaignStash>(`/sessions/${sessionId}/stash/gm-add`, { method: 'POST', body: JSON.stringify(body) }),
    stashGmRemove: (sessionId: number, body: StashMoveRequest) =>
      request<CampaignStash>(`/sessions/${sessionId}/stash/gm-remove`, { method: 'POST', body: JSON.stringify(body) }),
    grantItem: (
      sessionId: number,
      payload: { recipient_user_ids: number[]; item: GrantItemPayload },
    ) =>
      request<GMGrantItemResponse>(`/sessions/${sessionId}/gm/grant_item`, {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    encounter: {
      create: (sessionId: number, mode: EncounterMode) =>
        request<EncounterLive>(`/sessions/${sessionId}/encounter`, {
          method: 'POST',
          body: JSON.stringify({ mode }),
        }),
      addCombatants: (
        sessionId: number,
        payload: {
          name: string
          count?: number
          initiative_mod?: number
          max_hp?: number
          ac?: number
        },
      ) =>
        request<EncounterLive>(`/sessions/${sessionId}/encounter/combatants`, {
          method: 'POST',
          body: JSON.stringify(payload),
        }),
      rollInitiative: (sessionId: number, combatantId: number, die?: D20Roll) =>
        request<EncounterLive>(
          `/sessions/${sessionId}/encounter/combatants/${combatantId}/initiative`,
          { method: 'POST', body: JSON.stringify(typeof die === 'object' ? d20Fields(die) : { die: die ?? null }) },
        ),
      patchCombatant: (sessionId: number, combatantId: number, patch: CombatantPatch) =>
        request<EncounterLive>(
          `/sessions/${sessionId}/encounter/combatants/${combatantId}`,
          { method: 'PATCH', body: JSON.stringify(patch) },
        ),
      applyCondition: (sessionId: number, combatantId: number, body: GmConditionApply) =>
        request<EncounterLive>(
          `/sessions/${sessionId}/encounter/combatants/${combatantId}/conditions`,
          { method: 'POST', body: JSON.stringify(body) },
        ),
      removeCondition: (sessionId: number, combatantId: number, slug: string) =>
        request<EncounterLive>(
          `/sessions/${sessionId}/encounter/combatants/${combatantId}/conditions/${encodeURIComponent(slug)}`,
          { method: 'DELETE' },
        ),
      resolveSave: (sessionId: number, saveId: number, passed: boolean) =>
        request<EncounterLive>(
          `/sessions/${sessionId}/encounter/pending-saves/${saveId}/resolve`,
          { method: 'POST', body: JSON.stringify({ passed }) },
        ),
      removeCombatant: (sessionId: number, combatantId: number) =>
        request<EncounterLive>(
          `/sessions/${sessionId}/encounter/combatants/${combatantId}`,
          { method: 'DELETE' },
        ),
      syncPcs: (sessionId: number) =>
        request<EncounterLive>(`/sessions/${sessionId}/encounter/sync-pcs`, {
          method: 'POST',
        }),
      start: (sessionId: number, autoRollMissing = false) =>
        request<EncounterLive>(`/sessions/${sessionId}/encounter/start`, {
          method: 'POST',
          body: JSON.stringify({ auto_roll_missing: autoRollMissing }),
        }),
      nextTurn: (sessionId: number) =>
        request<EncounterLive>(`/sessions/${sessionId}/encounter/next-turn`, {
          method: 'POST',
        }),
      prevTurn: (sessionId: number) =>
        request<EncounterLive>(`/sessions/${sessionId}/encounter/prev-turn`, {
          method: 'POST',
        }),
      reorder: (sessionId: number, combatantIds: number[]) =>
        request<EncounterLive>(`/sessions/${sessionId}/encounter/reorder`, {
          method: 'POST',
          body: JSON.stringify({ combatant_ids: combatantIds }),
        }),
      end: (sessionId: number) =>
        request<EncounterLive>(`/sessions/${sessionId}/encounter/end`, {
          method: 'POST',
        }),
    },
  },
}
