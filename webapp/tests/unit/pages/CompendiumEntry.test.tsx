import { describe, it, expect, vi, afterEach } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Routes, Route, Link } from 'react-router-dom'
import { renderWithProviders } from '../utils/renderWithProviders'
import CompendiumEntry from '@/pages/CompendiumEntry'
import LoreViewModal from '@/pages/campaign/LoreViewModal'
import type { LoreRead } from '@/types'

const { list, getCampaign, stepUpdate, navigate } = vi.hoisted(() => ({
  list: vi.fn(), getCampaign: vi.fn(), stepUpdate: vi.fn(), navigate: vi.fn(),
}))

vi.mock('@/api/client', () => ({
  api: {
    lore: {
      list,
      steps: { add: vi.fn(), update: stepUpdate, remove: vi.fn(), reorder: vi.fn() },
      links: { add: vi.fn(), update: vi.fn(), remove: vi.fn(), reveal: vi.fn(), hide: vi.fn() },
      imageUrl: () => 'http://x/img', audioUrl: () => 'http://x/audio',
    },
    campaigns: { get: getCampaign },
  },
  ApiError: class ApiError extends Error { constructor(public status: number, public detail: unknown) { super('x') } },
}))
vi.mock('react-router-dom', async (orig) => ({ ...((await orig()) as Record<string, unknown>), useNavigate: () => navigate }))
vi.mock('@/auth/telegram', () => ({ haptic: new Proxy({}, { get: () => () => {} }) }))
vi.mock('react-i18next', async (orig) => {
  const actual = (await orig()) as Record<string, unknown>
  return { ...actual, useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'it' } }) }
})
vi.mock('@/components/Layout', async () => {
  const React = await import('react')
  return { default: (p: { children?: unknown }) => React.createElement('div', null, p.children) }
})
vi.mock('@/components/ui/Sheet', () => ({
  default: ({ open, children }: { open: boolean; children: React.ReactNode }) => (open ? <div>{children}</div> : null),
}))

afterEach(() => { [list, getCampaign, stepUpdate, navigate].forEach((f) => f.mockReset()) })

const mk = (o: Partial<LoreRead>): LoreRead => ({
  id: 1, title: 'X', body: '', tags: [], has_image: false, has_audio: false,
  revealed: true, revealed_at: '2026-11-01T10:00:00', created_at: '2026-11-01T09:00:00', updated_at: '2026-11-01T09:00:00',
  kind: 'lore', parent_id: null, quest_number: null, quest_status: null, quest_reward: null,
  checklist_public: false, links: [], steps: null, map_id: null, ...o,
})

function setup(entries: LoreRead[], entryId: number, gm = false) {
  list.mockResolvedValue(entries)
  getCampaign.mockResolvedValue({ id: 1, name: 'C', is_gm: gm })
  return renderWithProviders(
    <Routes><Route path="/campaign/:id/entry/:entryId" element={<CompendiumEntry />} /></Routes>,
    { route: { pathname: `/campaign/1/entry/${entryId}`, state: { from: '/campaign/1' } } },
  )
}

describe('CompendiumEntry', () => {
  it('giocatore: percorso e contenuto del luogo, nessun controllo di modifica', async () => {
    setup([
      mk({ id: 1, title: 'Regno', kind: 'place' }),
      mk({ id: 2, title: 'Capitale', kind: 'place', parent_id: 1, body: 'Una città' }),
      mk({ id: 3, title: 'Brenna', kind: 'npc', parent_id: 2 }),
      mk({ id: 4, title: 'Taverna', kind: 'place', parent_id: 2 }),
    ], 2)
    await screen.findByText('Una città')
    expect(screen.getByText('Brenna')).toBeTruthy()
    expect(screen.getByText('Taverna')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'campaign.lore.reveal' })).toBeNull()
    expect(screen.queryByText('campaign.compendium.links_title')).toBeNull()
    await userEvent.click(screen.getByText('Regno'))
    expect(navigate).toHaveBeenCalledWith('/campaign/1/entry/1', { state: { from: '/campaign/1' } })
  })

  it('master: spuntare un passo chiama steps.update con done:true', async () => {
    stepUpdate.mockResolvedValue(mk({}))
    setup([mk({ id: 4, title: 'Il drago', kind: 'quest', quest_number: 1, quest_status: 'open', steps: [
      { id: 10, position: 0, text: 'Trova la mappa', done: false },
    ] })], 4, true)
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Trova la mappa' }))
    await waitFor(() => expect(stepUpdate).toHaveBeenCalledWith(1, 4, 10, { done: true }))
  })

  it('master: rivelare il legame è disattivato se l organizzazione è in bozza', async () => {
    const link = { id: 7, kind: 'member' as const, from_id: 3, to_id: 5, role: 'spia', attitude: null, revealed: false }
    setup([
      mk({ id: 3, title: 'Brenna', kind: 'npc', links: [link] }),
      mk({ id: 5, title: 'Gilda', kind: 'organization', revealed: false, revealed_at: null, links: [link] }),
    ], 3, true)
    const btn = await screen.findByRole('button', { name: 'campaign.lore.reveal' })
    expect((btn as HTMLButtonElement).disabled).toBe(true)
    expect(screen.getByText('campaign.compendium.link_endpoint_hidden')).toBeTruthy()
  })

  it('Apri mappa naviga alla mappa del luogo', async () => {
    setup([mk({ id: 2, title: 'Capitale', kind: 'place', map_id: 7 })], 2)
    await userEvent.click(await screen.findByRole('button', { name: 'campaign.compendium.open_map' }))
    expect(navigate).toHaveBeenCalledWith('/campaign/1/atlas/7', expect.anything())
  })

  it('master: navigando fra voci il form legami riparte dal tipo della nuova voce', async () => {
    list.mockResolvedValue([
      mk({ id: 1, title: 'Brenna', kind: 'npc' }),
      mk({ id: 2, title: 'Il drago', kind: 'quest', quest_number: 1, quest_status: 'open' }),
    ])
    getCampaign.mockResolvedValue({ id: 1, name: 'C', is_gm: true })
    renderWithProviders(
      <Routes><Route path="/campaign/:id/entry/:entryId" element={<><CompendiumEntry /><Link to="/campaign/1/entry/2">vai</Link></>} /></Routes>,
      { route: '/campaign/1/entry/1' },
    )
    expect((await screen.findByRole('radio', { name: 'campaign.compendium.link_kind.member' })).getAttribute('aria-checked')).toBe('true')
    await userEvent.click(screen.getByText('vai'))
    await waitFor(() => expect(screen.getByRole('radio', { name: 'campaign.compendium.link_kind.giver' }).getAttribute('aria-checked')).toBe('true'))
  })

  it('giocatore: un PNG elenca le quest che affida', async () => {
    const link = { id: 7, kind: 'giver' as const, from_id: 2, to_id: 1, role: null, attitude: null, revealed: true }
    setup([
      mk({ id: 1, title: 'Brenna', kind: 'npc', links: [link] }),
      mk({ id: 2, title: 'Il drago', kind: 'quest', quest_number: 1, quest_status: 'open', links: [link] }),
    ], 1)
    expect(await screen.findByText('campaign.compendium.quests_given')).toBeTruthy()
    expect(screen.getByText('Il drago')).toBeTruthy()
  })

  it('voce mancante: messaggio non più disponibile', async () => {
    setup([mk({ id: 1 })], 99)
    expect(await screen.findByText('campaign.lore.unavailable')).toBeTruthy()
  })
})

describe('LoreViewModal', () => {
  it('Apri scheda naviga alla pagina della voce', async () => {
    renderWithProviders(
      <LoreViewModal open campaignId={3} lore={mk({ id: 5, title: 'Torre' })} onClose={vi.fn()} />,
      { route: '/session/9' },
    )
    await userEvent.click(screen.getByRole('button', { name: 'campaign.compendium.open_entry' }))
    expect(navigate).toHaveBeenCalledWith('/campaign/3/entry/5', { state: { from: '/session/9' } })
  })
})
