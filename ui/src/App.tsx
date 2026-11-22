import { useState } from "react";
import { AppShell } from "./components/AppShell";
import { StatusIndicator } from "./components/StatusIndicator";
import { useApi } from "./hooks/useApi";
import { systemApi } from "./api";
import { ChatView } from "./views/ChatView";
import { LibraryView } from "./views/LibraryView";
import { KnowledgeView } from "./views/KnowledgeView";
import { SettingsView } from "./views/SettingsView";

export default function App() {
  const [activeTab, setActiveTab] = useState<"chat" | "library" | "knowledge" | "settings">(
    "chat",
  );
  const { data: healthData, state: healthState } = useApi(systemApi.getHealth);

  const getHeaderText = () => {
    switch (activeTab) {
      case "chat":
        return "Querying Knowledge Workspace";
      case "library":
        return "Indexed Document Library";
      case "knowledge":
        return "Knowledge Base Management";
      case "settings":
        return "System Configuration";
      default:
        return "";
    }
  };

  const Sidebar = (
    <>
      <div>
        <div className="zone-heading">Navigation</div>
        <nav
          className="app-sidebar-nav"
          role="navigation"
          aria-label="Main Navigation"
        >
          <button
            className={`nav-item ${activeTab === "chat" ? "active" : ""}`}
            onClick={() => setActiveTab("chat")}
            aria-current={activeTab === "chat" ? "page" : undefined}
          >
            {/* Chat Bubble Icon */}
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
            </svg>
            Chat & Retrieval
          </button>

          <button
            className={`nav-item ${activeTab === "library" ? "active" : ""}`}
            onClick={() => setActiveTab("library")}
            aria-current={activeTab === "library" ? "page" : undefined}
          >
            {/* Book / Library Icon */}
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
              <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
            </svg>
            Library
          </button>

          <button
            className={`nav-item ${activeTab === "knowledge" ? "active" : ""}`}
            onClick={() => setActiveTab("knowledge")}
            aria-current={activeTab === "knowledge" ? "page" : undefined}
          >
            {/* Shield Check / Database Icon */}
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              <path d="m9 12 2 2 4-4" />
            </svg>
            Knowledge Base
          </button>

          <button
            className={`nav-item ${activeTab === "settings" ? "active" : ""}`}
            onClick={() => setActiveTab("settings")}
            aria-current={activeTab === "settings" ? "page" : undefined}
          >
            {/* Gear / Settings Icon */}
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
            </svg>
            Settings
          </button>
        </nav>
      </div>

      {/* Retrieval Settings Section (Zone 1 Bottom) */}
      <div className="retrieval-settings-section">
        <div className="zone-heading" style={{ padding: 0, marginBottom: "0.5rem" }}>
          Retrieval settings
        </div>
        <div className="setting-pill active">
          <span>Strategy</span>
          <span style={{ color: "var(--palette-white)" }}>Hybrid</span>
        </div>
        <div className="setting-pill active">
          <span>Neural Rerank</span>
          <span className="setting-check">Reranking ✓</span>
        </div>
      </div>
    </>
  );

  const Header = (
    <>
      <div className="brand-wrapper">
        <div className="brand-icon" />
        <div className="brand-title">
          <span>SIP Workspace</span>
        </div>
        <div className="online-pill">
          <span className="online-dot" />
          Online
        </div>
        <div
          style={{
            fontSize: "var(--text-xs)",
            color: "var(--ivory-400)",
            marginLeft: "0.5rem",
            paddingLeft: "0.75rem",
            borderLeft: "1px solid var(--charcoal-600)",
          }}
        >
          {getHeaderText()}
        </div>
      </div>

      <div className="topbar-right">
        <StatusIndicator
          state={healthState}
          text={
            healthData?.status === "healthy"
              ? `SIP Core v${healthData.version}`
              : undefined
          }
        />
      </div>
    </>
  );

  return (
    <AppShell sidebar={Sidebar} header={Header}>
      <div
        style={{
          display: activeTab === "chat" ? "flex" : "none",
          height: "100%",
          flexDirection: "column",
        }}
      >
        <ChatView />
      </div>
      <div
        style={{
          display: activeTab === "library" ? "block" : "none",
          height: "100%",
        }}
      >
        <LibraryView />
      </div>
      <div
        style={{
          display: activeTab === "knowledge" ? "block" : "none",
          height: "100%",
        }}
        className="view-panel-container"
      >
        <KnowledgeView />
      </div>
      <div
        style={{
          display: activeTab === "settings" ? "block" : "none",
          height: "100%",
        }}
        className="view-panel-container"
      >
        <SettingsView />
      </div>
    </AppShell>
  );
}
