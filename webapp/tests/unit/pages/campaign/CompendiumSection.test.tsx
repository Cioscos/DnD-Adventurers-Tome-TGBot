import { describe, it, expect, vi, afterEach } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderWithProviders } from '../../utils/renderWithProviders'
import CompendiumSection from '@/pages/campaign/CompendiumSection'
import type { LoreRead } from '@/types'

const { list, reveal, hide, remove, navigate } = vi.hoisted(() => ({
  list: vi.fn(), reveal: vi.fn(), hide: vi.fn(), remove: vi.fn(), navigate: vi.fn(),
}))

vi.mock('@/api/client', () => ({
  api: { lore: { list, reveal, hide, remove, create: vi.fn(), update: vi.fn() } },
  ApiError: class ApiError extends Error { constructor(public status: number, public detail: unknown) { super('x') } },
}))
vi.mock('react-router-dom', async (orig) => ({ ...((await orig()) as Record<string, unknown>), useNavigate: () => navigate }))
vi.mock('@/hooks/useToast', () => ({ useToast: () => ({ info: vi.fn(), error: vi.fn(), success: vi.fn() }) }))
vi.mock('@/auth/telegram', () => ({ haptic: new Proxy({}, { get: () => () => {} }) }))
vi.mock('react-i18next', async (orig) => {
  const actual = (await orig()) as Record<string, unknown>
  return { ...actual, useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'it' } }) }
})
vi.mock('@/components/ui/Sheet', () => ({
  default: ({ open, children, title }: { open: boolean; children: React.ReactNode; title?: string }) =>
    open ? <div role="dialog" aria-label={title}>{children}</div> : null,
}))

afterEach(() => { list.mockReset(); reveal.mockReset(); hide.mockReset(); remove.mockReset(); navigate.mockReset() })

const mk = (o: Partial<LoreRead>): LoreRead => ({
  id: 1, title: 'La torre', body: 'Testo della torre', tags: ['luoghi'], has_image: false, has_audio: false,
  revealed: true, revealed_at: '2026-11-01T10:00:00', created_at: '2026-11-01T09:00:00', updated_at: '2026-11-01T09:00:00',
  kind: 'lore', parent_id: null, quest_number: null, quest_status: null, quest_reward: null,
  checklist_public: false, links: [], steps: null, map_id: null, ...o,
})
const entries = [
  mk({ id: 1 }),
  mk({ id: 2, title: 'Il segreto', tags: ['trama'], revealed: false, revealed_at: null }),
]
const rich = [
  mk({ id: 1, title: 'Regno', kind: 'place', tags: [] }),
  mk({ id: 2, title: 'Capitale', kind: 'place', parent_id: 1, tags: [] }),
  mk({ id: 3, title: 'Brenna', kind: 'npc', tags: [] }),
  mk({ id: 4, title: 'Il drago', kind: 'quest', quest_number: 1, quest_status: 'open', tags: [], steps: [
    { id: 1, position: 0, text: 'a', done: true }, { id: 2, position: 1, text: 'b', done: false }] }),
  mk({ id: 5, title: 'La spada', kind: 'quest', quest_number: 2, quest_status: 'completed', tags: [], steps: null }),
]

describe('CompendiumSection', () => {
  it('master: bozza etichettata, azioni Rivela/Nascondi/Modifica/Elimina', async () => {
    list.mockResolvedValue(entries)
    renderWithProviders(<CompendiumSection campaignId={1} isGm />)
    await screen.findByText('Il segreto')
    expect(screen.getAllByText('campaign.lore.draft')).toHaveLength(1)
    expect(screen.getByRole('button', { name: 'campaign.lore.reveal' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'campaign.lore.hide' })).toBeTruthy()
    expect(screen.getAllByRole('button', { name: 'common.edit' })).toHaveLength(2)
    expect(screen.getAllByRole('button', { name: 'common.delete' })).toHaveLength(2)
  })

  it('master: Rivela chiama l API; Elimina chiede conferma in-app', async () => {
    list.mockResolvedValue(entries)
    reveal.mockResolvedValue(mk({ id: 2 }))
    remove.mockResolvedValue(undefined)
    renderWithProviders(<CompendiumSection campaignId={1} isGm />)
    await userEvent.click(await screen.findByRole('button', { name: 'campaign.lore.reveal' }))
    await waitFor(() => expect(reveal).toHaveBeenCalledWith(1, 2))
    await userEvent.click(screen.getAllByRole('button', { name: 'common.delete' })[0])
    expect(remove).not.toHaveBeenCalled()
    await userEvent.click(await screen.findByRole('button', { name: 'campaign.lore.delete_confirm' }))
    await waitFor(() => expect(remove).toHaveBeenCalledWith(1, 1))
  })

  it('giocatore: solo rivelate, nessuna azione', async () => {
    list.mockResolvedValue([entries[0]])
    renderWithProviders(<CompendiumSection campaignId={1} isGm={false} />)
    await screen.findByText('La torre')
    expect(screen.queryByRole('button', { name: 'campaign.lore.reveal' })).toBeNull()
    expect(screen.queryByText('campaign.lore.draft')).toBeNull()
    expect(screen.queryByRole('button', { name: 'common.edit' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'common.delete' })).toBeNull()
  })

  it('filtro tag', async () => {
    list.mockResolvedValue(entries)
    renderWithProviders(<CompendiumSection campaignId={1} isGm />)
    await screen.findByText('Il segreto')
    await userEvent.click(screen.getByRole('button', { name: /^trama$/ }))
    expect(screen.queryByText('La torre')).toBeNull()
    expect(screen.getByText('Il segreto')).toBeTruthy()
  })

  it('tocco su una voce naviga alla pagina di dettaglio', async () => {
    list.mockResolvedValue(entries)
    renderWithProviders(<CompendiumSection campaignId={1} isGm />)
    await userEvent.click(await screen.findByText('Il segreto'))
    expect(navigate).toHaveBeenCalledWith('/campaign/1/entry/2')
  })

  it('filtro per tipo: mostra solo i tipi presenti e filtra', async () => {
    list.mockResolvedValue(rich)
    renderWithProviders(<CompendiumSection campaignId={1} isGm />)
    await screen.findByText('Brenna')
    expect(screen.queryByRole('button', { name: /compendium\.kind\.loot/ })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: /compendium\.kind\.npc/ }))
    expect(screen.getByText('Brenna')).toBeTruthy()
    expect(screen.queryByText('Regno')).toBeNull()
  })

  it('luoghi: albero annidato con apri/chiudi', async () => {
    list.mockResolvedValue(rich)
    renderWithProviders(<CompendiumSection campaignId={1} isGm />)
    await userEvent.click(await screen.findByRole('button', { name: /compendium\.kind\.place/ }))
    expect(screen.getByText('Capitale')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: 'campaign.compendium.collapse' }))
    expect(screen.queryByText('Capitale')).toBeNull()
    expect(screen.getByText('Regno')).toBeTruthy()
  })

  it('quest: due gruppi con stato e passi n/m', async () => {
    list.mockResolvedValue(rich)
    renderWithProviders(<CompendiumSection campaignId={1} isGm />)
    await userEvent.click(await screen.findByRole('button', { name: /compendium\.kind\.quest/ }))
    expect(screen.getByText('campaign.compendium.quest_open')).toBeTruthy()
    expect(screen.getByText('campaign.compendium.quest_closed')).toBeTruthy()
    expect(screen.getByText('1/2')).toBeTruthy()
    expect(screen.getByText('Il drago')).toBeTruthy()
    expect(screen.getByText('La spada')).toBeTruthy()
  })
})
