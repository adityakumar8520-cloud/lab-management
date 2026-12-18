// The frame around every page: a sidebar on the left and the page on the right.
// Menu items that are not built yet are shown greyed out.

import type { ReactNode } from "react";

const MENU_ITEMS = [
  { label: "Dashboard", ready: true },
  { label: "Patients", ready: false },
  { label: "Tests", ready: false },
  { label: "Test Booking", ready: false },
  { label: "Result Entry", ready: false },
  { label: "Reports", ready: false },
  { label: "Billing", ready: false },
];

interface LayoutProps {
  title: string;
  children: ReactNode;
}

export default function Layout({ title, children }: LayoutProps) {
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">Lab Manager</div>
        <nav>
          {MENU_ITEMS.map((item) => (
            <div
              key={item.label}
              className={`menu-item ${item.ready ? "active" : "disabled"}`}
            >
              {item.label}
              {!item.ready && <span className="soon">Soon</span>}
            </div>
          ))}
        </nav>
      </aside>

      <main className="content">
        <header className="page-header">
          <h1>{title}</h1>
        </header>
        {children}
      </main>
    </div>
  );
}
