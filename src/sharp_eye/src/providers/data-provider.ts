import type { DataProvider } from "@refinedev/core";

const API_URL = "/api";

export const dataProvider: DataProvider = {
  getList: async ({ resource, pagination, sorters }) => {
    const params = new URLSearchParams();
    if (pagination?.current) params.set("page", String(pagination.current));
    if (pagination?.pageSize) params.set("page_size", String(pagination.pageSize));
    if (sorters?.length) {
      params.set("sort_by", sorters[0].field);
      params.set("sort_order", sorters[0].order);
    }

    const url = `${API_URL}/${resource}?${params}`;
    const res = await fetch(url);
    const json = await res.json();

    const data = Array.isArray(json) ? json : json.items ?? json.data ?? [];
    const total = json.total ?? data.length;

    return { data, total };
  },

  getOne: async ({ resource, id }) => {
    const res = await fetch(`${API_URL}/${resource}/${id}`);
    const data = await res.json();
    return { data };
  },

  create: async ({ resource, variables }) => {
    const res = await fetch(`${API_URL}/${resource}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(variables),
    });
    const data = await res.json();
    return { data };
  },

  deleteOne: async ({ resource, id }) => {
    await fetch(`${API_URL}/${resource}/${id}`, { method: "DELETE" });
    return { data: { id } as any };
  },

  update: async ({ resource, id, variables }) => {
    const res = await fetch(`${API_URL}/${resource}/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(variables),
    });
    const data = await res.json();
    return { data };
  },

  getApiUrl: () => API_URL,

  custom: async ({ url, method, payload }) => {
    const options: RequestInit = { method: method.toUpperCase() };
    if (payload && method !== "get") {
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify(payload);
    }
    const res = await fetch(url, options);
    const data = await res.json();

    // Handle error status codes
    if (!res.ok) {
      const error = new Error(data?.detail || `HTTP ${res.status}`);
      (error as any).response = { data };
      (error as any).status = res.status;
      throw error;
    }

    return { data };
  },
};
