export interface ApiConfig {
  baseUrl: string;
}

const config: ApiConfig = {
  baseUrl: "http://127.0.0.1:8000/api", // TODO: Make configurable or use Tauri commands
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export const apiClient = {
  async get<T>(path: string): Promise<T> {
    const response = await fetch(`${config.baseUrl}${path}`);
    if (!response.ok) {
      throw new ApiError(
        response.status,
        `GET ${path} failed: ${response.statusText}`,
      );
    }
    return response.json();
  },

  async post<T>(path: string, body: unknown): Promise<T> {
    const response = await fetch(`${config.baseUrl}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      throw new ApiError(
        response.status,
        `POST ${path} failed: ${response.statusText}`,
      );
    }
    return response.json();
  },
};
