import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api, setApiSessionMemberId, setApiUnauthorizedHandler } from "../services/api";
import type { MemberProfile, Role, Session } from "../types/platform";
import { displayNameFromEmail, memberDisplayName } from "../utils/formatting";

const SESSION_KEY = "linkedin-distributed-session";

interface AuthContextValue {
  session: Session | null;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<Session>;
  signup: (payload: {
    firstName: string;
    lastName: string;
    email: string;
    password: string;
    location: string;
    headline: string;
  }) => Promise<Session>;
  recruiterLogin: (email: string, password: string) => Promise<Session>;
  recruiterSignup: (payload: {
    firstName: string;
    lastName: string;
    email: string;
    password: string;
    companyName: string;
  }) => Promise<Session>;
  refreshMemberProfile: () => Promise<MemberProfile | null>;
  logout: () => void;
  hasRole: (role: Role) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readStoredSession(): Session | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

function persistSession(session: Session | null) {
  if (session) {
    localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } else {
    localStorage.removeItem(SESSION_KEY);
  }
}

function namePartsFromEmail(email: string): { firstName: string; lastName: string } {
  const displayName = displayNameFromEmail(email);
  const [firstName, ...rest] = displayName.split(" ").filter(Boolean);
  return {
    firstName: firstName || "LinkedIn",
    lastName: rest.join(" ") || "Member",
  };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(() => {
    const stored = readStoredSession();
    setApiSessionMemberId(stored?.role === "member" ? stored.id : null);
    return stored;
  });

  const commitSession = useCallback((next: Session | null) => {
    setApiSessionMemberId(next?.role === "member" ? next.id : null);
    persistSession(next);
    setSession(next);
  }, []);

  useEffect(() => {
    setApiUnauthorizedHandler(() => {
      commitSession(null);
    });
    return () => {
      setApiUnauthorizedHandler(null);
    };
  }, [commitSession]);

  const login = useCallback(
    async (email: string, password: string) => {
      const trimmedEmail = email.trim();
      const token = await api.memberLogin(trimmedEmail, password);
      const profile = await api.getMember(token.member_id, token.access_token);
      const next: Session = {
        role: "member",
        id: token.member_id,
        token: token.access_token,
        email: profile.email,
        displayName: memberDisplayName(profile),
        profile,
      };
      commitSession(next);
      return next;
    },
    [commitSession],
  );

  const signup = useCallback(
    async (payload: {
      firstName: string;
      lastName: string;
      email: string;
      password: string;
      location: string;
      headline: string;
    }) => {
      const trimmedEmail = payload.email.trim();
      await api.createMember({
        first_name: payload.firstName.trim(),
        last_name: payload.lastName.trim(),
        email: trimmedEmail,
        password: payload.password,
        location: payload.location.trim(),
        headline: payload.headline.trim(),
        skills: [],
      });
      return login(trimmedEmail, payload.password);
    },
    [login],
  );

  const recruiterLogin = useCallback(
    async (email: string, password: string) => {
      const trimmedEmail = email.trim();
      const token = await api.recruiterLogin(trimmedEmail, password);
      const next: Session = {
        role: "recruiter",
        id: token.recruiter_id,
        token: token.access_token,
        email: trimmedEmail,
        displayName: displayNameFromEmail(trimmedEmail),
      };
      commitSession(next);
      return next;
    },
    [commitSession],
  );

  const recruiterSignup = useCallback(
    async ({
      firstName,
      lastName,
      email,
      password,
      companyName,
    }: {
      firstName: string;
      lastName: string;
      email: string;
      password: string;
      companyName: string;
    }) => {
      const trimmedEmail = email.trim();
      const token = await api.createRecruiter({
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        email: trimmedEmail,
        password,
        company_name: companyName.trim(),
      });
      const next: Session = {
        role: "recruiter",
        id: token.recruiter_id,
        token: token.access_token,
        email: trimmedEmail,
        displayName: [firstName.trim(), lastName.trim()].filter(Boolean).join(" "),
      };
      commitSession(next);
      return next;
    },
    [commitSession],
  );

  const refreshMemberProfile = useCallback(async () => {
    if (!session || session.role !== "member") return null;
    const profile = await api.getMember(session.id, session.token);
    const next: Session = {
      ...session,
      email: profile.email,
      displayName: memberDisplayName(profile),
      profile,
    };
    commitSession(next);
    return profile;
  }, [commitSession, session]);

  useEffect(() => {
    setApiSessionMemberId(session?.role === "member" ? session.id : null);
    if (session?.role === "member" && !session.profile) {
      void refreshMemberProfile();
    }
  }, [refreshMemberProfile, session]);

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      isAuthenticated: Boolean(session),
      login,
      signup,
      recruiterLogin,
      recruiterSignup,
      refreshMemberProfile,
      logout: () => commitSession(null),
      hasRole: (role: Role) => session?.role === role,
    }),
    [
      commitSession,
      login,
      recruiterLogin,
      recruiterSignup,
      refreshMemberProfile,
      session,
      signup,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return context;
}
