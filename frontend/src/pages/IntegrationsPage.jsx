import { Link } from "react-router-dom";
import BackendStatusBadge from "../components/BackendStatusBadge";

export default function IntegrationsPage() {
  const integrations = [
    {
      name: "GitHub Actions & Webhooks",
      status: "Not configured",
      description: "No webhook listener is bundled; analyses are started from the UI or API.",
      badge: "Planned",
      tag: "CI/CD",
    },
    {
      name: "GitHub REST API",
      status: "REST only",
      description: "Token-authenticated PR data fetching. Comment posting is not implemented.",
      badge: "Partial",
      tag: "API",
    },
    {
      name: "Groq / Gemini LLM Provider",
      status: "Config-dependent",
      description: "Bounded LLM calls for findings generation and evidence-based verification.",
      badge: "Engine",
      tag: "AI Service",
    },
    {
      name: "GitLab & Bitbucket",
      status: "Planned",
      description: "Multi-provider support for enterprise self-hosted instances.",
      badge: "Roadmap",
      tag: "VCS",
    },
  ];

  return (
    <div className="bg-[#0A0908] text-[#EAE0D5] font-sans min-h-screen flex flex-col justify-between antialiased selection:bg-[#C6AC8F] selection:text-[#0A0908]">
      {/* Navbar */}
      <header className="w-full border-b border-[#5E503F]/40 bg-[#0A0908] sticky top-0 z-50">
        <div className="max-w-[960px] mx-auto px-6 h-14 flex items-center justify-between">
          <Link
            to="/"
            className="text-[16px] font-bold text-[#EAE0D5] font-mono tracking-tight flex items-center gap-2 hover:text-[#C6AC8F] transition-colors"
          >
            <span className="w-6 h-6 rounded-[3px] bg-[#22333B] border border-[#5E503F]/60 flex items-center justify-center text-[#C6AC8F]">
              <span className="material-symbols-outlined text-[15px]">terminal</span>
            </span>
            <span>ReviewPulse AI</span>
          </Link>
          <nav className="flex items-center gap-6 text-[13px] font-mono">
            <Link to="/report" className="text-[#EAE0D5]/80 hover:text-[#C6AC8F] transition-colors">
              Dashboard
            </Link>
            <Link to="/docs" className="text-[#EAE0D5]/80 hover:text-[#C6AC8F] transition-colors">
              Docs
            </Link>
            <Link to="/integrations" className="text-[#C6AC8F] font-semibold">
              Integrations
            </Link>
          </nav>
        </div>
      </header>

      {/* Content */}
      <main className="flex-1 w-full max-w-[960px] mx-auto px-6 py-10 space-y-8">
        <div>
          <span className="text-[11px] font-mono text-[#C6AC8F] tracking-wider uppercase block mb-1">
            Ecosystem
          </span>
          <h1 className="text-[26px] sm:text-[30px] font-semibold text-[#EAE0D5] tracking-tight">
            Developer Integrations
          </h1>
          <p className="text-[15px] text-[#EAE0D5]/70 mt-2 font-sans">
            Connect ReviewPulse AI into your code review lifecycle, CI/CD runners, and code hosts.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {integrations.map((item) => (
            <div
              key={item.name}
              className="bg-[#22333B] rounded-[6px] p-5 border border-[#5E503F]/50 flex flex-col justify-between space-y-3"
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="text-[11px] font-mono uppercase px-1.5 py-0.5 rounded-[2px] bg-[#0A0908] text-[#C6AC8F] border border-[#5E503F]/50">
                    {item.tag}
                  </span>
                  <span className="text-[11px] font-mono text-[#EAE0D5]/70">
                    {item.status}
                  </span>
                </div>
                <h2 className="text-[15px] font-semibold text-[#EAE0D5] font-mono">
                  {item.name}
                </h2>
                <p className="text-[13px] text-[#EAE0D5]/80 font-sans mt-1.5 leading-relaxed">
                  {item.description}
                </p>
              </div>
              <div className="pt-2 border-t border-[#5E503F]/30 flex items-center justify-between text-[12px] font-mono text-[#C6AC8F]">
                <span>Status: {item.badge}</span>
                <span className="material-symbols-outlined text-[15px]">chevron_right</span>
              </div>
            </div>
          ))}
        </div>
      </main>

      {/* Footer */}
      <footer className="w-full bg-[#0A0908] border-t border-[#5E503F]/40 py-6">
        <div className="max-w-[960px] mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-4 text-[12px] font-mono text-[#EAE0D5]/60">
          <div className="flex items-center gap-2.5">
            <span className="text-[#EAE0D5] font-semibold">ReviewPulse AI</span>
            <span className="text-[#5E503F]">·</span>
            <BackendStatusBadge />
          </div>
          <div className="flex items-center gap-5">
            <Link to="/" className="hover:text-[#C6AC8F] transition-colors">Home</Link>
            <Link to="/report" className="hover:text-[#C6AC8F] transition-colors">Dashboard</Link>
            <Link to="/docs" className="hover:text-[#C6AC8F] transition-colors">Docs</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
