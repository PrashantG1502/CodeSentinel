import { Route, Routes } from 'react-router-dom';

function FoundationHome() {
  return (
    <main>
      <h1>CodeSentinel</h1>
      <p>Frontend foundation initialized. Screens and API integration pending next milestones.</p>
    </main>
  );
}

export function App() {
  return (
    <Routes>
      <Route path="/" element={<FoundationHome />} />
    </Routes>
  );
}
