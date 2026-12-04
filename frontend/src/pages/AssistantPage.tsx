import { useEffect, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  Loader2,
  MessageSquarePlus,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  Wrench,
  XCircle,
} from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import {
  AgentActivityTimeline,
  HumanApprovalCard,
  ProposedPlanChangeCard,
} from '../components/shared/AgentComponents';
import { PageHeader } from '../components/shared/StatusComponents';
import { useAppState } from '../context/AppStateContext';
import { DEMO_AGENT_TIMELINE, DEMO_PROPOSED_CHANGES } from '../data/demoFixtures';
import {
  ApiError,
  assistantApi,
  type BackendAssistantConversation,
  type BackendAssistantMessage,
  type BackendAssistantPendingAction,
  type BackendAssistantStatus,
  type BackendAssistantToolEvent,
} from '../services/api';

const QUICK_ACTIONS = [
  'Plan my groceries until payday.',
  'How much grocery budget remains?',
  'Compare my grocery basket.',
  'Show sugar prices in Lahore.',
  'Check my latest confirmed receipt.',
  'Compare my Kiryana quotation.',
  'Show my approved shopping plan.',
  'Explain my budget shortfall.',
] as const;

function renderCleanMessage(content: string) {
  const lines = content.split('\n');
  return lines.map((rawLine, lineIdx) => {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      return <div key={lineIdx} className="h-2" />;
    }

    const headingMatch = trimmed.match(/^#{1,6}\s+(.*)$/);
    const isHeading = Boolean(headingMatch);
    let lineText = headingMatch ? headingMatch[1] : rawLine;

    // Convert markdown bullet markers ("* " or "- ") to clean bullets
    lineText = lineText.replace(/^(\s*)[*-]\s+/, '$1• ');
    // Strip inline backticks
    lineText = lineText.replace(/`([^`]+)`/g, '$1');

    // Parse **bold** segments into <strong> and strip stray single asterisks
    const parts = lineText.split(/(\*\*[^*]+\*\*)/g).filter(Boolean);
    const nodes = parts.map((part, pIdx) => {
      if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
        return (
          <strong key={pIdx} className="font-semibold text-[#0F172A]">
            {part.slice(2, -2)}
          </strong>
        );
      }
      return <span key={pIdx}>{part.replace(/\*/g, '')}</span>;
    });

    if (isHeading) {
      return (
        <p key={lineIdx} className="mt-1 font-semibold text-[#14532D]">
          {nodes}
        </p>
      );
    }
    return (
      <p key={lineIdx} className="leading-relaxed">
        {nodes}
      </p>
    );
  });
}

export function AssistantPage() {
  const { demoMode, t } = useAppState();
  const [searchParams] = useSearchParams();
  const initialQuery = searchParams.get('q') || '';

  const [statusInfo, setStatusInfo] = useState<BackendAssistantStatus | null>(null);
  const [conversations, setConversations] = useState<BackendAssistantConversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<BackendAssistantMessage[]>([]);
  const [toolEvents, setToolEvents] = useState<BackendAssistantToolEvent[]>([]);
  const [pendingActions, setPendingActions] = useState<BackendAssistantPendingAction[]>([]);

  const [input, setInput] = useState(initialQuery);
  const [sending, setSending] = useState(false);
  const [actionBusyId, setActionBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [demoNotice, setDemoNotice] = useState<string | null>(null);

  const selectConversation = async (id: string) => {
    setActiveConvId(id);
    setError(null);
    try {
      const detail = await assistantApi.getConversation(id);
      setMessages(detail.messages);
      setToolEvents(detail.tool_events);
      setPendingActions(detail.pending_actions);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load conversation.');
    }
  };

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    assistantApi
      .getStatus(controller.signal)
      .then((st) => {
        if (active) setStatusInfo(st);
      })
      .catch(() => {
        if (active) setStatusInfo(null);
      });
    if (!demoMode) {
      assistantApi
        .listConversations(controller.signal)
        .then(async (list) => {
          if (!active) return;
          setConversations(list);
          if (list.length > 0) {
            const firstId = list[0].id;
            setActiveConvId(firstId);
            const detail = await assistantApi.getConversation(firstId);
            if (!active) return;
            setMessages(detail.messages);
            setToolEvents(detail.tool_events);
            setPendingActions(detail.pending_actions);
          }
        })
        .catch(() => {
          // Offline fallback
        });
    }
    return () => {
      active = false;
      controller.abort();
    };
  }, [demoMode]);

  const handleNewConversation = async () => {
    setError(null);
    setNotice(null);
    try {
      const created = await assistantApi.createConversation('New Household Session', 'en');
      setConversations((prev) => [created, ...prev]);
      setActiveConvId(created.id);
      setMessages([]);
      setToolEvents([]);
      setPendingActions([]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to create conversation.');
    }
  };

  const handleDeleteConversation = async (id: string) => {
    setError(null);
    try {
      await assistantApi.deleteConversation(id);
      const remaining = conversations.filter((c) => c.id !== id);
      setConversations(remaining);
      if (activeConvId === id) {
        if (remaining.length > 0) {
          await selectConversation(remaining[0].id);
        } else {
          setActiveConvId(null);
          setMessages([]);
          setToolEvents([]);
          setPendingActions([]);
        }
      }
      setNotice('Conversation deleted.');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to delete conversation.');
    }
  };

  const sendPrompt = async (rawText: string) => {
    const text = rawText.trim();
    if (!text || sending) return;
    if (demoMode) {
      setDemoNotice(
        'Demo Mode is active. Disable Demo Mode to run genuine Google ADK tool calls against your private household.'
      );
      return;
    }

    setSending(true);
    setError(null);
    setNotice(null);
    try {
      let convId = activeConvId;
      if (!convId) {
        const created = await assistantApi.createConversation(text.slice(0, 60), 'en');
        convId = created.id;
        setActiveConvId(convId);
        setConversations((prev) => [created, ...prev]);
      }

      const res = await assistantApi.sendMessage(convId, text);
      setInput('');
      const detail = await assistantApi.getConversation(convId);
      setMessages(detail.messages);
      setToolEvents(detail.tool_events);
      setPendingActions(detail.pending_actions);
      const refreshedList = await assistantApi.listConversations();
      setConversations(refreshedList);
      if (res.tool_events.length > 0) {
        setNotice(
          `Executed ${res.tool_events.length} verified backend tool(s) via ${res.assistant_message.model_used || 'Gemini ADK'}.`
        );
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Assistant request failed. Rashan Rescue, MartCompare, and HaqCheck remain available directly.'
      );
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void sendPrompt(input);
  };

  const handleConfirmAction = async (action: BackendAssistantPendingAction) => {
    setActionBusyId(action.id);
    setError(null);
    setNotice(null);
    try {
      await assistantApi.confirmAction(action.id, action.canonical_payload);
      if (activeConvId) {
        const detail = await assistantApi.getConversation(activeConvId);
        setPendingActions(detail.pending_actions);
      }
      setNotice(`Confirmed and executed: ${action.title}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Action confirmation failed.');
    } finally {
      setActionBusyId(null);
    }
  };

  const handleCancelAction = async (action: BackendAssistantPendingAction) => {
    setActionBusyId(action.id);
    setError(null);
    try {
      await assistantApi.cancelAction(action.id);
      if (activeConvId) {
        const detail = await assistantApi.getConversation(activeConvId);
        setPendingActions(detail.pending_actions);
      }
      setNotice(`Cancelled pending action: ${action.title}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Action cancellation failed.');
    } finally {
      setActionBusyId(null);
    }
  };

  const allSources = messages.flatMap((m) => m.source_references || []);

  return (
    <div className="space-y-5">
      <PageHeader title={t.pages.assistantTitle} subtitle={t.pages.assistantSubtitle} />

      {/* ADK Status & Privacy Banner */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] bg-white px-4 py-3 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <Sparkles className="h-4 w-4 text-[#16A34A]" aria-hidden="true" />
          <span className="font-semibold text-[#0F172A]">Google ADK Agent:</span>
          <span
            className={`rounded-full px-2.5 py-0.5 font-semibold ${
              statusInfo?.available
                ? 'bg-[#DCFCE7] text-[#14532D]'
                : 'bg-amber-100 text-amber-900'
            }`}
          >
            {statusInfo
              ? `${statusInfo.available ? 'AVAILABLE' : 'UNAVAILABLE'} • ${statusInfo.model} (ADK ${statusInfo.adk_version})`
              : 'Checking...'}
          </span>
        </div>
        <span className="text-[#64748B]">
          Requests are processed by Google Gemini using minimized household context • Financial changes require your explicit click
        </span>
      </div>

      {/* Quick Actions */}
      <section aria-label="Suggested household tasks" className="space-y-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
          Quick Household Actions
        </h2>
        <div className="flex flex-wrap gap-2">
          {QUICK_ACTIONS.map((action) => (
            <button
              key={action}
              type="button"
              disabled={sending}
              onClick={() => void sendPrompt(action)}
              className="min-h-10 rounded-full border border-[#E2E8F0] bg-white px-3.5 py-1.5 text-xs font-medium text-[#0F172A] hover:border-[#16A34A] hover:bg-[#DCFCE7]/30 disabled:opacity-50"
            >
              {action}
            </button>
          ))}
        </div>
      </section>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-[#DC2626]"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {(notice || demoNotice) && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-xl border border-[#BBF7D0] bg-[#DCFCE7] px-4 py-3 text-xs font-medium text-[#14532D]"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{notice || demoNotice}</span>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Conversation List + Chat Panel */}
        <section className="space-y-4 lg:col-span-7">
          {!demoMode && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#E2E8F0] bg-white px-4 py-3">
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => void handleNewConversation()}
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-[#14532D] px-3 text-xs font-semibold text-white"
                >
                  <MessageSquarePlus className="h-3.5 w-3.5" aria-hidden="true" />
                  New Chat
                </button>
                {conversations.slice(0, 4).map((c) => (
                  <div key={c.id} className="inline-flex items-center rounded-lg border border-[#E2E8F0] bg-[#F8FAFC]">
                    <button
                      type="button"
                      onClick={() => void selectConversation(c.id)}
                      className={`min-h-9 max-w-[160px] truncate px-2.5 text-xs font-medium ${
                        activeConvId === c.id ? 'text-[#14532D] font-semibold' : 'text-[#475569]'
                      }`}
                    >
                      {c.title}
                    </button>
                    <button
                      type="button"
                      aria-label={`Delete conversation ${c.title}`}
                      onClick={() => void handleDeleteConversation(c.id)}
                      className="px-1.5 text-[#94A3B8] hover:text-[#DC2626]"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Chat Thread */}
          <div className="flex min-h-[380px] flex-col justify-between space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <Bot className="h-5 w-5 text-[#14532D]" aria-hidden="true" />
                <h2 className="text-sm font-semibold text-[#0F172A]">
                  Household Planning Session
                </h2>
              </div>

              {messages.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-300 bg-[#F8FAFC] p-5 text-xs leading-relaxed text-[#64748B]">
                  <p className="font-semibold text-[#0F172A]">
                    Ask in English, Urdu (اردو), or Roman Urdu
                  </p>
                  <p className="mt-1">
                    Example: &ldquo;Mere paas 6500 rupay hain. Salary mein 12 din hain. Rashan ka plan bana do.&rdquo;
                  </p>
                  <p className="mt-2">
                    The ADK agent calls deterministic backend tools for all budget, PBS price, MartCompare, and HaqCheck calculations and always asks for your explicit click before changing any plan or recording spending.
                  </p>
                </div>
              ) : (
                <div className="space-y-3">
                  {messages.map((msg) => (
                    <div
                      key={msg.id}
                      className={`space-y-2 rounded-xl p-3.5 text-xs leading-relaxed ${
                        msg.role === 'user'
                          ? 'ms-8 bg-[#14532D] text-white'
                          : 'me-4 border border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A]'
                      }`}
                    >
                      {msg.role === 'user' ? (
                        <p className="whitespace-pre-wrap">{msg.content}</p>
                      ) : (
                        <div className="space-y-1">{renderCleanMessage(msg.content)}</div>
                      )}

                      {/* Validated Structured Cards directly from backend tools */}
                      {msg.structured_cards && msg.structured_cards.length > 0 && (
                        <div className="space-y-2 pt-1">
                          {msg.structured_cards.map((card, idx) => (
                            <div
                              key={idx}
                              className="rounded-lg border border-slate-200 bg-white p-3 text-[11px]"
                            >
                              <p className="font-semibold text-[#14532D]">{card.title}</p>
                              <pre className="mt-1 overflow-x-auto whitespace-pre-wrap font-mono text-[10px] text-[#334155]">
                                {JSON.stringify(card.data, null, 2).slice(0, 650)}
                              </pre>
                            </div>
                          ))}
                        </div>
                      )}

                      {msg.role === 'assistant' && msg.model_used && (
                        <p className="text-[10px] text-[#64748B]">
                          {msg.model_used} • {msg.latency_ms ?? 0} ms
                        </p>
                      )}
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
                disabled={sending}
                onChange={(e) => setInput(e.target.value)}
                placeholder={t.home.quickAiPlaceholder}
                className="min-h-11 min-w-0 flex-1 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 text-sm focus:border-[#16A34A] focus:bg-white focus:outline-none sm:px-3.5"
              />
              <button
                type="submit"
                disabled={sending || !input.trim()}
                className="inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-xl bg-[#14532D] px-3.5 text-sm font-medium text-white hover:bg-[#166534] disabled:opacity-50 sm:px-4"
              >
                {sending ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Send className="h-4 w-4" aria-hidden="true" />
                )}
                {sending ? 'Running...' : 'Send'}
              </button>
            </form>
          </div>
        </section>

        {/* Right Rail: Pending Approvals + Genuine Tool Trace + Source References */}
        <section className="space-y-4 lg:col-span-5">
          {/* Pending Human Approval Cards */}
          {!demoMode && pendingActions.length > 0 && (
            <div className="space-y-3 rounded-2xl border border-amber-200 bg-amber-50/50 p-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-[#0F172A]">
                <ShieldCheck className="h-4 w-4 text-[#D97706]" aria-hidden="true" />
                <span>Pending Approval Actions</span>
              </div>
              {pendingActions.map((act) => (
                <div key={act.id} className="space-y-2 rounded-xl border border-amber-200 bg-white p-3.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#0F172A]">{act.title}</span>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-[#475569]">
                      {act.status}
                    </span>
                  </div>
                  <p className="text-[#475569]">{act.summary}</p>
                  {act.status === 'pending' && (
                    <div className="flex gap-2 pt-1">
                      <button
                        type="button"
                        disabled={actionBusyId === act.id}
                        onClick={() => void handleConfirmAction(act)}
                        className="inline-flex min-h-10 items-center gap-1 rounded-lg bg-[#14532D] px-3.5 text-xs font-semibold text-white disabled:opacity-50"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Confirm Action
                      </button>
                      <button
                        type="button"
                        disabled={actionBusyId === act.id}
                        onClick={() => void handleCancelAction(act)}
                        className="inline-flex min-h-10 items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 text-xs font-semibold text-[#DC2626] disabled:opacity-50"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        Cancel
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Genuine Tool Execution Timeline */}
          <div className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
            <div className="flex items-center gap-2">
              <Wrench className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-[#0F172A]">
                Agent Activity Timeline {demoMode ? '(Demo Simulation)' : '(Verified Tool Calls)'}
              </h2>
            </div>

            {demoMode ? (
              <AgentActivityTimeline steps={DEMO_AGENT_TIMELINE} />
            ) : toolEvents.length === 0 ? (
              <p className="text-xs text-[#64748B]">
                No tools executed yet in this conversation. Every backend tool call made by rashan360_agent will appear here with real duration and status.
              </p>
            ) : (
              <ol className="space-y-2 text-xs">
                {toolEvents.map((ev, i) => (
                  <li
                    key={ev.execution_id || i}
                    className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-[#14532D]">{ev.tool_name}</span>
                      <span className="inline-flex items-center gap-1 text-[11px] text-[#64748B]">
                        <Clock className="h-3 w-3" aria-hidden="true" />
                        {ev.duration_ms} ms • {ev.status}
                      </span>
                    </div>
                    <p className="mt-1 text-[#334155]">{ev.safe_summary}</p>
                  </li>
                ))}
              </ol>
            )}
          </div>

          {/* Source References */}
          {!demoMode && allSources.length > 0 && (
            <div className="space-y-2 rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs">
              <h2 className="text-sm font-semibold text-[#0F172A]">Verified Source References</h2>
              {allSources.slice(0, 6).map((src, i) => (
                <div key={i} className="rounded-lg border border-slate-100 bg-[#F8FAFC] p-2.5">
                  <p className="font-semibold text-[#0F172A]">
                    {String(src.source_title || src.source_type || 'Source')}
                  </p>
                  <p className="text-[11px] text-[#64748B]">
                    {String(src.source_type || '')} • {String(src.city || '')} • {String(src.observation_date || '')}
                  </p>
                </div>
              ))}
            </div>
          )}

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
                summary="Disable Demo Mode to create and confirm real server-controlled pending approval actions."
                onApprove={() => setDemoNotice('Demo simulation acknowledged.')}
                onReject={() => setDemoNotice('Demo simulation dismissed.')}
              />
            </>
          )}
        </section>
      </div>
    </div>
  );
}
