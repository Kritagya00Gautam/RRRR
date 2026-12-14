import { createContext, useContext, useEffect, useState } from "react";
import { api } from "../api/client.js";

const AuthContext = createContext(null);
const KEY = "bish.user";

function readUser() {
  try {
    return JSON.parse(sessionStorage.getItem(KEY));
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(readUser);

  useEffect(() => {
    const onExpired = () => {
      try {
        sessionStorage.removeItem(KEY);
        sessionStorage.removeItem("bish.token");
      } catch {
        /* ignore */
      }
      setUser(null);
    };
    window.addEventListener("bish:unauthorized", onExpired);
    return () => window.removeEventListener("bish:unauthorized", onExpired);
  }, []);

  const save = ({ token, user: u }) => {
    try {
      sessionStorage.setItem(KEY, JSON.stringify(u));
      sessionStorage.setItem("bish.token", token);
    } catch {
      /* storage unavailable: session lasts until reload */
    }
    setUser(u);
  };

  const value = {
    user,
    async signIn(email, password) {
      save(await api.login(email, password));
    },
    async signUp(name, email, password) {
      save(await api.signup(name, email, password));
    },
    signOut() {
      try {
        sessionStorage.removeItem(KEY);
        sessionStorage.removeItem("bish.token");
      } catch {
        /* ignore */
      }
      setUser(null);
    },
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);
