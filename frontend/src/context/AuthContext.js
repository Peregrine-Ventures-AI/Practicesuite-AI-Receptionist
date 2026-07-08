import { createContext, useContext, useEffect, useState } from "react";
import api from "../lib/api";

const AuthContext = createContext(null);

// user: undefined = checking, null = not authenticated, object = authenticated
export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined);

  useEffect(() => {
    const token = localStorage.getItem("ps_token");
    if (!token) {
      setUser(null);
      return;
    }
    api
      .get("/auth/me")
      .then((res) => setUser(res.data))
      .catch(() => {
        localStorage.removeItem("ps_token");
        setUser(null);
      });
  }, []);

  const login = async (email, password) => {
    const { data } = await api.post("/auth/login", { email, password });
    localStorage.setItem("ps_token", data.token);
    setUser(data.user);
    return data.user;
  };

  const logout = async () => {
    try {
      await api.post("/auth/logout");
    } catch (e) {
      // stateless JWT — ignore
    }
    localStorage.removeItem("ps_token");
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);

export const MANAGER_ROLES = ["super_admin", "practice_admin", "reception_manager"];
export const ADMIN_ROLES = ["super_admin", "practice_admin"];

export const ROLE_LABELS = {
  super_admin: "Super Admin",
  practice_admin: "Practice Admin",
  reception_manager: "Reception Manager",
  accountant: "Accountant",
  staff: "Staff",
};
