// The root component. For now it just shows the Dashboard inside the Layout.
// When we add more pages, this is where we will choose which page to show.

import Layout from "./components/Layout";
import Dashboard from "./pages/Dashboard";

export default function App() {
  return (
    <Layout title="Dashboard">
      <Dashboard />
    </Layout>
  );
}
