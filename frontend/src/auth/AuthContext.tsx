import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { fetchAuthProviders, fetchCurrentUser } from "../api/auth";
import { getStoredAccessToken, setStoredAccessToken } from "../api/client";
import { isApiError } from "../api/errors";
import type {
  AuthenticatedUserResponse,
  AuthProvidersStatusResponse,
} from "../types/contracts";

export interface AuthContextValue {
  loading: boolean;
  sessionAuthenticated: boolean;
  providersStatus: AuthProvidersStatusResponse | null;
  user: AuthenticatedUserResponse | null;
  authError: unknown;
  refreshAuth: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [sessionAuthenticated, setSessionAuthenticated] = useState(false);
  const [providersStatus, setProvidersStatus] =
    useState<AuthProvidersStatusResponse | null>(null);
  const [user, setUser] = useState<AuthenticatedUserResponse | null>(null);
  const [authError, setAuthError] = useState<unknown>(null);

  const refreshAuth = useCallback(async () => {
    setLoading(true);
    setAuthError(null);
    try {
      const status = await fetchAuthProviders();
      setProvidersStatus(status);
      if (status.session_authenticated) {
        try {
          const profile = await fetchCurrentUser();
          setUser(profile);
          setSessionAuthenticated(true);
        } catch (profileErr) {
          if (
            isApiError(profileErr) &&
            (profileErr.statusCode === 401 || profileErr.statusCode === 403)
          ) {
            if (getStoredAccessToken()) {
              setStoredAccessToken(null);
            }
            setUser(null);
            setSessionAuthenticated(false);
          } else {
            // /api/v1/auth/providers already validated session_authenticated: true
            setUser(null);
            setSessionAuthenticated(true);
          }
        }
      } else {
        if (getStoredAccessToken()) {
          setStoredAccessToken(null);
        }
        setUser(null);
        setSessionAuthenticated(false);
      }
    } catch (err) {
      setProvidersStatus(null);
      setUser(null);
      setSessionAuthenticated(false);
      setAuthError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshAuth();
    const onAuthChanged = () => {
      void refreshAuth();
    };
    window.addEventListener("codesentinel:auth-changed", onAuthChanged);
    return () => window.removeEventListener("codesentinel:auth-changed", onAuthChanged);
  }, [refreshAuth]);

  return (
    <AuthContext.Provider
      value={{
        loading,
        sessionAuthenticated,
        providersStatus,
        user,
        authError,
        refreshAuth,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useOptionalAuth(): AuthContextValue | null {
  return useContext(AuthContext);
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
