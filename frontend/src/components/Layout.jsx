import { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import {
  Gauge,
  LogOut,
  Fuel,
  LayoutDashboard,
  ClipboardList,
  BarChart3,
  Car,
  Plus,
  Settings as SettingsIcon,
  Wrench,
  MoreHorizontal,
  X,
  FileCheck,
} from "lucide-react";
import OfflineIndicator from "@/components/OfflineIndicator";
import NotificationsBell from "@/components/NotificationsBell";

const linkBase =
  "px-3 py-2 text-sm font-semibold tracking-tight transition-colors duration-200 flex items-center gap-2";
const linkClass = ({ isActive }) =>
  `${linkBase} ${isActive ? "text-white bg-[#1A1A1A] border-b-2 border-[#FF5A1F]" : "text-[#A3A3A3] hover:text-white hover:bg-[#141414]"}`;

// Bottom tab (mobile) — icon on top, label below
const tabBase =
  "flex-1 flex flex-col items-center justify-center gap-1 py-2 text-[10px] font-semibold tracking-wide uppercase transition-colors duration-200";
const tabClass = ({ isActive }) =>
  `${tabBase} ${isActive ? "text-[#FF5A1F]" : "text-[#A3A3A3] hover:text-white"}`;

// "More" sheet row
const sheetRowBase =
  "flex items-center gap-3 px-5 py-4 text-base font-semibold tracking-tight border-l-2 transition-colors duration-200";
const sheetRowClass = ({ isActive }) =>
  `${sheetRowBase} ${isActive ? "text-white bg-[#1A1A1A] border-[#FF5A1F]" : "text-[#A3A3A3] hover:text-white hover:bg-[#141414] border-transparent"}`;

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const isAdmin = user && user.role === "admin";
  const [moreOpen, setMoreOpen] = useState(false);
  const closeMore = () => setMoreOpen(false);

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
          {/* Desktop nav (unchanged) */}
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
            <NavLink to="/documents" className={linkClass} data-testid="nav-documents">
              <FileCheck size={16} /> Docs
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
                className="hidden md:inline-flex text-[#A3A3A3] hover:text-white text-sm items-center gap-2 px-3 py-2 hover:bg-[#141414] transition-colors duration-200"
                data-testid="logout-button"
              >
                <LogOut size={16} />
                <span className="hidden md:inline">{user.name || user.email}</span>
              </button>
            )}
          </div>
        </div>
      </header>

      {/* Main content — extra bottom padding on mobile so the fixed tab bar never covers content */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 sm:py-12 relative z-10 pb-28 md:pb-12">
        {children}
      </main>

      {/* "More" bottom sheet — mobile only, above the tab bar */}
      {moreOpen && (
        <>
          <div
            className="md:hidden fixed inset-0 z-40 bg-black/60 backdrop-blur-sm"
            onClick={closeMore}
            data-testid="mobile-more-backdrop"
          />
          <div
            className="md:hidden fixed left-0 right-0 z-50 bg-[#0A0A0A] border-t border-[#262626] shadow-2xl"
            style={{ bottom: "calc(64px + env(safe-area-inset-bottom, 0px))" }}
            data-testid="mobile-more-sheet"
          >
            <div className="flex items-center justify-between px-5 py-3 border-b border-[#262626]">
              <span className="ft-overline text-xs">MORE</span>
              <button
                onClick={closeMore}
                className="text-[#A3A3A3] hover:text-white p-1"
                aria-label="Close"
                data-testid="mobile-more-close"
              >
                <X size={18} />
              </button>
            </div>
            <nav className="flex flex-col py-1">
              <NavLink to="/service" className={sheetRowClass} onClick={closeMore} data-testid="more-nav-service">
                <Wrench size={18} /> Service & Repair
              </NavLink>
              <NavLink to="/documents" className={sheetRowClass} onClick={closeMore} data-testid="more-nav-documents">
                <FileCheck size={18} /> Fleet Documents
              </NavLink>
              {isAdmin && (
                <NavLink to="/vehicles" className={sheetRowClass} onClick={closeMore} data-testid="more-nav-vehicles">
                  <Car size={18} /> Vehicles
                </NavLink>
              )}
              <NavLink to="/settings" className={sheetRowClass} onClick={closeMore} data-testid="more-nav-settings">
                <SettingsIcon size={18} /> Settings
              </NavLink>
              {user && user !== false && (
                <button
                  onClick={() => { closeMore(); handleLogout(); }}
                  className="flex items-center gap-3 px-5 py-4 text-base font-semibold text-[#A3A3A3] hover:text-white hover:bg-[#141414] border-l-2 border-transparent transition-colors duration-200"
                  data-testid="more-logout-button"
                >
                  <LogOut size={18} /> Sign out
                  <span className="ml-auto text-xs text-[#737373] font-mono truncate max-w-[45%]">
                    {user.name || user.email}
                  </span>
                </button>
              )}
            </nav>
          </div>
        </>
      )}

      {/* Bottom Tab Bar (mobile only) */}
      <nav
        className="md:hidden fixed bottom-0 left-0 right-0 z-40 bg-[#0A0A0A] border-t border-[#262626]"
        style={{ paddingBottom: "env(safe-area-inset-bottom, 0px)" }}
        data-testid="mobile-tab-bar"
      >
        <div className="flex items-stretch h-16 relative">
          <NavLink to="/" end className={tabClass} data-testid="tab-dashboard">
            <LayoutDashboard size={20} />
            <span>Home</span>
          </NavLink>
          <NavLink to="/refuels" className={tabClass} data-testid="tab-refuels">
            <ClipboardList size={20} />
            <span>Refuels</span>
          </NavLink>

          {/* Center FAB — elevated + orange */}
          <div className="flex-1 relative">
            <NavLink
              to="/new"
              className="absolute left-1/2 -translate-x-1/2 -top-5 w-14 h-14 bg-[#FF5A1F] hover:bg-[#E04F1A] text-black flex items-center justify-center shadow-lg shadow-[#FF5A1F]/30 transition-colors"
              aria-label="New Refuel"
              data-testid="tab-new-refuel"
            >
              <Plus size={26} strokeWidth={2.5} />
            </NavLink>
          </div>

          <NavLink to="/reports" className={tabClass} data-testid="tab-reports">
            <BarChart3 size={20} />
            <span>Reports</span>
          </NavLink>
          <button
            type="button"
            onClick={() => setMoreOpen((v) => !v)}
            className={`${tabBase} ${moreOpen ? "text-[#FF5A1F]" : "text-[#A3A3A3] hover:text-white"}`}
            aria-expanded={moreOpen}
            data-testid="tab-more"
          >
            <MoreHorizontal size={20} />
            <span>More</span>
          </button>
        </div>
      </nav>

      <footer className="border-t border-[#262626] mt-16 hidden md:block">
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
