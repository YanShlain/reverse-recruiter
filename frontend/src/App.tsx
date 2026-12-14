import { Link, Route, Routes } from "react-router-dom";
import { PipelinePage } from "./pages/PipelinePage";
import { SearchPage } from "./pages/SearchPage";
import { SearchProvider } from "./state/SearchContext";

export function App() {
  return (
    <div className="app">
      <header>
        <strong>ReverseRecruiter</strong>
        <nav>
          <Link to="/">Search</Link>
          <Link to="/pipeline">Pipeline</Link>
        </nav>
      </header>
      {/* Above the routes, so search results and a running search survive a tab switch. */}
      <SearchProvider>
        <Routes>
          <Route path="/" element={<SearchPage />} />
          <Route path="/pipeline" element={<PipelinePage />} />
        </Routes>
      </SearchProvider>
    </div>
  );
}
