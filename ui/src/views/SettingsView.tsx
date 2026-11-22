import { useState, useEffect } from "react";

// Normally we'd use Tauri's store plugin to persist these, but for this demo
// we will just use localStorage and simulate Tauri command invocation

export function SettingsView() {
  const [apiUrl, setApiUrl] = useState("http://127.0.0.1:8000/api");
  const [saveState, setSaveState] = useState<
    "idle" | "saving" | "success" | "error"
  >("idle");

  // Load on mount
  useEffect(() => {
    const saved = localStorage.getItem("sip_api_url");
    if (saved) {
      setApiUrl(saved);
    }
  }, []);

  const handleSave = async () => {
    setSaveState("saving");
    try {
      // Simulate validating and saving to secure storage
      await new Promise((resolve) => setTimeout(resolve, 500));
      localStorage.setItem("sip_api_url", apiUrl);

      // In a real app we'd dispatch an event or use a global state manager
      // so the apiClient knows about the update immediately.

      setSaveState("success");
      setTimeout(() => setSaveState("idle"), 3000);
    } catch (err) {
      setSaveState("error");
    }
  };

  return (
    <div style={{ padding: "2rem", maxWidth: "800px" }}>
      <h2 style={{ marginBottom: "1.5rem" }}>System Configuration</h2>
      <p style={{ color: "var(--text-secondary)", marginBottom: "2rem" }}>
        Configure your LLM providers, backend connections, and application
        preferences.
      </p>

      <div className="card">
        <h3 style={{ marginBottom: "1rem" }}>Network Architecture</h3>

        <div style={{ marginBottom: "1.5rem" }}>
          <label
            htmlFor="apiUrl"
            style={{
              display: "block",
              marginBottom: "0.5rem",
              fontWeight: 500,
            }}
          >
            Backend API URL
          </label>
          <input
            id="apiUrl"
            className="input-control"
            value={apiUrl}
            onChange={(e) => setApiUrl(e.target.value)}
            placeholder="http://127.0.0.1:8000/api"
          />
          <p
            style={{
              fontSize: "0.875rem",
              color: "var(--text-muted)",
              marginTop: "0.5rem",
            }}
          >
            The REST API endpoint for the SIP backend.
          </p>
        </div>

        <button
          className="btn btn-primary"
          onClick={handleSave}
          disabled={saveState === "saving"}
        >
          {saveState === "saving" ? "Saving..." : "Save Settings"}
        </button>

        {saveState === "success" && (
          <span style={{ marginLeft: "1rem", color: "var(--state-success)" }}>
            Saved successfully
          </span>
        )}
        {saveState === "error" && (
          <span style={{ marginLeft: "1rem", color: "var(--state-error)" }}>
            Failed to save
          </span>
        )}
      </div>
    </div>
  );
}
