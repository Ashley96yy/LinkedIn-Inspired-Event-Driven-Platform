import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Search, UserCheck, UserMinus, UserPlus, Users } from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { Feedback } from "../components/Feedback";
import { MemberAvatar } from "../components/MemberAvatar";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../services/api";
import type { Connection, ConnectionRequest, MemberProfile } from "../types/platform";
import { formatDate, memberDisplayName, shortId } from "../utils/formatting";

function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export function NetworkPage() {
  const { session } = useAuth();
  const [requests, setRequests] = useState<ConnectionRequest[]>([]);
  const [connections, setConnections] = useState<Connection[]>([]);
  const [searchResults, setSearchResults] = useState<MemberProfile[]>([]);
  const [suggestedPeople, setSuggestedPeople] = useState<MemberProfile[]>([]);
  const [keyword, setKeyword] = useState("");
  const [memberProfiles, setMemberProfiles] = useState<Record<string, MemberProfile>>({});
  const [connecting, setConnecting] = useState<Record<string, boolean>>({});
  const [sentIds, setSentIds] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [searchBusy, setSearchBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadRequests = useCallback(async () => {
    if (!session) return;
    try {
      const [reqs, conns] = await Promise.all([
        api.connectionRequests(session.id, session.token),
        api.listConnections(session.id, session.token),
      ]);
      setRequests(reqs);
      setConnections(conns);
    } catch (err) {
      setError(describeError(err));
    }
  }, [session]);

  const resolveProfiles = useCallback(
    async (ids: string[]) => {
      if (!session) return;
      const missing = Array.from(new Set(ids)).filter((id) => id && !memberProfiles[id]);
      if (missing.length === 0) return;
      const loaded = await Promise.allSettled(
        missing.map((id) => api.getMember(id, session.token)),
      );
      const next: Record<string, MemberProfile> = {};
      loaded.forEach((result) => {
        if (result.status === "fulfilled") next[result.value.member_id] = result.value;
      });
      setMemberProfiles((prev) => ({ ...prev, ...next }));
    },
    [session, memberProfiles],
  );

  const displayMember = useCallback(
    (memberId: string) =>
      memberProfiles[memberId] ? memberDisplayName(memberProfiles[memberId]) : shortId(memberId),
    [memberProfiles],
  );

  const connectedIds = useMemo(
    () =>
      new Set(
        connections.map((conn) =>
          conn.member_a_id === session?.id ? conn.member_b_id : conn.member_a_id,
        ),
      ),
    [connections, session?.id],
  );

  useEffect(() => {
    void loadRequests();
  }, [loadRequests]);

  useEffect(() => {
    const ids = [
      ...requests.map((r) => r.requester_id),
      ...requests.map((r) => r.receiver_id),
      ...connections.flatMap((c) => [c.member_a_id, c.member_b_id]),
    ];
    void resolveProfiles(ids);
  // resolveProfiles intentionally omitted to avoid re-resolving on every profile load
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requests, connections]);

  useEffect(() => {
    if (!session) return;
    let cancelled = false;
    api
      .searchMembers({ limit: 30, offset: 0 }, session.token)
      .then((results) => {
        if (cancelled) return;
        const pendingTargets = new Set(
          requests
            .filter((r) => r.status === "pending")
            .map((r) => (r.requester_id === session.id ? r.receiver_id : r.requester_id)),
        );
        setSuggestedPeople(
          results.filter(
            (member) =>
              member.member_id !== session.id &&
              !connectedIds.has(member.member_id) &&
              !pendingTargets.has(member.member_id),
          ),
        );
      })
      .catch(() => {
        if (!cancelled) setSuggestedPeople([]);
      });
    return () => {
      cancelled = true;
    };
  }, [session, requests, connectedIds]);

  const respond = async (requestId: string, status: "accepted" | "rejected") => {
    if (!session) return;
    setBusy(true);
    setMessage(null);
    setError(null);
    try {
      await api.updateConnectionRequest(session.id, requestId, status, session.token);
      await loadRequests();
      setMessage(status === "accepted" ? "Connection request accepted." : "Connection request ignored.");
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  };

  const search = async (e: FormEvent) => {
    e.preventDefault();
    if (!session) return;
    setSearchBusy(true);
    setError(null);
    try {
      const trimmedKeyword = keyword.trim();
      const results = await api.searchMembers(
        { keyword: keyword.trim(), limit: 10 },
        session.token,
      );
      const scoped = results.filter(
        (m) =>
          m.member_id !== session.id &&
          !connectedIds.has(m.member_id) &&
          !sentIds.has(m.member_id),
      );
      if (scoped.length > 0 || !trimmedKeyword) {
        setSearchResults(scoped);
        return;
      }

      // Fallback: backend keyword search may miss name matches on some datasets.
      const fallbackPool = await api.searchMembers({ limit: 80, offset: 0 }, session.token);
      const lower = trimmedKeyword.toLowerCase();
      const fallback = fallbackPool.filter((member) => {
        if (member.member_id === session.id) return false;
        if (connectedIds.has(member.member_id) || sentIds.has(member.member_id)) return false;
        const fullName = `${member.first_name ?? ""} ${member.last_name ?? ""}`
          .trim()
          .toLowerCase();
        return (
          fullName.includes(lower) ||
          (member.headline ?? "").toLowerCase().includes(lower) ||
          (member.location ?? "").toLowerCase().includes(lower)
        );
      });
      setSearchResults(fallback.slice(0, 10));
    } catch (err) {
      setError(describeError(err));
    } finally {
      setSearchBusy(false);
    }
  };

  const connect = async (memberId: string) => {
    if (!session) return;
    setMessage(null);
    setError(null);
    setConnecting((prev) => ({ ...prev, [memberId]: true }));
    try {
      await api.createConnectionRequest(session.id, memberId, session.token);
      await loadRequests();
      setSentIds((prev) => new Set([...prev, memberId]));
      setSearchResults((current) => current.filter((member) => member.member_id !== memberId));
      setSuggestedPeople((current) => current.filter((member) => member.member_id !== memberId));
      setMessage("Connection request sent.");
    } catch (err) {
      setError(describeError(err));
    } finally {
      setConnecting((prev) => {
        const next = { ...prev };
        delete next[memberId];
        return next;
      });
    }
  };

  const incomingRequests = requests.filter(
    (r) => r.status === "pending" && r.receiver_id === session?.id,
  );
  const outgoingRequests = requests.filter(
    (r) => r.status === "pending" && r.requester_id === session?.id,
  );

  return (
    <div className="mx-auto grid max-w-3xl gap-5">
      <section className="linkedin-card p-5">
        <div className="flex items-center justify-between gap-3">
          <div>
            <p className="text-xs font-bold uppercase text-linkedin-blue">Member</p>
            <h1 className="text-2xl font-bold text-linkedin-text">My Network</h1>
          </div>
          <Users className="h-7 w-7 text-linkedin-blue" />
        </div>
      </section>

      <Feedback message={message} />
      <Feedback message={error} tone="error" />

      {/* Pending invitations */}
      <section className="linkedin-card p-5">
        <h2 className="mb-4 text-lg font-bold text-linkedin-text">
          Pending invitations
          {incomingRequests.length > 0 ? (
            <span className="ml-2 rounded-full bg-linkedin-blue px-2.5 py-0.5 text-xs font-bold text-white">
              {incomingRequests.length}
            </span>
          ) : null}
        </h2>
        {incomingRequests.length === 0 ? (
          <EmptyState>No pending invitations.</EmptyState>
        ) : (
          <div className="grid gap-3">
            {incomingRequests.map((req) => (
              <div
                className="flex items-center justify-between gap-4 rounded-lg border border-linkedin-border p-4"
                key={req.request_id}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <MemberAvatar
                    name={displayMember(req.requester_id)}
                    profile={memberProfiles[req.requester_id]}
                    size="sm"
                  />
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-linkedin-text">
                      {displayMember(req.requester_id)}
                    </p>
                    {req.message ? (
                      <p className="mt-1 text-xs italic text-linkedin-muted">
                        "{req.message}"
                      </p>
                    ) : null}
                    <p className="mt-1 text-xs text-linkedin-muted">
                      Received {formatDate(req.created_at)}
                    </p>
                  </div>
                </div>
                <div className="flex shrink-0 gap-2">
                  <button
                    className="linkedin-primary min-h-9 px-3 text-xs"
                    disabled={busy}
                    onClick={() => void respond(req.request_id, "accepted")}
                    type="button"
                  >
                    <UserCheck className="h-4 w-4" />
                    Accept
                  </button>
                  <button
                    className="linkedin-ghost min-h-9 px-3 text-xs"
                    disabled={busy}
                    onClick={() => void respond(req.request_id, "rejected")}
                    type="button"
                  >
                    <UserMinus className="h-4 w-4" />
                    Ignore
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="linkedin-card p-5">
        <h2 className="mb-4 text-lg font-bold text-linkedin-text">
          Sent invitations
          {outgoingRequests.length > 0 ? (
            <span className="ml-2 text-sm font-semibold text-linkedin-muted">
              {outgoingRequests.length}
            </span>
          ) : null}
        </h2>
        {outgoingRequests.length === 0 ? (
          <EmptyState>No sent invitations.</EmptyState>
        ) : (
          <div className="grid gap-3">
            {outgoingRequests.map((req) => (
              <div
                className="flex items-center justify-between gap-4 rounded-lg border border-linkedin-border p-4"
                key={req.request_id}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <MemberAvatar
                    name={displayMember(req.receiver_id)}
                    profile={memberProfiles[req.receiver_id]}
                    size="sm"
                  />
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-linkedin-text">
                      {displayMember(req.receiver_id)}
                    </p>
                    {req.message ? (
                      <p className="mt-1 text-xs italic text-linkedin-muted">
                        "{req.message}"
                      </p>
                    ) : null}
                    <p className="mt-1 text-xs text-linkedin-muted">
                      Sent {formatDate(req.created_at)}
                    </p>
                  </div>
                </div>
                <span className="rounded-full bg-neutral-100 px-3 py-1 text-xs font-semibold text-linkedin-muted">
                  Pending
                </span>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Accepted connections */}
      <section className="linkedin-card p-5">
        <h2 className="mb-4 text-lg font-bold text-linkedin-text">
          My connections
          {connections.length > 0 ? (
            <span className="ml-2 text-sm font-semibold text-linkedin-muted">
              {connections.length}
            </span>
          ) : null}
        </h2>
        {connections.length === 0 ? (
          <EmptyState>No connections yet.</EmptyState>
        ) : (
          <div className="grid gap-2">
            {connections.map((conn) => {
              const otherId =
                conn.member_a_id === session?.id ? conn.member_b_id : conn.member_a_id;
              return (
                <div
                  className="flex items-center justify-between gap-3 rounded-lg border border-linkedin-border px-4 py-3"
                  key={conn.connection_id}
                >
                  <div className="flex items-center gap-3">
                    <MemberAvatar
                      name={displayMember(otherId)}
                      profile={memberProfiles[otherId]}
                      size="sm"
                    />
                    <p className="text-sm font-semibold text-linkedin-text">{displayMember(otherId)}</p>
                  </div>
                  <p className="text-xs text-linkedin-muted">
                    Connected {formatDate(conn.created_at)}
                  </p>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <section className="linkedin-card p-5">
        <h2 className="mb-4 text-lg font-bold text-linkedin-text">People you may know</h2>
        {suggestedPeople.length === 0 ? (
          <EmptyState>No member suggestions available right now.</EmptyState>
        ) : (
          <div className="grid gap-3">
            {suggestedPeople.slice(0, 8).map((member) => (
              <div
                className="flex items-center gap-3 rounded-lg border border-linkedin-border p-3"
                key={member.member_id}
              >
                <MemberAvatar
                  name={memberDisplayName(member)}
                  profile={member}
                  size="md"
                />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-linkedin-text">
                    {memberDisplayName(member)}
                  </p>
                  {member.headline ? (
                    <p className="line-clamp-1 text-xs text-linkedin-muted">{member.headline}</p>
                  ) : (
                    <p className="line-clamp-1 text-xs text-linkedin-muted">
                      {member.location ?? "LinkedIn member"}
                    </p>
                  )}
                </div>
                <button
                  className="linkedin-secondary min-h-9 shrink-0 px-3 text-xs"
                  disabled={connecting[member.member_id] || sentIds.has(member.member_id)}
                  onClick={() => void connect(member.member_id)}
                  type="button"
                >
                  {connecting[member.member_id] ? (
                    <>
                      <UserCheck className="h-4 w-4" />
                      Sending…
                    </>
                  ) : sentIds.has(member.member_id) ? (
                    <>
                      <UserCheck className="h-4 w-4" />
                      Pending
                    </>
                  ) : (
                    <>
                      <UserPlus className="h-4 w-4" />
                      Connect
                    </>
                  )}
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Find people */}
      <section className="linkedin-card p-5">
        <h2 className="mb-4 text-lg font-bold text-linkedin-text">Find people</h2>
        <form className="flex gap-3" onSubmit={search}>
          <input
            className="linkedin-input flex-1"
            onChange={(e) => setKeyword(e.target.value)}
            placeholder="Search by name, skill, or keyword..."
            value={keyword}
          />
          <button
            className="linkedin-primary min-h-10 px-4"
            disabled={searchBusy}
            type="submit"
          >
            <Search className="h-4 w-4" />
            Search
          </button>
        </form>

        {searchBusy ? (
          <p className="mt-4 text-sm text-linkedin-muted">Searching...</p>
        ) : null}

        {searchResults.length > 0 ? (
          <div className="mt-4 grid gap-3">
            {searchResults.map((member) => (
              <div
                className="flex items-center gap-3 rounded-lg border border-linkedin-border p-3"
                key={member.member_id}
              >
                <MemberAvatar
                  name={memberDisplayName(member)}
                  profile={member}
                  size="md"
                />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-linkedin-text">
                    {memberDisplayName(member)}
                  </p>
                  {member.headline ? (
                    <p className="line-clamp-1 text-xs text-linkedin-muted">
                      {member.headline}
                    </p>
                  ) : null}
                  {(member.skills ?? []).length > 0 ? (
                    <div className="mt-1 flex flex-wrap gap-1">
                      {(member.skills ?? []).slice(0, 4).map((skill) => (
                        <span
                          className="rounded-full bg-neutral-100 px-2 py-0.5 text-xs text-linkedin-muted"
                          key={skill}
                        >
                          {skill}
                        </span>
                      ))}
                    </div>
                  ) : null}
                </div>
                <button
                  className="linkedin-secondary min-h-9 shrink-0 px-3 text-xs"
                  disabled={connecting[member.member_id] || sentIds.has(member.member_id)}
                  onClick={() => void connect(member.member_id)}
                  type="button"
                >
                  {connecting[member.member_id] ? (
                    <>
                      <UserCheck className="h-4 w-4" />
                      Sending…
                    </>
                  ) : sentIds.has(member.member_id) ? (
                    <>
                      <UserCheck className="h-4 w-4" />
                      Pending
                    </>
                  ) : (
                    <>
                      <UserPlus className="h-4 w-4" />
                      Connect
                    </>
                  )}
                </button>
              </div>
            ))}
          </div>
        ) : null}

        {!searchBusy && searchResults.length === 0 && keyword ? (
          <EmptyState>{`No members found for "${keyword}".`}</EmptyState>
        ) : null}
      </section>
    </div>
  );
}
