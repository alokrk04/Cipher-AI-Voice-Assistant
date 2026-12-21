import { useCallback, useEffect, useRef, useState } from "react";

type MessageHandler = (data: Record<string, unknown>) => void;

export function useWebSocket(onMessage: MessageHandler) {
  const ws = useRef<WebSocket | null>(null);
  const retries = useRef(0);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const shouldReconnect = useRef(false);
  const mounted = useRef(true);
  const [isConnected, setIsConnected] = useState(false);
  const onMessageRef = useRef(onMessage);
  onMessageRef.current = onMessage;

  const clearReconnectTimer = useCallback(() => {
    if (reconnectTimer.current !== null) {
      clearTimeout(reconnectTimer.current);
      reconnectTimer.current = null;
    }
  }, []);

  const connect = useCallback(() => {
    if (ws.current?.readyState === WebSocket.OPEN || ws.current?.readyState === WebSocket.CONNECTING) {
      return;
    }
    if (!mounted.current) return;

    shouldReconnect.current = true;
    clearReconnectTimer();

    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const socket = new WebSocket(`${protocol}//${location.host}/ws`);

    socket.onopen = () => {
      if (ws.current !== socket) return;
      retries.current = 0;
      setIsConnected(true);
    };

    socket.onmessage = (event) => {
      if (ws.current !== socket || !mounted.current) return;
      try {
        const data = JSON.parse(event.data);
        if (data && typeof data === "object") {
          onMessageRef.current(data);
        }
      } catch {
        // ignore malformed messages
      }
    };

    socket.onerror = () => {
      socket.close();
    };

    socket.onclose = () => {
      if (ws.current !== socket) return;
      ws.current = null;
      setIsConnected(false);
      if (!mounted.current || !shouldReconnect.current) return;

      const delay = Math.min(200 * 2 ** retries.current, 5000);
      retries.current = Math.min(5, retries.current + 1);
      reconnectTimer.current = setTimeout(connect, delay);
    };

    ws.current = socket;
  }, [clearReconnectTimer]);

  const send = useCallback((data: Record<string, unknown>) => {
    if (ws.current?.readyState !== WebSocket.OPEN) {
      return false;
    }
    try {
      ws.current.send(JSON.stringify(data));
      return true;
    } catch {
      return false;
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    const resume = () => {
      if (shouldReconnect.current && !document.hidden) connect();
    };
    window.addEventListener("online", resume);
    window.addEventListener("pageshow", resume);
    document.addEventListener("visibilitychange", resume);
    return () => {
      window.removeEventListener("online", resume);
      window.removeEventListener("pageshow", resume);
      document.removeEventListener("visibilitychange", resume);
      mounted.current = false;
      shouldReconnect.current = false;
      clearReconnectTimer();
      if (ws.current) {
        ws.current.onclose = null;
        ws.current.close();
        ws.current = null;
      }
    };
  }, [clearReconnectTimer, connect]);

  return { send, connect, isConnected };
}
