import { useEffect, useRef, useState } from "react";

type Task = { id: number; title: string; due: number; repeat_days: number };
export type Agenda = { items: Task[]; now: number };
type Send = (data: Record<string, unknown>) => boolean;

// Use server time for deadlines. Recheck after sleep, reconnect and each turn.
// Acknowledgement follows presentation, so a closed tab cannot lose a reminder.
export function useAgenda(
  connected: boolean,
  available: boolean,
  snapshot: Agenda | null,
  send: Send,
  announce: (text: string) => void,
) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const onAlert = useRef(announce);
  onAlert.current = announce;
  const delivered = useRef(new Set<string>());
  const ready = useRef(available);
  ready.current = available;

  useEffect(() => {
    if (!connected) {
      setTasks([]);
      return;
    }
    const refresh = () => { send({ type: "task_sync" }); };
    const poll = window.setInterval(refresh, 30000);
    window.addEventListener("focus", refresh);
    return () => {
      window.clearInterval(poll);
      window.removeEventListener("focus", refresh);
    };
  }, [connected, send]);

  useEffect(() => {
    if (connected && available) send({ type: "task_sync" });
  }, [connected, available, send]);

  useEffect(() => {
    if (!connected || !snapshot) return;
    const { items, now } = snapshot;
    const due = items.filter((task) => task.due <= now);
    const upcoming = items.filter((task) => task.due > now);
    setTasks(items);
    const keys = new Set(due.map((t) => t.id + "/" + t.due));
    for (const key of delivered.current) {
      if (!keys.has(key)) delivered.current.delete(key);
    }
    if (due.length && ready.current) {
      const batch = due.filter((task) => !delivered.current.has(task.id + "/" + task.due));
      if (batch.length) {
        onAlert.current(batch.map((task) => task.title === "Timer"
          ? "Time's up for timer " + task.id + "."
          : "Reminder. " + task.title + ".").join(" "));
      }
      for (const task of due) {
        delivered.current.add(task.id + "/" + task.due);
        send({ type: "task_ack", task_id: task.id, due: task.due });
      }
      setTasks(upcoming);
    }
    if (!upcoming.length) return;
    const delay = (upcoming[0].due - now) * 1000;
    if (delay > 30000) return;
    const timer = window.setTimeout(() => send({ type: "task_sync" }), Math.ceil(delay) + 50);
    return () => window.clearTimeout(timer);
  }, [connected, snapshot, send]);
  return tasks;
}
