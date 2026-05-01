import { FormEvent, useCallback, useEffect, useState } from "react";
import { Loader2, Mail, Search, Send, User } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { EmptyState } from "../components/EmptyState";
import { Feedback } from "../components/Feedback";
import { MemberAvatar } from "../components/MemberAvatar";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../services/api";
import type { MemberProfile, Message, Thread } from "../types/platform";
import { formatDate, memberDisplayName, shortId } from "../utils/formatting";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export function MessagesPage() {
  const { session } = useAuth();
  const [searchParams] = useSearchParams();
  const [threads, setThreads] = useState<Thread[]>([]);
  const [selectedThreadId, setSelectedThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [profiles, setProfiles] = useState<Record<string, MemberProfile>>({});
  const [receiverId, setReceiverId] = useState("");
  const [text, setText] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [peopleSearch, setPeopleSearch] = useState("");
  const [peopleResults, setPeopleResults] = useState<MemberProfile[]>([]);
  const [searchingPeople, setSearchingPeople] = useState(false);

  const displayMember = useCallback(
    (memberId: string) =>
      profiles[memberId] ? memberDisplayName(profiles[memberId]) : shortId(memberId),
    [profiles],
  );

  const otherParticipantId = useCallback(
    (thread: Thread) =>
      thread.participant_ids.find((memberId) => memberId !== session?.id) ?? "",
    [session?.id],
  );

  const searchPeople = useCallback(async (query: string) => {
    if (!session || query.length < 2) {
      setPeopleResults([]);
      return;
    }
    setSearchingPeople(true);
    try {
      const results = await api.searchMembers({ keyword: query, limit: 5 }, session.token);
      setPeopleResults(results.filter(p => p.member_id !== session.id));
    } catch (err) {
      console.error("People search failed", err);
      setError(describeError(err));
    } finally {
      setSearchingPeople(false);
    }
  }, [session]);

  const resolveMembers = useCallback(
    async (memberIds: string[]) => {
      if (!session) return;
      const missing = Array.from(new Set(memberIds)).filter(
        (memberId) => memberId && !profiles[memberId],
      );
      if (missing.length === 0) return;

      const loaded = await Promise.allSettled(
        missing.map((memberId) => api.getMember(memberId, session.token)),
      );
      const next: Record<string, MemberProfile> = {};
      loaded.forEach((result) => {
        if (result.status === "fulfilled") {
          next[result.value.member_id] = result.value;
        }
      });
      if (Object.keys(next).length > 0) {
        setProfiles((current) => ({ ...current, ...next }));
      }
    },
    [profiles, session],
  );

  const loadThreads = useCallback(async () => {
    if (!session) return;
    setError(null);
    try {
      const result = await api.messageThreads(session.id, session.token);
      setThreads(result);
      setSelectedThreadId((current) => current ?? result[0]?.thread_id ?? null);
      setReceiverId((current) => current || (result[0] ? otherParticipantId(result[0]) : ""));
    } catch (loadError) {
      setError(describeError(loadError));
    }
  }, [otherParticipantId, session]);

  const loadMessages = useCallback(
    async (threadId: string) => {
      if (!session) return;
      setError(null);
      try {
        const result = await api.threadMessages(session.id, threadId, session.token);
        setMessages([...result].reverse());
      } catch (loadError) {
        setError(describeError(loadError));
      }
    },
    [session],
  );

  useEffect(() => {
    void loadThreads();
  }, [loadThreads]);

  useEffect(() => {
    if (selectedThreadId) {
      void loadMessages(selectedThreadId);
      // Sync receiverId with the other participant in the thread
      const thread = threads.find((t) => t.thread_id === selectedThreadId);
      if (thread) {
        const partnerId = thread.participant_ids.find((id) => id !== session?.id);
        if (partnerId) {
          setReceiverId(partnerId);
        } else if (thread.participant_ids.includes(session?.id ?? "")) {
          // Self-thread
          setReceiverId(session?.id ?? "");
        }
      }
    }
  }, [loadMessages, selectedThreadId, threads, session?.id]);

  useEffect(() => {
    if (!session) return;
    const interval = window.setInterval(() => {
      void loadThreads();
      if (selectedThreadId) {
        void loadMessages(selectedThreadId);
      }
    }, 3000);
    return () => window.clearInterval(interval);
  }, [loadMessages, loadThreads, selectedThreadId, session]);

  useEffect(() => {
    const selectedThread = threads.find((thread) => thread.thread_id === selectedThreadId);
    if (selectedThread) {
      setReceiverId(otherParticipantId(selectedThread));
    }
  }, [otherParticipantId, selectedThreadId, threads]);

  useEffect(() => {
    const memberId = searchParams.get("member");
    if (memberId && memberId !== session?.id) {
      setReceiverId(memberId);
      void resolveMembers([memberId]);
    }
  }, [resolveMembers, searchParams, session?.id]);

  useEffect(() => {
    const ids = threads.flatMap((thread) => thread.participant_ids);
    void resolveMembers(ids);
  }, [resolveMembers, threads]);

  useEffect(() => {
    const ids = messages.flatMap((item) => [item.sender_id, item.receiver_id]);
    void resolveMembers(ids);
  }, [messages, resolveMembers]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!session) return;
    setBusy(true);
    setMessage(null);
    setError(null);
    const trimmedReceiverId = receiverId.trim();
    if (!trimmedReceiverId) {
      setBusy(false);
      setError("Choose a thread or enter a receiver member ID.");
      return;
    }
    try {
      const targetId = receiverId.trim();
      if (!targetId) {
        setError("Please select a recipient.");
        setBusy(false);
        return;
      }
      const sent = await api.sendMessage(session.id, targetId, text.trim(), session.token);
      setMessage("Message sent.");
      setText("");
      setSelectedThreadId(sent.thread_id);
      await loadThreads();
      await loadMessages(sent.thread_id);
    } catch (sendError) {
      setError(describeError(sendError));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex h-[calc(100vh-120px)] overflow-hidden rounded-xl border border-linkedin-border bg-white shadow-xl">
      {/* ── Sidebar (Thread List + Search) ─────────────────────────────────── */}
      <aside className="flex w-[380px] flex-col border-r border-linkedin-border bg-neutral-50">
        {/* Sidebar Header */}
        <header className="flex items-center justify-between border-b border-linkedin-border bg-white px-5 py-4">
          <div className="flex items-center gap-3">
            <MemberAvatar
              name={session?.displayName ?? "Me"}
              profile={session?.profile}
              size="md"
            />
            <h2 className="text-xl font-bold text-linkedin-text">Messaging</h2>
          </div>
          <button className="linkedin-ghost h-9 w-9 p-0" title="New Message">
            <Mail className="h-5 w-5" />
          </button>
        </header>

        {/* Integrated People Search */}
        <div className="border-b border-linkedin-border bg-white p-3">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-linkedin-muted" />
            <input
              className="linkedin-input pl-10 text-sm focus:ring-1"
              onChange={(event) => {
                const val = event.target.value;
                setPeopleSearch(val);
                void searchPeople(val);
              }}
              placeholder="Search for people..."
              value={peopleSearch}
            />
          </div>
          {peopleResults.length > 0 && (
            <div className="absolute z-50 mt-1 w-[354px] rounded-lg border border-linkedin-border bg-white p-2 shadow-2xl">
              {peopleResults.map((person) => (
                <button
                  className="flex w-full items-center gap-3 rounded p-2 text-left hover:bg-linkedin-blue-light"
                  key={person.member_id}
                  onClick={() => {
                    setReceiverId(person.member_id);
                    setPeopleSearch("");
                    setPeopleResults([]);
                    const existing = threads.find((t) => t.participant_ids.includes(person.member_id));
                    if (existing) {
                      setSelectedThreadId(existing.thread_id);
                    } else {
                      setSelectedThreadId(null);
                      setMessages([]);
                    }
                  }}
                  type="button"
                >
                  <MemberAvatar profile={person} size="sm" />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-bold text-linkedin-text">
                      {memberDisplayName(person)}
                    </p>
                    <p className="truncate text-xs text-linkedin-muted">
                      {person.headline ?? person.location}
                    </p>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Thread List */}
        <div className="flex-1 overflow-y-auto">
          {threads.map((thread) => {
            const participantIds = thread.participant_ids.filter((id) => id !== session?.id);
            const primaryId = participantIds[0] ?? thread.participant_ids[0];
            const isSelected = selectedThreadId === thread.thread_id;

            return (
              <button
                className={`flex w-full items-center gap-3 border-b border-linkedin-border/50 px-5 py-4 text-left transition-colors ${
                  isSelected ? "bg-white shadow-inner" : "hover:bg-white"
                }`}
                key={thread.thread_id}
                onClick={() => setSelectedThreadId(thread.thread_id)}
                type="button"
              >
                <div className="relative">
                  <MemberAvatar
                    name={primaryId ? displayMember(primaryId) : "LinkedIn Member"}
                    profile={primaryId ? profiles[primaryId] : null}
                    size="md"
                  />
                  {isSelected && (
                    <div className="absolute -left-5 top-0 h-12 w-1.5 rounded-r bg-linkedin-blue" />
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <p
                      className={`truncate text-sm font-bold ${
                        isSelected ? "text-linkedin-blue" : "text-linkedin-text"
                      }`}
                    >
                      {participantIds.length > 0
                        ? participantIds.map(displayMember).join(", ")
                        : "Self (Saved)"}
                    </p>
                    <span className="shrink-0 text-[10px] font-semibold uppercase text-linkedin-muted">
                      {thread.thread_id.slice(0, 5)}
                    </span>
                  </div>
                  <p className="truncate text-xs font-semibold text-linkedin-muted">
                    {thread.participant_ids.length} participants
                  </p>
                </div>
              </button>
            );
          })}
          {threads.length === 0 ? (
            <div className="p-10 text-center">
              <EmptyState>No conversations yet.</EmptyState>
            </div>
          ) : null}
        </div>
      </aside>

      {/* ── Chat Window ────────────────────────────────────────────────────── */}
      <main className="flex flex-1 flex-col bg-[#f0f2f5]">
        {(selectedThreadId || receiverId) ? (
          (() => {
            const currentThread = threads.find((t) => t.thread_id === selectedThreadId);
            const partnerId = selectedThreadId
              ? currentThread?.participant_ids.find((id) => id !== session?.id)
              : receiverId;
            const partnerProfile = partnerId ? profiles[partnerId] : null;

            return (
              <>
                {/* Chat Header */}
                <header className="flex items-center justify-between border-b border-linkedin-border bg-white px-5 py-3 shadow-sm">
                  <div className="flex items-center gap-3">
                    <MemberAvatar
                      name={partnerId ? displayMember(partnerId) : "Chat"}
                      profile={partnerProfile}
                      size="sm"
                    />
                    <div>
                      <h3 className="text-sm font-bold text-linkedin-text">
                        {partnerId ? displayMember(partnerId) : (selectedThreadId ? "Saved Messages" : "New Conversation")}
                      </h3>
                    </div>
                  </div>
                </header>

                {/* Messages Area */}
                <div className="flex-1 overflow-y-auto bg-[url('https://www.transparenttextures.com/patterns/cubes.png')] p-6">
                  <div className="mx-auto flex max-w-4xl flex-col gap-4">
                    {messages.map((item) => {
                      const isMine = item.sender_id === session?.id;
                      return (
                        <div
                          className={`flex ${isMine ? "justify-end" : "justify-start"}`}
                          key={item.message_id}
                        >
                          <div
                            className={`relative max-w-[85%] rounded-2xl px-4 py-2.5 shadow-sm ${
                              isMine
                                ? "rounded-tr-none bg-linkedin-blue text-white"
                                : "rounded-tl-none bg-white text-linkedin-text"
                            }`}
                          >
                            {!isMine && (
                              <p className="mb-0.5 text-[10px] font-bold text-linkedin-blue">
                                {displayMember(item.sender_id)}
                              </p>
                            )}
                            <p className="text-sm leading-relaxed">{item.text}</p>
                            <div className="mt-1 flex items-center justify-end gap-1 opacity-70">
                              <p className={`text-[10px] font-bold ${isMine ? "text-white" : "text-linkedin-muted"}`}>
                                {formatDate(item.timestamp)}
                              </p>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                    {messages.length === 0 && (
                      <div className="mx-auto mt-20 rounded-lg bg-white/80 px-4 py-2 text-xs font-bold text-linkedin-muted shadow-sm">
                        No messages yet. Say hello!
                      </div>
                    )}
                  </div>
                </div>

                {/* Input Bar */}
                <footer className="border-t border-linkedin-border bg-neutral-50 px-5 py-4">
                  <Feedback message={message} />
                  <Feedback message={error} tone="error" />
                  <form className="mx-auto flex max-w-4xl items-center gap-3" onSubmit={submit}>
                    <div className="flex-1">
                      <input
                        className="linkedin-input min-h-[48px] w-full rounded-full border-none px-6 shadow-sm focus:ring-2 focus:ring-linkedin-blue/20"
                        onChange={(e) => setText(e.target.value)}
                        placeholder="Type a message..."
                        required
                        value={text}
                      />
                    </div>
                    <button
                      className="flex h-12 w-12 items-center justify-center rounded-full bg-linkedin-blue text-white shadow-lg transition-transform hover:scale-105 active:scale-95 disabled:opacity-50"
                      disabled={busy || !text.trim()}
                      type="submit"
                    >
                      {busy ? (
                        <Loader2 className="h-5 w-5 animate-spin" />
                      ) : (
                        <Send className="h-5 w-5" />
                      )}
                    </button>
                  </form>
                </footer>
              </>
            );
          })()
        ) : (
          <div className="flex flex-1 flex-col items-center justify-center bg-[#f0f2f5] p-10 text-center">
            <div className="mb-6 rounded-full bg-white p-8 shadow-xl">
              <Mail className="h-16 w-16 text-linkedin-blue opacity-20" />
            </div>
            <h2 className="text-2xl font-bold text-linkedin-text">Your Messages</h2>
            <p className="mt-2 max-w-md text-sm font-medium text-linkedin-muted">
              Select a conversation from the sidebar or search for someone to start a new chat.
            </p>
          </div>
        )}
      </main>
    </div>
  );
}
