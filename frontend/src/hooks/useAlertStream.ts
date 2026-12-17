import { useEffect, useRef, useState } from "react";
import { API_URL, tokenStore } from "../services/api";
import type { LiveAlertEvent } from "../types";

/** Subscribe to the backend's /ws/alerts feed; reconnects automatically with backoff. */
export function useAlertStream(max = 50) {
  const [alerts, setAlerts] = useState<LiveAlertEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const retry = useRef(0);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let ping: ReturnType<typeof setInterval> | undefined;
    let closed = false;

    const connect = () => {
      const token = tokenStore.access;
      if (!token) return;
      const url = `${API_URL.replace(/^http/, "ws")}/ws/alerts?token=${encodeURIComponent(token)}`;
      ws = new WebSocket(url);
      ws.onopen = () => {
        retry.current = 0;
        setConnected(true);
        ping = setInterval(() => ws?.readyState === WebSocket.OPEN && ws.send("ping"), 25000);
      };
      ws.onmessage = (event) => {
        const msg = JSON.parse(event.data as string);
        if (msg.type === "alert.created") setAlerts((prev) => [msg.alert as LiveAlertEvent, ...prev].slice(0, max));
      };
      ws.onclose = () => {
        setConnected(false);
        clearInterval(ping);
        if (!closed) {
          const delay = Math.min(30000, 1000 * 2 ** retry.current++);
          timer = setTimeout(connect, delay);
        }
      };
    };

    connect();
    return () => {
      closed = true;
      clearTimeout(timer);
      clearInterval(ping);
      if (ws?.readyState === WebSocket.CONNECTING) {
        // Closing mid-handshake logs a browser warning (common with StrictMode's mount → unmount → mount
        // in dev). Detach the handlers and close as soon as the handshake completes instead.
        const pending = ws;
        pending.onmessage = pending.onclose = null;
        pending.onopen = () => pending.close();
      } else {
        ws?.close();
      }
    };
  }, [max]);

  return { alerts, connected };
}
