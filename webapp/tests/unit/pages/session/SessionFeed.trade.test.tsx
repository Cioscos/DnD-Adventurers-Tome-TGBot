import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import SessionFeed from '@/pages/session/SessionFeed'
import itLocale from '@/locales/it.json'
import type { SessionFeedItem, TradePayload } from '@/types'

const { getFeed, enqueueSpy, loreList } = vi.hoisted(() => ({ getFeed: vi.fn(), enqueueSpy: vi.fn(), loreList: vi.fn() }))

vi.mock('@/api/client', () => ({
  api: { sessions: { getFeed, sendMessage: vi.fn() }, lore: { list: loreList, imageUrl: () => '', audioUrl: () => '' } },
  ApiError: class ApiError extends Error {},
}))
vi.mock('@/lib/rewardQueue', () => ({ enqueue: enqueueSpy }))
vi.mock('@/auth/telegram', () => ({ haptic: new Proxy({}, { get: () => () => {} }) }))
vi.mock('sonner', () => ({ toast: { error: vi.fn(), warning: vi.fn() } }))
vi.mock('react-i18next', async (orig) => {
  const actual = (await orig()) as Record<string, unknown>
  const t = (k: string, o?: Record<string, string>) => {
    const raw = k.split('.').reduce<unknown>((a, p) => (a as Record<string, unknown> | undefined)?.[p], itLocale) as string | undefined
    return (raw ?? k).replace(/\{\{(\w+)\}\}/g, (_, n) => String(o?.[n] ?? ''))
  }
  return { ...actual, useTranslation: () => ({ t, i18n: { language: 'it' } }) }
})

const feedItem = (trade: TradePayload): SessionFeedItem => ({
  type: 'message', message_id: 1, user_id: 1, role: 'player', display_name: 'Thorin',
  body: 'x', recipient_user_id: null, item_id: null, item_name: null, item_quantity: null,
  timestamp: '2026-01-01T10:00:00Z', trade,
}) as SessionFeedItem

const base = { from: { character_id: 1, name: 'Thorin' }, to: { character_id: 2, name: 'Lyra' } }

function setup(trade: TradePayload) {
  getFeed.mockResolvedValue({ items: [feedItem(trade)], has_more: false })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <SessionFeed code="ABC" sessionId={1} gmUserId={9} myUserId={2} myCharId={2}
          participants={[]} whisperTarget={null} onClearWhisperTarget={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('SessionFeed trade row', () => {
  beforeEach(() => { Element.prototype.scrollTo = vi.fn(); getFeed.mockReset(); enqueueSpy.mockReset() })

  it('espande uno zaino con figli e monete, senza ricompensa né icona regalo', async () => {
    setup({
      ...base, coins: {},
      items: [{ name: 'Zaino', quantity: 1, coins: { gold: 35 }, children: [{ name: 'Corda', quantity: 1, coins: null, children: [] }] }],
    })
    const row = await screen.findByRole('button', { name: /Thorin ha dato a Lyra: Zaino/ })
    expect(screen.queryByText('Corda')).toBeNull()
    await userEvent.click(row)
    expect(screen.getByText('Corda')).toBeTruthy()
    expect(screen.getByText(/35 GP/)).toBeTruthy()
    expect(enqueueSpy).not.toHaveBeenCalled()
    expect(document.querySelector('.lucide-gift')).toBeNull()
  })

  it('oggetto semplice non è espandibile', async () => {
    setup({ ...base, coins: {}, items: [{ name: 'Spada', quantity: 2, coins: null, children: [] }] })
    await screen.findByText(/Thorin ha dato a Lyra: Spada ×2/)
    expect(screen.queryByRole('button', { name: /Spada/ })).toBeNull()
  })

  it('solo monete mostra gli importi', async () => {
    setup({ ...base, items: [], coins: { gold: 1200, silver: 5 } })
    await waitFor(() => expect(screen.getByText(/Thorin ha dato a Lyra: 1200 GP · 5 SP/)).toBeTruthy())
  })

  const stashSide = { character_id: null, name: 'stash' }
  const gmSide = { character_id: null, name: 'gm' }
  const rows: [string, Partial<TradePayload>, RegExp][] = [
    ['stash_put', { from: base.from, to: stashSide }, /Thorin ha messo nel deposito: Spada/],
    ['stash_take', { from: stashSide, to: base.to }, /Lyra ha preso dal deposito: Spada/],
    ['gm_stash_add', { from: gmSide, to: stashSide }, /Il master ha messo nel deposito: Spada/],
    ['gm_stash_remove', { from: stashSide, to: gmSide }, /Il master ha tolto dal deposito: Spada/],
  ]
  it.each(rows)('riga %s con la copia fissata', async (kind, sides, re) => {
    setup({ ...base, ...sides, kind, coins: {}, items: [{ name: 'Spada', quantity: 1, coins: null, children: [] }] } as TradePayload)
    await waitFor(() => expect(screen.getByText(re)).toBeTruthy())
  })

  it('riga di deposito espandibile come uno scambio', async () => {
    setup({
      ...base, to: stashSide, kind: 'stash_put', coins: {},
      items: [{ name: 'Zaino', quantity: 1, coins: null, children: [{ name: 'Corda', quantity: 1, coins: null, children: [] }] }],
    } as TradePayload)
    await userEvent.click(await screen.findByRole('button', { name: /Thorin ha messo nel deposito: Zaino/ }))
    expect(screen.getByText('Corda')).toBeTruthy()
  })
})

describe('SessionFeed lore_reveal row', () => {
  beforeEach(() => { Element.prototype.scrollTo = vi.fn(); getFeed.mockReset() })
  const loreRow = {
    type: 'message', message_id: 5, user_id: 9, role: 'game_master', display_name: 'GM',
    body: 'testo italiano del server', timestamp: '2026-01-01T10:00:00Z',
    trade: { kind: 'lore_reveal', lore_id: 3, title: 'La torre' },
  } as unknown as SessionFeedItem
  const mount = () => render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <SessionFeed code="ABC" sessionId={1} campaignId={7} gmUserId={9} myUserId={2} myCharId={2}
          participants={[]} whisperTarget={null} onClearWhisperTarget={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>,
  )

  it('mostra il testo da i18n e al tocco apre la voce', async () => {
    getFeed.mockResolvedValue({ items: [loreRow], has_more: false })
    loreList.mockResolvedValue([{ id: 3, title: 'La torre', body: 'Corpo della voce', tags: [], has_image: false, has_audio: false, revealed: true }])
    mount()
    const row = await screen.findByRole('button', { name: /Il master ha rivelato: La torre/ })
    expect(screen.queryByText(/testo italiano/)).toBeNull()
    await userEvent.click(row)
    await waitFor(() => expect(screen.getByText('Corpo della voce')).toBeTruthy())
  })

  it('voce non più disponibile', async () => {
    getFeed.mockResolvedValue({ items: [loreRow], has_more: false })
    loreList.mockResolvedValue([])
    mount()
    await userEvent.click(await screen.findByRole('button', { name: /Il master ha rivelato/ }))
    await waitFor(() => expect(screen.getByText(itLocale.campaign.lore.unavailable)).toBeTruthy())
  })

  it('da fullscreen la modale sta sopra l overlay (z-[70])', async () => {
    getFeed.mockResolvedValue({ items: [loreRow], has_more: false })
    loreList.mockResolvedValue([{ id: 3, title: 'La torre', body: 'Corpo della voce', tags: [], has_image: false, has_audio: false, revealed: true }])
    mount()
    await screen.findByRole('button', { name: /Il master ha rivelato/ })
    await userEvent.click(screen.getByRole('button', { name: itLocale.session.chat_fullscreen_open }))
    await userEvent.click(await screen.findByRole('button', { name: /Il master ha rivelato/ }))
    await waitFor(() => expect(screen.getByText('Corpo della voce')).toBeTruthy())
    expect(document.querySelector('[class*="z-[70]"]')).toBeTruthy()
  })
})

describe('SessionFeed compendium rows', () => {
  beforeEach(() => { Element.prototype.scrollTo = vi.fn(); getFeed.mockReset() })
  const row = (trade: Record<string, unknown>) => ({
    type: 'message', message_id: 7, user_id: 9, role: 'game_master', display_name: 'GM',
    body: 'x', timestamp: '2026-01-01T10:00:00Z', trade,
  }) as unknown as SessionFeedItem
  const mount = (item: SessionFeedItem) => {
    getFeed.mockResolvedValue({ items: [item], has_more: false })
    return render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <SessionFeed code="ABC" sessionId={1} campaignId={7} gmUserId={9} myUserId={2} myCharId={2}
            participants={[]} whisperTarget={null} onClearWhisperTarget={() => {}} />
        </MemoryRouter>
      </QueryClientProvider>,
    )
  }

  it('lore_reveal uses the icon of its entry kind, lore when absent', async () => {
    const { unmount } = mount(row({ kind: 'lore_reveal', lore_id: 3, title: 'Porto', entry_kind: 'place' }))
    await screen.findByRole('button', { name: /Il master ha rivelato: Porto/ })
    expect(document.querySelector('.lucide-castle')).toBeTruthy()
    unmount()
    mount(row({ kind: 'lore_reveal', lore_id: 3, title: 'Porto' }))
    await screen.findByRole('button', { name: /Il master ha rivelato: Porto/ })
    expect(document.querySelector('.lucide-book-open')).toBeTruthy()
  })

  it.each([
    ['completed', /Quest completata: Il tesoro/],
    ['failed', /Quest fallita: Il tesoro/],
    ['open', /Quest riaperta: Il tesoro/],
  ])('quest_status %s', async (status, re) => {
    mount(row({ kind: 'quest_status', lore_id: 3, title: 'Il tesoro', status }))
    await screen.findByRole('button', { name: re })
  })

  it.each([
    [{ link_kind: 'member', from_title: 'Torvald', to_title: 'Gilda', role: 'informatore' }, /Torvald — informatore di Gilda/],
    [{ link_kind: 'member', from_title: 'Torvald', to_title: 'Gilda', role: null }, /Torvald — membro di Gilda/],
    [{ link_kind: 'attitude', from_title: 'Gilda', to_title: 'Mira', attitude: 'wary' }, /Gilda — diffidente verso Mira/],
    [{ link_kind: 'attitude', from_title: 'Gilda', to_title: null, attitude: 'ally' }, /Gilda — alleato verso il gruppo/],
  ])('link_reveal %j', async (payload, re) => {
    mount(row({ kind: 'link_reveal', lore_id: 3, link_id: 1, ...payload }))
    await screen.findByRole('button', { name: re })
  })

  it('quest_status and link_reveal open the read-only modal', async () => {
    loreList.mockResolvedValue([{ id: 3, title: 'Il tesoro', body: 'Corpo', tags: [], has_image: false, has_audio: false, revealed: true }])
    mount(row({ kind: 'quest_status', lore_id: 3, title: 'Il tesoro', status: 'completed' }))
    await userEvent.click(await screen.findByRole('button', { name: /Quest completata/ }))
    await waitFor(() => expect(screen.getByText('Corpo')).toBeTruthy())
  })
})

describe('SessionFeed atlas_reveal row', () => {
  beforeEach(() => { Element.prototype.scrollTo = vi.fn(); getFeed.mockReset() })
  function Where() {
    const loc = useLocation()
    return <p>{`at:${loc.pathname}${loc.search} from:${(loc.state as { from?: string } | null)?.from}`}</p>
  }

  it('atlas_reveal row navigates to map with marker query', async () => {
    getFeed.mockResolvedValue({ items: [{
      type: 'message', message_id: 6, user_id: 9, role: 'game_master', display_name: 'GM',
      body: 'x', timestamp: '2026-01-01T10:00:00Z',
      trade: { kind: 'atlas_reveal', map_id: 4, marker_id: 12, title: 'Porto Grigio' },
    } as unknown as SessionFeedItem], has_more: false })
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/session/ABC']}>
          <Routes>
            <Route path="/session/:code" element={
              <SessionFeed code="ABC" sessionId={1} campaignId={7} gmUserId={9} myUserId={2} myCharId={2}
                participants={[]} whisperTarget={null} onClearWhisperTarget={() => {}} />
            } />
            <Route path="/campaign/:id/atlas/:mapId" element={<Where />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )
    await userEvent.click(await screen.findByRole('button', { name: /Il master ha mostrato sulla mappa: Porto Grigio/ }))
    expect(await screen.findByText('at:/campaign/7/atlas/4?marker=12 from:/session/ABC')).toBeTruthy()
  })
})
