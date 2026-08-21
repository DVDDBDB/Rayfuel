import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import "@/App.css";
import { AuthProvider } from "@/context/AuthContext";
import { ThemeProvider } from "@/context/ThemeContext";
import { EntitlementsProvider } from "@/context/EntitlementsContext";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import Layout from "@/components/Layout";
import Login from "@/pages/Login";
import Register from "@/pages/Register";
import Signup from "@/pages/Signup";
import InviteAccept from "@/pages/InviteAccept";
import LegalPage from "@/pages/LegalPage";
import SuperAdmin from "@/pages/SuperAdmin";
import Dashboard from "@/pages/Dashboard";
import Vehicles from "@/pages/Vehicles";
import Refuels from "@/pages/Refuels";
import NewRefuel from "@/pages/NewRefuel";
import NewCharging from "@/pages/NewCharging";
import AddHub from "@/pages/AddHub";
import Insights from "@/pages/Insights";
import Reports from "@/pages/Reports";
import VehicleDetail from "@/pages/VehicleDetail";
import Settings from "@/pages/Settings";
import ForgotPassword from "@/pages/ForgotPassword";
import Service from "@/pages/Service";
import FleetDocuments from "@/pages/FleetDocuments";
import { Toaster } from "@/components/ui/sonner";

function ProtectedShell({ children, adminOnly }) {
  return (
    <ProtectedRoute adminOnly={adminOnly}>
      <Layout>{children}</Layout>
    </ProtectedRoute>
  );
}

function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <EntitlementsProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<Login />} />
              <Route path="/register" element={<Register />} />
              <Route path="/signup" element={<Signup />} />
              <Route path="/invite/:token" element={<InviteAccept />} />
              <Route path="/legal/:slug" element={<LegalPage />} />
              <Route path="/admin" element={<SuperAdmin />} />
              <Route path="/forgot" element={<ForgotPassword />} />

              {/* Primary 5-tab navigation */}
              <Route path="/" element={<ProtectedShell><Dashboard /></ProtectedShell>} />
              <Route path="/garage" element={<ProtectedShell><Vehicles /></ProtectedShell>} />
              <Route path="/add" element={<ProtectedShell><AddHub /></ProtectedShell>} />
              <Route path="/insights" element={<ProtectedShell><Insights /></ProtectedShell>} />
              <Route path="/profile" element={<ProtectedShell><Settings /></ProtectedShell>} />

              {/* Sub-flows */}
              <Route path="/new" element={<ProtectedShell><NewRefuel /></ProtectedShell>} />
              <Route path="/new/charging" element={<ProtectedShell><NewCharging /></ProtectedShell>} />
              <Route path="/refuels" element={<ProtectedShell><Refuels /></ProtectedShell>} />
              <Route path="/reports" element={<ProtectedShell><Reports /></ProtectedShell>} />
              <Route path="/service" element={<ProtectedShell><Service /></ProtectedShell>} />
              <Route path="/documents" element={<ProtectedShell><FleetDocuments /></ProtectedShell>} />

              {/* Vehicle detail (accessible from Garage) */}
              <Route path="/vehicles/:id" element={<ProtectedShell><VehicleDetail /></ProtectedShell>} />

              {/* Legacy aliases (redirect to new nav) */}
              <Route path="/vehicles" element={<Navigate to="/garage" replace />} />
              <Route path="/settings" element={<Navigate to="/profile" replace />} />
            </Routes>
          </BrowserRouter>
          <Toaster
            position="top-right"
            theme="dark"
            toastOptions={{
              style: {
                background: "var(--bg-surface, #121212)",
                color: "var(--text-primary, #F5F5F5)",
                border: "1px solid var(--border-line, #262626)",
                borderRadius: 0,
                fontFamily: "'Manrope', sans-serif",
              },
            }}
          />
        </EntitlementsProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
