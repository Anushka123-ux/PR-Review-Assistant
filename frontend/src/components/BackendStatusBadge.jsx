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
        return "bg-[#eeeeee]";
      case "checking":
        return "bg-[#7e7e7e]";
      default:
        return "bg-[#3a3a3a]";
    }
  };

  const getStatusText = () => {
    switch (status) {
      case "connected":
      case "ready":
        return "[API ONLINE]";
      case "checking":
        return "[CONNECTING]";
      default:
        return "[API OFFLINE]";
    }
  };

  return (
    <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-[2px] bg-[#111111] border border-[#202020] text-[12px] font-mono text-[#b4b4b4]">
      <span className={`w-1.5 h-1.5 rounded-full ${getStatusDot()}`}></span>
      <span>{getStatusText()}</span>
    </div>
  );
}
