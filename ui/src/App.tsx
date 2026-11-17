import { useState } from "react";
import { AppShell } from "./components/AppShell";
import { StatusIndicator } from "./components/StatusIndicator";
import { useApi } from "./hooks/useApi";
import { systemApi } from "./api";
import { ChatView } from "./views/ChatView";
import { KnowledgeView } from "./views/KnowledgeView";
import { SettingsView } from "./views/SettingsView";

export default function App() {
  const [activeTab, setActiveTab] = useState<"chat" | "knowledge" | "settings">("chat");
  const { data: healthData, state: healthState } = useApi(systemApi.getHealth);

  const renderContent = () => {
    switch (activeTab) {
      case "chat": return <ChatView />;
      case "knowledge": return <KnowledgeView />;
      case "settings": return <SettingsView />;
      default: return null;
    }
  };

  const getHeaderText = () => {
    switch (activeTab) {
      case "chat": return "Querying Knowledge Workspace";
      case "knowledge": return "Knowledge Base Management";
      case "settings": return "System Configuration";
      default: return "";
    }
  };

  const Sidebar = (
    <>
      <div className="app-sidebar-header">
        <div className="brand-icon" />
        SIP Workspace
      </div>
      <nav className="app-sidebar-nav" role="navigation" aria-label="Main Navigation">
        <button 
          className={`nav-item ${activeTab === "chat" ? "active" : ""}`}
          onClick={() => setActiveTab("chat")}
          aria-current={activeTab === "chat" ? "page" : undefined}
        >
          <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg>
          Chat & Retrieval
        </button>
        <button 
          className={`nav-item ${activeTab === "knowledge" ? "active" : ""}`}
          onClick={() => setActiveTab("knowledge")}
          aria-current={activeTab === "knowledge" ? "page" : undefined}
        >
          <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path></svg>
          Knowledge Base
        </button>
        <button 
          className={`nav-item ${activeTab === "settings" ? "active" : ""}`}
          onClick={() => setActiveTab("settings")}
          aria-current={activeTab === "settings" ? "page" : undefined}
        >
          <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path></svg>
          Settings
        </button>
      </nav>
    </>
  );

  const Header = (
    <>
      <div style={{ color: "var(--text-secondary)", fontSize: "var(--text-sm)", fontWeight: 500 }}>
        {getHeaderText()}
      </div>
      <StatusIndicator 
        state={healthState} 
        text={healthData?.status === "healthy" ? `SIP Core v${healthData.version}` : undefined} 
      />
    </>
  );

  return (
    <AppShell sidebar={Sidebar} header={Header}>
      {renderContent()}
    </AppShell>
  );
}
