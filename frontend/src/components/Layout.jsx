import { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { Gauge, LogOut, Fuel, LayoutDashboard, ClipboardList, BarChart3, Car, Plus, Settings as SettingsIcon, Wrench, Menu, X } from "lucide-react";
import OfflineIndicator from "@/components/OfflineIndicator";
import NotificationsBell from "@/components/NotificationsBell";

const linkBase =
  "px-3 py-2 text-sm font-semibold tracking-tight transition-colors duration-200 flex items-center gap-2";
const linkClass = ({ isActive }) =>
  `${linkBase} ${isActive ? "text-white bg-[#1A1A1A] border-b-2 border-[#FF5A1F]" : "text-[#A3A3A3] hover:text-white hover:bg-[#141414]"}`;

const mobileLinkBase =
  "px-4 py-3 text-base font-semibold tracking-tight transition-colors duration-200 flex items-center gap-3 border-l-2";
const mobileLinkClass = ({ isActive }) =>
  `${mobileLinkBase} ${isActive ? "text-white bg-[#1A1A1A] border-[#FF5A1F]" : "text-[#A3A3A3] hover:text-white hover:bg-[#141414] border-transparent"}`;

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const isAdmin = user && user.role === "admin";
  const [mobileOpen, setMobileOpen] = useState(false);
  const closeMobile = () => setMobileOpen(false);

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-[#0A0A0A] text-white grain relative">
      <header className="sticky top-0 z-30 backdrop-blur-xl bg-[#0A0A0A]/80 border-b border-[#262626]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <NavLink to="/" className="flex items-center gap-3" data-testid="brand-home-link">
            <div className="w-9 h-9 bg-[#FF5A1F] flex items-center justify-center">
              <Fuel size={20} strokeWidth={2.5} className="text-black" />
            </div>
            <div className="flex flex-col leading-none">
              <span className="font-display text-lg font-black tracking-tighter">FUELTRACK</span>
              <span className="ft-overline text-[9px]">Command · Analyse · Optimise</span>
            </div>
          </NavLink>
          <nav className="hidden md:flex items-center gap-1">
            <NavLink to="/" end className={linkClass} data-testid="nav-dashboard">
              <LayoutDashboard size={16} /> Dashboard
            </NavLink>
            <NavLink to="/refuels" className={linkClass} data-testid="nav-refuels">
              <ClipboardList size={16} /> Refuels
            </NavLink>
            <NavLink to="/reports" className={linkClass} data-testid="nav-reports">
              <BarChart3 size={16} /> Reports
            </NavLink>
            <NavLink to="/service" className={linkClass} data-testid="nav-service">
              <Wrench size={16} /> Service
            </NavLink>
            {isAdmin && (
              <NavLink to="/vehicles" className={linkClass} data-testid="nav-vehicles">
                <Car size={16} /> Vehicles
              </NavLink>
            )}
            <NavLink to="/settings" className={linkClass} data-testid="nav-settings">
              <SettingsIcon size={16} /> Settings
            </NavLink>
          </nav>
          <div className="flex items-center gap-3">
            <OfflineIndicator />
            {user && user !== false && <NotificationsBell />}
            <NavLink
              to="/new"
              className="hidden sm:inline-flex items-center gap-2 bg-[#FF5A1F] text-black px-4 py-2 text-sm font-bold hover:bg-[#E04F1A] transition-colors duration-200"
              data-testid="cta-new-refuel"
            >
              <Plus size={16} /> New Refuel
            </NavLink>
            {user && user !== false && (
              <button
                onClick={handleLogout}
                className="hidden sm:inline-flex text-[#A3A3A3] hover:text-white text-sm items-center gap-2 px-3 py-2 hover:bg-[#141414] transition-colors duration-200"
                data-testid="logout-button"
              >
                <LogOut size={16} />
                <span className="hidden sm:inline">{user.name || user.email}</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => setMobileOpen((v) => !v)}
              className="md:hidden inline-flex items-center justify-center w-10 h-10 text-white hover:bg-[#141414] transition-colors"
              aria-label="Open menu"
              aria-expanded={mobileOpen}
              data-testid="mobile-menu-toggle"
            >
              {mobileOpen ? <X size={22} /> : <Menu size={22} />}
            </button>
          </div>
        </div>
        {mobileOpen && (
          <div
            className="md:hidden border-t border-[#262626] bg-[#0A0A0A]"
            data-testid="mobile-menu-panel"
          >
            <nav className="flex flex-col py-2">
              <NavLink to="/" end className={mobileLinkClass} onClick={closeMobile} data-testid="mobile-nav-dashboard">
                <LayoutDashboard size={18} /> Dashboard
              </NavLink>
              <NavLink to="/refuels" className={mobileLinkClass} onClick={closeMobile} data-testid="mobile-nav-refuels">
                <ClipboardList size={18} /> Refuels
              </NavLink>
              <NavLink to="/reports" className={mobileLinkClass} onClick={closeMobile} data-testid="mobile-nav-reports">
                <BarChart3 size={18} /> Reports
              </NavLink>
              <NavLink to="/service" className={mobileLinkClass} onClick={closeMobile} data-testid="mobile-nav-service">
                <Wrench size={18} /> Service
              </NavLink>
              {isAdmin && (
                <NavLink to="/vehicles" className={mobileLinkClass} onClick={closeMobile} data-testid="mobile-nav-vehicles">
                  <Car size={18} /> Vehicles
                </NavLink>
              )}
              <NavLink to="/settings" className={mobileLinkClass} onClick={closeMobile} data-testid="mobile-nav-settings">
                <SettingsIcon size={18} /> Settings
              </NavLink>
              <NavLink
                to="/new"
                onClick={closeMobile}
                className="mx-4 mt-2 mb-3 inline-flex items-center justify-center gap-2 bg-[#FF5A1F] text-black px-4 py-3 text-sm font-bold hover:bg-[#E04F1A] transition-colors duration-200"
                data-testid="mobile-cta-new-refuel"
              >
                <Plus size={18} /> New Refuel
              </NavLink>
              {user && user !== false && (
                <button
                  onClick={() => { closeMobile(); handleLogout(); }}
                  className="mx-4 mb-3 text-[#A3A3A3] hover:text-white text-sm inline-flex items-center justify-center gap-2 px-3 py-3 border border-[#262626] hover:bg-[#141414] transition-colors duration-200"
                  data-testid="mobile-logout-button"
                >
                  <LogOut size={16} /> Sign out ({user.name || user.email})
                </button>
              )}
            </nav>
          </div>
        )}
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 sm:py-12 relative z-10">
        {children}
      </main>

      <footer className="border-t border-[#262626] mt-16">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 flex items-center justify-between text-[#737373] text-xs">
          <span className="ft-overline">FUELTRACK · v0.1</span>
          <span className="font-mono flex items-center gap-2">
            <Gauge size={14} /> All values in INR (₹) & km/l
          </span>
        </div>
      </footer>
    </div>
  );
}
