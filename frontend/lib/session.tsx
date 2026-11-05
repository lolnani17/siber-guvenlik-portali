"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { User } from "oidc-client-ts";
import { userManager } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import { me, type Profile } from "@/lib/courses";

type Session = {
  /** undefined while the stored session is being read, null when signed out. */
  user: User | null | undefined;
  profile: Profile | null;
  token: () => string;
  signIn: () => void;
  signOut: () => void;
  /** Call with any API error: a 401 ends the local session so the sign-in screen shows. */
  handleAuthError: (error: unknown) => void;
};

const SessionContext = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [profile, setProfile] = useState<Profile | null>(null);
  const userRef = useRef<User | null>(null);

  useEffect(() => {
    userRef.current = user ?? null;
  }, [user]);

  useEffect(() => {
    const manager = userManager();
    manager
      .getUser()
      .then((u) => setUser(u && !u.expired ? u : null))
      .catch(() => setUser(null));
    // Silent renew swaps in a fresh access token every few minutes.
    manager.events.addUserLoaded(setUser);
    return () => manager.events.removeUserLoaded(setUser);
  }, []);

  const signedIn = !!user;
  useEffect(() => {
    if (!signedIn) return;
    me(userRef.current?.access_token ?? "")
      .then(setProfile)
      .catch((error) => {
        if (error instanceof ApiError && error.status === 401) setUser(null);
      });
  }, [signedIn]);

  const token = useCallback(() => userRef.current?.access_token ?? "", []);
  const signIn = useCallback(() => void userManager().signinRedirect(), []);
  const signOut = useCallback(() => {
    void userManager().signoutRedirect({ id_token_hint: userRef.current?.id_token });
  }, []);
  const handleAuthError = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, profile, token, signIn, signOut, handleAuthError }),
    [user, profile, token, signIn, signOut, handleAuthError],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession must be used inside SessionProvider");
  return session;
}
