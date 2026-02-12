import type { LiveProvider } from "@refinedev/core";

const API_URL = "/api";

export const liveProvider: LiveProvider = {
  subscribe: ({ channel, callback }) => {
    const eventSource = new EventSource(`${API_URL}/stream/${channel}`);

    eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        callback(data);
      } catch {
        // ignore parse errors
      }
    };

    eventSource.onerror = () => {
      eventSource.close();
    };

    return { unsubscribe: () => eventSource.close() };
  },

  unsubscribe: (subscription) => {
    subscription.unsubscribe();
  },
};
