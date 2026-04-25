import { FormEvent, useCallback, useEffect, useState } from "react";
import { Loader2, Mail, Send } from "lucide-react";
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
      const result = await api.messageThreads(session.id);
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
        const result = await api.threadMessages(session.id, threadId);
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
    if (selectedThreadId) void loadMessages(selectedThreadId);
  }, [loadMessages, selectedThreadId]);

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
      const sent = await api.sendMessage(session.id, trimmedReceiverId, text.trim());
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
    <div className="grid grid-cols-[330px_minmax(0,1fr)] gap-6 max-lg:grid-cols-1">
      <aside className="linkedin-card self-start p-5">
        <div className="mb-4 flex items-center justify-between">
          <h1 className="text-2xl font-bold text-linkedin-text">Messaging</h1>
          <Mail className="h-6 w-6 text-linkedin-blue" />
        </div>
        <div className="grid gap-2">
          {threads.map((thread) => (
            (() => {
              const participantIds = thread.participant_ids.filter(
                (memberId) => memberId !== session?.id,
              );
              const primaryId = participantIds[0] ?? thread.participant_ids[0];
              return (
                <button
                  className={`flex items-center gap-3 rounded-lg border p-3 text-left transition ${
                    selectedThreadId === thread.thread_id
                      ? "border-linkedin-blue bg-linkedin-blue-light"
                      : "border-linkedin-border bg-white hover:border-linkedin-blue"
                  }`}
                  key={thread.thread_id}
                  onClick={() => {
                    setSelectedThreadId(thread.thread_id);
                    setReceiverId(otherParticipantId(thread));
                  }}
                  type="button"
                >
                  <MemberAvatar
                    name={primaryId ? displayMember(primaryId) : "LinkedIn Member"}
                    profile={primaryId ? profiles[primaryId] : null}
                    size="sm"
                  />
                  <div className="min-w-0">
                    <p className="truncate font-bold text-linkedin-text">
                      {participantIds.length > 0
                        ? participantIds.map(displayMember).join(", ")
                        : "Saved thread"}
                    </p>
                    <p className="truncate text-sm font-semibold text-linkedin-muted">
                      {thread.participant_ids.length} participants
                    </p>
                  </div>
                </button>
              );
            })()
          ))}
          {threads.length === 0 ? <EmptyState>No message threads yet.</EmptyState> : null}
        </div>
      </aside>

      <section className="grid gap-5">
        <Feedback message={message} />
        <Feedback message={error} tone="error" />

        <section className="linkedin-card grid min-h-[420px] content-between p-5">
          <div className="grid gap-3">
            {messages.map((item) => {
              const mine = item.sender_id === session?.id;
              const sender = profiles[item.sender_id];
              return (
                <div
                  className={`flex items-end gap-2 ${mine ? "flex-row-reverse" : "justify-start"}`}
                  key={item.message_id}
                >
                  <MemberAvatar
                    name={displayMember(item.sender_id)}
                    profile={sender}
                    size="sm"
                  />
                  <div
                    className={`max-w-[72%] rounded-lg px-4 py-3 ${
                      mine
                        ? "bg-linkedin-blue text-white"
                        : "border border-linkedin-border bg-white text-linkedin-text"
                    }`}
                  >
                    <p
                      className={`mb-1 text-xs font-bold ${
                        mine ? "text-white/85" : "text-linkedin-muted"
                      }`}
                    >
                      {displayMember(item.sender_id)}
                    </p>
                    <p className="text-sm">{item.text}</p>
                    <p
                      className={`mt-2 text-xs font-semibold ${
                        mine ? "text-white/80" : "text-linkedin-muted"
                      }`}
                    >
                      {formatDate(item.timestamp)}
                    </p>
                  </div>
                </div>
              );
            })}
            {messages.length === 0 ? <EmptyState>Select or start a thread.</EmptyState> : null}
          </div>
        </section>

        <form className="linkedin-card grid gap-4 p-5" onSubmit={submit}>
          <div className="grid grid-cols-[minmax(0,0.45fr)_minmax(0,1fr)_auto] gap-3 max-lg:grid-cols-1">
            <label className="linkedin-label">
              Receiver member ID
              <input
                className="linkedin-input"
                onChange={(event) => setReceiverId(event.currentTarget.value)}
                required
                value={receiverId}
              />
            </label>
            <label className="linkedin-label">
              Message
              <input
                className="linkedin-input"
                onChange={(event) => setText(event.currentTarget.value)}
                required
                value={text}
              />
            </label>
            <button className="linkedin-primary self-end" disabled={busy} type="submit">
              {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : <Send className="h-5 w-5" />}
              Send
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
