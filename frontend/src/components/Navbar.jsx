import { Link, useLocation } from "react-router-dom";

const NAV_ITEMS = [
  { to: "/", label: "Home" },
  { to: "/report", label: "Dashboard" },
  { to: "/docs", label: "Docs" },
];

export default function Navbar({ rightSlot = null }) {
  const { pathname } = useLocation();

  return (
    <header className="w-full bg-[#000000] border-b border-[#202020] sticky top-0 z-50">
      <div className="max-w-[1200px] mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-4">
        <Link
          to="/"
          className="flex items-center gap-2.5 text-[#eeeeee] font-mono text-[14px] font-bold tracking-tight hover:text-[#b4b4b4] transition-colors shrink-0"
        >
          <svg
            aria-hidden="true"
            viewBox="0 0 16 16"
            className="w-4 h-4 fill-[#eeeeee] shrink-0"
          >
            <polygon points="8,2 15,14 1,14" />
          </svg>
          <span>PR-Review-Assistant</span>
          <span className="hidden md:inline-block text-[#606060] font-normal text-[12px]">
            / pr-engine
          </span>
        </Link>

        <nav className="flex items-center gap-4 sm:gap-6 text-[13px] sm:text-[14px] font-mono overflow-x-auto">
          {NAV_ITEMS.map((item) => {
            const isActive = pathname === item.to;
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`whitespace-nowrap transition-colors ${
                  isActive
                    ? "text-[#eeeeee] font-bold"
                    : "text-[#b4b4b4] hover:text-[#eeeeee]"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        {rightSlot ? (
          <div className="shrink-0 hidden sm:flex items-center gap-3">{rightSlot}</div>
        ) : (
          <div className="shrink-0 hidden sm:flex items-center">
            <Link
              to="/report"
              className="px-3 py-1.5 rounded-[2px] border border-[#3a3a3a] hover:border-[#d9d9d9] text-[#eeeeee] font-mono text-[12px] transition-colors"
            >
              Workspace →
            </Link>
          </div>
        )}
      </div>
    </header>
  );
}

