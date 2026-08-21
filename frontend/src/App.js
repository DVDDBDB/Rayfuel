import { BrowserRouter, Routes, Route } from "react-router-dom";
import "@/App.css";
import { AuthProvider } from "@/context/AuthContext";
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
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/signup" element={<Signup />} />
          <Route path="/invite/:token" element={<InviteAccept />} />
          <Route path="/legal/:slug" element={<LegalPage />} />
          <Route path="/admin" element={<SuperAdmin />} />
          <Route path="/forgot" element={<ForgotPassword />} />
          <Route path="/settings" element={<ProtectedShell><Settings /></ProtectedShell>} />
          <Route path="/" element={<ProtectedShell><Dashboard /></ProtectedShell>} />
          <Route path="/refuels" element={<ProtectedShell><Refuels /></ProtectedShell>} />
          <Route path="/new" element={<ProtectedShell><NewRefuel /></ProtectedShell>} />
          <Route path="/reports" element={<ProtectedShell><Reports /></ProtectedShell>} />
          <Route path="/service" element={<ProtectedShell><Service /></ProtectedShell>} />
          <Route path="/vehicles" element={<ProtectedShell adminOnly><Vehicles /></ProtectedShell>} />
          <Route path="/vehicles/:id" element={<ProtectedShell><VehicleDetail /></ProtectedShell>} />
          <Route path="/documents" element={<ProtectedShell><FleetDocuments /></ProtectedShell>} />
        </Routes>
      </BrowserRouter>
      <Toaster
        position="top-right"
        theme="dark"
        toastOptions={{
          style: {
            background: "#121212",
            color: "#F5F5F5",
            border: "1px solid #262626",
            borderRadius: 0,
            fontFamily: "'Manrope', sans-serif",
          },
        }}
      />
    </AuthProvider>
  );
}

export default App;
