import axios, {
  AxiosError,
  InternalAxiosRequestConfig,
} from "axios";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL;

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
});

type SessionRequest = InternalAxiosRequestConfig & {
  _retry?: boolean;
  _session?: number;
};

let sessionGeneration = 0;

let activeRefresh: {
  generation: number;
  promise: Promise<void>;
} | null = null;

function getTokens() {
  if (typeof window === "undefined") {
    return { access: null, refresh: null };
  }

  return {
    access: localStorage.getItem("access_token"),
    refresh: localStorage.getItem("refresh_token"),
  };
}

function writeTokens(access: string, refresh: string) {
  localStorage.setItem("access_token", access);
  localStorage.setItem("refresh_token", refresh);
}

export function setTokens(access: string, refresh: string) {
  sessionGeneration += 1;
  activeRefresh = null;
  writeTokens(access, refresh);
}

export function clearTokens() {
  sessionGeneration += 1;
  activeRefresh = null;

  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
}

function isAuthenticationRequest(url?: string) {
  const path = url?.split("?")[0] ?? "";

  return (
    path.endsWith("/auth/token/") ||
    path.endsWith("/auth/token/refresh/")
  );
}

apiClient.interceptors.request.use(
  (config: SessionRequest) => {
    if (
      config._session !== undefined &&
      config._session !== sessionGeneration
    ) {
      throw new Error("Authentication session has changed.");
    }

    config._session = sessionGeneration;

    const { access } = getTokens();

    if (access && !isAuthenticationRequest(config.url)) {
      config.headers.Authorization = `Bearer ${access}`;
    } else {
      config.headers.delete("Authorization");
    }

    return config;
  }
);

async function refreshSession(generation: number) {
  const { refresh } = getTokens();

  if (!refresh) {
    throw new Error("No refresh token available.");
  }

  if (activeRefresh?.generation === generation) {
    return activeRefresh.promise;
  }

  const promise = (async () => {
    const { data } = await axios.post(
      `${API_BASE_URL}/auth/token/refresh/`,
      { refresh }
    );

    if (
      generation !== sessionGeneration ||
      getTokens().refresh !== refresh
    ) {
      throw new Error("Authentication session has changed.");
    }

    if (typeof data.access !== "string" || !data.access) {
      throw new Error("Invalid authentication response.");
    }

    writeTokens(data.access, data.refresh ?? refresh);
  })();

  activeRefresh = { generation, promise };

  try {
    await promise;
  } finally {
    if (activeRefresh?.promise === promise) {
      activeRefresh = null;
    }
  }
}

apiClient.interceptors.response.use(
  (response) => {
    const config = response.config as SessionRequest;

    if (
      config._session !== undefined &&
      config._session !== sessionGeneration
    ) {
      throw new Error("Authentication session has changed.");
    }

    return response;
  },

  async (error: AxiosError) => {
    const request = error.config as SessionRequest | undefined;

    if (
      !request ||
      error.response?.status !== 401 ||
      request._retry ||
      isAuthenticationRequest(request.url)
    ) {
      return Promise.reject(error);
    }

    const generation = request._session;

    if (
      generation === undefined ||
      generation !== sessionGeneration
    ) {
      return Promise.reject(error);
    }

    request._retry = true;

    try {
      await refreshSession(generation);
    } catch (refreshError) {
      if (generation === sessionGeneration) {
        clearTokens();

        if (typeof window !== "undefined") {
          window.location.replace("/login");
        }
      }

      return Promise.reject(refreshError);
    }

    if (generation !== sessionGeneration) {
      return Promise.reject(
        new Error("Authentication session has changed.")
      );
    }

    return apiClient(request);
  }
);
