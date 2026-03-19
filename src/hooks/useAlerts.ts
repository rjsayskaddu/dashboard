"use client";

import { useCallback, useEffect, useRef } from "react";
import { useTradingStore } from "@/lib/store";
import type { TradingAlert } from "@/types/trading";

/**
 * Hook for managing auditory alerts and popup notifications.
 *
 * Plays a sound and triggers browser Notification API
 * when critical signals arrive.
 */
export function useAlerts() {
  const alerts = useTradingStore((s) => s.alerts);
  const unreadAlerts = useTradingStore((s) => s.unreadAlerts);
  const clearAlerts = useTradingStore((s) => s.clearAlerts);
  const prevCountRef = useRef(0);
  const audioContextRef = useRef<AudioContext | null>(null);

  const playAlertSound = useCallback((level: string) => {
    try {
      if (!audioContextRef.current) {
        audioContextRef.current = new AudioContext();
      }
      const ctx = audioContextRef.current;
      const oscillator = ctx.createOscillator();
      const gainNode = ctx.createGain();

      oscillator.connect(gainNode);
      gainNode.connect(ctx.destination);

      // Different tones for different alert levels
      if (level === "critical") {
        oscillator.frequency.value = 880; // A5 — urgent
        gainNode.gain.value = 0.3;
        oscillator.type = "square";
      } else if (level === "warning") {
        oscillator.frequency.value = 660; // E5
        gainNode.gain.value = 0.2;
        oscillator.type = "triangle";
      } else {
        oscillator.frequency.value = 440; // A4
        gainNode.gain.value = 0.1;
        oscillator.type = "sine";
      }

      oscillator.start();
      gainNode.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.5);
      oscillator.stop(ctx.currentTime + 0.5);
    } catch {
      // AudioContext might not be available
    }
  }, []);

  const showNotification = useCallback((alert: TradingAlert) => {
    if ("Notification" in window && Notification.permission === "granted") {
      new Notification(alert.title, {
        body: alert.message,
        icon: "/favicon.ico",
        tag: alert.id,
        requireInteraction: alert.level === "critical",
      });
    }
  }, []);

  // Request notification permission on mount
  useEffect(() => {
    if ("Notification" in window && Notification.permission === "default") {
      Notification.requestPermission();
    }
  }, []);

  // Watch for new alerts
  useEffect(() => {
    if (alerts.length > prevCountRef.current) {
      const newAlerts = alerts.slice(0, alerts.length - prevCountRef.current);
      for (const alert of newAlerts) {
        if (alert.requires_sound) {
          playAlertSound(alert.level);
        }
        if (alert.level === "critical" || alert.level === "warning") {
          showNotification(alert);
        }
      }
    }
    prevCountRef.current = alerts.length;
  }, [alerts, playAlertSound, showNotification]);

  return {
    alerts,
    unreadAlerts,
    clearAlerts,
    latestAlert: alerts[0] ?? null,
  };
}
