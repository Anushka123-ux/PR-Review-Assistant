import { useEffect, useState } from "react";
import { checkBackendHealth } from "../services/api";

export default function BackendStatusBadge() {
  const [status, setStatus] = useState("checking");

  useEffect(() => {
    const controller = new AbortController();
    let isMounted = true;

    checkBackendHealth({ signal: controller.signal })
      .then((data) => {
        if (isMounted) {
          setStatus(data.status === "ok" ? "connected" : "ready");
        }
      })
      .catch((error) => {
        if (isMounted && error?.message !== "Request cancelled") {
          setStatus("unavailable");
        }
      });

    return () => {
      isMounted = false;
      controller.abort();
    };
  }, []);

  const getStatusDot = () => {
    switch (status) {
      case "connected":
      case "ready":
        return "bg-[#8CA88E]"; // muted sage green
      case "checking":
        return "bg-[#C6AC8F]"; // muted tan
      default:
        return "bg-[#A34836]"; // muted clay/rust
    }
  };

  const getStatusText = () => {
    switch (status) {
      case "connected":
      case "ready":
        return "API Online";
      case "checking":
        return "Connecting...";
      default:
        return "Backend Unavailable";
    }
  };

  return (
    <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-[4px] bg-[#22333B]/80 border border-[#5E503F]/50 text-[12px] font-mono text-[#EAE0D5]/90">
      <span className={`w-1.5 h-1.5 rounded-full ${getStatusDot()}`}></span>
      <span>{getStatusText()}</span>
    </div>
  );
}

