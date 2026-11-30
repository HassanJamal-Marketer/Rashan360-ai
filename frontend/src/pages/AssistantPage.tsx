import { useState, type FormEvent } from 'react';
import { Bot, Info, RefreshCw, Send } from 'lucide-react';
import {
  AgentActivityTimeline,
  HumanApprovalCard,
  ProposedPlanChangeCard,
  SourceReferenceList,
} from '../components/shared/AgentComponents';
import { PageHeader } from '../components/shared/StatusComponents';
import { useAppState } from '../context/AppStateContext';
import {
  DEMO_AGENT_TIMELINE,
  DEMO_PROPOSED_CHANGES,
} from '../data/demoFixtures';

const QUICK_ACTIONS = [
  'Make my budget last until payday.',
  'Compare my grocery basket.',
  'Review my grocery receipt.',
  'Check a local shop quotation.',
  'Recalculate my shopping plan.',
  'Explain recent price changes.',
] as const;

interface ChatMessage {
  id: string;
  role: 'user' | 'system';
  text: string;
}

export function AssistantPage() {
  const { demoMode, t } = useAppState();
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [approvalNotice, setApprovalNotice] = useState<string | null>(null);

  const submitPrompt = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: 'user', text: trimmed },
      {
        id: `s-${Date.now() + 1}`,
        role: 'system',
        text: 'Gemini & Google ADK orchestration is scheduled for Phase 9 (adaptive replanning in Phase 10). No external AI call or tool execution was performed.',
      },
    ]);
    setInput('');
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    submitPrompt(input);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.pages.assistantTitle}
        subtitle={t.pages.assistantSubtitle}
      />

      {/* Quick actions */}
      <section aria-label="Suggested household tasks" className="space-y-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
          Quick Household Actions
        </h2>
        <div className="flex flex-wrap gap-2">
          {QUICK_ACTIONS.map((action) => (
            <button
              key={action}
              type="button"
              onClick={() => submitPrompt(action)}
              className="min-h-10 rounded-full border border-[#E2E8F0] bg-white px-3.5 py-1.5 text-xs font-medium text-[#0F172A] hover:border-[#16A34A] hover:bg-[#DCFCE7]/30"
            >
              {action}
            </button>
          ))}
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Conversation panel */}
        <section className="flex flex-col justify-between space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5 lg:col-span-7">
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Bot className="h-5 w-5 text-[#14532D]" aria-hidden="true" />
                <h2 className="text-sm font-semibold text-[#0F172A]">
                  Household Planning Session
                </h2>
              </div>
              {messages.length > 0 && (
                <button
                  type="button"
                  onClick={() => setMessages([])}
                  className="inline-flex min-h-9 items-center gap-1 rounded-lg border border-[#E2E8F0] px-2.5 text-xs font-medium text-[#64748B] hover:text-[#0F172A]"
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  Clear
                </button>
              )}
            </div>

            {messages.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-300 bg-[#F8FAFC] p-5 text-xs leading-relaxed text-[#64748B]">
                <p className="font-semibold text-[#0F172A]">
                  Ask in English, Urdu, or Roman Urdu
                </p>
                <p className="mt-1">
                  Example: &ldquo;Mere paas 6500 rupay hain, 12 din ka rashan chahiye.&rdquo;
                </p>
                <p className="mt-2">
                  When Phase 9 &amp; 10 are connected, the agent will read your confirmed household context, call deterministic Python optimization tools, and request your approval before changing any plan.
                </p>
              </div>
            ) : (
              <div className="space-y-2.5">
                {messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`rounded-xl p-3 text-xs leading-relaxed ${
                      msg.role === 'user'
                        ? 'ms-8 bg-[#14532D] text-white'
                        : 'me-8 border border-blue-200 bg-blue-50 text-blue-950'
                    }`}
                  >
                    <div className="flex items-start gap-2">
                      {msg.role === 'system' && (
                        <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#2563EB]" aria-hidden="true" />
                      )}
                      <span>{msg.text}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <form onSubmit={handleSubmit} className="flex gap-2 border-t border-[#E2E8F0] pt-3">
            <label htmlFor="assistant-input" className="sr-only">
              Enter your household grocery request
            </label>
            <input
              id="assistant-input"
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={t.home.quickAiPlaceholder}
              className="min-h-11 flex-1 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 text-sm focus:border-[#16A34A] focus:bg-white focus:outline-none"
            />
            <button
              type="submit"
              className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-[#14532D] px-4 text-sm font-medium text-white hover:bg-[#166534]"
            >
              <Send className="h-4 w-4" aria-hidden="true" />
              Send
            </button>
          </form>
        </section>

        {/* Right rail: Activity Timeline + Approval + Proposed Changes */}
        <section className="space-y-4 lg:col-span-5">
          <div className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
            <h2 className="text-sm font-semibold text-[#0F172A]">
              Agent Activity Timeline {demoMode ? '(Demo Simulation)' : ''}
            </h2>
            <AgentActivityTimeline
              steps={demoMode ? DEMO_AGENT_TIMELINE : []}
            />
          </div>

          {demoMode && (
            <>
              <div className="space-y-2.5">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                  Proposed Plan Changes (Synthetic Demo Simulation)
                </h2>
                {DEMO_PROPOSED_CHANGES.map((chg) => (
                  <ProposedPlanChangeCard key={chg.id} change={chg} />
                ))}
              </div>

              <HumanApprovalCard
                title="Simulated Plan Update — Approval Preview"
                summary="In Phase 10, approving updates your saved household plan deterministically. This demo preview does not persist changes."
                onApprove={() =>
                  setApprovalNotice(
                    'Demo simulation acknowledged. Real plan persistence activates in Phase 10.'
                  )
                }
                onReject={() =>
                  setApprovalNotice(
                    'Demo simulation dismissed. Current plan kept unchanged.'
                  )
                }
              />

              {approvalNotice && (
                <p
                  role="status"
                  className="rounded-xl border border-green-200 bg-[#DCFCE7] p-3 text-xs font-medium text-[#14532D]"
                >
                  {approvalNotice}
                </p>
              )}
            </>
          )}

          <SourceReferenceList
            sources={[
              {
                label: 'Household Context',
                note: demoMode
                  ? 'Synthetic Lahore 5-member demo household'
                  : 'Local browser preferences (Phase 2)',
              },
              {
                label: 'AI Engine',
                note: 'Google Gemini + ADK typed tools (scheduled for Phase 9–10)',
              },
            ]}
          />
        </section>
      </div>
    </div>
  );
}
